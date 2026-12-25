import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse
import httpx
from youtube_transcript_api import YouTubeTranscriptApi
from app.core.exceptions import ValidationAppError
from app.core.http import create_async_http_client, create_sync_requests_session

YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
}

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
PLAYLIST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,64}$")


@dataclass
class YouTubeInspectResult:
    source_type: str  # "youtube_video" | "youtube_playlist"
    canonical_url: str
    video_id: Optional[str]
    playlist_id: Optional[str]
    title: str
    author_or_channel: str
    thumbnail_url: Optional[str]
    duration_seconds: Optional[int]
    transcript_available: bool
    transcript_notice: str
    raw_text: str
    transcript_segments: List[Dict[str, Any]] = field(default_factory=list)


def parse_youtube_url(url: str) -> Dict[str, Optional[str]]:
    raw = url.strip()
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"}:
        raise ValidationAppError("YouTube URL must start with http:// or https://.")
    host = (parsed.hostname or "").lower()
    if host not in YOUTUBE_HOSTS:
        raise ValidationAppError("Please enter a valid youtube.com or youtu.be URL.")

    qs = parse_qs(parsed.query)
    video_id: Optional[str] = None
    playlist_id: Optional[str] = None

    if "list" in qs and qs["list"]:
        cand = qs["list"][0]
        if PLAYLIST_ID_RE.match(cand):
            playlist_id = cand

    if "youtu.be" in host:
        seg = parsed.path.strip("/").split("/")[0]
        if seg and VIDEO_ID_RE.match(seg):
            video_id = seg
    else:
        if parsed.path == "/watch" and "v" in qs and qs["v"]:
            cand = qs["v"][0]
            if VIDEO_ID_RE.match(cand):
                video_id = cand
        elif parsed.path.startswith(("/shorts/", "/live/", "/embed/")):
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) >= 2 and VIDEO_ID_RE.match(parts[1]):
                video_id = parts[1]

    if not video_id and not playlist_id:
        raise ValidationAppError("Could not detect a valid YouTube video or playlist ID in this URL.")

    source_type = "youtube_playlist" if (playlist_id and (parsed.path == "/playlist" or not video_id)) else "youtube_video"
    if playlist_id and video_id and "list" in qs:
        source_type = "youtube_playlist" if parsed.path == "/playlist" else "youtube_video"

    if source_type == "youtube_playlist":
        canonical = f"https://www.youtube.com/playlist?list={playlist_id}"
    else:
        canonical = f"https://www.youtube.com/watch?v={video_id}"

    return {
        "source_type": source_type,
        "video_id": video_id,
        "playlist_id": playlist_id,
        "canonical_url": canonical,
    }


def _fetch_transcript_segments(video_id: str) -> List[Dict[str, Any]]:
    try:
        api = YouTubeTranscriptApi(http_client=create_sync_requests_session())
        try:
            fetched = api.fetch(video_id, languages=["en", "en-US", "en-GB", "hi"])
        except Exception:
            transcript_list = list(api.list(video_id))
            if not transcript_list:
                return []
            fetched = transcript_list[0].fetch()
        segments: List[Dict[str, Any]] = []
        for entry in fetched:
            text = (getattr(entry, "text", None) or (entry.get("text") if isinstance(entry, dict) else "") or "").strip()
            start = getattr(entry, "start", None) if not isinstance(entry, dict) else entry.get("start", 0)
            dur = getattr(entry, "duration", None) if not isinstance(entry, dict) else entry.get("duration", 0)
            if text:
                segments.append(
                    {
                        "start_sec": int(float(start or 0)),
                        "duration_sec": max(1, int(float(dur or 1))),
                        "text": " ".join(text.split()),
                    }
                )
        return segments
    except Exception:
        return []


async def inspect_youtube_source(url: str) -> YouTubeInspectResult:
    parsed = parse_youtube_url(url)
    source_type = parsed["source_type"] or "youtube_video"
    video_id = parsed["video_id"]
    playlist_id = parsed["playlist_id"]
    canonical = parsed["canonical_url"] or url.strip()

    title = f"YouTube {'Playlist' if source_type == 'youtube_playlist' else 'Video'}"
    author = "YouTube Creator"
    thumbnail = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg" if video_id else None

    oembed_url = "https://www.youtube.com/oembed"
    try:
        async with create_async_http_client(timeout=10.0) as client:
            res = await client.get(oembed_url, params={"url": canonical, "format": "json"})
            if res.status_code in {401, 403, 404}:
                raise ValidationAppError(
                    "This YouTube video or playlist is private, unavailable, or restricted."
                )
            if res.status_code == 200:
                meta = res.json()
                title = meta.get("title") or title
                author = meta.get("author_name") or author
                thumbnail = meta.get("thumbnail_url") or thumbnail
    except ValidationAppError:
        raise
    except Exception:
        # Offline / restricted network fallback only preserves public URL identifier without fabricating private data
        if video_id:
            title = f"YouTube Video ({video_id})"
        elif playlist_id:
            title = f"YouTube Playlist ({playlist_id})"

    segments: List[Dict[str, Any]] = []
    duration_sec: Optional[int] = None
    if video_id:
        segments = _fetch_transcript_segments(video_id)
        if segments:
            last = segments[-1]
            duration_sec = int(last["start_sec"]) + int(last["duration_sec"])

        if not duration_sec:
            try:
                async with create_async_http_client(timeout=8.0) as client:
                    watch_res = await client.get(
                        canonical,
                        headers={"Accept-Language": "en-US,en;q=0.9"},
                        follow_redirects=True,
                    )
                    if watch_res.status_code == 200:
                        html = watch_res.text
                        m_len = re.search(r'"lengthSeconds"\s*:\s*"(\d+)"', html)
                        m_ms = re.search(r'"approxDurationMs"\s*:\s*"(\d+)"', html)
                        if m_len:
                            val = int(m_len.group(1))
                            if val > 0:
                                duration_sec = val
                        elif m_ms:
                            val = int(int(m_ms.group(1)) / 1000)
                            if val > 0:
                                duration_sec = val
            except Exception:
                pass

    if segments:
        raw_text = "\n".join(seg["text"] for seg in segments)
        transcript_available = True
        notice = f"Retrieved {len(segments)} timestamped transcript segments."
    else:
        raw_text = ""
        transcript_available = False
        notice = (
            "Public captions were not accessible for this source. "
            "You can paste transcript notes below or generate a structured syllabus from public metadata (timestamps will not be fabricated)."
        )

    return YouTubeInspectResult(
        source_type=source_type,
        canonical_url=canonical,
        video_id=video_id,
        playlist_id=playlist_id,
        title=title,
        author_or_channel=author,
        thumbnail_url=thumbnail,
        duration_seconds=duration_sec,
        transcript_available=transcript_available,
        transcript_notice=notice,
        raw_text=raw_text,
        transcript_segments=segments,
    )
