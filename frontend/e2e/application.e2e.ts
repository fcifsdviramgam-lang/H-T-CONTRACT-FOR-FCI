import { test, expect, type Page } from '@playwright/test';

async function signIn(page: Page, username = 'audit-admin', password = process.env.HT_E2E_PASSWORD!) {
  await page.goto('/');
  await page.getByLabel('Username', { exact: true }).fill(username);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign In', exact: true }).click();
}

for (const width of [320, 375, 390, 768, 1024, 1366, 1920]) {
  test(`login is usable at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/');
    await expect(page.getByRole('button', { name: 'Sign In', exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.getByLabel('Password', { exact: true }).fill('Synthetic only');
    await page.getByRole('button', { name: 'Show password', exact: true }).click();
    await expect(page.getByLabel('Password', { exact: true })).toHaveAttribute('type', 'text');
  });
}

test('contract and receipt expiry date survive refresh', async ({ page }) => {
  await signIn(page);
  await expect(page.getByRole('button', { name: 'Receipt Operation', exact: true })).toBeVisible();
  const token = await page.evaluate(() => localStorage.getItem('fci_ht_jwt_token'));
  const headers = { Authorization: `Bearer ${token}` };
  for (const [endpoint, data] of [
    ['depots', { code: 'UI-DEP', name: 'Synthetic UI Depot' }],
    ['contractors', { code: 'UI-CTR', name: 'Synthetic UI Contractor' }],
    ['commodities', { code: 'UI-RICE', name: 'Synthetic UI Rice' }],
  ] as const) {
    const response = await page.request.post(`/api/v1/masters/${endpoint}`, { headers, data });
    expect(response.status()).toBe(201);
  }
  await page.reload();
  await page.getByRole('button', { name: 'Settings & Masters', exact: true }).click();
  const form = page.locator('form').filter({ has: page.getByRole('heading', { name: 'Add Contract', exact: true }) });
  await form.getByLabel('Contract number', { exact: true }).fill('SYNTHETIC-UI-CONTRACT');
  await form.getByRole('combobox', { name: 'Contractor', exact: true }).selectOption({ label: 'Synthetic UI Contractor' });
  await form.getByRole('combobox', { name: 'Depot', exact: true }).selectOption({ label: 'Synthetic UI Depot' });
  await form.getByLabel('Commencement date').fill('2026-01-01');
  await form.getByLabel('Expiry date').fill('2027-12-31');
  await form.getByRole('button', { name: 'Save Contract' }).click();
  await expect(form.getByRole('status')).toContainText('Saved SYNTHETIC-UI-CONTRACT');
  await page.getByRole('button', { name: 'Receipt Operation', exact: true }).click();
  const create = page.getByRole('form', { name: 'Create Receipt Operation' });
  await expect(create.getByRole('combobox', { name: 'Contract', exact: true }).locator('option', { hasText: 'SYNTHETIC-UI-CONTRACT' })).toHaveCount(1);
  await page.reload();
  await page.getByRole('button', { name: 'Receipt Operation', exact: true }).click();
  await expect(page.getByRole('form', { name: 'Create Receipt Operation' }).getByRole('combobox', { name: 'Contract', exact: true }).locator('option', { hasText: 'SYNTHETIC-UI-CONTRACT' })).toHaveCount(1);
  const receipt = page.getByRole('form', { name: 'Create Receipt Operation' });
  const contractId = await receipt.getByRole('combobox', { name: 'Contract', exact: true }).locator('option', { hasText: 'SYNTHETIC-UI-CONTRACT' }).getAttribute('value');
  await receipt.getByRole('combobox', { name: 'Contract', exact: true }).selectOption(contractId!);
  await receipt.getByRole('combobox', { name: 'Commodity', exact: true }).selectOption({ label: 'Synthetic UI Rice' });
  await receipt.getByLabel('Operation date (IST)', { exact: true }).fill('2026-12-05');
  await receipt.getByLabel('Expiry date (optional)', { exact: true }).fill('2027-01-31');
  await receipt.getByRole('button', { name: 'Create Operation', exact: true }).click();
  await expect(page.getByRole('button', { name: /Expiry: 2027-01-31/ })).toBeVisible();
  await page.reload();
  await page.getByRole('button', { name: 'Receipt Operation', exact: true }).click();
  await page.getByRole('button', { name: /Expiry: 2027-01-31/ }).click();
  await page.getByText('View operation details', { exact: true }).click();
  await expect(page.locator('dl').getByText('2027-01-31', { exact: true })).toBeVisible();
});

test('authenticated dashboard fits requested viewport sizes', async ({ page }) => {
  await signIn(page);
  await expect(page.getByRole('button', { name: 'Refresh access', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: /Receipt Bags \(selected date\)/ })).toBeVisible();
  for (const width of [320, 375, 390, 768, 1024, 1366, 1920]) {
    await page.setViewportSize({ width, height: 900 });
    await page.evaluate(() => document.fonts.ready);
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), { message: `dashboard at ${width}px` }).toBe(true);
    if (width === 390 || width === 1366) await page.screenshot({ path: `../audit-local/dashboard-${width}.png`, fullPage: true });
  }
});

test('field user changes temporary password and cannot access admin APIs', async ({ page }) => {
  await signIn(page);
  await expect(page.getByRole('button', { name: 'Receipt Operation', exact: true })).toBeVisible();
  const adminToken = await page.evaluate(() => localStorage.getItem('fci_ht_jwt_token'));
  const password = process.env.HT_E2E_PASSWORD!;
  const response = await page.request.post('/api/v1/users', { headers: { Authorization: `Bearer ${adminToken}` }, data: {
    username: 'ui-field', full_name: 'Synthetic UI Field Operator', temporary_password: password,
    module_permissions: ['receipt', 'issue', 'labour', 'truck'], locations: [],
  } });
  expect(response.status()).toBe(201);
  await page.evaluate(() => localStorage.clear());
  await signIn(page, 'ui-field', password);
  await expect(page.getByRole('heading', { name: 'Change Temporary Password' })).toBeVisible();
  await page.getByPlaceholder('Current Temporary Password', { exact: true }).fill(password);
  await page.getByPlaceholder('New Password (8+ characters)', { exact: true }).fill(password + 'New');
  await page.getByRole('button', { name: 'Update Password', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Receipt Operation', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'User Management', exact: true })).toHaveCount(0);
  const token = await page.evaluate(() => localStorage.getItem('fci_ht_jwt_token'));
  expect((await page.request.get('/api/v1/users', { headers: { Authorization: `Bearer ${token}` } })).status()).toBe(403);
});

test('static fallback rejects paths outside the frontend bundle', async ({ request }) => {
  const response = await request.get('/%2e%2e%2f%2e%2e%2fbackend%2fapp%2fconfig.py');
  expect(response.status()).toBe(404);
  expect(await response.text()).not.toContain('os.getenv');
});
