import { useEffect, useRef, useState } from 'react'
import { askQuestion, type Outcome } from './api'
import { Examples } from './components/Examples'
import { Masthead } from './components/Masthead'
import { Notice } from './components/Notice'
import { QuestionForm } from './components/QuestionForm'
import { Result } from './components/Result'
import { initialLanguage, saveLanguage, TEXTS, type Language, type Texts } from './texts'

interface Asked {
  question: string
  outcome: Outcome | null
}

export function App() {
  const [language, setLanguage] = useState(initialLanguage)
  const [question, setQuestion] = useState('')
  const [asked, setAsked] = useState<Asked | null>(null)
  const result = useRef<HTMLElement>(null)
  const t = TEXTS[language]
  const waiting = asked !== null && asked.outcome === null

  useEffect(() => {
    document.documentElement.lang = language
    document.title = t.title
  }, [language, t])

  useEffect(() => {
    if (waiting) result.current?.focus()
  }, [waiting])

  function changeLanguage(next: Language) {
    setLanguage(next)
    saveLanguage(next)
  }

  async function ask(text: string) {
    if (waiting) return
    setQuestion(text)
    setAsked({ question: text, outcome: null })
    setAsked({ question: text, outcome: await askQuestion(text) })
  }

  return (
    <>
      <Masthead t={t} language={language} onLanguage={changeLanguage} />
      <main>
        <QuestionForm
          t={t}
          question={question}
          waiting={waiting}
          onChange={setQuestion}
          onAsk={ask}
        />
        {asked ? (
          <section ref={result} className="result" tabIndex={-1} aria-label={t.answer}>
            <Result
              t={t}
              question={asked.question}
              showQuestion={question.trim() !== asked.question}
              outcome={asked.outcome}
              onRetry={() => ask(asked.question)}
            />
          </section>
        ) : (
          <Examples t={t} onAsk={ask} />
        )}
        <p role="status" className="visually-hidden">
          {asked && announcement(t, asked.outcome)}
        </p>
      </main>
      <Notice t={t} />
    </>
  )
}

function announcement(t: Texts, outcome: Outcome | null): string {
  if (outcome === null) return t.loading
  switch (outcome.status) {
    case 'answered':
      return t.answered(outcome.citations.length)
    case 'refused':
      return t.refusedTitle
    case 'llm_unavailable':
      return t.unavailableTitle
    case 'limited':
      return t.limitedTitle
    case 'network_error':
      return t.networkTitle
    case 'service_error':
      return t.serviceTitle
  }
}
