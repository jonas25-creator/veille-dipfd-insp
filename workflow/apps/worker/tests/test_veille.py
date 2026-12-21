"""Unit tests for the veille workflow logic, with the Agents SDK mocked."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from mistralai import agents

from worker.workflows.veille import VeilleInput, build_prompt, run_veille_agent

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
