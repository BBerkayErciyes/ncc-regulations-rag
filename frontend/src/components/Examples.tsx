import type { Texts } from '../texts'

export function Examples({ t, onAsk }: { t: Texts; onAsk: (question: string) => void }) {
  return (
    <section className="row" aria-labelledby="examples">
      <h2 id="examples" className="margin">
        {t.examples}
      </h2>
      <ul className="examples">
        {t.exampleQuestions.map((question) => (
          <li key={question}>
            <button type="button" onClick={() => onAsk(question)}>
              {question}
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
