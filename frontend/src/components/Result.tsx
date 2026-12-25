import { useEffect, useState, type ReactNode } from 'react'
import type { Outcome } from '../api'
import { languageOf, OFFICIAL_LIST_URL, type Texts } from '../texts'
import { SourceList } from './SourceList'

interface Props {
  t: Texts
  question: string
  /** False while the text field still shows the same question. */
  showQuestion: boolean
  /** null while waiting for it. */
  outcome: Outcome | null
  onRetry: () => void
}

export function Result({ t, question, showQuestion, outcome, onRetry }: Props) {
  return (
    <>
      <div className="row">
        <p className="margin">{t.answer}</p>
        <div>
          <h2 className={showQuestion ? 'asked' : 'visually-hidden'} lang={languageOf(question)}>
            {question}
          </h2>
          <Summary t={t} outcome={outcome} onRetry={onRetry} />
        </div>
      </div>
      {outcome?.status === 'answered' && (
        <SourceList t={t} title={t.sources} note={t.sourcesNote} articles={outcome.citations} />
      )}
      {outcome?.status === 'llm_unavailable' && outcome.retrieved_articles.length > 0 && (
        <SourceList
          t={t}
          title={t.found}
          note={t.foundNote}
          articles={outcome.retrieved_articles}
        />
      )}
    </>
  )
}

function Summary({ t, outcome, onRetry }: Pick<Props, 't' | 'outcome' | 'onRetry'>) {
  if (outcome === null) return <Loading t={t} />
  const retry = <RetryButton t={t} onRetry={onRetry} />
  switch (outcome.status) {
    case 'answered':
      return (
        <>
          <div className="answer" lang={languageOf(outcome.answer)}>
            <p>{outcome.answer}</p>
            {outcome.conditions.length > 0 && (
              <ul>
                {outcome.conditions.map((condition, index) => (
                  <li key={index}>{condition}</li>
                ))}
              </ul>
            )}
          </div>
          <p className="check-note">{t.checkNote}</p>
        </>
      )
    case 'refused':
      return (
        <Message title={t.refusedTitle} text={t.refused}>
          <a href={OFFICIAL_LIST_URL} target="_blank" rel="noreferrer">
            {t.officialList}
            <span className="visually-hidden"> {t.newTab}</span>
          </a>
        </Message>
      )
    case 'llm_unavailable':
      return (
        <Message title={t.unavailableTitle} text={t.unavailable}>
          {retry}
        </Message>
      )
    case 'limited':
      return (
        <Message title={t.limitedTitle} text={t.limited}>
          <RetryButton t={t} onRetry={onRetry} wait={outcome.seconds} />
        </Message>
      )
    case 'network_error':
      return (
        <Message title={t.networkTitle} text={t.network}>
          {retry}
        </Message>
      )
    case 'service_error':
      return (
        <Message title={t.serviceTitle} text={t.service}>
          {retry}
        </Message>
      )
  }
}

const LONG_WAIT_MS = 12_000

function Loading({ t }: { t: Texts }) {
  const [long, setLong] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setLong(true), LONG_WAIT_MS)
    return () => clearTimeout(timer)
  }, [])
  return (
    <div className="loading">
      <div className="loading-line" />
      <p>{long ? t.loadingLong : t.loading}</p>
    </div>
  )
}

function Message({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return (
    <div className="message">
      <h3>{title}</h3>
      <p>{text}</p>
      {children}
    </div>
  )
}

function RetryButton({ t, onRetry, wait = 0 }: { t: Texts; onRetry: () => void; wait?: number }) {
  const [left, setLeft] = useState(wait)
  useEffect(() => {
    if (wait <= 0) return
    const end = Date.now() + wait * 1000
    const timer = setInterval(() => {
      const seconds = Math.max(0, Math.ceil((end - Date.now()) / 1000))
      setLeft(seconds)
      if (seconds === 0) clearInterval(timer)
    }, 1000)
    return () => clearInterval(timer)
  }, [wait])
  return (
    <button type="button" className="secondary" disabled={left > 0} onClick={onRetry}>
      {left > 0 ? t.retryIn(left) : t.retry}
    </button>
  )
}
