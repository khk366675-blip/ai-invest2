import { NextRequest, NextResponse } from 'next/server'

export async function POST(req: NextRequest) {
  const { password, action, payload } = await req.json()

  if (password !== process.env.APP_PASSWORD) {
    return NextResponse.json({ error: '비밀번호 오류' }, { status: 401 })
  }

  const backendUrl = process.env.BACKEND_URL
  if (!backendUrl) {
    return NextResponse.json({ error: 'BACKEND_URL이 설정되지 않았습니다.' }, { status: 503 })
  }

  try {
    const res = await fetch(`${backendUrl}/run/${action}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload ?? {}),
      signal: AbortSignal.timeout(600_000), // 10분
    })
    const data = await res.json()
    return NextResponse.json(data, { status: res.status })
  } catch (e) {
    const msg = e instanceof Error ? e.message : '백엔드 연결 실패'
    return NextResponse.json({ error: msg }, { status: 502 })
  }
}
