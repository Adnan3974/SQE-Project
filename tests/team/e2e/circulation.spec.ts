import fs from 'node:fs'
import path from 'node:path'
import { expect, test, type APIRequestContext, type Page } from '@playwright/test'

const API_BASE = process.env.E2E_API_URL || 'http://127.0.0.1:8000'
const DEMO_PASS = 'library12345'

async function apiLogin(request: APIRequestContext, email: string, password = DEMO_PASS): Promise<string> {
  const resp = await request.post(`${API_BASE}/api/v1/auth/login`, {
    form: { username: email, password },
  })
  expect(resp.status(), `API login failed for ${email}`).toBe(200)
  const body = await resp.json()
  return body.access_token as string
}

async function registerFreshMember(request: APIRequestContext, prefix: string): Promise<{
  email: string
  id: number
  token: string
}> {
  const email = `${prefix}.${Date.now()}.${Math.floor(Math.random() * 10000)}@library.dev`
  const reg = await request.post(`${API_BASE}/api/v1/auth/register`, {
    data: {
      email,
      full_name: `E2E ${prefix}`,
      password: DEMO_PASS,
    },
  })
  expect(reg.status()).toBe(201)
  const user = await reg.json()
  const token = await apiLogin(request, email)
  return { email, id: user.id as number, token }
}

async function uiLogin(page: Page, email: string, password = DEMO_PASS): Promise<void> {
  await page.goto('/login')
  await page.locator('#email').fill(email)
  await page.locator('#password').fill(password)
  await page.getByRole('button', { name: 'Entrar' }).click()
  await expect(page).toHaveURL(/\/$/)
}

async function returnLoanApi(request: APIRequestContext, token: string, loanId: number): Promise<void> {
  await request.post(`${API_BASE}/api/v1/loans/${loanId}/return`, {
    headers: { Authorization: `Bearer ${token}` },
  })
}

async function ensureAllMemberLoansReturned(request: APIRequestContext, token: string): Promise<void> {
  const resp = await request.get(`${API_BASE}/api/v1/loans?status_filter=active&size=50`, {
    headers: { Authorization: `Bearer ${token}` },
  })
  if (resp.ok()) {
    const data = await resp.json()
    for (const loan of data.items) {
      await returnLoanApi(request, token, loan.id)
    }
  }
}

