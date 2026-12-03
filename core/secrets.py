"""macOS Keychain secret store for Council API keys with in-memory cache."""
import threading
from typing import Dict, Optional

import keyring

SERVICE_NAME = "vbi-council-keys"
_LOCK = threading.Lock()
_CACHE: Dict[str, str] = {}


def get_api_key(provider: str) -> Optional[str]:
    """Read provider API key from in-memory cache or macOS Keychain."""
    with _LOCK:
        if provider in _CACHE:
            return _CACHE[provider] or None
    try:
        val = keyring.get_password(SERVICE_NAME, provider)
    except Exception:
        val = None
    with _LOCK:
        _CACHE[provider] = val or ""
    return val or None


def set_api_key(provider: str, api_key: str) -> bool:
    """Store or delete provider API key in macOS Keychain and update cache."""
    cleaned = api_key.strip()
    try:
        if cleaned:
            keyring.set_password(SERVICE_NAME, provider, cleaned)
        else:
            try:
                keyring.delete_password(SERVICE_NAME, provider)
            except Exception:
                pass
    except Exception:
        # Still keep in-memory for current session if Keychain is unavailable (e.g. headless CI)
        pass
    with _LOCK:
        _CACHE[provider] = cleaned
    return bool(cleaned)


def migrate_plaintext_keys(db) -> int:
    """One-time migration of legacy plaintext council_api_keys from SQLite to Keychain."""
    legacy = db.get_setting("council_api_keys", None)
    if not isinstance(legacy, dict) or not legacy:
        return 0
    migrated = 0
    for provider, key in legacy.items():
        if isinstance(key, str) and key.strip():
            set_api_key(provider, key.strip())
            migrated += 1
    db.set_setting("council_api_keys", {})
    return migrated
