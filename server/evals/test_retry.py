import httpx
import openai
import pytest

from evals.retry import with_rate_limit_retry


def _rate_limit_error(message="quota exceeded. Please retry in 6.4s."):
    request = httpx.Request("POST", "http://llm.example/v1")
    return openai.RateLimitError(message, response=httpx.Response(429, request=request), body=None)


class _Flaky:
    def __init__(self, failures, error=None):
        self.calls = 0
        self.failures = failures
        self.error = error or _rate_limit_error()

    def __call__(self):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error
        return "ok"


def test_returns_result_without_waiting_when_no_error():
    waits = []

    assert with_rate_limit_retry(lambda: "ok", sleep=waits.append) == "ok"
    assert waits == []


def test_retries_after_rate_limit_and_waits_the_suggested_time_plus_a_second():
    flaky, waits = _Flaky(failures=2), []

    assert with_rate_limit_retry(flaky, sleep=waits.append) == "ok"
    assert flaky.calls == 3
    assert waits == [7.4, 7.4]


def test_uses_default_wait_when_the_message_has_no_retry_hint():
    flaky, waits = _Flaky(failures=1, error=_rate_limit_error("quota exceeded")), []

    with_rate_limit_retry(flaky, default_wait=20.0, sleep=waits.append)

    assert waits == [21.0]


def test_gives_up_and_raises_after_the_last_attempt():
    flaky, waits = _Flaky(failures=99), []

    with pytest.raises(openai.RateLimitError):
        with_rate_limit_retry(flaky, attempts=3, sleep=waits.append)

    assert flaky.calls == 3
    assert len(waits) == 2


def test_retries_after_a_timeout_and_waits_the_default_time():
    timeout = openai.APITimeoutError(request=httpx.Request("POST", "http://llm.example/v1"))
    flaky, waits = _Flaky(failures=1, error=timeout), []

    assert with_rate_limit_retry(flaky, default_wait=20.0, sleep=waits.append) == "ok"
    assert waits == [21.0]


def test_retries_after_a_connection_error_or_server_overload():
    request = httpx.Request("POST", "http://llm.example/v1")
    errors = [
        openai.APIConnectionError(request=request),
        openai.InternalServerError("overloaded", response=httpx.Response(503, request=request), body=None),
    ]

    for error in errors:
        flaky = _Flaky(failures=1, error=error)

        assert with_rate_limit_retry(flaky, sleep=lambda s: None) == "ok"
        assert flaky.calls == 2


def test_other_errors_are_not_retried():
    calls = []

    def boom():
        calls.append(1)
        raise ValueError("not a rate limit")

    with pytest.raises(ValueError):
        with_rate_limit_retry(boom, sleep=lambda s: None)

    assert calls == [1]