// ===========================================================================
// UC-1 (Adnan): Member Borrows an Available Book
// ===========================================================================
test.describe('UC-1: Borrow Book (Main, Alternative & Exception Flows)', () => {
  test('UC-1 Main + Alt-1 (Search Catalogue) + Postcondition Readback', async ({ page, request }) => {
    const user = await registerFreshMember(request, 'uc1main')
    const bookBefore = await (await request.get(`${API_BASE}/api/v1/books/1`)).json()
    const initialAvail = bookBefore.available_copies as number
    expect(initialAvail).toBeGreaterThan(0)

    await uiLogin(page, user.email)

    // Alt-1: Search catalogue by title and open BookDetailPage
    await page.locator('#search').fill('Cien años de soledad')
    await page.getByRole('button', { name: 'Buscar' }).click()
    await page.getByRole('link', { name: /Cien años de soledad/i }).first().click()
    await expect(page).toHaveURL(/\/books\/1$/)

    // Main flow: Borrow book
    await page.getByRole('button', { name: 'Pedir préstamo' }).click()
    await expect(page.getByText(/Préstamo creado\./)).toBeVisible()

    // Postcondition read-back: available_copies decreased by 1 & appears on /loans
    const bookAfter = await (await request.get(`${API_BASE}/api/v1/books/1`)).json()
    expect(bookAfter.available_copies).toBe(initialAvail - 1)

    await page.getByRole('link', { name: 'Mis préstamos' }).click()
    await expect(page.getByText('Cien años de soledad').first()).toBeVisible()

    // Cleanup
    await ensureAllMemberLoansReturned(request, user.token)
  })

  test('UC-1 Alt-2 (Exhausted copies show Reserve button) & Exception-1 (Unauthenticated redirect)', async ({
    page,
    request,
  }) => {
    // Exception-1: Unauthenticated user clicking "Ingresar para pedir" redirects to /login
    await page.goto('/books/2')
    await page.getByRole('button', { name: 'Ingresar para pedir' }).click()
    await expect(page).toHaveURL(/\/login$/)

    // Alt-2: Borrow all 3 copies of Book 2 via API -> UI shows "Reservar" instead of "Pedir préstamo"
    const u1 = await registerFreshMember(request, 'uc1ex1')
    const u2 = await registerFreshMember(request, 'uc1ex2')
    const u3 = await registerFreshMember(request, 'uc1ex3')
    const bookBefore = await (await request.get(`${API_BASE}/api/v1/books/2`)).json()
    const createdLoans: Array<{ token: string; id: number }> = []
    try {
      const tokens = [u1.token, u2.token, u3.token]
      for (let i = 0; i < bookBefore.available_copies; i++) {
        const res = await request.post(`${API_BASE}/api/v1/loans`, {
          headers: { Authorization: `Bearer ${tokens[i % tokens.length]}` },
          data: { book_id: 2 },
        })
        expect(res.status()).toBe(201)
        createdLoans.push({ token: tokens[i % tokens.length], id: (await res.json()).id })
      }
      const viewer = await registerFreshMember(request, 'uc1view')
      await uiLogin(page, viewer.email)
      await page.goto('/books/2')
      await expect(page.getByRole('button', { name: 'Reservar' })).toBeVisible()
    } finally {
      for (const item of createdLoans) {
        await returnLoanApi(request, item.token, item.id)
      }
    }
  })

  test('UC-1 Exception-2: Business rule rejection at MAX_ACTIVE_LOANS=5 preserves copy count', async ({
    page,
    request,
  }) => {
    const user = await registerFreshMember(request, 'uc1limit')
    // Create a 5th book with copies via admin? Seeded DB has 4 books x 3 copies = 12 copies!
    // Member can hold 5 active loans across books 1..4 (up to 3+2)
    const bookIds = [1, 1, 2, 2, 3]
    const loanIds: number[] = []
    try {
      for (const bId of bookIds) {
        const r = await request.post(`${API_BASE}/api/v1/loans`, {
          headers: { Authorization: `Bearer ${user.token}` },
          data: { book_id: bId },
        })
        expect(r.status()).toBe(201)
        loanIds.push((await r.json()).id)
      }
      const b4Before = await (await request.get(`${API_BASE}/api/v1/books/4`)).json()

      await uiLogin(page, user.email)
      await page.goto('/books/4')
      await page.getByRole('button', { name: 'Pedir préstamo' }).click()
      await expect(page.getByText(/already has 5 active loans/i)).toBeVisible()

      const b4After = await (await request.get(`${API_BASE}/api/v1/books/4`)).json()
      expect(b4After.available_copies).toBe(b4Before.available_copies)
    } finally {
      for (const id of loanIds) {
        await returnLoanApi(request, user.token, id)
      }
    }
  })
})

