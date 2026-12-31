/** Eleven real payments from case 31, in the order they were made. The last one ends where the first one began. */
const PAYMENTS = [
  ["29,242", "RUB"], ["26,524", "INR"], ["364", "CHF"], ["357", "CHF"], ["333", "EUR"], ["1,462", "SAR"],
  ["1,517", "ILS"], ["449", "USD"], ["34,940", "RUB"], ["490", "USD"], ["401", "EUR"],
] as const;
const RADIUS = 190;
const SUBJECT = 3; // the customer under review sits between the third and fourth payment

const point = (angle: number, radius: number) => [Math.cos(angle) * radius, Math.sin(angle) * radius] as const;
const angleOf = (i: number) => (i / PAYMENTS.length) * 2 * Math.PI - Math.PI / 2;
const f = (n: number) => n.toFixed(1);

/** The fine wavy lines of a banknote. */
function engraving(ring: number): string {
  const dots = Array.from({ length: 361 }, (_, i) => {
    const angle = (i / 360) * 2 * Math.PI;
    return point(angle, 96 + 34 * Math.cos(11 * angle + (ring * Math.PI) / 6)).map(f).join(" ");
  });
  return `M${dots.join("L")}Z`;
}

export function MoneyCircle() {
  return (
    <svg viewBox="-300 -262 600 524" className="w-full" role="img"
      aria-label="A circle of eleven payments through eleven accounts and seven currencies: rouble, rupee, franc, euro, riyal, shekel and dollar. It ends at the account where it started.">
      <defs>
        <marker id="circle-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="11" markerHeight="11" markerUnits="userSpaceOnUse" orient="auto">
          <path d="M0 0.5 8 4 0 7.5z" className="fill-alarm-bright" />
        </marker>
      </defs>
      {Array.from({ length: 12 }, (_, ring) => <path key={ring} d={engraving(ring)} fill="none" strokeWidth="0.7" className="stroke-flow/45" />)}
      {PAYMENTS.map(([amount, currency], i) => {
        const [from, to] = [angleOf(i) + 0.075, angleOf(i + 1) - 0.085];
        const [x1, y1] = point(from, RADIUS);
        const [x2, y2] = point(to, RADIUS);
        const [labelX, labelY] = point((from + to) / 2, RADIUS + 34);
        const delay = { animationDelay: `${0.3 + i * 0.4}s` };
        return (
          <g key={i}>
            <path d={`M${f(x1)} ${f(y1)}A${RADIUS} ${RADIUS} 0 0 1 ${f(x2)} ${f(y2)}`} pathLength={1} strokeDasharray="1" fill="none" strokeWidth="3"
              markerEnd="url(#circle-arrow)" className="animate-travel stroke-alarm-bright" style={delay} />
            <g className="animate-appear" style={delay}>
              <text x={f(labelX)} y={f(labelY)} textAnchor="middle" className="fill-note-text font-mono text-[15px] max-sm:hidden">{amount}</text>
              <text x={f(labelX)} y={f(labelY + 16)} textAnchor="middle" className="fill-note-muted font-mono text-[13px] max-sm:hidden">{currency}</text>
              <text x={f(labelX)} y={f(labelY + 8)} textAnchor="middle" className="fill-note-text font-mono text-[23px] sm:hidden">{currency}</text>
            </g>
          </g>
        );
      })}
      {PAYMENTS.map((_, i) => {
        const [x, y] = point(angleOf(i), RADIUS);
        return <circle key={i} cx={f(x)} cy={f(y)} r={i === SUBJECT ? 11 : 6.5} className={i === SUBJECT ? "fill-subject" : "fill-alarm-bright"} />;
      })}
    </svg>
  );
}
