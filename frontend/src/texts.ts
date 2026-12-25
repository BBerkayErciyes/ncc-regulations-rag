export type Language = 'tr' | 'en'

const en = {
  title: 'Regulations Guide',
  subtitle: 'Regulations and directives of METU Northern Cyprus Campus',
  language: 'Language',

  question: 'Question',
  questionHint: 'For example, how to appeal, how many courses, until when',
  ask: 'Ask',
  privacy:
    'Your question is sent to Google Gemini. Do not write names, student numbers or health details.',
  tooShort: 'Write a question first.',

  examples: 'Examples',
  exampleQuestions: [
    'Can I retake a class I passed with a CC to raise my average?',
    'Can the dorm staff search my stuff?',
    'I lost my diploma, can I get another one?',
    'How much can I miss class in the engineering pathway program?',
  ],

  answer: 'Answer',
  sources: 'Sources',
  found: 'Found',
  sourcesNote: 'The articles the summary is based on, in the university’s English translation.',
  foundNote:
    'These articles look related. Nobody has checked whether they answer the question. They are in the university’s English translation.',
  article: 'Article',
  section: 'Section',
  officialPage: 'Official page',
  newTab: '(opens in a new tab)',
  fullText: 'Full text',

  loading: 'Searching the articles and writing a summary. This usually takes 5 to 10 seconds.',
  loadingLong: 'This is taking longer than usual. The answer can still come.',

  refusedTitle: 'No basis found in the regulations',
  refused:
    'This does not mean that there is no rule. Try other words, or ask about one thing at a time. Fees, dates and opening hours are usually announced elsewhere.',
  officialList: 'All regulations on the university’s site',

  unavailableTitle: 'No summary could be written',
  unavailable: 'The service that writes the summaries is not responding. You can read the articles that were found.',

  limitedTitle: 'Too many questions in a short time',
  limited: 'Each visitor can ask a few questions per minute.',
  networkTitle: 'The server could not be reached',
  network: 'Check your internet connection and try again.',
  serviceTitle: 'The service has a problem',
  service: 'This is not caused by your question. Try again in a few minutes.',
  retry: 'Try again',
  retryIn: (seconds: number) => `Try again in ${seconds} s`,

  answered: (sources: number) =>
    `The summary is ready, with ${sources} ${sources === 1 ? 'source' : 'sources'}.`,

  checkNote: 'AI summary, check the article',
  notice: 'AI summary, may miss conditions; the Turkish text of the regulations is binding.',
  unofficial: 'Unofficial student project.',
}

const tr: typeof en = {
  title: 'Yönetmelik Rehberi',
  subtitle: 'ODTÜ Kuzey Kıbrıs Kampusu yönetmelik ve yönergeleri',
  language: 'Dil',

  question: 'Soru',
  questionHint: 'Örneğin nasıl itiraz edilir, kaç ders alınır, son gün ne zaman',
  ask: 'Sor',
  privacy: 'Sorunuz Google Gemini’a gönderilir. Ad, öğrenci numarası veya sağlık bilgisi yazmayın.',
  tooShort: 'Önce bir soru yazın.',

  examples: 'Örnekler',
  exampleQuestions: [
    'Yurttan aldığım cezaya itiraz edebilir miyim, kaç günüm var?',
    'Bir dönemde en fazla kaç dersten çekilebilirim?',
    'Yaz okulunda üç ders alabilir miyim?',
    'Mezun olmama tek ders kaldı ama 7 yılım da doldu, şimdi ne olacak?',
  ],

  answer: 'Yanıt',
  sources: 'Kaynaklar',
  found: 'Bulunanlar',
  sourcesNote: 'Özetin dayandığı maddeler, üniversitenin İngilizce çevirisiyle.',
  foundNote:
    'Bu maddeler ilgili görünüyor, ama soruyu yanıtladıkları denetlenmedi. Metinler üniversitenin İngilizce çevirisidir.',
  article: 'Madde',
  section: 'Bölüm',
  officialPage: 'Resmî sayfa',
  newTab: '(yeni sekmede açılır)',
  fullText: 'Tam metin',

  loading: 'Maddeler aranıyor, özet yazılıyor. Genellikle 5 ila 10 saniye sürer.',
  loadingLong: 'Her zamankinden uzun sürüyor. Yanıt yine de gelebilir.',

  refusedTitle: 'Yönetmeliklerde dayanak bulunamadı',
  refused:
    'Bu, konuyla ilgili bir kural olmadığı anlamına gelmez. Başka sözcükler deneyin veya tek seferde tek şey sorun. Ücretler, tarihler ve çalışma saatleri genellikle başka yerde duyurulur.',
  officialList: 'Üniversitenin sitesindeki tüm yönetmelikler',

  unavailableTitle: 'Özet yazılamadı',
  unavailable: 'Özetleri yazan servis yanıt vermiyor. Bulunan maddeleri okuyabilirsiniz.',

  limitedTitle: 'Kısa sürede çok soru soruldu',
  limited: 'Her ziyaretçi dakikada birkaç soru sorabilir.',
  networkTitle: 'Sunucuya ulaşılamadı',
  network: 'İnternet bağlantınızı kontrol edip yeniden deneyin.',
  serviceTitle: 'Serviste bir sorun var',
  service: 'Sorun sorunuzdan kaynaklanmıyor. Birkaç dakika sonra yeniden deneyin.',
  retry: 'Yeniden dene',
  retryIn: (seconds) => `${seconds} sn sonra yeniden dene`,

  answered: (sources) => `Özet hazır, ${sources} kaynak var.`,

  checkNote: 'Yapay zekâ özeti, maddeye bakın',
  notice: 'Yapay zekâ özeti, koşulları atlayabilir; yönetmeliklerin Türkçe metni bağlayıcıdır.',
  unofficial: 'Resmî olmayan öğrenci projesi.',
}

export type Texts = typeof en
export const TEXTS: Record<Language, Texts> = { tr, en }

export const OFFICIAL_LIST_URL = 'https://ncc.metu.edu.tr/node/792'

const STORAGE_KEY = 'language'

export function initialLanguage(): Language {
  const saved = storage()?.getItem(STORAGE_KEY)
  if (saved === 'tr' || saved === 'en') return saved
  return navigator.language.toLowerCase().startsWith('tr') ? 'tr' : 'en'
}

export function saveLanguage(language: Language): void {
  storage()?.setItem(STORAGE_KEY, language)
}

/** Reading `localStorage` throws when the browser blocks site data. */
function storage(): Storage | null {
  try {
    return window.localStorage
  } catch {
    return null
  }
}

/** The API answers in the language of the question but does not name it. */
export function languageOf(text: string): Language {
  return /[çğıöşüÇĞİÖŞÜ]/.test(text) ? 'tr' : 'en'
}
