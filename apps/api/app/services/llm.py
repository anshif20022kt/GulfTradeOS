import logging

import httpx

from app.config import get_settings

logger = logging.getLogger("gulftradeos.llm")
settings = get_settings()


def llm_configured() -> bool:
    return bool(settings.openai_api_key.strip())


def complete(instructions: str, user_text: str) -> str | None:
    if not llm_configured():
        return None
    try:
        response = httpx.post(
            f"{settings.openai_base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": settings.openai_model,
                "temperature": 0.1,
                "messages": [
                    {"role": "system", "content": instructions},
                    {"role": "user", "content": user_text},
                ],
            },
            timeout=40,
        )
        response.raise_for_status()
        body = response.json()
        return body["choices"][0]["message"]["content"].strip()
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        logger.warning("Language model call failed: %s", exc.__class__.__name__)
        return None
