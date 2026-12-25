import { expect, test, vi } from 'vitest'
import { ANSWERED, REFUSED, UNAVAILABLE } from '../mock/answers'
import { askQuestion } from './api'

function respond(response: Response | Error) {
  const fetch = vi.fn<typeof globalThis.fetch>(() =>
    response instanceof Response ? Promise.resolve(response) : Promise.reject(response),
  )
  vi.stubGlobal('fetch', fetch)
  return fetch
}

test('sends the question', async () => {
  const fetch = respond(Response.json(REFUSED))
  await askQuestion('Is there a fee?')

  const [url, options] = fetch.mock.calls[0]
  expect(url).toBe('/api/answer')
  expect(options).toMatchObject({ method: 'POST', body: '{"question":"Is there a fee?"}' })
})

test.each([ANSWERED, REFUSED, UNAVAILABLE])('passes on a reply: $status', async (reply) => {
  respond(Response.json(reply))
  expect(await askQuestion('Fee?')).toEqual(reply)
})

test.each([
  ['37', 37],
  [null, 60],
  ['soon', 60],
])('reads how long to wait: %s', async (header, seconds) => {
  respond(new Response('{}', { status: 429, headers: header ? { 'Retry-After': header } : {} }))
  expect(await askQuestion('Fee?')).toEqual({ status: 'limited', seconds })
})

test.each([
  ['an error status', new Response('{}', { status: 503 })],
  ['a page instead of JSON', new Response('<html>')],
  ['an unknown status', Response.json({ status: 'new' })],
  ['an answer without sources', Response.json({ status: 'answered', answer: 'Yes.', conditions: [] })],
])('is a service error: %s', async (_, response) => {
  respond(response)
  expect(await askQuestion('Fee?')).toEqual({ status: 'service_error' })
})

test.each([new TypeError('Failed to fetch'), new DOMException('Too late', 'TimeoutError')])(
  'is a network error: %s',
  async (error) => {
    respond(error)
    expect(await askQuestion('Fee?')).toEqual({ status: 'network_error' })
  },
)
