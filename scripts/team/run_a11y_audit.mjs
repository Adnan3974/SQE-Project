import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'

const require = createRequire(new URL('../../frontend/package.json', import.meta.url))
const { chromium } = require('@playwright/test')
const AxeBuilder = require('@axe-core/playwright').default
const lighthouseModule = await import('../../frontend/node_modules/lighthouse/core/index.js')
const lighthouse = lighthouseModule.default

const PHASE = process.argv[2] || 'before'
const BASE_URL = process.env.E2E_BASE_URL || 'http://127.0.0.1:5173'
const API_BASE = process.env.E2E_API_URL || 'http://127.0.0.1:8000'
const OUT_DIR = path.resolve(process.cwd(), `reports/team/a11y_${PHASE}`)
fs.mkdirSync(OUT_DIR, { recursive: true })

const chromePath = '/usr/bin/google-chrome'
const DEBUG_PORT = 9222

async function run() {
  const browser = await chromium.launch({
    headless: true,
    executablePath: fs.existsSync(chromePath) ? chromePath : undefined,
    args: [`--remote-debugging-port=${DEBUG_PORT}`, '--no-sandbox', '--disable-gpu'],
  })

  try {
    const context = await browser.newContext({ viewport: { width: 1280, height: 800 } })
    const page = await context.newPage()

    // Ensure member@library.dev has at least one active loan so /loans renders LoanRow content
    const loginResp = await page.request.post(`${API_BASE}/api/v1/auth/login`, {
      form: { username: 'member@library.dev', password: 'library12345' },
    })
    const { access_token: token } = await loginResp.json()
    const loansResp = await page.request.get(`${API_BASE}/api/v1/loans?status_filter=active`, {
      headers: { Authorization: `Bearer ${token}` },
    })
    const existingLoans = await loansResp.json()
    let createdLoanId = null
    if (existingLoans.items.length === 0) {
      const b = await page.request.post(`${API_BASE}/api/v1/loans`, {
        headers: { Authorization: `Bearer ${token}` },
        data: { book_id: 1 },
      })
      if (b.ok()) createdLoanId = (await b.json()).id
    }

    // Authenticate in browser localStorage before scanning authenticated screens
    await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' })
    await page.locator('#email').fill('member@library.dev')
    await page.locator('#password').fill('library12345')
    await page.getByRole('button', { name: 'Entrar' }).click()
    await page.waitForURL(`${BASE_URL}/`)

    const screens = [
      { name: 'catalogue', url: `${BASE_URL}/` },
      { name: 'book_detail', url: `${BASE_URL}/books/1` },
      { name: 'my_loans', url: `${BASE_URL}/loans` },
    ]

    const summary = []
    for (const scr of screens) {
      await page.goto(scr.url, { waitUntil: 'networkidle' })
      await page.waitForTimeout(500)

      // 1. axe-core scan
      const axeResults = await new AxeBuilder({ page }).analyze()
      fs.writeFileSync(
        path.join(OUT_DIR, `axe_${scr.name}.json`),
        JSON.stringify(axeResults, null, 2),
      )

      // 2. Lighthouse scan (reuse logged-in browser storage via disableStorageReset)
      const lhResult = await lighthouse(scr.url, {
        port: DEBUG_PORT,
        output: ['json', 'html'],
        onlyCategories: ['accessibility', 'best-practices', 'seo'],
        disableStorageReset: true,
        logLevel: 'error',
      })
      const lhr = lhResult.lhr
      fs.writeFileSync(path.join(OUT_DIR, `lighthouse_${scr.name}.json`), lhResult.report[0])
      fs.writeFileSync(path.join(OUT_DIR, `lighthouse_${scr.name}.html`), lhResult.report[1])

      const failingAudits = Object.values(lhr.audits)
        .filter((a) => a.score !== null && a.score < 1)
        .map((a) => ({ id: a.id, title: a.title, score: a.score }))

      summary.push({
        screen: scr.name,
        url: scr.url,
        axe_violations_count: axeResults.violations.length,
        axe_violations: axeResults.violations.map((v) => ({
          id: v.id,
          impact: v.impact,
          help: v.help,
          nodes: v.nodes.map((n) => n.target.join(' ')),
        })),
        lighthouse_scores: {
          accessibility: Math.round((lhr.categories.accessibility.score || 0) * 100),
          best_practices: Math.round((lhr.categories['best-practices'].score || 0) * 100),
          seo: Math.round((lhr.categories.seo.score || 0) * 100),
        },
        lighthouse_failing_audits: failingAudits,
      })
    }

    // Also scan /login unauthenticated
    await page.evaluate(() => localStorage.clear())
    await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' })
    const axeLogin = await new AxeBuilder({ page }).analyze()
    fs.writeFileSync(path.join(OUT_DIR, 'axe_login.json'), JSON.stringify(axeLogin, null, 2))
    const lhLogin = await lighthouse(`${BASE_URL}/login`, {
      port: DEBUG_PORT,
      output: ['json', 'html'],
      onlyCategories: ['accessibility', 'best-practices', 'seo'],
      disableStorageReset: true,
      logLevel: 'error',
    })
    fs.writeFileSync(path.join(OUT_DIR, 'lighthouse_login.json'), lhLogin.report[0])
    fs.writeFileSync(path.join(OUT_DIR, 'lighthouse_login.html'), lhLogin.report[1])
    summary.push({
      screen: 'login',
      url: `${BASE_URL}/login`,
      axe_violations_count: axeLogin.violations.length,
      axe_violations: axeLogin.violations.map((v) => ({
        id: v.id,
        impact: v.impact,
        help: v.help,
        nodes: v.nodes.map((n) => n.target.join(' ')),
      })),
      lighthouse_scores: {
        accessibility: Math.round((lhLogin.lhr.categories.accessibility.score || 0) * 100),
        best_practices: Math.round((lhLogin.lhr.categories['best-practices'].score || 0) * 100),
        seo: Math.round((lhLogin.lhr.categories.seo.score || 0) * 100),
      },
      lighthouse_failing_audits: Object.values(lhLogin.lhr.audits)
        .filter((a) => a.score !== null && a.score < 1)
        .map((a) => ({ id: a.id, title: a.title, score: a.score })),
    })

    if (createdLoanId !== null) {
      await page.request.post(`${API_BASE}/api/v1/loans/${createdLoanId}/return`, {
        headers: { Authorization: `Bearer ${token}` },
      })
    }

    fs.writeFileSync(path.join(OUT_DIR, 'summary.json'), JSON.stringify(summary, null, 2))
    console.log(JSON.stringify(summary, null, 2))
  } finally {
    await browser.close()
  }
}

run().catch((err) => {
  console.error(err)
  process.exit(1)
})
