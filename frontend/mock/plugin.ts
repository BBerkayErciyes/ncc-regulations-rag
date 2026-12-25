import type { Plugin } from 'vite'
import { ANSWERED, REFUSED, UNAVAILABLE } from './answers.ts'

/** Answers `POST /api/answer` in the dev server. The question chooses the state, see docs/ui.md. */
export function mockApi(): Plugin {
  return {
    name: 'mock-api',
    configureServer(server) {
      server.middlewares.use('/api/answer', (request, response) => {
        let body = ''
        request.on('data', (chunk) => (body += chunk))
        request.on('end', () => {
          const { question } = JSON.parse(body) as { question: string }
          const [status, reply] = replyTo(question)
          setTimeout(
            () => {
              response.writeHead(status, {
                'Content-Type': 'application/json',
                ...(status === 429 && { 'Retry-After': '20' }),
              })
              response.end(JSON.stringify(reply))
            },
            question.includes('slow') ? 15_000 : 2_000,
          )
        })
      })
    },
  }
}

function replyTo(question: string): [number, object] {
  if (question.includes('refused')) return [200, REFUSED]
  if (question.includes('unavailable')) return [200, UNAVAILABLE]
  if (question.includes('limited')) return [429, { detail: 'too many questions' }]
  if (question.includes('broken')) return [503, { detail: 'database unavailable' }]
  return [200, ANSWERED]
}
