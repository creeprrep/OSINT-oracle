import { expect, test } from '@playwright/test'

test('анализ документа и поиск результата', async ({ page, request }) => {
  const base = 'http://127.0.0.1:28000/api/v1/cases'
  const created = await request.post(base, {
    data: { title: 'Проверка документа' },
  })
  expect(created.ok()).toBeTruthy()
  const { id } = (await created.json()) as { id: string }
  try {
    await page.goto('/#/cases/' + id + '/intelligence')
    await page.getByLabel('Модуль').selectOption('document')
    await page.getByLabel('Файл до 10 МБ').setInputFiles({
      name: 'report.txt',
      mimeType: 'text/plain',
      buffer: Buffer.from('https://example.com'),
    })
    await page.getByRole('button', { name: 'Запустить проверку' }).click()
    await expect(page.getByText('Задача добавлена в очередь.')).toBeVisible()
    await expect(page.getByText('Текст и метаданные документа')).toBeVisible({
      timeout: 15000,
    })
    await page.getByLabel('Поиск по результатам').fill('example.com')
    await page.getByRole('button', { name: 'Найти' }).click()
    await expect(page.getByText('Текст и метаданные документа')).toBeVisible()
  } finally {
    await request.delete(base + '/' + id)
  }
})
