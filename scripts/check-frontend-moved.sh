#!/usr/bin/env bash
# Fail when this branch changes a frontend path. The MIT Learn frontend moved to
# mitodl/frontend-learn (plan: https://github.com/mitodl/hq/discussions/14733),
# but its files stay in this repository until the first Production release from
# there, so that rolling back stays a revert. A change made here in the meantime
# would never ship.
#
# The paths are the frontend group of the split's path list. A pattern ending in
# "/" matches a directory; any other pattern is an exact path. Files each repo
# keeps its own copy of (.gitignore, ci.yml, renovate.json, ...) are not listed:
# they may still change here.
#
# Compares the branch against its merge base with main, so main itself, and a
# branch that only merges main in, always pass.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

frontend_paths=(
	frontends/
	e2e/
	.yarn/
	scripts/memcheck/
	playwright.config.ts
	package.json
	yarn.lock
	.yarnrc.yml
	Dockerfile.watch
	scripts/check-api-client-versions.sh
	scripts/install_yarn.js
	scripts/test/jest-repeat.sh
	docs/architecture/front-end-component-structure.md
	docs/architecture/gtm.md
	env/frontend.env
	env/frontend.local.example.env
	.github/instructions/frontend.instructions.md
	.github/instructions/frontend-tests.instructions.md
	.github/workflows/publish-pages.yml
)

base_ref="${BASE_REF:-origin/main}"
if ! base="$(git merge-base "$base_ref" HEAD)"; then
	if [ "$(git rev-parse --is-shallow-repository)" = true ]; then
		echo "::error::Could not find the merge base with ${base_ref}: the clone is shallow. Check out with fetch-depth: 0."
	else
		echo "::error::This branch shares no history with ${base_ref}, so its changes cannot be checked."
	fi
	exit 1
fi

is_frontend() {
	local file="$1" pattern
	for pattern in "${frontend_paths[@]}"; do
		if [[ "$pattern" == */ ]]; then
			[[ "$file" == "$pattern"* ]] && return 0
		else
			[[ "$file" == "$pattern" ]] && return 0
		fi
	done
	return 1
}

# --no-renames lists both sides of a rename, so moving a file into or out of
# the frontend counts. The list goes through a file rather than a process
# substitution so that a failing git diff fails the check instead of passing it.
changed="$(mktemp)"
trap 'rm -f "$changed"' EXIT
git diff --name-only --no-renames -z "$base" HEAD >"$changed"
moved=()
while IFS= read -r -d '' file; do
	if is_frontend "$file"; then
		moved+=("$file")
	fi
done <"$changed"

if [ "${#moved[@]}" -eq 0 ]; then
	echo "No frontend paths changed since $(git rev-parse --short "$base")."
	exit 0
fi

echo "::error::The MIT Learn frontend moved to https://github.com/mitodl/frontend-learn. This branch changes ${#moved[@]} frontend file(s), and they would never ship from here."
printf '  %s\n' "${moved[@]}"
branch="${GITHUB_REF_NAME:-$(git branch --show-current)}"
cat <<EOF
Re-create the pull request in mitodl/frontend-learn. The two repositories share
history, so the same branch works there:

  git push git@github.com:mitodl/frontend-learn.git HEAD:${branch:-<branch-name>}

If the branch also changes the backend, split it: the frontend part goes to
frontend-learn, and the backend part stays in this repository.
EOF
exit 1
