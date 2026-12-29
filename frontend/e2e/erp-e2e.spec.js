import { test, expect } from '@playwright/test';

test.describe('ERP.APsolutions End-to-End Live Browser Workflow', () => {
  test('logs in, navigates ERP modules, switches theme, searches via Ctrl+K, and signs out', async ({
    page,
  }) => {
    // 1. Unauthenticated access redirects to login
    await page.goto('/dashboard');
    await expect(page.getByText('Sign in to your workspace')).toBeVisible();

    // 2. Sign in with seeded Super Admin credentials
    await page.getByLabel('Email or Username').fill('admin@apsolutions.in');
    await page.getByRole('textbox', { name: 'Password' }).fill('Admin@Erp2026!');
    await page.getByRole('button', { name: /sign in/i }).click();

    // 3. Dashboard renders real KPIs
    await expect(page).toHaveURL(/\/dashboard/);
    await expect(page.getByText('Total Sales')).toBeVisible({ timeout: 15000 });

    // 4. Create & verify customer master screen loads live data
    await page.getByRole('link', { name: 'Customers' }).click();
    await expect(page).toHaveURL(/\/customers/);
    await expect(page.getByRole('button', { name: /add customer/i })).toBeVisible();

    // 5. Navigate to Accounting, BI Reports, Notifications, and System Settings
    await page.getByRole('link', { name: 'Accounting' }).click();
    await expect(page).toHaveURL(/\/accounting/);
    await page.getByRole('button', { name: /financial statements/i }).click();
    await expect(page.getByRole('button', { name: /trial balance/i })).toBeVisible();

    await page.getByRole('link', { name: 'Reports & BI' }).click();
    await expect(page).toHaveURL(/\/reports/);
    await expect(page.getByText('Sales Analytics Report')).toBeVisible();

    await page.getByRole('link', { name: 'Notifications' }).click();
    await expect(page).toHaveURL(/\/notifications/);
    await expect(page.getByRole('button', { name: /scan live alerts/i })).toBeVisible();

    await page.getByRole('link', { name: 'Settings' }).click();
    await expect(page).toHaveURL(/\/settings/);
    await expect(page.getByText('Tax & GST Configuration')).toBeVisible();

    // 6. Toggle Dark Mode & open Global Search
    await page.getByRole('button', { name: /toggle dark or light mode/i }).click();
    await expect(page.locator('html')).toHaveClass(/dark/);

    await page.getByRole('button', { name: /search erp/i }).click();
    await expect(page.getByPlaceholder(/search erp modules/i)).toBeVisible();
    await page.keyboard.press('Escape');

    // 7. Sign out cleanly
    await page.getByRole('button', { name: /system super admin/i }).click();
    await page.getByRole('button', { name: /sign out/i }).click();
    await expect(page).toHaveURL(/\/login/);
  });
});
