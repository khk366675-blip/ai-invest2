import { NextRequest, NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

export async function GET(
  _request: NextRequest,
  { params }: { params: { code: string } },
) {
  const backendUrl = process.env.BACKEND_URL
  if (!backendUrl) return NextResponse.json({ error: 'BACKEND_URL not set' }, { status: 503 })
  try {
    const res = await fetch(
      `${backendUrl}/price-scenarios/${encodeURIComponent(params.code)}`,
      {
        cache: 'no-store',
        headers: backendHeaders(),
      },
    )
    return NextResponse.json(await res.json(), { status: res.status })
  } catch {
    return NextResponse.json({ error: 'Backend connection failed' }, { status: 502 })
  }
}

export async function PUT(
  request: NextRequest,
  { params }: { params: { code: string } },
) {
  const backendUrl = process.env.BACKEND_URL
  if (!backendUrl) return NextResponse.json({ error: 'BACKEND_URL not set' }, { status: 503 })
  try {
    const body = await request.json().catch(() => ({}))
    const res = await fetch(
      `${backendUrl}/price-scenarios/${encodeURIComponent(params.code)}`,
      {
        method: 'PUT',
        cache: 'no-store',
        headers: backendHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(body),
      },
    )
    return NextResponse.json(await res.json(), { status: res.status })
  } catch {
    return NextResponse.json({ error: 'Backend connection failed' }, { status: 502 })
  }
}

export async function DELETE(
  _request: NextRequest,
  { params }: { params: { code: string } },
) {
  const backendUrl = process.env.BACKEND_URL
  if (!backendUrl) return NextResponse.json({ error: 'BACKEND_URL not set' }, { status: 503 })
  try {
    const res = await fetch(
      `${backendUrl}/price-scenarios/${encodeURIComponent(params.code)}`,
      {
        method: 'DELETE',
        cache: 'no-store',
        headers: backendHeaders(),
      },
    )
    return NextResponse.json(await res.json(), { status: res.status })
  } catch {
    return NextResponse.json({ error: 'Backend connection failed' }, { status: 502 })
  }
}
