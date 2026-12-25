import { parseArticle, type Block } from '../articleText'

export function ArticleText({ content }: { content: string }) {
  return (
    <div className="article-text" lang="en">
      {parseArticle(content).map((block, index) => (
        <ArticleBlock key={index} block={block} />
      ))}
    </div>
  )
}

function ArticleBlock({ block }: { block: Block }) {
  switch (block.kind) {
    case 'heading':
      return <p className="article-group">{block.text}</p>
    case 'item':
      return (
        <p className={`article-item level-${block.level}`}>
          <span className="marker">{block.marker}</span> <span>{block.text}</span>
        </p>
      )
    case 'table':
      return (
        <table>
          <tbody>
            {block.rows.map((row, index) => (
              <tr key={index}>
                {row.map((cell, column) => (
                  <td key={column}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )
    case 'paragraph':
      return <p>{block.text}</p>
  }
}
