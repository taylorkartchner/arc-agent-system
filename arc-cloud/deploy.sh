#!/usr/bin/env bash
# Laptop → GitHub → VM. Refuses unless each repo is committed and pushed, then the VM pulls
# ~/coding-projects/<repo> from GitHub (read-only deploy keys) and runs setup.
set -euo pipefail
HOST="${ARC_VM:-arc-agent-01}"
REPOS=(ARC)

for repo in "${REPOS[@]}"; do
  dir="$HOME/coding-projects/$repo"
  git -C "$dir" fetch -q origin
  [[ -z "$(git -C "$dir" status --porcelain)" ]] || { echo "$repo has uncommitted changes. Commit and push first."; exit 1; }
  [[ "$(git -C "$dir" rev-parse HEAD)" == "$(git -C "$dir" rev-parse '@{u}')" ]] \
    || { echo "$repo is not in sync with GitHub. Push (or pull) first."; exit 1; }
done

ssh "$HOST" "set -e; mkdir -p ~/coding-projects; cd ~/coding-projects
  [ -d ARC ] || { git clone -q --filter=blob:none --sparse git@github-ARC:taylorkartchner/ARC.git ARC; git -C ARC sparse-checkout set arc-cloud; }
  for repo in ${REPOS[*]}; do [ -d \$repo ] || git clone -q git@github-\$repo:taylorkartchner/\$repo.git; done
  for repo in ${REPOS[*]}; do
    git -C \$repo config core.fileMode false   # setup's chmod +x isn't a local change
    git -C \$repo pull -q --ff-only || { echo \"\$repo: pull failed (edited on the VM?)\"; exit 1; }
    echo \"\$repo: \$(git -C \$repo log -1 --format='%h %s')\"
  done
  bash ~/coding-projects/ARC/arc-cloud/vm/setup.sh"

# Every live GitHub repo gets a VM deploy key with write access (the agents there can edit any repo).
for repo in $(gh repo list taylorkartchner --no-archived --limit 100 --json name -q '.[].name'); do
  pub="$(ssh "$HOST" "bash ~/coding-projects/ARC/arc-cloud/vm/bin/repo-key $repo")"
  body="$(cut -d' ' -f2 <<<"$pub")"
  current="$(gh api "repos/taylorkartchner/$repo/keys" -q ".[] | select(.key | contains(\"$body\")) | \"\(.id) \(.read_only)\"")"
  if [[ "$current" == *" false" ]]; then continue; fi
  [[ -n "$current" ]] && gh api -X DELETE "repos/taylorkartchner/$repo/keys/${current%% *}" >/dev/null   # read-only → re-add with write
  gh repo deploy-key add <(echo "$pub") -R "taylorkartchner/$repo" -t "arc-agent-01" --allow-write >/dev/null && echo "VM write key: $repo"
done
