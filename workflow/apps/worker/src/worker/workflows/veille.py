"""Daily pedagogical and AI watch report, produced by the deployed veille-agent."""

from datetime import timedelta

from pydantic import BaseModel

import mistralai.workflows as workflows

AGENT_NAME = "veille-agent"
API_KEY_ENV_VAR = "VEILLE_AGENT_API_KEY"
TELEGRAM_TOKEN_ENV_VAR = "TELEGRAM_BOT_TOKEN"
TELEGRAM_CHAT_ID_ENV_VAR = "TELEGRAM_CHAT_ID"
TURN_TIMEOUT_SECONDS = 50 * 60
TELEGRAM_MAX_MESSAGE_LENGTH = 4000


class VeilleInput(BaseModel):
    items_count: int = 10


def build_prompt(day: str, items_count: int) -> str:
    return (
        f"Produis le rapport de veille du {day} avec {items_count} items, "
        "en suivant tes instructions : 4 sections, sources privilégiées, "
        "format titre / lien / TL;DR / pourquoi c'est utile / idée d'exploitation, "
        "sans rien inventer."
    )


def split_message(text: str, max_length: int = TELEGRAM_MAX_MESSAGE_LENGTH) -> list[str]:
    """Split a long report into Telegram-sized messages, on paragraph boundaries."""
    chunks: list[str] = []
    current = ""
    for paragraph in text.split("\n\n"):
        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if len(candidate) <= max_length:
            current = candidate
            continue
        if current:
            chunks.append(current)
            current = ""
        while len(paragraph) > max_length:
            chunks.append(paragraph[:max_length])
            paragraph = paragraph[max_length:]
        current = paragraph
    if current:
        chunks.append(current)
    return chunks


@workflows.activity(
    start_to_close_timeout=timedelta(hours=1, minutes=10),
    retry_policy_max_attempts=3,
)
async def run_veille_agent(job: str, day: str, items_count: int) -> str:
    import os  # noqa: PLC0415

    from mistralai import agents  # noqa: PLC0415

    api_key = os.environ.get(API_KEY_ENV_VAR, "").strip() or None
    deployed_agent = agents.Agent.load_from(agent_name=AGENT_NAME, api_key=api_key)
    session = await deployed_agent.start_session(idempotency_key=job)
    try:
        match await session.run(
            build_prompt(day, items_count),
            idempotency_key=f"{job}:report",
            timeout=TURN_TIMEOUT_SECONDS,
        ):
            case agents.Completed(text=report):
                if not report:
                    raise RuntimeError("The agent returned an empty report.")
                return report
            case agents.Running():
                raise RuntimeError(f"A turn ran for more than {TURN_TIMEOUT_SECONDS // 60} minutes.")
            case agents.Blocked(callbacks=callbacks):
                raise RuntimeError(f"The agent waits for a person: {[c.kind for c in callbacks]}")
            case agents.Failed(error=error):
                raise RuntimeError(f"The agent turn failed: {error.message}")
            case state:
                raise RuntimeError(f"The agent turn did not complete: {state!r}")
    finally:
        await session.cancel()


@workflows.activity(start_to_close_timeout=timedelta(minutes=2), retry_policy_max_attempts=2)
async def notify_telegram(report: str, day: str) -> str:
    """Send the report to Telegram. Returns a status string, never raises for delivery issues."""
    import json  # noqa: PLC0415
    import os  # noqa: PLC0415
    import urllib.request  # noqa: PLC0415

    token = os.environ.get(TELEGRAM_TOKEN_ENV_VAR, "").strip()
    chat_id = os.environ.get(TELEGRAM_CHAT_ID_ENV_VAR, "").strip()
    if not token or not chat_id:
        return "skipped: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is not configured"

    chunks = split_message(f"📋 Veille du {day}\n\n{report}")
    for index, chunk in enumerate(chunks, start=1):
        text = chunk if len(chunks) == 1 else f"{chunk}\n\n— message {index}/{len(chunks)}"
        payload = json.dumps({"chat_id": chat_id, "text": text}).encode()
        request = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = json.loads(response.read().decode())
            if not body.get("ok"):
                return f"failed: Telegram API error: {body}"
        except Exception as error:
            return f"failed: {error}"
    return f"sent: {len(chunks)} message(s)"


@workflows.workflow.define(name="veille-quotidienne", execution_timeout=timedelta(hours=2))
class VeilleQuotidienne:
    @workflows.workflow.entrypoint
    async def run(self, input: VeilleInput) -> str:
        day = workflows.workflow.now().strftime("%Y-%m-%d")
        job = f"veille-{day}"
        report = await run_veille_agent(job, day, input.items_count)
        notification = await notify_telegram(report, day)
        if notification.startswith("failed"):
            return f"{report}\n\n---\n⚠️ Notification Telegram : {notification}"
        return report
