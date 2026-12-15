#!/usr/bin/env bash
# Sign the VM into OneDrive. The browser sign-in happens on the laptop, and only the resulting
# rclone token is sent to the VM over SSH stdin (it never appears in a laptop command line).
set -euo pipefail
HOST="${ARC_VM:-arc-agent-01}"
RCLONE="$(command -v rclone || echo "$HOME/.local/bin/rclone")"
[[ -x "$RCLONE" ]] || { echo "rclone is not installed on the laptop"; exit 1; }

echo "A Microsoft sign-in link will appear. Open it in your browser and approve access."
token="$("$RCLONE" authorize onedrive | python3 -c '
import re, sys
text = sys.stdin.read()
match = re.search(r"(\{\"access_token\".*?\})\s*$", text, re.S) or re.search(r"(\{.*\"access_token\".*\})", text, re.S)
print(match.group(1) if match else "")')"
[[ -n "$token" ]] || { echo "sign-in did not return a token"; exit 1; }

drive="$(python3 - "$token" <<'EOF'
import json, sys, urllib.request
access = json.loads(sys.argv[1])["access_token"]
req = urllib.request.Request("https://graph.microsoft.com/v1.0/me/drive", headers={"Authorization": f"Bearer {access}"})
d = json.load(urllib.request.urlopen(req))
print(d["id"], d["driveType"])
EOF
)"
read -r drive_id drive_type <<<"$drive"

printf '%s' "$token" | ssh "$HOST" "rclone config create onedrive onedrive token \"\$(cat)\" \
  drive_id $drive_id drive_type $drive_type --non-interactive >/dev/null && \
  rclone lsd onedrive: >/dev/null && echo 'OneDrive connected on the VM'"
