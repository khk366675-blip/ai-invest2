import { NextRequest, NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

const backend = () => process.env.BACKEND_URL

export async function GET() {
  const url = backend()
  if (!url) return NextResponse.json({ error: 'BACKEND_URL not set' }, { status: 503 })
  try {
    const res = await fetch(`${url}/portfolio/positions`, { cache: 'no-store', headers: backendHeaders() })
    return NextResponse.json(await res.json(), { status: res.status })
  } catch {
    return NextResponse.json({ error: '백엔드 연결 실패' }, { status: 502 })
  }
}

export async function POST(req: NextRequest) {
  const url = backend()
  if (!url) return NextResponse.json({ error: 'BACKEND_URL not set' }, { status: 503 })
  try {
    const body = await req.json()
    const res = await fetch(`${url}/portfolio/positions`, {
      method: 'POST',
      headers: backendHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(body),
    })
    return NextResponse.json(await res.json(), { status: res.status })
  } catch {
    return NextResponse.json({ error: '백엔드 연결 실패' }, { status: 502 })
  }
}