// ===========================================================================
// UC-2 (Adnan): Member Renews an Active Loan
// ===========================================================================
test.describe('UC-2: Renew Loan (Main, Alternative & Exception Flows)', () => {
  test('UC-2 Main + Alt-1 (2nd renewal) + Exception-1 (3rd renewal limit) + Alt-2 (Staff renewal)', async ({
    page,
    request,
  }) => {
    const user = await registerFreshMember(request, 'uc2')
    const borrowResp = await request.post(`${API_BASE}/api/v1/loans`, {
      headers: { Authorization: `Bearer ${user.token}` },
      data: { book_id: 3 },
    })
    expect(borrowResp.status()).toBe(201)
    const loan = await borrowResp.json()

    try {
      await uiLogin(page, user.email)
      await page.goto('/loans')

      // Main flow: 1st renewal
      await page.getByRole('button', { name: 'Renovar' }).first().click()
      await expect(page.getByText(new RegExp(`Préstamo #${loan.id} renovado`))).toBeVisible()
      await expect(page.getByText('Renovaciones: 1')).toBeVisible()

      // Alt-1: 2nd renewal
      await page.getByRole('button', { name: 'Renovar' }).first().click()
      await expect(page.getByText('Renovaciones: 2')).toBeVisible()

      // Exception-1: 3rd renewal hits MAX_RENEWALS=2
      await page.getByRole('button', { name: 'Renovar' }).first().click()
      await expect(page.getByText(/can only be renewed 2 times/i)).toBeVisible()

      // Postcondition reload check
      await page.reload()
      await expect(page.getByText('Renovaciones: 2')).toBeVisible()

      // Alt-2: Staff renews another active loan via /staff/loans
      const borrow2 = await request.post(`${API_BASE}/api/v1/loans`, {
        headers: { Authorization: `Bearer ${user.token}` },
        data: { book_id: 4 },
      })
      const loan2 = await borrow2.json()
      await page.getByRole('button', { name: 'Salir' }).click()
      await uiLogin(page, 'librarian@library.dev')
      await page.goto('/staff/loans')
      await page.locator('#loan-status').selectOption('active')
      await expect(page.getByText(user.email).first()).toBeVisible()
      const row = page.locator('tr', { hasText: user.email }).filter({ hasText: 'La casa de los espíritus' }).first()
      await row.getByRole('button', { name: 'Renovar' }).click()
      await expect(page.getByText(new RegExp(`Préstamo #${loan2.id} renovado`))).toBeVisible()
    } finally {
      await ensureAllMemberLoansReturned(request, user.token)
    }
  })

  test('UC-2 Exception-2: Cannot renew when book is reserved by another member', async ({ page, request }) => {
    const borrower = await registerFreshMember(request, 'uc2res1')
    const reserver = await registerFreshMember(request, 'uc2res2')
    const bBefore = await (await request.get(`${API_BASE}/api/v1/books/3`)).json()
    const created: Array<{ token: string; id: number }> = []
    let reservationId: number | null = null
    try {
      for (let i = 0; i < bBefore.available_copies; i++) {
        const t = i === 0 ? borrower.token : reserver.token
        const r = await request.post(`${API_BASE}/api/v1/loans`, {
          headers: { Authorization: `Bearer ${t}` },
          data: { book_id: 3 },
        })
        created.push({ token: t, id: (await r.json()).id })
      }
      const resResp = await request.post(`${API_BASE}/api/v1/reservations`, {
        headers: { Authorization: `Bearer ${reserver.token}` },
        data: { book_id: 3 },
      })
      expect(resResp.status()).toBe(201)
      reservationId = (await resResp.json()).id

      await uiLogin(page, borrower.email)
      await page.goto('/loans')
      await page.getByRole('button', { name: 'Renovar' }).first().click()
      await expect(page.getByText(/reserved by another member/i)).toBeVisible()
    } finally {
      if (reservationId !== null) {
        await request.delete(`${API_BASE}/api/v1/reservations/${reservationId}`, {
          headers: { Authorization: `Bearer ${reserver.token}` },
        })
      }
      for (const item of created) {
        await returnLoanApi(request, item.token, item.id)
      }
    }
  })
})

