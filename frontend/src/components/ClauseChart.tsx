"use client";

import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ClauseScore } from "@/lib/api";

interface Row {
  label: string;
  pct: number;
  color: string;
  detail: string;
}

function shorten(text: string, max: number): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text;
}

export default function ClauseChart({ clauses }: { clauses: ClauseScore[] }) {
  const data: Row[] = clauses.map((c) => ({
    label: `${c.no}. ${shorten(c.name, 32)}`,
    pct: c.pct === null ? 0 : Math.round(c.pct * 10) / 10,
    color: c.band?.color ?? "#cbd5e1",
    detail: c.pct === null ? "No scored checkpoints" : `${c.score} / ${c.max_score}`,
  }));

  return (
    <ResponsiveContainer width="100%" height={data.length * 26 + 30}>
      <BarChart data={data} layout="vertical" margin={{ top: 5, right: 24, bottom: 5, left: 8 }}>
        <XAxis type="number" domain={[0, 100]} unit="%" tick={{ fontSize: 12 }} />
        <YAxis type="category" dataKey="label" width={230} interval={0} tick={{ fontSize: 12 }} />
        <Tooltip
          cursor={{ fill: "rgba(15,23,42,0.05)" }}
          formatter={(value, _name, item) => [`${value}% (${(item.payload as Row).detail})`, "Compliance"]}
        />
        <Bar dataKey="pct" radius={[0, 4, 4, 0]} isAnimationActive={false}>
          {data.map((d) => (
            <Cell key={d.label} fill={d.color} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}