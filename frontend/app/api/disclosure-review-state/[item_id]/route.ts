import { NextRequest, NextResponse } from 'next/server'

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000'

function backendHeaders(): Record<string, string> {
  const token = process.env.BACKEND_API_TOKEN
  return token ? { 'X-Backend-Token': token } : {}
}

export async function PATCH(
  request: NextRequest,
  { params }: { params: { item_id: string } }
) {
  try {
    const body = await request.json()
    const res = await fetch(
      `${BACKEND_URL}/disclosure-review-state/${encodeURIComponent(params.item_id)}`,
      {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          ...backendHeaders(),
        },
        body: JSON.stringify(body),
      }
    )
    const data = await res.json()
    return NextResponse.json(data, { status: res.status })
  } catch (error) {
    return NextResponse.json(
      { error: 'Failed to update disclosure review state' },
      { status: 500 }
    )
  }
}
