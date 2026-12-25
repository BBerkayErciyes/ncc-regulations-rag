import { act, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { ANSWERED, REFUSED, UNAVAILABLE } from '../mock/answers'
import { App } from './App'
import { TEXTS } from './texts'

const t = TEXTS.en

beforeEach(() => {
  localStorage.setItem('language', 'en')
})

function reply(...responses: (() => Response | Promise<Response>)[]) {
  const fetch = vi.fn<typeof globalThis.fetch>()
  for (const response of responses) fetch.mockImplementationOnce(async () => response())
  vi.stubGlobal('fetch', fetch)
  return fetch
}

async function ask(question = 'Is there a fee?') {
  const user = userEvent.setup()
  render(<App />)
  await user.type(screen.getByLabelText(t.question), `${question}{Enter}`)
  return user
}

test('empty: an example asks its question', async () => {
  const fetch = reply(() => Response.json(REFUSED))
  render(<App />)
  await userEvent.click(screen.getByRole('button', { name: t.exampleQuestions[0] }))

  expect(fetch.mock.calls[0][1]?.body).toBe(JSON.stringify({ question: t.exampleQuestions[0] }))
  expect(screen.getByLabelText(t.question)).toHaveProperty('value', t.exampleQuestions[0])
  expect(screen.queryByRole('heading', { name: t.examples })).toBeNull()
})

test('a question that is too short is not sent', async () => {
  const fetch = reply()
  const user = await ask(' x ')

  const field = screen.getByLabelText(t.question)
  expect(fetch).not.toHaveBeenCalled()
  expect(field.getAttribute('aria-invalid')).toBe('true')
  expect(document.activeElement).toBe(field)
  screen.getByText(t.tooShort)

  await user.type(field, 'y')
  expect(screen.queryByText(t.tooShort)).toBeNull()
})

test('loading: moves the focus to the result and does not ask twice', async () => {
  const fetch = reply(() => new Promise(() => {}))
  const user = await ask()

  expect(document.activeElement).toBe(screen.getByRole('region', { name: t.answer }))
  expect(screen.getByRole('status').textContent).toBe(t.loading)
  const button = screen.getByRole('button', { name: t.ask })
  expect(button.getAttribute('aria-disabled')).toBe('true')
  await user.click(button)
  expect(fetch).toHaveBeenCalledTimes(1)
})

test('loading: says so when it takes long', () => {
  vi.useFakeTimers()
  reply(() => new Promise(() => {}))
  render(<App />)
  fireEvent.click(screen.getByRole('button', { name: t.exampleQuestions[0] }))

  expect(screen.queryByText(t.loadingLong)).toBeNull()
  act(() => vi.advanceTimersByTime(12_000))
  screen.getByText(t.loadingLong)
})

test('answered: shows the answer and its sources', async () => {
  reply(() => Response.json(ANSWERED))
  const user = await ask()

  const answer = await screen.findByText(/^Kitabı geç getiren/)
  expect(answer.closest('[lang]')?.getAttribute('lang')).toBe('tr')
  expect(within(answer.parentElement!).getAllByRole('listitem')).toHaveLength(3)
  screen.getByText(t.checkNote)
  screen.getByRole('heading', { name: 'Is there a fee?' })
  expect(screen.getByRole('status').textContent).toBe('The summary is ready, with 3 sources.')

  const [first, temporary, section] = within(screen.getByRole('region', { name: t.sources }))
    .getAllByRole('heading', { level: 4 })
    .map((heading) => within(heading.closest('li')!))
  first.getByText('7')
  first.getByRole('heading', { name: 'Late returns' })
  first.getByText('Example Regulation for the Library')
  expect(first.getByRole('link', { name: /^Official page/ }).getAttribute('href')).toBe(
    'https://ncc.example/library',
  )
  const text = first.getByText('A borrowed book is returned within 21 days.')
  const details = text.closest('details')!
  expect(details.open).toBe(false)
  await user.click(first.getByText(t.fullText))
  expect(details.open).toBe(true)
  expect(first.getAllByRole('row')).toHaveLength(3)

  // Without a title the document is the heading, and without a number it is a section.
  temporary.getByText('Temporary 1')
  temporary.getByRole('heading', { name: 'Example Regulation for the Library' })
  section.getByText(t.section)
})

test('refused: does not claim that there is no rule', async () => {
  reply(() => Response.json(REFUSED))
  await ask()

  await screen.findByRole('heading', { name: t.refusedTitle })
  screen.getByText(t.refused)
  screen.getByRole('link', { name: new RegExp(t.officialList) })
  expect(screen.queryByRole('region', { name: t.sources })).toBeNull()
})

test('llm_unavailable: shows the articles, marked as unchecked', async () => {
  reply(
    () => Response.json(UNAVAILABLE),
    () => Response.json(ANSWERED),
  )
  const user = await ask()

  await screen.findByRole('heading', { name: t.unavailableTitle })
  const found = within(screen.getByRole('region', { name: t.found }))
  found.getByText(t.foundNote)
  found.getByRole('heading', { name: 'Late returns' })

  await user.click(screen.getByRole('button', { name: t.retry }))
  await screen.findByText(/^Kitabı geç getiren/)
})

test('rate limited: retrying is possible when the time is over', async () => {
  vi.useFakeTimers()
  const limited = () => new Response('{}', { status: 429, headers: { 'Retry-After': '20' } })
  const fetch = reply(limited, () => Response.json(REFUSED))
  render(<App />)
  fireEvent.click(screen.getByRole('button', { name: t.exampleQuestions[0] }))
  await act(() => vi.advanceTimersByTimeAsync(0))

  screen.getByRole('heading', { name: t.limitedTitle })
  expect(screen.getByRole('button', { name: t.retryIn(20) })).toHaveProperty('disabled', true)
  act(() => vi.advanceTimersByTime(5_000))
  screen.getByRole('button', { name: t.retryIn(15) })
  act(() => vi.advanceTimersByTime(15_000))
  fireEvent.click(screen.getByRole('button', { name: t.retry }))
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(fetch).toHaveBeenCalledTimes(2)
  screen.getByRole('heading', { name: t.refusedTitle })
})

test('network error and service error are told apart', async () => {
  reply(
    () => Promise.reject(new TypeError('Failed to fetch')),
    () => new Response('{}', { status: 503 }),
  )
  const user = await ask()

  await screen.findByRole('heading', { name: t.networkTitle })
  await user.click(screen.getByRole('button', { name: t.retry }))
  await screen.findByRole('heading', { name: t.serviceTitle })
})

test('the language switch changes the interface, keeps the answer and is remembered', async () => {
  reply(() => Response.json(ANSWERED))
  const user = await ask()
  await screen.findByText(/^Kitabı geç getiren/)
  screen.getByText(t.notice)

  await user.click(screen.getByRole('button', { name: /Türkçe/ }))
  screen.getByText(TEXTS.tr.notice)
  screen.getByText(TEXTS.tr.unofficial, { exact: false })
  screen.getByText(/^Kitabı geç getiren/)
  screen.getByRole('region', { name: TEXTS.tr.sources })
  expect(document.documentElement.lang).toBe('tr')
  expect(document.title).toBe(TEXTS.tr.title)
  expect(localStorage.getItem('language')).toBe('tr')
})

test('the question is repeated above the answer once the text field shows another one', async () => {
  reply(() => Response.json(ANSWERED))
  const user = await ask()
  await screen.findByText(/^Kitabı geç getiren/)
  const heading = screen.getByRole('heading', { name: 'Is there a fee?' })

  expect(heading.className).toBe('visually-hidden')
  await user.type(screen.getByLabelText(t.question), ' And')
  expect(heading.className).toBe('asked')
})

test('an answer without conditions has no empty list', async () => {
  reply(() => Response.json({ ...ANSWERED, conditions: [], citations: [] }))
  await ask()
  const answer = await screen.findByText(/^Kitabı geç getiren/)
  expect(within(answer.parentElement!).queryByRole('list')).toBeNull()
})
