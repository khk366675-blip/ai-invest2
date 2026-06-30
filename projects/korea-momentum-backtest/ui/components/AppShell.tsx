import type { ReactNode } from "react";
import { Header } from "@/components/Header";
import { Sidebar } from "@/components/Sidebar";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen bg-[#070b12]">
      <Sidebar />
      <div className="lg:pl-72">
        <Header />
        <main className="px-5 py-6">{children}</main>
      </div>
    </div>
  );
}
