import { defineConfig, devices } from '@playwright/test'

const externalServers = process.env.PLAYWRIGHT_EXTERNAL_SERVERS === '1'
const pythonExecutable = process.env.PYTHON_EXECUTABLE || 'python'
const pythonCommand = pythonExecutable.includes(' ') ? `"${pythonExecutable}"` : pythonExecutable
const baseURL = process.env.PLAYWRIGHT_BASE_URL || 'http://127.0.0.1:5173'

export default defineConfig({
  testDir: './tests',
  timeout: 90_000,
  expect: { timeout: 20_000 },
  use: {
    baseURL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: externalServers ? undefined : [
    {
      command: `${pythonCommand} -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`,
      cwd: '..',
      url: 'http://127.0.0.1:8000/api/v1/health',
      reuseExistingServer: true,
      timeout: 120_000,
    },
    {
      command: 'node ./node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173',
      cwd: '.',
      url: 'http://127.0.0.1:5173',
      reuseExistingServer: true,
      timeout: 120_000,
    },
  ],
})
