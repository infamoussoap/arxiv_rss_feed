#!/usr/bin/env bash
set -euo pipefail

endpoint="repos/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID/artifacts?name=github-pages"
for delay in 4 8 12 16; do
  sleep "$delay"
  if count=$(gh api "$endpoint" --jq '.total_count') && [[ "$count" == 1 ]]; then
    exit 0
  fi
done

echo "::error::GitHub Pages artifact is still unavailable after upload."
exit 1
