"use client";

import { useMemo, useState } from "react";
import { Brush, CartesianGrid, ComposedChart, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Bar } from "recharts";
import { compact, pct } from "../lib/format";

const COLORS = ["#8eb4d6", "#e0b84a", "#304a63", "#5acdbc", "#c0392b"];

function thin(rows, max = 320) {
  if (rows.length <= max) return rows;
  const step = Math.ceil(rows.length / max);
  const out = rows.filter((_, index) => index % step === 0);
  if (out[out.length - 1] !== rows[rows.length - 1]) out.push(rows[rows.length - 1]);
  return out;
}

function windowPrices(prices, range) {
  if (!prices.length || range === "All") return prices;
  const last = new Date(prices[prices.length - 1].date);
  const start = new Date(last);
  if (range === "1m") start.setMonth(start.getMonth() - 1);
  else if (range === "3m") start.setMonth(start.getMonth() - 3);
  else if (range === "6m") start.setMonth(start.getMonth() - 6);
  else if (range === "1y") start.setFullYear(start.getFullYear() - 1);
  else if (range === "YTD") return prices.filter((row) => row.date.slice(0, 4) === String(last.getFullYear()));
  return prices.filter((row) => new Date(row.date) >= start);
}

export function PriceChart({ prices, currency }) {
  const [range, setRange] = useState("1y");
  const rows = useMemo(() => thin(windowPrices(prices || [], range)), [prices, range]);
  const first = rows[0]?.close;
  const last = rows[rows.length - 1]?.close;
  const change = first ? ((last - first) / first) * 100 : null;
  return (
    <div className="card pad">
      <div className="chart-tools">
        <div>
          <h3 className="section-title">Price</h3>
          <div className={change == null ? "fine" : change >= 0 ? "tone-green" : "tone-red"}>
            {change == null ? "No price history cached yet." : `${change >= 0 ? "+" : ""}${change.toFixed(1)}% over this window`}
          </div>
        </div>
        <div className="ranges">
          {["1m", "3m", "6m", "YTD", "1y", "All"].map((item) => (
            <button key={item} type="button" className={item === range ? "on" : ""} onClick={() => setRange(item)}>{item}</button>
          ))}
        </div>
      </div>
      <div style={{ height: 280 }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={rows}>
            <CartesianGrid stroke="#eef2f6" />
            <XAxis dataKey="date" minTickGap={28} tick={{ fontSize: 12 }} />
            <YAxis domain={["auto", "auto"]} tick={{ fontSize: 12 }} width={72} tickFormatter={(value) => compact(value, currency)} />
            <Tooltip formatter={(value) => compact(value, currency)} />
            <Line type="monotone" dataKey="close" stroke="#304a63" dot={false} strokeWidth={2} name="Price" />
            <Brush dataKey="date" height={24} stroke="#304a63" />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function axisTick(format, currency) {
  if (format === "percent") return (value) => `${Math.round(value * 100)}%`;
  if (format === "shares" || format === "figure") return (value) => compact(value, currency).replace(/^CHF /, "");
  return (value) => compact(value, currency);
}

export function MetricChart({ chart, currency }) {
  if (!chart?.years?.length) return null;
  const rows = chart.years.map((year, index) => {
    const row = { year };
    chart.series.forEach((series) => {
      row[series.name] = series.values[index];
    });
    return row;
  });
  const percent = chart.series.some((series) => series.format === "percent");
  const left = chart.series.find((series) => series.format !== "percent") || chart.series[0];
  return (
    <div style={{ height: 240 }}>
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={rows}>
          <CartesianGrid stroke="#eef2f6" />
          <XAxis dataKey="year" tick={{ fontSize: 12 }} />
          <YAxis yAxisId="left" tick={{ fontSize: 12 }} width={64} tickFormatter={axisTick(left.format, currency)} />
          {percent && <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 12 }} width={48} tickFormatter={(value) => `${Math.round(value * 100)}%`} />}
          <Tooltip formatter={(value, name) => {
            const series = chart.series.find((item) => item.name === name);
            if (series?.format === "percent") return pct(value);
            return compact(value, currency);
          }} />
          <Legend />
          {chart.series.map((series, index) => (
            series.type === "line" ? (
              <Line key={series.name} yAxisId={series.format === "percent" ? "right" : "left"} type="monotone" dataKey={series.name} stroke={COLORS[index % COLORS.length]} strokeWidth={2} dot={{ r: 3 }} />
            ) : (
              <Bar key={series.name} yAxisId={series.format === "percent" ? "right" : "left"} dataKey={series.name} fill={COLORS[index % COLORS.length]} />
            )
          ))}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}

export function StatementTable({ table, currency }) {
  if (!table?.rows?.length) return null;
  return (
    <div className="table-wrap">
      {table.note && <p className="note">{table.note}</p>}
      <table className="data">
        <thead>
          <tr>
            <th>Line</th>
            {table.years.map((year) => <th key={year}>{year}</th>)}
          </tr>
        </thead>
        <tbody>
          {table.rows.map((row) => (
            <tr key={row.label}>
              <td>{row.label}</td>
              {row.values.map((value, index) => {
                const color = row.colors?.[index];
                const cls = color === "green" ? "good" : color === "orange" ? "warn" : color === "red" ? "bad" : "";
                const text = row.format === "percent" ? pct(value) : row.format === "price" ? (value == null ? "—" : Number(value).toFixed(2)) : compact(value, currency);
                return <td key={`${row.label}-${index}`} className={cls}>{text}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
