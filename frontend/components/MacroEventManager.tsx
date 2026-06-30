'use client'

import { useState, useEffect } from 'react'
import { X, Plus, Calendar, Clock, AlertCircle, Trash2, Edit2, Check } from 'lucide-react'

type MacroEvent = {
  id?: string
  date: string
  time?: string
  country?: string
  category?: string
  title: string
  importance?: 'high' | 'medium' | 'low'
  description?: string
  source?: string
}

type MacroEventManagerProps = {
  onClose: () => void
  onSave: () => void
}

const CATEGORIES = [
  { value: 'inflation', label: '물가' },
  { value: 'rates', label: '금리' },
  { value: 'jobs', label: '고용' },
  { value: 'growth', label: '성장' },
  { value: 'pmi', label: 'PMI' },
  { value: 'energy', label: '에너지' },
  { value: 'korea', label: '한국' },
  { value: 'market_structure', label: '시장구조' },
  { value: 'earnings', label: '실적' },
  { value: 'other', label: '기타' },
]

const PRESETS: Partial<MacroEvent>[] = [
  { title: 'US CPI', country: 'US', category: 'inflation', importance: 'high' },
  { title: 'FOMC 회의', country: 'US', category: 'rates', importance: 'high' },
  { title: '한국 금통위', country: 'KR', category: 'rates', importance: 'high' },
  { title: 'US 고용지표', country: 'US', category: 'jobs', importance: 'high' },
  { title: 'US GDP', country: 'US', category: 'growth', importance: 'medium' },
]

