/**
 * Dashboard Refresh Security / Structure Verification
 *
 * Run: node frontend/tests/dashboard-refresh-security.test.mjs
 *
 * Verifies:
 * 1. refresh_only.bat exists (allowlist)
 * 2. route.ts exists and does not accept user-supplied command paths
 * 3. APP_PASSWORD is checked before execution
 * 4. Lock file prevents concurrent execution
 */

import { readFileSync, existsSync } from 'fs'
import { join, resolve } from 'path'
import { strict as assert } from 'assert'
import { describe, it } from 'node:test'

const root = process.cwd()
const routeFile = join(root, 'frontend', 'app', 'api', 'run', 'dashboard-refresh', 'route.ts')
const batFile = join(root, 'scripts', 'refresh_only.bat')

describe('Dashboard Refresh Route Security', () => {
  it('refresh_only.bat exists on allowlist', () => {
    assert.ok(existsSync(batFile), 'scripts/refresh_only.bat must exist')
  })

  it('route.ts checks APP_PASSWORD before execution', () => {
    assert.ok(existsSync(routeFile), 'route.ts must exist')
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes('APP_PASSWORD'), 'route.ts must reference APP_PASSWORD')
    assert.ok(src.includes('password !== process.env.APP_PASSWORD'), 'route.ts must compare password')
  })

  it('route.ts uses hardcoded bat path (no user command injection)', () => {
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes("'scripts', 'refresh_only.bat'"), 'route.ts must hardcode bat path')
    // Must not use user-supplied path for execution
    assert.ok(!src.includes('req.body.path') && !src.includes('body.path'), 'route.ts must not accept user path')
    assert.ok(!src.includes('req.body.command') && !src.includes('body.command'), 'route.ts must not accept user command')
  })

  it('route.ts uses lock file for duplicate prevention', () => {
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes('.dashboard_refresh.lock'), 'route.ts must use lock file')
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
    assert.ok(src.includes('basename(cwd) === \'frontend\''), 'route.ts must handle frontend cwd')
    assert.ok(src.includes('PROJECT_ROOT'), 'route.ts must use PROJECT_ROOT constant')
  })

  it('route.ts sets cwd to PROJECT_ROOT in child_process', () => {
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes('cwd: PROJECT_ROOT'), 'execFileAsync must use PROJECT_ROOT as cwd')
    assert.ok(!src.includes('cwd: process.cwd()'), 'execFileAsync must not use raw process.cwd()')
  })

  it('route.ts places lock and logs under PROJECT_ROOT, not frontend/', () => {
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes("join(PROJECT_ROOT, '.dashboard_refresh.lock')"), 'lock must be under PROJECT_ROOT')
    assert.ok(src.includes("join(PROJECT_ROOT, 'logs')"), 'logs must be under PROJECT_ROOT')
    assert.ok(!src.includes("join(process.cwd(), 'logs')"), 'logs must not use raw process.cwd()')
  })

  it('route.ts error message includes actual resolved bat path', () => {
    const src = readFileSync(routeFile, 'utf-8')
    assert.ok(src.includes('${batPath}'), 'error message must include actual batPath')
  })

  it('DashboardRefreshButton calls correct endpoint', () => {
    const btnFile = join(root, 'frontend', 'components', 'DashboardRefreshButton.tsx')
    assert.ok(existsSync(btnFile), 'DashboardRefreshButton.tsx must exist')
    const src = readFileSync(btnFile, 'utf-8')
    assert.ok(src.includes("'/api/run/dashboard-refresh'"), 'component must call dashboard-refresh endpoint')
    assert.ok(src.includes("'갱신 중...'"), 'component must show loading state')
    assert.ok(src.includes('disabled={isRunning}'), 'component must disable button while running')
  })
})
