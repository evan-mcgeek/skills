# nightmode

A Claude Code skill for handing a task to Claude before you go to bed.
It works through the night on its own, logs every decision it makes for you to review, stays out of production, verifies its work end to end, and leaves a morning report.

## How it works

You type `/nightmode:nightmode <task>` while you are still at the keyboard.
Claude reads the task, writes a progress checklist, runs a pre-flight check (logins that expire overnight, power, disk, permission mode), and asks you at most one round of questions.
Then it arms the session and works until every checklist item is done or blocked.

Once armed, hooks in this skill's frontmatter enforce the night rules for that session only:

- no AskUserQuestion, plan mode or permission prompts (they are denied, so the turn keeps going)
- no production targets unless your brief says so (`allow prod: ...`)
- no push, PRs, tracker or chat writes unless your brief says so (`allow push`)
- no destructive git (hard reset, stash, clean, restore or checkout of files, branch delete, forced push) and no interactive logins
- no stopping while checklist items are open or the report is unfinished; a wrap-up nudge before the end; the session disarms itself when the night is done
- the rules and progress file are re-injected after context compaction
- only you can end the night early: type `/nightmode:nightmode stop`; a hook catches it before Claude sees it, and Claude is denied the early-disarm command

On macOS it keeps the machine awake with `caffeinate` for as long as Claude runs.

## Install

```bash
claude plugin marketplace add evan-mcgeek/skills
claude plugin install nightmode@evan-mcgeek-skills
```

Restart Claude Code after installing.
It needs Python 3 and nothing else.
Run the tests from this folder with `python3 tests/test_nightmode.py`.
Session state lives in `~/.local/state/nightmode/`, one file per armed session.

For the best results run the session in auto mode, so routine commands are approved without a prompt.

## Configure

Defaults live in `config.default.json`.
Put your own settings in `~/.config/nightmode/config.json`.
Dicts merge key by key, a list named `extra_<key>` is appended to `<key>`, and any other value replaces the default.
Claude sees the resolved setup when the skill loads, and the pre-flight check runs your `checks`.

```json
{
  "paths": {
    "progress": "~/notes/{date}-{slug}-plan.md",
    "report": "~/notes/{date}-{slug}-report.md"
  },
  "guard": {
    "extra_prod_patterns": ["\\bcorp-prod\\.internal\\b"],
    "extra_outward_tools": ["^mcp__linear__save_"],
    "allow_tools": ["^mcp__memory__"]
  },
  "preflight": {
    "aws_sso": { "login_hint": "aws sso login --sso-session corp" },
    "extra_checks": [
      { "name": "Staging VPN", "command": "nc -z staging.internal 443", "fix": "connect the VPN", "level": "fail" }
    ]
  },
  "workflow": {
    "e2e": "the repo's Playwright suite, max 4 workers",
    "design_check": "compare changed screens with the Figma frame linked in the ticket",
    "review": "two fresh subagents, one for correctness and one for tests",
    "house_rules": ["never touch the payments module"]
  }
}
```

| Key | What it controls |
|-----|------------------|
| `hours` | default night length, used for the wrap-up nudge and the login-expiry check |
| `paths.progress`, `paths.report` | where the checklist and the morning report go; `{date}` and `{slug}` are filled in |
| `stop.max_blocks`, `stop.wrapup_minutes` | how often the Stop hook sends Claude back without progress, and when it says "write the report now" |
| `git.branch_prefix`, `git.checkpoint_commits` | the night branch name, and whether each finished item becomes a local commit |
| `guard.prod_patterns` | regexes matched against Bash commands and MCP/WebFetch input; a match is denied |
| `guard.explicit_target` | commands that must name their target (`aws --profile`, `sf -o`, `kubectl --context`) |
| `guard.outward_bash`, `guard.outward_tools`, `guard.allow_tools` | outward-facing commands and MCP tool names (regex) that are off at night, and exemptions |
| `guard.destructive_bash`, `guard.login_commands` | commands that are always off at night; `{GIT}` matches `git` with global options such as `-C dir` |
| `preflight.*` | AWS SSO expiry, AC power, free disk, and your own `checks` (`fail`, `warn` or `info` when the command exits non-zero) |
| `workflow.*` | text injected into the skill: how to run E2E, the design check and review, plus house rules |

## Limits

- Prod is matched by pattern, so a prod host or profile without "prod" in its name passes unless you add it to `extra_prod_patterns`.
- The hooks belong to the session that ran the skill; after `/clear` or `/resume`, run `/nightmode:nightmode resume`.
- A usage limit or an expired login can still stop work; the report says what was blocked.
- To end an armed session early, type `/nightmode:nightmode stop`. Esc pauses Claude without disarming; `/exit` ends the session and its rules.
