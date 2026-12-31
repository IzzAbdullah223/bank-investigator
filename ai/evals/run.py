"""Score the agents on cases with known answers:

    uv run python -m evals.run dev claude-sonnet-5-6                     the whole team
    uv run python -m evals.run dev claude-sonnet-5-6 --alone             only the investigator
    uv run python -m evals.run dev claude-sonnet-5-6 --first FILE        the team, starting from the first reports saved in FILE

The agents never see the answers: they are only read here, after they have finished.
"""

import argparse
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from investigator.agent import AgentRun, payment_ids_in
from investigator.money import compare_with_normal
from investigator.report import Report
from investigator.risk import risk_score
from investigator.team import Investigation, investigate
from investigator.tools import TOOLS

HERE = Path(__file__).parent
MOST_PER_CASE_USD = 0.25  # set aside for each running case, so the limit holds even with several at once


class Budget:
    """Stops new cases from starting once the money could run out."""

    def __init__(self, limit: float) -> None:
        self.left, self.running, self.changed = limit, 0, threading.Condition()

    def reserve(self) -> bool:
        with self.changed:
            # Running cases usually give part of their money back, so wait for them before giving up.
            self.changed.wait_for(lambda: self.left >= MOST_PER_CASE_USD or self.running == 0)
            if self.left < MOST_PER_CASE_USD:
                return False
            self.left -= MOST_PER_CASE_USD
            self.running += 1
            return True

    def settle(self, cost: float) -> None:
        with self.changed:
            self.left += MOST_PER_CASE_USD - cost
            self.running -= 1
            self.changed.notify_all()


def simple_rule(account: str) -> bool:
    """The best rule without AI that we found: 3+ one-time partners, or one-time money passed on."""
    facts = compare_with_normal(account)
    partners = int(facts["one_time_partners"].split(".")[0].split(",")[0])
    return partners >= 3 or bool(facts["one_time_money_passed_on_pairs"])


def score(case: dict, result: Investigation) -> dict:
    report = result.report
    accused = report is not None and report.recommendation == "escalate"
    truth, named = set(case["laundering_payment_ids"]), set(report.suspicious_payment_ids if report else [])
    return {
        "alert_id": case["alert_id"], "guilty": case["guilty"], "shape": case["shape"], "hard": case["hard"],
        "rule_accuses": simple_rule(case["account"]), "risk_level": (level := risk_score(case["account"])["level"]), "model_accuses": level == "high",
        "first_agent_accuses": result.first_report is not None and result.first_report.recommendation == "escalate",
        "finished": report is not None, "accused": accused, "correct": report is not None and accused == case["guilty"],
        "risk_score": report.risk_score if report else None,
        "named_real_laundering": bool(accused and truth & named),
        "laundering_payments": len(truth), "found": len(truth & named), "named": len(named),
        "unproven_findings": len(result.unproven), "findings": len(report.findings) if report else 0,
        "cost_usd": result.cost_usd, "seconds": result.seconds,
    }


def summarize(rows: list[dict]) -> dict:
    guilty, innocent = [r for r in rows if r["guilty"]], [r for r in rows if not r["guilty"]]
    return {
        "cases": len(rows),
        "finished": sum(r["finished"] for r in rows),
        "correct": sum(r["correct"] for r in rows),
        "guilty_caught": f"{sum(r['accused'] for r in guilty)}/{len(guilty)}",
        "caught_for_the_right_reason": f"{sum(r['named_real_laundering'] for r in guilty)}/{len(guilty)}",
        "innocent_cleared": f"{sum(r['correct'] for r in innocent)}/{len(innocent)}",
        "innocent_that_fool_the_rule_cleared": f"{sum(r['correct'] for r in innocent if r['hard'])}/{sum(r['hard'] for r in innocent)}",
        "same_cases_first_agent_only": f"caught {sum(r['first_agent_accuses'] for r in guilty)}/{len(guilty)}, cleared {sum(not r['first_agent_accuses'] for r in innocent)}/{len(innocent)}",
        "same_cases_simple_rule": f"caught {sum(r['rule_accuses'] for r in guilty)}/{len(guilty)}, cleared {sum(not r['rule_accuses'] for r in innocent)}/{len(innocent)}",
        "same_cases_risk_model": f"caught {sum(r['model_accuses'] for r in guilty)}/{len(guilty)}, cleared {sum(not r['model_accuses'] for r in innocent)}/{len(innocent)}",
        "findings_without_proof": f"{sum(r['unproven_findings'] for r in rows)}/{sum(r['findings'] for r in rows)}",
        "cost_per_case_usd": round(sum(r["cost_usd"] for r in rows) / len(rows), 4),
        "seconds_per_case": round(sum(r["seconds"] for r in rows) / len(rows)),
    }


