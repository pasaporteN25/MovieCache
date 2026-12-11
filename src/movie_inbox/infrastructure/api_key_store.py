"""[X13] The file that holds the external API keys typed in the admin panel.

It lives next to `instance.db` but is not part of it, on purpose: a backup or a
copy of the database must not carry a secret, and `movie-inbox backup` skips
this file by name (`is_api_key_file`). Restoring on another machine means
typing the key again.

The file is created with mode 0600 from the first byte -- the temporary file is
opened with that mode, never widened and narrowed later -- and replaced
atomically, so a crash leaves either the old keys or the new ones, never half
of a file.
"""

from __future__ import annotations

import json
import os
import secrets
from collections.abc import Mapping
from pathlib import Path

from movie_inbox.application.api_key_service import ApiKeyStoreError

API_KEYS_FILENAME = "external-api-keys.json"
API_KEYS_FILE_MODE = 0o600
API_KEYS_FORMAT_VERSION = 1
MAX_API_KEYS_FILE_BYTES = 64 * 1024


def api_keys_path(instance_db: Path | str) -> Path:
    """Where the keys of the instance whose database is `instance_db` live."""

    return Path(instance_db).resolve().parent / API_KEYS_FILENAME


def is_api_key_file(name: str) -> bool:
    """The key file or one of its in-flight temporary copies."""

    return name == API_KEYS_FILENAME or (
        name.startswith(f".{API_KEYS_FILENAME}.") and name.endswith(".tmp")
    )


class FileApiKeyStore:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def read(self) -> dict[str, str]:
        try:
            if self.path.stat().st_size > MAX_API_KEYS_FILE_BYTES:
                raise ApiKeyStoreError("API key file is too large")
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            # Never chain the decoder's error: its message can quote the content.
            raise ApiKeyStoreError("API key file is unreadable") from None
        keys = data.get("keys") if isinstance(data, dict) else None
        if not isinstance(keys, dict):
            raise ApiKeyStoreError("API key file has an unexpected format")
        return {
            str(name): value for name, value in keys.items() if isinstance(value, str) and value
        }

    def write(self, keys: Mapping[str, str]) -> None:
        if not keys:
            # Nothing left to keep: no file at all is the clearest "no secret here".
            try:
                self.path.unlink(missing_ok=True)
            except OSError:
                raise ApiKeyStoreError("Cannot remove the API key file") from None
            self._sync_directory()
            return
        payload = json.dumps(
            {"version": API_KEYS_FORMAT_VERSION, "keys": dict(sorted(keys.items()))},
            ensure_ascii=True,
            indent=2,
        ).encode("ascii")
        temporary = self.path.with_name(f".{self.path.name}.{secrets.token_hex(8)}.tmp")
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
            flags |= getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(temporary, flags, API_KEYS_FILE_MODE)
            try:
                with os.fdopen(descriptor, "wb") as stream:
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
            except BaseException:
                temporary.unlink(missing_ok=True)
                raise
            os.replace(temporary, self.path)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise ApiKeyStoreError("Cannot write the API key file") from None
        self._sync_directory()

    def _sync_directory(self) -> None:
        # Makes the rename durable on POSIX; Windows has no directory fsync.
        if os.name != "posix":
            return
        try:
            descriptor = os.open(self.path.parent, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(descriptor)
        except OSError:
            pass
        finally:
            os.close(descriptor)


__all__ = [
    "API_KEYS_FILENAME",
    "API_KEYS_FILE_MODE",
    "FileApiKeyStore",
    "api_keys_path",
    "is_api_key_file",
]
