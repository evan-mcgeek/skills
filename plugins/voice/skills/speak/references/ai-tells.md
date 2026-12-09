# AI tells

Patterns that make text read as machine-written, condensed from Wikipedia's [Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing).
VOICE.md wins: if the user's own samples show a pattern, keep it.
One instance rarely gives text away, clusters do.
Fix the cause, usually generic content, not just the word, and don't trade one tell for another.

## Content

- **Puffed-up significance.** "serves as a testament", "plays a pivotal/crucial/key role", "marks a shift", "underscores the importance", "reflects broader trends", "evolving landscape", "setting the stage for". State the concrete fact instead.
- **Generic over specific.** Models drift to the safe, broadly agreeable version and drop the odd, checkable details. Keep the IDs, numbers, names and the weird specifics.
- **Trailing -ing clauses** that bolt meaning onto a sentence: "..., highlighting the need for X", "..., ensuring a smooth rollout", "..., reflecting our commitment to Y". Cut them or make them a real sentence.
- **Vague links** in place of the actual relationship: "in connection with", "associated with", "related to". Say what X does to Y.
- **Unnamed authority**: "experts say", "some argue", "industry reports", "several sources". Name the source or drop the claim.
- **Challenge-then-optimism formula**: "Despite these challenges, ...", "Moving forward, ...", "the future looks". Say what's blocked and what's next, plainly.
- **Hedging gap-fillers**: "while details are limited", "based on available information", "not widely documented", "it's important to note", "should be treated as X rather than Y", "does not by itself establish". If something is unknown, say so once.

## Vocabulary

- **Overused words**, the strongest signal when several show up together: additionally (opening a sentence), align with, boasts, bolster, crucial, deep dive, delve, emphasize, enduring, enhance, foster, garner, highlight (verb), interplay, intricate, key (adjective), landscape (abstract), leverage, meticulous, multifaceted, pivotal, robust, seamless, showcase, streamline, tapestry, testament, underscore, valuable, vibrant.
- **Promo words**: nestled, in the heart of, groundbreaking, renowned, rich, profound, commitment to, diverse array, exemplifies.
- **Inflated verbs** over is/has: "serves as", "stands as", "functions as", "represents", "features", "boasts", "offers". Plain is better: is, has, wrote not authored, used not utilized, tried not attempted, moved not relocated.

## Sentence patterns

- **Negative parallelisms** that correct a view nobody held: "not only X but also Y", "it's not X, it's Y", "doesn't just X, it Y", "no X, no Y, just Z", "X rather than Y".
- **Rule of three**: triplets of adjectives or phrases to sound thorough. List as many items as actually exist.
- **Elegant variation**: cycling synonyms for the same thing ("the service", "the platform", "the solution"). Repeat the noun.
- **Restating the point**: "In summary", "Overall", "In conclusion", or a last line that repeats the first.
- **Uniform rhythm**: every sentence the same medium length, or every one short and punchy. Match the user's own variation.

## Formatting

- **Em dashes**, especially spaced ones, unless VOICE.md shows real use. Rewrite the sentence rather than swapping each one for a comma or period: a pile of extra commas and full stops is a tell too.
- **Curly quotes and apostrophes** (“ ” ’). Use straight ones.
- **Headings**: Title Case, headers in a short message, emoji at the start of headings or bullets.
- **Bold**: sprinkled through prose, or "**Label:** text" bullet lists.
- **Wrong markup** for the channel: Markdown asterisks, `#` headers, `---` dividers or `[text](url)` where it doesn't render. Use the channel's own format.
- **Leftovers**: `utm_source=` or `referrer=` on links, placeholders like `[Your Name]`, `2026-XX-XX`, `example.com`.

## Chatbot residue

- **Assistant talk**: "Certainly!", "Great question", "You're absolutely right", "I hope this helps", "Let me know if you'd like...", "Would you like me to...", "Here's a breakdown".
- **Customer-service register**: "I apologize for any inconvenience this may have caused", "please don't hesitate to", "I have carefully reviewed".
- **AI disclaimers**: knowledge cutoffs, "as an AI", refusals followed by a substitute answer.
- **Procedural self-assurance** in commit messages, PR descriptions and change notes: "ensured", "preserved", "retained", "while maintaining", "improved clarity and flow", "streamlined". Say what changed, not what didn't break.

## Not tells on their own

Correct grammar, a formal register, a single transition word, or casual and formal mixed together.
Don't rough these up to look human.
The real giveaway is a sudden shift from how the user normally writes, which is what VOICE.md guards against.
