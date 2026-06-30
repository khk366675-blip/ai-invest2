import { NextRequest, NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

export async function DELETE(req: NextRequest) {
  const backendUrl = process.env.BACKEND_URL
  if (!backendUrl) {
    return NextResponse.json({ error: 'BACKEND_URL이 설정되지 않았습니다.' }, { status: 503 })
  }

  try {
    const body = await req.json()
    const res = await fetch(`${backendUrl}/radar/candidates`, {
      method: 'DELETE',
      headers: backendHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(body ?? {}),
      cache: 'no-store',
    })
    const data = await res.json().catch(() => ({}))
    return NextResponse.json(data, { status: res.status })
  } catch (e) {
    const msg = e instanceof Error ? e.message : 'Radar 후보 제외 요청 실패'
    return NextResponse.json({ error: msg }, { status: 502 })
  }
}
