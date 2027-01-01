"use client";

import { useActionState } from "react";
import { saveDecision } from "@/app/alerts/[id]/actions";
import type { Alert } from "@/lib/schemas";
import { DECISION_WORDS } from "@/lib/words";

export type Truth = { guilty: boolean; shape: string | null };

const CHOICES = [["escalate", "Escalate"], ["ask_for_info", "Ask for more info"], ["close", "Close the case"]] as const;
const SHAPES: Record<string, string> = {
  "FAN-IN": "collecting money from many accounts", "FAN-OUT": "splitting money across many accounts", CYCLE: "moving money in a circle",
  STACK: "passing money through layers of accounts", "GATHER-SCATTER": "collecting money and splitting it again",
  "SCATTER-GATHER": "splitting money and collecting it again", RANDOM: "passing money along a random path",
};

export function DecisionPanel({ alertId, decisions, nameMatch, truth }: {
  alertId: number; decisions: Alert["decisions"]; nameMatch: boolean; truth: Truth | null; // only known here after somebody has decided
}) {
  const [state, action, saving] = useActionState(saveDecision, {});
  return (
    <section aria-label="Your decision" className="rounded-lg border-2 border-ink bg-panel p-5">
      <h2 className="text-2xl font-semibold">You decide</h2>
      <p className="text-sm text-muted">Other visitors can&apos;t see what you decide.</p>
      {nameMatch && (
        <p className="mt-2 rounded border border-alarm px-3 py-2 text-sm text-alarm">
          This customer may be on a sanctions list. To close the case, write below why it is not the same person.
        </p>
      )}
      <form action={action} className="mt-2">
        <input type="hidden" name="alertId" value={alertId} />
        <label htmlFor="note" className="text-sm text-muted">{nameMatch ? "Why? (needed to close)" : "Why? (optional)"}</label>
        <textarea id="note" name="note" rows={2} maxLength={500} className="mt-1 w-full rounded border border-muted bg-panel px-3 py-2" />
        <div className="mt-2 flex flex-wrap gap-2">
          {CHOICES.map(([value, label]) => (
            <button key={value} name="decision" value={value} disabled={saving}
              className="grow rounded border border-ink px-3 py-2.5 font-medium transition-colors hover:bg-ink hover:text-panel disabled:opacity-50">
              {label}
            </button>
          ))}
        </div>
        {state.error && <p role="alert" className="mt-2 text-sm text-alarm">{state.error}</p>}
      </form>
      {truth && (
        <p role="status" className="mt-4 animate-appear rounded bg-note px-4 py-3 text-note-text">
          <strong>{truth.guilty ? "This customer really was laundering money" : "This customer was not laundering money"}</strong>
          {truth.guilty && truth.shape ? `, by ${SHAPES[truth.shape] ?? "moving it between accounts"}. ` : ". "}
          <span className="text-note-muted">The data has the answer. The agents never see it.</span>
        </p>
      )}
      {decisions.length > 0 && (
        <ol aria-label="Decision history" className="mt-4 space-y-2 border-t border-line pt-3 text-sm">
          {decisions.toReversed().slice(0, 5).map((d) => (
            <li key={d.id}>
              <span className="font-medium">{DECISION_WORDS[d.decision]}</span>{" "}
              <time dateTime={d.created_at} className="text-muted">{d.created_at.slice(0, 16).replace("T", " ")} UTC</time>
              {d.note && <p className="break-words text-muted">{d.note}</p>}
              {d.ticket_url && (
                <p>
                  <a href={d.ticket_url} target="_blank" rel="noreferrer" className="text-link underline-offset-4 hover:underline">Case ticket #{d.ticket_url.split("/").at(-1)}</a>{" "}
                  <span className="text-muted">opened in the bank&apos;s private GitHub repo</span>
                </p>
              )}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