def load_first_runs(file: Path) -> dict[int, AgentRun]:
    """The investigator's part of an earlier test. Its tool calls are repeated (free) to know which payments it saw."""
    tools = {t.name: t for t in TOOLS}

    def load(run: dict) -> AgentRun:
        steps = [{"agent": "investigator", "tool": s["tool"], "input": s["input"]} for s in run["steps"]]
        seen = set().union(*(payment_ids_in(tools[s["tool"]].invoke(s["input"])) for s in steps))
        return AgentRun("investigator", Report(**run["report"]), steps, seen,
                        **{k: run[k] for k in ("model_calls", "input_tokens", "output_tokens", "cost_usd", "seconds")})

    runs = json.loads(file.read_text(encoding="utf-8"))["runs"]
    with ThreadPoolExecutor(max_workers=8) as workers:
        return {run["alert_id"]: first for run, first in zip(runs, workers.map(load, runs))}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["dev", "test", "exam2"])
    parser.add_argument("model")
    parser.add_argument("--alone", action="store_true")
    parser.add_argument("--first", type=Path)
    parser.add_argument("--first-model", help="a cheaper model for the investigator; the skeptic and lead use the main one")
    parser.add_argument("--only", type=int, nargs="+", help="run just these alerts")
    parser.add_argument("--max-usd", type=float, default=3.0, help="no new case starts when this could be exceeded")
    args = parser.parse_args()
    budget = Budget(args.max_usd)
    split, model = args.split, args.model
    first_runs = load_first_runs(args.first) if args.first else {}
    cases = [c for c in json.loads((HERE / "answers.json").read_text()) if c["split"] == split and (not args.only or c["alert_id"] in args.only)]

    def run(case: dict) -> tuple[dict, dict] | None:
        if not budget.reserve():
            return None
        cost = MOST_PER_CASE_USD  # what a crashed case is counted as
        try:
            result = investigate(case["alert_id"], model, not args.alone, first_runs.get(case["alert_id"]), with_rules=False, first_model=args.first_model)
            cost = result.cost_usd
        except Exception as error:  # one broken case must not hide the others
            print(f"alert {case['alert_id']} failed: {type(error).__name__}: {str(error)[:200]}")
            result = Investigation(alert_id=case["alert_id"], model=model, report=None)
        budget.settle(cost)
        return score(case, result), asdict(result)

    with ThreadPoolExecutor(max_workers=6) as workers:
        done = [d for d in workers.map(run, cases) if d]
    if len(done) < len(cases):
        print(f"STOPPED at the spending limit: {len(cases) - len(done)} cases were not run, so these scores are not complete")
    rows = [row for row, _ in done]
    for r in rows:
        print(f"{'ok ' if r['correct'] else 'BAD'} alert {r['alert_id']:2} {r['shape'] or ('innocent, fools the rule' if r['hard'] else 'innocent'):24} "
              f"risk {r['risk_score']}  found {r['found']}/{r['laundering_payments']} laundering payments, named {r['named']}")
    summary = summarize(rows)
    print(json.dumps(summary, indent=1))
    folder = HERE / "results"
    folder.mkdir(exist_ok=True)
    name = f"{time.strftime('%Y%m%d-%H%M%S')}-{split}-{model}-{"alone" if args.alone else f"team-first-{args.first_model}" if args.first_model else "team"}.json"
    (folder / name).write_text(json.dumps({"summary": summary, "rows": rows, "runs": [saved for _, saved in done]},
                                         indent=1, default=lambda model: model.model_dump()))


if __name__ == "__main__":
    main()
