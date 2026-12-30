# Parts with no tested starter (ADR 0047)

The preview (SKILL.md Step 7.4) lists each part whose stack has no tested starter under "Parts with no tested starter": a stack the person typed, or an option without a pack. Settle each one before approval (sections 1 and 2). What it lists under "Added to another app" needs no question: section 4. Never in the demo.

## 1. Ask

One screen for each part, with this question and these options. Replace `<part>` (backend, web, mobile or infrastructure), `<stack>` (the text the preview shows) and `<starter>`:

`No tested starter for the <part> (<stack>). How should it start?`

- `Generate it with Claude (Recommended)`: Claude writes a starter for this project only, and you see its exact commands before anything runs
- `Switch to <starter>`: the nearest tested starter
- `I'll create it by hand`: the repo gets everything except the app

`<starter>` is the option of the same question (D2, C2, E2 or F1) that has a pack and is closest: same language first, then the same kind of framework. For infrastructure it is `Terraform`, only when F2 is AWS, GCP or Azure. None is close: leave that option out.

| Answer | Do |
|---|---|
| Generate | Section 2 |
| Switch | A changed answer (Step 7.5): save the option with `source: user`, run the loop again |
| By hand | Add the part to the profile's top-level `by_hand` list, as `backend`, `web`, `mobile` or `infra` (`by_hand: [web]`). The README names it. Do not ask again while it is there |
| No answer | Nothing is generated for it. Pause as `asking.md` (No answer on a screen) says |

A line that starts with `Platform:` (A12: Slack, a browser extension...) gets no question and no pack: tell the person that it is not generated, and list it under **Left by hand** in Step 11.

On a re-run of an approved profile leave out the Switch option: changing an answer needs `status: draft` first.

Then run the preview again. A part that has a pack in the workspace's `stack-packs/` is no longer listed, so a later run does not ask or generate again.

## 2. Write the pack

Work in the workspace, never in the plugin's folder. The format is the plugin's own: read `<buildstrata>/stack-packs/README.md`, and copy the shape of the closest pack there (`fastify` for a Node API, `react-vite` for a web app, `go` for a template).

1. **Look up, do not recall.** From the stack's official docs or package registry: the creation tool, its flags for no prompts, no install and no git, its current version, and the current versions of the packages you add. Pin versions released more than a day ago: pnpm refuses newer ones, and that rule stays on. Read pages only: before the yes in Step 9, run no creation tool and no package command, not even for its `--help`. Name each source and the date in a comment at the top of `pack.yaml`.
2. **`stack-packs/<id>/pack.yaml`.** `id` is a short name of the stack, not one of the plugin's packs. `matches` holds the stack text exactly as the preview shows it.
   - `create`: `generator` with the official tool at a pinned version. `template` (the whole app in `files/`) only when the stack has no such tool, or it cannot run without prompts.
   - `toolchain`: `node-pnpm`, `python-uv` and the others as in the README, with the same `check` as our packs. A language none of them covers uses `mise`, below.
   - `commands`: `install`, `dev`, `build`, `test`, `lint`, `format` and `typecheck`, leaving out only what the stack does not have. `lint` and `typecheck` fail on a problem; `dev` runs in the foreground on `health.port`. `install` must also work in CI from the committed lockfile, so `create.after` writes one.
   - `health`: 8000 for a backend, 3000 for a web app. No `health` for a mobile app or infrastructure. When F11 runs the apps in Docker: `compose.healthcheck`, a command inside the container that exits 0 once `health.path` answers, and a `Dockerfile` in `files/`. `compose.image` only with a digest you looked up; without it `make up` builds the Dockerfile.
3. **`stack-packs/<id>/files/`.** Only what the generator does not give: `.gitignore`, `.env.example`, a health route that answers 200 at `health.path`, one test of it, the linter's and formatter's config, the production `Dockerfile` (it listens on `health.port`, not as root), and `docs/stack-conventions.md` (the folders, the commands, how to add a feature). A backend serves its API under `/api/v1` with docs at `/api/v1/docs`. No sign-in, no example feature, no secrets. No `.git`, `.github`, `.claude`, `.husky`, `CLAUDE.md`, `AGENTS.md` or `.mcp.json`: Buildstrata writes those.
4. Run the preview again. It checks the pack: fix each problem it names. It now shows the pack's exact commands, those that create the app and those that check it. The person sees both again in Step 9 before the yes.

**mise**, for a language with no toolchain of its own (Elixir, Kotlin, Gleam). `tools` are names from `mise registry` with exact versions, and `manifest` is the file that shows the app exists. Its `create` commands run the tools through mise. This one creates a Phoenix app on a computer with only mise (the trial run is in `docs/research/2026-12-29-parts-without-a-starter.md`):

```yaml
toolchain:
  name: mise
  floor: ["2026.12.19"]
  check: [mise, --version]
  tools: {erlang: "29.2", elixir: "1.20.5-otp-29"}
  manifest: mix.exs
create:
  kind: generator
  run:
    - [mise, exec, erlang@29.2, elixir@1.20.5-otp-29, --, mix, local.hex, --force]
    - [mise, exec, erlang@29.2, elixir@1.20.5-otp-29, --, mix, archive.install, hex, phx_new, "1.8.19", --force]
    - [mise, exec, erlang@29.2, elixir@1.20.5-otp-29, --, mix, phx.new, "{name}", --app, todo_api, --no-install]
```

