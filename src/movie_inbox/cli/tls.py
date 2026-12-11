"""Issue the self-signed certificate for serving HTTPS on a home network.

``movie-inbox tls init --ip 192.168.1.50`` does what docs/deployment.md used to
ask of openssl: a key readable only by its owner, a certificate whose
subjectAltName names the address the phone connects to, and the pin the phone
will check -- derived by the same code ``serve`` uses, never a second copy.
"""

from __future__ import annotations

import argparse
import ipaddress
import shlex
import sys
from pathlib import Path
from typing import TypeVar

from movie_inbox.domain.pairing import certificate_pin_from_pem
from movie_inbox.infrastructure.tls_certificate import (
    MAX_VALIDITY_DAYS,
    TlsCertificateError,
    TlsDependencyMissing,
    issue_self_signed_certificate,
    normalize_dns_name,
    parse_ip_address,
)

DEFAULT_CERTFILE = Path("tls") / "lan.crt"
DEFAULT_KEYFILE = Path("tls") / "lan.key"
DEFAULT_PORT = 8765

T = TypeVar("T")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="movie-inbox tls",
        description="Manage the certificate this instance serves HTTPS with.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser(
        "init",
        help="Issue a self-signed certificate for a home network, without openssl.",
        description=(
            "Issue a self-signed certificate and its private key for serving HTTPS "
            "on a local network, and print the pin a phone checks when pairing."
        ),
    )
    init.add_argument(
        "--ip",
        action="append",
        default=[],
        metavar="ADDRESS",
        help="IP address clients connect to, for example 192.168.1.50. Repeatable.",
    )
    init.add_argument(
        "--dns",
        action="append",
        default=[],
        metavar="NAME",
        help="Host name clients connect to, for example casa.local. Repeatable.",
    )
    init.add_argument(
        "--localhost",
        action="store_true",
        help="Also cover localhost and 127.0.0.1, for a browser on the server itself.",
    )
    init.add_argument(
        "--certfile",
        type=Path,
        default=DEFAULT_CERTFILE,
        help=f"Where to write the PEM certificate (default: {DEFAULT_CERTFILE}).",
    )
    init.add_argument(
        "--keyfile",
        type=Path,
        default=DEFAULT_KEYFILE,
        help=f"Where to write the PEM private key, mode 0600 (default: {DEFAULT_KEYFILE}).",
    )
    init.add_argument(
        "--days",
        type=int,
        default=MAX_VALIDITY_DAYS,
        help=f"Validity in days, at most {MAX_VALIDITY_DAYS} (default).",
    )
    init.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Port for the suggested serve command (default: {DEFAULT_PORT}).",
    )
    init.add_argument(
        "--force",
        action="store_true",
        help="Replace existing files. The pin changes: paired phones must pair again.",
    )
    args = parser.parse_args(argv)
    return _init(args)


def _init(args: argparse.Namespace) -> int:
    try:
        addresses = _unique([parse_ip_address(value) for value in args.ip])
        names = _unique([normalize_dns_name(value) for value in args.dns])
        if args.localhost:
            addresses = _unique([*addresses, parse_ip_address("127.0.0.1")])
            names = _unique([*names, "localhost"])
        issued = issue_self_signed_certificate(
            certfile=args.certfile,
            keyfile=args.keyfile,
            ip_addresses=addresses,
            dns_names=names,
            days=args.days,
            force=args.force,
        )
    except TlsDependencyMissing as error:
        print(str(error), file=sys.stderr)
        return 2
    except TlsCertificateError as error:
        print(f"Cannot issue the certificate: {error}", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"Cannot write the certificate: {error}", file=sys.stderr)
        return 2

    pin = certificate_pin_from_pem(issued.certificate_pem)
    certfile = issued.certfile.resolve()
    keyfile = issued.keyfile.resolve()
    host = addresses[0] if addresses else names[0]
    host_text = f"[{host}]" if isinstance(host, ipaddress.IPv6Address) else str(host)
    covered = [str(address) for address in addresses] + list(names)
    print(f"Certificate: {certfile}")
    print(f"Private key: {keyfile} (mode 0600)")
    print(f"Covers:      {', '.join(covered)}")
    print(f"Valid until: {issued.not_valid_after:%Y-%m-%d} -- reissuing changes the pin.")
    print(f"SPKI pin:    {pin}")
    print()
    print("Serve it (the pin is derived from the certificate, nothing to copy):")
    print(
        "  movie-inbox serve <catalog> --host 0.0.0.0 "
        f"--port {args.port} "
        f"--public-origin https://{host_text}:{args.port} "
        f"--ssl-certfile {shlex.quote(str(certfile))} "
        f"--ssl-keyfile {shlex.quote(str(keyfile))}"
    )
    print()
    print("In Docker, set in .env instead of editing compose.yaml:")
    print(f"  MOVIE_INBOX_SSL_CERTFILE={certfile}")
    print(f"  MOVIE_INBOX_SSL_KEYFILE={keyfile}")
    return 0


def _unique(values: list[T]) -> list[T]:
    return list(dict.fromkeys(values))


if __name__ == "__main__":  # pragma: no cover - manual entry point
    raise SystemExit(main())
