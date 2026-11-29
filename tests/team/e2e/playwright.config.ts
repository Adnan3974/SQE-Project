import fs from 'node:fs'
import path from 'node:path'
import { defineConfig } from '@playwright/test'

const chromePath = '/usr/bin/google-chrome'
const useSystemChrome = fs.existsSync(chromePath) && !process.env.CI
const zapProxy = process.env.ZAP_PROXY
const launchArgs = zapProxy
  ? [`--proxy-server=${zapProxy}`, '--proxy-bypass-list=<-loopback>']
  : []

export default defineConfig({
  testDir: '.',
  timeout: 45_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [
    ['list'],
    ['json', { outputFile: path.resolve(__dirname, '../../../reports/team/playwright-report.json') }],
    ['html', { outputFolder: path.resolve(__dirname, '../../../reports/team/playwright-html'), open: 'never' }],
  ],
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://127.0.0.1:5173',
    headless: true,
    ignoreHTTPSErrors: true,
    launchOptions: {
      ...(useSystemChrome ? { executablePath: chromePath } : {}),
      ...(launchArgs.length > 0 ? { args: launchArgs } : {}),
    },
  },
})
