#!/usr/bin/env bash
#
# Measure whether htmlToPlainText retains memory per call (mit-learn#4425).
#
# Bundles the real TypeScript with esbuild, then runs the harness on
# node:24-alpine — the same runtime as the production image — with --expose-gc
# so the harness can force collection and measure RETAINED memory.
#
# Usage:
#   scripts/memcheck/run.sh                   # both arms, 20k calls each
#   scripts/memcheck/run.sh markup            # just the parsing arm
#   scripts/memcheck/run.sh fastpath          # just the control arm
#   ITERATIONS=100000 scripts/memcheck/run.sh markup
#   SNAPSHOT=1 scripts/memcheck/run.sh markup # also write heap snapshots to diff
#   CORPUS_FILE=corpus.json scripts/memcheck/run.sh markup
#
# Read the two arms together. The markup arm is the one under test; the
# fastpath arm feeds the same text with the tags removed, so it takes the early
# return and never reaches the parser. Growth in both means the harness is
# measuring noise, not a leak.
#
# Fetch a real corpus instead of the synthetic one (public, read-only):
#   curl -s 'https://api.learn.mit.edu/api/v1/learning_resources/?limit=100' > corpus.json

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd -- "${SCRIPT_DIR}/../.." && pwd)"

NODE_IMAGE="node:24-alpine"
BUNDLE="${SCRIPT_DIR}/htmlToPlainText.bundle.mjs"

# Sized so a run finishes quickly while still being well above the per-call
# retention needed to separate a leak from noise. Raise it for a tighter
# slope, or when measuring an older revision whose parser is much slower.
ITERATIONS="${ITERATIONS:-20000}"
SAMPLES="${SAMPLES:-8}"

# The native esbuild binary, not node_modules/.bin/esbuild — that wrapper is a
# Node script, and this repo's toolchain does not guarantee node on PATH.
case "$(uname -m)" in
x86_64) ESBUILD="${REPO_ROOT}/node_modules/@esbuild/linux-x64/bin/esbuild" ;;
aarch64 | arm64) ESBUILD="${REPO_ROOT}/node_modules/@esbuild/linux-arm64/bin/esbuild" ;;
*)
	echo "error: unsupported architecture $(uname -m)" >&2
	exit 1
	;;
esac

if [[ ! -x "${ESBUILD}" ]]; then
	echo "error: ${ESBUILD} not found. Run 'yarn install' first." >&2
	exit 1
fi

if [[ ! -d "${REPO_ROOT}/node_modules/isomorphic-dompurify" ]]; then
	echo "error: isomorphic-dompurify is not installed. Run 'yarn install' first." >&2
	exit 1
fi

arms=("$@")
if [[ ${#arms[@]} -eq 0 ]]; then
	arms=(markup fastpath)
fi

# Bundle the real source rather than reimplementing it, so this measures the
# code that actually runs in production. The alias resolves the `@/` import
# that htmlToPlainText uses for collapseWhitespace. The parser stays external
# so the bundle loads it from node_modules exactly as the server does: a
# bundled copy would be a different module instance from the one whose
# retention is being measured. isomorphic-dompurify and jsdom are external for
# the same reason, so SOURCE_REF can still bundle a revision that used them.

# SOURCE_REF measures a revision of the source file other than the working
# tree's, for comparing one implementation of the walk against another.
#
# It does NOT reproduce the leak this guard exists for. That lived in jsdom, not
# in this file, so an older SOURCE_REF measured against the current
# node_modules comes back flat. Reproducing it needs the old dependency:
#
#   git stash && git checkout <pre-upgrade-sha> -- frontends/main/package.json yarn.lock
#   yarn install && scripts/memcheck/run.sh markup     # FAILs, ~2 KB/call
SOURCE="${REPO_ROOT}/frontends/main/src/common/htmlToPlainText.ts"
if [[ -n "${SOURCE_REF:-}" ]]; then
	SOURCE="${SCRIPT_DIR}/htmlToPlainText.at-ref.ts"
	git -C "${REPO_ROOT}" show \
		"${SOURCE_REF}:frontends/main/src/common/htmlToPlainText.ts" >"${SOURCE}"
	echo "==> measuring htmlToPlainText.ts at ${SOURCE_REF}"
fi

echo "==> bundling htmlToPlainText.ts"
"${ESBUILD}" "${SOURCE}" \
	--bundle \
	--platform=node \
	--format=esm \
	--log-level=warning \
	--alias:@="${REPO_ROOT}/frontends/main/src" \
	--external:parse5 \
	--external:isomorphic-dompurify \
	--external:jsdom \
	--outfile="${BUNDLE}"

# The repo is mounted read-only, so snapshots go to a separate writable mount
# rather than back into the working tree.
snapshot_args=()
if [[ -n "${SNAPSHOT:-}" ]]; then
	SNAPSHOT_OUT="${SNAPSHOT_OUT:-${REPO_ROOT}/.memcheck-snapshots}"
	mkdir -p "${SNAPSHOT_OUT}"
	snapshot_args+=(
		--volume "${SNAPSHOT_OUT}:/snapshots"
		--env "SNAPSHOT_DIR=/snapshots"
	)
	echo "==> heap snapshots will be written to ${SNAPSHOT_OUT}"
fi

corpus_args=()
if [[ -n "${CORPUS_FILE:-}" ]]; then
	corpus_path="$(cd -- "$(dirname -- "${CORPUS_FILE}")" && pwd)/$(basename -- "${CORPUS_FILE}")"
	if [[ "${corpus_path}" != "${REPO_ROOT}"/* ]]; then
		echo "error: CORPUS_FILE must live inside the repo so the container can read it." >&2
		exit 1
	fi
	corpus_args+=(--env "CORPUS_FILE=/work/${corpus_path#"${REPO_ROOT}"/}")
fi

arm_failed=0

for arm in "${arms[@]}"; do
	case "${arm}" in
	markup | fastpath) ;;
	*)
		echo "error: unknown arm '${arm}' (expected 'markup' or 'fastpath')" >&2
		exit 1
		;;
	esac

	echo
	echo "==> running arm: ${arm}"
	# --max-old-space-size matches the ~1 GiB V8 derives from production's 2 GiB
	# cgroup, so the harness hits the same ceiling the pods do rather than
	# growing into the host's much larger default.
	docker run --rm \
		--memory=2g \
		--volume "${REPO_ROOT}:/work:ro" \
		--workdir /work \
		--env "ARM=${arm}" \
		--env "ITERATIONS=${ITERATIONS}" \
		--env "SAMPLES=${SAMPLES}" \
		"${snapshot_args[@]}" \
		"${corpus_args[@]}" \
		"${NODE_IMAGE}" \
		node --expose-gc --max-old-space-size=1024 \
		/work/scripts/memcheck/htmlToPlainText-leak.mjs || arm_failed=1
done

# Deferred rather than immediate: the arms are read together, and the control
# arm is what says whether a failing test arm is a leak or just noise. Letting
# set -e abort the loop would withhold it exactly when it is needed.
exit "${arm_failed}"
