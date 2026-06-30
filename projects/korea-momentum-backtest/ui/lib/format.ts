export function asNumber(value: unknown, fallback = 0): number {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string") {
    const cleaned = value.trim().replaceAll(",", "").replace("%", "");
    const num = Number(cleaned);
    if (Number.isFinite(num)) return value.includes("%") ? num / 100 : num;
  }
  return fallback;
}

export function formatPercent(value: unknown, digits = 1): string {
  return `${(asNumber(value) * 100).toFixed(digits)}%`;
}

export function formatNumber(value: unknown, digits = 2): string {
  return asNumber(value).toLocaleString("en-US", { maximumFractionDigits: digits });
}

export function formatMoney(value: unknown): string {
  return `${asNumber(value).toLocaleString("en-US", { maximumFractionDigits: 0 })} KRW`;
}

export function formatCell(value: unknown): string {
  if (value === null || value === undefined || value === "") return "-";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value === "number") return Number.isInteger(value) ? value.toLocaleString() : value.toFixed(4);
  return String(value);
}

export function signedClass(value: unknown): string {
  const n = asNumber(value);
  if (n > 0) return "text-emerald-300";
  if (n < 0) return "text-rose-300";
  return "text-slate-300";
}
