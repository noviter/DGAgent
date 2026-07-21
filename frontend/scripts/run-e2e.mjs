import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'
import { dirname, resolve } from 'node:path'

const frontendRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const projectRoot = resolve(frontendRoot, '..')
const python = process.env.PYTHON_EXECUTABLE || 'python'
const children = new Set()
let watchdog

function start(name, command, args, cwd, stdio = 'pipe', extraEnv = {}) {
  const child = spawn(command, args, {
    cwd,
    env: { ...process.env, ...extraEnv },
    stdio: stdio === 'inherit' ? 'inherit' : ['ignore', 'pipe', 'pipe'],
    windowsHide: true,
  })
  children.add(child)
  child.once('exit', () => children.delete(child))
  if (stdio !== 'inherit') {
    child.stdout.on('data', (chunk) => process.stdout.write(`[${name}] ${chunk}`))
    child.stderr.on('data', (chunk) => process.stderr.write(`[${name}] ${chunk}`))
  }
  return child
}

async function waitForUrl(name, url, processHandle, timeoutMs = 60_000) {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    if (processHandle.exitCode !== null) throw new Error(`${name} exited with code ${processHandle.exitCode}`)
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(2_000) })
      if (response.ok) {
        console.log(`[e2e] ${name} ready: ${url}`)
        return
      }
    } catch {
      // Cold starts are expected; emit progress at a bounded cadence below.
    }
    await new Promise((resolveDelay) => setTimeout(resolveDelay, 500))
  }
  throw new Error(`${name} did not become ready within ${timeoutMs / 1000}s: ${url}`)
}

function waitForExit(child) {
  return new Promise((resolveExit, rejectExit) => {
    child.once('error', rejectExit)
    child.once('exit', (code, signal) => resolveExit({ code, signal }))
  })
}

async function stop(child) {
  if (!child || child.exitCode !== null) return
  child.kill('SIGTERM')
  await Promise.race([
    waitForExit(child),
    new Promise((resolveDelay) => setTimeout(resolveDelay, 3_000)),
  ])
  if (child.exitCode === null) child.kill('SIGKILL')
}

async function shutdown() {
  await Promise.all([...children].map(stop))
}

async function main() {
  watchdog = setTimeout(async () => {
    console.error('[e2e] 120s diagnostic timeout reached; terminating child processes')
    await shutdown()
    process.exit(124)
  }, 120_000)

  const backend = start(
    'backend',
    python,
    ['-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', '8000'],
    projectRoot,
  )
  const frontend = start(
    'frontend',
    process.execPath,
    ['./node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', '5173'],
    frontendRoot,
  )

  try {
    await Promise.all([
      waitForUrl('backend', 'http://127.0.0.1:8000/api/v1/health', backend),
      waitForUrl('frontend', 'http://127.0.0.1:5173', frontend),
    ])
    const playwright = start(
      'playwright',
      process.execPath,
      ['./node_modules/playwright/cli.js', 'test', '--reporter=line', '--workers=1'],
      frontendRoot,
      'inherit',
      { CI: '1', FORCE_COLOR: '0', PLAYWRIGHT_HTML_OPEN: 'never', PLAYWRIGHT_EXTERNAL_SERVERS: '1' },
    )
    const result = await waitForExit(playwright)
    if (result.code !== 0) throw new Error(`Playwright exited with code ${result.code ?? result.signal}`)
  } finally {
    clearTimeout(watchdog)
    await Promise.all([stop(frontend), stop(backend)])
  }
}

process.on('SIGINT', async () => {
  await shutdown()
  process.exit(130)
})

main().catch(async (error) => {
  clearTimeout(watchdog)
  console.error(`[e2e] ${error instanceof Error ? error.message : String(error)}`)
  await shutdown()
  process.exitCode = 1
})
