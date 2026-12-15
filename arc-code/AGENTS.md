# arc-code: rules for changing this repo

- Keep it small. Add a skill only for something the model can't know on its own (Taylor's formats,
  voice, procedures, hard-won fixes). Generic know-how is the model's job.
- One source per thing: instructions in `config/global/AGENTS.md`, skills in `skills/<name>/`.
  `setup.sh` links them into each tool; never copy them.
- Tool-specific files go in `config/<tool>/` and only when an open format can't express it.
- No automation on the laptop beyond the session-start memory hook, the done-notification hook and the
  Copilot-key hotkey Taylor asked for (no scheduled tasks; anything scheduled runs on the VM, Taylor 2026-11-08). Guards are deny rules
  in each tool's own settings, not custom hooks.
- After a change: `bash -n setup.sh`, `./setup.sh --check`, `python3 -m unittest discover -s tests`.
- Personal facts and decisions go in ARCmemory, not here.
