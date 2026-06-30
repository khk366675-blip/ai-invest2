import { NextRequest, NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

export async function POST(
  request: NextRequest,
  { params }: { params: { code: string } },
) {
  const backendUrl = process.env.BACKEND_URL
  if (!backendUrl) {
    return NextResponse.json({ error: 'BACKEND_URL not set' }, { status: 503 })
  }

  // Validate code format (6-digit string with leading zeros)
  const code = params.code
  if (!code || !/^\d{6}$/.test(code)) {
    return NextResponse.json(
      { error: 'Invalid code format. Must be 6-digit string.' },
      { status: 400 },
    )
  }

  try {
    // Parse request body
    const body = await request.json().catch(() => ({}))
    
    // Forward to backend AI suggest endpoint
    const res = await fetch(
      `${backendUrl}/price-scenarios/${encodeURIComponent(code)}/ai-suggest`,
      {
        method: 'POST',
        cache: 'no-store',
        headers: backendHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(body),
      },
    )

    // Return backend response as-is (status + JSON body)
    const responseData = await res.json()
    return NextResponse.json(responseData, { status: res.status })
  } catch (error) {
    // Handle connection errors
    return NextResponse.json(
      { error: 'Backend connection failed' },
      { status: 502 },
    )
  }
}
