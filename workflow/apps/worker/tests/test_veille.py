"""Unit tests for the veille workflow logic, with the Agents SDK mocked."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from mistralai import agents

from worker.workflows.veille import (
    VeilleInput,
    build_prompt,
    notify_telegram,
    run_veille_agent,
    split_message,
)

SESSION_KWARGS = {"session_id": "s", "turn_id": "t", "cursor": "c"}
JOB = "veille-2026-12-21"
DAY = "2026-12-21"


def make_session(state):
    session = MagicMock()
    session.run = AsyncMock(return_value=state)
    session.cancel = AsyncMock()
    return session


def make_agent(session):
    agent = MagicMock()
    agent.start_session = AsyncMock(return_value=session)
    return agent


@pytest.mark.asyncio
async def test_nominal_report():
    session = make_session(agents.Completed(**SESSION_KWARGS, text="rapport du jour", output=None))
    agent = make_agent(session)
    with patch("mistralai.agents.Agent.load_from", return_value=agent) as load_from:
        report = await run_veille_agent(JOB, DAY, 10)
    assert report == "rapport du jour"
    assert load_from.call_args.kwargs["agent_name"] == "veille-agent"
    agent.start_session.assert_awaited_once_with(idempotency_key=JOB)
    assert session.run.call_args.kwargs["idempotency_key"] == f"{JOB}:report"
    session.cancel.assert_awaited_once()


@pytest.mark.asyncio
async def test_running_turn_raises():
    session = make_session(agents.Running(**SESSION_KWARGS, text=None))
    agent = make_agent(session)
    with patch("mistralai.agents.Agent.load_from", return_value=agent):
        with pytest.raises(RuntimeError, match="more than"):
            await run_veille_agent(JOB, DAY, 10)
    assert session.cancel.await_count == 3


@pytest.mark.asyncio
async def test_empty_report_raises():
    session = make_session(agents.Completed(**SESSION_KWARGS, text="", output=None))
    agent = make_agent(session)
    with patch("mistralai.agents.Agent.load_from", return_value=agent):
        with pytest.raises(RuntimeError, match="empty report"):
            await run_veille_agent(JOB, DAY, 10)
    assert session.cancel.await_count == 3


@pytest.mark.asyncio
async def test_failed_turn_raises():
    session = make_session(agents.Failed(**SESSION_KWARGS, text=None, error=MagicMock(message="boom")))
    agent = make_agent(session)
    with patch("mistralai.agents.Agent.load_from", return_value=agent):
        with pytest.raises(RuntimeError, match="boom"):
            await run_veille_agent(JOB, DAY, 10)
    assert session.cancel.await_count == 3


def test_build_prompt_mentions_day_and_count():
    prompt = build_prompt(DAY, 10)
    assert DAY in prompt
    assert "10 items" in prompt


def test_default_items_count():
    assert VeilleInput().items_count == 10


@pytest.mark.asyncio
async def test_notify_skipped_without_config(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    result = await notify_telegram("rapport", DAY)
    assert result.startswith("skipped")


@pytest.mark.asyncio
async def test_notify_sends_split_messages(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    sent = []

    class FakeResponse:
        def read(self):
            return json.dumps({"ok": True}).encode()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout=0):
        sent.append(json.loads(request.data.decode()))
        return FakeResponse()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    result = await notify_telegram("paragraphe\n\n" * 2000, DAY)
    assert result.startswith("sent:")
    assert len(sent) >= 2
    for message in sent:
        assert message["chat_id"] == "42"
        assert len(message["text"]) <= 4100


@pytest.mark.asyncio
async def test_notify_failure_returns_failed(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")

    def fake_urlopen(request, timeout=0):
        raise OSError("network down")

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    result = await notify_telegram("rapport", DAY)
    assert result.startswith("failed:")


def test_split_message_respects_max_length():
    chunks = split_message("a\n\n" * 3000, max_length=100)
    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk) <= 100
