#!/usr/bin/env bash
# Builds a clean public copy with a fresh git history. Usage:
#   scripts/export_public.sh --name "Your Name" --email "ID+user@users.noreply.github.com" [--deny 'yourname|youremail|employer'] [--out DIR]
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)"; OUT="$HOME/networkpilot-public"; NAME=""; EMAIL=""; DENY=""
while [[ $# -gt 0 ]]; do case "$1" in
  --out) OUT="$2"; shift 2;; --name) NAME="$2"; shift 2;; --email) EMAIL="$2"; shift 2;; --deny) DENY="$2"; shift 2;;
  *) echo "unknown option $1"; exit 1;; esac; done
[[ -n "$NAME" && -n "$EMAIL" ]] || { echo "Need --name and --email (use your GitHub no-reply address)"; exit 1; }
rm -rf "$OUT"; mkdir -p "$OUT"
rsync -a --exclude '.git' --exclude 'data' --exclude 'data-demo*' --exclude '.venv' --exclude 'node_modules' --exclude '.next' \
  --exclude '__pycache__' --exclude '*.db*' --exclude '.env*' --exclude '*.zip' --exclude '.DS_Store' --exclude '.pytest_cache' \
  --exclude '.ruff_cache' "$SRC/" "$OUT/"
if find "$OUT" \( -name '*.db' -o -name '*.zip' -o -name '.env*' \) | grep -q .; then echo "Data files found in the export. Aborting."; exit 1; fi
if [[ -n "$DENY" ]] && grep -rIEin --exclude-dir=.git "$DENY" "$OUT"; then echo "Deny pattern found above. Fix it, then re-run."; exit 1; fi
if command -v gitleaks >/dev/null; then gitleaks detect --no-git --source "$OUT" --redact; else echo "(install gitleaks for secret scanning: brew install gitleaks)"; fi
cd "$OUT"; git init -q -b main; git config user.name "$NAME"; git config user.email "$EMAIL"
git add -A; git commit -q -m "Initial public release"
echo "Created $OUT with a clean history. Review it, then: gh repo create networkpilot --public --source=. --push"
