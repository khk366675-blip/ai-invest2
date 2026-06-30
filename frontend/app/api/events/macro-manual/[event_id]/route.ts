import { NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000'

export async function DELETE(
  request: Request,
  { params }: { params: { event_id: string } }
) {
  try {
    const { event_id } = params
    
    const res = await fetch(`${BACKEND_URL}/events/macro-manual/${event_id}`, {
      method: 'DELETE',
      headers: backendHeaders(),
    })

    if (!res.ok) {
      const error = await res.json().catch(() => ({ error: 'Failed to delete event' }))
      return NextResponse.json(error, { status: res.status })
    }

    const data = await res.json()
    return NextResponse.json(data)
  } catch (error) {
    console.error('[API] Macro event delete error:', error)
    return NextResponse.json(
      { error: 'Failed to delete event' },
      { status: 500 }
    )
  }
}
