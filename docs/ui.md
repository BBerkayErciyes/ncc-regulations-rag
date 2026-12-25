# Web interface

One page: ask a question, read the summary, check it against the articles. It should feel like a
well-set regulations handbook. The articles are the product; the generated summary only leads to
them.

## Layout

Two columns, centred on the page as one block. The text in them is left-aligned:

```
| margin 8.5rem | text, at most 42rem                                  |
|               | Regulations Guide                          TR | EN   |
|===============|======================================================|
| Question      | [ text field                                       ] |
|               | [Ask]  privacy hint                                  |
|---------------|------------------------------------------------------|
| Examples      | question, one per line                               |
|---------------|------------------------------------------------------|
| Answer        | The summary                                          |
|---------------|------------------------------------------------------|
| Article       | Title of the article                                 |
| 12            | Document · official page                             |
|               | + Full text                                          |
|======================================================================|
| AI summary, may miss conditions ... · Unofficial student project     |
```

The margin holds what a handbook puts there: labels and article numbers. Below 45rem there is one
column. Labels move above their text, and an article number stays to the left of its title, while
the full text uses the whole width.

The notice at the bottom sticks to the window, so it is visible in every state. In one column, and
on windows lower than 30rem, it is at the end of the page instead, where it does not cover the text.
In one column a short line under the answer says "AI summary, check the article".

## Tokens

Defined once, in `frontend/src/styles.css`.

| Token | Value | Use | Contrast on paper |
| --- | --- | --- | --- |
| `--paper` | `#f8f4eb` | background | |
| `--field` | `#fffdf8` | text field | |
| `--ink` | `#1e1a16` | text, heavy rules | 15.7 |
| `--ink-soft` | `#5c5347` | labels, hints | 6.8 |
| `--edge` | `#857a69` | border of the text field | 3.8 |
| `--rule` | `#d6ccb9` | thin rules, decoration only | |
| `--accent` | `#8a1c14` | article numbers, links, button, focus | 8.4 |

Type: **Source Serif 4** for headings, summaries, articles and example questions, **Source Sans 3**
for labels, controls and hints. Both are served by us, in the `latin` and `latin-ext` subsets,
which together have every Turkish letter. Sizes: 0.875, 1, 1.125, 1.375, 1.75 and 2.25rem.

Space comes in steps of 0.25rem. Corners are square, there are no shadows, and separation comes from
rules: 2px ink at the top and bottom of the page, 1px `--rule` between entries.

Motion: one, the line that moves while an answer is being written. It stands still with
`prefers-reduced-motion`.

## States

| State | From | What is shown |
| --- | --- | --- |
| Empty | start | Example questions; one click asks |
| Loading | request sent | A moving line and how long it usually takes. After 12 s: that it is taking longer. The button is inactive |
| Answered | `answered` | The direct answer as a paragraph, its conditions as a list, then the sources, best match of the search first |
| Refused | `refused` | That no basis was found, which does not mean there is no rule; what to try; link to the official list |
| No summary | `llm_unavailable` | That no summary could be written, retry, and the articles that were found, marked as unchecked |
| Rate limited | HTTP 429 | How long to wait, from `Retry-After`; retry becomes active when the time is over |
| Network error | no response within 150 s | Check the connection, retry |
| Service error | any other status | The service has a problem, retry |

The question stays in the text field. When the reader changes it, the question that was asked appears
above its answer.

The limit of 150 s is above the longest time the server needs when every attempt fails.

A question shorter than 2 characters is not sent; the field says why. The field stops at 500, the
limit of the API.

## Components

| Component | Does |
| --- | --- |
| `App` | Holds the language, the question and the outcome |
| `Masthead` | Title and the `TR \| EN` switch |
| `QuestionForm` | Text field, button, privacy hint |
| `Examples` | Example questions of the current language |
| `Result` | One view for each state above |
| `SourceList` | The articles: number, title, document, link, full text |
| `ArticleText` | Sets clauses and sub-items with hanging markers, and table rows as a table |
| `Notice` | The two sentences that are always visible |

`api.ts` turns every response, error and timeout into one typed `Outcome`, so components do not know
about HTTP. `texts.ts` has all interface text in both languages with one type, so a missing
translation does not compile.

## Language

The switch changes the interface, not the answer: that stays in the language of the question. The
choice is remembered; the first visit follows the browser. The articles are the university's English
translation, and the page says so. Parts in another language than the page have their own `lang`, for
screen readers and hyphenation.

## Accessibility

- Everything works with the keyboard. Enter asks, Shift+Enter starts a new line. The focus ring is
  2px `--accent` with a gap, so that it also shows around the button.
- After asking, focus moves to the result. A status line for screen readers announces the outcome.
- Text contrast is at least 4.5:1, and 3:1 for the border of the field. Colour is never the only
  sign: links are underlined.
- Usable from 320px, so also at 360px and at 400% zoom.

## Development without the model

`npm run dev:mock` serves made-up answers, so no quota is used. A question that contains `refused`,
`unavailable`, `limited` or `broken` shows that state, and `slow` waits 15 seconds; stop the server
for the network error. Tests use the same made-up answers. They are not quotations from the
regulations, which do not belong in the repository.
