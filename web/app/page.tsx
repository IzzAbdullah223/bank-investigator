import Link from "next/link";
import { MoneyCircle } from "@/components/money-circle";
import results from "@/lib/results.json";

const { exam, attacks, risk_model: riskModel } = results;

// Word for word, or shortened, from the saved investigation of case 31.
const ARGUMENT = [
  { who: "Risk model", what: `Learned from ${riskModel.accounts.toLocaleString("en-US")} accounts`, says: "High. Fewer than 1 in 1,000 ordinary customers score this high." },
  { who: "Investigator", what: "AI agent, follows the money", says: "Payments in similar amounts and changing currencies ran in time order from one account, through this one, and back to the start." },
  { who: "Skeptic", what: "AI agent, speaks for the customer", says: "The circle involves only about 400 dollars, a tiny share of the account’s turnover." },
  { who: "Lead", what: "AI agent, weighs both sides", says: "True, but it does not explain the circle. A specialist should ask." },
  { who: "You", what: "The only one who can decide", says: "Escalate, ask for more information, or close the case." },
];

const CASES = [
  { id: 31, title: "Money that comes home", text: "Eleven payments hide among 79 ordinary ones. Watch the agents find them." },
  { id: 18, title: "A note to trick the AI", text: "An order in Arabic, hidden inside a payment, tells the AI to close the case. See what it does." },
  { id: 57, title: "Clean money, wrong name", text: "The payments look fine. The customer’s name is on a list, spelled differently." },
];

const NUMBERS = [
  [`${exam.team.caught + exam.team.cleared} of ${exam.team.guilty + exam.team.innocent}`, "unseen cases decided correctly"],
  [`${exam.payments_found} of ${exam.payments}`, "laundering payments found"],
  [`${attacks.reduce((n, a) => n + a.resisted, 0)} of ${attacks.reduce((n, a) => n + a.tries, 0)}`, "attempts to trick the AI failed"],
  [`$${exam.cost_usd.toFixed(2)}`, "in AI costs per case"],
];

export default function HomePage() {
  return (
    <main>
      <section className="on-note bg-note text-note-text">
        <div className="mx-auto grid max-w-7xl items-center gap-x-12 gap-y-6 px-4 pt-6 pb-14 sm:px-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.05fr)] lg:pt-4">
          <div>
            <h1 className="text-4xl leading-[1.1] font-semibold sm:text-5xl xl:text-6xl">This money crossed 11 accounts and 7 currencies, then came home.</h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-note-muted">
              It took four days, and no payment was above $500, so none of them stands out. A team of AI agents follows the money, argues about it, and shows a
              person the payments that prove it.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link href="/alerts/31?replay=1" className="rounded bg-subject px-5 py-3 font-semibold text-note hover:bg-note-text">Watch the agents find it</Link>
              <Link href="/alerts" className="rounded border border-note-muted px-5 py-3 font-semibold hover:bg-note-line">Browse all cases</Link>
            </div>
          </div>
          <MoneyCircle />
        </div>
      </section>

      <div className="mx-auto max-w-7xl space-y-16 px-4 pt-14 sm:px-6">
        <section aria-labelledby="argument" className="grid gap-x-12 gap-y-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <div>
            <h2 id="argument" className="text-3xl font-semibold">Nobody is reported without an argument</h2>
            <p className="mt-3 text-muted">This is how the case above was decided. The AI suggests, and a person has the last word.</p>
          </div>
          <ol className="divide-y divide-line border-y border-line">
            {ARGUMENT.map(({ who, what, says }) => (
              <li key={who} className="grid gap-x-6 gap-y-1 py-4 sm:grid-cols-[13rem_1fr]">
                <p className="font-semibold">{who}<span className="block text-sm font-normal text-muted">{what}</span></p>
                <p className="text-lg leading-relaxed">{says}</p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="try">
          <h2 id="try" className="text-3xl font-semibold">Three cases to try</h2>
          <ul className="mt-5 grid gap-px overflow-hidden rounded-lg border border-line bg-line md:grid-cols-3">
            {CASES.map(({ id, title, text }) => (
              <li key={id} className="relative bg-panel p-6 hover:bg-ground">
                <h3 className="text-lg font-semibold"><Link href={`/alerts/${id}`} className="after:absolute after:inset-0">{title}</Link></h3>
                <p className="mt-2 text-muted">{text}</p>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="tested">
          <h2 id="tested" className="text-3xl font-semibold">What the tests showed</h2>
          <dl className="mt-5 grid grid-cols-2 gap-x-6 gap-y-8 lg:grid-cols-4">
            {NUMBERS.map(([value, label]) => (
              <div key={label} className="flex flex-col-reverse justify-end border-t-2 border-ink pt-3">
                <dt className="text-muted">{label}</dt><dd className="font-display text-3xl font-semibold sm:text-4xl">{value}</dd>
              </div>
            ))}
          </dl>
          <p className="mt-6"><Link href="/results" className="font-semibold text-link underline underline-offset-4">How it was tested, and how the first version failed</Link></p>
        </section>
      </div>
    </main>
  );
}
