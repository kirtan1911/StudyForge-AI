import hashlib
import math
import re
from typing import Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from app.models.community_ai import DocumentChunk
from app.models.course import Course, Lesson, LessonContent

EMBED_DIM = 64


def compute_local_embedding(text: str) -> List[float]:
    """Deterministic normalized 64-dim hashed bag-of-ngrams embedding for offline/mock RAG."""
    vec = [0.0] * EMBED_DIM
    tokens = re.findall(r"[a-z0-9]{2,}", text.lower())
    if not tokens:
        return vec
    for idx, tok in enumerate(tokens):
        h = hashlib.sha256(tok.encode("utf-8")).digest()
        bucket = int.from_bytes(h[:2], "big") % EMBED_DIM
        sign = 1.0 if (h[2] % 2 == 0) else -1.0
        vec[bucket] += sign
        if idx + 1 < len(tokens):
            bigram = f"{tok}_{tokens[idx + 1]}"
            hb = hashlib.sha256(bigram.encode("utf-8")).digest()
            b_bucket = int.from_bytes(hb[:2], "big") % EMBED_DIM
            vec[b_bucket] += 0.6 if (hb[2] % 2 == 0) else -0.6

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0:
        vec = [round(v / norm, 6) for v in vec]
    return vec


def cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0 or nb == 0:
        return 0.0
    return dot / (na * nb)


def chunk_text(text: str, max_chars: int = 600, overlap: int = 100) -> List[str]:
    clean = " ".join(text.split())
    if not clean:
        return []
    chunks: List[str] = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + max_chars)
        if end < len(clean):
            space_idx = clean.rfind(" ", start + max_chars // 2, end)
            if space_idx > start:
                end = space_idx
        chunks.append(clean[start:end].strip())
        if end >= len(clean):
            break
        start = max(start + 1, end - overlap)
    return chunks


def index_course_chunks(db: Session, course: Course) -> int:
    db.query(DocumentChunk).filter(DocumentChunk.course_id == course.id).delete()
    lessons = db.query(Lesson).filter(Lesson.course_id == course.id).order_by(Lesson.order_index).all()
    chunk_idx = 0
    for lesson in lessons:
        content = db.query(LessonContent).filter(LessonContent.lesson_id == lesson.id).first()
        parts = [lesson.title, lesson.summary]
        if content:
            parts.extend([content.simple_explanation, content.detailed_explanation])
            parts.extend(content.key_takeaways or [])
        combined = "\n".join(p for p in parts if p)
        for piece in chunk_text(combined):
            db.add(
                DocumentChunk(
                    course_id=course.id,
                    lesson_id=lesson.id,
                    chunk_index=chunk_idx,
                    content=piece,
                    source_label=f"Lesson {lesson.order_index}: {lesson.title}",
                    timestamp_sec=lesson.source_start_sec,
                    embedding_json=compute_local_embedding(piece),
                )
            )
            chunk_idx += 1
    db.commit()
    return chunk_idx


def retrieve_relevant_chunks(
    db: Session,
    course_id: str,
    query: str,
    lesson_id: Optional[str] = None,
    top_k: int = 4,
) -> List[Dict]:
    q_vec = compute_local_embedding(query)
    q_terms = {w.lower() for w in re.findall(r"[a-z0-9]{3,}", query)}
    rows = db.query(DocumentChunk).filter(DocumentChunk.course_id == course_id).all()
    scored: List[Tuple[float, DocumentChunk]] = []
    for row in rows:
        sim = cosine_similarity(q_vec, row.embedding_json or [])
        lex_hits = sum(1 for t in q_terms if t in row.content.lower())
        lesson_boost = 0.25 if (lesson_id and row.lesson_id == lesson_id) else 0.0
        score = sim + (0.08 * lex_hits) + lesson_boost
        scored.append((score, row))

    scored.sort(key=lambda item: item[0], reverse=True)
    results = []
    for score, chunk in scored[:top_k]:
        results.append(
            {
                "chunk_id": chunk.id,
                "lesson_id": chunk.lesson_id,
                "source_label": chunk.source_label,
                "timestamp_sec": chunk.timestamp_sec,
                "snippet": chunk.content[:280],
                "content": chunk.content,
                "score": round(score, 4),
            }
        )
    return results
