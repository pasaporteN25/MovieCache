"""[X13] External API keys the owner manages from the admin panel.

A key reaches the instance in one of two ways:

- **server**: the operator supplied it outside the app (today the
  `--tmdb-read-access-token-file` flag or its `MOVIE_INBOX_..._FILE` variable,
  which is how Docker secrets arrive). The panel only reports it; it never
  replaces or deletes it, because the next restart would bring it back anyway
  and the operator would not know why their secret stopped applying.
- **stored**: the owner typed it in the panel. It lives in a store the
  infrastructure provides -- a separate file, never `instance.db` -- so a copy
  of the database carries no secret.

No method here returns a key's value to a caller that renders it: `status`
only exposes the last four characters. `effective` exists for the wiring that
builds the source clients, never for a response.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

ORIGIN_SERVER = "server"
ORIGIN_STORED = "stored"
ORIGIN_NONE = "none"

# Below this a hint of four characters would give away too much of the value,
# and no real key of the supported sources is that short.
MIN_API_KEY_LENGTH = 16
MAX_API_KEY_LENGTH = 4096
API_KEY_HINT_LENGTH = 4


@dataclass(frozen=True)
class ApiKeyDefinition:
    name: str
    label: str


# The keys the panel can manage, in display order. A new keyed source adds its
# entry here and its wiring in the web layer; nothing else changes.
KNOWN_API_KEYS: tuple[ApiKeyDefinition, ...] = (ApiKeyDefinition("tmdb", "TMDb"),)


class ApiKeyStoreError(RuntimeError):
    """The store could not be read or written. The message never holds a value."""


class ApiKeyError(ValueError):
    """A rejected request; `reason` is the stable code the API answers with."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class ApiKeyStore(Protocol):
    def read(self) -> dict[str, str]: ...

    def write(self, keys: Mapping[str, str]) -> None: ...


ApiKeyListener = Callable[[str, str], None]


def api_key_hint(value: str) -> str:
    return f"…{value[-API_KEY_HINT_LENGTH:]}" if value else ""


def validated_api_key(value: Any) -> str:
    """The key as it will be stored, or `ApiKeyError("api_key_invalid")`.

    Surrounding whitespace is a copy-and-paste accident and is dropped; inner
    whitespace or anything outside printable ASCII is not part of any real key
    and would break the `Authorization` header it ends up in.
    """

    if not isinstance(value, str):
        raise ApiKeyError("api_key_invalid")
    token = value.strip()
    if not MIN_API_KEY_LENGTH <= len(token) <= MAX_API_KEY_LENGTH:
        raise ApiKeyError("api_key_invalid")
    if any(not ("!" <= character <= "~") for character in token):
        raise ApiKeyError("api_key_invalid")
    return token


class ApiKeyService:
    def __init__(
        self,
        store: ApiKeyStore,
        *,
        server_keys: Mapping[str, str] | None = None,
        definitions: tuple[ApiKeyDefinition, ...] = KNOWN_API_KEYS,
    ) -> None:
        self.store = store
        self.definitions = definitions
        self._known = {definition.name for definition in definitions}
        self._server = {
            name: str(value) for name, value in (server_keys or {}).items() if name and value
        }
        self._listeners: list[ApiKeyListener] = []
        self._lock = threading.Lock()
        try:
            self._stored = {
                name: value for name, value in store.read().items() if name in self._known and value
            }
        except ApiKeyStoreError:
            # An unreadable file must not keep the instance from starting: the
            # keyed source stays off and the owner can save the key again.
            self._stored = {}
            self.load_failed = True
        else:
            self.load_failed = False

    # --- reading -------------------------------------------------------------

    def effective(self, name: str) -> str:
        """The value the source clients should use. Never for a response."""

        return self._server.get(name) or self._stored.get(name, "")

    def origin(self, name: str) -> str:
        if self._server.get(name):
            return ORIGIN_SERVER
        if self._stored.get(name):
            return ORIGIN_STORED
        return ORIGIN_NONE

    def status(self) -> list[dict[str, Any]]:
        return [self.key_status(definition.name) for definition in self.definitions]

    def key_status(self, name: str) -> dict[str, Any]:
        definition = self._definition(name)
        origin = self.origin(name)
        return {
            "name": definition.name,
            "label": definition.label,
            "configured": origin != ORIGIN_NONE,
            "origin": origin,
            "managed_by_server": origin == ORIGIN_SERVER,
            "hint": api_key_hint(self.effective(name)),
        }

    # --- changing ------------------------------------------------------------

    def subscribe(self, listener: ApiKeyListener) -> None:
        """Call `listener(name, effective_value)` after every change."""

        self._listeners.append(listener)

    def set(self, name: str, value: Any) -> dict[str, Any]:
        self._definition(name)
        self._refuse_server_managed(name)
        token = validated_api_key(value)
        with self._lock:
            updated = {**self._stored, name: token}
            self.store.write(updated)
            self._stored = updated
            self._notify(name)
        return self.key_status(name)

    def delete(self, name: str) -> dict[str, Any]:
        self._definition(name)
        self._refuse_server_managed(name)
        with self._lock:
            if name in self._stored:
                updated = {key: value for key, value in self._stored.items() if key != name}
                self.store.write(updated)
                self._stored = updated
                self._notify(name)
        return self.key_status(name)

    # --- internals -----------------------------------------------------------

    def _definition(self, name: str) -> ApiKeyDefinition:
        for definition in self.definitions:
            if definition.name == name:
                return definition
        raise ApiKeyError("api_key_unknown")

    def _refuse_server_managed(self, name: str) -> None:
        if self._server.get(name):
            raise ApiKeyError("api_key_managed_by_server")

    def _notify(self, name: str) -> None:
        value = self.effective(name)
        for listener in self._listeners:
            listener(name, value)


__all__ = [
    "KNOWN_API_KEYS",
    "MAX_API_KEY_LENGTH",
    "MIN_API_KEY_LENGTH",
    "ORIGIN_NONE",
    "ORIGIN_SERVER",
    "ORIGIN_STORED",
    "ApiKeyDefinition",
    "ApiKeyError",
    "ApiKeyService",
    "ApiKeyStore",
    "ApiKeyStoreError",
    "api_key_hint",
    "validated_api_key",
]
