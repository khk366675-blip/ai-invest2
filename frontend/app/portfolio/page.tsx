import { PieChart } from 'lucide-react'
import PortfolioManager from '@/components/PortfolioManager'

export default function PortfolioPage() {
  return (
    <div className="space-y-8">
      <div>
        <div className="flex items-center gap-2 mb-1">
          <PieChart size={20} className="text-emerald-400" />
          <h1 className="text-2xl font-bold text-white">포트폴리오</h1>
        </div>
        <p className="text-slate-400 text-sm">
          보유 종목과 비중을 수동으로 관리합니다. 데이터는 브라우저에 저장됩니다.
        </p>
      </div>
      <PortfolioManager />
    </div>
  )
}
