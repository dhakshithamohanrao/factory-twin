import { useState } from "react";
import { type Bar, type Machine, clock } from "./types";

const ROW = 40;
const LEFT = 44;
const WIDTH = 1080;

type Props = {
  bars: Bar[];
  machines: Machine[];
  late: Set<string>;
  now: number;
  stepNames: string[];
  customers: Record<string, string | null>;
};

export function Gantt({ bars, machines, late, now, stepNames, customers }: Props) {
  const [hover, setHover] = useState<{ bar: Bar; x: number; y: number } | null>(null);
  const end = Math.max(480, now, ...bars.map((b) => b.end)) + 10;
  const x = (t: number) => LEFT + (t / end) * (WIDTH - LEFT);
  const row = Object.fromEntries(machines.map((m, i) => [m.id, i]));
  const height = machines.length * ROW + 24;
  const hours = Array.from({ length: Math.floor(end / 60) + 1 }, (_, i) => i * 60);

  return (
    <div className="gantt">
      <svg viewBox={`0 0 ${WIDTH} ${height}`} role="img" aria-label="Schedule per machine">
        <defs>
          <pattern id="down" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" className="down-fill" />
            <line x1="0" y1="0" x2="0" y2="6" className="down-line" />
          </pattern>
        </defs>
        {hours.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={0} y2={height - 22} className="grid" />
            <text x={x(t)} y={height - 6} className="tick" textAnchor={t === 0 ? "start" : "middle"}>
              {clock(t)}
            </text>
          </g>
        ))}
        {machines.map((m, i) => (
          <g key={m.id}>
            <text x={0} y={i * ROW + ROW / 2 + 4} className="machine-name">
              {m.id}
            </text>
            {m.down_since !== null && m.expected_up !== null && (
              <rect
                x={x(m.down_since)}
                y={i * ROW + 6}
                width={Math.max(2, x(m.expected_up) - x(m.down_since))}
                height={ROW - 12}
                fill="url(#down)"
              />
            )}
          </g>
        ))}
        {bars.map((b) => {
          const width = Math.max(1, x(b.end) - x(b.start) - 2);
          const kind = `${late.has(b.order) ? "late" : "fine"} ${b.status}`;
          return (
            <g
              key={`${b.order}/${b.step}`}
              className={`bar ${kind}`}
              onMouseMove={(e) => setHover({ bar: b, x: e.clientX, y: e.clientY })}
              onMouseLeave={() => setHover(null)}
            >
              <rect x={x(b.start) + 1} y={row[b.machine] * ROW + 6} width={width} height={ROW - 12} rx={3} />
              {width > 26 && (
                <text x={x(b.start) + 1 + width / 2} y={row[b.machine] * ROW + ROW / 2 + 4} textAnchor="middle">
                  {b.order}
                </text>
              )}
            </g>
          );
        })}
        <line x1={x(now)} x2={x(now)} y1={0} y2={height - 22} className="now" />
      </svg>
      {hover && (
        <div className="tooltip" style={{ left: hover.x + 12, top: hover.y + 12 }}>
          <strong>
            {hover.bar.order}{customers[hover.bar.order] ? ` for ${customers[hover.bar.order]}` : ""}, {stepNames[hover.bar.step] ?? `step ${hover.bar.step + 1}`}
          </strong>
          <br />
          {hover.bar.machine}, {clock(hover.bar.start)} to {clock(hover.bar.end)}
          <br />
          {{ pending: "Planned", running: "Running", done: "Finished" }[hover.bar.status]}
          {late.has(hover.bar.order) ? ", order late" : ""}
        </div>
      )}
      <div className="legend">
        <span><i className="key fine" />On time</span>
        <span><i className="key late" />Order late</span>
        <span><i className="key fine pending" />Planned</span>
        <span><i className="key down" />Machine down, expected repair</span>
      </div>
    </div>
  );
}
