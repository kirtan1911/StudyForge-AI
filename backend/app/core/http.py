from functools import lru_cache
import ssl
import certifi
import httpx
import requests
from requests.adapters import HTTPAdapter


@lru_cache
def get_system_ssl_context() -> ssl.SSLContext:
    """Build an SSLContext trusting both the OS root store and certifi CA bundle."""
    ctx = ssl.create_default_context()
    try:
        ctx.load_verify_locations(cafile=certifi.where())
    except Exception:
        pass
    return ctx


class _SystemSSLAdapter(HTTPAdapter):
    """Requests adapter that enforces TLS verification using the OS + certifi root store."""

    def init_poolmanager(self, *args, **kwargs):
        kwargs["ssl_context"] = get_system_ssl_context()
        return super().init_poolmanager(*args, **kwargs)


def create_async_http_client(
    *,
    timeout: float = 15.0,
    follow_redirects: bool = False,
) -> httpx.AsyncClient:
    """Create an httpx.AsyncClient that trusts OS root CAs (e.g. antivirus/proxy roots) and certifi."""
    return httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=follow_redirects,
        verify=get_system_ssl_context(),
    )


def create_sync_requests_session() -> requests.Session:
    """Create a requests.Session that trusts OS root CAs and certifi."""
    session = requests.Session()
    session.mount("https://", _SystemSSLAdapter())
    return session
