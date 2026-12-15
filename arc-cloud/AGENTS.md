# ARC Cloud agent instructions

- Code reaches the VM through GitHub only: a supervised laptop session pushes and runs `deploy.sh`,
  or a repo handoff's branch is merged and deployed by `ship` when Taylor replies "ship" to its ✅
  text (security files excepted; those need a laptop session). The VM pulls into `~/coding-projects/`. Never edit those clones on the VM except to debug,
  and bring the fix back here.
- `vm/setup.sh` must stay idempotent. Run `deploy.sh` after any change and check its output.
- Secrets live only in `/etc/arc-cloud/secrets.env` on the VM (root, 600). Never print them, commit
  them, or pass them to an agent subprocess.
- Scheduled agents run unattended: keep them away from anything that sends, buys, posts, or deletes.
- Verify with `bash -n` on every script, then `ssh arc-agent-01 'arc-connect; agent-job list; handoff list'`.
