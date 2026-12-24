"""One denylist for credential-like keys in imported device material.

Keys are normalized (case and separators removed) so ``auth_token`` and
``private-key`` match too. This is a denylist, not a proof that imported
material has no secrets.
"""

from __future__ import annotations

import re
from typing import Any

_EXACT = frozenset({'token', 'authorization', 'auth', 'pin', 'psk'})
_WORDS = (
    'password',
    'passwd',
    'secret',
    'credential',
    'authtoken',
    'accesstoken',
    'refreshtoken',
    'privatekey',
    'apikey',
    'wifipassphrase',
)


def is_credential_key(key: Any) -> bool:
    normalized = re.sub(r'[^a-z0-9]', '', str(key).lower())
    return normalized in _EXACT or any(word in normalized for word in _WORDS)


def has_credential_key(value: Any) -> bool:
    """True if any dict key at any depth of ``value`` looks like a credential."""
    todo = [value]
    while todo:
        item = todo.pop()
        if isinstance(item, dict):
            if any(is_credential_key(key) for key in item):
                return True
            todo.extend(item.values())
        elif isinstance(item, list):
            todo.extend(item)
    return False
