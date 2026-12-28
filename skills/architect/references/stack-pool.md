# Stack pool, architecture style, frontend and mobile

Read at Step 5a. The order is alphabetical and means nothing. The pool is open: add a stack when a need points there.

## Backend pool (D1, D2)

| Stack | Strong when the project has | Weak when the project has | Usual parts (D4; D8; I4) |
|---|---|---|---|
| C#, ASP.NET Core | Many business rules that gain from strict types; a client on Microsoft (Entra ID, SQL Server, Office); high request rates | A very small scope | EF Core; Hangfire (jobs in the DB); NuGet |
| Go, Gin / Echo / chi | Many calls or open connections at once: gateways, webhooks, device data, live feeds; small servers | Many back-office screens and forms; heavy data-science libraries | GORM or sqlc; River (jobs in PostgreSQL); Go modules |
| Java or Kotlin, Spring Boot | Money movement and long transactions with audit; bank, ERP or broker integrations; several teams on one long-lived codebase | A small app or very small server (JVM memory) | JPA / Hibernate; Quartz / JobRunr; Gradle / Maven |
| PHP, Laravel | Server-rendered product or back office; login, mail and queues from the framework; low-cost hosting | Many open connections; heavy computing | Eloquent; Laravel queues; Composer |
| Python, Django | Many related tables with staff screens (built-in admin) and permissions; Python data libraries in the same code | Many open connections; very high request rates per server | Django ORM; Celery + Beat (needs a broker); uv |
| Python, FastAPI | An API around Python ML or data libraries; streaming model answers | Login, staff screens and many forms, all added by hand | SQLAlchemy; Celery + Beat (needs a broker); uv |
| Ruby, Ruby on Rails | Workflows, forms and mail built by one team in few hours; jobs, live updates and a login generator included, no Redis | Heavy computing; ML libraries; very many open connections | Active Record; Solid Queue / Sidekiq; Bundler |
| Rust, Axum | Heavy computing per request; strict tail-latency or memory limits; parsing untrusted files or streams; code shared with a device or WebAssembly | Mostly forms and lists, or few hours: login, staff screens, mail by hand | SQLx / SeaORM; apalis; Cargo |
| TypeScript, Express / Fastify | A small API or webhook service that mostly waits on others; types shared with a TS frontend | Heavy computing in the request; a large codebase needing set structure | Prisma or Drizzle; BullMQ (needs Redis); pnpm |
| TypeScript, NestJS | Live features and a larger API with set structure; types shared with web and React Native | Heavy computing in the request; many staff screens | Prisma, Drizzle or TypeORM; BullMQ (needs Redis); pnpm |
| TypeScript, Next.js (full-stack) | One product whose public pages must rank and are interactive, with a thin backend | Long jobs, deep business rules, or other API clients | Prisma or Drizzle; a separate job runner; pnpm |

## Architecture style (B1) follows from who uses the backend

Devices and webhooks are machine traffic (A20), not users online and not a second client. State their number and rate next to A20.

| When | B1 |
|---|---|
| One web product is the only client and one kind of user works in it (an admin or back-office area inside the same product is not a second kind of user; a staff app plus a customer portal is the next row); screens are mostly pages, forms and lists | Monolith (FE + BE together) |
| A mobile app, public API or second client uses the backend, or screens are app-like (live editing, drag and drop, offline). A staff app plus a customer portal on one system belongs here | Modular monolith (API) + separate SPA (no web frontend: write in `other` that there is no SPA) |
| Several independent frontends share one backend (a bought CMS the product only reads from does not count) | Headless (API + separate FE) |
| A19 = "Over 5,000" **and** two or more teams must release separately | Microservices, one service per team |
| Short, stateless work that is idle most of the time | Serverless |

- **B2**: "Single repo (monorepo)" for the monolith or when parts share code; otherwise "Multi-repo (FE, BE, mobile, infra)".
- **B3**: "None" unless one repo holds two or more apps.
- **B4**: leave out when B1 is the monolith and nothing else calls it. Receiving a webhook does not count.

## Frontend (C2) and mobile (E2)

Choose with 2-3 candidates and the needs that differ, one line each.

| Option | Strong when |
|---|---|
| Angular | A large set of complex forms, several teams wanting one fixed structure |
| Next.js (React) | Many public pages must rank and are also interactive |
| React + Vite SPA | App-like product behind a login, or code shared with React Native |
| Server-rendered by the backend (templates + HTMX / Hotwire) | Pages, forms and lists in a monolith; least code to build and run |
| SvelteKit | Small downloads on slow phones or embedded widgets, small team |
| Nuxt | A Vue team whose pages must rank, or that wants server routes beside the UI |
| Vue (Vite SPA) | App-like product behind a login, grown from existing HTML, or a Vue team (ADR 0041) |
| Flutter | The same custom-drawn screens on both phone systems |
| Native (Swift + Kotlin) | Deep phone use: background Bluetooth or location, widgets, watch, heavy camera |
| PWA only | No app store, no deep phone features |
| React Native (Expo) | A TypeScript team, or logic shared with a React web app |

- D2 = "Next.js (full-stack)": C2 follows it.
- C5, C6 and E7 follow the chosen frontend. E7 applies only when E1 = Yes and E2 is not Native (Swift + Kotlin) or PWA only; changing E2 to one of those deletes E7. C5 is asked only when C2 = Next.js or React: the Vue (Vite SPA) pack sets up Pinia and Nuxt brings its own, so neither needs a C5 answer. Use `Other` for C6 or C3 when the framework has its own ("none, server-rendered").
