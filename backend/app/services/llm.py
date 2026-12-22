"""Client for the Phoneme AI gateway (OpenAI-compatible).

The gateway runs ONE generation at a time, so this app does the same: a single
semaphore serialises every call, and 429/502 answers are retried with a pause.
"""
import asyncio
import logging

import httpx

from ..config import get_settings
from .text import est_tokens

log = logging.getLogger("planner.llm")

_sem = asyncio.Semaphore(1)


class LLMError(Exception):
    """Raised with a message that is safe to show to the user."""


class WebSearchUnavailable(LLMError):
    pass


def prompt_budget(max_tokens: int) -> int:
    """Tokens left for our own messages after the gateway's hidden text and the answer."""
    s = get_settings()
    return max(400, s.llm_context_tokens - s.llm_overhead_tokens - min(max_tokens, s.llm_output_tokens) - 40)


def messages_tokens(messages: list[dict]) -> int:
    return sum(est_tokens(m["content"]) + 6 for m in messages)


async def list_models() -> list[str]:
    s = get_settings()
    if not s.phoneme_api_key:
        return []
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.get(f"{s.phoneme_api_base}/models", headers={"Authorization": f"Bearer {s.phoneme_api_key}"})
        r.raise_for_status()
        return [m["id"] for m in r.json().get("data", [])]
    except Exception:  # noqa: BLE001
        log.exception("Could not list models")
        return []


async def chat(
    messages: list[dict],
    *,
    max_tokens: int = 400,
    temperature: float = 0.4,
    web_search: bool = False,
) -> str:
    s = get_settings()
    if not s.phoneme_api_key:
        raise LLMError("The AI key is not configured on the server. Ask the administrator.")
    body = {
        "model": s.llm_model,
        "messages": messages,
        "stream": False,
        "max_tokens": min(max_tokens, s.llm_output_tokens),
        "temperature": temperature,
    }
    if web_search:
        body["web_search"] = True
    headers = {"Authorization": f"Bearer {s.phoneme_api_key}"}
    url = f"{s.phoneme_api_base}/chat/completions"

    delay = 4
    async with _sem:
        for attempt in range(7):
            try:
                async with httpx.AsyncClient(timeout=s.llm_timeout) as client:
                    r = await client.post(url, headers=headers, json=body)
            except httpx.TimeoutException:
                raise LLMError("The AI took too long to answer. Please try again.") from None
            except httpx.HTTPError:
                log.exception("AI gateway unreachable")
                if attempt < 2:
                    await asyncio.sleep(delay)
                    continue
                raise LLMError("The AI service cannot be reached right now. Please try again shortly.") from None

            if r.status_code in (429, 502, 503, 504):
                log.warning("AI gateway busy (%s), retry %s", r.status_code, attempt + 1)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30)
                continue
            if r.status_code == 403 and web_search:
                raise WebSearchUnavailable("Web search is not enabled for this key.")
            if r.status_code != 200:
                log.error("AI gateway returned %s: %s", r.status_code, r.text[:300])
                raise LLMError(f"The AI service returned an error ({r.status_code}).")
            try:
                text = r.json()["choices"][0]["message"]["content"] or ""
            except (KeyError, IndexError, ValueError):
                raise LLMError("The AI service sent an answer this app could not read.") from None
            return text.strip()
    raise LLMError("The AI service is busy. Please try again in a minute.")


async def ask(system: str, user: str, *, max_tokens: int = 400, temperature: float = 0.4, web_search: bool = False) -> str:
    return await chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user}],
        max_tokens=max_tokens,
        temperature=temperature,
        web_search=web_search,
    )
