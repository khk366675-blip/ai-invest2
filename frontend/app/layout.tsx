import type { Metadata } from 'next'
import { Inter } from 'next/font/google'
import './globals.css'
import Sidebar from '@/components/Sidebar'

const inter = Inter({ subsets: ['latin'] })

export const metadata: Metadata = {
  title: 'Anti-Gravity — AI 가치투자',
  description: 'AI 기반 종목 스크리닝 · 분석 · 토론 파이프라인',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ko">
      <body className={inter.className}>
        <Sidebar />
        <main className="md:ml-64 pt-14 md:pt-0 min-h-screen">
          <div className="max-w-6xl mx-auto p-4 md:p-8">
            {children}
          </div>
        </main>
      </body>
    </html>
  )
}
