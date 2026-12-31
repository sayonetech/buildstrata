# Gray areas to look for

Read at step 2 of `SKILL.md`, which says when to skip an area. Raise one only where a builder would have to guess.

| Area | The question it raises | Example | The answer usually goes in |
|---|---|---|---|
| Who may do what | Which role may see, change or delete each thing, and what happens when someone else tries? | Can an admin cancel for a member? | `Roles`, an `If ... then the system shall refuse` criterion |
| Time | Which clock and time zone decide, and where is the boundary (exactly 2 hours: late or not)? | Is a cancellation at 2:00:00 before the class late? | a criterion |
| Money | Does anything charge, refund, credit or move money, and what happens to it here? | Does the payments job refund a late cancellation? | a criterion; `Compliance` if records are kept |
| Errors | What does the person see when it fails, and can they retry? | The cancel request times out. | `States`, `Copy`, an `If` criterion |
| Limits | How many, how big, how long; what happens past the limit? | 500 bookings; a 40-day export range. | `States` (many), a criterion |
| Twice or at once | What if it happens twice, or two people do it at the same time? | A double-click on Cancel; two admins edit one record. | a criterion |
| Data lifecycle | What is kept, for how long, who can export or delete it, and what is personal data? | A member leaves the gym: their bookings? | `Compliance`, a criterion, or `Later` |
| Other systems | Which jobs, emails, webhooks, reports or caches does the change touch or rely on? | The weekly email still lists a cancelled class. | a criterion |
| UI states | Empty, loading, error, many, and a page left open while the data changes. | The class starts while the page is open. | `States`, `Copy` |
| AI | What if the model is wrong, slow or down; what is the fallback; how is it measured? | The summary is empty. | `Eval plan`, a criterion |

## Writing the question

- One point per question. Name the case, not the area: "If a member presses Cancel twice, what should happen?", not
  "Any concurrency concerns?".
- For a design choice, give one line on why your recommendation wins, then the real alternatives. A fact the person
  knows gets plain options and no recommendation.
- If the answer would change brainstorming's Design, say so in the question.
