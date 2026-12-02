#!/usr/bin/env bash
set -euo pipefail

branch=$1
worktree=$2
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
if git ls-remote --exit-code --heads origin "refs/heads/$branch"; then
  git fetch origin "refs/heads/$branch"
  git worktree add --detach "$worktree" FETCH_HEAD
else
  status=$?
  if [[ "$status" != 2 ]]; then
    exit "$status"
  fi
  git worktree add --orphan -b "$branch" "$worktree"
fi
