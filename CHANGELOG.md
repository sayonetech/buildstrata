# Changelog

## [0.2.1](https://github.com/sayonetech/buildstrata/compare/v0.2.0...v0.2.1) (2027-01-02)


### Bug Fixes

* **deploy:** sign production rollback records with a production-only key ([#186](https://github.com/sayonetech/buildstrata/issues/186)) ([4d80ccb](https://github.com/sayonetech/buildstrata/commit/4d80ccb2a46f242822411e67bbbc345ada4db75e))
* test the production rollback guard and finish the [#174](https://github.com/sayonetech/buildstrata/issues/174) review follow-ups ([#182](https://github.com/sayonetech/buildstrata/issues/182)) ([4c912af](https://github.com/sayonetech/buildstrata/commit/4c912afb43863b2834170e2e453f68d0553d99ce))

## [0.2.0](https://github.com/sayonetech/buildstrata/compare/v0.1.0...v0.2.0) (2026-12-31)


### ⚠ BREAKING CHANGES

* **report:** report runs on demand only; drop M2 and M3 ([#10](https://github.com/sayonetech/buildstrata/issues/10))

### Features

* **bootstrap:** a generated project that runs, every pack and answer ([#80](https://github.com/sayonetech/buildstrata/issues/80)) ([#81](https://github.com/sayonetech/buildstrata/issues/81)) ([99bcd0d](https://github.com/sayonetech/buildstrata/commit/99bcd0d479b60e60328285e90a5506036e5180f4))
* **bootstrap:** a real coverage gate in each generated repo's CI ([#64](https://github.com/sayonetech/buildstrata/issues/64)) ([fbe0653](https://github.com/sayonetech/buildstrata/commit/fbe0653e060187433c582d0af41270d7177beecb))
* **bootstrap:** demo mode on an invented sample project ([#43](https://github.com/sayonetech/buildstrata/issues/43)) ([86e9e64](https://github.com/sayonetech/buildstrata/commit/86e9e646cf931b52039c761e28cacd833c6d2e49))
* **bootstrap:** generate .tool-versions from the stack pack (I11) ([#66](https://github.com/sayonetech/buildstrata/issues/66)) ([d1af3e3](https://github.com/sayonetech/buildstrata/commit/d1af3e3eaf0691762dba78c8eef481c236daf79c))
* **bootstrap:** generate repos from the approved profile, plus architect review depth ([#8](https://github.com/sayonetech/buildstrata/issues/8)) ([62a3c65](https://github.com/sayonetech/buildstrata/commit/62a3c65e443009ff61fc78ef938cb70ad40c4886))
* **bootstrap:** generate the parts that have no tested starter ([#129](https://github.com/sayonetech/buildstrata/issues/129)) ([c2bd853](https://github.com/sayonetech/buildstrata/commit/c2bd8530688be93409b7e44e403c52b5ae7a6b64))
* **bootstrap:** preview files, generators and machine changes before approval ([#38](https://github.com/sayonetech/buildstrata/issues/38)) ([bf11163](https://github.com/sayonetech/buildstrata/commit/bf111635d24508fde2c0274018e9aaa90e626ee1))
* **bootstrap:** questionnaire up to an approved project profile ([#6](https://github.com/sayonetech/buildstrata/issues/6)) ([87d17c5](https://github.com/sayonetech/buildstrata/commit/87d17c5861c08013f4a3f695e35cc4585816be56))
* **bootstrap:** stack packs batch 1 (FastAPI, NestJS, Next.js) ([#20](https://github.com/sayonetech/buildstrata/issues/20)) ([7ac43c5](https://github.com/sayonetech/buildstrata/commit/7ac43c50e050a7fc6c410d687636d47b4b1e7ee9))
* **bootstrap:** stack packs batch 2 (Django, Rails, Spring Boot, React + Vite) ([#24](https://github.com/sayonetech/buildstrata/issues/24)) ([0662d6f](https://github.com/sayonetech/buildstrata/commit/0662d6f59870f0762e511bcb4dabf18887c4eea6))
* **bootstrap:** stack packs batch 3 (Go, Rust) ([#29](https://github.com/sayonetech/buildstrata/issues/29)) ([569991c](https://github.com/sayonetech/buildstrata/commit/569991c2411c87db719349d77b9970d7fdb5aa23))
* doctor and install reports with a checklist and meter, and synced plugins count as installed ([#77](https://github.com/sayonetech/buildstrata/issues/77)) ([f143794](https://github.com/sayonetech/buildstrata/commit/f14379485c68e834a21b4bdb535845cbd657a717))
* **doctor:** check that a machine is ready for Buildstrata and say how to fix what is not ([#36](https://github.com/sayonetech/buildstrata/issues/36)) ([f494545](https://github.com/sayonetech/buildstrata/commit/f4945452629644de092a08b16f69a236c8d5d8b0))
* **estimate:** the estimate skill, its script and the hooks into setup and build-feature ([#35](https://github.com/sayonetech/buildstrata/issues/35)) ([0a492a7](https://github.com/sayonetech/buildstrata/commit/0a492a72ede26241cbabbeda8caa9fc712278c5f))
* generated projects carry their third-party licence texts ([#114](https://github.com/sayonetech/buildstrata/issues/114) Parts 1 and 3) ([#125](https://github.com/sayonetech/buildstrata/issues/125)) ([2d0bd8d](https://github.com/sayonetech/buildstrata/commit/2d0bd8db453d0373f1c5d2228a38888f0e9b5262))
* initial Buildstrata plugin and marketplace ([02c2aa6](https://github.com/sayonetech/buildstrata/commit/02c2aa6aa6d072e3f6411cdc62f5ce3ea55c1b34))
* **install:** buildstrata:install, plus Superpowers PR review in CI ([#3](https://github.com/sayonetech/buildstrata/issues/3)) ([cf073e8](https://github.com/sayonetech/buildstrata/commit/cf073e8b183b69550fd5979d13a6421a3cea7f1e))
* **install:** official language skills, project-only scope, and options that fit earlier answers ([#41](https://github.com/sayonetech/buildstrata/issues/41)) ([6f5ae14](https://github.com/sayonetech/buildstrata/commit/6f5ae14de72117907d1a082d215c33cd2e24dee2))
* pin the CLI tools install puts on a machine, and make seed (F16) ([#72](https://github.com/sayonetech/buildstrata/issues/72)) ([91d74ba](https://github.com/sayonetech/buildstrata/commit/91d74ba936b1b117e8fe9e73e9605b7a5c55e6cc))
* plan-check, chrome-verify, archive, ui-spec, research, api-contract and using-buildstrata skills ([#181](https://github.com/sayonetech/buildstrata/issues/181)) ([ed7df72](https://github.com/sayonetech/buildstrata/commit/ed7df727397ae5dfb6d3472e9328ac92790b802a))
* R8 roles, production branch guards, dependency audit, licence and performance checks, pin report ([#79](https://github.com/sayonetech/buildstrata/issues/79)) ([ca147df](https://github.com/sayonetech/buildstrata/commit/ca147df62f34372e24c89b5b2de85e239e780b2a))
* **report:** report runs on demand only; drop M2 and M3 ([#10](https://github.com/sayonetech/buildstrata/issues/10)) ([e5d1ae2](https://github.com/sayonetech/buildstrata/commit/e5d1ae2e56a281b077d82324ff87cd09aa1fe771)), refs [#7](https://github.com/sayonetech/buildstrata/issues/7)
* spec-template and discuss skills for the feature spec ([#173](https://github.com/sayonetech/buildstrata/issues/173)) ([#177](https://github.com/sayonetech/buildstrata/issues/177)) ([b4e93db](https://github.com/sayonetech/buildstrata/commit/b4e93db8fe411d809d351540c71bea611bbf7f9f))
* **stack-packs:** each pack writes .env.example (D17) ([#69](https://github.com/sayonetech/buildstrata/issues/69)) ([6e3b9d1](https://github.com/sayonetech/buildstrata/commit/6e3b9d1f6455f7ab9cece63abb3349807109ddbc))
* **stack-packs:** pin Dockerfile base images by digest (step 3) ([#34](https://github.com/sayonetech/buildstrata/issues/34)) ([21daddb](https://github.com/sayonetech/buildstrata/commit/21daddba88bc2207d53ee3710535a35910d4d7ab))
* **stack-packs:** security scans and E2E smoke in generated CI (step 2) ([#33](https://github.com/sayonetech/buildstrata/issues/33)) ([78145f4](https://github.com/sayonetech/buildstrata/commit/78145f494d08b1a50992248173c263a088b5fc1d))
* trial decisions ([#108](https://github.com/sayonetech/buildstrata/issues/108), [#94](https://github.com/sayonetech/buildstrata/issues/94)), Vue (Vite SPA) pack, C4 libraries, requirements first ([#95](https://github.com/sayonetech/buildstrata/issues/95)) ([#120](https://github.com/sayonetech/buildstrata/issues/120)) ([0c0e3a6](https://github.com/sayonetech/buildstrata/commit/0c0e3a67367584a8c889e3131bc2ba8f9a9793c5))


### Bug Fixes

* **bootstrap:** pause on declined screens, always ask layout and hosting, skip unfinished apps ([#128](https://github.com/sayonetech/buildstrata/issues/128)) ([f088fdb](https://github.com/sayonetech/buildstrata/commit/f088fdbd637e80968281d12cf2200168b7f1cd2e))
* **bootstrap:** run the git hooks with the pinned tools, and preview a draft with a null approval date ([#169](https://github.com/sayonetech/buildstrata/issues/169)) ([32d653f](https://github.com/sayonetech/buildstrata/commit/32d653f21cb10846b8acf059cde7d530baa48028))
* bugs from the [#123](https://github.com/sayonetech/buildstrata/issues/123) trial: first run, deploy to AWS, dropped choices, docs and mobile ([#170](https://github.com/sayonetech/buildstrata/issues/170)) ([821298d](https://github.com/sayonetech/buildstrata/commit/821298df89df63664dd0f8b06be0ec69491cc55d))
* clearer doctor and install reports, and claude-mem as an optional step ([#75](https://github.com/sayonetech/buildstrata/issues/75)) ([ddc7f1f](https://github.com/sayonetech/buildstrata/commit/ddc7f1f0f780920c6d048118710daba0617f379c))
* **demo:** follow-ups from the [#43](https://github.com/sayonetech/buildstrata/issues/43) review, and the review job fails when it writes no review ([#63](https://github.com/sayonetech/buildstrata/issues/63)) ([2ee6d38](https://github.com/sayonetech/buildstrata/commit/2ee6d38a0a37720c8afb8bff6c3caa5af7c1d68e))
* **doctor:** the minor points from the review on [#36](https://github.com/sayonetech/buildstrata/issues/36) ([#37](https://github.com/sayonetech/buildstrata/issues/37)) ([dd9bb8d](https://github.com/sayonetech/buildstrata/commit/dd9bb8d2b755b9487c5b056e3180ae3c6faa1e40))
* **install:** follow-ups from the review of [#41](https://github.com/sayonetech/buildstrata/issues/41) ([#57](https://github.com/sayonetech/buildstrata/issues/57)) ([c918105](https://github.com/sayonetech/buildstrata/commit/c9181051b8d20af2129fd5d1ab62874f13d1ac9b))
* **install:** pin skill repos, verify marketplace sources, no pipe-to-shell ([#4](https://github.com/sayonetech/buildstrata/issues/4)) ([18f16f8](https://github.com/sayonetech/buildstrata/commit/18f16f8b9d7872b6442bc1bab4c191c994c4e224))
* **laravel:** pin predis 3.9.0, as composer now refuses 3.8.2 ([#127](https://github.com/sayonetech/buildstrata/issues/127)) ([db70adf](https://github.com/sayonetech/buildstrata/commit/db70adfb4739369dd98dcd035003a869caeb00cf))
* **packs:** Go and Rust rate limits count one key per client ([#107](https://github.com/sayonetech/buildstrata/issues/107)) ([#109](https://github.com/sayonetech/buildstrata/issues/109)) ([9913513](https://github.com/sayonetech/buildstrata/commit/9913513588b4a7513f375988c4646704872aca39))
* Prettier guards, smoke port check and bootstrap skill text (step 1) ([#32](https://github.com/sayonetech/buildstrata/issues/32)) ([8b04a2c](https://github.com/sayonetech/buildstrata/commit/8b04a2cf881ce76084ebcc3b97177cae291e58fb))
* **security:** fail-closed privacy scan and tighter repo permissions ([9863cd5](https://github.com/sayonetech/buildstrata/commit/9863cd50c62098329dc8251b44f7a4dc098db39a))
* settle the trial decisions: EC2 metadata, deploy by digest, lock files, preview warnings ([#174](https://github.com/sayonetech/buildstrata/issues/174)) ([015d4c8](https://github.com/sayonetech/buildstrata/commit/015d4c8335333602896075241954daf3bff0ccc3))
* **setup:** first-run fixes from the group 1 trial ([#61](https://github.com/sayonetech/buildstrata/issues/61)) ([2a530e1](https://github.com/sayonetech/buildstrata/commit/2a530e191a00bed53cf227adcefb8b52c3d696e5))
* **tests:** do not pass git hook variables to the tests ([#39](https://github.com/sayonetech/buildstrata/issues/39)) ([71240fe](https://github.com/sayonetech/buildstrata/commit/71240feece27e09ee241b857ee70839e820a534a))
* **tests:** keep git hook variables out of every test, not only through run.sh ([#53](https://github.com/sayonetech/buildstrata/issues/53)) ([8ffbed8](https://github.com/sayonetech/buildstrata/commit/8ffbed863b7ef3ad2baaa6ef0466330550811ff0))
* the four minors from the review of [#120](https://github.com/sayonetech/buildstrata/issues/120) ([#126](https://github.com/sayonetech/buildstrata/issues/126)) ([5d4b950](https://github.com/sayonetech/buildstrata/commit/5d4b950adf34db9227e8d3aecceb53884e5d917b))
* the last open [#81](https://github.com/sayonetech/buildstrata/issues/81) review items: env-file deny, guard fails closed, repos start on main ([#92](https://github.com/sayonetech/buildstrata/issues/92)) ([#111](https://github.com/sayonetech/buildstrata/issues/111)) ([e6a0655](https://github.com/sayonetech/buildstrata/commit/e6a06553ab6eeff54813e265ccb4609ded35556d))
* trial follow-ups: per-repo agents, Nuxt scan, one-origin API, Node pin ([#97](https://github.com/sayonetech/buildstrata/issues/97), [#101](https://github.com/sayonetech/buildstrata/issues/101), [#102](https://github.com/sayonetech/buildstrata/issues/102), [#103](https://github.com/sayonetech/buildstrata/issues/103)) ([#104](https://github.com/sayonetech/buildstrata/issues/104)) ([a37ffd3](https://github.com/sayonetech/buildstrata/commit/a37ffd3c8dfb7f3978eeda8a7941c0dac4a80d98))

## Changelog

Generated by release-please from Conventional Commits. Do not edit by hand.
