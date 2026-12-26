# Which official skills and plugins should `buildstrata:install` add per language, and which question options should be hidden after which answers?
Date: 2026-12-26   Needs: official only (published by the team or company that owns the language or framework, or by Anthropic for its own plugins); installed only when the matching answer is chosen; unattended install at user level through the existing `plugin`, `skills` (repo + 40-char commit) or `mcp` kinds in `defaults/plugins.yaml`; say what each item needs on the machine and what it downloads or calls at runtime; no favoured stack. Questions must offer only options that fit earlier answers (issue #11).

One researcher, read-only. Every fact below was read today from the upstream repository through `gh api` (public metadata and file contents), the owner's docs, or the npm / PyPI registries. Nothing was installed. Tags: [D] owner's doc, [S] read in the repo, [I] inferred, [U] not verified. "Last commit" is the newest commit on the default branch, and where it differs, the newest commit touching the plugin's own folder.

## Options

### Part 1. Items the issue proposes, as verified today

| Install when | Item and exact install path | Publisher (official?) | Licence | Last commit | Needs on the machine | Downloads or calls at runtime |
|---|---|---|---|---|---|---|
| `D1 = C#` | Marketplace `dotnet-agent-skills` from `dotnet/skills`; plugins `dotnet`, `dotnet-aspnetcore`, `dotnet-test`; `dotnet-data` when `D4 = EF Core`. Head `33c0c744b09ba5c8c0f73b0ec12cbedbc8806412` | .NET team at Microsoft (marketplace owner ".NET Team at Microsoft"). Official | MIT | 2026-12-18 | .NET 10 SDK on `PATH` (plugin README; `global.json` asks for 10.0.100, roll forward) | `dotnet` plugin's LSP runs `dotnet dnx roslyn-language-server --yes --prerelease`: fetches a **prerelease** Roslyn language server from NuGet on first use. `dotnet-test` also adds 10 subagents |
| `D2 = Spring Boot` | `claude plugin marketplace add https://cdn.spring.io/spring-tools/release/claude-plugins/marketplace.json`, then `spring-tools@spring-tools-marketplace`. The CDN marketplace is a `git-subdir` source: `spring-projects/spring-tools`, path `agent-plugins/spring-tools`, ref `v2.5.0` = commit `227fa53c508549e19a2f3a27b5241f5195fd8af9` | Spring team (spring-projects, Broadcom). Official | EPL-1.0 | Tag v2.5.0: 2026-12-08; plugin folder on `main`: 2026-12-23 | Java 25+ (even if the project targets 21) and Node.js 22+ on `PATH` | SessionStart hook downloads a ~100 MB language-server JAR from `cdn.spring.io` (SHA-256 checked) into `~/.spring-tools/data`; first start can exceed the MCP start-up timeout. PostToolUse hooks refresh the index after edits and after `git`/`rm`/`mv`/`sed`/`unzip` etc. Four MCP tools call the network (`getReleases`, Maven Central versions). The project-creation skill downloads from Spring Initializr. Adds 10 skills, 1 reviewer agent |
| `D1 = Kotlin` or `E2 = Native` | Marketplace `Kotlin` from `Kotlin/kotlin-agent-skills`; plugin `kotlin-agent-skills` (v1.1.0). Head `698af2dc51df8052a29284f14e6494805c23989d` | JetBrains (Kotlin team). Official | Apache-2.0 | 2026-12-08 | None to install | **Adds a hosted MCP server**, `https://mcp.kotlinlang.org/mcp` (HTTP), which the issue did not list. 11 skills: 1 backend (JPA entity mapping), the rest Gradle/toolchain/KMP/iOS-interop migrations |
| `D2 = Laravel` | Not a machine install: `composer require laravel/boost --dev`, then `php artisan boost:install` in the project | Laravel. Official | MIT | 2026-12-25 (release v2.11.2, 2026-12-18) | PHP 8.2+, Laravel 12.41+ or 13 (composer.json) | MCP server `php artisan boost:mcp` written to `.mcp.json`; "Search Docs" calls the **Laravel-hosted documentation API**. `boost:install` writes into `CLAUDE.md`/`AGENTS.md` (only inside its own `<laravel-boost-guidelines>` block) and asks which agents to set up |
| `D2 = FastAPI` (item 81) | Skill ships inside the `fastapi` package (`fastapi/.agents/skills/fastapi`); installed per project by `uvx library-skills --claude --yes` after dependencies are installed | FastAPI (skill). Installer `tiangolo/library-skills` is on the FastAPI author's **personal** account | fastapi MIT; library-skills MIT (PyPI 0.0.23) | Skill folder 2026-12-17 (`7fbe3b6092436b61ea4bac2d3e5dd7948d27b35c`); fastapi 0.168.5 released 2026-12-25; library-skills head `46a1211e383d404e6732089302477ac2863e187b` (2026-12-24) | `uv` | `uvx` fetches library-skills from PyPI (unpinned unless written `library-skills@0.0.23`). Creates relative symlinks from `.claude/skills` into the project's installed packages |
| `D1 = TypeScript` or `C3 = TypeScript` | Marketplace `typescript-skills` from `microsoft/typescript-skills`; plugin `typescript` (v0.2.0). Head `35428d815ecb88e60da545d15167c03a9a84d2fd` | TypeScript team, Microsoft. Official | MIT | Repo 2026-12-16; plugin folder 2026-12-08 | None | None (6 skills: project setup, strict, update 4→7, build references, publish types, report issue) |
| `C2 = Next.js` or `D2 = Next.js` | Marketplace `nextjs` from `vercel/next.js` (marketplace at repo root, plugin source `./skills`); plugin `nextjs` (v0.1.0). Head `bc742d672dece384d5b9dbbc00121f3c2b7b26e9` | Vercel / Next.js team. Official | MIT | `skills/` 2026-12-25 | None to install. `next-dev-loop` needs Next.js 16.3+ with Turbopack and `agent-browser` ≥ 0.31.1 (`npm i -g agent-browser`, Apache-2.0, Vercel) | Adding the marketplace means Claude Code fetches the **whole `vercel/next.js` repository** (GitHub reports ~2.6 GB) to read 7 skills. `next-dev-loop` drives Chrome through `agent-browser` and reads `/_next/mcp` from the running dev server |
| `C2 = Angular` | Pinned `skills` install: repo `angular/skills`, ref `d7fa647197e2f4dc35cb66db4d1b0c2d86be13a5`, paths `angular-developer`, `angular-new-app` (no marketplace) | Angular team, Google. Official. The repo is a generated mirror of `angular/angular` `skills/dev-skills` (BUILD_INFO names source commit `70ea353a47673476d46724308220a7db1747e77d`) | **No repository LICENSE file**; each SKILL.md declares `license: MIT`, "Copyright 2026 Google LLC". `angular/angular` itself is MIT | 2026-12-24 (source folder in angular/angular 2026-12-23) | None | None |
| `C2 = SvelteKit` | Marketplace `svelte` from `sveltejs/ai-tools`; plugin `svelte` (v1.0.11). Head `32e081d9b0e5f444bbdfda1cdad6a67a57275692` | Svelte team. Official | MIT | Repo 2026-12-14; plugin folder 2026-10-19 | Node (npx). **Also declares an LSP**, `svelteserver --stdio`, which needs `svelte-language-server` installed globally (npm, MIT, "The Svelte Community") — not listed in the issue | MCP `npx -y @sveltejs/mcp` (unpinned, latest 0.1.31) fetches docs from svelte.dev; `playground-link` builds svelte.dev URLs. Adds 2 skills and 1 agent |
| `C2 = Vue / Nuxt` | MCP server `https://nuxt.com/mcp` (`claude mcp add --transport http nuxt https://nuxt.com/mcp`) | Nuxt team. Official | Hosted service | n/a | None; no sign-in for tools (sign-in with GitHub only for webhook events) | Every call goes to nuxt.com. `create-reproduction` makes play.nuxt.com links. Nuxt only, not plain Vue |
| `E2 = Native`, unless `E3 = iOS only` | Marketplace `android-skills` from `android/skills`; plugin `android-skills` (v1.0.29). Head `c3391a1fd07434c7d4e4b34838cbca26e5f569d0` | Google / Android. Official | Apache-2.0 | 2026-12-24 | None | None from the plugin. **46 skills**, many outside a typical app (XR, TV, Wear, Cars, LiteRT). The optional Android CLI collects usage data unless `--no-metrics` (or `~/.androidrc`) |
| `E2 = Native`, unless `E3 = Android only` | `xcode@claude-plugins-official`; entry source is `{"source":"command","command":"xcrun agent plugin path --plugin-format claude","mode":"link"}` | Apple Inc. (author in the official marketplace). Official | Part of Xcode | n/a | A Mac with an Xcode that has `xcrun agent plugin path` (Xcode 27 per secondary sources only) | Plugin is linked from the local Xcode, not downloaded |

**Anthropic code-intelligence plugins** (all in `claude-plugins-official`, author Anthropic, Apache-2.0 LICENSE in each folder, head `c9308d8f85c0dd11919e9c9620743e5246980241`; `gopls-lsp` folder last changed 2026-11-06). Each only declares an `lspServers` command; the binary must be on `PATH`.

| Install when | Plugin | Command it runs | Language server, its publisher, licence | Install command from the plugin README |
|---|---|---|---|---|
| `D1 = Go` | `gopls-lsp` | `gopls` | Go team, BSD-3-Clause | `go install golang.org/x/tools/gopls@latest` |
| `D1 = Rust` | `rust-analyzer-lsp` | `rust-analyzer` | Rust project | `rustup component add rust-analyzer` |
| `D1 = Python` | `pyright-lsp` | `pyright-langserver --stdio` | Microsoft, MIT (npm 1.1.414) | `npm i -g pyright` or `pipx install pyright` |
| `D1 = TypeScript` or `C3 = TypeScript` | `typescript-lsp` | `typescript-language-server --stdio` | TypeFox and others (community), Apache-2.0 | `npm i -g typescript-language-server typescript` |
| `D1 = Ruby` | `ruby-lsp` | `ruby-lsp` | Shopify | `gem install ruby-lsp` |
| `D1 = PHP` | `php-lsp` | `intelephense --stdio` | One developer; npm licence "SEE LICENSE IN LICENSE.txt" (**proprietary, free tier**, not open source) | `npm i -g intelephense` |
| `D1 = Java` | `jdtls-lsp` | `jdtls` | Eclipse | `brew install jdtls`; manual on most Linux |
| `D1 = Kotlin` or `E2 = Native` | `kotlin-lsp` | `kotlin-lsp --stdio` | JetBrains (`Kotlin/kotlin-lsp`, Apache-2.0) | `brew install JetBrains/utils/kotlin-lsp` |
| `E2 = Native` | `swift-lsp` | `sourcekit-lsp` | Apple / Swift project | Comes with Xcode or Swift |

`csharp-lsp` runs `csharp-ls` (a community server); leaving it out is right because `dotnet` already brings Roslyn's own server.

### Part 1b. Official items for each stack that has a stack pack

| Stack pack | Official skill or plugin today | Source |
|---|---|---|
| FastAPI | The bundled `fastapi` skill (above) | [S] |
| NestJS | `nestjs@nestjs` from `nestjs/agent-skills` (already item 80), MIT, head `5e70f0b0b142d79a3da6004b0e6fd09fb8c260d9`, 2026-12-09 | [S] |
| Next.js | `nextjs@nextjs` (above) | [S] |
| Django | None found. No skill, agent or MCP repo under the `django` organisation; no `skills`/`AGENTS.md` in `django/django` | [S] |
| Rails | None found. The only AI repo under `rails` is `rails/ai-evals` (benchmarks, MIT). `rails/rails` has an `AGENTS.md` for contributors only | [S] |
| Spring Boot | `spring-tools@spring-tools-marketplace` (above) | [S][D] |
| React + Vite | None found. `facebook/react/.claude/skills` (fix, flow, test, verify, flags, feature-flags, extract-errors) are for contributing to React itself, not for apps. Nothing under `vitejs` or `reactjs` | [S] |
| Go | No skill. **Missed by the issue:** the Go team's `gopls` has an experimental built-in MCP server, `gopls mcp` (detached, stdio, gopls v0.20+), with model instructions printable by `gopls mcp -instructions` ([doc](https://github.com/golang/tools/blob/master/gopls/doc/features/mcp.md), BSD-3-Clause, doc last changed 2026-04-27). Same binary as `gopls-lsp` | [S] |
| Rust | None found. `rust-lang/rust` has a contributor `AGENTS.md` only; nothing under `tokio-rs` (Axum) | [S] |

Other stacks in the questionnaire with no official skill found: Express / Fastify, Gin / Echo / chi, Vue itself (`vuejs-ai/skills` is under a separate org, describes itself as community; last commit 2026-10-23), Ruby, PHP, Python languages.

Optional tool-owner items (for a later decision; verified only for owner and licence): `astral@astral-sh` (Astral, Apache-2.0, 2026-12-03), `gradle-skills@gradle-skills` (Gradle Inc., Apache-2.0, 2026-12-14), `prisma/skills` (Prisma, MIT, 2026-12-23, no marketplace; `prisma@claude-plugins-official` is a separate MCP plugin), `hibernate/skills` (Apache-2.0, "EXPERIMENTAL", no marketplace).

### Part 2. Option conditions (which options to hide after which answers)

Option text is quoted from `data/questionnaire.yaml`. "Other" stays everywhere; "None" stays where it exists.

**D2 BE framework, by D1** (the question already says "Always (filtered by D1)", but nothing machine-readable does it):

| D1 | Options that fit | Single option left? |
|---|---|---|
| `C#` | `ASP.NET Core` | Yes: a one-option confirmation screen, where Other stays open |
| `Go` | `Gin / Echo / chi` (Fiber would be Other) | Yes |
| `Java` | `Spring Boot` | Yes |
| `Kotlin` | `Spring Boot` (Ktor would be Other, typed on the confirmation screen; never written ahead of it) | Yes |
| `PHP` | `Laravel` | Yes |
| `Python` | `Django`, `FastAPI` | No |
| `Ruby` | `Ruby on Rails` | Yes |
| `Rust` | `Axum` (Actix would be Other) | Yes |
| `TypeScript (Node)` | `Express / Fastify`, `NestJS`, `Next.js (full-stack)` | No |

Seven of nine languages leave one option, so the single-option case is common, not the edge case. It is still asked: a one-option confirmation screen, when D2 is reached, so a Ktor, Fiber or Actix team can type Other there (updated after review on PR #41; the first version filled it without a screen).

**D4 ORM / data access, by D1, narrowed by D2:**

| D1 | Options that fit | Narrow further by D2 |
|---|---|---|
| `C#` | `EF Core` | — |
| `Go` | `GORM (+ pgx)`, `sqlc` | — |
| `Java`, `Kotlin` | `JPA / Hibernate` | — |
| `PHP` | `Eloquent` | — |
| `Python` | `Django ORM`, `SQLAlchemy` | `Django` → `Django ORM`; `FastAPI` → `SQLAlchemy` |
| `Ruby` | `Active Record` | — |
| `Rust` | `SQLx / SeaORM` | — |
| `TypeScript (Node)` | `Drizzle`, `Prisma`, `TypeORM` | — |

The question text also says "filtered by D3" (database). For `D3 = MongoDB`, `DynamoDB` or `Firestore` most listed ORMs do not fit; see Not verified.

**D8 Background jobs, by D1 (and D2):** language-tagged options follow the language; `Temporal`, `Cloud scheduler + management commands` and `None` stay for every language (Temporal publishes SDKs for Go, Java, Python, TypeScript, .NET, PHP, Ruby and Rust: `temporalio/sdk-*`).

| D1 | Language-tagged option that fits |
|---|---|
| `C#` | `Hangfire (.NET)` |
| `Go` | `River (Go)` |
| `Java`, `Kotlin` | `Quartz / JobRunr (Java)` |
| `PHP` | `Laravel queues` (only with `D2 = Laravel`) |
| `Python` | `Celery + Beat` |
| `Ruby` | `Solid Queue / Sidekiq (Ruby)` |
| `Rust` | `apalis (Rust)` |
| `TypeScript (Node)` | `BullMQ` |

**C3 Language, by C2 (missed by the issue):** `C2 = Angular` → hide `JavaScript` (Angular projects are TypeScript), which leaves one option: fill and skip.

**C4 UI / styling, by C2:** `MUI`, `Ant Design`, `Chakra UI` only when `C2 = Next.js (React)` or `C2 = React + Vite SPA`. `shadcn/ui + Tailwind` is also a React library (ports for Vue and Svelte exist but are separate projects), so it is offered only with React or Next.js too. This was first left open; the group 1 trial (#46) showed the engine *recommending* it for Angular, because it is C4's default (#45). `Tailwind only` and `Custom design system` stay for all.

**E7 Mobile state management, by E2:** `E2 = Flutter` → `Riverpod`, `Bloc / Cubit`, `Provider`, `GetX`. `E2 = React Native (Expo)` → `Zustand / Redux Toolkit (React Native)` only (single option: fill and skip). `E2 = Native (Swift + Kotlin)` and `E2 = PWA only` → no option fits: skip E7 (change its `ask_if`), or add a native option.

**E11 Over-the-air updates, by E2:** `Shorebird (Flutter)` only with Flutter; `Expo Updates (React Native)` only with React Native; `None (store releases only)` always. For `Native` and `PWA only` only `None` is left: fill and skip.

**B3 Monorepo tooling:** `Melos (Flutter)` only when `E2 = Flutter`. `Turborepo` and `pnpm workspaces` need JavaScript workspaces; hiding them when no part is JavaScript/TypeScript is a judgement call [I].

**I4 Package manager, by every language chosen:** `pnpm`/`npm`/`yarn`/`bun` with `D1 = TypeScript (Node)`, `C1 = Yes` or `E2 = React Native`; `uv`/`poetry` with Python; `Go modules` with Go; `Bundler` with Ruby; `Cargo` with Rust; `Gradle / Maven` with Java, Kotlin or Native; `NuGet` with C#; `Composer` with PHP. Two gaps: I4 is `type: single` but a project with a web front end and a non-Node back end needs two; and Flutter (pub) and Swift (SwiftPM) have no option.

**I9 Git pre-commit hooks:** `Husky + lint-staged` needs Node in the repo; `pre-commit (Python)` needs Python on the machine but works for any language; `Lefthook` works for all. Hiding Husky without any JS/TS is the only clear filter [I].

## Findings
- dotnet: marketplace `dotnet-agent-skills`, 16 plugins; `dotnet` LSP via `dotnet dnx roslyn-language-server --prerelease`; needs .NET 10 SDK ([repo](https://github.com/dotnet/skills), [plugins/dotnet/README.md](https://github.com/dotnet/skills/blob/main/plugins/dotnet/README.md), seen 2026-12-26). [S]
- Spring: install commands, Java 25+, Node 22+, JAR download on first run with checksum ([blog](https://spring.io/blog/2026/12/17/spring-tools-for-all-your-agents), [CDN marketplace.json](https://cdn.spring.io/spring-tools/release/claude-plugins/marketplace.json), [plugin README](https://github.com/spring-projects/spring-tools/blob/main/agent-plugins/spring-tools/README.md), seen 2026-12-26). [D][S]
- Kotlin: `.mcp.json` with `https://mcp.kotlinlang.org/mcp`; 11 skills ([repo](https://github.com/Kotlin/kotlin-agent-skills), seen 2026-12-26). [S]
- Laravel Boost: install, hosted docs API, writes `CLAUDE.md` block, `.mcp.json` ([docs](https://laravel.com/docs/boost), [composer.json](https://github.com/laravel/boost/blob/main/composer.json), seen 2026-12-26). [D][S]
- FastAPI: skill at `fastapi/.agents/skills/fastapi`; library-skills `--claude`, `--yes`, `--check`, `--copy` options ([fastapi](https://github.com/fastapi/fastapi/tree/master/fastapi/.agents/skills/fastapi), [library-skills cli.py](https://github.com/tiangolo/library-skills/blob/main/src/library_skills/cli.py), seen 2026-12-26). [S]
- The FastAPI stack pack now exists (`stack-packs/fastapi/`) but does not run library-skills, so item 81's "waits for a stack pack" is out of date (local repo, 2026-12-26). [S]
- TypeScript: marketplace `typescript-skills`, plugin `typescript`, 6 skills ([repo](https://github.com/microsoft/typescript-skills), seen 2026-12-26). [S]
- Next.js: marketplace at the root of `vercel/next.js`, plugin `./skills`; `next-dev-loop` needs `agent-browser` and Next 16.3+ ([skills](https://github.com/vercel/next.js/tree/canary/skills), seen 2026-12-26); repo size from the GitHub API. [S]
- Angular: `angular/skills` mirror with BUILD_INFO, per-skill MIT frontmatter, no LICENSE file ([repo](https://github.com/angular/skills), [docs](https://angular.dev/ai/agent-skills), seen 2026-12-26). [S]
- Svelte: plugin manifest declares `svelteserver` LSP; `.mcp.json` runs `npx -y @sveltejs/mcp`; `get-documentation` reads svelte.dev ([plugin](https://github.com/sveltejs/ai-tools/tree/main/plugins/claude/svelte), [docs](https://svelte.dev/docs/ai/claude-plugin), seen 2026-12-26). [S][D]
- Nuxt MCP: URL, no auth for tools, Claude Code command ([docs](https://nuxt.com/docs/4.x/guide/ai/mcp), seen 2026-12-26). [D]
- Android: 46 skills, Apache-2.0; CLI data collection and `--no-metrics` ([repo](https://github.com/android/skills), [Android CLI](https://developer.android.com/tools/agents/android-cli), seen 2026-12-26). [S][D]
- Xcode: official-marketplace entry, author Apple Inc., `source: command` ([marketplace.json](https://github.com/anthropics/claude-plugins-official/blob/main/.claude-plugin/marketplace.json), seen 2026-12-26). [S]
- LSP plugins: commands from the official marketplace entries; install lines from each plugin README; licences from npm ([plugins](https://github.com/anthropics/claude-plugins-official/tree/main/plugins), [npm registry](https://registry.npmjs.org/), seen 2026-12-26). [S]
- `gopls mcp` ([doc](https://github.com/golang/tools/blob/master/gopls/doc/features/mcp.md), seen 2026-12-26). [S]
- Installer: `install.py` `meets()` splits on ` or ` only and matches by prefix; skill installs do `git fetch --depth 1 origin <sha>` into `~/.claude/buildstrata/skill-repos/`; marketplace sources are compared with `claude plugin marketplace list --json` (local repo, 2026-12-26). [S]
- `claude plugin install --scope local` takes its project from the working directory: in a clean container (Claude Code 2.1.358), `install.py --profile` put `gopls-lsp` into the api repo only (`scope: local`, `projectPath` set to that repo), the TypeScript items into web only, nothing user-wide, and each repo's git status stayed clean ([#44](https://github.com/sayonetech/buildstrata/issues/44), [#46](https://github.com/sayonetech/buildstrata/issues/46), 2026-12-26). [S]
- Option conditions: `conditions.py` already parses `and`/`or` with `=`, `!=`, `includes`, `set`; `questionnaire.py` applies it only to whole questions (`ask_if`), not to options (local repo). [S]

## Not verified
- No item was installed or run. That the Spring CDN marketplace (a URL source, not GitHub) passes `install.py`'s `wrong_marketplace` source check is [U].
- Whether Claude Code clones `vercel/next.js` shallowly or in full when adding the marketplace, and how long it takes [U].
- `xcode@claude-plugins-official` (a `source: command` entry) installing unattended, and the minimum Xcode version: "Xcode 27" comes from secondary blogs only; no Apple page was read [U].
- Whether the standalone Spring language server or the Roslyn server send telemetry [U].
- Whether `php artisan boost:install` has a fully non-interactive mode [U].
- D4 by D3: which listed ORMs support MongoDB, DynamoDB or Firestore (Prisma and EF Core have MongoDB providers; TypeORM has experimental MongoDB support) [U].
- Temporal's Rust SDK maturity; BullMQ's Python package [U].
- Svelte plugin's LSP failing quietly when `svelteserver` is missing [U].
- "None found" rows rest on GitHub org and root-folder checks plus one web search; an official skill published outside those orgs could be missed.

## Recommendation
Adopt the issue's Part 1 with these changes:
1. **Kotlin**: record the hosted MCP server `mcp.kotlinlang.org`; "Needs: None" is wrong.
2. **Svelte**: the plugin also needs `svelte-language-server` (`svelteserver`) for its LSP; add it to what `install` installs, or accept a missing LSP.
3. **Next.js**: keep, but note the marketplace is the full `vercel/next.js` repository and that `next-dev-loop` needs `agent-browser` (a global npm install).
4. **Angular**: install from the mirror `angular/skills` at `d7fa647197e2f4dc35cb66db4d1b0c2d86be13a5` (small), not `angular/angular`; record "MIT per SKILL.md frontmatter, no repo LICENSE".
5. **Spring Boot**: add Java 25+ and Node 22+ to `requirements` with `when_needed`, and note the 100 MB first-run download and the hooks.
6. **.NET**: note the prerelease Roslyn server fetched from NuGet, and that `dotnet-test` adds 10 agents.
7. **PHP**: `php-lsp` runs Intelephense, which is not open source; either leave `php-lsp` out or say so in the install report.
8. **Go**: besides `gopls-lsp`, consider the Go team's `gopls mcp` (same binary, experimental). Drop `golang-backend-skills` (one developer's project, confirmed: user account `Dankosik`).
9. **FastAPI**: wire `uvx library-skills@0.0.23 --claude --yes` into the existing FastAPI pack; correct item 81's note.
10. **Laravel Boost**: no Laravel stack pack exists, so park it until one does.
11. **Android**: 46 skills load everywhere; consider `--scope local` (the issue's open question) before adding it.

For Part 2, add per-option conditions in the `ask_if` grammar as tabled above, plus two cases the issue missed: **C3 (`Angular` → TypeScript only)** and **I4 being single-choice for multi-language projects** (and lacking pub / SwiftPM). Runner-up: filter only in skill text (as D2's "filtered by D1" does today); it loses because `questionnaire.py check` cannot enforce it.
