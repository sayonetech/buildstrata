# Changelog

## [0.2.0](https://github.com/sayonetech/buildstrata/compare/v0.1.0...v0.2.0) (2026-12-26)


### ⚠ BREAKING CHANGES

* **report:** report runs on demand only; drop M2 and M3 ([#10](https://github.com/sayonetech/buildstrata/issues/10))

### Features

* **bootstrap:** demo mode on an invented sample project ([#43](https://github.com/sayonetech/buildstrata/issues/43)) ([86e9e64](https://github.com/sayonetech/buildstrata/commit/86e9e646cf931b52039c761e28cacd833c6d2e49))
* **bootstrap:** generate repos from the approved profile, plus architect review depth ([#8](https://github.com/sayonetech/buildstrata/issues/8)) ([62a3c65](https://github.com/sayonetech/buildstrata/commit/62a3c65e443009ff61fc78ef938cb70ad40c4886))
* **bootstrap:** preview files, generators and machine changes before approval ([#38](https://github.com/sayonetech/buildstrata/issues/38)) ([bf11163](https://github.com/sayonetech/buildstrata/commit/bf111635d24508fde2c0274018e9aaa90e626ee1))
* **bootstrap:** questionnaire up to an approved project profile ([#6](https://github.com/sayonetech/buildstrata/issues/6)) ([87d17c5](https://github.com/sayonetech/buildstrata/commit/87d17c5861c08013f4a3f695e35cc4585816be56))
* **bootstrap:** stack packs batch 1 (FastAPI, NestJS, Next.js) ([#20](https://github.com/sayonetech/buildstrata/issues/20)) ([7ac43c5](https://github.com/sayonetech/buildstrata/commit/7ac43c50e050a7fc6c410d687636d47b4b1e7ee9))
* **bootstrap:** stack packs batch 2 (Django, Rails, Spring Boot, React + Vite) ([#24](https://github.com/sayonetech/buildstrata/issues/24)) ([0662d6f](https://github.com/sayonetech/buildstrata/commit/0662d6f59870f0762e511bcb4dabf18887c4eea6))
* **bootstrap:** stack packs batch 3 (Go, Rust) ([#29](https://github.com/sayonetech/buildstrata/issues/29)) ([569991c](https://github.com/sayonetech/buildstrata/commit/569991c2411c87db719349d77b9970d7fdb5aa23))
* **doctor:** check that a machine is ready for Buildstrata and say how to fix what is not ([#36](https://github.com/sayonetech/buildstrata/issues/36)) ([f494545](https://github.com/sayonetech/buildstrata/commit/f4945452629644de092a08b16f69a236c8d5d8b0))
* **estimate:** the estimate skill, its script and the hooks into setup and build-feature ([#35](https://github.com/sayonetech/buildstrata/issues/35)) ([0a492a7](https://github.com/sayonetech/buildstrata/commit/0a492a72ede26241cbabbeda8caa9fc712278c5f))
* initial Buildstrata plugin and marketplace ([02c2aa6](https://github.com/sayonetech/buildstrata/commit/02c2aa6aa6d072e3f6411cdc62f5ce3ea55c1b34))
* **install:** buildstrata:install, plus Superpowers PR review in CI ([#3](https://github.com/sayonetech/buildstrata/issues/3)) ([cf073e8](https://github.com/sayonetech/buildstrata/commit/cf073e8b183b69550fd5979d13a6421a3cea7f1e))
* **install:** official language skills, project-only scope, and options that fit earlier answers ([#41](https://github.com/sayonetech/buildstrata/issues/41)) ([6f5ae14](https://github.com/sayonetech/buildstrata/commit/6f5ae14de72117907d1a082d215c33cd2e24dee2))
* **report:** report runs on demand only; drop M2 and M3 ([#10](https://github.com/sayonetech/buildstrata/issues/10)) ([e5d1ae2](https://github.com/sayonetech/buildstrata/commit/e5d1ae2e56a281b077d82324ff87cd09aa1fe771)), refs [#7](https://github.com/sayonetech/buildstrata/issues/7)
* **stack-packs:** pin Dockerfile base images by digest (step 3) ([#34](https://github.com/sayonetech/buildstrata/issues/34)) ([21daddb](https://github.com/sayonetech/buildstrata/commit/21daddba88bc2207d53ee3710535a35910d4d7ab))
* **stack-packs:** security scans and E2E smoke in generated CI (step 2) ([#33](https://github.com/sayonetech/buildstrata/issues/33)) ([78145f4](https://github.com/sayonetech/buildstrata/commit/78145f494d08b1a50992248173c263a088b5fc1d))


### Bug Fixes

* **demo:** follow-ups from the [#43](https://github.com/sayonetech/buildstrata/issues/43) review, and the review job fails when it writes no review ([#63](https://github.com/sayonetech/buildstrata/issues/63)) ([2ee6d38](https://github.com/sayonetech/buildstrata/commit/2ee6d38a0a37720c8afb8bff6c3caa5af7c1d68e))
* **doctor:** the minor points from the review on [#36](https://github.com/sayonetech/buildstrata/issues/36) ([#37](https://github.com/sayonetech/buildstrata/issues/37)) ([dd9bb8d](https://github.com/sayonetech/buildstrata/commit/dd9bb8d2b755b9487c5b056e3180ae3c6faa1e40))
* **install:** follow-ups from the review of [#41](https://github.com/sayonetech/buildstrata/issues/41) ([#57](https://github.com/sayonetech/buildstrata/issues/57)) ([c918105](https://github.com/sayonetech/buildstrata/commit/c9181051b8d20af2129fd5d1ab62874f13d1ac9b))
* **install:** pin skill repos, verify marketplace sources, no pipe-to-shell ([#4](https://github.com/sayonetech/buildstrata/issues/4)) ([18f16f8](https://github.com/sayonetech/buildstrata/commit/18f16f8b9d7872b6442bc1bab4c191c994c4e224))
* Prettier guards, smoke port check and bootstrap skill text (step 1) ([#32](https://github.com/sayonetech/buildstrata/issues/32)) ([8b04a2c](https://github.com/sayonetech/buildstrata/commit/8b04a2cf881ce76084ebcc3b97177cae291e58fb))
* **security:** fail-closed privacy scan and tighter repo permissions ([9863cd5](https://github.com/sayonetech/buildstrata/commit/9863cd50c62098329dc8251b44f7a4dc098db39a))
* **setup:** first-run fixes from the group 1 trial ([#61](https://github.com/sayonetech/buildstrata/issues/61)) ([2a530e1](https://github.com/sayonetech/buildstrata/commit/2a530e191a00bed53cf227adcefb8b52c3d696e5))
* **tests:** do not pass git hook variables to the tests ([#39](https://github.com/sayonetech/buildstrata/issues/39)) ([71240fe](https://github.com/sayonetech/buildstrata/commit/71240feece27e09ee241b857ee70839e820a534a))
* **tests:** keep git hook variables out of every test, not only through run.sh ([#53](https://github.com/sayonetech/buildstrata/issues/53)) ([8ffbed8](https://github.com/sayonetech/buildstrata/commit/8ffbed863b7ef3ad2baaa6ef0466330550811ff0))

## Changelog

Generated by release-please from Conventional Commits. Do not edit by hand.
