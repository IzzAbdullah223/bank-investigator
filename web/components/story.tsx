"use client";

import { useEffect, useRef } from "react";
import type { Step } from "@/lib/schemas";
import { AGENT_WORDS, countPayments, describeStep, RECOMMENDATION_WORDS } from "@/lib/words";
import { Finding, Verdict, type Point } from "./finding";

const ROLES = { investigator: "follows the money", skeptic: "speaks for the customer", lead: "weighs both sides", rules: "looks up the law" };
type Agent = keyof typeof ROLES;

/** The investigation as it happens: who is working, what they look at, and what they say to each other. */
export function Story({ steps, onPoint }: { steps: Step[]; onPoint: Point }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current;
    const newest = el?.lastElementChild;
    if (!el || !newest) return;
    // A long speech starts at its first line. Short steps stay at the bottom.
    const start = newest.getBoundingClientRect().top - el.getBoundingClientRect().top + el.scrollTop - 12;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollTo({ top: Math.min(start, el.scrollHeight), behavior: calm ? "auto" : "smooth" });
  }, [steps.length]);

  const answers = new Map(steps.flatMap((s) => (s.type === "tool_result" ? [[s.id, s.payments.length] as const] : [])));
  const draft = steps.find((s) => s.type === "draft")?.report;
  const spoken = steps.filter((s) => s.type !== "tool_result");
  const speaker = (s: Step): Agent => (s.type === "draft" ? "investigator" : s.type === "review" ? "skeptic" : s.type === "rules" ? "rules" : s.type === "tool_call" ? s.agent : "lead");
  const last = steps.at(-1);
  const next: Agent = !last ? "investigator" : last.type === "draft" ? "skeptic" : last.type === "review" ? "lead" : last.type === "tool_call" || last.type === "tool_result" ? last.agent : "rules";

  return (
    <section aria-label="The investigation" className="flex h-[30.25rem] flex-col rounded-lg border border-line bg-panel">
      <p role="status" className="flex items-center gap-3 border-b border-line px-5 py-3">
        <span className="size-2.5 animate-pulse rounded-full bg-alarm motion-reduce:animate-none" />
        <span><strong>{AGENT_WORDS[next]}</strong> <span className="text-muted">{ROLES[next]}</span></span>
      </p>
      <div ref={box} tabIndex={0} className="grow space-y-2 overflow-y-auto px-5 py-4">
        {spoken.map((step, i) => {
          const who = speaker(step);
          const first = i === 0 || speaker(spoken[i - 1]) !== who;
          return (
            <div key={i} className="animate-appear">
              {first && who === "rules" && ( // the rules are only looked up after the lead has decided to escalate
                <><h3 className="pt-4 pb-1 font-semibold">{AGENT_WORDS.lead}</h3><p className="pb-2 text-lg">I heard both sides. This goes to a specialist: <strong>escalate</strong>.</p></>
              )}
              {first && <h3 className="pt-4 pb-1 font-semibold first:pt-0">{AGENT_WORDS[who]}</h3>}
              {step.type === "tool_call" && (
                <p className="flex justify-between gap-3 text-sm text-muted">
                  <span>{describeStep(step)}</span><span className="shrink-0">{!answers.has(step.id) ? "…" : answers.get(step.id) ? countPayments(answers.get(step.id)!) : ""}</span>
                </p>
              )}
              {step.type === "draft" && (
                <>
                  <p className="py-2 text-lg">I want to <strong>{RECOMMENDATION_WORDS[step.report.recommendation].toLowerCase()}</strong> this case, because:</p>
                  <div className="space-y-2">{step.report.findings.map((f, n) => <Finding key={n} claim={f.claim} ids={f.payment_ids} onPoint={onPoint} />)}</div>
                </>
              )}
              {step.type === "review" && (
                <>
                  <p className="py-2 text-lg">I checked every claim. I say <strong>{RECOMMENDATION_WORDS[step.review.recommendation].toLowerCase()}</strong>.</p>
                  <div className="space-y-2">
                    {step.review.checks.map((check, n) => (
                      <div key={n} className="animate-appear" style={{ animationDelay: `${n * 0.5}s` }}>
                        <Finding claim={draft?.findings[check.finding - 1]?.claim ?? `Claim ${check.finding}`} ids={check.payment_ids} onPoint={onPoint}><Verdict check={check} /></Finding>
                      </div>
                    ))}
                  </div>
                </>
              )}
              {step.type === "rules" && <p className="py-2 text-lg">I found {step.rules.duties.length} things the bank must do now.</p>}
            </div>
          );
        })}
      </div>
    </section>
  );
}
