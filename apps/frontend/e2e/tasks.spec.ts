import { expect, test } from '@playwright/test'

test('сетевая проверка выполняется в очереди', async ({ page, request }) => {
  const api = 'http://127.0.0.1:28000/api/v1/cases'
  const digest = 'a'.repeat(64)
  const response = await request.post(api, {
    data: { title: 'Проверка очереди', scope: digest },
  })
  const caseId: string = (await response.json()).id
  try {
    await page.goto('/#/cases/' + caseId + '/intelligence')
    await page.getByLabel('Модуль').selectOption('threat')
    await page.getByLabel('Цель').fill(digest)
    await page.getByRole('button', { name: 'Запустить проверку' }).click()
    await expect(page.getByText('Задача добавлена в очередь.')).toBeVisible()
    await expect(page.getByText('threat · Завершена')).toBeVisible({
      timeout: 15000,
    })
    await page.getByText('Журнал выполнения').click()
    await expect(page.getByText(/Исследование завершено/)).toBeVisible()
    await expect(page.getByText(/Классификация хеша/)).toBeVisible({
      timeout: 15000,
    })
  } finally {
    await request.delete(api + '/' + caseId)
  }
})