export default function MacroEventManager({ onClose, onSave }: MacroEventManagerProps) {
  const [events, setEvents] = useState<MacroEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [editingEvent, setEditingEvent] = useState<MacroEvent | null>(null)
  const [showForm, setShowForm] = useState(false)
  const [formData, setFormData] = useState<MacroEvent>({
    date: new Date().toISOString().split('T')[0],
    time: '',
    country: '',
    category: '',
    title: '',
    importance: 'medium',
    description: '',
    source: '',
  })

  useEffect(() => {
    loadEvents()
  }, [])

  async function loadEvents() {
    try {
      setLoading(true)
      const res = await fetch('/api/events/macro-manual', { cache: 'no-store' })
      const data = await res.json()
      if (data.events) {
        setEvents(data.events)
      }
    } catch (err) {
      setError('이벤트를 불러오지 못했습니다.')
    } finally {
      setLoading(false)
    }
  }

  function resetForm() {
    setFormData({
      date: new Date().toISOString().split('T')[0],
      time: '',
      country: '',
      category: '',
      title: '',
      importance: 'medium',
      description: '',
      source: '',
    })
    setEditingEvent(null)
    setShowForm(false)
  }

  function handleEdit(event: MacroEvent) {
    setFormData({ ...event })
    setEditingEvent(event)
    setShowForm(true)
  }

  function applyPreset(preset: Partial<MacroEvent>) {
    setFormData(prev => ({ ...prev, ...preset }))
    setShowForm(true)
  }

  async function handleSave() {
    if (!formData.title || !formData.date) {
      setError('제목과 날짜는 필수입니다.')
      return
    }
    try {
      setSaving(true)
      setError(null)
      const res = await fetch('/api/events/macro-manual', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(formData),
      })
      if (!res.ok) {
        const errorData = await res.json()
        throw new Error(errorData.detail || '저장 실패')
      }
      await loadEvents()
      resetForm()
      onSave()
    } catch (err) {
      setError(err instanceof Error ? err.message : '저장 중 오류가 발생했습니다.')
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete(eventId: string) {
    if (!confirm('이 이벤트를 삭제하시겠습니까?')) return
    try {
      setSaving(true)
      setError(null)
      const res = await fetch(`/api/events/macro-manual/${eventId}`, { method: 'DELETE' })
      if (!res.ok) {
        const errorData = await res.json()
        throw new Error(errorData.detail || '삭제 실패')
      }
      await loadEvents()
      onSave()
    } catch (err) {
      setError(err instanceof Error ? err.message : '삭제 중 오류가 발생했습니다.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
      <div className="max-h-[90vh] w-full max-w-4xl overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-200 bg-slate-50 px-6 py-4">
          <div className="flex items-center gap-2">
            <Calendar size={20} className="text-blue-600" />
            <h2 className="text-lg font-semibold text-slate-950">이벤트 관리</h2>
          </div>
          <button onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-200 hover:text-slate-600">
            <X size={20} />
          </button>
        </div>
        <div className="max-h-[calc(90vh-80px)] overflow-y-auto p-6">
          {error && (
            <div className="mb-4 flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
              <AlertCircle size={16} />
              <span>{error}</span>
            </div>
          )}
          {!showForm && (
            <div className="mb-6">
              <h3 className="mb-2 text-sm font-semibold text-slate-700">빠른 입력</h3>
              <div className="flex flex-wrap gap-2">
                {PRESETS.map((preset, i) => (
                  <button key={i} onClick={() => applyPreset(preset)} className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 hover:border-blue-300 hover:bg-blue-50">
                    {preset.title}
                  </button>
                ))}
                <button onClick={() => setShowForm(true)} className="flex items-center gap-1 rounded-lg border border-blue-300 bg-blue-50 px-3 py-1.5 text-sm font-medium text-blue-700 hover:bg-blue-100">
                  <Plus size={14} />
                  직접 입력
                </button>
              </div>
            </div>
          )}
          {showForm && (
            <div className="mb-6 rounded-lg border border-slate-200 bg-slate-50 p-4">
              <div className="mb-4 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-slate-700">{editingEvent ? '이벤트 수정' : '새 이벤트'}</h3>
                <button onClick={resetForm} className="text-sm text-slate-500 hover:text-slate-700">취소</button>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">날짜 <span className="text-red-500">*</span></label>
                  <input type="date" value={formData.date} onChange={e => setFormData(prev => ({ ...prev, date: e.target.value }))} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">시간</label>
                  <input type="time" value={formData.time || ''} onChange={e => setFormData(prev => ({ ...prev, time: e.target.value }))} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-medium text-slate-700">제목 <span className="text-red-500">*</span></label>
                  <input type="text" value={formData.title} onChange={e => setFormData(prev => ({ ...prev, title: e.target.value }))} placeholder="예: US CPI 발표" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">국가</label>
                  <input type="text" value={formData.country || ''} onChange={e => setFormData(prev => ({ ...prev, country: e.target.value }))} placeholder="예: US, KR" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">분류</label>
                  <select value={formData.category || ''} onChange={e => setFormData(prev => ({ ...prev, category: e.target.value }))} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
                    <option value="">선택</option>
                    {CATEGORIES.map(cat => (<option key={cat.value} value={cat.value}>{cat.label}</option>))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">중요도</label>
                  <select value={formData.importance || 'medium'} onChange={e => setFormData(prev => ({ ...prev, importance: e.target.value as 'high' | 'medium' | 'low' }))} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
                    <option value="high">높음</option>
                    <option value="medium">보통</option>
                    <option value="low">낮음</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-700">출처</label>
                  <input type="text" value={formData.source || ''} onChange={e => setFormData(prev => ({ ...prev, source: e.target.value }))} placeholder="예: BLS, Fed" className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-medium text-slate-700">설명</label>
                  <textarea value={formData.description || ''} onChange={e => setFormData(prev => ({ ...prev, description: e.target.value }))} placeholder="추가 설명 (선택)" rows={2} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" />
                </div>
              </div>
              <div className="mt-4 flex justify-end gap-2">
                <button onClick={resetForm} className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-slate-700 hover:bg-slate-100">취소</button>
                <button onClick={handleSave} disabled={saving || !formData.title || !formData.date} className="flex items-center gap-1 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50">
                  <Check size={14} />
                  {saving ? '저장 중...' : editingEvent ? '수정' : '저장'}
                </button>
              </div>
            </div>
          )}
          <div>
            <h3 className="mb-2 text-sm font-semibold text-slate-700">등록된 이벤트 ({events.length}개)</h3>
            {loading ? (
              <p className="py-8 text-center text-sm text-slate-500">로딩 중...</p>
            ) : events.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-500">등록된 이벤트가 없습니다.</p>
            ) : (
              <div className="space-y-2">
                {events.map((event, i) => (
                  <div key={event.id || i} className="flex items-start justify-between rounded-lg border border-slate-200 bg-white p-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-medium text-slate-900">{event.title}</span>
                        {event.importance === 'high' && (
                          <span className="rounded border border-red-200 bg-red-50 px-1.5 py-0.5 text-[10px] font-medium text-red-700">중요</span>
                        )}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                        <span className="flex items-center gap-1"><Calendar size={12} />{event.date}</span>
                        {event.time && (<span className="flex items-center gap-1"><Clock size={12} />{event.time}</span>)}
                        {event.category && (<span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5">{CATEGORIES.find(c => c.value === event.category)?.label || event.category}</span>)}
                        {event.country && <span>{event.country}</span>}
                      </div>
                    </div>
                    <div className="flex gap-1">
                      <button onClick={() => handleEdit(event)} className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"><Edit2 size={14} /></button>
                      <button onClick={() => event.id && handleDelete(event.id)} disabled={saving} className="rounded p-1 text-slate-400 hover:bg-red-100 hover:text-red-600 disabled:opacity-50"><Trash2 size={14} /></button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
