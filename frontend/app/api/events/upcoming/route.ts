import { NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

export async function GET() {
  const backendUrl = process.env.BACKEND_URL
  if (!backendUrl) return NextResponse.json({ error: 'BACKEND_URL not set' }, { status: 503 })
  try {
    const res = await fetch(`${backendUrl}/events/upcoming`, { cache: 'no-store', headers: backendHeaders() })
    return NextResponse.json(await res.json(), { status: res.status })
  } catch {
    return NextResponse.json({ error: 'Backend connection failed' }, { status: 502 })
  }
}
