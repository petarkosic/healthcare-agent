import hashlib
import json
import os
from pathlib import Path
from typing import Type, TypeVar

import openai
from langfuse import observe
from langfuse.openai import OpenAI
from pydantic import BaseModel, ValidationError

from evals.retry import with_rate_limit_retry
from utils import openai_client, LLM_MODEL_NAME

JUDGE_MODEL = os.getenv("JUDGE_MODEL") or LLM_MODEL_NAME  # compose passes "" when unset

def _build_judge_client():
    """The judge can run on a different provider than the app, so it never grades its own work.
    JUDGE_API_KEY (+ optional JUDGE_BASE_URL, JUDGE_MODEL) selects it; without a key the app's
    client is used."""
    api_key = os.getenv("JUDGE_API_KEY")

    if not api_key:
        return openai_client

    return OpenAI(api_key=api_key, base_url=os.getenv("JUDGE_BASE_URL") or None, timeout=60.0, max_retries=1)


judge_client = _build_judge_client()

# Judge verdicts are cached next to the generation fixtures and meant to be
# committed, so the same (model, prompts, schema) always gives the same verdict
# and reruns cost nothing. Set JUDGE_NO_CACHE=1 (or pass pytest --live) to judge live:
# the cached verdict is ignored and replaced by the fresh one.
JUDGE_CACHE_DIR = Path(__file__).parent.parent / "fixtures" / "judge"

V = TypeVar("V", bound=BaseModel)


class JudgeError(Exception):
    """Judge produced unusable output after retry. Distinct from a failing verdict."""


def _cache_enabled() -> bool:
    return os.getenv("JUDGE_NO_CACHE", "").lower() not in {"1", "true", "yes"}


def _cache_path(system_prompt: str, user_prompt: str, verdict_model: Type[V]) -> Path:
    # The verdict schema is part of the key so changing what the judge must
    # return (not just the prompt text) invalidates old entries.
    payload = {
        "model": JUDGE_MODEL,
        "system": system_prompt,
        "user": user_prompt,
        "schema": verdict_model.model_json_schema(),
    }
    blob = json.dumps(payload, sort_keys=True).encode("utf-8")
    return JUDGE_CACHE_DIR / f"{hashlib.sha256(blob).hexdigest()[:16]}.json"


# Some newer models reject temperature=0.0; the first rejection turns it off for the rest of the run.
_send_temperature = True


def _token_limit() -> dict:
    """The app's own (Gemini-compatible) client takes max_tokens; a separate provider's newer models
    take max_completion_tokens, which also covers hidden reasoning tokens, so it gets more room."""
    if judge_client is openai_client:
        return {"max_tokens": 2000}

    return {"max_completion_tokens": 8000}


def _complete(messages: list[dict]):
    global _send_temperature

    args = {
        "model": JUDGE_MODEL,
        "messages": messages,
        "response_format": {"type": "json_object"},
        **_token_limit(),
    }
    if _send_temperature:
        args["temperature"] = 0.0

    try:
        return with_rate_limit_retry(lambda: judge_client.chat.completions.create(**args))
    except openai.BadRequestError as error:
        if _send_temperature and "temperature" in str(error):
            _send_temperature = False

            return _complete(messages)
        raise


@observe(as_type="evaluator")
def run_judge(system_prompt: str, user_prompt: str, verdict_model: Type[V], use_cache: bool = True) -> V:
    cache_path = _cache_path(system_prompt, user_prompt, verdict_model) if use_cache else None

    # JUDGE_NO_CACHE (live mode) skips the read so the judge runs fresh, but the fresh verdict is
    # still written below, replacing any old entry, so later runs can replay it.
    if cache_path is not None and _cache_enabled() and cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            return verdict_model.model_validate(cached["verdict"])
        except (json.JSONDecodeError, KeyError, ValidationError):
            pass  # unreadable entry: fall through and judge live, then overwrite it

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    last_error = None
    for _attempt in range(2):  # one retry on contract failure
        response = _complete(messages)
        raw = response.choices[0].message.content

        try:
            parsed = json.loads(raw)
            verdict = verdict_model.model_validate(parsed)
        except (json.JSONDecodeError, ValidationError) as e:
            last_error = e
            messages.append({"role": "assistant", "content": raw})
            messages.append({
                "role": "user",
                "content": f"Your response failed validation: {e}. "
                           f"Return ONLY corrected JSON matching the required schema.",
            })
            continue

        if cache_path is not None:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            cache_path.write_text(
                json.dumps({"judge_model": JUDGE_MODEL, "verdict": parsed}, indent=2, sort_keys=True),
                encoding="utf-8",
            )

        return verdict

    raise JudgeError(f"Judge output invalid after retry: {last_error}")
