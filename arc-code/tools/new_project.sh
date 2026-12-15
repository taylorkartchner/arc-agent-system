#!/usr/bin/env bash
# Scaffold a normal code repo under ~/coding-projects.
# File-based projects belong in OneDrive and use the new-file-project skill.
set -euo pipefail

name="${1:-}"
title="${2:-$name}"
[[ -n "$name" ]] || { echo "usage: new_project.sh <folder-name> [title]" >&2; exit 2; }
[[ "$name" =~ ^[a-z0-9][a-z0-9._-]*$ ]] || {
  echo "folder name must use lowercase letters, numbers, dot, underscore, or hyphen" >&2
  exit 2
}

project="$HOME/coding-projects/$name"
[[ ! -e "$project" ]] || { echo "already exists: $project" >&2; exit 1; }

mkdir -p "$project"
cat >"$project/README.md" <<EOF
# $title

Describe what this project does, how to run it, and its current status.
EOF
cat >"$project/AGENTS.md" <<EOF
# $title agent instructions

Keep project-specific build, test, and architecture rules here. Global rules and skills come from
the shared arc-code setup.
EOF
cat >"$project/.gitignore" <<'EOF'
.env
.venv/
node_modules/
__pycache__/
*.pyc
EOF

git -C "$project" init -q
git -C "$project" add README.md AGENTS.md .gitignore
git -C "$project" commit -qm "Initialize $title"

# Every repo lives on GitHub as a private repo, so nothing exists only on the laptop.
if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  gh repo create "$name" --private --source "$project" --remote origin --push >/dev/null \
    && echo "github: private repo $name created and pushed" \
    || echo "github: repo not created; run: gh repo create $name --private --source $project --push" >&2
else
  echo "github: gh not signed in; run: gh repo create $name --private --source $project --push" >&2
fi

echo "created: $project"
code "$project" >/dev/null 2>&1 || true
