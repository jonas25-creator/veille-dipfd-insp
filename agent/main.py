from pathlib import Path

from mistralai import agents

PROJECT_DIR = Path(__file__).parent

agent = agents.Agent(
    model="mistral-large-latest",
    name="veille-agent",
    instructions=(PROJECT_DIR / "instructions.md").read_text(encoding="utf-8"),
    connectors=[agents.pattern.connector.WebSearch()],
)
