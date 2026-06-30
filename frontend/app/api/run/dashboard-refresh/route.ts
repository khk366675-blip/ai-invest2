import { NextRequest, NextResponse } from 'next/server'
import { execFile } from 'child_process'
import { promisify } from 'util'
import { writeFileSync, existsSync, mkdirSync } from 'fs'
import { join, resolve, basename } from 'path'

const execFileAsync = promisify(execFile)

function getProjectRoot(): string {
  // Strategy 1: from file location (__dirname is reliable in Next.js dev)
  const fromFile = resolve(__dirname, '..', '..', '..', '..', '..')
  if (existsSync(join(fromFile, 'scripts', 'refresh_only.bat'))) {
    return fromFile
  }

  // Strategy 2: from cwd, if it ends with 'frontend' go up one
  const cwd = resolve(process.cwd())
  if (basename(cwd) === 'frontend') {
    return resolve(cwd, '..')
  }

  // Strategy 3: cwd itself or its parent
  if (existsSync(join(cwd, 'scripts', 'refresh_only.bat'))) {
    return cwd
  }
  const parent = resolve(cwd, '..')
  if (existsSync(join(parent, 'scripts', 'refresh_only.bat'))) {
    return parent
  }

  // Fallback: assume cwd is root
  return cwd
}

const PROJECT_ROOT = getProjectRoot()
const LOCK_FILE = join(PROJECT_ROOT, '.dashboard_refresh.lock')
const LOG_DIR = join(PROJECT_ROOT, 'logs')

function nowStamp(): string {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}${pad(d.getMonth() + 1)}${pad(d.getDate())}_${pad(d.getHours())}${pad(d.getMinutes())}${pad(d.getSeconds())}`
}

function logPath(): string {
  if (!existsSync(LOG_DIR)) mkdirSync(LOG_DIR, { recursive: true })
  return join(LOG_DIR, `dashboard_refresh_${nowStamp()}.log`)
}

export async function POST(req: NextRequest) {
  try {
    const body = await req.json().catch(() => ({}))
    const { password } = body

    if (password !== process.env.APP_PASSWORD) {
      return NextResponse.json({ ok: false, status: 'error', message: '비밀번호가 일치하지 않습니다.' }, { status: 401 })
    }

    // 중복 실행 방지 lock
    if (existsSync(LOCK_FILE)) {
      return NextResponse.json({ ok: false, status: 'error', message: '이미 Dashboard 갱신이 실행 중입니다.' }, { status: 423 })
    }

    const logFile = logPath()
    const start = Date.now()

    try {
      writeFileSync(LOCK_FILE, String(start), 'utf-8')

      const batPath = join(PROJECT_ROOT, 'scripts', 'refresh_only.bat')
      if (!existsSync(batPath)) {
        return NextResponse.json(
          { ok: false, status: 'error', message: `refresh_only.bat를 찾을 수 없습니다: ${batPath}` },
          { status: 500 }
        )
      }

      // Windows: cmd /c scripts\refresh_only.bat (cwd = project root)
      const { stdout, stderr } = await execFileAsync('cmd', ['/c', batPath], {
        cwd: PROJECT_ROOT,
        timeout: 600_000, // 10분
        windowsHide: true,
      })

      const duration = (Date.now() - start) / 1000
      const combined = `${stdout}\n${stderr}`.trim()
      writeFileSync(logFile, combined || '(no output)', 'utf-8')

      // refresh_only.bat exit code 0 → ok, 1 → error
      // bat 내부에서 errorlevel 1이면 execFileAsync가 reject됨
      // 하지만 cmd /c는 bat의 exit code를 무시할 수 있으므로 stdout/stderr로 판단
      const hasFail = combined.toLowerCase().includes('[fail]')
      const status = hasFail ? 'error' : 'ok'
      const message = hasFail ? 'Dashboard 갱신 실패 - 로그 확인 필요' : 'Dashboard 갱신 완료'

      return NextResponse.json({
        ok: !hasFail,
        status,
        duration_seconds: duration,
        log_path: logFile,
        message,
      })
    } catch (execErr: unknown) {
      const duration = (Date.now() - start) / 1000
      const errMsg = execErr instanceof Error ? execErr.message : String(execErr)
      writeFileSync(logFile, `EXEC_ERROR: ${errMsg}`, 'utf-8')

      return NextResponse.json({
        ok: false,
        status: 'error',
        duration_seconds: duration,
        log_path: logFile,
        message: 'Dashboard 갱신 실패 - 로그 확인 필요',
      })
    } finally {
      try {
        const fs = await import('fs')
        if (existsSync(LOCK_FILE)) fs.unlinkSync(LOCK_FILE)
      } catch {
        // ignore lock cleanup error
      }
    }
  } catch {
    return NextResponse.json({ ok: false, status: 'error', message: '요청 처리 중 오류가 발생했습니다.' }, { status: 500 })
  }
}
