# 0037: B12 covers mobile languages and breaks ties between mobile choices

- Status: Accepted
- Date: 2026-12-28
- Issue: [#105](https://github.com/sayonetech/buildstrata/issues/105) (item 13), [#108](https://github.com/sayonetech/buildstrata/issues/108)

## Context

B12 ("Which languages has the team shipped with?") is one of the things compared when Claude proposes an architecture,
and the tie-breaker between backend stacks. It has no Dart or Swift option, and the mobile choice (Flutter, React
Native / Expo, native) does not use it, so a team that has shipped Flutter apps gets no credit for it.

## Decision

- B12 gains "Dart" and "Swift". Kotlin is already an option.
- Its answer also breaks ties between the mobile choices: Dart for Flutter, TypeScript for React Native / Expo, Swift
  and Kotlin for native.
- It stays one of the things compared and never a filter (its `drives` text).

The maintainer decided this on 2026-12-28.

## Consequences

- The `architect` skill's comparison table gains the mobile tie-break.
- B12 has 12 options. It is a multi-select shown as a list, so the four-option limit of a single question does not
  apply.
