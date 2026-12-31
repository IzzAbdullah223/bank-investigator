import type { Metadata } from "next";
import Link from "next/link";
import { getAlerts } from "@/lib/api";
import { DECISION_WORDS, RECOMMENDATION_WORDS } from "@/lib/words";

export const metadata: Metadata = { title: "Cases | Bank investigator" };

const SPECIAL: Record<number, string> = { 31: "Money circle", 18: "Trick note", 57: "Name on a list" };
const COLUMNS = "md:grid-cols-[minmax(0,1.3fr)_minmax(0,1.6fr)_10rem_9rem]";

export default async function AlertsPage() {
  const alerts = await getAlerts();
  const waiting = alerts.filter((a) => !a.decision).length;
  const sorted = alerts.toSorted((a, b) => Number(!!a.decision) - Number(!!b.decision) || (b.risk_score ?? 0) - (a.risk_score ?? 0));

  return (
    <main className="mx-auto w-full max-w-7xl px-4 py-10 sm:px-6">
      <h1 className="text-4xl font-semibold">{waiting === 0 ? "Every case is decided" : `${waiting} ${waiting === 1 ? "case is" : "cases are"} waiting for you`}</h1>
      <p className="mt-2 max-w-2xl text-muted">The bank&apos;s system flagged these customers. The agents have investigated all of them, but only a person can decide.</p>
      <div className="mt-6 rounded-lg border border-line bg-panel">
        <div aria-hidden className={`hidden gap-6 px-5 py-3 text-sm text-muted md:grid ${COLUMNS}`}>
          <span>Customer</span><span>Why it was flagged</span><span>The team suggests</span><span>Your decision</span>
        </div>
        <ul>
          {sorted.map((a) => (
            <li key={a.id} className={`relative grid gap-x-6 gap-y-2 border-t border-line px-5 py-4 first:border-t-0 hover:bg-ground md:items-center md:first:border-t ${COLUMNS}`}>
              <div>
                <Link href={`/alerts/${a.id}`} className="font-semibold after:absolute after:inset-0">{a.customer}</Link>
                {SPECIAL[a.id] && <span className="ms-2 rounded border border-link px-1.5 py-0.5 text-xs whitespace-nowrap text-link">{SPECIAL[a.id]}</span>}
                <span className="block font-mono text-xs text-muted">{a.account_id}</span>
              </div>
              <p className="text-sm text-muted">{a.reason}</p>
              <p className={a.recommendation === "escalate" ? "font-medium text-alarm" : ""}>
                {a.recommendation ? RECOMMENDATION_WORDS[a.recommendation] : "Not investigated"}
                {a.risk_score !== null && <span className="ms-2 font-mono text-sm font-normal text-muted">risk {a.risk_score}</span>}
              </p>
              <p className={a.decision ? "" : "text-muted"}>{a.decision ? DECISION_WORDS[a.decision] : "Waiting"}</p>
            </li>
          ))}
        </ul>
      </div>
    </main>
  );
}
