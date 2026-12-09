import ipaddress
import socket
from urllib.parse import urlparse
from app.core.exceptions import ValidationAppError

BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "169.254.169.254",
}


def _is_disallowed_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_http_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise ValidationAppError("Only HTTP and HTTPS URLs are permitted.")
    if not parsed.netloc or not parsed.hostname:
        raise ValidationAppError("Invalid URL hostname.")

    hostname = parsed.hostname.lower().rstrip(".")
    if hostname in BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise ValidationAppError("Access to internal or restricted hostnames is blocked.")

    try:
        # Check literal IP first
        if _is_disallowed_ip(hostname):
            raise ValidationAppError("Access to private or loopback IP addresses is blocked.")
    except ValueError:
        pass

    try:
        infos = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise ValidationAppError(f"Could not resolve hostname: {hostname}") from exc

    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            resolved_ip = sockaddr[0].split("%")[0]
            try:
                if _is_disallowed_ip(resolved_ip):
                    raise ValidationAppError("Target URL resolves to a private or restricted network address.")
            except ValueError:
                continue

    return parsed.geturl()
