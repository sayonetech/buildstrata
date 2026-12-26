# 0016. `.env.example`: the starter's variables, then the ones the answers imply

Status: Proposed

Date: 2026-12-26

## Context

Issue #55 (D17, "Typed config checked at startup, .env.example kept current"): no `.env.example` was generated. The first version of #69 listed only what each stack pack's starter reads (`PORT`, Rails' and Django's own), which says nothing about the database, queue, auth or other services the team picked. Research: [docs/research/2026-12-26-env-example.md](../research/2026-12-26-env-example.md).

## Decision

1. **Two parts in one file.** Each pack's `files/.env.example` (rendered only when D17 is "Typed config…") lists what the starter reads. Under it, generate.py adds a block, "From your answers", with the variables the answers imply. The block's header says the starter does not read them yet: they fix the names before the code that needs them is written.
2. **One data file decides**: `data/env-vars.yaml`, a list of groups, each with a `when` condition (the conditions.py grammar, over the answers and `pack.id`), a side and the lines. `skills/bootstrap/scripts/env_example.py` applies it. Server-side groups go to backend parts. Browser-side groups go to parts whose pack builds a browser bundle, with that bundler's prefix (`NEXT_PUBLIC_`, `VITE_`), and only for values that are public by design (publishable keys, DSNs, ids).
3. **Names**: the one the SDK or framework reads where there is one, else the provider's docs name, else ours, and the generated comment says "our proposal" for ours. Spring Boot gets `SPRING_DATASOURCE_*` (it reads no `DATABASE_URL`). Cloud credentials (AWS, Google, Azure) are one group each, written once however many services use them.
4. **Values**: local services get their usual local port, with the project slug as database, user and password; hosted services, keys and secrets are empty. A local stand-in's endpoint (LocalStack, Firebase emulators, Mailpit) appears only when F12 picks it.
5. **Also**: app basics (`APP_ENV`, `LOG_LEVEL`, `LOG_FORMAT` with F13's structured logs), `CORS_ORIGINS` for an API with a web app (C1), and the API's URL for the web app.
6. A name is written once: one the starter already writes (Rails' production `DATABASE_URL`) is not repeated.

## Options considered

- **Only what the starter reads**: accurate, but too thin to be useful (review of #69).
- **A typed config module per stack that reads every variable at startup**: what D17 promises in full, but code in nine stacks for services none of them use yet. It stays the README's D17 TODO.

## Consequences

- Names marked "our proposal" (Kafka, RabbitMQ, OpenSearch, Qdrant, Pinecone, Weaviate, Chroma, Cognito ids, Keycloak, Razorpay, Cashfree, PayU, Postmark, OneSignal, GA4, Mixpanel, Amplitude, Unleash, SMTP) may differ from what a team already uses; they change in one place.
- The block says the code does not read the names yet. When a team adds the code, the README's D17 TODO (a startup check and a CI check that the file is complete) still applies.
- Local endpoints assume the developer runs the stand-in on its usual port; Compose for F11 and F12 is still to come (#55).
