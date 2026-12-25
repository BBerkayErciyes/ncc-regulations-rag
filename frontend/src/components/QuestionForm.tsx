import { useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { MAX_QUESTION, MIN_QUESTION } from '../api'
import type { Texts } from '../texts'

interface Props {
  t: Texts
  question: string
  waiting: boolean
  onChange: (question: string) => void
  onAsk: (question: string) => void
}

export function QuestionForm({ t, question, waiting, onChange, onAsk }: Props) {
  const field = useRef<HTMLTextAreaElement>(null)
  const [tooShort, setTooShort] = useState(false)

  function submit(event: FormEvent) {
    event.preventDefault()
    if (waiting) return
    const trimmed = question.trim()
    if (trimmed.length < MIN_QUESTION) {
      setTooShort(true)
      field.current?.focus()
      return
    }
    onAsk(trimmed)
  }

  function submitOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    event.currentTarget.form?.requestSubmit()
  }

  return (
    <form className="row" onSubmit={submit} noValidate>
      <label className="margin" htmlFor="question">
        {t.question}
      </label>
      <div>
        <textarea
          ref={field}
          id="question"
          rows={2}
          maxLength={MAX_QUESTION}
          placeholder={t.questionHint}
          value={question}
          aria-invalid={tooShort}
          aria-describedby={tooShort ? 'question-error privacy' : 'privacy'}
          onKeyDown={submitOnEnter}
          onChange={(event) => {
            setTooShort(false)
            onChange(event.target.value)
          }}
        />
        {tooShort && (
          <p id="question-error" className="error">
            {t.tooShort}
          </p>
        )}
        <div className="form-end">
          {/* Not `disabled`, which would take the focus away from the button. */}
          <button type="submit" className="primary" aria-disabled={waiting}>
            {t.ask}
          </button>
          <p id="privacy" className="hint">
            {t.privacy}
          </p>
        </div>
      </div>
    </form>
  )
}
