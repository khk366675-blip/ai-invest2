import { NextRequest, NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000'

export async function GET(
  request: NextRequest,
  { params }: { params: { code: string } }
) {
  try {
    const code = params.code
    const res = await fetch(`${BACKEND_URL}/portfolio/positions/${code}`, {
      headers: backendHeaders(),
    })
    const data = await res.json()
    return NextResponse.json(data, { status: res.status })
  } catch (error) {
    return NextResponse.json(
      {
        position: null,
        source_status: { portfolio_positions: 'error' },
        warnings: [String(error)],
      },
      { status: 500 }
    )
  }
}

export async function DELETE(
  request: NextRequest,
  { params }: { params: { code: string } }
) {
  try {
    const code = params.code
    const res = await fetch(`${BACKEND_URL}/portfolio/positions/${code}`, {
      method: 'DELETE',
      headers: backendHeaders(),
    })
    const data = await res.json()
    return NextResponse.json(data, { status: res.status })
  } catch (error) {
    return NextResponse.json(
      { ok: false, error: String(error) },
      { status: 500 }
    )
  }
}
