import { expect, test } from '@playwright/test'

test('анализ показывает сохранённый результат', async ({ page, request }) => {
  const base = 'http://127.0.0.1:28000/api/v1/cases'
  const created = await request.post(base, {
    data: { title: 'Проверка анализа' },
  })
  const caseId: string = (await created.json()).id
  let completed = false
  const result = {
    id: 'test-result',
    agent: 'graph',
    instruction: 'Проверить источник',
    created_at: '2026-01-01T00:00:00Z',
    review_status: 'pending',
    graph_applied_at: null as string | null,
    result: {
      summary: 'Требуется проверка',
      findings: ['Нужен источник'],
      limitations: ['Нет подтверждения'],
      source_ids: ['source-1'],
      proposed_entities: [
        {
          id: 'P1',
          type: 'domain',
          value: 'example.org',
          explanation: 'Нужно проверить',
        },
      ],
      proposed_relations: [
        {
          source: 'source-1',
          target: 'P1',
          type: 'references',
          explanation: 'Возможная связь',
        },
      ],
    },
  }
  try {
    await page.route('**/tasks/agent/analysis', async (route) => {
      completed = true
      await route.fulfill({
        status: 201,
        json: {
          id: 'task',
          module: 'ai:analysis',
          status: 'queued',
          attempts: 0,
          progress: 0,
          error: '',
          created_at: result.created_at,
        },
      })
    })
    await page.route('**/tasks', async (route) => {
      await route.fulfill({
        json: completed
          ? [
              {
                id: 'task',
                module: 'ai:analysis',
                status: 'completed',
                attempts: 1,
                progress: 100,
                error: '',
                created_at: result.created_at,
              },
            ]
          : [],
      })
    })
    await page.route('**/ai/agent-runs', async (route) => {
      await route.fulfill({ json: completed ? [result] : [] })
    })
    await page.route('**/ai/agent-runs/test-result/sources', async (route) => {
      await route.fulfill({
        json: [
          { id: 'source-1', kind: 'entity', fields: { value: 'example.com' } },
        ],
      })
    })
    await page.route('**/ai/agent-runs/test-result/review', async (route) => {
      result.review_status = 'accepted'
      await route.fulfill({ json: result })
    })
    await page.route(
      '**/ai/agent-runs/test-result/apply-graph',
      async (route) => {
        result.graph_applied_at = '2026-01-01T00:01:00Z'
        await route.fulfill({ json: result })
      },
    )
    await page.goto('/#/cases/' + caseId + '/ai')
    await page.getByLabel('Текст для анализа').fill('Проверить источник')
    await page.getByRole('button', { name: 'Запустить анализ' }).click()
    await page.getByText('Граф ·').click()
    await expect(
      page.getByText(/AI-проверка может содержать ошибки/),
    ).toBeVisible()
    await expect(page.getByText('Требуется проверка')).toBeVisible()
    await expect(page.getByText('Нет подтверждения')).toBeVisible()
    await expect(page.getByText('Предложения для графа')).toBeVisible()
    await expect(page.getByText('Возможная связь')).toBeVisible()
    await page.getByText('Записи дела, указанные моделью').click()
    await expect(page.getByText('example.com')).toBeVisible()
    await expect(
      page.getByRole('button', { name: 'Добавить все предложения в граф' }),
    ).toHaveCount(0)
    await page.getByRole('button', { name: 'Отметить проверенным' }).click()
    await page
      .getByRole('button', { name: 'Добавить все предложения в граф' })
      .click()
    await expect(page.getByText('Предложения добавлены в граф.')).toBeVisible()
    await expect(
      page.getByRole('button', { name: 'Добавить все предложения в граф' }),
    ).toHaveCount(0)
  } finally {
    await request.delete(base + '/' + caseId)
  }
})

