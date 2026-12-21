"""Daily pedagogical and AI watch report, produced by the deployed veille-agent."""

from datetime import timedelta

from pydantic import BaseModel

import mistralai.workflows as workflows

AGENT_NAME = "veille-agent"
API_KEY_ENV_VAR = "VEILLE_AGENT_API_KEY"
TURN_TIMEOUT_SECONDS = 50 * 60


class VeilleInput(BaseModel):
    items_count: int = 10


def build_prompt(day: str, items_count: int) -> str:
    return (
        f"Produis le rapport de veille du {day} avec {items_count} items, "
        "en suivant tes instructions : 4 sections, sources privilégiées, "
        "format titre / lien / TL;DR / pourquoi c'est utile / idée d'exploitation, "
        "sans rien inventer."
    )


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


@workflows.workflow.define(name="veille-quotidienne", execution_timeout=timedelta(hours=2))
class VeilleQuotidienne:
    @workflows.workflow.entrypoint
    async def run(self, input: VeilleInput) -> str:
        day = workflows.workflow.now().strftime("%Y-%m-%d")
        job = f"veille-{day}"
        return await run_veille_agent(job, day, input.items_count)
