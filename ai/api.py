"""The API between the website and the agents.  Start it with:  uv run uvicorn api:app --port 8000"""

import logging
import os
import secrets
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, Field

from investigator import store, tickets
from investigator.screening import index
from investigator.team import DEFAULT_MODEL, FIRST_MODEL, Investigation, investigate_live

log = logging.getLogger("uvicorn.error")


def only_our_website(x_api_key: Annotated[str, Header()] = "") -> None:
    if not secrets.compare_digest(x_api_key.encode(), os.environ["INTERNAL_API_KEY"].encode()):
        raise HTTPException(401, "Wrong or missing API key")


@asynccontextmanager
async def load_lists(_: FastAPI) -> AsyncIterator[None]:
    index()  # read the sanctions lists once at the start, so the first visitor does not wait
    yield


app = FastAPI(title="Bank investigator", lifespan=load_lists, dependencies=[Depends(only_our_website)])


Visitor = Annotated[UUID | None, Header(alias="x-visitor-id")]  # the website sends it from the visitor's cookie


def live_runs_per_day() -> int:
    """Live runs cost money, so they are off unless the setting turns them on."""
    return int(os.environ.get("LIVE_RUNS_PER_DAY") or 0)


class DecisionInput(BaseModel):
    decision: Literal["close", "ask_for_info", "escalate"]
    note: str = Field(default="", max_length=500)


@app.get("/alerts")
def alerts(visitor: Visitor = None) -> list[dict]:
    return store.list_alerts(visitor)


@app.get("/alerts/{alert_id}")
def alert(alert_id: int, visitor: Visitor = None) -> dict:
    found = store.get_alert(alert_id, visitor)
    if found is None:
        raise HTTPException(404, "No such alert")
    return found | {"live_runs": live_runs_per_day() > 0}


@app.post("/alerts/{alert_id}/decisions", status_code=201)
def decide(alert_id: int, body: DecisionInput, visitor: Visitor = None) -> dict:
    if visitor is None:
        raise HTTPException(400, "A decision needs a visitor id")
    found = store.get_alert(alert_id, visitor)
    if found is None:
        raise HTTPException(404, "No such alert")
    if body.decision == "close" and found["name_check"]["needs_a_person"] and not body.note.strip():
        raise HTTPException(422, "This customer may be on a sanctions list. Explain in the note why it is not the same person.")
    if found["investigation"] is None:
        raise HTTPException(409, "Investigate this alert before deciding")
    saved = store.add_decision(alert_id, visitor, body.decision, body.note.strip())
    if saved is None:
        raise HTTPException(429, "Too many decisions were saved today. Please come back tomorrow.")
    ticket = None
    if body.decision == "escalate" and tickets.switched_on():  # one ticket per case, however often somebody clicks
        ticket = store.find_ticket(alert_id) or tickets.open_ticket(found, saved)
        if ticket:
            store.set_ticket(saved["id"], ticket)
    return saved | {"ticket_url": ticket}


def reserve_run(alert_id: int) -> int:
    """Runs before the stream opens, so the website gets a normal error code."""
    if live_runs_per_day() <= 0:
        raise HTTPException(403, "Live investigations are switched off here. Saved ones can be replayed.")
    if store.get_alert(alert_id) is None:
        raise HTTPException(404, "No such alert")
    run_id = store.start_investigation(alert_id, DEFAULT_MODEL, live_runs_per_day())
    if run_id is None:
        raise HTTPException(429, "Today's live investigations are used up. Saved ones can still be replayed.")
    return run_id


@app.post("/alerts/{alert_id}/investigate", response_class=EventSourceResponse)
def investigate_alert(alert_id: int, run_id: Annotated[int, Depends(reserve_run)]) -> Iterator[dict]:
    events: list[dict] = []
    try:
        for item in investigate_live(alert_id, notes=store.get_notes(alert_id), first_model=FIRST_MODEL):
            if isinstance(item, Investigation):
                store.finish_investigation(run_id, events, item)
                if item.report is None:
                    yield {"type": "error", "message": "The agent stopped without a report."}
                else:
                    yield {"type": "report", "report": item.report.model_dump(), "unproven": len(item.unproven),
                           "cost_usd": item.cost_usd, "seconds": item.seconds, "model": item.model}
            else:
                events.append(item)
                yield item
    except Exception:
        log.exception("Investigation %s failed", run_id)
        yield {"type": "error", "message": "The investigation failed. Please try again."}
    finally:
        store.fail_investigation(run_id)  # does nothing if the run finished
