'use client'
import { useState } from 'react'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import {
  TrendingUp, LayoutDashboard, Radio, Zap,
  Star, PieChart, Menu, X
} from 'lucide-react'

const NAV = [
  { href: '/',          label: '대시보드',          icon: LayoutDashboard },
  { href: '/radar',     label: 'Radar 스크리너',    icon: Radio },
  { href: '/pipeline',  label: 'AI 분석 파이프라인', icon: Zap },
  { href: '/watchlist', label: '관심종목',          icon: Star },
  { href: '/portfolio', label: '포트폴리오',         icon: PieChart },
]

function NavItem({ href, label, icon: Icon, active, onClick }: {
  href: string; label: string; icon: typeof LayoutDashboard; active: boolean; onClick?: () => void
}) {
  return (
    <Link
      href={href}
      onClick={onClick}
      className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm transition-all duration-200 ${
        active
          ? 'bg-blue-50 text-blue-600 font-semibold border border-blue-100 shadow-sm shadow-blue-50/50'
          : 'text-slate-500 hover:text-slate-900 hover:bg-slate-100/60'
      }`}
    >
      <Icon size={17} className={active ? 'text-blue-600' : 'text-slate-400'} />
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
      <div className="md:hidden fixed top-0 left-0 right-0 h-14 bg-white/95 backdrop-blur border-b border-slate-200 flex items-center justify-between px-4 z-40">
        <div className="flex items-center gap-2">
          <TrendingUp size={18} className="text-blue-600" />
          <span className="font-bold text-sm text-slate-900">Anti-Gravity</span>
        </div>
        <button onClick={() => setOpen(o => !o)} className="text-slate-500 hover:text-slate-900 p-1">
          {open ? <X size={20} /> : <Menu size={20} />}
        </button>
      </div>

      {/* Mobile overlay */}
      {open && (
        <div
          className="md:hidden fixed inset-0 bg-black/30 backdrop-blur-xs z-40"
          onClick={() => setOpen(false)}
        />
      )}

      {/* Mobile drawer */}
      <div className={`md:hidden fixed top-14 left-0 bottom-0 w-64 bg-white border-r border-slate-200 z-50 flex flex-col p-4 gap-1 transition-transform duration-300 ${open ? 'translate-x-0' : '-translate-x-full'}`}>
        {navItems}
      </div>

      {/* Desktop sidebar */}
      <aside className="hidden md:flex fixed left-0 top-0 h-full w-64 bg-white border-r border-slate-200 flex-col z-30 shadow-xs">
        {/* Brand */}
        <div className="px-5 py-6 border-b border-slate-100">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-blue-600 flex items-center justify-center shadow-md shadow-blue-600/10">
              <TrendingUp size={16} className="text-white" />
            </div>
            <div>
              <p className="font-bold text-slate-900 text-sm leading-none">Anti-Gravity</p>
              <p className="text-xs text-slate-400 mt-1">AI 가치투자 파이프라인</p>
            </div>
          </div>
        </div>

        {/* Nav */}
        <nav className="flex-1 p-4 flex flex-col gap-1 overflow-y-auto">
          {navItems}
        </nav>

        {/* Footer */}
        <div className="px-5 py-4 border-t border-slate-100">
          <p className="text-xs text-slate-400">Project Anti-Gravity v1.0</p>
        </div>
      </aside>
    </>
  )
}