// ===========================================================================
// UC-3 (Emaan): Return a Borrowed Book
// ===========================================================================
test.describe('UC-3: Return Book (Main, Alternative & Exception Flows)', () => {
  test('UC-3 Main (Member return) + Alt-1 (Librarian return) + Exception-1 (Double return rejected)', async ({
    page,
    request,
  }) => {
    const user = await registerFreshMember(request, 'uc3')
    const bBefore = await (await request.get(`${API_BASE}/api/v1/books/1`)).json()

    const l1 = await (
      await request.post(`${API_BASE}/api/v1/loans`, {
        headers: { Authorization: `Bearer ${user.token}` },
        data: { book_id: 1 },
      })
    ).json()
    const l2 = await (
      await request.post(`${API_BASE}/api/v1/loans`, {
        headers: { Authorization: `Bearer ${user.token}` },
        data: { book_id: 2 },
      })
    ).json()

    try {
      // Main flow: Member returns l1 on /loans
      await uiLogin(page, user.email)
      await page.goto('/loans')
      await page.locator('li', { hasText: 'Cien años de soledad' }).getByRole('button', { name: 'Devolver' }).click()
      await expect(page.getByText(new RegExp(`Préstamo #${l1.id} devuelto`))).toBeVisible()

      const bAfter = await (await request.get(`${API_BASE}/api/v1/books/1`)).json()
      expect(bAfter.available_copies).toBe(bBefore.available_copies)

      // Exception-1: Repeated return via API is rejected 422
      const dupRet = await request.post(`${API_BASE}/api/v1/loans/${l1.id}/return`, {
        headers: { Authorization: `Bearer ${user.token}` },
      })
      expect(dupRet.status()).toBe(422)

      // Alt-1: Librarian returns l2 on /staff/loans
      await page.getByRole('button', { name: 'Salir' }).click()
      await uiLogin(page, 'librarian@library.dev')
      await page.goto('/staff/loans')
      await page.locator('#loan-status').selectOption('active')
      const staffRow = page.locator('tr', { hasText: user.email }).filter({ hasText: 'El Aleph' }).first()
      await staffRow.getByRole('button', { name: 'Devolver' }).click()
      await expect(page.getByText(new RegExp(`Préstamo #${l2.id} devuelto`))).toBeVisible()
    } finally {
      await ensureAllMemberLoansReturned(request, user.token)
    }
  })

  test('UC-3 Alt-2 (Staff filters returned loans) & Exception-2 (Member blocked from /staff/loans)', async ({
    page,
    request,
  }) => {
    const user = await registerFreshMember(request, 'uc3exc')
    await uiLogin(page, user.email)
    await page.goto('/staff/loans')
    // Exception-2: Plain member redirected away from /staff/loans
    await expect(page).not.toHaveURL(/\/staff\/loans/)

    // Alt-2: Librarian filters returned loans
    await page.getByRole('button', { name: 'Salir' }).click()
    await uiLogin(page, 'librarian@library.dev')
    await page.goto('/staff/loans')
    await page.locator('#loan-status').selectOption('returned')
    await expect(page.getByRole('heading', { name: 'Préstamos' })).toBeVisible()
  })
})

// ===========================================================================
// UC-4 (Emaan): Authentication, Demo Quick-Fill & Register Flow
// ===========================================================================
test.describe('UC-4: Auth & Registration Flows', () => {
  test('UC-4 Main + Alt-1 (Demo account button) + Alt-2 (UI registration) + Exception-1 (Bad password) + Exception-2 (Unauth /loans)', async ({
    page,
    request,
  }) => {
    // Exception-2: Unauthenticated /loans redirects to /login
    await page.goto('/loans')
    await expect(page).toHaveURL(/\/login$/)

    // Exception-1: Invalid password shows error alert
    await page.locator('#email').fill('member@library.dev')
    await page.locator('#password').fill('wrong-password-123')
    await page.getByRole('button', { name: 'Entrar' }).click()
    await expect(page.getByText(/Incorrect email or password/i)).toBeVisible()

    // Alt-1: Demo quick-fill button for Bibliotecario logs into staff panel
    await page.getByRole('button', { name: /Bibliotecario/i }).click()
    await page.getByRole('button', { name: 'Entrar' }).click()
    await expect(page.getByRole('link', { name: 'Panel' })).toBeVisible()
    await page.getByRole('button', { name: 'Salir' }).click()

    // Alt-2 + Main: Register new member via /register and borrow a book
    const regEmail = `uc4reg.${Date.now()}@library.dev`
    await page.goto('/register')
    await page.locator('#full_name').fill('Emaan Test User')
    await page.locator('#email').fill(regEmail)
    await page.locator('#password').fill(DEMO_PASS)
    await page.getByRole('button', { name: 'Crear cuenta y entrar' }).click()
    await expect(page).toHaveURL(/\/$/)

    const tok = await apiLogin(request, regEmail)
    await ensureAllMemberLoansReturned(request, tok)
  })
})

