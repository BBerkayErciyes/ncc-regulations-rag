import type { Language, Texts } from '../texts'

interface Props {
  t: Texts
  language: Language
  onLanguage: (language: Language) => void
}

const NAMES: Record<Language, string> = { tr: 'Türkçe', en: 'English' }

export function Masthead({ t, language, onLanguage }: Props) {
  return (
    <header className="masthead row">
      <div className="masthead-text">
        <div>
          <h1>{t.title}</h1>
          <p>{t.subtitle}</p>
        </div>
        <div className="languages" role="group" aria-label={t.language}>
          {(['tr', 'en'] as const).map((code) => (
            <button
              key={code}
              type="button"
              lang={code}
              aria-label={`${code.toUpperCase()}, ${NAMES[code]}`}
              aria-pressed={language === code}
              onClick={() => onLanguage(code)}
            >
              {code.toUpperCase()}
            </button>
          ))}
        </div>
      </div>
    </header>
  )
}
