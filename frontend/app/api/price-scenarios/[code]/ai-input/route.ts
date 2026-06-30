import { NextRequest, NextResponse } from 'next/server'
import { backendHeaders } from '@/lib/backend'

const BACKEND_URL = process.env.BACKEND_URL || 'http://localhost:8000'

export async function GET(
  request: NextRequest,
  { params }: { params: { code: string } }
) {
  try {
    const { code } = params
    const { searchParams } = new URL(request.url)
    const name = searchParams.get('name') || ''

    const url = new URL(`${BACKEND_URL}/price-scenarios/${code}/ai-input`)
    if (name) {
      url.searchParams.set('name', name)
    }

    const response = await fetch(url.toString(), {
      method: 'GET',
      headers: backendHeaders(),
      cache: 'no-store',
    })

    if (!response.ok) {
      const errorText = await response.text()
      return NextResponse.json(
        { error: `Backend error: ${response.status} ${errorText}` },
        { status: response.status }
      )
    }

    const data = await response.json()
    return NextResponse.json(data)
  } catch (error) {
    console.error('Price scenario AI input fetch error:', error)
    return NextResponse.json(
      { error: 'Failed to fetch price scenario AI input pack' },
      { status: 500 }
    )
  }
}
