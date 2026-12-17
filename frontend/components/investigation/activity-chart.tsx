"use client";
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmtCompactMoney } from "@/lib/format";

type Point = { day: string; count: number; total: number; flagged: number };

export function ActivityChart({ data }: { data: Point[] }) {
  if (data.length === 0) return <div className="p-6 text-center text-muted">No transactions in this period.</div>;
  return (
    <ResponsiveContainer width="100%" height="100%">
      <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
        <CartesianGrid stroke="#1c2f4c" strokeDasharray="2 4" vertical={false} />
        <XAxis dataKey="day" tick={{ fill: "#7c90ae", fontSize: 10 }} tickLine={false} axisLine={{ stroke: "#1c2f4c" }}
          tickFormatter={(d: string) => d.slice(5)} minTickGap={24} />
        <YAxis yAxisId="v" tick={{ fill: "#7c90ae", fontSize: 10 }} tickLine={false} axisLine={false} width={52}
          tickFormatter={(v: number) => fmtCompactMoney(v)} />
        <YAxis yAxisId="c" orientation="right" tick={{ fill: "#7c90ae", fontSize: 10 }} tickLine={false} axisLine={false} width={28} allowDecimals={false} />
        <Tooltip
          contentStyle={{ background: "#101e34", border: "1px solid #2a4469", borderRadius: 2, fontSize: 11 }}
          labelStyle={{ color: "#f1f5fb" }}
          formatter={(v, name) => (name === "Value" ? fmtCompactMoney(Number(v)) : v)} />
        <Bar yAxisId="v" dataKey="total" name="Value" fill="#3d8bfd" fillOpacity={0.55} maxBarSize={10} />
        <Line yAxisId="c" dataKey="count" name="Transactions" stroke="#7c90ae" dot={false} strokeWidth={1} />
        <Line yAxisId="c" dataKey="flagged" name="ML-flagged" stroke="#ef4f5a" strokeWidth={0}
          dot={(p: { cx?: number; cy?: number; payload?: Point; index?: number }) =>
            p.payload && p.payload.flagged > 0
              ? <circle key={p.index} cx={p.cx} cy={p.cy} r={3.5} fill="#ef4f5a" />
              : <g key={p.index} />} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}
