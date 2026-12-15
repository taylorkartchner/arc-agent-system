#!/usr/bin/env bash
# Hand a long task to the VM. An agent there works on a copy of a OneDrive folder (or a repo
# branch) with the brief below, writes the results back, and Taylor gets a Telegram message.
# The `handoff` skill drives this; README.md › Handoffs has the details.
set -euo pipefail
HOST="${ARC_VM:-arc-agent-01}"
ONEDRIVE=/mnt/c/Users/taylo/OneDrive
SKILLS="$HOME/coding-projects/ARC/arc-code/skills"

usage() {
  cat >&2 <<'EOF'
handoff.sh BRIEF.md TARGET [--skill NAME]... [--also FOLDER]... [--hours N] [--name SLUG]
  BRIEF.md  goal, context, what "done" looks like, and where to save the deliverable
  TARGET    a OneDrive folder ("Projects/Training", or its /mnt/c/... path) the agent works in,
            or a git repo on the laptop (committed and pushed; results come back on a branch)
  --skill   a skill from arc-code/skills the agent should follow (repeatable)
  --also    another OneDrive folder to bring along, read-only (repeatable)
  --hours   time limit, default 8 (max 24; usage-limit pauses don't count)
  --queue   don't start now: wait in the VM's queue and start after the ones ahead end DONE
            (a queued repo handoff starts from the latest pushed commit at that time)
EOF
  exit 1
}

die() { echo "$*" >&2; exit 1; }
od_rel() { local p="${1%/}"; p="${p#"$ONEDRIVE"/}"; [[ -d "$ONEDRIVE/$p" ]] || die "not a OneDrive folder: $1"; echo "$p"; }

(($# >= 2)) || usage
brief="$1" target="$2"; shift 2
[[ -s "$brief" ]] || die "brief not found: $brief"
skills=() also=() hours=8 name="" stub="" queue=""
while (($#)); do
  case "$1" in
    --skill) [[ -f "$SKILLS/${2:?}/SKILL.md" ]] || die "no such skill: $2"; skills+=("$2"); shift ;;
    --also) also+=("$(od_rel "${2:?}")"); shift ;;
    --hours) [[ "${2:-}" =~ ^[0-9]+$ ]] && (( $2 >= 1 && $2 <= 24 )) || die "--hours: 1 to 24"; hours="$2"; shift ;;
    --name) name="${2:?}"; shift ;;
    --queue) queue=1 ;;   # wait in the VM's queue; start after the handoffs ahead of it end DONE
    --stub) stub="${2:?}"; shift ;;   # test only: run this script on the VM instead of Claude
    *) usage ;;
  esac
  shift
done

if [[ -d "$target" ]] && top="$(git -C "$target" rev-parse --show-toplevel 2>/dev/null)" && [[ "$top" != "$ONEDRIVE"* ]]; then
  mode=repo
  url="$(git -C "$top" remote get-url origin)"
  repo="$(sed -E 's#^.*github\.com[:/]##; s#\.git$##' <<<"$url")"
  [[ "$repo" =~ ^[^/]+/[^/]+$ ]] || die "origin isn't a GitHub repo: $url"
  git -C "$top" fetch -q origin
  [[ -z "$(git -C "$top" status --porcelain)" ]] || die "$repo has uncommitted changes. Commit and push first."
  [[ "$(git -C "$top" rev-parse HEAD)" == "$(git -C "$top" rev-parse '@{u}' 2>/dev/null)" ]] || die "$repo isn't pushed. Push first."
  commit="$(git -C "$top" rev-parse HEAD)"
  ssh "$HOST" "grep -q '^Host github-${repo#*/}\$' ~/.ssh/config" \
    || die "The VM has no key for $repo yet. Run ~/coding-projects/ARC/arc-cloud/deploy.sh first."
  target="$repo"; default_name="${repo#*/}"
else
  mode=onedrive commit=""
  target="$(od_rel "$target")"; default_name="$(basename "$target")"
fi

# The VM downloads from the cloud, so every folder it reads must be fully uploaded first. The
# OneDrive client can stop silently (2026-10-11: a handoff failed because Projects/Routine had never
# uploaded); this starts it if needed and waits until the cloud copy matches.
synced=()
[[ "$mode" == onedrive ]] && synced+=("$target")
((${#also[@]})) && synced+=("${also[@]}")
"$HOME/coding-projects/ARC/arc-code/tools/onedrive" wait "${synced[@]}" || die "Not handed off: OneDrive isn't in sync (see above)."

slug="$(tr 'A-Z_ ' 'a-z--' <<<"${name:-$default_name}" | tr -cd 'a-z0-9-' | cut -c1-30)"
id="$(date +%m%d-%H%M)-${slug:-task}"

bundle="$(mktemp -d)"; trap 'rm -rf "$bundle"' EXIT
cp "$brief" "$bundle/HANDOFF.md"
python3 -c 'import json, sys; m, t, c, h, a = sys.argv[1:]; print(json.dumps({"mode": m, "target": t, "commit": c, "hours": int(h), "agent": a}))' \
  "$mode" "$target" "$commit" "$hours" "$([[ -n "$stub" ]] && echo stub || echo claude)" > "$bundle/meta.json"
((${#also[@]})) && printf '%s\n' "${also[@]}" > "$bundle/also.txt"
for s in "${skills[@]}"; do mkdir -p "$bundle/skills"; cp -rL "$SKILLS/$s" "$bundle/skills/$s"; done
[[ -n "$stub" ]] && cp "$stub" "$bundle/stub.sh"

if [[ -n "$queue" ]]; then
  [[ "$mode" == repo ]] && sed -i 's/"commit": "[0-9a-f]*"/"commit": ""/' "$bundle/meta.json"
  tar czf - -C "$bundle" . | ssh "$HOST" "mkdir -p ~/handoff-queue && f=~/handoff-queue/\$(date +%s%N)__$id.tgz && cat > \$f.part && mv \$f.part \$f"
  echo "queued handoff $id"; ssh "$HOST" handoff queue; exit 0
fi
tar czf - -C "$bundle" . | ssh "$HOST" "handoff start $id"
echo "watch it:  ssh $HOST handoff watch $id"