// ===========================================================================
// Section 3: Usability & Accessibility Automated Task Tests (Borrow + Keyboard)
// ===========================================================================
test.describe('Section 3: Usability & Keyboard Navigation Task Tests', () => {
  test('Task 1 (WF-1 Borrow): Rejects rule violation with actionable error, resolves blocker, confirms borrow', async ({
    page,
    request,
  }) => {
    // Prepare user at MAX_ACTIVE_LOANS=5 so UI displays clear rejection explaining limit
    const user = await registerFreshMember(request, 'usability1')
    const loanIds: number[] = []
    for (const bId of [1, 1, 2, 2, 3]) {
      const r = await request.post(`${API_BASE}/api/v1/loans`, {
        headers: { Authorization: `Bearer ${user.token}` },
        data: { book_id: bId },
      })
      loanIds.push((await r.json()).id)
    }

    try {
      await uiLogin(page, user.email)
      await page.goto('/books/4')
      await page.getByRole('button', { name: 'Pedir préstamo' }).click()

      // Verify error explains what rule prevented borrowing
      await expect(page.getByText(/already has 5 active loans/i)).toBeVisible()

      // Resolve blocker by returning 1 loan, then retry in UI
      await returnLoanApi(request, user.token, loanIds.pop()!)
      await page.getByRole('button', { name: 'Pedir préstamo' }).click()
      await expect(page.getByText(/Préstamo creado\./)).toBeVisible()
    } finally {
      await ensureAllMemberLoansReturned(request, user.token)
    }
  })

  test('Task 2 (WF-2 Return/Renew + Keyboard Navigation): Tab focus order and keyboard form submission', async ({
    page,
    request,
  }) => {
    const user = await registerFreshMember(request, 'usability2')
    const loan = await (
      await request.post(`${API_BASE}/api/v1/loans`, {
        headers: { Authorization: `Bearer ${user.token}` },
        data: { book_id: 2 },
      })
    ).json()

    try {
      await page.goto('/login')
      // Focus email field and verify expected Tab order: #email -> #password -> submit button
      await page.locator('#email').focus()
      await expect(page.locator('#email')).toBeFocused()
      await page.locator('#email').fill(user.email)

      await page.keyboard.press('Tab')
      await expect(page.locator('#password')).toBeFocused()
      await page.locator('#password').fill(DEMO_PASS)

      await page.keyboard.press('Tab')
      const submitBtn = page.getByRole('button', { name: 'Entrar' })
      await expect(submitBtn).toBeFocused()

      // Submit form purely via keyboard Enter
      await page.keyboard.press('Enter')
      await expect(page).toHaveURL(/\/$/)

      // Navigate to /loans and trigger Return via keyboard focus + Enter
      await page.goto('/loans')
      const returnBtn = page.getByRole('button', { name: 'Devolver' }).first()
      await returnBtn.focus()
      await expect(returnBtn).toBeFocused()
      await page.keyboard.press('Enter')
      await expect(page.getByText(new RegExp(`Préstamo #${loan.id} devuelto`))).toBeVisible()
    } finally {
      await ensureAllMemberLoansReturned(request, user.token)
    }
  })
})

