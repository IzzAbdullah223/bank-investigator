"use client";

import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import type { Alert, NameMatch, Payment, Report, Rule, Step } from "@/lib/schemas";
import { AGENT_WORDS, countPayments, describeStep, dollars, RECOMMENDATION_WORDS } from "@/lib/words";
import { Finding, Verdict, type Point } from "./finding";

type Tab = { name: string; content: ReactNode };

/** Everything behind the verdict, one part at a time. */
export function CaseTabs({ alert, steps, report, unproven, payments, suspicious, onPoint }: {
  alert: Alert; steps: Step[]; report: Report; unproven: number; payments: Payment[]; suspicious: Set<number>; onPoint: Point;
}) {
  const [open, setOpen] = useState(0);
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const draft = steps.find((s) => s.type === "draft")?.report;
  const rules = steps.find((s) => s.type === "rules")?.rules;
  const tabs: Tab[] = [
    { name: "Evidence", content: <Evidence report={report} unproven={unproven} onPoint={onPoint} /> },
    ...(draft ? [{ name: "Argument", content: <Argument steps={steps} draft={draft} finalReport={report} onPoint={onPoint} /> }] : []),
    ...(rules && rules.duties.length + rules.warning_signs.length > 0 ? [{ name: "UAE rules", content: <Rules {...rules} /> }] : []),
    { name: "Customer", content: <Customer alert={alert} /> },
    { name: "Steps", content: <Steps steps={steps} /> },
    { name: "Payments", content: <Payments payments={payments} suspicious={suspicious} /> },
  ];
  const active = Math.min(open, tabs.length - 1);

  function move(event: KeyboardEvent) {
    const next = { ArrowRight: active + 1, ArrowLeft: active - 1, Home: 0, End: tabs.length - 1 }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    const target = (next + tabs.length) % tabs.length;
    setOpen(target);
    buttons.current[target]?.focus();
  }

  return (
    <section aria-label="Case file" className="min-w-0">
      <div role="tablist" aria-label="Case file" onKeyDown={move} className="flex gap-1 overflow-x-auto border-b border-line p-0.5 pb-0">
        {tabs.map(({ name }, i) => (
          <button key={name} ref={(el) => { buttons.current[i] = el; }} type="button" role="tab" id={`tab-${i}`} aria-selected={i === active} aria-controls="case-file"
            tabIndex={i === active ? 0 : -1} onClick={() => setOpen(i)}
            className={`border-b-2 px-3 py-2.5 whitespace-nowrap ${i === active ? "border-link font-semibold" : "border-transparent text-muted hover:text-ink"}`}>
            {name}
          </button>
        ))}
      </div>
      <div role="tabpanel" id="case-file" aria-labelledby={`tab-${active}`} tabIndex={0} className="pt-5">{tabs[active].content}</div>
    </section>
  );
}

function Evidence({ report, unproven, onPoint }: { report: Report; unproven: number; onPoint: Point }) {
  return (
    <>
      <ul className="space-y-2">
        {report.findings.map((f, i) => <li key={i}><Finding claim={f.claim} ids={f.payment_ids} onPoint={onPoint} /></li>)}
      </ul>
      <p className={`mt-3 text-sm ${unproven ? "text-alarm" : "text-muted"}`}>
        {unproven
          ? `Careful: ${unproven} of these ${unproven === 1 ? "names" : "name"} no payment that the team looked at.`
          : "Checked by code: the team really looked at every payment named here."}
      </p>
      <h3 className="mt-6 font-semibold">The innocent explanation</h3>
      <p className="mt-1 leading-relaxed">{report.innocent_explanation}</p>
    </>
  );
}

function Argument({ steps, draft, finalReport, onPoint }: { steps: Step[]; draft: Report; finalReport: Report; onPoint: Point }) {
  const review = steps.find((s) => s.type === "review")?.review;
  const changed = finalReport.recommendation !== draft.recommendation;
  return (
    <>
      <p>
        The investigator wanted to <strong>{RECOMMENDATION_WORDS[draft.recommendation].toLowerCase()}</strong>.{" "}
        {review && <>The skeptic said <strong>{RECOMMENDATION_WORDS[review.recommendation].toLowerCase()}</strong>. {changed ? "The lead changed the result." : "The lead kept the result."}</>}
      </p>
      <ol className="mt-4 space-y-2">
        {draft.findings.map((f, i) => {
          const check = review?.checks.find((c) => c.finding === i + 1);
          return <li key={i}><Finding claim={f.claim} ids={f.payment_ids} onPoint={onPoint}>{check && <Verdict check={check} />}</Finding></li>;
        })}
      </ol>
      {review && review.missed.length > 0 && (
        <>
          <h3 className="mt-6 font-semibold">What the skeptic found on top</h3>
          <ul className="mt-2 space-y-2">{review.missed.map((f, i) => <li key={i}><Finding claim={f.claim} ids={f.payment_ids} onPoint={onPoint} /></li>)}</ul>
        </>
      )}
      {review && <><h3 className="mt-6 font-semibold">Best argument for the customer</h3><p className="mt-1 leading-relaxed">{review.strongest_point}</p></>}
    </>
  );
}

