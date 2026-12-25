import { expect, test } from 'vitest'
import { parseArticle } from './articleText'

test('finds clauses, sub-items, groups, tables and plain text', () => {
  const content = [
    'The penalties are:',
    'A – Warning:',
    'a) Making noise,',
    '(1) Grades are:',
    'ii) roman',
    '1) numbered',
    '- dashed',
    'AA | 4.00',
    'BA | 3.50',
    '',
    'S Satisfactory',
  ].join('\n')

  expect(parseArticle(content)).toEqual([
    { kind: 'paragraph', text: 'The penalties are:' },
    { kind: 'heading', text: 'A – Warning:' },
    { kind: 'item', level: 1, marker: 'a)', text: 'Making noise,' },
    { kind: 'item', level: 0, marker: '(1)', text: 'Grades are:' },
    { kind: 'item', level: 1, marker: 'ii)', text: 'roman' },
    { kind: 'item', level: 2, marker: '1)', text: 'numbered' },
    { kind: 'item', level: 1, marker: '-', text: 'dashed' },
    {
      kind: 'table',
      rows: [
        ['AA', '4.00'],
        ['BA', '3.50'],
      ],
    },
    { kind: 'paragraph', text: 'S Satisfactory' },
  ])
})
