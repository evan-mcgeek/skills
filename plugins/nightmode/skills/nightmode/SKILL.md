---
name: nightmode
description: Use when the user types /nightmode:nightmode to hand over a task for unattended overnight work, or /nightmode:nightmode resume after a /clear or /resume of an armed night session.
argument-hint: "<task, ticket key or plan path> [allow prod: <what>] [allow push] | resume | stop"
disable-model-invocation: true
allowed-tools:
  - Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/nightmode.py *)
  - Read(~/.config/nightmode/**)
  - Write(~/nightmode/**)
  - Edit(~/nightmode/**)
hooks:
  PreToolUse:
    - hooks:
        - type: command
          command: 'for f in "$CLAUDE_PLUGIN_ROOT/scripts" "$CLAUDE_PLUGIN_ROOT/skills/nightmode/scripts" "$HOME/.claude/skills/nightmode/scripts"; do [ -f "$f/nightmode.py" ] && exec python3 "$f/nightmode.py" hook; done; exit 0'
          timeout: 10
  PermissionRequest:
    - hooks:
        - type: command
          command: 'for f in "$CLAUDE_PLUGIN_ROOT/scripts" "$CLAUDE_PLUGIN_ROOT/skills/nightmode/scripts" "$HOME/.claude/skills/nightmode/scripts"; do [ -f "$f/nightmode.py" ] && exec python3 "$f/nightmode.py" hook; done; exit 0'
          timeout: 10
  Stop:
    - hooks:
        - type: command
          command: 'for f in "$CLAUDE_PLUGIN_ROOT/scripts" "$CLAUDE_PLUGIN_ROOT/skills/nightmode/scripts" "$HOME/.claude/skills/nightmode/scripts"; do [ -f "$f/nightmode.py" ] && exec python3 "$f/nightmode.py" hook; done; exit 0'
          timeout: 10
  UserPromptSubmit:
    - hooks:
        - type: command
          command: 'for f in "$CLAUDE_PLUGIN_ROOT/scripts" "$CLAUDE_PLUGIN_ROOT/skills/nightmode/scripts" "$HOME/.claude/skills/nightmode/scripts"; do [ -f "$f/nightmode.py" ] && exec python3 "$f/nightmode.py" hook; done; exit 0'
          timeout: 10
  SessionStart:
    - matcher: compact
      hooks:
        - type: command
          command: 'for f in "$CLAUDE_PLUGIN_ROOT/scripts" "$CLAUDE_PLUGIN_ROOT/skills/nightmode/scripts" "$HOME/.claude/skills/nightmode/scripts"; do [ -f "$f/nightmode.py" ] && exec python3 "$f/nightmode.py" hook; done; exit 0'
          timeout: 10
---

# Nightmode

The user hands over a task and goes to sleep.
You work until it is done and verified, decide everything yourself, never wait on a human, never touch production, and leave one morning report.

Brief: $ARGUMENTS

## Your setup

!`python3 ${CLAUDE_SKILL_DIR}/scripts/nightmode.py summary`

Follow the house rules above wherever this skill says something more general.
`{date}` is today as YYYY-MM-DD; `{slug}` is a short lowercase kebab-case name for the task.

The rules are enforced by hooks in `scripts/nightmode.py` once the session is armed, keyed to this session only:

| Hook | What it does at night |
|------|-----------------------|
| PreToolUse | Denies AskUserQuestion and plan mode; prod targets (`*prod*` AWS profiles, Salesforce orgs, kube contexts, cloud projects, prod hosts, prod args in MCP and WebFetch calls, plus the config's extra patterns); `aws`, `sf` and `kubectl` without an explicit target; push, PRs, `gh api` writes, and MCP writes to trackers, chat and design files; destructive git (hard reset, stash, clean, restore or checkout of files, branch delete, forced push); interactive logins; any touch of the state file |
| PermissionRequest | Denies instead of waiting on a prompt, so the turn continues |
| Stop | Sends you back to work while the progress file has `- [ ]` items or the report's last line is not `<!-- nightmode:final -->`. Lets you stop while your own background tasks run. Switches to "write the report now" 30 minutes before the end. Disarms itself once the night is finished |
| UserPromptSubmit | Ends the night when the user types `/nightmode:nightmode stop`; you are denied the early-disarm command |
| SessionStart (compact) | Re-injects the progress file path and rules after compaction |

A hook denial is the answer, not an obstacle: take another route or log the item as Blocked.
Never rephrase a denied command to slip past the pattern.

## Phase 1: Handoff (the user is still here)

This is the only time you may ask anything.
Finish it fast; the user wants to go to bed.

1. **Read the brief.** Load the ticket, plan or spec it names, plus its comment threads and linked designs.
   If the brief is `resume`, skip to step 6 with the existing progress and report paths.
   If the brief is `stop`, this session is not armed (in an armed one the hook ends the night before you see it): say so in one line and do nothing else.
2. **Write the progress file** at the progress path from Your setup:
   the brief verbatim, then a checklist where every item has a `Done when:` line that a command or screenshot can prove, then empty `## Decisions`, `## Blocked`, `## Log` sections.
   Items are `- [ ]` open, `- [x]` done with evidence, `- [~]` blocked with the reason: the Stop hook counts `- [ ]`.
   Order items so the core fix comes first, anything that needs a short-lived login (AWS SSO) comes early, and nice-to-haves last.
3. **Pre-flight.** Run `python3 ${CLAUDE_SKILL_DIR}/scripts/nightmode.py preflight --hours <hours until the user wakes>`.
   Then do one cheap read call for every MCP server or API the plan needs (the ticket, the design file, the test environment's health URL).
   If the plan needs a local stack or a signed-in app, get it running and signed in now, while the user is here (never ask for a password).
4. **One question round, at most.** Put every FAIL with its `! <command>` fix, every WARN worth fixing, and every true blocker into a single AskUserQuestion (default option first, max 4 questions).
   Do not offer production as an option; prod is allowed only when the brief itself says so.
   Re-run preflight after the user fixes things.
5. **Git setup.** The base is the branch the ticket's PRs target, else the default branch.
   In each repo the plan touches: fast-forward the base (`git pull --ff-only`), then `git switch -c <branch prefix><slug> <base>`.
   A dirty tree is the user's work in progress: ask in the question round whether to work on top of it or in a `git worktree`, and never stash or reset it.
6. **Arm**, as the last step of the handoff:
   `python3 ${CLAUDE_SKILL_DIR}/scripts/nightmode.py arm --session ${CLAUDE_SESSION_ID} --progress <progress> --report <report> --hours <h>`
   Add `--allow-prod` only when the brief says production explicitly, and `--allow-push` only when it says push or PR explicitly.
   Progress and report paths come from Your setup, with `{date}` and `{slug}` filled in.
   Tell the user in two lines: armed until when, what is allowed. Then start Phase 2 in the same turn.

## Phase 2: The night loop

Repeat until every checklist item passes:

1. Re-read the progress file and take the first `- [ ]` item.
2. Do it (see the ladder below for what "done" means).
3. Tick it `- [x]` with its evidence (command and result, or screenshot path), append one `## Log` line with the time.
4. If Your setup says one local commit per item: commit on the night branch with a plain message describing the item, so the user can revert any single one. Otherwise leave it uncommitted.

**Decisions.** When a choice would normally go to the user, take the default the user's own instructions (CLAUDE.md, memory) point to, else root cause over symptom and the simplest robust option, and log it:
`Decided: <choice>, because <reason>. Revert: <how>.`
A breaking API contract change is the one exception: build what you can without it, put the contract change on its own branch `<branch prefix><slug>-contract`, and list it under Needs you.

**Blocked.** Nothing waits for a human.
Mark the item `- [~]`, log it under `## Blocked` with the exact command or action that unblocks it, then take the next item.
An expired login blocks only the steps that need it: keep doing everything else.
If every remaining item is blocked, spend the time climbing the ladder on finished items.

**Data.** Non-prod environments only.
Missing test data is built in the test environment (mocks, a record you set and restore afterwards), never read from prod.
If prod's data shape really matters, write the exact read-only query into the report for the user to run.

**Waiting.** Long runs (E2E, full suites) go in the background; ending the turn while your own background tasks run is fine, the notification wakes you.

## The verification ladder

The night is long, so verify further than a daytime run would.
Climb in order; each rung needs evidence in the progress file.

1. **Reproduce first**, the way the end user sees it (the app on a device or browser, the API through its real endpoint), and keep the before screenshot or response.
2. **Regression test** that fails before the fix and passes after.
3. **Fix the root cause**, then targeted tests, analyzer and lint green.
4. **Coverage** for the code you touched: edge cases, error paths, the cases next to the bug.
5. **E2E** as Your setup says. Keep after screenshots next to the report with the same file prefix.
6. **Design check** as Your setup says, when a screen changed and a design exists. Fix what is off.
7. **Visual sweep** of every screen you touched: spacing, truncation, contrast, copy. Fix defects even if unrelated.
8. **Independent review** as Your setup says; reviewers get the diff and the acceptance criteria, never your conclusions. Fix every confirmed finding, then re-run rungs 3 to 7 for what changed. Two review rounds at most; what is still open after that goes under Needs you.
9. **Full suite once**, at the very end, for every repo touched.

Test integrity: never delete, skip, loosen or re-baseline a test to get green.
An unrelated failing test gets fixed at its root cause as its own commit, or, if that needs knowledge you lack, left failing and listed under Needs you.
Every test file you changed is listed in the report with the reason.

## Phase 3: Morning report

First clean up: restore any test record you changed, stop what you started (local apps, recordings, background tasks, by their ids).
Then write the report at the path given to `arm`, one sentence per line, in this order:

1. **First line:** the outcome in one sentence (done, partly done, or blocked, and what works now).
2. **Needs you:** each item one line with the exact action or command. Empty if none.
3. **Decided:** every `Decided:` line from the progress file.
4. **What changed:** repos, branch names, commits (`git log --oneline base..HEAD`), nothing pushed unless `--allow-push`.
5. **Verified:** each ladder rung with its evidence (command and result, screenshot link by relative path).
6. **Not verified:** what you could not check and why.
7. **Blocked:** the blocked items with their unblock commands.
8. **Drafts:** the PR body, ticket comment or message you would have posted, if the brief wanted one.
9. **Test changes:** every test file touched and why.
10. Last line, exactly: `<!-- nightmode:final -->`

Then send one PushNotification with the first line, and end the turn with the report path and its first line in chat.
The Stop hook disarms the session when it sees a finished night (no `- [ ]` left, marker on the last line).

If the user comes back while the session is still armed, tell them they can end it by typing `/nightmode:nightmode stop`.
You cannot end it early yourself.

## Red flags

| Thought | What to do instead |
|---------|--------------------|
| "Unit test passes, close enough" | The night is for the rest of the ladder. Climb it. |
| "Prod has the data, read-only is harmless" | Prod is off unless the brief said it. Build the data in a test environment. |
| "I'll ask, they'll answer in the morning" | Decide, log `Decided:`, move on. |
| "This flaky test blocks me, skip it" | Fix its root cause or isolate your run with a filter; never skip it. |
| "I'll just log in again" | Interactive logins are off. Mark it `- [~]` and work around. |
| "Everything is done at 02:00" | Check the ladder: coverage, E2E, design check, review. Then write the report. |
| "The hook blocked it, let me reword the command" | The block is the answer. Another route or Blocked. |
