import { useQuery } from '@tanstack/react-query'

async function checkReadiness(): Promise<'ready'> {
  const response = await fetch('/api/v1/ready', {
    signal: AbortSignal.timeout(5000),
  })
  if (!response.ok) throw new Error('API или база данных недоступны')
  const body: unknown = await response.json()
  if (
    typeof body !== 'object' ||
    body === null ||
    !('status' in body) ||
    body.status !== 'ready'
  )
    throw new Error('Некорректный ответ API')
  return 'ready'
}

export function useReadiness() {
  return useQuery({
    queryKey: ['readiness'],
    queryFn: checkReadiness,
    refetchInterval: 30000,
  })
}
