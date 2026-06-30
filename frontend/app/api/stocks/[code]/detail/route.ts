import { NextRequest, NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

export async function GET(
  request: NextRequest,
  { params }: { params: { code: string } },
) {
  const backendUrl = process.env.BACKEND_URL
  if (!backendUrl) return NextResponse.json({ error: 'BACKEND_URL not set' }, { status: 503 })

  const name = request.nextUrl.searchParams.get('name')
  const query = name ? `?name=${encodeURIComponent(name)}` : ''
  try {
    const res = await fetch(`${backendUrl}/stocks/${encodeURIComponent(params.code)}/detail${query}`, {
      cache: 'no-store',
      headers: backendHeaders(),
    })
    return NextResponse.json(await res.json(), { status: res.status })
  } catch {
    return NextResponse.json({ error: 'Backend connection failed' }, { status: 502 })
  }
}
