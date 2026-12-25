import type { AnswerResponse, SourceArticle } from '../src/api.ts'

// Made up. Texts of the real regulations do not belong in the repository.
const LIBRARY: SourceArticle = {
  document: 'Example Regulation for the Library',
  article: '7',
  title: 'Late returns',
  source_url: 'https://ncc.example/library',
  content: [
    '(1) A borrowed book is returned within 21 days.',
    '(2) A student who returns a book late:',
    'a) pays the fee in the table below,',
    'b) may not borrow another book until the fee is paid, except',
    '1) when the student was ill and has a report,',
    '2) when the library was closed.',
    'Days late | Fee',
    '1–7 | 5',
    '8 or more | 20',
    '(3) The student may appeal to the head of the library within 7 days.',
  ].join('\n'),
}

const TEMPORARY: SourceArticle = {
  document: 'Example Regulation for the Library',
  article: 'Temporary 1',
  title: null,
  source_url: 'https://ncc.example/library',
  content: 'Fees from before this regulation are cancelled.',
}

const SECTION: SourceArticle = {
  document: 'Example Principles for Study Rooms',
  article: null,
  title: 'Group rooms',
  source_url: 'https://ncc.example/rooms',
  content: 'A – Booking:\n- A room is booked for at most two hours.\n- A group has at least three students.',
}

export const ANSWERED: AnswerResponse = {
  status: 'answered',
  answer:
    'Kitabı geç getiren öğrenci ücret öder ve bazı istisnalar dışında, ücret ödenene kadar yeni kitap alamaz.',
  conditions: [
    'Ücret, 7 güne kadar gecikmede 5, daha uzun gecikmede 20 birimdir.',
    'Raporlu olan veya kütüphane kapalı olduğu için geciken öğrenci yeni kitap alabilir.',
    'Karara 7 gün içinde itiraz edilebilir.',
  ],
  citations: [LIBRARY, TEMPORARY, SECTION],
}

export const REFUSED: AnswerResponse = { status: 'refused' }

export const UNAVAILABLE: AnswerResponse = {
  status: 'llm_unavailable',
  retrieved_articles: [SECTION, LIBRARY],
}
