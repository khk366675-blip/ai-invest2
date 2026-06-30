"use client";

import { useMemo, useState } from "react";
import type { CsvRow } from "@/lib/csv";
import { formatCell, formatMoney, formatNumber, formatPercent } from "@/lib/format";
import { StatusBadge } from "@/components/StatusBadge";

type Column = {
  key: string;
  label: string;
  format?: "percent" | "money" | "number" | "integer" | "badge";
};

function renderCell(row: CsvRow, column: Column) {
  const value = row[column.key];
  if (column.format === "percent") return formatPercent(value);
  if (column.format === "money") return formatMoney(value);
  if (column.format === "number") return formatNumber(value);
  if (column.format === "integer") return formatNumber(value, 0);
  if (column.format === "badge") return <StatusBadge value={String(value ?? "-")} />;
  return formatCell(value);
}

export function DataTable({ rows, columns, empty = "아직 생성된 결과 파일이 없습니다." }: { rows: CsvRow[]; columns: Column[]; empty?: string }) {
  const [query, setQuery] = useState("");
  const filtered = useMemo(() => {
    if (!query) return rows;
    const q = query.toLowerCase();
    return rows.filter((row) => Object.values(row).some((value) => String(value ?? "").toLowerCase().includes(q)));
  }, [query, rows]);

  if (!rows.length) {
    return <div className="panel-soft p-5 text-sm text-slate-400">{empty}</div>;
  }

  return (
    <div className="panel overflow-hidden">
      <div className="border-b border-borderSoft p-3">
        <input
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search table"
          className="w-full rounded-lg border border-borderSoft bg-[#0b111d] px-3 py-2 text-sm text-slate-100 outline-none placeholder:text-slate-500 focus:border-teal-400/50"
        />
      </div>
      <div className="max-h-[520px] overflow-auto">
        <table className="w-full min-w-[760px] text-left text-sm">
          <thead className="sticky top-0 bg-[#111827] text-xs uppercase tracking-wide text-slate-500">
            <tr>
              {columns.map((column) => (
                <th key={column.key} className="px-3 py-3 font-semibold">{column.label}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-borderSoft">
            {filtered.map((row, index) => (
              <tr key={index} className="text-slate-200 hover:bg-white/[0.03]">
                {columns.map((column) => (
                  <td key={column.key} className="whitespace-nowrap px-3 py-3">
                    {renderCell(row, column)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
