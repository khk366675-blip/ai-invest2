import { signedClass } from "@/lib/format";

type KpiCardProps = {
  label: string;
  value: string;
  tone?: "positive" | "negative" | "neutral" | "auto";
  caption?: string;
};

export function KpiCard({ label, value, tone = "neutral", caption }: KpiCardProps) {
  const color = tone === "auto" ? signedClass(value) : tone === "positive" ? "text-emerald-300" : tone === "negative" ? "text-rose-300" : "text-white";
  return (
    <div className="panel p-4">
      <div className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`mt-3 text-2xl font-semibold ${color}`}>{value}</div>
      {caption ? <div className="mt-2 text-xs text-slate-400">{caption}</div> : null}
    </div>
  );
}
