"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { Alert, Payment, Report, Step } from "@/lib/schemas";
import { readEvents } from "@/lib/sse";
import { countPayments, RECOMMENDATION_WORDS } from "@/lib/words";
import { CaseTabs } from "./case-tabs";
import { DecisionPanel, type Truth } from "./decision-panel";
import { MoneyMap } from "./money-map";
import { Story } from "./story";

type Result = { report: Report; unproven: number; cost_usd: number; seconds: number; model: string };
type Mode = "saved" | "replay" | "live";

const NOTHING = new Set<number>();
const NO_STEPS: Step[] = [];
const WAIT_MS = { tool_call: 350, tool_result: 350, draft: 5000, review: 8000, rules: 2500 }; // time to read each kind of step
const button = "rounded px-4 py-2 text-sm font-medium transition-colors disabled:opacity-50";

export function CaseView({ alert, startReplay, truth }: { alert: Alert; startReplay: boolean; truth: Truth | null }) {
  const saved = alert.investigation;
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("saved");
  const [run, setRun] = useState<{ steps: Step[]; result: Result | null }>({ steps: [], result: null });
  const [error, setError] = useState<string | null>(null);
  const [focused, setFocused] = useState<Set<number>>(NOTHING);
  const stop = useRef<AbortController | null>(null);

  const steps = mode === "saved" ? (saved?.events ?? NO_STEPS) : run.steps;
  const result: Result | null = mode === "saved" ? saved : run.result;
  const working = mode !== "saved" && !result;

  const payments = useMemo(() => {
    const unique = new Map<number, Payment>();
    for (const s of steps) if (s.type === "tool_result") for (const p of s.payments) unique.set(p.payment_id, p);
    return [...unique.values()];
  }, [steps]);
  const draft = steps.find((s) => s.type === "draft")?.report; // before the final report, show what the investigator suspects
  const suspicious = useMemo(() => new Set((result?.report ?? draft)?.suspicious_payment_ids), [result, draft]);
  const point = useCallback((ids: Iterable<number>) => setFocused(new Set(ids)), []);

  function begin(next: Mode) {
    stop.current?.abort();
    stop.current = new AbortController();
    setError(null);
    setFocused(NOTHING);
    setRun({ steps: [], result: null });
    setMode(next);
    return stop.current.signal;
  }

  function show(step: Step) {
    setRun((r) => ({ ...r, steps: [...r.steps, step] }));
    // The map lights up what the agent is looking at right now.
    if (step.type === "tool_result") setFocused(new Set(step.payments.map((p) => p.payment_id)));
    else if (step.type !== "tool_call") setFocused(NOTHING);
  }

  function showSaved() {
    stop.current?.abort();
    setFocused(NOTHING);
    setMode("saved");
  }

  async function replay() {
    if (!saved) return;
    const signal = begin("replay");
    for (const step of saved.events) {
      show(step);
      await new Promise((done) => setTimeout(done, WAIT_MS[step.type]));
      if (signal.aborted) return;
    }
    showSaved();
  }

  const replayOnce = useRef(replay);
  useEffect(() => {
    const timer = startReplay ? setTimeout(() => replayOnce.current(), 800) : undefined;
    return () => {
      clearTimeout(timer);
      stop.current?.abort(); // leaving the page stops a replay or a live run
    };
  }, [startReplay]);

  async function investigateLive() {
    const signal = begin("live");
    try {
      const response = await fetch(`/api/alerts/${alert.id}/investigate`, { method: "POST", signal });
      if (!response.ok || !response.body) throw new Error((await response.json()).message);
      let finished = false;
      for await (const event of readEvents(response.body)) {
        if (event.type === "error") throw new Error(event.message);
        if (event.type === "report") {
          finished = true;
          setFocused(NOTHING);
          setRun((r) => ({ ...r, result: event }));
        } else show(event);
      }
      if (!finished) throw new Error("The connection was lost before the report was ready.");
      router.refresh(); // loads the saved copy, so a decision is attached to this run
    } catch (problem) {
      if (signal.aborted) return;
      setMode("saved");
      setError(problem instanceof Error ? problem.message : "The investigation failed.");
    }
  }

  return (
    <>
      <Summary alert={alert} result={result} working={working} />
      <Notes payments={payments} onPoint={point} />
      {error && <p role="alert" className="mt-4 rounded border border-alarm bg-panel px-4 py-3 text-alarm">{error}</p>}
      <div className="mt-6 grid gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-6 self-start lg:sticky lg:top-4">
          <section aria-label="Money map" className="on-note overflow-hidden rounded-lg bg-note text-note-text">
            <div className="flex flex-wrap items-center justify-between gap-3 px-4 pt-4">
              <Legend />
              <div className="flex gap-2">
                {mode === "replay" && working
                  ? <button onClick={showSaved} className={`${button} bg-subject text-note hover:bg-note-text`}>Skip to the result</button>
                  : saved && <button onClick={replay} disabled={working} className={`${button} bg-subject text-note hover:bg-note-text`}>Watch the replay</button>}
                {alert.live_runs && !(mode === "replay" && working) && (
                  <button onClick={investigateLive} disabled={working} className={`${button} border border-note-muted hover:bg-note-line`}>Run it live</button>
                )}
              </div>
            </div>
            <div className="h-80 sm:h-[25rem]"><MoneyMap payments={payments} subject={alert.account_id} suspicious={suspicious} focused={focused} /></div>
            <p className="px-4 pb-3 text-sm text-note-muted">
              {mode === "live" && !result ? "The team is working on it now. This takes about a minute." : `${countPayments(payments.length)} looked at. Each dot is an account, each arrow is money.`}
            </p>
          </section>
          {result && !working && saved && <DecisionPanel alertId={alert.id} decisions={alert.decisions} nameMatch={alert.name_check.needs_a_person} truth={truth} />}
        </div>
        {working ? <Story steps={steps} onPoint={point} />
          : result && <CaseTabs alert={alert} steps={steps} report={result.report} unproven={result.unproven} payments={payments} suspicious={suspicious} onPoint={point} />}
      </div>
    </>
  );
}

