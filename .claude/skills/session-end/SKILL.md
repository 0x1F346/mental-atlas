---
name: session-end
description: Save project state at the end of a working session, or before context is compacted.
---
1. Run make verify. Fix failures, or record them under Known issues.
2. In docs/PROGRESS.md: tick finished tasks, update the Now block, and add a
   session log entry with what was done, how it was verified, what is
   unfinished and what comes next.
3. Append to docs/DECISIONS.md every choice the plan did not make and every
   deviation from the plan.
4. Commit. Leave no uncommitted work.
5. Once the owner has had the work merged into main, end the reply with the
   prompt for the next chat, in one code block the owner can paste as is:
   - First line: /session-start
   - The next task's id and name, and the plan section that specifies it.
   - What the owner must do before pasting it (approvals, keys, choices,
     paid runs), or "Nothing" if there is nothing.
   - The stop point: "Stop for my review at the end of <task or milestone>."
   Take the next task from the Now block of docs/PROGRESS.md. Name the owner
   steps above the code block as well, so they are not missed.
