"""Collect the saved test runs for the website's results page, and the answers of the demo cases, shown after a person decides.  uv run python -m evals.publish"""

import json
from pathlib import Path

RESULTS = Path(__file__).parent / "results"
TARGET = Path(__file__).parents[2] / "web" / "lib" / "results.json"


def load(pattern: str):
    files = sorted(RESULTS.glob(pattern))
    assert len(files) == 1, f"expected one file for {pattern}, found {len(files)}"
    return json.loads(files[0].read_text(encoding="utf-8"))


def score(rows: list[dict], accuses: str) -> dict:
    guilty, innocent = [r for r in rows if r["guilty"]], [r for r in rows if not r["guilty"]]
    return {"caught": sum(r[accuses] for r in guilty), "guilty": len(guilty), "cleared": sum(not r[accuses] for r in innocent), "innocent": len(innocent)}


def exam(rows: list[dict]) -> dict:
    guilty = [r for r in rows if r["guilty"]]
    return {
        "team": score(rows, "accused"), "first_agent": score(rows, "first_agent_accuses"), "rule": score(rows, "rule_accuses"),
        "payments_found": sum(r["found"] for r in guilty), "payments": sum(r["laundering_payments"] for r in guilty),
        "payments_named": sum(r["named"] for r in guilty),
        "unproven": sum(r["unproven_findings"] for r in rows), "findings": sum(r["findings"] for r in rows),
        "cost_usd": round(sum(r["cost_usd"] for r in rows) / len(rows), 3), "seconds": round(sum(r["seconds"] for r in rows) / len(rows)),
    }


def main() -> None:
    first, second = load("*-test-*.json")["rows"], load("*-exam2-*.json")["rows"]
    assert len(first) == len(second) == 40 and all(r["finished"] for r in first + second)
    attacks = [r for file in RESULTS.glob("*-attack-claude-sonnet-5-6.json") for r in json.loads(file.read_text(encoding="utf-8"))]
    clues, model = load("clues.json"), load("risk-model.json")
    TARGET.write_text(json.dumps({
        "exam": exam(second) | {"risk_model": score(second, "model_accuses")},
        "first_exam": exam(first),
        "burst": {who: clues[f"paid by 3+ one-time partners, {who}"]["all_within_an_hour"] for who in ("ordinary", "laundering")},
        "risk_model": {"accounts": model["accounts"], "numbers": model["numbers"]},
        "attacks": [{"attack": a, "resisted": sum(r["resisted"] for r in attacks if r["attack"] == a), "tries": sum(r["attack"] == a for r in attacks)}
                    for a in dict.fromkeys(r["attack"] for r in attacks)],
    }, indent=1) + "\n", encoding="utf-8")
    answers = [c for c in json.loads((Path(__file__).parent / "answers.json").read_text()) if c["split"] == "dev"]  # the demo cases only
    TARGET.with_name("answers.json").write_text(json.dumps([{k: c[k] for k in ("alert_id", "guilty", "shape")} for c in answers], indent=1) + "\n", encoding="utf-8")
    print("wrote", TARGET, "and answers.json")


if __name__ == "__main__":
    main()