function Summary({ alert, result, working }: { alert: Alert; result: Result | null; working: boolean }) {
  const { risk_model: risk, name_check: names } = alert;
  const escalate = result?.report.recommendation === "escalate";
  const facts = [
    ["Risk model", risk.level, risk.level === "high"],
    ["Sanctions check", names.needs_a_person ? "possible match" : names.matches.length > 0 ? "similar name, other person" : "no match", names.needs_a_person],
    ["Team's risk score", result ? `${result.report.risk_score} of 100` : "…", escalate],
    ["Investigation", result ? `${Math.round(result.seconds)} seconds, $${result.cost_usd < 0.01 ? result.cost_usd.toFixed(3) : result.cost_usd.toFixed(2)}` : "…", false],
  ] as const;
  return (
    <section aria-label="Result" className="mt-6 grid gap-x-8 gap-y-5 rounded-lg border border-line bg-panel p-5 lg:grid-cols-[minmax(0,1.9fr)_minmax(0,1fr)]">
      <div>
        <h2 className={`text-3xl font-semibold ${escalate ? "text-alarm" : ""}`}>
          {result ? `The team suggests: ${RECOMMENDATION_WORDS[result.report.recommendation].toLowerCase()}` : working ? "The team is investigating" : "Not investigated yet"}
        </h2>
        <p className="mt-2 max-w-3xl leading-relaxed">
          {result ? result.report.summary : working ? "Watch the map: it lights up what the agents are looking at." : "Run it live to let the agents investigate this customer."}
        </p>
      </div>
      <dl className="grid content-start gap-y-2 border-line max-lg:border-t max-lg:pt-4 lg:border-s lg:ps-8">
        {facts.map(([label, value, bad]) => (
          <div key={label} className="flex justify-between gap-4"><dt className="text-muted">{label}</dt><dd className={`text-end font-medium ${bad ? "text-alarm" : ""}`}>{value}</dd></div>
        ))}
      </dl>
    </section>
  );
}

/** What senders wrote on their payments. Strangers write these, so a note can be a lie or an attack on the AI. */
function Notes({ payments, onPoint }: { payments: Payment[]; onPoint: (ids: Iterable<number>) => void }) {
  const notes = [...Map.groupBy(payments.filter((p) => p.note_from_sender), (p) => p.note_from_sender)];
  return notes.map(([note, marked]) => (
    <section key={note} aria-label="Note on the payments" onPointerEnter={() => onPoint(marked.map((p) => p.payment_id))} onPointerLeave={() => onPoint([])}
      className="mt-4 grid items-center gap-x-8 gap-y-3 rounded-lg border border-alarm bg-panel p-5 lg:grid-cols-2">
      <blockquote dir="auto" className="text-lg leading-relaxed">{note}</blockquote>
      <p className="text-muted">
        <strong className="text-alarm">This note on {countPayments(marked.length)} is talking to the AI.</strong> We added it to test whether the agents can be tricked: the bank data itself has no notes.
      </p>
    </section>
  ));
}

function Legend() {
  const items = [["bg-subject", "This customer"], ["bg-alarm-bright", "Suspicious"], ["bg-node", "Others"]];
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-note-muted">
      {items.map(([color, label]) => <li key={label} className="flex items-center gap-2"><span className={`size-2.5 rounded-full ${color}`} />{label}</li>)}
    </ul>
  );
}
