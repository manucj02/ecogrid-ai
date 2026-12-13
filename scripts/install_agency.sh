#!/bin/sh
# Reproduces the OFFICIAL AI Employees installation for ATLAS and rebuilds the specialist kits.
# Requires: git, node >= 18, python 3.
set -e
cd "$(dirname "$0")/.."
UP="${UPSTREAM_DIR:-/tmp/ai-employees-upstream}"
[ -d "$UP/.git" ] || git clone --depth 1 https://github.com/markfulton/ai-employees "$UP"
echo "Upstream commit: $(git -C "$UP" rev-parse HEAD)"
[ -d agency/atlas-chief-of-staff ] && echo "agency/atlas-chief-of-staff exists - not overwriting an installed employee" || \
  node "$UP/installer/cli.mjs" hire chief-of-staff --to agency/atlas-chief-of-staff
python3 scripts/build_kits.py
