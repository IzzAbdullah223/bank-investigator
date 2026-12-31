const DOTS = 11;
const RADIUS = 80;
const LAP = 2.4; // seconds the coin needs for one round

const at = (degrees: number) => {
  const angle = ((degrees - 90) * Math.PI) / 180;
  return [(Math.cos(angle) * RADIUS).toFixed(1), (Math.sin(angle) * RADIUS).toFixed(1)] as const;
};

/** One wavy banknote line. Turned a little and drawn again, twelve of them make the engraving. */
const WAVE = `M${Array.from({ length: 181 }, (_, i) => {
  const angle = (i / 180) * 2 * Math.PI;
  const r = 42 + 15 * Math.cos(11 * angle);
  return `${(Math.cos(angle) * r).toFixed(1)} ${(Math.sin(angle) * r).toFixed(1)}`;
}).join("L")}Z`;

/** A coin runs around a circle of accounts, and each account lights up when the money arrives. */
export default function Loading() {
  return (
    <div role="status" className="grid min-h-[70vh] animate-appear place-content-center justify-items-center gap-6 px-4">
      <svg viewBox="-100 -100 200 200" aria-hidden className="w-56">
        <defs><path id="wave" d={WAVE} /></defs>
        <g className="animate-[spin_24s_linear_infinite_reverse] fill-none stroke-flow/60" strokeWidth="0.5">
          {Array.from({ length: 12 }, (_, i) => <use key={i} href="#wave" transform={`rotate(${((i * 30) / DOTS).toFixed(2)})`} />)}
        </g>
        <circle r={RADIUS} className="fill-none stroke-line" strokeWidth="1.5" />
        {Array.from({ length: DOTS }, (_, i) => {
          const [x, y] = at((i * 360) / DOTS);
          return <circle key={i} cx={x} cy={y} r="4" className="animate-arrive fill-node" style={{ animationDuration: `${LAP}s`, animationDelay: `${((i / DOTS - 1) * LAP).toFixed(2)}s` }} />;
        })}
        <g style={{ animation: `spin ${LAP}s linear infinite` }}>
          {Array.from({ length: 10 }, (_, i) => {
            const [x1, y1] = at(-9 * (i + 1));
            const [x2, y2] = at(-9 * i);
            return <path key={i} d={`M${x1} ${y1}A${RADIUS} ${RADIUS} 0 0 1 ${x2} ${y2}`} fill="none" strokeWidth="3" className="stroke-alarm-bright" opacity={(1 - i / 10).toFixed(1)} />;
          })}
          <circle cy={-RADIUS} r="7.5" className="fill-subject stroke-note" strokeWidth="1.5" />
        </g>
      </svg>
      <p className="font-display text-xl font-semibold">Following the money</p>
    </div>
  );
}