test('предложения графа без источников показывают предупреждение', async ({
  page,
  request,
}) => {
  const base = 'http://127.0.0.1:28000/api/v1/cases'
  const created = await request.post(base, {
    data: { title: 'Предложения графа' },
  })
  const caseId: string = (await created.json()).id
  try {
    await page.route('**/ai/agent-runs', async (route) => {
      await route.fulfill({
        json: [
          {
            id: 'graph-result',
            agent: 'graph',
            instruction: 'Анализ',
            created_at: '2026-01-01T00:00:00Z',
            review_status: 'pending',
            result: {
              summary: 'Предложение',
              findings: [],
              limitations: [],
              source_ids: [],
              proposed_entities: [
                {
                  id: 'P1',
                  type: 'domain',
                  value: 'example.org',
                  explanation: 'Гипотеза',
                },
              ],
              proposed_relations: [],
            },
          },
        ],
      })
    })
    await page.goto('/#/cases/' + caseId + '/ai')
    await page.getByText('Граф ·').click()
    await expect(page.getByText(/Модель не указала записи дела/)).toBeVisible()
    await expect(
      page.getByText(/^Проверьте основания предложений перед добавлением/),
    ).toBeVisible()
  } finally {
    await request.delete(base + '/' + caseId)
  }
})

test('чат сохраняет введённый текст при ошибке провайдера', async ({
  page,
  request,
}) => {
  const base = 'http://127.0.0.1:28000/api/v1/cases'
  const created = await request.post(base, { data: { title: 'Проверка чата' } })
  const caseId: string = (await created.json()).id
  try {
    await page.goto('/#/cases/' + caseId + '/ai')
    await expect(
      page.getByRole('heading', { name: 'AI-помощник' }),
    ).toBeVisible()
    await page.getByLabel('Сообщение').fill('Проверить данные')
    await page.getByRole('button', { name: 'Отправить' }).click()
    await expect(page.getByRole('alert')).toBeVisible()
    await expect(page.getByLabel('Сообщение')).toHaveValue('Проверить данные')
  } finally {
    await request.delete(base + '/' + caseId)
  }
})

test('чат показывает прерванный ответ и сохраняет текст вопроса', async ({
  page,
  request,
}) => {
  const base = 'http://127.0.0.1:28000/api/v1/cases'
  const created = await request.post(base, { data: { title: 'Поток чата' } })
  const caseId: string = (await created.json()).id
  try {
    await page.route('**/ai/messages/stream', async (route) => {
      await route.fulfill({
        contentType: 'application/x-ndjson',
        body: '{"type":"delta","content":"Часть ответа"}\n{"type":"error","message":"Ошибка провайдера"}\n',
      })
    })
    await page.goto('/#/cases/' + caseId + '/ai')
    await page.getByLabel('Сообщение').fill('Мой вопрос')
    await page.getByRole('button', { name: 'Отправить' }).click()
    await expect(page.getByText('Ответ прерван')).toBeVisible()
    await expect(page.getByText('Часть ответа')).toBeVisible()
    await expect(page.getByRole('alert')).toContainText('Ошибка провайдера')
    await expect(page.getByLabel('Сообщение')).toHaveValue('Мой вопрос')
  } finally {
    await request.delete(base + '/' + caseId)
  }
})

test('чат показывает записи, указанные в сохранённом ответе', async ({
  page,
  request,
}) => {
  const base = 'http://127.0.0.1:28000/api/v1/cases'
  const created = await request.post(base, {
    data: { title: 'Источники чата' },
  })
  const caseId: string = (await created.json()).id
  try {
    await page.route('**/ai/messages', async (route) => {
      await route.fulfill({
        json: [
          {
            id: 'reply',
            role: 'assistant',
            content: 'Запись [E1]',
            source_ids: ['source-1'],
          },
        ],
      })
    })
    await page.route('**/ai/messages/reply/sources', async (route) => {
      await route.fulfill({
        json: [
          { id: 'source-1', kind: 'entity', fields: { value: 'example.com' } },
        ],
      })
    })
    await page.goto('/#/cases/' + caseId + '/ai')
    await page.getByText('Записи дела, указанные моделью').click()
    await expect(page.getByText('example.com')).toBeVisible()
  } finally {
    await request.delete(base + '/' + caseId)
  }
})

