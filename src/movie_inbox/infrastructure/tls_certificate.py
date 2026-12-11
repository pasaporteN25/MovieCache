"""Issue the self-signed certificate a home instance serves HTTPS with.

This replaces a hand-typed openssl recipe (docs/deployment.md, «HTTPS en la red
local, sin dominio») whose easy mistakes -- forgetting the subjectAltName, or
leaving the key readable by everyone -- fail late and quietly.

``cryptography`` is an optional extra (``movie-inbox[tls]``) and is imported
only when a certificate is actually issued, so the rest of the package and the
server keep working without it.
"""

from __future__ import annotations

import datetime as dt
import ipaddress
import os
import re
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

# The longest validity current clients accept for a certificate issued by hand.
MAX_VALIDITY_DAYS = 825
RSA_KEY_BITS = 2048

_DNS_LABEL = re.compile(r"^(?!-)[a-z0-9-]{1,63}(?<!-)$")


class TlsDependencyMissing(RuntimeError):
    """The optional ``cryptography`` package is not installed."""


class TlsCertificateError(ValueError):
    """The request cannot produce a usable certificate."""


@dataclass(frozen=True)
class IssuedCertificate:
    certfile: Path
    keyfile: Path
    certificate_pem: str
    not_valid_after: dt.datetime


def parse_ip_address(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    """Accept a literal address a phone can reach; reject anything else."""

    try:
        address = ipaddress.ip_address(str(value).strip())
    except ValueError as error:
        raise TlsCertificateError(f"Not an IP address: {value!r}") from error
    if address.is_unspecified or address.is_multicast:
        raise TlsCertificateError(f"{address} is not an address a client can connect to")
    return address


def normalize_dns_name(value: str) -> str:
    name = str(value).strip().rstrip(".").casefold()
    labels = name.split(".")
    if not name or len(name) > 253 or not all(_DNS_LABEL.match(label) for label in labels):
        raise TlsCertificateError(f"Not a valid DNS name: {value!r}")
    return name


def issue_self_signed_certificate(
    *,
    certfile: Path,
    keyfile: Path,
    ip_addresses: Sequence[ipaddress.IPv4Address | ipaddress.IPv6Address],
    dns_names: Sequence[str],
    days: int = MAX_VALIDITY_DAYS,
    force: bool = False,
    now: dt.datetime | None = None,
) -> IssuedCertificate:
    """Write a fresh key and certificate; never overwrite unless ``force``.

    The key is created with mode 0600 from its first byte (no window in which a
    default umask leaves it readable) and both files land by an atomic rename,
    so an interrupted run never leaves half a key behind.
    """

    if not ip_addresses and not dns_names:
        raise TlsCertificateError("At least one --ip or --dns is required")
    if not 1 <= days <= MAX_VALIDITY_DAYS:
        raise TlsCertificateError(f"--days must be between 1 and {MAX_VALIDITY_DAYS}")
    if not force:
        existing = [str(path) for path in (certfile, keyfile) if path.exists()]
        if existing:
            raise TlsCertificateError(
                "Refusing to overwrite " + ", ".join(existing) + " (use --force to replace)"
            )

    try:
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
    except ImportError as error:
        raise TlsDependencyMissing(
            "Issuing a certificate needs the optional 'cryptography' package. "
            "Install it with: pip install 'movie-inbox[tls]'"
        ) from error

    key = rsa.generate_private_key(public_exponent=65537, key_size=RSA_KEY_BITS)
    common_name = str(ip_addresses[0]) if ip_addresses else dns_names[0]
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    alternative_names: list[x509.GeneralName] = [x509.IPAddress(ip) for ip in ip_addresses]
    alternative_names.extend(x509.DNSName(dns) for dns in dns_names)
    issued_at = (now or dt.datetime.now(dt.UTC)).replace(microsecond=0)
    # A little slack for a phone whose clock runs a few minutes behind.
    not_before = issued_at - dt.timedelta(minutes=5)
    not_after = issued_at + dt.timedelta(days=days)
    public_key = key.public_key()
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(public_key)
        .serial_number(x509.random_serial_number())
        .not_valid_before(not_before)
        .not_valid_after(not_after)
        .add_extension(x509.SubjectAlternativeName(alternative_names), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                key_encipherment=True,
                content_commitment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=False,
                crl_sign=False,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(public_key), critical=False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(public_key), critical=False
        )
        .sign(key, hashes.SHA256())
    )
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    certificate_pem = certificate.public_bytes(serialization.Encoding.PEM)

    # The key goes first: a certificate without its key is useless, while a key
    # without a certificate is simply reissued on the next run with --force.
    _write_atomically(keyfile, key_pem, mode=0o600)
    _write_atomically(certfile, certificate_pem, mode=0o644)
    return IssuedCertificate(
        certfile=certfile,
        keyfile=keyfile,
        certificate_pem=certificate_pem.decode("ascii"),
        not_valid_after=not_after,
    )


def _write_atomically(path: Path, content: bytes, *, mode: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # mkstemp creates the file 0600 already; it is only widened afterwards, and
    # only for the public certificate.
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary_path, mode)
        os.replace(temporary_path, path)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise
