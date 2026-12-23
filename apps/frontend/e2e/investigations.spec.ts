import { expect, test } from '@playwright/test'

test('создание дела, объекта и заметки', async ({ page, request }) => {
  const title = 'Проверка ' + Date.now()
  let caseId: string | undefined
  try {
    await page.goto('/#/cases')
    await page.getByRole('button', { name: 'Добавить дело' }).click()
    await page.getByLabel('Название', { exact: true }).fill(title)
    await page.getByRole('button', { name: 'Сохранить' }).click()
    await page.getByRole('link', { name: title }).click()
    caseId = new URL(page.url()).hash.split('/')[2]
    await page.getByRole('link', { name: 'Объекты', exact: true }).click()
    await page.getByRole('button', { name: 'Добавить объект' }).click()
    await page.getByLabel('Значение', { exact: true }).fill('example.com')
    await page.getByLabel('Тип', { exact: true }).selectOption('domain')
    await page.getByRole('button', { name: 'Сохранить' }).click()
    await expect(page.getByText('example.com', { exact: true })).toBeVisible()
    await page.getByRole('link', { name: 'Заметки' }).click()
    await page.getByRole('button', { name: 'Добавить заметку' }).click()
    await page.getByLabel('Заголовок').fill('Проверка источника')
    await page.getByLabel('Текст', { exact: true }).fill('Публичный источник')
    await page.getByRole('button', { name: 'Сохранить' }).click()
    await expect(page.getByText('Проверка источника')).toBeVisible()
  } finally {
    if (caseId)
      await request.delete('http://127.0.0.1:28000/api/v1/cases/' + caseId)
  }
})
