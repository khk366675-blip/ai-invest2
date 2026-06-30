import { NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000'

export async function GET() {
  try {
    const res = await fetch(`${BACKEND_URL}/events/macro-manual`, {
      headers: backendHeaders(),
      cache: 'no-store',
    })

    if (!res.ok) {
      const error = await res.json().catch(() => ({ error: 'Failed to fetch macro events' }))
      return NextResponse.json(error, { status: res.status })
    }

    const data = await res.json()
    return NextResponse.json(data)
  } catch (error) {
    console.error('[API] Macro events fetch error:', error)
    return NextResponse.json(
      { events: [], status: 'error', warnings: ['API connection failed'] },
      { status: 500 }
    )
  }
}

export async function POST(request: Request) {
  try {
    const body = await request.json()
    
    const res = await fetch(`${BACKEND_URL}/events/macro-manual`, {
      method: 'POST',
      headers: {
        ...backendHeaders(),
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(body),
    })

    if (!res.ok) {
      const error = await res.json().catch(() => ({ error: 'Failed to save event' }))
      return NextResponse.json(error, { status: res.status })
    }

    const data = await res.json()
    return NextResponse.json(data)
  } catch (error) {
    console.error('[API] Macro event save error:', error)
    return NextResponse.json(
      { error: 'Failed to save event' },
      { status: 500 }
    )
  }
}
