"""Try models as the rules researcher on the escalated cases of an earlier test:

    uv run python -m evals.rules_agent evals/results/<file>.json claude-haiku-5-5 claude-sonnet-5-6 [--only 26 29]
"""

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from investigator import team
from investigator.agent import run_agent
from investigator.report import RuleNotes
from investigator.rules import checked, search_rules

arguments, only = sys.argv[1:], []
if "--only" in arguments:
    place = arguments.index("--only")
    arguments, only = arguments[:place], [int(a) for a in arguments[place + 1:]]
file, *models = arguments
runs = [r for r in json.loads(Path(file).read_text(encoding="utf-8"))["runs"] if r["report"] and r["report"]["recommendation"] == "escalate" and (not only or r["alert_id"] in only)]
saved = {}
for model in models:
    def ask(run: dict):
        report = run["report"]
        question = f"The team's report: {report['summary']}\n\nEvidence:\n" + "\n".join(f"- {f['claim']}" for f in report["findings"]) + "\n\nWhich rules apply?"
        return run["alert_id"], run_agent("rules", team.RULES_RESEARCHER, question, RuleNotes, model, tools=[search_rules])

    with ThreadPoolExecutor(4) as workers:
        done = list(workers.map(ask, runs))
    quotes = real = 0
    saved[model] = {}
    for alert_id, result in done:
        notes = result.output
        if notes is None:
            print(model, alert_id, "no answer")
            continue
        both = notes.warning_signs + notes.duties
        good = checked(both)
        quotes, real = quotes + len(both), real + len(good)
        saved[model][alert_id] = {"warning_signs": checked(notes.warning_signs), "duties": checked(notes.duties),
                                  "searches": [s["input"]["question"] for s in result.steps], "thrown_out": len(both) - len(good),
                                  "cost_usd": result.cost_usd, "seconds": result.seconds}
    print(f"{model}: {len(done)} cases, exact quotes {real}/{quotes}, ${sum(r.cost_usd for _, r in done) / len(done):.4f} and {sum(r.seconds for _, r in done) / len(done):.0f} s per case")
Path(f"evals/results/{time.strftime('%Y%m%d-%H%M%S')}-rules.json").write_text(json.dumps(saved, indent=1))
