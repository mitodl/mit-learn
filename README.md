# MIT Learn Frontend

![CI Workflow](https://github.com/mitodl/learn-frontend/actions/workflows/ci.yml/badge.svg)

The Next.js frontend of [MIT Learn](https://learn.mit.edu), the central interface from which learners browse MIT courses. It was split out of [mitodl/mit-learn](https://github.com/mitodl/mit-learn), which keeps the Django backend and its API; see [the split plan](https://github.com/mitodl/hq/discussions/14733). The history before the split is shared with that repository.

**SECTIONS**

1. [Initial Setup](#initial-setup)
1. [The API client](#the-api-client)
1. [Committing & Formatting](#committing--formatting)
1. [Connecting with learn-ai](#connecting-with-learn-ai)
1. [GitHub Pages Storybook](#github-pages-storybook)

## Initial Setup

The frontend needs a running MIT Learn backend. Run one from a [mitodl/mit-learn](https://github.com/mitodl/mit-learn) checkout (see its README) or from the ol-infrastructure local-dev Tilt stack.

For `/etc/hosts`, add entries for these domains if you rely on the sample environment variables. The `watch` container maps the same names to the host (`extra_hosts` in `docker-compose.yml`):

```
open.odl.local
api.open.odl.local
learn.odl.local
api.learn.odl.local
kc.odl.local
mitxonline.odl.local
```

### Configuration

Configuration goes in these gitignored files:

- `env/shared.local.env`: values shared with the backend (read by the `watch` container too).
- `env/frontend.local.env`: frontend-only values. See `env/frontend.local.example.env`.

### Running the frontend

The frontend package root is [./frontends](./frontends). `docker compose up` starts the `watch` container, which serves the app and rebuilds it when source files change. To run on the host instead, `yarn install --immutable` and then `yarn watch`. The [Frontend README](./frontends/README.md) covers the yarn workspaces; its "Running the frontend on host" section still describes the backend's compose profiles from before the split.

### End-to-end tests

The Playwright config and `e2e/` still default to `http://nginx:8063`, the backend compose's nginx service, which this repo doesn't run. Until that default changes, set the base URL: `PLAYWRIGHT_BASE_URL=http://open.odl.local:8062 yarn playwright`.

## The API client

The backend's TypeScript API client is not generated in this repository. It is the published npm package [`@mitodl/mit-learn-api-axios`](https://www.npmjs.com/package/@mitodl/mit-learn-api-axios), built from mitodl/mit-learn's OpenAPI spec by [mitodl/mit-learn-api-clients](https://github.com/mitodl/mit-learn-api-clients) and pinned in `frontends/api/package.json`. `frontends/api` re-exports it as `api`, `api/v0` and `api/v1`. A new stable version is published when a backend release that changes the spec is finished, so a frontend change that needs a backend API change merges after that backend change is released.

### Using an unreleased API client

The `@mitodl/*-api-axios` packages in `frontends/` must be released npm versions before a branch merges; the `api-clients-released` CI job fails otherwise. To build and review a frontend change against a backend API change that isn't released yet, use one of these, and pin a released version before merging:

- After the backend change merges to mitodl/mit-learn's `main`, a `next` prerelease of `@mitodl/mit-learn-api-axios` is published within minutes: `yarn up -E @mitodl/mit-learn-api-axios@next`.
- Before that, build a tarball from the backend branch with mitodl/mit-learn's `./scripts/generate-branch-client.sh`, copy it into `frontends/api/`, and from the repository root run `npm pkg set 'resolutions.@mitodl/mit-learn-api-axios=file:./frontends/api/mit-learn-api-axios-<sha>.tgz'` and `yarn install`. Commit the tarball, `package.json` and `yarn.lock`. Delete the tarball and the resolution (`npm pkg delete 'resolutions.@mitodl/mit-learn-api-axios'`) when you pin the released version.

## Committing & Formatting

[prek](https://prek.j178.dev/) is pinned in `package.json`, so `yarn install --immutable` installs it. Then:

```bash
yarn prek install -f
yarn prek run --all-files
```

`prek install -f` replaces any existing pre-commit git hook. The `prek` check runs these hooks on pull requests, and [autofix.ci](https://autofix.ci/) pushes any fixes they make.

## Connecting with learn-ai

The [learn-ai](https://github.com/mitodl/learn-ai) service integrates through MIT Learn's APISIX gateway, which proxies `/ai/*` to a local learn-ai and forwards the logged-in user, so a user logged into Learn is authenticated in learn-ai too. Log in through the Learn frontend.

Run learn-ai locally (see mitodl/mit-learn's README for the gateway side), then point the frontend at the gateway path:

```env
# env/frontend.local.env
NEXT_PUBLIC_LEARN_AI_RECOMMENDATION_ENDPOINT=http://open.odl.local:8065/ai/http/recommendation_agent/
NEXT_PUBLIC_LEARN_AI_SEARCH_SUMMARY_ENDPOINT=http://open.odl.local:8065/ai/http/search_summary_agent/
NEXT_PUBLIC_LEARN_AI_SYLLABUS_ENDPOINT=http://open.odl.local:8065/ai/http/syllabus_agent/
NEXT_PUBLIC_LEARN_AI_SUPPORT_ENDPOINT=http://open.odl.local:8065/ai/http/support_agent/
```

## GitHub Pages Storybook

Demos and documentation of the reusable UI components in this repo are published as a [storybook](https://storybook.js.org/) at https://mitodl.github.io/learn-frontend/.
