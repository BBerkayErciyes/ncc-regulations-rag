/** An article as `POST /api/answer` returns it. */
export interface SourceArticle {
  document: string
  /** "12" or "Temporary 1"; null for a section of a document without article numbers. */
  article: string | null
  title: string | null
  source_url: string
  content: string
}

/** The body of a successful `POST /api/answer`. */
export type AnswerResponse =
  | {
      status: 'answered'
      /** The direct answer, in a sentence or two. */
      answer: string
      /** What it depends on, one point each. */
      conditions: string[]
      /** The best match of the search first. */
      citations: SourceArticle[]
    }
  | { status: 'refused' }
  | { status: 'llm_unavailable'; retrieved_articles: SourceArticle[] }

/** Everything that can come of asking a question. */
export type Outcome =
  | AnswerResponse
  | { status: 'limited'; seconds: number }
  | { status: 'network_error' }
  | { status: 'service_error' }

/** The limits of the API. */
export const MIN_QUESTION = 2
export const MAX_QUESTION = 500

/** Longer than the server needs when every attempt to reach the model fails. */
const TIMEOUT_MS = 150_000
const DEFAULT_WAIT_SECONDS = 60

/** Never rejects: every failure is an outcome. */
export async function askQuestion(question: string): Promise<Outcome> {
  let response: Response
  let body: unknown
  try {
    response = await fetch('/api/answer', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
      signal: AbortSignal.timeout(TIMEOUT_MS),
    })
    body = response.ok ? await response.json() : null
  } catch (error) {
    // The server replied, but not with JSON.
    if (error instanceof SyntaxError) return { status: 'service_error' }
    return { status: 'network_error' }
  }
  if (response.status === 429) {
    const seconds = Number(response.headers.get('Retry-After'))
    return { status: 'limited', seconds: seconds > 0 ? Math.ceil(seconds) : DEFAULT_WAIT_SECONDS }
  }
  return isAnswerResponse(body) ? body : { status: 'service_error' }
}

function isAnswerResponse(body: unknown): body is AnswerResponse {
  if (typeof body !== 'object' || body === null || !('status' in body)) return false
  switch (body.status) {
    case 'answered':
      return (
        'answer' in body &&
        typeof body.answer === 'string' &&
        'conditions' in body &&
        Array.isArray(body.conditions) &&
        'citations' in body &&
        Array.isArray(body.citations)
      )
    case 'refused':
      return true
    case 'llm_unavailable':
      return 'retrieved_articles' in body && Array.isArray(body.retrieved_articles)
    default:
      return false
  }
}
