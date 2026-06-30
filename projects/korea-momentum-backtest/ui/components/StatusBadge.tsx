export function StatusBadge({ value }: { value: string }) {
  const normalized = value.toLowerCase();
  const cls =
    normalized.includes("buy") || normalized.includes("normal") || normalized.includes("ok")
      ? "border-emerald-400/25 bg-emerald-400/10 text-emerald-200"
      : normalized.includes("sell") || normalized.includes("alert")
        ? "border-rose-400/25 bg-rose-400/10 text-rose-200"
        : normalized.includes("watch") || normalized.includes("warn")
          ? "border-amber-400/25 bg-amber-400/10 text-amber-200"
          : "border-slate-400/20 bg-slate-400/10 text-slate-200";
  return <span className={`inline-flex rounded-md border px-2 py-1 text-xs font-medium ${cls}`}>{value}</span>;
}
