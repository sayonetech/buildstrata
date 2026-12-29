# How should bootstrap create a part whose stack has no tested starter?

Date: 2026-12-29   Needs: every requested part gets a working app, or is named as missing with the text the person typed; nothing from the network runs without a yes; generated code is never presented as a tested starter; a second run overwrites nothing; stacks with a starter behave as now; one code path for the preview, Makefile, CI, hooks and README.

Issue: [#119](https://github.com/sayonetech/buildstrata/issues/119)

## Options

| Option | Facts that matter (with source) | Licence | Maintained? |
|---|---|---|---|
| A. A project-only pack: Claude writes `pack.yaml` + `files/` in the workspace, in the format of our own packs | `load_packs` already validates a pack strictly (no shell syntax, pinned generators, unknown keys refused); the preview, Makefile, CI, hooks and README already read packs ([ADR 0009](../adr/0009-stack-pack-format-and-build-order.md)) | ours | ours |
| B. Claude writes the app straight into the repo, with no pack | Needs a second path for commands, CI, README and re-runs; the preview has no exact commands to show | ours | ours |
| C. Add a tested starter for every stack | A typed answer can name any stack, so the list never ends; each pack also needs a scheduled smoke test (ADR 0009, Consequences) | ours | ours |
| D. Leave it as it is: "start by hand" | The person gets an empty folder, which is what #119 reports | ours | ours |

## Findings

- Official creation tools can run without prompts at a pinned version. Tested on this machine, 2026-12-29: `npx create-astro@5.3.3 web --template minimal --no-install --no-git --yes` exited 0 and asked nothing.
- Infrastructure code can be created and checked without cloud access. Tested on this machine, 2026-12-29: `npx aws-cdk@2.1152.0 init app --language typescript --generate-only`, then build, test and `cdk synth` with an empty environment (no credentials), all exited 0.
- `pulumi new --generate-only` creates the files only, with no stack and no install, and Pulumi unit tests with mocks need no cloud credentials ([Pulumi docs](https://www.pulumi.com/docs/), seen 2026-12-29).
- Our toolchain list is closed (`TOOLCHAINS` in `skills/bootstrap/scripts/packs.py`), so it cannot describe Elixir, Kotlin or Bun. The generated repos already set themselves up with mise, and its registry has elixir, erlang, bun, deno, gleam, kotlin, php, pulumi, scala, swift and zig (`mise registry`, run 2026-12-29).
- [`jdx/mise-action`](https://github.com/jdx/mise-action) installs mise and the tools a repo declares; `version` pins mise and `working_directory` picks a subproject ([mise, continuous integration](https://mise.jdx.dev/continuous-integration.html), seen 2026-12-29). MIT; v5.7.1 of 2026-12-26 is commit `a5ec3d509d64a7ab52a24d42140b1d69468bb72d`.
- Versions and licences seen 2026-12-29: Phoenix 1.8.19 (MIT), Hono 5.0.6 (MIT), create-hono 0.20.0 (MIT), create-astro 5.3.3 (MIT), Ionic 9.1.2 (MIT), Pulumi 3.283.0 (Apache-2.0), aws-cdk-lib 2.280.0 (Apache-2.0), Bicep 0.50.24 (MIT), vite-plugin-pwa 2.0.0 (MIT). They show the tools exist and are maintained; none becomes a default here.

## Not verified

- Pulumi and Bicep were not run: neither is installed on this machine.
- We found no official guidance on agents scaffolding with pinned `create-*` tools, only blog posts about verify loops.
- How often a pack Claude writes passes every check at the first try. The limit of three fix attempts is a judgement, not a measurement.

## Recommendation

**Option A.** It meets the "one code path" need: the person sees the exact commands before saying yes, the same validation refuses unsafe or unpinned ones, and a re-run finds the same markers. A generic `mise` toolchain, allowed only in a project's own pack, covers languages our list does not.

Runner-up: B, which is less work now. It lost because its commands cannot be shown before approval, and because every reader of a pack would need a second path.

## Trial: a mise pack from an empty mise data folder (#164)

Run on 2026-12-29, macOS arm64, mise 2026.12.19, with an empty mise data folder. `mise exec` alone failed with `exec: erl: not found`, because Elixir needs Erlang installed first. One `mise install erlang@<x> elixir@<y>` before the generator, at the repo's pinned versions, then created a Phoenix 1.8.19 app (`mix.exs`, 44 files). The pack example in `skills/bootstrap/references/made-packs.md` is the form that was run.
