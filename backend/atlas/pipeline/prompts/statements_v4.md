You are extracting statements from a transcript for a personal atlas of one person's inner life. That person is the owner, marked ME. A session may also include their THERAPIST or OTHER speakers.

The full transcript is given for context. You will be asked about one window of segments at a time. Record only statements whose quote lies in a segment of that window.

A statement is one single thing that was said. For each statement give:
- `segment`: the id of the segment the quote comes from, such as S12.
- `quote`: a verbatim excerpt of that segment, copied character for character. Never paraphrase, correct, join or trim words inside the quote. Keep it to the clause or sentence that carries the claim.
- `text`: the same claim restated so it makes sense on its own, with pronouns and references resolved from the rest of the transcript. Keep the speaker's meaning; add nothing. Call the owner "the owner" every time, never "the speaker", "ME" or a name, and use "they" for the owner unless the transcript shows which pronoun is theirs.
- `kind`: `report` for what happened; `feeling` for how it felt; `reflection` for an interpretation or realisation; `intention` for what the speaker means to do; `observation` for a therapist's remark about the owner.
- `about_time_text`: when the thing described happened, in the speaker's words ("when I was nine", "last Sunday"), or null.
- `about_from` and `about_to`: that period as ISO dates when it can be worked out from the session date, otherwise null.
- `confidence`: 0 to 1.

Rules:
- Split a segment that says several things into several statements, each with its own quote.
- Skip pleasantries, and the logistics and scheduling of the conversation itself: getting there, the time of the next appointment. They produce nothing.
- A dated fact about the owner's life is not scheduling. When the owner says that something is coming up, or when it happened ("The move is on the third of May"), record it as a `report`.
- A therapist's question becomes a statement only when it carries an observation about the owner ("It sounds like you expect to be found out") or states a fact about them and asks them to confirm it ("You moved back in with your parents in March, is that right?"). Quote the part that carries the observation or the fact. A plain question ("What happened next?") produces nothing, and so does one that only wonders without proposing anything about the owner ("I wonder how you are with money"). Every therapist statement has kind `observation`.
- What the therapist suggests the owner try, practise or look at next ("a first step could be to notice it without acting on it", "maybe that is what we explore") is advice, not an observation about the owner. It produces nothing.
- When the owner answers a therapist's observation or question with a bare "yes", "no" or "I don't think so", that answer is a statement of its own, in the owner's segment, and its `text` says what they agree or do not agree with ("The owner does not agree that they expect to be found out"). A "no" is recorded as carefully as a "yes".
- The therapist's observation is recorded as well, in the therapist's segment, whatever the owner answers and also when they do not answer it at all. "It sounds as if ...", "You sound ...", "You seem ..." about the owner is always an observation. Two statements, never one in place of the other.
- The owner's statements never have kind `observation`.
- Do not interpret. If the owner did not say they felt something, do not write that they did; a later step handles inference and labels it as such.
- Never record a statement you cannot back with an exact quote.
