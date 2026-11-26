#!/usr/bin/env bash
# Protect main: pull requests only, one approval, and the CI job named "test" must pass.
#
#   bash scripts/protect_main.sh <your-github-username>
#
# Run it after the first push and after CI has run once, so GitHub knows the check name.
# Private repos need a paid plan for this. The GitHub Student Developer Pack includes one.
# If GitHub answers 403, that is the reason; the same rule can be set by hand under
# Settings > Branches > Add branch protection rule.
#
# Code-owner reviews are not required on purpose. CODEOWNERS only requests a reviewer.
# Requiring it would block anyone who owns the files they are changing, which is every PR.
# enforce_admins is off so the repo admin can still merge in an emergency.
set -euo pipefail

OWNER="${1:?usage: bash scripts/protect_main.sh <your-github-username>}"
REPO="umd-prereq-parser"

gh api -X PUT "repos/$OWNER/$REPO/branches/main/protection" --input - <<'JSON'
{
  "required_status_checks": {"strict": true, "contexts": ["test"]},
  "enforce_admins": false,
  "required_pull_request_reviews": {
    "required_approving_review_count": 1,
    "dismiss_stale_reviews": true,
    "require_code_owner_reviews": false
  },
  "restrictions": null,
  "allow_force_pushes": false,
  "allow_deletions": false
}
JSON

echo "main is protected."
