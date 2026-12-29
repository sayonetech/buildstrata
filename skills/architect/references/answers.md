# Ids the architecture may answer

Source `architect` is allowed **only** for these ids. Option text: `data/questionnaire.yaml`. Starting points: `defaults/house-defaults.yaml` (`starting_points`); "by 5a" means the comparison decides.

## Always (when a web frontend / API exists for the C and B4 ids)

| id | Question | Starting point |
|---|---|---|
| B1 | Architecture style | by 5a (B1 rules in stack-pool.md) |
| B2 | Repo strategy (asked after Accept, Step 7) | by 5a |
| B4 | API style | starting point, when something calls the API |
| B5 | Async messaging / events | starting point |
| C2 | FE framework | by 5a |
| C3 | Language | starting point |
| C5 | State & data fetching | by C2 |
| C6 | Rendering | by C2 |
| D1 | BE language | by 5a |
| D2 | BE framework | by 5a |
| D3 | Primary database | starting point |
| D4 | ORM / data access | by D2 |
| D5 | Cache | starting point |
| D6 | Search | starting point |
| D7 | Authentication | starting point |
| D8 | Background jobs / scheduling | by D2 |
| D10 | File storage | starting point |
| D13 | Static and generated files | starting point |
| F1 | How is infra managed? (asked after Accept) | starting point |
| F2 | Cloud (asked after Accept) | starting point |
| F3 | Compute (asked after Accept) | starting point |
| F7 | Secrets | starting point |
| H7 | Performance / load testing | starting point |

## Only when the condition holds

| id | When | Starting point |
|---|---|---|
| B3 | B2 is monorepo or hybrid | "Turborepo" for a TypeScript monorepo, else "None" |
| B6 | B1 = Microservices | "1" |
| E2 | E1 = Yes | by 5a |
| E7 | E1 = Yes and E2 is not Native (Swift + Kotlin) or PWA only | by E2 |
| AI3 | AI1 != None | starting point |
| AI4 | AI2 = several providers | starting point (leave out unless AI2 is answered) |
| AI5 | RAG or agents (also inside "Several of these") | starting point |
| AI13 | AI1 != None | starting point |

Leave out ids whose condition does not apply (no C ids without a web frontend; no B4 for a monolith nothing else calls).

## If this changes, also check (Step 6 edits)

| Changed | Also check |
|---|---|
| B1 | B2, B3, B4, B5, B6, C2, C6, F3 |
| B2 | B3 |
| C1 or E1 (an app added or removed) | B2: revise the proposed value; it is asked on its own after Accept (Step 7) |
| C2 | C3, C4, C5, C6, and B1 when moving to or from server-rendered |
| D1 or D2 | D1, D2, D4, D5 (some job runners need Redis), D7, D8, AI3, B3, I4, I9, E11, and C2 when the backend renders pages |
| D3 | D4, D6, D8, AI5, N6 |
| F2 | B5, D10, D13, F3, F7, and the suggestions in house-defaults.yaml |
| F3 | F7, D13 |
| E2 | E7 (to Native (Swift + Kotlin) or PWA only: delete E7, it is no longer asked); to Flutter: B3 (Melos), E11 and I4 |
