'use client'
import { useState, useRef, useCallback } from 'react'
import { FileText, Loader2, CheckCircle, AlertCircle } from 'lucide-react'
import PasswordModal from './PasswordModal'

type Status = 'idle' | 'loading' | 'success' | 'error'

const TIMEOUT_MS = 2 * 60 * 1000 // 2분
const RESET_MS = 6_000

interface Props {
  onComplete?: (data: { ok: boolean; status: string; message: string }) => void
}

export default function RadarRefreshSummaryButton({ onComplete }: Props) {
  const [status, setStatus] = useState<Status>('idle')
  const [message, setMessage] = useState('')
  const [showModal, setShowModal] = useState(false)
  const abortRef = useRef<AbortController | null>(null)
  const resetRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const scheduleReset = useCallback(() => {
    if (resetRef.current) clearTimeout(resetRef.current)
    resetRef.current = setTimeout(() => {
      setStatus('idle')
      setMessage('')
    }, RESET_MS)
  }, [])

  const execute = useCallback(async (password: string) => {
    if (resetRef.current) clearTimeout(resetRef.current)
    if (abortRef.current) abortRef.current.abort()

    const controller = new AbortController()
    abortRef.current = controller
    setStatus('loading')
    setMessage('')

    const timeout = setTimeout(() => {
      controller.abort()
      setStatus('idle')
      setMessage('')
    }, TIMEOUT_MS)

    try {
      const res = await fetch('/api/radar/refresh-summary', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password }),
        signal: controller.signal,
      })
      clearTimeout(timeout)

      const data = await res.json().catch(() => ({
        ok: false,
        status: 'error',
        message: '응답을 파싱할 수 없습니다.',
      }))

      if (res.ok && data.ok) {
        setStatus('success')
        setMessage(
          data.status === 'partial'
            ? '요약 재생성 완료 - 일부 결과 확인 필요'
            : data.message ?? '후보 요약 재생성 완료'
        )
        onComplete?.(data)
      } else {
        setStatus('error')
        setMessage(data.message ?? '후보 요약 재생성 실패')
      }
      scheduleReset()
    } catch (e) {
      clearTimeout(timeout)
      if ((e as Error).name === 'AbortError') return
      setStatus('error')
      setMessage('연결 오류')
      scheduleReset()
    }
  }, [onComplete, scheduleReset])

  const isRunning = status === 'loading'
  const icon = isRunning ? <Loader2 size={14} className="animate-spin" /> :
    status === 'success' ? <CheckCircle size={14} /> :
    status === 'error' ? <AlertCircle size={14} /> :
    <FileText size={14} />

  return (
    <div className="flex items-center gap-3 flex-wrap">
      <button
        onClick={() => { if (!isRunning) setShowModal(true) }}
        disabled={isRunning}
        className={`flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-all ${
          isRunning
            ? 'bg-slate-200 cursor-not-allowed text-slate-700'
            : status === 'success'
            ? 'bg-emerald-700 text-white'
            : status === 'error'
            ? 'bg-red-700 text-white'
            : 'bg-slate-700 hover:bg-slate-600 text-white'
        }`}
      >
        {icon}
        {isRunning ? '요약 재생성 중...' : '후보 요약 재생성'}
      </button>

      {message && (
        <span className={`text-xs ${status === 'error' ? 'text-red-700' : 'text-emerald-700'}`}>
          {message}
        </span>
      )}

      <PasswordModal
        isOpen={showModal}
        onClose={() => setShowModal(false)}
        onConfirm={execute}
        title="후보 요약 재생성"
      />
    </div>
  )
}