test('новый текст в чате не исчезает после ответа на предыдущий вопрос', async ({
  page,
  request,
}) => {
  const base = 'http://127.0.0.1:28000/api/v1/cases'
  const created = await request.post(base, { data: { title: 'Черновик чата' } })
  const caseId: string = (await created.json()).id
  let release = () => {}
  const pending = new Promise<void>((resolve) => {
    release = resolve
  })
  try {
    await page.route('**/ai/messages/stream', async (route) => {
      await pending
      await route.fulfill({
        contentType: 'application/x-ndjson',
        body: '{"type":"delta","content":"Ответ"}\n{"type":"done"}\n',
      })
    })
    await page.goto('/#/cases/' + caseId + '/ai')
    const input = page.getByLabel('Сообщение')
    await input.fill('Первый вопрос')
    await page.getByRole('button', { name: 'Отправить' }).click()
    await expect(
      page.getByRole('button', { name: 'Ожидание ответа…' }),
    ).toBeDisabled()
    await input.fill('Следующий вопрос')
    release()
    await expect(page.getByRole('button', { name: 'Отправить' })).toBeEnabled()
    await expect(input).toHaveValue('Следующий вопрос')
  } finally {
    release()
    await request.delete(base + '/' + caseId)
  }
})

test('новый текст анализа не исчезает после постановки предыдущей задачи', async ({
  page,
  request,
}) => {
  const base = 'http://127.0.0.1:28000/api/v1/cases'
  const created = await request.post(base, {
    data: { title: 'Черновик анализа' },
  })
  const caseId: string = (await created.json()).id
  let release = () => {}
  const pending = new Promise<void>((resolve) => {
    release = resolve
  })
  try {
    await page.route('**/tasks/agent/analysis', async (route) => {
      await pending
      await route.fulfill({ status: 201, json: { id: 'task' } })
    })
    await page.goto('/#/cases/' + caseId + '/ai')
    const input = page.getByLabel('Текст для анализа')
    await input.fill('Первый анализ')
    await page.getByRole('button', { name: 'Запустить анализ' }).click()
    await expect(page.getByRole('button', { name: 'Анализ…' })).toBeDisabled()
    await input.fill('Следующий анализ')
    release()
    await expect(
      page.getByRole('button', { name: 'Запустить анализ' }),
    ).toBeEnabled()
    await expect(input).toHaveValue('Следующий анализ')
  } finally {
    release()
    await request.delete(base + '/' + caseId)
  }
})

test('локальная модель передаёт ответ по частям и сохраняет историю', async ({
  page,
  request,
}) => {
  test.skip(process.env.ORACLE_LIVE_AI !== '1', 'Нужна локальная модель Ollama')
  test.setTimeout(180_000)
  const base = 'http://127.0.0.1:28000/api/v1/cases'
  const created = await request.post(base, {
    data: { title: 'Проверка потокового ответа' },
  })
  const caseId: string = (await created.json()).id
  const prompt = 'Перечисли десять цветов на русском языке, без пояснений.'
  try {
    await page.goto('/#/cases/' + caseId + '/ai')
    await page.getByLabel('Сообщение').fill(prompt)
    await page.getByRole('button', { name: 'Отправить' }).click()
    await expect(page.getByText('Помощник отвечает…')).toBeVisible({
      timeout: 120_000,
    })
    await expect(page.getByLabel('Сообщение')).toHaveValue('', {
      timeout: 120_000,
    })
    await expect(page.getByText('Помощник отвечает…')).toHaveCount(0)
    const history = await request.get(base + '/' + caseId + '/ai/messages')
    const messages: { role: string; content: string }[] = await history.json()
    expect(messages.map((message) => message.role)).toEqual([
      'user',
      'assistant',
    ])
    expect(messages[0].content).toBe(prompt)
    expect(messages[1].content.trim().length).toBeGreaterThan(0)
    await page.reload()
    await expect(
      page.getByText(messages[1].content, { exact: true }),
    ).toBeVisible()
  } finally {
    await request.delete(base + '/' + caseId)
  }
})

