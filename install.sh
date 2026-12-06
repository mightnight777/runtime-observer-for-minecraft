#!/usr/bin/env bash
set -euo pipefail
umask 077

usage() { printf 'Usage: bash install.sh {codex|claude|both}\n'; }
case "${1:-}" in
  -h|--help) usage; exit 0 ;;
  codex)  roots=("$HOME/.agents/skills") ;;
  claude) roots=("$HOME/.claude/skills") ;;
  both)   roots=("$HOME/.agents/skills" "$HOME/.claude/skills") ;;
  *)      usage >&2; exit 2 ;;
esac
if (( $# != 1 )); then usage >&2; exit 2; fi

source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
skill=minecraft-runtime-observer
files=(
  SKILL.md LICENSE requirements-image.txt
  agents/openai.yaml
  references/backends.md references/collector.md references/mineflayer.md
  scripts/observer.py scripts/mineflayer_observer.cjs
)

for file in "${files[@]}"; do
  if [[ ! -f "$source_dir/$file" || -L "$source_dir/$file" ]]; then
    printf 'Missing or invalid package file: %s\n' "$file" >&2
    exit 1
  fi
done
for root in "${roots[@]}"; do
  if [[ -e "$root/$skill" || -L "$root/$skill" ]]; then
    printf 'Installation already exists: %s\n' "$root/$skill" >&2
    exit 1
  fi
done

for root in "${roots[@]}"; do
  (
    mkdir -p -- "$root"
    target="$root/$skill"
    mkdir -- "$target"
    trap 'rm -rf -- "$target"' EXIT
    mkdir -- "$target/agents" "$target/references" "$target/scripts"
    for file in "${files[@]}"; do
      cp -- "$source_dir/$file" "$target/$file"
    done
    trap - EXIT
    printf 'Installed %s\n' "$target"
  )
done
