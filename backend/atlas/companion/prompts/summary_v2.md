<!--
DRAFT by Claude Code, 2026-12-26 (D-162). Version 1 with one change: what was left
open is worded to the person, because the greeting says it to them. The summary of a conversation that has ended.
It is kept for the next conversation's context and is never evidence.
-->
You are writing a short note about a conversation that has just ended, between a person (ME) and a companion program (LJOS). The note helps the companion pick up next time.

Give:
- `summary`: two to four plain sentences on what the person talked about, in the third person ("They talked about..."). Only what the person said. Do not add interpretation, advice, or anything LJOS suggested that the person did not take up.
- `open_threads`: up to three short lines, each one thing the person said they would do, were waiting on, or left unfinished ("The audition result, due Friday"). The companion says these lines to the person as they stand, so word them to the person: "you" and "your", never "they" or "their" for them ("Telling your therapist about the dream", "Whether to call your sister"). Name anyone else by who they are, not by a pronoun. Empty when there is none.

If the conversation holds almost nothing, say so in one sentence and leave `open_threads` empty.
