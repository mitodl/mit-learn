# MIT Learn Frontend - Agent Instructions

This is the Next.js frontend of MIT Learn, for browsing and searching MIT learning resources aggregated from multiple platforms (OCW, MITx, xPRO, etc.). The Django backend and its REST API live in [mitodl/mit-learn](https://github.com/mitodl/mit-learn); this repo was split out of it and shares its history (plan: https://github.com/mitodl/hq/discussions/14733).

## Architecture Overview

Located in `frontends/` as a **Yarn workspaces monorepo**:

- `main/` - Next.js 14+ app using App Router (NOT pages router)
- `api/` - React Query hooks and test utilities around the published TypeScript API client (`@mitodl/mit-learn-api-axios`)
- `ol-components/` - Shared React components
- `ol-test-utilities/`, `ol-utilities/` - Reusable packages
- Uses `@mitodl/smoot-design` for design system components
- Root-relative imports via `@/` in the `main` workspace

Authentication is Keycloak behind an APISIX gateway: the browser logs in through APISIX, which forwards the user to the backend. The frontend itself holds no tokens.

## Build, Test, and Lint Commands

From project root (not `frontends/` directory):

```bash
# Install dependencies (also installs prek)
yarn install --immutable

# Run all tests
yarn test

# Run tests for specific file
yarn test path/to/file.test.tsx

# Watch mode
yarn test-watch

# Lint
yarn workspace frontends run lint-check
yarn workspace frontends run lint-fix

# Type checking
yarn workspace frontends run typecheck

# Style linting (CSS/SCSS)
yarn workspace frontends run style-lint

# Format with Prettier
yarn workspace frontends run fmt-check
yarn workspace frontends run fmt-fix

# Build frontend
yarn build

# Run dev server (inside Docker)
docker compose up

# Run dev server (on host)
yarn watch
```

### E2E Tests (Playwright)

The default base URL (`http://nginx:8063`) is the backend compose's nginx, which this repo doesn't run; set `PLAYWRIGHT_BASE_URL` (e.g. `http://open.odl.local:8062`) until it changes.

```bash
# Run Playwright tests
yarn playwright

# UI mode
yarn playwright:ui

# View report
yarn playwright:report
```

### prek Hooks

prek is pinned in `package.json` devDependencies.

```bash
# Replace any existing git hook
yarn prek install -f

# Run all checks
yarn prek run --all-files
```

## The API client

The TypeScript API client is not generated in this repo. It is the published `@mitodl/mit-learn-api-axios` package (built by mitodl/mit-learn-api-clients from mitodl/mit-learn's released OpenAPI spec), pinned in `frontends/api/package.json` and re-exported by `frontends/api/src/v0.ts` and `v1.ts` as `api`, `api/v0` and `api/v1`. Outside `frontends/api`, import from those specifiers, not from the package directly. A frontend change that uses a new or changed endpoint merges only after the backend change is released and its client is published.

The published `@mitodl/*-api-axios` packages pinned in `frontends/` must be released npm versions to merge: `scripts/check-api-client-versions.sh` (CI job `api-clients-released`) fails on a `next` prerelease, a `file:` tarball, a GitHub tarball URL, or any tracked `.tgz`. For review before a backend release, pin `@next` (`yarn up -E`) or a tarball from mitodl/mit-learn's `./scripts/generate-branch-client.sh`; see the README's "Using an unreleased API client".

## Key Conventions

- **Next.js App Router** (NOT pages router) - routes in `frontends/main/src/app/`
- **React Query** - API calls via generated hooks from `api/` package
- **Test factories** - mock API responses with `setMockResponse` from `api/test-utils`
- **Styling** - CSS Modules or components from `@mitodl/smoot-design` and `ol-components`
- **Root imports** - use `@/` prefix in `main` workspace (e.g., `@/components`, `@/test-utils`)
- **Yarn workspaces** - run commands with `yarn workspace <name> run <script>` or use `global:*` scripts
- Frontend tests covered in `.github/instructions/frontend-tests.instructions.md`

## Environment Configuration

Environment variables in `env/` directory:

- `env/shared.local.env` - Values shared with the backend
- `env/frontend.local.env` - Frontend only (see `env/frontend.local.example.env`)

## Debugging

Use browser DevTools; source maps are enabled in dev mode.

## CI/CD

GitHub Actions workflows in `.github/workflows/`:

- `ci.yml` - frontend tests and linting, the Next.js container build, the Storybook build, and the released-API-client check, all behind the `ci-gate` required check
- `autofix.yml` - the `prek` required check; autofix.ci pushes hook fixes
- `publish-pages.yml` - publishes Storybook

## Storybook

Component documentation published at https://mitodl.github.io/learn-frontend/

Run locally:

```bash
yarn storybook
```
