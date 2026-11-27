"""Retry on LLM rate limits (e.g. Gemini's free tier allows 15 requests per minute)."""
import re
import time
from typing import Callable, TypeVar

import openai

T = TypeVar("T")

# APITimeoutError is a subclass of APIConnectionError.
_TRANSIENT = (openai.RateLimitError, openai.APIConnectionError, openai.InternalServerError)

_RETRY_HINT = re.compile(r"retry in ([\d.]+)s", re.IGNORECASE)


def with_rate_limit_retry(
    fn: Callable[[], T],
    attempts: int = 8,
    default_wait: float = 20.0,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Call fn(); on a 429, a timeout, a dropped connection or a 5xx, wait the provider's suggested
    time (or default_wait) plus a second and try again. Any other error propagates immediately;
    the last transient error is re-raised after `attempts` tries."""
    for attempt in range(attempts):
        try:
            return fn()
        except _TRANSIENT as error:
            if attempt == attempts - 1:
                raise
            hint = _RETRY_HINT.search(str(error))
            sleep((float(hint.group(1)) if hint else default_wait) + 1.0)

    raise AssertionError("unreachable")  # the loop either returns or raises
