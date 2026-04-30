'use client'
import { useState, useRef } from 'react'
import { Play, Loader2, CheckCircle, AlertCircle } from 'lucide-react'
import PasswordModal from './PasswordModal'

type Status = 'idle' | 'loading' | 'success' | 'error'

const TIMEOUT_MS   = 10 * 60 * 1000  // 10분 — 초과 시 자동 idle 복귀
const RESET_MS     = 5_000            // 성공/실패 표시 후 idle 복귀 대기

interface Props {
  label: string
  action: string
  payload?: Record<string, unknown>
  onComplete?: (data: unknown) => void
  size?: 'sm' | 'md'
}

export default function RunButton({ label, action, payload, onComplete, size = 'md' }: Props) {
  const [status,    setStatus]    = useState<Status>('idle')
  const [message,   setMessage]   = useState('')
  const [showModal, setShowModal] = useState(false)
  const abortRef  = useRef<AbortController | null>(null)
  const resetRef  = useRef<ReturnType<typeof setTimeout> | null>(null)

  const scheduleReset = () => {
    if (resetRef.current) clearTimeout(resetRef.current)
    resetRef.current = setTimeout(() => {
      setStatus('idle')
      setMessage('')
    }, RESET_MS)
  }

  const execute = async (password: string) => {
    // 이전 타임아웃 정리
    if (resetRef.current)  clearTimeout(resetRef.current)
    if (abortRef.current)  abortRef.current.abort()

    const controller = new AbortController()
    abortRef.current = controller
    setStatus('loading')
    setMessage('')

    // 10분 초과 → 자동 idle 복귀
    const timeout = setTimeout(() => {
      controller.abort()
      setStatus('idle')
      setMessage('')
    }, TIMEOUT_MS)

    try {
      const res = await fetch('/api/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password, action, payload: payload ?? {} }),
        signal: controller.signal,
      })
      clearTimeout(timeout)

      const data = await res.json()
      if (res.ok) {
        setStatus('success')
        setMessage(data.message ?? '완료')
        onComplete?.(data)
      } else {
        setStatus('error')
        setMessage(data.error ?? '실행 실패')
      }
      scheduleReset()
    } catch (e) {
      clearTimeout(timeout)
      if ((e as Error).name === 'AbortError') return  // 타임아웃이 이미 처리함
      setStatus('error')
      setMessage('연결 오류')
      scheduleReset()
    }
  }

  const px = size === 'sm' ? 'px-3 py-1.5 text-xs' : 'px-4 py-2 text-sm'
  const bg =
    status === 'loading' ? 'bg-slate-700 cursor-not-allowed text-slate-300' :
    status === 'success'  ? 'bg-emerald-700 text-white' :
    status === 'error'    ? 'bg-red-700 text-white' :
    'bg-blue-600 hover:bg-blue-500 text-white'

  return (
    <div className="flex items-center gap-3 flex-wrap">
      <button
        onClick={() => { if (status !== 'loading') setShowModal(true) }}
        disabled={status === 'loading'}
        className={`flex items-center gap-2 rounded-lg font-medium transition-all ${px} ${bg}`}
      >
        {status === 'loading' && <Loader2 size={14} className="animate-spin" />}
        {status === 'success' && <CheckCircle size={14} />}
        {status === 'error'   && <AlertCircle size={14} />}
        {status === 'idle'    && <Play size={14} />}
        {status === 'loading' ? '실행 중…' : label}
      </button>

      {message && (
        <span className={`text-xs ${status === 'error' ? 'text-red-400' : 'text-emerald-400'}`}>
          {message}
        </span>
      )}

      <PasswordModal
        isOpen={showModal}
        onClose={() => setShowModal(false)}
        onConfirm={execute}
        title={label}
      />
    </div>
  )
}
