"use client";

import { usePathname } from "next/navigation";
import { ShieldCheck } from "lucide-react";

const titles: Record<string, string> = {
  "/dashboard": "Dashboard",
  "/current-signal": "Current Signal",
  "/order-plan": "Order Plan",
  "/backtest": "Backtest",
  "/rebalance-frequency": "Rebalance Frequency",
  "/daily-monitoring": "Daily Monitoring",
  "/settings": "Settings",
};

export function Header() {
  const pathname = usePathname();
  return (
    <header className="sticky top-0 z-10 border-b border-borderSoft bg-[#070b12]/90 px-5 py-4 backdrop-blur">
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div>
          <h1 className="text-xl font-semibold text-white">{titles[pathname] ?? "Dashboard"}</h1>
          <p className="text-sm text-slate-400">Variant A monthly rebalance with alert-only daily monitoring.</p>
        </div>
        <div className="flex items-center gap-2 rounded-lg border border-amber-400/25 bg-amber-400/10 px-3 py-2 text-xs text-amber-100">
          <ShieldCheck size={16} />
          Review only. No broker API. No automated orders.
        </div>
      </div>
    </header>
  );
}
