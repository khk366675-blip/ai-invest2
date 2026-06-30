import { NextRequest, NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

export async function POST(req: NextRequest) {
  const backendUrl = process.env.BACKEND_URL
  if (!backendUrl) return NextResponse.json({ error: 'BACKEND_URL not set' }, { status: 503 })
  try {
    const body = await req.json().catch(() => ({}))
    const market_regime = (body as Record<string, string>).market_regime ?? 'neutral'
    const res = await fetch(`${backendUrl}/portfolio/update`, {
      method: 'POST',
      headers: backendHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ market_regime }),
      signal: AbortSignal.timeout(300_000),
    })
    return NextResponse.json(await res.json(), { status: res.status })
  } catch {
    return NextResponse.json({ error: '백엔드 연결 실패' }, { status: 502 })
  }
}