function Rules({ duties, warning_signs }: { duties: Rule[]; warning_signs: Rule[] }) {
  return (
    <>
      {[["What the bank must do", duties] as const, ["Official warning signs that match", warning_signs] as const].map(([title, rules]) => rules.length > 0 && (
        <div key={title} className="mb-6">
          <h3 className="font-semibold">{title}</h3>
          <ul className="mt-1 divide-y divide-line">
            {rules.map((rule, i) => (
              <li key={i} className="py-4">
                <p className="leading-relaxed">{rule.why}</p>
                <blockquote className="mt-2 border-s-2 border-flow ps-3 text-sm text-muted">“{rule.quote}”</blockquote>
                <a href={rule.url} target="_blank" rel="noreferrer" className="mt-1 inline-block text-sm text-link underline-offset-4 hover:underline">{rule.source}, {rule.place}, page {rule.page}</a>
              </li>
            ))}
          </ul>
        </div>
      ))}
      <p className="text-sm text-muted">Checked by code: every quote is word for word from the official text. The Central Bank guidance is from June 2021.</p>
    </>
  );
}

const MATCH_WORDS: Record<NameMatch["details"], string> = {
  "same birth year": "The birth year fits too.",
  "different birth year": "Probably someone else: the birth year does not fit.",
  "different nationality": "The nationality is different, but that alone does not rule it out.",
  "nothing rules it out": "The list has no other details to compare.",
};

function Customer({ alert: { customer, risk_model: risk, name_check: check, bank_name } }: { alert: Alert }) {
  const facts = [["Born", customer.birth_year], ["Nationality", customer.nationality], ["Business", customer.business], ["Customer since", customer.since], ["Bank", bank_name]];
  return (
    <div className="space-y-6">
      <div>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3">
          {facts.map(([label, value]) => <div key={label}><dt className="text-sm text-muted">{label}</dt><dd>{value}</dd></div>)}
        </dl>
        <p className="mt-3 text-sm text-muted">This person is made up. The agents do not see these details.</p>
      </div>
      <div>
        <h3 className="font-semibold">Sanctions check: {check.needs_a_person ? "possible match" : check.matches.length > 0 ? "similar name" : "no match"}</h3>
        <ul className="mt-2 space-y-3">
          {check.matches.map((match) => (
            <li key={match.id} className={`rounded border bg-panel px-4 py-3 ${match.details === "different birth year" ? "border-line" : "border-alarm"}`}>
              <p><strong>{match.listed_name}</strong>{match.birth_years.length > 0 && `, born ${match.birth_years.join(" or ")}`}</p>
              <p className="text-sm text-muted">{match.list}, {match.id}, {Math.round(match.score * 100)}% alike</p>
              <p className="mt-1">{MATCH_WORDS[match.details]}</p>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-sm text-muted">Compared in Arabic and English with {check.entries_checked.toLocaleString("en-US")} people on the UN and US lists. A similar name is not proof.</p>
      </div>
      <div>
        <h3 className="font-semibold">Risk model: {risk.level}</h3>
        {risk.main_reasons.length > 0 && (
          <><p className="mt-2 text-sm text-muted">What raises the score</p><ul className="list-disc ps-5">{risk.main_reasons.map((r) => <li key={r}>{r}</li>)}</ul></>
        )}
        {risk.ordinary_accounts_that_score_this_high && (
          <p className="mt-2 text-sm text-muted">
            This score or higher: {risk.ordinary_accounts_that_score_this_high} of ordinary accounts, {risk.known_laundering_accounts_that_score_this_high} of known laundering accounts.
          </p>
        )}
      </div>
    </div>
  );
}

function Steps({ steps }: { steps: Step[] }) {
  const seen = new Map(steps.flatMap((s) => (s.type === "tool_result" ? [[s.id, s.payments.length] as const] : [])));
  const calls = steps.filter((s) => s.type === "tool_call");
  return (
    <>
      <p className="text-muted">There is no fixed path. After each step, the agents choose which account or payment to look at next.</p>
      <ol className="mt-3 divide-y divide-line text-sm">
        {calls.map((call) => (
          <li key={call.id} className="grid gap-x-4 py-2 sm:grid-cols-[8rem_1fr_auto]">
            <span className="font-medium">{AGENT_WORDS[call.agent]}</span><span>{describeStep(call)}</span>
            <span className="text-muted">{seen.get(call.id) ? countPayments(seen.get(call.id)!) : ""}</span>
          </li>
        ))}
      </ol>
    </>
  );
}

function Payments({ payments, suspicious }: { payments: Payment[]; suspicious: Set<number> }) {
  const rows = payments.toSorted((a, b) => Number(suspicious.has(b.payment_id)) - Number(suspicious.has(a.payment_id)) || a.time.localeCompare(b.time));
  return (
    <div className="max-h-[34rem] overflow-auto rounded border border-line bg-panel">
      <table className="w-full text-left font-mono text-xs">
        <caption className="sr-only">Every payment the team looked at, suspicious ones first</caption>
        <thead className="sticky top-0 bg-panel font-sans text-sm text-muted">
          <tr>{["Payment", "Time", "From", "To", "In dollars", "Amount"].map((h) => <th key={h} scope="col" className="px-2.5 py-2 font-normal whitespace-nowrap">{h}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((p) => (
            <tr key={p.payment_id} className={`border-t border-line whitespace-nowrap ${suspicious.has(p.payment_id) ? "text-alarm" : ""}`}>
              <td className="px-2.5 py-2">#{p.payment_id}{suspicious.has(p.payment_id) && <span className="sr-only"> suspicious</span>}</td>
              {[p.time, p.from, p.to, dollars(p.usd), p.amount].map((value, i) => <td key={i} className="px-2.5 py-2">{value}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
