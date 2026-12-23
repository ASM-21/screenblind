#!/usr/bin/env bash
# Build a throwaway venv, install all three studies, and run every test suite and
# claim guard. Exits non-zero if anything fails, so it works as a CI entrypoint.
#
#   ./verify_all.sh          use ./.venv-verify
#   KEEP_VENV=1 ./verify_all.sh   leave the venv behind for inspection
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Built in a temp dir, not beside the repo: some filesystems (network mounts,
# certain container bind mounts) cannot create the symlinks a venv needs, and
# putting it under $ROOT there fails with "Function not implemented".
VENV="${VERIFY_VENV:-$(mktemp -d)/venv}"
REPOS=(hc-sweep carbon-signal-atlas tariff-explorer)
FAILED=()

echo "==> creating venv at $VENV"
# --copies for the same reason: no symlinks required.
python3 -m venv --copies "$VENV" || exit 1
PY="$VENV/bin/python"
"$PY" -m pip install --quiet --upgrade pip || exit 1
"$PY" -m pip install --quiet -c "$ROOT/constraints.txt" pytest || exit 1

# Installed under the lockfile, so results and figures are reproduced with the
# exact versions they were verified under rather than whatever is newest.
for repo in "${REPOS[@]}"; do
  echo "==> installing $repo"
  "$PY" -m pip install --quiet -c "$ROOT/constraints.txt" -e "$ROOT/$repo" \
    || FAILED+=("$repo:install")
done

# Claim 10's circuits: fetched at a pinned commit and checked byte for byte,
# so the hc-sweep tests that need them run instead of skipping.
echo "==> hc-sweep: EPRI test circuits"
"$PY" "$ROOT/hc-sweep/tools/fetch_epri.py" || FAILED+=("hc-sweep:epri-fetch")

for repo in "${REPOS[@]}"; do
  echo
  echo "==> $repo: tests"
  ( cd "$ROOT/$repo" && "$PY" -m pytest -q 2>&1 | grep -v numba | tail -3 ) \
    || FAILED+=("$repo:tests")

  guard="$ROOT/$repo/tools/check_claims.py"
  if [ -f "$guard" ]; then
    echo "==> $repo: README claim guard"
    ( cd "$ROOT/$repo" && "$PY" "$guard" 2>&1 | grep -v numba ) \
      || FAILED+=("$repo:claims")
  fi
  audit="$ROOT/$repo/tools/apply_audit.py"
  if [ -f "$audit" ]; then
    echo "==> $repo: no stored result skips a violation"
    ( cd "$ROOT/$repo" && "$PY" "$audit" --check 2>&1 | grep -v numba ) \
      || FAILED+=("$repo:audit")
  fi
  if [ -f "$ROOT/$repo/tools/audit_epri.py" ]; then
    ( cd "$ROOT/$repo" && "$PY" tools/audit_epri.py --check 2>&1 | grep -v numba ) \
      || FAILED+=("$repo:audit-epri")
  fi
done

echo
echo "==> links and figures"
"$PY" "$ROOT/tools/check_links.py" || FAILED+=("links")
"$PY" "$ROOT/tools/update_manifest.py" --check || FAILED+=("manifest")
echo "==> bundle: root README figures, licenses, citations, retired phrasings"
"$PY" "$ROOT/tools/check_bundle.py" 2>&1 | grep -v numba || FAILED+=("bundle")
"$PY" "$ROOT/tools/check_bundle.py" --self-test 2>&1 | grep -v numba || FAILED+=("bundle-self-test")
echo "==> no employer reference (matched by hash, never spelled)"
"$PY" "$ROOT/tools/check_employer.py" || FAILED+=("employer")
"$PY" "$ROOT/tools/check_employer.py" --self-test || FAILED+=("employer-self-test")

# figure freshness: regenerate every figure and require byte equality with the
# committed PNGs. Holds only under constraints.txt, which this venv uses. Adds
# a few minutes; SKIP_FIGURES=1 skips it for a quick local loop.
if [ "${SKIP_FIGURES:-0}" != "1" ] && [ -d "$ROOT/.git" ]; then
  echo
  echo "==> figure freshness (regenerating all figures)"
  ( cd "$ROOT/hc-sweep" && "$PY" tools/make_figures.py >/dev/null 2>&1 \
      && "$PY" tools/make_voltvar_figures.py >/dev/null 2>&1 \
      && "$PY" tools/make_regulator_figures.py >/dev/null 2>&1 \
      && "$PY" tools/make_capbank_figures.py >/dev/null 2>&1 \
      && "$PY" tools/make_siting_figures.py >/dev/null 2>&1 \
      && "$PY" tools/make_deviation_figures.py >/dev/null 2>&1 \
      && "$PY" tools/make_epri_figures.py >/dev/null 2>&1 ) || FAILED+=("figures:hc-sweep")
  ( cd "$ROOT/carbon-signal-atlas" && PYTHONPATH=src "$PY" tools/make_figures.py >/dev/null 2>&1 ) \
      || FAILED+=("figures:carbon-signal-atlas")
  ( cd "$ROOT/tariff-explorer" && PYTHONPATH=src "$PY" tools/make_figures.py >/dev/null 2>&1 ) \
      || FAILED+=("figures:tariff-explorer")
  if git -C "$ROOT" diff --quiet -- '*/figures/*.png'; then
    echo "all committed figures are exactly what the code produces"
  else
    git -C "$ROOT" diff --stat -- '*/figures/*.png'
    FAILED+=("figures:stale")
  fi
fi

echo
if [ ${#FAILED[@]} -eq 0 ]; then
  echo "ALL GREEN: ${#REPOS[@]} studies, tests and claim guards pass"
  status=0
else
  echo "FAILURES: ${FAILED[*]}"
  status=1
fi

if [ "${KEEP_VENV:-0}" = "1" ]; then
  echo "venv kept at $VENV"
else
  rm -rf "$VENV"
fi
exit $status
