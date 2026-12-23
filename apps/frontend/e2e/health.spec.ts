import { expect, test } from '@playwright/test'

test('обзор отображает реальное состояние API и базы', async ({ page }) => {
  await page.goto('/')
  await expect(
    page.getByRole('heading', { name: 'Обзор системы' }),
  ).toBeVisible()
  await expect(
    page.getByText('API отвечает, схема базы данных актуальна.'),
  ).toBeVisible()
})
