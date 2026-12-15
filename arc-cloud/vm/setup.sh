#!/usr/bin/env bash
# Idempotent VM setup. deploy.sh pulls the repos on the VM and then runs this.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
GIT_NAME="${GIT_NAME:-Taylor Kartchner}"
GIT_EMAIL="${GIT_EMAIL:-75968049+taylorkartchner@users.noreply.github.com}"   # GitHub noreply address

# Base system (first run only)
if ! swapon --show | grep -q /swapfile; then
  sudo fallocate -l 3G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile >/dev/null
  sudo swapon /swapfile && echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi
missing=()
for pkg in git tmux curl unzip jq python3-venv unattended-upgrades; do
  dpkg -s "$pkg" >/dev/null 2>&1 || missing+=("$pkg")
done
if ((${#missing[@]})); then
  sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${missing[@]}" >/dev/null
fi
command -v node >/dev/null || { curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash - >/dev/null; sudo apt-get install -y -qq nodejs >/dev/null; }
command -v codex >/dev/null || sudo npm install -g @openai/codex >/dev/null
command -v rclone >/dev/null || curl -fsSL https://rclone.org/install.sh | sudo bash >/dev/null
[[ -x "$HOME/.local/bin/claude" ]] || curl -fsSL https://claude.ai/install.sh | bash >/dev/null
sudo timedatectl set-timezone America/Denver
git config --global user.name "$GIT_NAME"
git config --global user.email "$GIT_EMAIL"
sudo loginctl enable-linger "$USER"

# Commands
for cmd in "$HERE"/bin/*; do
  chmod +x "$cmd"
  sudo ln -sf "$cmd" "/usr/local/bin/$(basename "$cmd")"
done
grep -q 'alias work=' "$HOME/.bashrc" || cat >>"$HOME/.bashrc" <<'EOF'

# arc-cloud: `work` opens (or reattaches) the long-running tmux session
alias work='tmux new -A -s work'
export PATH="$HOME/.local/bin:$PATH"
EOF

# Instructions for agents working on the VM (Claude and Codex read these at session start)
mkdir -p "$HOME/.claude" "$HOME/.codex"
ln -sf "$HERE/home/AGENTS.md" "$HOME/.claude/CLAUDE.md"
ln -sf "$HERE/home/AGENTS.md" "$HOME/.codex/AGENTS.md"

# Services
sudo cp "$HERE"/systemd/agent-job@.service "$HERE"/systemd/handoff-queue.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo install -d -m 700 /etc/arc-cloud
# The only timer on by default: it starts the next handoff Taylor queued. Nothing runs by itself.
sudo systemctl enable -q --now handoff-queue.timer

# Handoffs: the agent runs as `handoff`, a user with no sudo that can't read Taylor's home, keys,
# OneDrive token or secrets. It signs in to Claude with its own token (arc-connect handoff).
id handoff >/dev/null 2>&1 || sudo useradd -m -s /bin/bash handoff
sudo install -d -m 755 /srv/handoffs
[[ -x /opt/handoff-py/bin/python ]] || sudo python3 -m venv /opt/handoff-py
sudo /opt/handoff-py/bin/pip install -q --upgrade openpyxl python-docx python-pptx pypdf playwright
# Every run: the pip upgrade above can move Playwright to a new browser build, and a stale browser
# fails at launch ("Executable doesn't exist"). Install is a no-op when the matching build is present.
sudo PLAYWRIGHT_BROWSERS_PATH=/opt/handoff-py/browsers \
  /opt/handoff-py/bin/playwright install --with-deps --only-shell chromium >/dev/null
sudo -u handoff -H bash -c 'cd ~; [[ -x ~/.local/bin/claude ]] || curl -fsSL https://claude.ai/install.sh | bash >/dev/null 2>&1
  git config --global user.name "$1"; git config --global user.email "$2"' _ "$GIT_NAME" "$GIT_EMAIL"

# Telegram answers and plans run as `answer`: no sudo, no keys, tokens or secrets. It shares the
# handoff agent's Claude token and reaches OneDrive and GitHub only through the root-owned helpers,
# which run as taylor (deletes go to the recycle bin; pushes are fast-forward only).
id answer >/dev/null 2>&1 || sudo useradd -m -s /bin/bash answer
sudo chmod 750 /home/answer
sudo install -d -o answer -g answer -m 755 /srv/answers
sudo install -d -o "$USER" -g answer -m 750 /srv/arc-ref
sudo install -d -m 755 /usr/local/lib/arc
sudo install -o root -g root -m 755 "$HERE"/helpers/onedrive "$HERE"/helpers/repo /usr/local/lib/arc/
# Real copies, not links into taylor's home (which `answer` can't enter).
sudo install -o root -g root -m 755 "$HERE"/helpers/onedrive-cmd /usr/local/bin/onedrive
sudo install -o root -g root -m 755 "$HERE"/helpers/repo-cmd /usr/local/bin/repo
rule="$(mktemp)"
printf 'answer ALL=(%s) NOPASSWD: /usr/local/lib/arc/onedrive, /usr/local/lib/arc/repo\n' "$USER" > "$rule"
sudo visudo -cqf "$rule" && sudo install -o root -g root -m 440 "$rule" /etc/sudoers.d/arc-agents
rm -f "$rule"
sudo -u answer -H bash -c 'cd ~; [[ -x ~/.local/bin/claude ]] || curl -fsSL https://claude.ai/install.sh | bash >/dev/null 2>&1
  git config --global user.name "$1"; git config --global user.email "$2"' _ "$GIT_NAME" "$GIT_EMAIL"
sudo test -s /home/handoff/.claude-token && sudo install -o answer -g answer -m 600 /home/handoff/.claude-token /home/answer/.claude-token

# Voice notes to text (Telegram tasks): ffmpeg + whisper.cpp with the small English model.
WHISPER=/opt/whisper.cpp
dpkg -s ffmpeg >/dev/null 2>&1 || sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ffmpeg cmake build-essential >/dev/null
if [[ ! -x "$WHISPER/build/bin/whisper-cli" ]]; then
  sudo git clone -q --depth 1 https://github.com/ggml-org/whisper.cpp "$WHISPER"
  sudo cmake -S "$WHISPER" -B "$WHISPER/build" -DCMAKE_BUILD_TYPE=Release >/dev/null
  sudo cmake --build "$WHISPER/build" -j2 --target whisper-cli >/dev/null
fi
[[ -s "$WHISPER/models/ggml-base.en.bin" ]] || sudo bash "$WHISPER/models/download-ggml-model.sh" base.en >/dev/null 2>&1

# Telegram tasks listener: the one always-on service (tiny; long-polls Telegram).
sudo cp "$HERE"/systemd/telegram-tasks.service /etc/systemd/system/
sudo systemctl daemon-reload
if sudo test -s /etc/arc-cloud/secrets.env; then
  sudo systemctl enable -q --now telegram-tasks.service; sudo systemctl restart telegram-tasks.service
fi

# Skills on the VM, for Telegram-started handoffs (ARC is a sparse clone)
git -C "$HOME/coding-projects/ARC" sparse-checkout set arc-cloud arc-code/skills

# Hardening: inbound only SSH (keys only) and Tailscale; no root login. Azure's NSG is the outer wall,
# this is the inner one. Agents never get sudo; less-trusted agents get their own user (SECURITY.md).
command -v ufw >/dev/null || sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ufw >/dev/null
sudo ufw default deny incoming >/dev/null
sudo ufw default allow outgoing >/dev/null
sudo ufw allow 22/tcp >/dev/null
sudo ufw allow in on tailscale0 >/dev/null
sudo ufw --force enable >/dev/null
printf 'PermitRootLogin no\nPasswordAuthentication no\nKbdInteractiveAuthentication no\n' \
  | sudo tee /etc/ssh/sshd_config.d/10-arc-hardening.conf >/dev/null
sudo sshd -t && sudo systemctl reload ssh
echo "setup complete"
