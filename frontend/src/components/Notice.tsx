import type { Texts } from '../texts'

export function Notice({ t }: { t: Texts }) {
  return (
    <footer className="notice row">
      <p>
        <strong>{t.notice}</strong> {t.unofficial}
      </p>
    </footer>
  )
}
