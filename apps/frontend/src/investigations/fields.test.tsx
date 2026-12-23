import { describe, expect, it } from 'vitest'
import { parseFields } from './fields'

describe('Поля формы', () => {
  it('разбирает теги и метаданные', () => {
    const form = new FormData()
    form.set('type', 'domain')
    form.set('value', 'example.com')
    form.set('tags', ' public, research, ')
    form.set('confidence', '75')
    form.set('details', '{"note":"test"}')
    const values = parseFields('entities', form)
    expect(values.tags).toEqual(['public', 'research'])
    expect(values.confidence).toBe(75)
    expect(values.details).toEqual({ note: 'test' })
  })

  it('отклоняет некорректный JSON', () => {
    const form = new FormData()
    form.set('details', '{')
    expect(() => parseFields('entities', form)).toThrow()
  })
})