// ===========================================================================
// Section 4: Defensive Security Automated RBAC Access Matrix Checks
// ===========================================================================
test.describe('Section 4: RBAC Access Matrix Verification', () => {
  test('Verify >= 4 allowed & denied access decisions across member and librarian roles', async ({
    page,
    request,
  }) => {
    const m1 = await registerFreshMember(request, 'sec_m1')
    const m2 = await registerFreshMember(request, 'sec_m2')
    const libToken = await apiLogin(request, 'librarian@library.dev')

    // Seed a loan for m2
    const m2Loan = await (
      await request.post(`${API_BASE}/api/v1/loans`, {
        headers: { Authorization: `Bearer ${m2.token}` },
        data: { book_id: 1 },
      })
    ).json()

    const evidence: Array<Record<string, unknown>> = []
    try {
      // Check 1: Member allowed to borrow for self via UI
      await uiLogin(page, m1.email)
      await page.goto('/books/1')
      await page.getByRole('button', { name: 'Pedir préstamo' }).click()
      await expect(page.getByText(/Préstamo creado\./)).toBeVisible()
      evidence.push({
        check_id: 'SEC-RBAC-01',
        role: 'member',
        action: 'Borrow available book for self on /books/1',
        expected: 'Allowed (201 Created + confirmation)',
        observed: 'Allowed: Préstamo creado shown',
        passed: true,
      })

      // Check 2: Member denied access to /staff/loans UI route
      await page.goto('/staff/loans')
      await expect(page).not.toHaveURL(/\/staff\/loans/)
      evidence.push({
        check_id: 'SEC-RBAC-02',
        role: 'member',
        action: 'Navigate to staff route /staff/loans',
        expected: 'Denied (redirected away from /staff/loans)',
        observed: `Redirected to ${page.url()}`,
        passed: !page.url().includes('/staff/loans'),
      })

      // Check 3: Member denied IDOR read/return on another member's loan
      const idorResp = await request.post(`${API_BASE}/api/v1/loans/${m2Loan.id}/return`, {
        headers: { Authorization: `Bearer ${m1.token}` },
      })
      expect(idorResp.status()).toBe(403)
      evidence.push({
        check_id: 'SEC-RBAC-03',
        role: 'member',
        action: `POST /api/v1/loans/${m2Loan.id}/return (other member's loan)`,
        expected: 'Denied (403 Forbidden)',
        observed: `HTTP ${idorResp.status()}`,
        passed: idorResp.status() === 403,
      })

      // Check 4: Member denied staff-only overdue refresh endpoint
      const refreshDenied = await request.post(`${API_BASE}/api/v1/loans/overdue/refresh`, {
        headers: { Authorization: `Bearer ${m1.token}` },
      })
      expect(refreshDenied.status()).toBe(403)
      evidence.push({
        check_id: 'SEC-RBAC-04',
        role: 'member',
        action: 'POST /api/v1/loans/overdue/refresh',
        expected: 'Denied (403 Forbidden)',
        observed: `HTTP ${refreshDenied.status()}`,
        passed: refreshDenied.status() === 403,
      })

      // Check 5: Librarian allowed to access /staff/loans and return m2's loan via UI
      await page.getByRole('button', { name: 'Salir' }).click()
      await uiLogin(page, 'librarian@library.dev')
      await page.goto('/staff/loans')
      await page.locator('#loan-status').selectOption('active')
      await expect(page.getByRole('heading', { name: 'Préstamos' })).toBeVisible()
      const row = page.locator('tr', { hasText: m2.email }).first()
      await row.getByRole('button', { name: 'Devolver' }).click()
      await expect(page.getByText(new RegExp(`Préstamo #${m2Loan.id} devuelto`))).toBeVisible()
      evidence.push({
        check_id: 'SEC-RBAC-05',
        role: 'librarian',
        action: `Access /staff/loans and return member loan #${m2Loan.id}`,
        expected: 'Allowed (200 OK + UI confirmation)',
        observed: `Returned loan #${m2Loan.id} on /staff/loans`,
        passed: true,
      })

      // Check 6: Public register cannot escalate role to admin (CWE-915 check)
      const escEmail = `sec_esc.${Date.now()}@library.dev`
      const escReg = await request.post(`${API_BASE}/api/v1/auth/register`, {
        data: {
          email: escEmail,
          full_name: 'Escalation Test',
          password: DEMO_PASS,
          role: 'admin',
        },
      })
      expect(escReg.status()).toBe(201)
      const escUser = await escReg.json()
      expect(escUser.role).toBe('member')
      evidence.push({
        check_id: 'SEC-RBAC-06',
        role: 'public/unauthenticated',
        action: 'POST /api/v1/auth/register with role="admin"',
        expected: 'Role forced to "member"',
        observed: `Created role="${escUser.role}"`,
        passed: escUser.role === 'member',
      })

      // Also verify librarian cannot waive fines (admin-only)
      const libWaive = await request.post(`${API_BASE}/api/v1/fines/999999/waive`, {
        headers: { Authorization: `Bearer ${libToken}` },
      })
      expect(libWaive.status()).toBe(403)
      evidence.push({
        check_id: 'SEC-RBAC-07',
        role: 'librarian',
        action: 'POST /api/v1/fines/999999/waive (admin-only endpoint)',
        expected: 'Denied (403 Forbidden)',
        observed: `HTTP ${libWaive.status()}`,
        passed: libWaive.status() === 403,
      })

      const outPath = path.resolve(__dirname, '../../../reports/team/security_access_matrix_results.json')
      fs.mkdirSync(path.dirname(outPath), { recursive: true })
      fs.writeFileSync(outPath, JSON.stringify(evidence, null, 2))
    } finally {
      await ensureAllMemberLoansReturned(request, m1.token)
      await ensureAllMemberLoansReturned(request, m2.token)
    }
  })
})
