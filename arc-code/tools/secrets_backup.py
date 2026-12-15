"""
secrets_backup.py — Off-machine backup for the gitignored secrets, the one durability gap.

Everything in the vault is protected by `git push` EXCEPT the secrets, which are gitignored
(by design — plaintext creds must never hit git). So a lost laptop means re-authing every
integration. This closes that hole the same way the rest of memory works: one encrypted blob,
committed to the vault repo, so `git push` finally backs up secrets too.

    age-encrypted (PUBLIC-KEY / recipient) tarball  →  ARCmemory/_secrets/secrets.age

Why public-key instead of a passphrase: encryption needs only the *public* key, so the backup
can run with NO prompt — the pre-commit hook refreshes the blob automatically on every commit
that changed a secret. You never have to remember to do it. Decryption needs the *private* key,
which lives OUTSIDE the repo (~/.config/arc/secrets-identity.txt, mode 600) and in your password
manager for disaster recovery. The committed blob is ciphertext; only the private key opens it.

Key locations:
    recipient (public)  →  ARCmemory/_secrets/recipient.txt   (committed — safe, it's public)
    identity  (private) →  ~/.config/arc/secrets-identity.txt  (NEVER committed; also save a copy
                                                                in your password manager)
    override with env ARC_SECRETS_RECIPIENT / ARC_SECRETS_IDENTITY.

Usage:
    python3 secrets_backup.py keygen     # ONE-TIME: generate the keypair (run this yourself)
    python3 secrets_backup.py backup     # encrypt secrets → blob if any changed (no prompt; run by slay)
    python3 secrets_backup.py restore    # decrypt blob → put files back (needs the private key)
    python3 secrets_backup.py list       # show backup set + key status

Requires `age` + `age-keygen` on PATH (install: static binaries to ~/.local/bin, or apt-get install age).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime

PROJECTS = os.environ.get("ARC_PROJECTS_ROOT", os.path.expanduser("~/coding-projects"))
VAULT = os.environ.get("ARCMEMORY_VAULT", os.path.join(PROJECTS, "ARCmemory"))
BLOB = os.path.join(VAULT, "_secrets", "secrets.age")
MANIFEST = os.path.join(VAULT, "_secrets", "MANIFEST.md")
RECIPIENT_FILE = os.environ.get("ARC_SECRETS_RECIPIENT", os.path.join(VAULT, "_secrets", "recipient.txt"))
IDENTITY_FILE = os.environ.get("ARC_SECRETS_IDENTITY", os.path.expanduser("~/.config/arc/secrets-identity.txt"))

# The secret set, anchored at ~/coding-projects (so restore lands files back at the same paths).
# Extend this list when a new credential/token file appears.
SECRETS = [
    "ARC/arc-code/integrations/.env",
]


def _find(*cands: str) -> str | None:
    for cand in cands:
        if os.path.isfile(cand):
            return cand
        if subprocess.run(["sh", "-c", f"command -v {cand}"], capture_output=True).returncode == 0:
            return cand
    return None


def _age() -> str:
    p = _find("age", os.path.expanduser("~/.local/bin/age"))
    if not p:
        sys.exit("age not found on PATH. Install it (static binary to ~/.local/bin, or apt-get install age).")
    return p


def _age_keygen() -> str:
    p = _find("age-keygen", os.path.expanduser("~/.local/bin/age-keygen"))
    if not p:
        sys.exit("age-keygen not found on PATH. Install it (ships with age).")
    return p


def _present() -> list[str]:
    return [rel for rel in SECRETS if os.path.isfile(os.path.join(PROJECTS, rel))]


def cmd_keygen() -> None:
    """One-time: generate the age keypair. Run this yourself so the private key is never
    handled by anything else. Idempotent-safe: refuses to clobber an existing identity."""
    if os.path.isfile(IDENTITY_FILE):
        sys.exit(
            f"Identity already exists at {IDENTITY_FILE} — keygen refused (won't clobber).\n"
            f"To re-key: delete it and {RECIPIENT_FILE}, then re-run. NOTE: the existing blob "
            f"becomes undecryptable without the old private key, so restore anything you need first."
        )
    keygen = _age_keygen()
    os.makedirs(os.path.dirname(IDENTITY_FILE), exist_ok=True)
    r = subprocess.run([keygen, "-o", IDENTITY_FILE], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"age-keygen failed: {r.stderr.strip()}")
    os.chmod(IDENTITY_FILE, 0o600)

    # age-keygen prints "Public key: age1..." to stderr; fall back to the comment in the file.
    m = re.search(r"age1[0-9a-z]+", r.stderr)
    if not m:
        with open(IDENTITY_FILE, encoding="utf-8") as f:
            m = re.search(r"age1[0-9a-z]+", f.read())
    if not m:
        sys.exit("Could not determine the public key from age-keygen output.")
    pub = m.group(0)

    os.makedirs(os.path.dirname(RECIPIENT_FILE), exist_ok=True)
    with open(RECIPIENT_FILE, "w", encoding="utf-8") as f:
        f.write(pub + "\n")

    print("✅ Keypair generated.\n")
    print(f"  Public key (recipient): {pub}")
    print(f"  Recipient saved to:     {RECIPIENT_FILE}")
    print(f"                          (this gets committed to the vault — safe, it's public)")
    print(f"  PRIVATE key saved to:   {IDENTITY_FILE}  (mode 600, OUTSIDE the repo — never committed)\n")
    print("🔑 ONE THING TO DO — back up the PRIVATE key for the dead-laptop case:")
    print(f"   Open {IDENTITY_FILE} in a NORMAL terminal/editor (NOT through ARC or Claude's '!'\n"
          f"   prefix, so it never lands in a transcript) and copy the whole block — it starts with\n"
          f"   'AGE-SECRET-KEY-...' — into your password manager.\n")
    print("That's it. From now on the pre-commit hook re-encrypts the backup automatically")
    print("whenever a credential changes. You never have to run 'backup' by hand again.")


def cmd_list() -> None:
    print("Backup set (anchored at ~/coding-projects):")
    for rel in SECRETS:
        exists = "✓" if os.path.isfile(os.path.join(PROJECTS, rel)) else "✗ MISSING"
        print(f"  [{exists}] {rel}")
    print(f"\nBlob:      {BLOB}  ({'exists' if os.path.isfile(BLOB) else 'not yet created'})")
    print(f"Recipient: {RECIPIENT_FILE}  ({'set' if os.path.isfile(RECIPIENT_FILE) else 'NOT set — run keygen'})")
    print(f"Identity:  {IDENTITY_FILE}  ({'present' if os.path.isfile(IDENTITY_FILE) else 'NOT on this machine'})")


def cmd_backup() -> None:
    age = _age()
    if not os.path.isfile(RECIPIENT_FILE):
        sys.exit(f"No recipient key at {RECIPIENT_FILE}. One-time setup: python3 secrets_backup.py keygen")
    present = _present()
    if not present:
        sys.exit("No secret files found to back up. Check the SECRETS list / paths.")
    missing = [r for r in SECRETS if r not in present]
    # Encryption output differs every run, so only refresh when a secret changed since the blob.
    if os.path.isfile(BLOB) and not missing and all(
            os.path.getmtime(os.path.join(PROJECTS, r)) <= os.path.getmtime(BLOB) for r in present):
        print("secrets unchanged since the last backup; nothing to do")
        return
    os.makedirs(os.path.dirname(BLOB), exist_ok=True)

    with tempfile.NamedTemporaryFile(suffix=".tar", delete=False) as tf:
        tar_path = tf.name
    try:
        with tarfile.open(tar_path, "w") as tar:
            for rel in present:
                tar.add(os.path.join(PROJECTS, rel), arcname=rel)
        # Public-key encryption: needs only the recipient (public) key — no prompt, runnable unattended.
        with open(tar_path, "rb") as src, open(BLOB, "wb") as dst:
            r = subprocess.run([age, "-R", RECIPIENT_FILE, "-o", "-"], stdin=src, stdout=dst)
        if r.returncode != 0:
            sys.exit("age encryption failed.")
    finally:
        os.unlink(tar_path)

    with open(MANIFEST, "w", encoding="utf-8") as f:
        f.write(f"# Secrets backup manifest\n\nUpdated: {datetime.now():%Y-%m-%d %H:%M}\n\n")
        f.write("Encrypted blob: `secrets.age` (age public-key / recipient mode). Files inside:\n\n")
        for rel in present:
            f.write(f"- `{rel}`\n")
        if missing:
            f.write("\nNot present at backup time (skipped):\n\n")
            for rel in missing:
                f.write(f"- `{rel}`\n")
        f.write("\nRestore (needs the private key): `python3 ~/coding-projects/ARC/arc-code/tools/secrets_backup.py restore`\n")

    print(f"Backed up {len(present)} file(s) → {BLOB}")
    if missing:
        print(f"  (skipped {len(missing)} missing: {', '.join(missing)})")


def cmd_restore() -> None:
    age = _age()
    if not os.path.isfile(BLOB):
        sys.exit(f"No backup blob at {BLOB}")
    if not os.path.isfile(IDENTITY_FILE):
        sys.exit(
            f"No private key at {IDENTITY_FILE}. On a fresh machine, restore it from your password "
            f"manager to that path first (mode 600), then re-run. (Or set ARC_SECRETS_IDENTITY.)"
        )
    with tempfile.NamedTemporaryFile(suffix=".tar", delete=False) as tf:
        tar_path = tf.name
    try:
        with open(BLOB, "rb") as src, open(tar_path, "wb") as dst:
            r = subprocess.run([age, "-d", "-i", IDENTITY_FILE, "-o", "-"], stdin=src, stdout=dst)
        if r.returncode != 0:
            sys.exit("age decryption failed (wrong/missing private key?).")
        with tarfile.open(tar_path, "r") as tar:
            members = tar.getnames()
            for m in members:
                if ".." in m or m.startswith("/") or m.startswith("\\"):
                    sys.exit(f"Unsafe path in archive: {m}")
            tar.extractall(PROJECTS)  # arcnames are repo-relative paths under ~/coding-projects
    finally:
        os.unlink(tar_path)
    print(f"Restored {len(members)} file(s) into {PROJECTS}:")
    for m in members:
        print(f"  {m}")


def main() -> None:
    cmds = {"keygen": cmd_keygen, "backup": cmd_backup, "restore": cmd_restore, "list": cmd_list}
    if len(sys.argv) != 2 or sys.argv[1] not in cmds:
        sys.exit(f"usage: secrets_backup.py {{{'|'.join(cmds)}}}")
    cmds[sys.argv[1]]()


if __name__ == "__main__":
    main()
