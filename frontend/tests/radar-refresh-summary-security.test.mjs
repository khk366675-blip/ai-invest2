/**
 * Radar Refresh Summary Security / Structure Verification
 *
 * Run: node frontend/tests/radar-refresh-summary-security.test.mjs
 *
 * Verifies:
 * 1. refresh_radar_summary.py exists (allowlist)
 * 2. route.ts exists and does not accept user-supplied command paths
 * 3. APP_PASSWORD is checked before execution
 * 4. Lock file prevents concurrent execution
 * 5. Logs and lock are under project root, not frontend/
 */

import { readFileSync, existsSync } from 'fs'
import { join } from 'path'
import { strict as assert } from 'assert'
import { describe, it } from 'node:test'

const root = process.cwd()
const routeFile = join(root, 'frontend', 'app', 'api', 'radar', 'refresh-summary', 'route.ts')
const scriptFile = join(root, 'scripts', 'refresh_radar_summary.py')

describe('Radar Refresh Summary Route Security', () => {
  it('refresh_radar_summary.py exists on allowlist', () => {
    assert.ok(existsSync(scriptFile), 'scripts/refresh_radar_summary.py must exist')
  })

  it('route.ts checks APP_PASSWORD before execution', () => {
    assert.ok(existsSync(routeFile), 'route.ts must exist')
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes('APP_PASSWORD'), 'route.ts must reference APP_PASSWORD')
    assert.ok(src.includes('password !== process.env.APP_PASSWORD'), 'route.ts must compare password')
  })

  it('route.ts uses hardcoded script path (no user command injection)', () => {
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes("'scripts', 'refresh_radar_summary.py'"), 'route.ts must hardcode script path')
    assert.ok(!src.includes('req.body.path') && !src.includes('body.path'), 'route.ts must not accept user path')
    assert.ok(!src.includes('req.body.command') && !src.includes('body.command'), 'route.ts must not accept user command')
  })

  it('route.ts uses lock file for duplicate prevention', () => {
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes('.radar_summary_refresh.lock'), 'route.ts must use lock file')
    assert.ok(src.includes('existsSync(LOCK_FILE)'), 'route.ts must check lock before execution')
  })

  it('route.ts writes execution logs', () => {
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes('logs'), 'route.ts must reference logs directory')
    assert.ok(src.includes('writeFileSync(logFile'), 'route.ts must write log file')
  })

  it('route.ts resolves projectRoot robustly even when cwd is frontend/', () => {
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes('function getProjectRoot()'), 'route.ts must define getProjectRoot')
    assert.ok(src.includes('basename(cwd)'), 'route.ts must handle frontend cwd')
    assert.ok(src.includes('PROJECT_ROOT'), 'route.ts must use PROJECT_ROOT constant')
  })

  it('route.ts sets cwd to PROJECT_ROOT in child_process', () => {
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes('cwd: PROJECT_ROOT'), 'execFileAsync must use PROJECT_ROOT as cwd')
    assert.ok(!src.includes('cwd: process.cwd()'), 'execFileAsync must not use raw process.cwd()')
  })

  it('route.ts places lock and logs under PROJECT_ROOT, not frontend/', () => {
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes("join(PROJECT_ROOT, '.radar_summary_refresh.lock')"), 'lock must be under PROJECT_ROOT')
    assert.ok(src.includes("join(PROJECT_ROOT, 'logs')"), 'logs must be under PROJECT_ROOT')
    assert.ok(!src.includes("join(process.cwd(), 'logs')"), 'logs must not use raw process.cwd()')
  })

  it('RadarRefreshSummaryButton calls correct endpoint', () => {
    const btnFile = join(root, 'frontend', 'components', 'RadarRefreshSummaryButton.tsx')
    assert.ok(existsSync(btnFile), 'RadarRefreshSummaryButton.tsx must exist')
    const src = readFileSync(btnFile, 'utf-8')
    assert.ok(src.includes("'/api/radar/refresh-summary'"), 'component must call radar/refresh-summary endpoint')
    assert.ok(src.includes("'요약 재생성 중...'"), 'component must show loading state')
    assert.ok(src.includes('disabled={isRunning}'), 'component must disable button while running')
  })
})
