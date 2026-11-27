"""Judge verdict cache: offline, the LLM client is faked."""
import json
from types import SimpleNamespace

import httpx
import openai
import pytest
from pydantic import BaseModel

from evals.judges import base


class Verdict(BaseModel):
    passed: bool


class _FakeClient:
    def __init__(self, passed: bool, reject_temperature: bool = False):
        self.calls = 0
        self.passed = passed
        self.reject_temperature = reject_temperature
        self.kwargs: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls += 1
        self.kwargs.append(kwargs)
        if self.reject_temperature and "temperature" in kwargs:
            request = httpx.Request("POST", "http://llm.example/v1")
            raise openai.BadRequestError(
                "Unsupported value: 'temperature' does not support 0.0 with this model.",
                response=httpx.Response(400, request=request),
                body=None,
            )
        message = SimpleNamespace(content=json.dumps({"passed": self.passed}))

        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


@pytest.fixture
def cache_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(base, "JUDGE_CACHE_DIR", tmp_path)
    monkeypatch.delenv("JUDGE_NO_CACHE", raising=False)

    return tmp_path


def _use_client(monkeypatch, passed: bool) -> _FakeClient:
    client = _FakeClient(passed)
    monkeypatch.setattr(base, "judge_client", client)

    return client


def _judge(**kwargs) -> Verdict:
    return base.run_judge("system", "user", Verdict, **kwargs)


def test_a_verdict_is_written_then_replayed_without_calling_the_llm(cache_dir, monkeypatch):
    client = _use_client(monkeypatch, passed=True)

    assert _judge().passed is True
    assert len(list(cache_dir.glob("*.json"))) == 1

    assert _judge().passed is True
    assert client.calls == 1


def test_live_mode_rejudges_ignoring_an_existing_entry_and_overwrites_it(cache_dir, monkeypatch):
    _use_client(monkeypatch, passed=True)
    _judge()

    monkeypatch.setenv("JUDGE_NO_CACHE", "1")
    client = _use_client(monkeypatch, passed=False)

    assert _judge().passed is False
    assert client.calls == 1

    monkeypatch.delenv("JUDGE_NO_CACHE")
    replay = _use_client(monkeypatch, passed=True)

    assert _judge().passed is False  # the live verdict replaced the old one
    assert replay.calls == 0


def test_live_mode_still_writes_the_verdict_for_later_replay(cache_dir, monkeypatch):
    monkeypatch.setenv("JUDGE_NO_CACHE", "1")
    _use_client(monkeypatch, passed=True)

    _judge()

    assert len(list(cache_dir.glob("*.json"))) == 1


def test_judge_uses_the_app_client_when_no_judge_key_is_set(monkeypatch):
    monkeypatch.delenv("JUDGE_API_KEY", raising=False)

    assert base._build_judge_client() is base.openai_client


def test_judge_gets_its_own_client_when_a_judge_key_is_set(monkeypatch):
    monkeypatch.setenv("JUDGE_API_KEY", "sk-judge")
    monkeypatch.setenv("JUDGE_BASE_URL", "https://judge.example/v1")

    client = base._build_judge_client()

    assert client is not base.openai_client
    assert client.api_key == "sk-judge"
    assert str(client.base_url).startswith("https://judge.example/v1")


def test_a_separate_judge_provider_gets_max_completion_tokens(cache_dir, monkeypatch):
    client = _use_client(monkeypatch, passed=True)  # judge_client is not the app's client

    _judge()

    sent = client.kwargs[0]
    assert "max_completion_tokens" in sent
    assert "max_tokens" not in sent


def test_the_app_client_used_as_judge_keeps_max_tokens(cache_dir, monkeypatch):
    client = _use_client(monkeypatch, passed=True)
    monkeypatch.setattr(base, "openai_client", client)  # judge_client is the app's client

    _judge()

    sent = client.kwargs[0]
    assert sent["max_tokens"] == 2000
    assert "max_completion_tokens" not in sent


def test_a_model_that_rejects_temperature_is_retried_without_it(cache_dir, monkeypatch):
    monkeypatch.setattr(base, "_send_temperature", True)
    client = _FakeClient(passed=True, reject_temperature=True)
    monkeypatch.setattr(base, "judge_client", client)

    assert _judge().passed is True

    assert "temperature" in client.kwargs[0]
    assert "temperature" not in client.kwargs[1]
    assert base._send_temperature is False

    _judge(use_cache=False)  # remembered: no more wasted first attempts

    assert "temperature" not in client.kwargs[2]


def test_use_cache_false_neither_reads_nor_writes(cache_dir, monkeypatch):
    client = _use_client(monkeypatch, passed=True)

    _judge(use_cache=False)
    _judge(use_cache=False)

    assert client.calls == 2
    assert list(cache_dir.glob("*.json")) == []
