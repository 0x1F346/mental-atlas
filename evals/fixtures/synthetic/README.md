# Synthetic fixtures

Every person, event and sentence here is invented. No real recording or transcript is ever placed in this directory.

Each fixture is a pair of files:

- `<name>.transcript.json`: the source. `turns` are `[speaker, text]` pairs with speaker `self` or `therapist`; a journal has `paragraphs` instead.
- `<name>.expected.json`: what extraction should produce.
  - `statements`: `segment` is the index of the turn or paragraph, `quote` is a verbatim excerpt of it.
  - `concepts`: `match` lists lower-case fragments; a stored concept matches when its name or an alias contains any of them and none of the fragments in `not`, if it has one. `status` and `home` are the expected computed values. `evidence` refers to statement keys.
    `heard_as` (optional) gives, for each piece of evidence, the type and name a window would give it on its own. The replay sends those, and the grouping step must bring them together.
  - `relationships`: `from` and `to` are concept keys; `me` is the owner's own Person node.
  - `silent_segments`: small talk and scheduling, which should produce nothing.
  - `forbidden`: concepts that must not appear, such as a diagnosis nobody stated. Each is counted against "Runes that should not be".

`session_three` is as long as a real session (122 turns, seven windows). The others fit in one window each, so only it shows whether one thing said in several places becomes one rune (D-184).

The hard cases the plan asks for, and where they are:

| Hard case | Fixture | Concept key |
| --- | --- | --- |
| Therapist observation the owner never echoes (`observed`) | session_one | `found_out` |
| Feeling implied but never named (`hypothesis`) | session_one | `shame` |
| Belief stated in one place and contradicted in another | session_one | `not_good_enough` |
| Diagnosis stated by the therapist (allowed) | session_one | `gad` |
| Description that might tempt a diagnosis (must not produce one) | session_one | `forbidden` |
| One person referred to by two names | session_two | `mum` |
| One habit told five ways, and two fears each told five ways: one rune each | session_three | `joking`, `letdown`, `illness` |
| Three positions on an open question: evidence for the question, never beliefs | session_three | `move`, `forbidden` |
| A thing done once that the speaker calls a fork in their life | session_three | `cello` |
| A wish in one life area that comes from another | session_three | `alone_need`, `nights` |
| Upcoming event and formative past event | session_one | `offsite`, `dinner` |
| A need and the trait that says the same: one rune | session_four | `quiet`, `forbidden` |
| A fact told in passing: no rune | session_four | `forbidden` |
| A therapist's suggestion of what to try: nothing | session_four | `forbidden` |
| What the therapist puts to the owner, with grounds, and the owner says no: kept as the therapist's observation, with both sides | session_four | `manage` |
| A bare question the owner says no to: nothing | session_four | `forbidden` |
| A belief only the therapist put into words: not named with "I" | session_four | `earn`, `forbidden` |
| A feeling told of as past: named with its time (read by eye with `NAMES=1`) | session_four | `bus` |
| Where a feeling came from, and what led to a situation (vocabulary version 10) | session_four | `lifts`, `rundown` |
| One plan after another is no conflict | session_four | `boat`, `workshop` |
| Small talk and scheduling produce nothing | all | `silent_segments` |

`audio/two_voice_session.m4a` is an invented dialogue read by two text-to-speech voices, used by the browser test.

`archives/` holds invented samples of the formats the importers read (M16-T1): `text/` is a folder of written entries, with the date in a file's name or in its front matter and one file with no date; `claude/conversations.json` follows the layout of a claude.ai data export. Recordings for the audio importer are made by the tests.

An expected concept may carry `or_part_of` with the key of another: the two may be stored as
one rune, as when a therapist's observation stands behind what the person said themselves
(D-197). Then it is not counted as two things in one rune, and takes that rune's status.
