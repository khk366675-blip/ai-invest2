import { NextRequest, NextResponse } from 'next/server'

export async function GET(req: NextRequest) {
  const tickers = req.nextUrl.searchParams.get('tickers') || ''
  const backendUrl = process.env.BACKEND_URL
  if (!backendUrl || !tickers) return NextResponse.json({})
  try {
    const res = await fetch(
      `${backendUrl}/prices?tickers=${encodeURIComponent(tickers)}`,
      { cache: 'no-store' },
    )
    return NextResponse.json(await res.json())
  } catch {
    return NextResponse.json({})
  }
}
