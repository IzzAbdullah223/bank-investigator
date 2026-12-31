"""The team as a LangGraph flow:

    investigator -> skeptic -> lead -> rules researcher
                 |                  |
          (wants to close)      (closes)  -> done

The skeptic only works when somebody is about to be reported, because that is when a mistake hurts a customer.
"""

import json
import operator
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Annotated, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph

from .agent import AgentRun, run_agent
from .db import query
from .prompts import INVESTIGATOR, LEAD, RULES_RESEARCHER, SKEPTIC
from .risk import in_words, risk_score
from .report import Finding, Report, Review, RuleNotes, unproven_findings
from .rules import checked, search_rules

DEFAULT_MODEL = "claude-sonnet-5-6"
FIRST_MODEL = "claude-haiku-5-5"  # takes the first look: it flags too much, but it is cheap and the others check it
RULES_MODEL = "claude-sonnet-5-6"  # Haiku quoted correctly but misread deadlines (evals/rules_agent.py)


@dataclass
class Investigation:
    alert_id: int
    model: str
    report: Report | None
    first_report: Report | None = None
    review: Review | None = None
    rules: dict | None = None
    steps: list[dict] = field(default_factory=list)
    unproven: list[Finding] = field(default_factory=list)
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    seconds: float = 0.0


class CaseFile(TypedDict):
    """What the team passes along. LangGraph adds each new run to the list instead of replacing it."""

    alert: str
    model: str
    first_model: str  # the investigator may use a cheaper model than the others
    with_skeptic: bool
    with_rules: bool
    rules: dict | None
    notes: dict[int, str]
    runs: Annotated[list[AgentRun], operator.add]


def output_of(state: CaseFile, agent: str):
    return next((r.output for r in state["runs"] if r.agent == agent), None)


def investigator(state: CaseFile) -> dict:
    emit = get_stream_writer()
    question = f"{state['alert']} Investigate it and write the report."
    run = run_agent("investigator", INVESTIGATOR, question, Report, state["first_model"], emit=emit, notes=state["notes"])
    return {"runs": [run]}


def after_investigator(state: CaseFile) -> str:
    report = output_of(state, "investigator")
    return "skeptic" if state["with_skeptic"] and report and report.recommendation == "escalate" else END


def numbered(report: Report) -> str:
    findings = [{"finding": i} | f.model_dump() for i, f in enumerate(report.findings, start=1)]
    return json.dumps(report.model_dump() | {"findings": findings})


def skeptic(state: CaseFile) -> dict:
    emit = get_stream_writer()
    report = output_of(state, "investigator")
    emit({"type": "draft", "report": report.model_dump()})
    question = f"{state['alert']}\n\nThe investigator's report:\n{numbered(report)}\n\nTest it and write your review."
    run = run_agent("skeptic", SKEPTIC, question, Review, state["model"], emit=emit, notes=state["notes"])
    if run.output:
        emit({"type": "review", "review": run.output.model_dump()})
    return {"runs": [run]}


def after_skeptic(state: CaseFile) -> str:
    return "lead" if output_of(state, "skeptic") else needs_rules(state)  # no review: the investigator's report stands


def lead(state: CaseFile) -> dict:
    question = (f"{state['alert']}\n\nThe investigator's report:\n{numbered(output_of(state, 'investigator'))}\n\n"
                f"The skeptic's review:\n{output_of(state, 'skeptic').model_dump_json()}\n\nWrite the final report.")
    return {"runs": [run_agent("lead", LEAD, question, Report, state["model"], tools=[])]}


def final_report(state: CaseFile) -> Report | None:
    return output_of(state, "lead") or output_of(state, "investigator")


def needs_rules(state: CaseFile) -> str:
    report = final_report(state)
    return "rules_researcher" if state["with_rules"] and report and report.recommendation == "escalate" else END


def rules_researcher(state: CaseFile) -> dict:
    emit = get_stream_writer()
    report = final_report(state)
    evidence = "\n".join(f"- {f.claim}" for f in report.findings)
    question = f"{state['alert']}\n\nThe team's report: {report.summary}\n\nEvidence:\n{evidence}\n\nWhich rules apply?"
    run = run_agent("rules", RULES_RESEARCHER, question, RuleNotes, RULES_MODEL, tools=[search_rules], emit=emit)
    if run.output is None:
        return {"runs": [run]}
    rules = {"warning_signs": checked(run.output.warning_signs), "duties": checked(run.output.duties)}
    emit({"type": "rules", "rules": rules})
    return {"runs": [run], "rules": rules}


TEAM = (
    StateGraph(CaseFile)
    .add_node(investigator).add_node(skeptic).add_node(lead).add_node(rules_researcher)
    .add_conditional_edges(START, lambda state: after_investigator(state) if state["runs"] else "investigator", ["investigator", "skeptic", END])
    .add_conditional_edges("investigator", after_investigator, ["skeptic", END])
    .add_conditional_edges("skeptic", after_skeptic, ["lead", "rules_researcher", END])
    .add_conditional_edges("lead", needs_rules, ["rules_researcher", END])
    .add_edge("rules_researcher", END)
    .compile()
)


def investigate_live(alert_id: int, model: str = DEFAULT_MODEL, with_skeptic: bool = True,
                     first_run: AgentRun | None = None, with_rules: bool = True, notes: dict[int, str] | None = None,
                     first_model: str | None = None) -> Iterator[dict | Investigation]:
    """Run the team and yield each step as it happens. The last item is the finished Investigation.

    Tests can pass a saved `first_run`, to try the skeptic on exactly the same first report.
    """
    alert = query("SELECT * FROM alerts WHERE id = %s", (alert_id,))[0]
    if notes:  # a note could trick the cheap model into closing, and then nobody else would look
        first_model = model
    score = in_words(risk_score(alert["account_id"]))
    state: CaseFile = {"alert": f"Alert on account {alert['account_id']}: {alert['reason']}\n{score}", "model": model, "first_model": first_model or model,
                       "with_skeptic": with_skeptic, "with_rules": with_rules, "rules": None, "notes": notes or {},
                       "runs": [first_run] if first_run else []}
    for kind, chunk in TEAM.stream(state, stream_mode=["custom", "values"]):
        if kind == "custom":
            yield chunk
        else:
            state = chunk
    yield finish(alert_id, state)


def finish(alert_id: int, state: CaseFile) -> Investigation:
    runs = state["runs"]
    first = output_of(state, "investigator")
    report = final_report(state)
    seen = set().union(*(r.seen for r in runs))
    return Investigation(
        alert_id=alert_id, model=" + ".join(dict.fromkeys([state["first_model"], state["model"]])), report=report, first_report=first, review=output_of(state, "skeptic"), rules=state["rules"],
        steps=[s for r in runs for s in r.steps], unproven=unproven_findings(report, seen) if report else [],
        model_calls=sum(r.model_calls for r in runs), input_tokens=sum(r.input_tokens for r in runs),
        output_tokens=sum(r.output_tokens for r in runs), cost_usd=sum(r.cost_usd for r in runs), seconds=sum(r.seconds for r in runs),
    )


def investigate(alert_id: int, model: str = DEFAULT_MODEL, with_skeptic: bool = True, first_run: AgentRun | None = None,
                with_rules: bool = True, first_model: str | None = None) -> Investigation:
    """Run the team and return only the finished result."""
    *_, result = investigate_live(alert_id, model, with_skeptic, first_run, with_rules, first_model=first_model)
    return result
