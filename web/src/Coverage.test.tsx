import { renderToStaticMarkup } from 'react-dom/server'
import { expect, test } from 'vitest'
import { Coverage } from './Coverage'

test('reports gaps separately from an uncompleted check', () => {
  expect(renderToStaticMarkup(<Coverage complete={false} />)).toContain('December data missing')
  expect(renderToStaticMarkup(<Coverage complete={true} />)).toContain('31 of 31 days')
  expect(renderToStaticMarkup(<Coverage />)).toContain('Checking')
})
