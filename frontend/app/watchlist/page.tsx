'use client'

import { useEffect, useState } from 'react'
import Link from 'next/link'
import { ArrowLeft, Star, Trash2, Plus, ExternalLink, AlertCircle, CheckCircle } from 'lucide-react'
import {
  loadWatchlist,
  addWatchlistItem,
  removeWatchlistItem,
  WatchlistItem
} from '@/lib/watchlistStorage'

export default function WatchlistPage() {
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([])
  const [codeInput, setCodeInput] = useState('')
  const [nameInput, setNameInput] = useState('')
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null)

  // Load watchlist on mount
  useEffect(() => {
    setWatchlist(loadWatchlist())
  }, [])

  // Auto-dismiss message after 3 seconds
  useEffect(() => {
    if (message) {
      const timer = setTimeout(() => {
        setMessage(null)
      }, 3000)
      return () => clearTimeout(timer)
    }
  }, [message])

  const handleAdd = (e: React.FormEvent) => {
    e.preventDefault()
    setMessage(null)

    const result = addWatchlistItem(codeInput, nameInput)
    if (result.success) {
      setWatchlist(result.list)
      setCodeInput('')
      setNameInput('')
      setMessage({ type: 'success', text: result.message })
    } else {
      setMessage({ type: 'error', text: result.message })
    }
  }

  const handleDelete = (code: string) => {
    const updated = removeWatchlistItem(code)
    setWatchlist(updated)
    setMessage({ type: 'success', text: '관심종목에서 삭제했습니다.' })
  }

  const formatDate = (isoString: string) => {
    try {
      const date = new Date(isoString)
      return date.toLocaleDateString('ko-KR', {
        year: 'numeric',
        month: 'long',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit'
      })
    } catch {
      return 'N/A'
    }
  }

  return (
    <div className="-m-3 min-h-screen bg-[#F7F8FA] p-3 text-slate-900 md:-m-5 md:p-5">
      <div className="space-y-4 max-w-4xl mx-auto">
        {/* Navigation / Header */}
        <header className="rounded-2xl border border-slate-200 bg-white px-5 py-4 shadow-sm shadow-slate-200/60">
          <div>
            <Link href="/" className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:text-blue-700">
              <ArrowLeft size={13} /> Dashboard로 돌아가기
            </Link>
            <div className="mt-1.5 flex items-center gap-2">
              <div className="w-8 h-8 rounded-lg bg-amber-500 flex items-center justify-center shadow-sm shadow-amber-100">
                <Star size={16} className="text-white fill-white" />
              </div>
              <h1 className="text-xl font-bold text-slate-950">관심종목 (Watchlist)</h1>
            </div>
            <p className="mt-1 text-xs leading-relaxed text-slate-500">
              Radar 발견 여부와 별개로 상시 감시 및 리서치가 필요한 종목들을 수동으로 추가하고 관리할 수 있습니다.
            </p>
          </div>
        </header>

        {/* Alerts */}
        {message && (
          <div
            className={`flex items-center gap-2 px-4 py-3 rounded-xl border text-sm transition-all ${
              message.type === 'success'
                ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                : 'bg-red-50 border-red-200 text-red-800'
            }`}
          >
            {message.type === 'success' ? (
              <CheckCircle size={16} className="flex-shrink-0 text-emerald-600" />
            ) : (
              <AlertCircle size={16} className="flex-shrink-0 text-red-600" />
            )}
            <span>{message.text}</span>
          </div>
        )}

        {/* Add Form Card */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm shadow-slate-200/60">
          <h2 className="text-sm font-semibold text-slate-900 mb-3">새 관심종목 추가</h2>
          <form onSubmit={handleAdd} className="flex flex-col gap-3 sm:flex-row sm:items-end">
            <div className="flex-1 space-y-1.5">
              <label htmlFor="stockCode" className="text-xs font-medium text-slate-500">
                종목코드
              </label>
              <input
                id="stockCode"
                type="text"
                maxLength={6}
                placeholder="예: 005930"
                value={codeInput}
                onChange={(e) => setCodeInput(e.target.value)}
                className="w-full h-10 px-3 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-blue-500 font-mono"
              />
            </div>
            <div className="flex-1 space-y-1.5">
              <label htmlFor="stockName" className="text-xs font-medium text-slate-500">
                종목명
              </label>
              <input
                id="stockName"
                type="text"
                placeholder="예: 삼성전자"
                value={nameInput}
                onChange={(e) => setNameInput(e.target.value)}
                className="w-full h-10 px-3 rounded-xl border border-slate-200 text-sm focus:outline-none focus:border-blue-500"
              />
            </div>
            <button
              type="submit"
              className="h-10 px-5 bg-blue-600 text-white rounded-xl text-sm font-semibold hover:bg-blue-700 active:bg-blue-800 transition-colors flex items-center justify-center gap-1.5"
            >
              <Plus size={16} />
              관심종목 추가
            </button>
          </form>
        </section>

        {/* List Section */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm shadow-slate-200/60 space-y-3">
          <h2 className="text-sm font-semibold text-slate-900">내 관심종목 목록</h2>
          
          {watchlist.length > 0 ? (
            <div className="overflow-hidden border border-slate-200 rounded-xl">
              <table className="w-full text-xs text-left">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50 text-slate-500 font-medium">
                    <th className="px-4 py-3">종목명</th>
                    <th className="px-4 py-3">종목코드</th>
                    <th className="px-4 py-3">추가일시</th>
                    <th className="px-4 py-3 text-right">관리</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {watchlist.map((item) => (
                    <tr key={item.code} className="transition-colors hover:bg-slate-50/50">
                      <td className="px-4 py-3 font-semibold text-slate-900">
                        <Link href={`/stocks/${item.code}`} className="text-blue-700 hover:underline inline-flex items-center gap-1">
                          {item.name}
                          <ExternalLink size={12} className="text-blue-400" />
                        </Link>
                      </td>
                      <td className="px-4 py-3 font-mono text-slate-500">{item.code}</td>
                      <td className="px-4 py-3 text-slate-400">{formatDate(item.created_at)}</td>
                      <td className="px-4 py-3 text-right space-x-2">
                        <Link
                          href={`/stocks/${item.code}`}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50"
                        >
                          상세보기
                        </Link>
                        <button
                          type="button"
                          onClick={() => handleDelete(item.code)}
                          className="inline-flex items-center gap-1 rounded-lg border border-red-100 bg-red-50 px-2.5 py-1.5 text-xs font-semibold text-red-600 transition-colors hover:bg-red-100 hover:border-red-200"
                        >
                          <Trash2 size={12} />
                          삭제
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-slate-200 bg-white px-4 py-10 text-center space-y-2">
              <Star size={24} className="mx-auto text-slate-300" />
              <p className="text-xs text-slate-400">아직 관심종목이 없습니다. 종목명과 종목코드를 입력해 추가하세요.</p>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
