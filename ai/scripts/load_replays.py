"""Save the last practice run in the database, so the app can replay real investigations without paying again.

The model's steps and reports are the original ones. Only the tool results are fetched again: same input, same data.
Run from the ai/ folder:  uv run python scripts/load_replays.py evals/results/<team file>.json [<rules file>.json ...]
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from psycopg.types.json import Jsonb

sys.path.insert(0, ".")
from investigator import store  # noqa: E402
from investigator.agent import tool_result_event  # noqa: E402
from investigator.tools import TOOLS  # noqa: E402

tools = {t.name: t for t in TOOLS}


def rebuild(run: dict, rules: dict) -> tuple[dict, list[dict]]:
    events = []
    for agent in ("investigator", "skeptic"):
        for step in run["steps"]:
            if step.get("agent", "investigator") != agent:
                continue
            call_id = f"saved-{len(events)}"
            events.append({"type": "tool_call", "agent": agent, "id": call_id, "tool": step["tool"], "input": step["input"]})
            events.append(tool_result_event(agent, call_id, tools[step["tool"]].invoke(step["input"])))
        if run.get("review"):
            events.append({"type": "draft", "report": run["first_report"]} if agent == "investigator" else {"type": "review", "review": run["review"]})
    return add_rules(run, events, rules)


def add_rules(run: dict, events: list[dict], rules: dict) -> tuple[dict, list[dict]]:
    """The rules researcher was run separately, on the same cases."""
    notes = rules.get(str(run["alert_id"]))
    if notes:
        for question in notes["searches"]:
            call_id = f"saved-{len(events)}"
            events.append({"type": "tool_call", "agent": "rules", "id": call_id, "tool": "search_rules", "input": {"question": question}})
            events.append({"type": "tool_result", "agent": "rules", "id": call_id, "payments": []})
        events.append({"type": "rules", "rules": {"warning_signs": notes["warning_signs"], "duties": notes["duties"]}})
        run = run | {"cost_usd": run["cost_usd"] + notes["cost_usd"], "seconds": run["seconds"] + notes["seconds"]}
    return run, events


def save(run: dict, events: list[dict]) -> None:
    store.run(
        """INSERT INTO investigations (alert_id, status, live, model, events, report, unproven, cost_usd, seconds)
           VALUES (%s, 'done', false, %s, %s, %s, %s, %s, %s)""",
        (run["alert_id"], run["model"], Jsonb(events), Jsonb(run["report"]), len(run["unproven"]), run["cost_usd"], run["seconds"]))


def load_rules(files: list[str]) -> dict:
    return {alert: notes for file in files for alert, notes in json.loads(Path(file).read_text(encoding="utf-8"))["claude-sonnet-5-6"].items()}


if __name__ == "__main__":
    rules = load_rules(sys.argv[2:])
    first = "claude-haiku-5-5 + " if "team-first-claude-haiku-5-5" in sys.argv[1] else ""  # both models did part of the work
    runs = [r | {"model": first + r["model"]} for r in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["runs"] if r["report"]]
    with ThreadPoolExecutor(8) as workers:
        for run, events in workers.map(lambda run: rebuild(run, rules), runs):
            save(run, events)
    print("saved", len(runs), "investigations")
