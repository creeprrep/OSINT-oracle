import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'

test('граф редактируется, фильтруется и сохраняет версии раскладки', async ({
  page,
  request,
}) => {
  const api = 'http://127.0.0.1:28000/api/v1/cases'
  const created = await request.post(api, { data: { title: 'Проверка графа' } })
  expect(created.status()).toBe(201)
  const caseId: string = (await created.json()).id
  const base = api + '/' + caseId
  try {
    const first = await request.post(base + '/entities', {
      data: { type: 'domain', value: 'example.com' },
    })
    const second = await request.post(base + '/entities', {
      data: { type: 'ip', value: '8.8.8.8' },
    })
    const a: string = (await first.json()).id
    const b: string = (await second.json()).id
    await request.post(base + '/relations', {
      data: {
        source_id: a,
        target_id: b,
        type: 'resolves_to',
        source: 'Проверка',
        explanation: 'DNS',
      },
    })
    await page.goto('/#/cases/' + caseId + '/graph')
    await expect(
      page.getByRole('heading', { name: 'Graph Explorer' }),
    ).toBeVisible()
    await page.getByLabel('Поиск в графе').fill('example')
    await expect(page.getByText('Объекты: 1 из 2 · Связи: 0')).toBeVisible()
    await page.getByRole('button', { name: 'Сбросить фильтры' }).click()
    await page.getByLabel('Выбрать объект графа').selectOption(a)
    await expect(
      page.getByRole('heading', { name: 'example.com' }),
    ).toBeVisible()
    await page.getByLabel('Добавлять к выделению').check()
    await page.getByLabel('Выбрать объект графа').selectOption(b)
    await expect(page.getByText('Выбрано: 2')).toBeVisible()
    await page.getByRole('button', { name: 'Снять выделение' }).click()
    await page.getByLabel('Алгоритм расположения').selectOption('circle')
    await page.getByRole('button', { name: 'Расположить' }).click()
    await page.getByRole('button', { name: 'Сохранить раскладку' }).click()
    await expect(page.getByText('Раскладка сохранена')).toBeVisible()
    const divider = page.getByRole('separator', {
      name: 'Ширина панели деталей',
    })
    await divider.focus()
    await page.keyboard.press('ArrowLeft')
    await expect(divider).toHaveAttribute('aria-valuenow', '280')
    await page.reload()
    await expect(divider).toHaveAttribute('aria-valuenow', '280')
    await page.getByRole('button', { name: 'История', exact: true }).click()
    await expect(page.getByText(/Версия 1 ·/)).toBeVisible()
    await page.getByRole('button', { name: 'Восстановить' }).click()
    await expect(page.getByText(/Раскладка восстановлена/)).toBeVisible()
    const downloadPromise = page.waitForEvent('download')
    await page.getByRole('button', { name: 'JSON' }).click()
    const download = await downloadPromise
    const path = await download.path()
    expect(path).toBeTruthy()
    const exported = JSON.parse(await readFile(path!, 'utf8')) as {
      entities: unknown[]
      relations: unknown[]
    }
    expect(exported.entities).toHaveLength(2)
    expect(exported.relations).toHaveLength(1)
    const pngPromise = page.waitForEvent('download')
    await page.getByRole('button', { name: 'PNG' }).click()
    const png = await pngPromise
    const pngBytes = await readFile((await png.path())!)
    expect(pngBytes.subarray(0, 8).toString('hex')).toBe('89504e470d0a1a0a')
    await page.getByLabel('Добавлять к выделению').uncheck()
    await page.getByLabel('Выбрать объект графа').selectOption(a)
    await page.getByRole('button', { name: 'Изменить объект' }).click()
    await page.getByLabel('Отображаемое имя').fill('Основной домен')
    await page.getByRole('button', { name: 'Сохранить', exact: true }).click()
    await expect(
      page.getByRole('heading', { name: 'Основной домен' }),
    ).toBeVisible()
    await page.getByLabel('Добавлять к выделению').check()
    await page.getByLabel('Выбрать объект графа').selectOption(b)
    await page.getByRole('button', { name: 'Создать связь' }).click()
    await page.getByLabel('Источник', { exact: true }).fill('Ручная проверка')
    await page.getByLabel('Основание связи').fill('Публичные данные')
    await page.getByRole('button', { name: 'Сохранить', exact: true }).click()
    await expect(page.getByText('Объекты: 2 из 2 · Связи: 2')).toBeVisible()
    const relations = await request.get(base + '/relations')
    const relationList = (await relations.json()) as { id: string }[]
    await page
      .getByLabel('Выбрать связь графа')
      .selectOption(relationList[0].id)
    await expect(
      page.getByRole('button', { name: 'Изменить связь' }),
    ).toBeVisible()
  } finally {
    await request.delete(base)
  }
})
