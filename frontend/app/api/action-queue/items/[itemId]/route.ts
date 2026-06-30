import { NextRequest, NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

export async function PATCH(
  request: NextRequest,
  { params }: { params: { itemId: string } },
) {
  const backendUrl = process.env.BACKEND_URL
  if (!backendUrl) return NextResponse.json({ error: 'BACKEND_URL not set' }, { status: 503 })

  try {
    const body = await request.json().catch(() => ({}))
    const itemId = encodeURIComponent(decodeURIComponent(params.itemId))
    const res = await fetch(`${backendUrl}/action-queue/items/${itemId}`, {
      method: 'PATCH',
      cache: 'no-store',
      headers: backendHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(body),
    })
    return NextResponse.json(await res.json(), { status: res.status })
  } catch {
    return NextResponse.json({ error: 'Backend connection failed' }, { status: 502 })
  }
}
