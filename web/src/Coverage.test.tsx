import { renderToStaticMarkup } from 'react-dom/server'
import { expect, test } from 'vitest'
import { Coverage } from './Coverage'

test('reports gaps separately from an uncompleted check', () => {
  expect(renderToStaticMarkup(<Coverage complete={false} />)).toContain('December data missing')
  expect(renderToStaticMarkup(<Coverage complete={true} />)).toContain('31 of 31 days')
  expect(renderToStaticMarkup(<Coverage />)).toContain('Checking')
})

import { LongestRun } from './Statistics'

test('shows the longest observed run including a measured zero, with gaps kept separate', () => {
  expect(renderToStaticMarkup(<LongestRun annual={[null, 0, 5, 2]} />)).toContain('5 days')
  expect(renderToStaticMarkup(<LongestRun annual={[0, null]} />)).toContain('0 days')
  expect(renderToStaticMarkup(<LongestRun annual={[null]} />)).toContain('Unavailable')
})
