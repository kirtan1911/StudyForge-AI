import asyncio
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple
import httpx
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.core.http import create_async_http_client
from app.models.community_ai import AIUsage

logger = logging.getLogger("studyforge.ai")


def _record_usage(
    db: Optional[Session],
    user_id: Optional[str],
    course_id: Optional[str],
    provider: str,
    model: str,
    operation: str,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: int,
) -> None:
    if not db or not user_id:
        return
    try:
        db.add(
            AIUsage(
                user_id=user_id,
                course_id=course_id,
                provider=provider,
                model=model,
                operation=operation,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens,
                latency_ms=latency_ms,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Failed to record AI usage telemetry")


def _extract_json_block(raw: str) -> Any:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    return json.loads(text)


class AIService:
    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    @property
    def active_provider(self) -> str:
        provider = self.settings.AI_PROVIDER.lower().strip()
        if provider == "openai_compatible" and self.settings.AI_API_KEY:
            return "openai_compatible"
        if provider == "gemini" and self.settings.GEMINI_API_KEY:
            return "gemini"
        if provider == "ollama":
            return "ollama"
        return "mock"

    @property
    def active_model(self) -> str:
        p = self.active_provider
        if p == "openai_compatible":
            return self.settings.AI_MODEL
        if p == "gemini":
            return self.settings.GEMINI_MODEL
        if p == "ollama":
            return self.settings.OLLAMA_MODEL
        return "studyforge-dev-mock-v1"

    async def complete_text(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        operation: str = "general",
        db: Optional[Session] = None,
        user_id: Optional[str] = None,
        course_id: Optional[str] = None,
        json_mode: bool = False,
    ) -> Tuple[str, bool]:
        """Returns (response_text, is_mock). Retries transient network/5xx errors up to 2 times."""
        provider = self.active_provider
        model = self.active_model
        if provider == "mock":
            return "", True

        started = time.perf_counter()
        last_err: Optional[Exception] = None
        for attempt in range(3):
            try:
                text, p_tok, c_tok = await self._dispatch_completion(
                    provider, model, system_prompt, user_prompt, json_mode
                )
                latency = int((time.perf_counter() - started) * 1000)
                _record_usage(db, user_id, course_id, provider, model, operation, p_tok, c_tok, latency)
                return text, False
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if status in {400, 401, 403, 404, 422}:
                    raise AppError(
                        f"AI provider rejected the request (HTTP {status}). Check API configuration.",
                        code="AI_PROVIDER_ERROR",
                        status_code=502,
                    ) from exc
                last_err = exc
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_err = exc

            if attempt < 2:
                await asyncio.sleep(0.8 * (2**attempt))

        raise AppError(
            "AI provider is temporarily unavailable. You can retry the operation.",
            code="AI_UNAVAILABLE",
            status_code=503,
        ) from last_err

    async def _dispatch_completion(
        self,
        provider: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool,
    ) -> Tuple[str, int, int]:
        async with create_async_http_client(timeout=45.0) as client:
            if provider == "openai_compatible":
                body: Dict[str, Any] = {
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.3,
                }
                if json_mode:
                    body["response_format"] = {"type": "json_object"}
                res = await client.post(
                    f"{self.settings.AI_BASE_URL.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {self.settings.AI_API_KEY}"},
                    json=body,
                )
                res.raise_for_status()
                payload = res.json()
                text = payload["choices"][0]["message"]["content"]
                usage = payload.get("usage", {})
                return text, int(usage.get("prompt_tokens", 0)), int(usage.get("completion_tokens", 0))

            if provider == "gemini":
                res = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    params={"key": self.settings.GEMINI_API_KEY},
                    json={
                        "systemInstruction": {"parts": [{"text": system_prompt}]},
                        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                        "generationConfig": {
                            "temperature": 0.3,
                            "maxOutputTokens": 16384,
                            **(
                                {"responseMimeType": "application/json"}
                                if json_mode
                                else {}
                            ),
                        },
                    },
                )
                res.raise_for_status()
                payload = res.json()
                text = payload["candidates"][0]["content"]["parts"][0]["text"]
                meta = payload.get("usageMetadata", {})
                return (
                    text,
                    int(meta.get("promptTokenCount", 0)),
                    int(meta.get("candidatesTokenCount", 0)),
                )

            if provider == "ollama":
                res = await client.post(
                    f"{self.settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat",
                    json={
                        "model": model,
                        "stream": False,
                        "format": "json" if json_mode else None,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                    },
                )
                res.raise_for_status()
                payload = res.json()
                text = payload["message"]["content"]
                return text, int(payload.get("prompt_eval_count", 0)), int(payload.get("eval_count", 0))

        raise AppError("Unsupported AI provider.", code="AI_CONFIG_ERROR", status_code=500)

    def log_mock_usage(
        self,
        db: Optional[Session],
        user_id: Optional[str],
        course_id: Optional[str],
        operation: str,
        prompt_text: str,
        output_text: str,
    ) -> None:
        p_tokens = max(1, len(prompt_text.split()))
        c_tokens = max(1, len(output_text.split()))
        _record_usage(
            db,
            user_id,
            course_id,
            "mock",
            "studyforge-dev-mock-v1",
            operation,
            p_tokens,
            c_tokens,
            12,
        )

    async def evaluate_subjective_answer(
        self,
        question_prompt: str,
        expected_answer: str,
        rubric: str,
        user_answer: str,
        db: Optional[Session] = None,
        user_id: Optional[str] = None,
        course_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        if not user_answer.strip():
            return {
                "score_ratio": 0.0,
                "is_correct": False,
                "feedback": "No answer was submitted.",
            }

        if self.active_provider != "mock":
            sys_prompt = (
                "You are a strict, fair educational evaluator. Return ONLY valid JSON with keys "
                '"score_ratio" (float 0.0 to 1.0), "is_correct" (bool, true if score_ratio >= 0.65), '
                'and "feedback" (concise explanation referencing the rubric).'
            )
            usr_prompt = (
                f"Question: {question_prompt}\n"
                f"Reference Answer: {expected_answer}\n"
                f"Rubric: {rubric}\n"
                f"Student Answer: {user_answer}"
            )
            raw, _ = await self.complete_text(
                sys_prompt,
                usr_prompt,
                operation="quiz_eval",
                db=db,
                user_id=user_id,
                course_id=course_id,
                json_mode=True,
            )
            try:
                parsed = _extract_json_block(raw)
                ratio = max(0.0, min(1.0, float(parsed.get("score_ratio", 0.0))))
                return {
                    "score_ratio": round(ratio, 2),
                    "is_correct": bool(parsed.get("is_correct", ratio >= 0.65)),
                    "feedback": str(parsed.get("feedback", "Evaluated against rubric.")),
                }
            except Exception:
                pass

        # Deterministic rubric keyword overlap fallback (also used in development mock mode)
        ref_tokens = {
            w.lower()
            for w in re.findall(r"[A-Za-z0-9]{4,}", f"{expected_answer} {rubric}")
        }
        ans_tokens = {w.lower() for w in re.findall(r"[A-Za-z0-9]{4,}", user_answer)}
        if not ref_tokens:
            ratio = 1.0 if len(user_answer.strip()) >= 12 else 0.3
        else:
            overlap = len(ref_tokens & ans_tokens)
            ratio = min(1.0, round(overlap / max(1, min(len(ref_tokens), 5)), 2))
        is_ok = ratio >= 0.55
        feedback = (
            f"Rubric evaluation ({int(ratio * 100)}% match): "
            + (
                "Your explanation captures the core concept accurately."
                if is_ok
                else f"Review key ideas around: {expected_answer[:160]}"
            )
        )
        self.log_mock_usage(db, user_id, course_id, "quiz_eval", user_answer, feedback)
        return {"score_ratio": ratio, "is_correct": is_ok, "feedback": feedback}
