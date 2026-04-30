import { NextRequest, NextResponse } from 'next/server'

export async function POST(req: NextRequest) {
  const { password } = await req.json()
  if (password === process.env.APP_PASSWORD) {
    return NextResponse.json({ ok: true })
  }
  return NextResponse.json({ error: '비밀번호 오류' }, { status: 401 })
}
