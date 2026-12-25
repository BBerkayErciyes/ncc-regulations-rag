import type { SourceArticle } from '../api'
import type { Texts } from '../texts'
import { ArticleText } from './ArticleText'

interface Props {
  t: Texts
  title: string
  note: string
  articles: SourceArticle[]
}

export function SourceList({ t, title, note, articles }: Props) {
  return (
    <section aria-labelledby="sources">
      <div className="row">
        <h3 id="sources" className="margin">
          {title}
        </h3>
        <p className="hint">{note}</p>
      </div>
      <ol className="sources">
        {articles.map((article, index) => (
          <li key={index} className="source">
            <Source t={t} article={article} />
          </li>
        ))}
      </ol>
    </section>
  )
}

function Source({ t, article }: { t: Texts; article: SourceArticle }) {
  // "Temporary 1" does not fit at the size of a plain number.
  const long = article.article !== null && !/^\d/.test(article.article)
  return (
    <>
      <p className="reference">
        <span className="reference-label">{article.article ? t.article : t.section}</span>{' '}
        <span className={long ? 'number long' : 'number'}>{article.article ?? '§'}</span>
      </p>
      <div className="source-head">
        <h4 lang="en">{article.title ?? article.document}</h4>
        <p className="source-origin">
          {article.title && <span lang="en">{article.document}</span>}
          <a href={article.source_url} target="_blank" rel="noreferrer">
            {t.officialPage}
            <span className="visually-hidden"> {t.newTab}</span>
          </a>
        </p>
      </div>
      <details>
        <summary>{t.fullText}</summary>
        <ArticleText content={article.content} />
      </details>
    </>
  )
}
