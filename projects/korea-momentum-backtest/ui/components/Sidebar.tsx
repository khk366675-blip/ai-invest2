"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Activity, AlertTriangle, BarChart3, ClipboardList, Gauge, LineChart, Settings, Target } from "lucide-react";

const groups = [
  {
    label: "Overview",
    items: [
      { href: "/dashboard", label: "Dashboard", icon: Gauge },
      { href: "/current-signal", label: "Current Signal", icon: Target },
      { href: "/order-plan", label: "Order Plan", icon: ClipboardList },
      { href: "/daily-monitoring", label: "Daily Monitoring", icon: AlertTriangle },
    ],
  },
  {
    label: "Research",
    items: [
      { href: "/backtest", label: "Backtest", icon: LineChart },
      { href: "/rebalance-frequency", label: "Rebalance Frequency", icon: BarChart3 },
    ],
  },
  {
    label: "System",
    items: [{ href: "/settings", label: "Settings", icon: Settings }],
  },
];

export function Sidebar() {
  const pathname = usePathname();
  return (
    <aside className="fixed inset-y-0 left-0 z-20 hidden w-72 border-r border-borderSoft bg-[#0b111d] px-4 py-5 lg:block">
      <div className="mb-8 flex items-center gap-3 px-2">
        <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-teal-500/15 text-teal-300">
          <Activity size={22} />
        </div>
        <div>
          <div className="text-sm font-semibold text-white">Momentum Console</div>
          <div className="text-xs text-slate-400">Read-only strategy ops</div>
        </div>
      </div>
      <nav className="space-y-6">
        {groups.map((group) => (
          <div key={group.label}>
            <div className="mb-2 px-2 text-xs font-semibold uppercase tracking-wider text-slate-500">{group.label}</div>
            <div className="space-y-1">
              {group.items.map((item) => {
                const active = pathname === item.href || (item.href === "/dashboard" && pathname === "/");
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${
                      active ? "bg-teal-500/12 text-teal-200" : "text-slate-300 hover:bg-white/5 hover:text-white"
                    }`}
                  >
                    <Icon size={17} />
                    {item.label}
                  </Link>
                );
              })}
            </div>
          </div>
        ))}
      </nav>
    </aside>
  );
}
