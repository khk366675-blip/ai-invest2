'use client'
import { useState } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import {
  TrendingUp, LayoutDashboard, Radio, Zap,
  MessageSquareCode, PieChart, Menu, X
} from 'lucide-react'

const NAV = [
  { href: '/',          label: '대시보드',          icon: LayoutDashboard },
  { href: '/radar',     label: 'Radar 스크리너',    icon: Radio },
  { href: '/pipeline',  label: 'AI 분석 파이프라인', icon: Zap },
  { href: '/debate',    label: '토론 에이전트',      icon: MessageSquareCode },
  { href: '/portfolio', label: '포트폴리오',         icon: PieChart },
]

function NavItem({ href, label, icon: Icon, active, onClick }: {
  href: string; label: string; icon: typeof LayoutDashboard; active: boolean; onClick?: () => void
}) {
  return (
    <Link
      href={href}
      onClick={onClick}
      className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm transition-all ${
        active
          ? 'bg-blue-600 text-white shadow-lg shadow-blue-600/20'
          : 'text-slate-400 hover:text-white hover:bg-slate-800'
      }`}
    >
      <Icon size={17} />
      <span>{label}</span>
    </Link>
  )
}

export default function Sidebar() {
  const pathname = usePathname()
  const [open, setOpen] = useState(false)

  const navItems = NAV.map(n => (
    <NavItem key={n.href} {...n} active={pathname === n.href} onClick={() => setOpen(false)} />
  ))

  return (
    <>
      {/* Mobile top bar */}
      <div className="md:hidden fixed top-0 left-0 right-0 h-14 bg-slate-950/90 backdrop-blur border-b border-slate-800 flex items-center justify-between px-4 z-40">
        <div className="flex items-center gap-2">
          <TrendingUp size={18} className="text-blue-500" />
          <span className="font-bold text-sm text-white">Anti-Gravity</span>
        </div>
        <button onClick={() => setOpen(o => !o)} className="text-slate-400 hover:text-white p-1">
          {open ? <X size={20} /> : <Menu size={20} />}
        </button>
      </div>

      {/* Mobile overlay */}
      {open && (
        <div
          className="md:hidden fixed inset-0 bg-black/60 z-40"
          onClick={() => setOpen(false)}
        />
      )}

      {/* Mobile drawer */}
      <div className={`md:hidden fixed top-14 left-0 bottom-0 w-64 bg-slate-950 border-r border-slate-800 z-50 flex flex-col p-4 gap-1 transition-transform ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        {navItems}
      </div>

      {/* Desktop sidebar */}
      <aside className="hidden md:flex fixed left-0 top-0 h-full w-64 bg-slate-950 border-r border-slate-800 flex-col z-30">
        {/* Brand */}
        <div className="px-5 py-6 border-b border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center">
              <TrendingUp size={16} className="text-white" />
            </div>
            <div>
              <p className="font-bold text-white text-sm leading-none">Anti-Gravity</p>
              <p className="text-xs text-slate-500 mt-0.5">AI 가치투자 파이프라인</p>
            </div>
          </div>
        </div>

        {/* Nav */}
        <nav className="flex-1 p-4 flex flex-col gap-1 overflow-y-auto">
          {navItems}
        </nav>

        {/* Footer */}
        <div className="px-5 py-4 border-t border-slate-800">
          <p className="text-xs text-slate-600">Project Anti-Gravity v1.0</p>
        </div>
      </aside>
    </>
  )
}
