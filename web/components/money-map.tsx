"use client";

import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY, type SimulationLinkDatum, type SimulationNodeDatum } from "d3-force";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Payment } from "@/lib/schemas";
import { dollars } from "@/lib/words";

type AccountNode = SimulationNodeDatum & { id: string };
type Arrow = { key: string; from: string; to: string; usd: number; payments: Payment[] };
type Positions = Map<string, { x: number; y: number }>;

/** One arrow per pair of accounts, however many payments went between them. */
function groupIntoArrows(payments: Payment[]): Arrow[] {
  const arrows = new Map<string, Arrow>();
  for (const p of payments) {
    if (p.from === p.to) continue; // moving money to yourself is not an arrow
    const key = `${p.from}>${p.to}`;
    const arrow = arrows.get(key) ?? { key, from: p.from, to: p.to, usd: 0, payments: [] };
    arrow.usd += p.usd;
    arrow.payments.push(p);
    arrows.set(key, arrow);
  }
  return [...arrows.values()];
}

export function MoneyMap({ payments, subject, suspicious, focused }: {
  payments: Payment[];
  subject: string;
  suspicious: Set<number>;
  focused: Set<number>; // payments behind the finding the person is pointing at
}) {
  const arrows = useMemo(() => groupIntoArrows(payments), [payments]);
  const known = useRef<Map<string, AccountNode>>(new Map());
  const svg = useRef<SVGSVGElement>(null);
  const [positions, setPositions] = useState<Positions>(new Map());
  const [size, setSize] = useState({ width: 750, height: 480 });
  const [hovered, setHovered] = useState<string | null>(null);

  useEffect(() => {
    // Accounts already on the map keep their place; new ones appear next to the account they deal with.
    const before = known.current;
    const nodes = new Map<string, AccountNode>();
    nodes.set(subject, before.get(subject) ?? { id: subject, x: 0, y: 0 });
    for (const { from, to } of arrows) {
      for (const [id, other] of [[from, to], [to, from]]) {
        if (nodes.has(id)) continue;
        const near = before.get(other) ?? nodes.get(other);
        const angle = nodes.size * 2.4;
        nodes.set(id, before.get(id) ?? { id, x: (near?.x ?? 0) + Math.cos(angle) * 40, y: (near?.y ?? 0) + Math.sin(angle) * 40 });
      }
    }
    known.current = nodes;

    const list = [...nodes.values()];
    const links: SimulationLinkDatum<AccountNode>[] = arrows.map((a) => ({ source: a.from, target: a.to }));
    const publish = () => {
      setPositions(new Map(list.map((n) => [n.id, { x: n.x ?? 0, y: n.y ?? 0 }])));
      const box = svg.current;
      if (box) setSize((s) => (s.width === box.clientWidth && s.height === box.clientHeight ? s : { width: box.clientWidth, height: box.clientHeight }));
    };
    const simulation = forceSimulation(list)
      .force("link", forceLink<AccountNode, SimulationLinkDatum<AccountNode>>(links).id((n) => n.id).distance(75))
      .force("push", forceManyBody().strength(-190))
      .force("space", forceCollide(15))
      .force("x", forceX(0).strength(0.05))
      .force("y", forceY(0).strength(0.08))
      .on("tick", publish);
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      simulation.stop().tick(300);
      publish();
    }
    return () => void simulation.stop();
  }, [arrows, subject]);

  // Zoom so that every account fits.
  const xs = [...positions.values()].map((p) => p.x);
  const ys = [...positions.values()].map((p) => p.y);
  const left = Math.min(-90, ...xs) - 35;
  const top = Math.min(-60, ...ys) - 28;
  const width = Math.max(90, ...xs) + 35 - left;
  const height = Math.max(60, ...ys) + 28 - top;
  const zoom = Math.max(width / size.width, height / size.height); // keeps text and dots the same size on screen

  const isFocused = (a: Arrow) => a.payments.some((p) => focused.has(p.payment_id));
  const isSuspicious = (a: Arrow) => a.payments.some((p) => suspicious.has(p.payment_id));
  const touches = (a: Arrow) => a.from === hovered || a.to === hovered;
  const dimOthers = focused.size > 0 || hovered !== null;
  const stands = (a: Arrow) => (focused.size > 0 ? isFocused(a) : hovered ? touches(a) : true);

  const suspiciousAccounts = new Set(arrows.filter(isSuspicious).flatMap((a) => [a.from, a.to]));
  const lit = new Set(arrows.filter(stands).flatMap((a) => [a.from, a.to]));
  const labelled = (id: string) => id === subject || id === hovered || (focused.size > 0 && lit.size <= 12 && lit.has(id));

  const mine = hovered ? arrows.filter(touches) : [];
  const total = (list: Arrow[]) => dollars(list.reduce((sum, a) => sum + a.usd, 0));

  return (
    <div className="relative h-full">
      <svg ref={svg} viewBox={`${left} ${top} ${width} ${height}`} className="h-full w-full" role="img"
        aria-label={`Money map: ${positions.size} accounts, ${payments.length} payments. The same payments are listed in the table below.`}>
        <defs>
          {["plain", "suspicious"].map((kind) => (
            <marker key={kind} id={`arrow-${kind}`} viewBox="0 0 8 8" refX="7" refY="4" markerWidth={8 * zoom} markerHeight={8 * zoom} markerUnits="userSpaceOnUse" orient="auto">
              <path d="M0 0.5 8 4 0 7.5z" className={kind === "plain" ? "fill-flow" : "fill-alarm-bright"} />
            </marker>
          ))}
        </defs>
        {arrows.map((a) => {
          const from = positions.get(a.from);
          const to = positions.get(a.to);
          if (!from || !to) return null;
          const length = Math.hypot(to.x - from.x, to.y - from.y) || 1;
          const [ux, uy] = [(to.x - from.x) / length, (to.y - from.y) / length];
          const gap = (a.to === subject ? 13 : 8) * zoom;
          const [endX, endY] = [to.x - ux * gap, to.y - uy * gap];
          const bend = length * 0.12; // so that "there" and "back" don't cover each other
          const kind = isSuspicious(a) ? "suspicious" : "plain";
          return (
            <path key={a.key} d={`M${from.x} ${from.y}Q${(from.x + endX) / 2 - uy * bend} ${(from.y + endY) / 2 + ux * bend} ${endX} ${endY}`}
              fill="none" markerEnd={`url(#arrow-${kind})`} strokeWidth={Math.min(4, 0.8 + Math.log10(a.usd + 1) * 0.35) * zoom}
              className={`transition-opacity ${kind === "suspicious" ? "stroke-alarm-bright" : "stroke-flow"} ${dimOthers && !stands(a) ? "opacity-10" : ""}`} />
          );
        })}
        {[...positions].map(([id, { x, y }]) => (
          <g key={id} transform={`translate(${x} ${y}) scale(${zoom})`} onPointerEnter={() => setHovered(id)} onPointerLeave={() => setHovered(null)}
            className={`transition-opacity ${dimOthers && !lit.has(id) && id !== subject ? "opacity-20" : ""}`}>
            <circle r="14" fill="transparent" />
            <circle r={id === subject ? 11 : 6} strokeWidth="2"
              className={`stroke-note ${id === subject ? "fill-subject" : suspiciousAccounts.has(id) ? "fill-alarm-bright" : "fill-node"}`} />
            {labelled(id) && (
              <text y={id === subject ? -17 : -11} textAnchor="middle" strokeWidth="4" paintOrder="stroke"
                className="fill-note-text stroke-note font-mono text-[12px] font-medium">{id}</text>
            )}
          </g>
        ))}
      </svg>
      {hovered && (
        <p className="pointer-events-none absolute bottom-3 left-3 rounded bg-note-text px-3 py-2 text-sm text-ink">
          <span className="font-mono">{hovered}</span>
          {" · "}sent {total(mine.filter((a) => a.from === hovered))}
          {" · "}received {total(mine.filter((a) => a.to === hovered))}
        </p>
      )}
    </div>
  );
}
