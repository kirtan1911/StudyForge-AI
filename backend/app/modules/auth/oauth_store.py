import hashlib
import hmac
import secrets
import threading
import time
from typing import Dict, Optional, Tuple


class OAuthStateStore:
    """Thread-safe single-use signed OAuth state and short-lived exchange-code store."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._states: Dict[str, Tuple[str, float]] = {}
        self._exchange_codes: Dict[str, Tuple[str, float]] = {}

    def _prune(self, now: float) -> None:
        expired_states = [k for k, (_, exp) in self._states.items() if exp <= now]
        for k in expired_states:
            self._states.pop(k, None)
        expired_codes = [k for k, (_, exp) in self._exchange_codes.items() if exp <= now]
        for k in expired_codes:
            self._exchange_codes.pop(k, None)

    def issue_state(self, provider: str, secret_key: str, ttl_seconds: int = 600) -> str:
        nonce = secrets.token_urlsafe(24)
        ts = int(time.time())
        sig = hmac.new(
            secret_key.encode("utf-8"),
            f"{provider}:{nonce}:{ts}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:24]
        with self._lock:
            now = time.time()
            self._prune(now)
            self._states[nonce] = (provider, now + ttl_seconds)
        return f"{nonce}.{ts}.{sig}"

    def verify_and_consume_state(
        self,
        provider: str,
        state: str,
        secret_key: str,
        cookie_state: Optional[str] = None,
    ) -> bool:
        if not state:
            return False
        if cookie_state and not hmac.compare_digest(state, cookie_state):
            return False

        parts = state.split(".")
        if len(parts) != 3:
            return False
        nonce, ts_str, sig = parts
        try:
            ts = int(ts_str)
        except ValueError:
            return False

        now = time.time()
        if ts > now + 30 or (now - ts) > 600:
            return False

        expected_sig = hmac.new(
            secret_key.encode("utf-8"),
            f"{provider}:{nonce}:{ts}".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:24]
        if not hmac.compare_digest(sig, expected_sig):
            return False

        with self._lock:
            self._prune(now)
            entry = self._states.pop(nonce, None)
        if not entry:
            return False
        stored_provider, exp = entry
        return stored_provider == provider and exp > now

    def issue_exchange_code(self, user_id: str, ttl_seconds: int = 90) -> str:
        code = secrets.token_urlsafe(32)
        with self._lock:
            now = time.time()
            self._prune(now)
            self._exchange_codes[code] = (user_id, now + ttl_seconds)
        return code

    def consume_exchange_code(self, code: str) -> Optional[str]:
        if not code:
            return None
        with self._lock:
            now = time.time()
            self._prune(now)
            entry = self._exchange_codes.pop(code, None)
        if not entry:
            return None
        user_id, exp = entry
        return user_id if exp > now else None


oauth_store = OAuthStateStore()
