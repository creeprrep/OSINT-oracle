import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from './App'

function renderApp() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={client}>
      <App />
    </QueryClientProvider>,
  )
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('Состояние платформы', () => {
  it('показывает готовность API', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ status: 'ready' }),
      }),
    )
    renderApp()
    expect(
      await screen.findByText('API отвечает, схема базы данных актуальна.'),
    ).toBeTruthy()
  })

  it('показывает ошибку и повторяет проверку', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({ ok: false })
      .mockResolvedValue({
        ok: true,
        json: async () => ({ status: 'ready' }),
      })
    vi.stubGlobal('fetch', fetchMock)
    renderApp()
    expect(
      await screen.findByText(/Не удалось подтвердить готовность/),
    ).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Проверить' }))
    await waitFor(() => expect(screen.getByText(/API отвечает/)).toBeTruthy())
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })
})