test('локальная модель указывает источник из дела', async ({
  page,
  request,
}) => {
  test.skip(process.env.ORACLE_LIVE_AI !== '1', 'Нужна локальная модель Ollama')
  test.setTimeout(180_000)
  const base = 'http://127.0.0.1:28000/api/v1/cases'
  const created = await request.post(base, {
    data: { title: 'Проверка ссылки' },
  })
  const caseId: string = (await created.json()).id
  try {
    const entity = await request.post(`${base}/${caseId}/entities`, {
      data: { type: 'domain', value: 'example.com' },
    })
    expect(entity.status()).toBe(201)
    const entityId: string = (await entity.json()).id
    await page.goto('/#/cases/' + caseId + '/ai')
    await page
      .getByLabel('Сообщение')
      .fill(
        'Назови домен из дела и укажи ссылку на запись в квадратных скобках.',
      )
    await page
      .getByLabel('Передать провайдеру выборку объектов, связей и заметок дела')
      .first()
      .check()
    await page.getByRole('button', { name: 'Отправить' }).click()
    await expect(page.getByLabel('Сообщение')).toHaveValue('', {
      timeout: 150_000,
    })
    const messages: { source_ids: string[] }[] = await (
      await request.get(`${base}/${caseId}/ai/messages`)
    ).json()
    expect(messages.at(-1)?.source_ids).toContain(entityId)
    await page.getByText('Записи дела, указанные моделью').click()
    await expect(page.getByText('example.com')).toBeVisible()
  } finally {
    await request.delete(base + '/' + caseId)
  }
})

test('локальная модель предлагает граф, который пользователь проверяет и добавляет', async ({
  page,
  request,
}) => {
  test.skip(process.env.ORACLE_LIVE_AI !== '1', 'Нужна локальная модель Ollama')
  test.setTimeout(240_000)
  const base = 'http://127.0.0.1:28000/api/v1/cases'
  const created = await request.post(base, {
    data: { title: 'Проверка предложений графа' },
  })
  const caseId: string = (await created.json()).id
  try {
    const entity = await request.post(`${base}/${caseId}/entities`, {
      data: { type: 'domain', value: 'example.com' },
    })
    expect(entity.status()).toBe(201)
    const entityId: string = (await entity.json()).id
    const note = await request.post(`${base}/${caseId}/notes`, {
      data: {
        title: 'Тестовая заметка',
        body: 'В тестовых материалах example.com ссылается на example.org.',
      },
    })
    expect(note.status()).toBe(201)
    await page.goto('/#/cases/' + caseId + '/ai')
    await page.getByLabel('Роль').selectOption('graph')
    await page
      .getByLabel('Текст для анализа')
      .fill(
        'По заметке предложи объект example.org и связь references от существующего домена к нему.',
      )
    await page
      .getByLabel('Передать провайдеру выборку объектов, связей и заметок дела')
      .last()
      .check()
    await page.getByRole('button', { name: 'Запустить анализ' }).click()
    await expect(page.getByText('Граф ·')).toBeVisible({ timeout: 200_000 })
    const runs: {
      result: {
        proposed_entities: { id: string; value: string; type: string }[]
        proposed_relations: { source: string; target: string; type: string }[]
      }
    }[] = await (await request.get(`${base}/${caseId}/ai/agent-runs`)).json()
    expect(runs).toHaveLength(1)
    const proposal = runs[0].result.proposed_entities.find(
      (item) => item.value === 'example.org' && item.type === 'domain',
    )
    expect(proposal).toBeDefined()
    expect(runs[0].result.proposed_relations).toContainEqual(
      expect.objectContaining({
        source: entityId,
        target: proposal?.id,
        type: 'references',
      }),
    )
    expect(
      await (await request.get(`${base}/${caseId}/entities`)).json(),
    ).toHaveLength(1)
    await page.getByText('Граф ·').click()
    await expect(page.getByText(/P\d+: domain — example.org/)).toBeVisible()
    await expect(page.getByText('Предложения для графа')).toBeVisible()
    await page.getByRole('button', { name: 'Отметить проверенным' }).click()
    await page
      .getByRole('button', { name: 'Добавить все предложения в граф' })
      .click()
    await expect(page.getByText('Предложения добавлены в граф.')).toBeVisible()
    const entities: { id: string; value: string; verification: string }[] =
      await (await request.get(`${base}/${caseId}/entities`)).json()
    const added = entities.find((item) => item.value === 'example.org')
    expect(added?.verification).toBe('unverified')
    const relations: {
      source_id: string
      target_id: string
      type: string
      verification: string
    }[] = await (await request.get(`${base}/${caseId}/relations`)).json()
    expect(relations).toContainEqual(
      expect.objectContaining({
        source_id: entityId,
        target_id: added?.id,
        type: 'references',
        verification: 'unverified',
      }),
    )
  } finally {
    await request.delete(base + '/' + caseId)
  }
})
