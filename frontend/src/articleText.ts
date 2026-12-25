export type Block =
  | { kind: 'heading'; text: string }
  | { kind: 'item'; level: 0 | 1 | 2; marker: string; text: string }
  | { kind: 'paragraph'; text: string }
  | { kind: 'table'; rows: string[][] }

// "(1) ...", "a) ...", "1) ...", "- ..." and the dormitory regulation's "B – Reprimand:"
const CLAUSE = /^(\(\d+\))\s*(.*)$/
const SUB_ITEM = /^([a-zçğıöşü]{1,4}\)|[-•])\s*(.*)$/i
const NUMBERED = /^(\d+\))\s*(.*)$/
const GROUP = /^[A-Z]\s[–-]\s.+:$/

/** The API sends an article as lines of text. This finds the structure they had in the source. */
export function parseArticle(content: string): Block[] {
  const blocks: Block[] = []
  for (const line of content.split('\n')) {
    const text = line.trim()
    if (!text) continue
    const last = blocks.at(-1)
    if (text.includes(' | ')) {
      const row = text.split(' | ')
      if (last?.kind === 'table') last.rows.push(row)
      else blocks.push({ kind: 'table', rows: [row] })
    } else if (GROUP.test(text)) {
      blocks.push({ kind: 'heading', text })
    } else {
      blocks.push(
        item(text, CLAUSE, 0) ??
          item(text, SUB_ITEM, 1) ??
          item(text, NUMBERED, 2) ?? { kind: 'paragraph', text },
      )
    }
  }
  return blocks
}

function item(text: string, pattern: RegExp, level: 0 | 1 | 2): Block | null {
  const match = pattern.exec(text)
  return match && { kind: 'item', level, marker: match[1], text: match[2] }
}
