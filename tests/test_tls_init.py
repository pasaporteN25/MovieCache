"""`movie-inbox tls init`: the certificate a home instance serves HTTPS with."""

from __future__ import annotations

import base64
import contextlib
import io
import os
import shlex
import socket
import ssl
import stat
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from movie_inbox.cli import main as cli_main
from movie_inbox.cli import tls
from movie_inbox.domain.pairing import certificate_pin_from_pem

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization

    HAS_CRYPTOGRAPHY = True
except ImportError:  # pragma: no cover - exercised when the [tls] extra is absent
    HAS_CRYPTOGRAPHY = False

needs_cryptography = unittest.skipUnless(HAS_CRYPTOGRAPHY, "the [tls] extra is not installed")


def run_tls(*argv: str) -> tuple[int, str, str]:
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = tls.main(list(argv))
    return code, stdout.getvalue(), stderr.getvalue()


class TlsInitTests(unittest.TestCase):
    def setUp(self) -> None:
        self._directory = tempfile.TemporaryDirectory()
        self.addCleanup(self._directory.cleanup)
        self.root = Path(self._directory.name)
        self.certfile = self.root / "tls" / "lan.crt"
        self.keyfile = self.root / "tls" / "lan.key"

    def init(self, *extra: str) -> tuple[int, str, str]:
        return run_tls(
            "init", "--certfile", str(self.certfile), "--keyfile", str(self.keyfile), *extra
        )

    def load_certificate(self) -> x509.Certificate:
        return x509.load_pem_x509_certificate(self.certfile.read_bytes())

    @needs_cryptography
    def test_subject_alternative_name_carries_ip_and_dns(self) -> None:
        code, output, _ = self.init(
            "--ip", "192.168.1.50", "--dns", "Casa.Local", "--ip", "fd00::5"
        )

        self.assertEqual(code, 0, output)
        san = self.load_certificate().extensions.get_extension_for_class(
            x509.SubjectAlternativeName
        )
        self.assertEqual(
            [str(ip) for ip in san.value.get_values_for_type(x509.IPAddress)],
            ["192.168.1.50", "fd00::5"],
        )
        self.assertEqual(san.value.get_values_for_type(x509.DNSName), ["casa.local"])
        self.assertNotIn("localhost", san.value.get_values_for_type(x509.DNSName))

    @needs_cryptography
    def test_localhost_is_opt_in(self) -> None:
        code, output, _ = self.init("--ip", "192.168.1.50", "--localhost")

        self.assertEqual(code, 0, output)
        san = self.load_certificate().extensions.get_extension_for_class(
            x509.SubjectAlternativeName
        )
        self.assertIn("localhost", san.value.get_values_for_type(x509.DNSName))
        self.assertIn(
            "127.0.0.1", [str(ip) for ip in san.value.get_values_for_type(x509.IPAddress)]
        )

    @needs_cryptography
    def test_certificate_is_self_signed_leaf_within_the_validity_limit(self) -> None:
        code, output, _ = self.init("--ip", "192.168.1.50")

        self.assertEqual(code, 0, output)
        certificate = self.load_certificate()
        certificate.verify_directly_issued_by(certificate)
        constraints = certificate.extensions.get_extension_for_class(x509.BasicConstraints)
        self.assertFalse(constraints.value.ca)
        lifetime = certificate.not_valid_after_utc - certificate.not_valid_before_utc
        self.assertLessEqual(lifetime.days, 825)
        self.assertIsInstance(certificate.signature_hash_algorithm, hashes.SHA256)

    @needs_cryptography
    def test_printed_pin_is_the_one_serve_derives_and_matches_the_key(self) -> None:
        code, output, _ = self.init("--ip", "192.168.1.50")

        self.assertEqual(code, 0, output)
        pin = certificate_pin_from_pem(self.certfile.read_text(encoding="utf-8"))
        self.assertIn(f"SPKI pin:    {pin}", output)
        key = serialization.load_pem_private_key(self.keyfile.read_bytes(), password=None)
        spki = key.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        digest = hashes.Hash(hashes.SHA256())
        digest.update(spki)
        self.assertEqual(pin, base64.b64encode(digest.finalize()).decode("ascii"))
        self.assertIn("--public-origin https://192.168.1.50:8765", output)
        self.assertIn(f"--ssl-certfile {shlex.quote(str(self.certfile.resolve()))}", output)
        self.assertIn(f"--ssl-keyfile {shlex.quote(str(self.keyfile.resolve()))}", output)

    @needs_cryptography
    def test_tls_handshake_verifies_against_the_certificate_and_pin(self) -> None:
        code, output, _ = self.init("--ip", "127.0.0.1")
        self.assertEqual(code, 0, output)

        server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_context.load_cert_chain(self.certfile, self.keyfile)
        client_context = ssl.create_default_context(cafile=str(self.certfile))

        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        port = listener.getsockname()[1]
        failures: list[BaseException] = []
        received: list[bytes] = []

        def serve_once() -> None:
            try:
                connection, _ = listener.accept()
                with server_context.wrap_socket(connection, server_side=True) as tls_socket:
                    received.append(tls_socket.recv(1))
                    # Acknowledge so the client only hangs up after the byte was read.
                    tls_socket.sendall(b"y")
            except (OSError, ssl.SSLError) as error:  # pragma: no cover - diagnostic
                # Windows aborts the socket while closing once the client has hung up
                # (WSAECONNABORTED); only an error before the byte arrived is a failure.
                if not received:
                    failures.append(error)

        thread = threading.Thread(target=serve_once, daemon=True)
        thread.start()
        with (
            socket.create_connection(("127.0.0.1", port), timeout=5) as raw,
            client_context.wrap_socket(raw, server_hostname="127.0.0.1") as client,
        ):
            peer = client.getpeercert(binary_form=True)
            client.sendall(b"x")
            acknowledgement = client.recv(1)
        thread.join(timeout=5)

        self.assertEqual(failures, [])
        self.assertEqual(received, [b"x"])
        self.assertEqual(acknowledgement, b"y")
        assert peer is not None
        peer_pem = ssl.DER_cert_to_PEM_cert(peer)
        self.assertIn(f"SPKI pin:    {certificate_pin_from_pem(peer_pem)}", output)

    @needs_cryptography
    @unittest.skipIf(os.name == "nt", "POSIX permissions")
    def test_private_key_is_owner_only(self) -> None:
        code, output, _ = self.init("--ip", "192.168.1.50")

        self.assertEqual(code, 0, output)
        self.assertEqual(stat.S_IMODE(self.keyfile.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.certfile.stat().st_mode), 0o644)
        leftovers = [path.name for path in self.keyfile.parent.iterdir()]
        self.assertEqual(sorted(leftovers), ["lan.crt", "lan.key"])

    @needs_cryptography
    def test_existing_files_are_kept_unless_forced(self) -> None:
        self.assertEqual(self.init("--ip", "192.168.1.50")[0], 0)
        original_key = self.keyfile.read_bytes()
        original_certificate = self.certfile.read_bytes()

        code, output, error = self.init("--ip", "192.168.1.51")

        self.assertEqual(code, 2, output)
        self.assertIn("--force", error)
        self.assertEqual(self.keyfile.read_bytes(), original_key)
        self.assertEqual(self.certfile.read_bytes(), original_certificate)

        code, output, _ = self.init("--ip", "192.168.1.51", "--force")

        self.assertEqual(code, 0, output)
        self.assertNotEqual(self.keyfile.read_bytes(), original_key)
        san = self.load_certificate().extensions.get_extension_for_class(
            x509.SubjectAlternativeName
        )
        self.assertEqual(
            [str(ip) for ip in san.value.get_values_for_type(x509.IPAddress)], ["192.168.1.51"]
        )

    @needs_cryptography
    def test_a_lone_existing_key_also_blocks(self) -> None:
        self.keyfile.parent.mkdir(parents=True)
        self.keyfile.write_text("someone else's key", encoding="utf-8")

        code, _, error = self.init("--ip", "192.168.1.50")

        self.assertEqual(code, 2)
        self.assertIn(str(self.keyfile), error)
        self.assertFalse(self.certfile.exists())
        self.assertEqual(self.keyfile.read_text(encoding="utf-8"), "someone else's key")

    def test_invalid_addresses_and_names_are_rejected_before_writing(self) -> None:
        for arguments in (
            ("--ip", "192.168.1.300"),
            ("--ip", "casa.local"),
            ("--ip", "0.0.0.0"),
            ("--dns", "no_underscores.local"),
            ("--dns=-bad.local",),
            (),
        ):
            with self.subTest(arguments=arguments):
                code, output, error = self.init(*arguments)
                self.assertEqual(code, 2, output)
                self.assertIn("Cannot issue the certificate", error)
                self.assertFalse(self.certfile.exists())
                self.assertFalse(self.keyfile.exists())

    def test_validity_is_capped(self) -> None:
        code, _, error = self.init("--ip", "192.168.1.50", "--days", "900")

        self.assertEqual(code, 2)
        self.assertIn("825", error)
        self.assertFalse(self.keyfile.exists())

    def test_missing_extra_names_the_install_command(self) -> None:
        blocked = {name: None for name in list(sys.modules) if name.startswith("cryptography")}
        blocked["cryptography"] = None
        with mock.patch.dict(sys.modules, blocked):
            code, output, error = self.init("--ip", "192.168.1.50")

        self.assertEqual(code, 2, output)
        self.assertIn("movie-inbox[tls]", error)
        self.assertFalse(self.certfile.exists())
        self.assertFalse(self.keyfile.exists())

    def test_dispatcher_exposes_the_command(self) -> None:
        self.assertIn("tls", cli_main.COMMANDS)


if __name__ == "__main__":
    unittest.main()
