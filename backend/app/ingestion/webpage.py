from bs4 import BeautifulSoup
import httpx
from app.core.exceptions import ValidationAppError
from app.core.http import create_async_http_client
from app.core.ssrf import validate_public_http_url

MAX_HTML_BYTES = 2 * 1024 * 1024


async def extract_webpage_text(url: str) -> dict:
    safe_url = validate_public_http_url(url)
    current_url = safe_url

    async with create_async_http_client(timeout=12.0, follow_redirects=False) as client:
        for _ in range(4):
            validate_public_http_url(current_url)
            res = await client.get(
                current_url,
                headers={"User-Agent": "StudyForgeAI-Bot/1.0 (+educational-course-builder)"},
            )
            if res.status_code in {301, 302, 303, 307, 308}:
                loc = res.headers.get("Location")
                if not loc:
                    break
                current_url = str(httpx.URL(current_url).join(loc))
                continue
            break

    if res.status_code >= 400:
        raise ValidationAppError(f"Could not fetch webpage (HTTP {res.status_code}).")
    content_type = (res.headers.get("Content-Type") or "").lower()
    if "text/html" not in content_type and "text/plain" not in content_type:
        raise ValidationAppError("URL must return an HTML or plain text educational page.")
    if len(res.content) > MAX_HTML_BYTES:
        raise ValidationAppError("Webpage exceeds maximum size of 2 MB.")

    soup = BeautifulSoup(res.text, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "footer", "aside"]):
        tag.decompose()

    title = (soup.title.string.strip() if soup.title and soup.title.string else "") or current_url
    main_el = soup.find("article") or soup.find("main") or soup.body or soup
    paragraphs = [p.get_text(" ", strip=True) for p in main_el.find_all(["h1", "h2", "h3", "p", "li"])]
    clean_text = "\n".join(line for line in paragraphs if len(line) > 20).strip()

    if len(clean_text) < 80:
        raise ValidationAppError("Not enough readable educational content found on this webpage.")

    return {
        "canonical_url": current_url,
        "title": title[:200],
        "raw_text": clean_text[:200_000],
    }
