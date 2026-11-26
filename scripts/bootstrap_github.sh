#!/usr/bin/env bash
# Create the private GitHub repo from this folder and push main.
#
# Needs git and the GitHub CLI (https://cli.github.com), logged in once with `gh auth login`.
# Run it from the repo root, after replacing the placeholders in .github/CODEOWNERS.
#
#   bash scripts/bootstrap_github.sh <your-github-username> [teammate-username ...]
#
# Teammates get push access, not admin. They have to accept the invitation by email.
set -euo pipefail

OWNER="${1:?usage: bash scripts/bootstrap_github.sh <your-github-username> [teammate ...]}"
shift
REPO="umd-prereq-parser"

if [ ! -d .git ]; then
  git init -b main
fi
git add -A
git commit -m "Initial repo: CI, pinned deps, scorer, equivalence check" || echo "nothing new to commit"

gh repo create "$OWNER/$REPO" --private --source . --remote origin --push

for user in "$@"; do
  gh api -X PUT "repos/$OWNER/$REPO/collaborators/$user" -f permission=push --silent
  echo "invited $user"
done

echo "Done. Wait for the first CI run to finish, then run bash scripts/protect_main.sh $OWNER"