Before the first of them (and before `check`), `stackpack.py` runs one `mise install` of every tool in `tools` (`mise install erlang@29.2 elixir@1.20.5-otp-29`), and the preview shows it: `mise exec` alone cannot install Elixir, whose install needs Erlang's `erl`, while one `mise install` of both installs Erlang first. `--app`: Mix names the app after the folder, and a name with `-` is refused; `todo_api` is an example: use this app's name with `_` for `-`.

**Infrastructure** (F1 = Pulumi, AWS CDK, Bicep or typed, or a cloud the Terraform starter does not cover). `matches` holds the F1 text. In a single repo the code goes to `apps/infra/`. `build` validates without credentials (`cdk synth`, `bicep build`, a type check for Pulumi) and `test` asserts one resource. No command applies, deploys, destroys or bootstraps anything, and none needs an account. The preview refuses the cloud tools' own applying commands, but it cannot see inside a script, so never hide one there. Say in `docs/stack-conventions.md` how a person does that. Write what the answers ask for (F2 to F4), as little as possible: one network, the app's compute, the database, one stack per F4 environment. No secrets and no account ids.

## 3. Check it (Step 9, after the generators)

**When the generator fails** (`stackpack.py run` exits 1 for a part with a pack made here), that part copied nothing. When the error names one of the pack's commands (or its `mise install`), fix that command, or a tool's version, in the workspace's `stack-packs/<id>/pack.yaml` from what the error and the docs say; any other error is handled as `generation.md`'s exit-1 row says. Then run `generate.py` again (the repo's `mise.toml` pins the tools `run` installs), the preview (it checks the pack), and `stackpack.py plan`; show its `commands` and `checks` as printed, and ask `Run these generators now?` again before running `run` again. At most three times, as for a check below; still failing: give the command and its error under **Left by hand**.

For each repo with a pack made here, once its generator ran (or its template was written). `plan` lists the commands under `checks` for each such part; one with `checked: true` passed in an earlier run and is not checked again. Show them with the generator commands in Step 9, so one yes covers both. When nothing is `ready` (a `template` pack, or a later run), show the `checks` and ask `Run these generators now?` for them alone. Show the list of this step, not the preview's: another app in the repo can raise a tool's version. No yes: check nothing, and say so under **Left by hand**. Run it in the background: it installs packages.

```bash
python3 -I <this skill's folder>/scripts/stackpack.py check --profile project-profile.yaml --out . --repo <name> --yes
```

It runs install, format, build, test, lint and typecheck, then starts the app and waits for its health check. It leaves out apps Buildstrata did not create and names them under `skipped`: never write such an app by hand to make it pass. **Exit 0**: say what passed. **Exit 3**: no app was there to check; say that nothing was checked. **Exit 1**: it names the first command that failed, with its output on stderr. Fix the cause and run it again, at most three times:

- a file from `files/`, or a command: change it in the workspace's `stack-packs/<id>/`, then run `generate.py` again;
- a file the generator made: change it in the repo.

When it passes, compare the repo with the pack's `files/` and make the same formatting changes there, keeping the `{{...}}` parts of a `.tmpl` file. Otherwise the next run takes it for a person's edit.

Never weaken a check to pass it: no removed test, no switched-off rule, no `|| true`. Still failing after the third fix: keep the code, and give the failing command and its error under **Left by hand** in Step 11. `check` has put both in the README.

In Step 11, list each app made this way, what passed, and that it is not a tested starter.

## 4. Additions to another app (Step 9, after the generators)

Two answers make no app of their own: C2 = "Server-rendered by the backend (templates + HTMX / Hotwire)" gives the backend its pages, and E2 = "PWA only" makes the web app installable (or the backend's pages, when both are chosen). They get no repo and no folder. The README names each one as not there yet until `check --added` passes and records it.

Only once that app exists: a part that is `toolchain-missing`, failed or declined gets no addition now, and the next run offers it. `.buildstrata/check.json` in the app lists it under `added`: it is there already, leave it.

In the run that created the app, the yes to the generators covers it, if you named the addition and its packages when you showed the commands. In an app from an earlier run, people may have changed it: name the files you would add or change and ask `Run these generators now?` again. Never replace a page or route that is there: if `/` is taken, record the addition as it stands only when it already does what is described below, otherwise leave it and say so.

- **`pages`**: with the framework's own template engine (Django templates, Rails views, Blade, Thymeleaf, Razor, Jinja2 for FastAPI...), one base layout and one home page at `/` that names the project, with HTMX or Hotwire when the framework's docs have a way to add it without a build step, served from the app and not a CDN. One test that `/` answers 200 with the project's name. The API stays where it is. Keep the security headers the starter sets.
- **`pwa`**: a web manifest (name from A1, `start_url`, `display: standalone`, 192 and 512 pixel icons), linked from the page, and a service worker that shows a small offline page and caches no API answers. Use the framework's own support or its usual plugin, at a version you looked up. One test that the manifest is served or built and names both icons. The icons are plain placeholders: say so under **Left by hand**.

Follow the app's `docs/stack-conventions.md`, and add a line there about where the addition lives. Format only the files you wrote. Then check the app, naming each addition made:

```bash
python3 -I <this skill's folder>/scripts/stackpack.py check --profile project-profile.yaml --out . --repo <name> --added pages --yes
```

The same three attempts and the same rules as in section 3.
