import { NextRequest, NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000'

export async function GET(request: NextRequest) {
  const searchParams = request.nextUrl.searchParams
  const code = searchParams.get('code')
  const period = searchParams.get('period') || '1y'

  if (!code) {
    return NextResponse.json(
      { detail: 'code parameter is required' },
      { status: 400 }
    )
  }

  try {
    const url = `${BACKEND_URL}/prices/history?code=${encodeURIComponent(code)}&period=${encodeURIComponent(period)}`
    const res = await fetch(url, {
      headers: backendHeaders(),
    })

    if (!res.ok) {
      const error = await res.json().catch(() => ({ detail: 'Backend request failed' }))
      return NextResponse.json(error, { status: res.status })
    }

    const data = await res.json()
    return NextResponse.json(data)
  } catch (error) {
    console.error('Price history API error:', error)
    return NextResponse.json(
      { detail: 'Failed to fetch price history' },
      { status: 500 }
    )
  }
}
