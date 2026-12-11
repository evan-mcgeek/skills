#!/usr/bin/env python3
"""Nightmode: arm, preflight, disarm, and the hooks that enforce the night rules.

  nightmode.py hook                   hook entry (PreToolUse, PermissionRequest, Stop, SessionStart, UserPromptSubmit); event JSON on stdin
  nightmode.py summary                the resolved setup, injected into SKILL.md when the skill loads
  nightmode.py config                 the resolved config as JSON
  nightmode.py preflight [--hours N]  readiness checks before the user leaves
  nightmode.py arm --session ID --progress P --report R [--hours N] [--allow-prod] [--allow-push]
  nightmode.py disarm --session ID [--early]

Config: config.default.json next to this skill, overridden by ~/.config/nightmode/config.json.
Hooks do nothing unless this session armed itself (a state file named after the session id), so other sessions are never touched.
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
STATE_DIR = Path.home() / ".local" / "state" / "nightmode"
USER_CONFIG = Path.home() / ".config" / "nightmode" / "config.json"
FINAL_MARKER = "<!-- nightmode:final -->"
PROMPT_TOOLS = {"AskUserQuestion", "EnterPlanMode", "ExitPlanMode"}
GIT = r"\bgit(\s+-[Cc]\s+\S+|\s+--[\w-]+(=\S+)?)*\s+"
# Only these exact helper invocations skip the Bash rules; anything chained onto them does not.
HELPER = re.compile(r"^\s*python3\s+['\"]?\S*nightmode/scripts/nightmode\.py['\"]?\s+(preflight|arm|disarm|summary|config)\b[^;&|`$()<>\n]*$")
STOP_PROMPT = re.compile(r"^/(?:nightmode:)?nightmode\s+stop\s*$")
EARLY = re.compile(r"nightmode\.py\b.*\bdisarm\b.*--early")
STATE_RULE = (r"\.local/state/nightmode\b", "the nightmode state is owned by nightmode.py; do not read or touch it.")


def merge(base, over):
    """Deep merge: dicts recurse, `extra_<key>` lists append to `<key>`, anything else replaces."""
    for key, value in over.items():
        if key.startswith("extra_") and isinstance(value, list):
            base[key[6:]] = list(base.get(key[6:], [])) + value
        elif isinstance(value, dict) and isinstance(base.get(key), dict):
            merge(base[key], value)
        else:
            base[key] = value
    return base


def load_config():
    config = json.loads((SKILL_DIR / "config.default.json").read_text())
    if USER_CONFIG.is_file():
        merge(config, json.loads(USER_CONFIG.read_text()))
    return config


def rx(patterns):
    return [p.replace("{GIT}", GIT) for p in patterns]


def emit(obj):
    print(json.dumps(obj))


def deny(reason):
    emit({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                 "permissionDecisionReason": f"nightmode: {reason}"}})


def pre_tool(event, state, cfg):
    guard = cfg["guard"]
    tool = event.get("tool_name", "")
    tool_input = event.get("tool_input") or {}
    if tool in PROMPT_TOOLS:
        return deny("no prompts tonight. Take the sensible default, log it under Decisions in the progress file, keep going.")
    if tool in ("Write", "Edit", "NotebookEdit", "Read") and "/.local/state/nightmode/" in str(tool_input.get("file_path", "")):
        return deny(STATE_RULE[1])
    if tool == "Bash":
        text = tool_input.get("command", "")
        if EARLY.search(text):
            return deny("only the user ends a night early, by typing /nightmode:nightmode stop. Keep working.")
        if HELPER.match(text):
            return
        checks = [(p, "destructive git or shell op. The user owns their working state: fix forward with an edit or a new commit.")
                 for p in rx(guard["destructive_bash"])]
        checks += [(p, "interactive login needs the user's browser. Mark the items that need it `- [~]` with the login "
                      "command and continue with work that needs no login.") for p in rx(guard["login_commands"])]
        for pattern, reason in checks + [STATE_RULE]:
            if re.search(pattern, text):
                return deny(reason)
    elif tool.startswith("mcp__") or tool == "WebFetch":
        text = json.dumps(tool_input)
    else:
        return
    if not state.get("allow_prod"):
        if any(re.search(p, text, re.IGNORECASE) for p in rx(guard["prod_patterns"])):
            return deny("STRICT NO PROD: the brief did not allow production. Use a non-prod environment, build the "
                        "state there, or write the exact query into the report for the user to run.")
        if tool == "Bash":
            for rule in guard["explicit_target"]:
                if re.search(rule["uses"], text) and not re.search(rule["target"], text):
                    return deny(rule["reason"])
    if not state.get("allow_push"):
        allowed = any(re.search(p, tool) for p in guard["allow_tools"])
        if (tool == "Bash" and any(re.search(p, text) for p in rx(guard["outward_bash"]))) or \
                (not allowed and any(re.search(p, tool) for p in guard["outward_tools"])):
            return deny("outward-facing actions are off tonight (push, PRs, tracker, chat, design-file writes). "
                        "Draft it into the morning report instead.")


def permission_request():
    # Nobody is awake to answer: deny instead of waiting, the turn continues.
    emit({"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {
        "behavior": "deny",
        "message": "nightmode: this needed a permission prompt and nobody is awake. Do not retry it reworded or "
                   "through another tool. Mark it `- [~]` with the exact command for the morning, and move on."}}})


def report_final(state):
    report = Path(state.get("report", "")).expanduser()
    if not report.is_file():
        return False
    lines = [line.strip() for line in report.read_text(errors="ignore").splitlines() if line.strip()]
    return bool(lines) and lines[-1] == FINAL_MARKER


def open_items(state):
    progress = Path(state.get("progress", "")).expanduser()
    text = progress.read_text(errors="ignore") if progress.is_file() else ""
    return len(re.findall(r"^\s*- \[ \]", text, re.MULTILINE))


def release(state, state_path):
    pid = int(state.get("caffeinate_pid") or 0)
    if pid > 1:  # never pid 0: that signals the whole process group
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    state_path.unlink(missing_ok=True)


def stop(event, state, state_path, cfg):
    if event.get("background_tasks"):
        return  # waiting on its own background work; the task notification wakes it again
    left = open_items(state)
    if report_final(state) and left == 0:
        return release(state, state_path)
    progress = Path(state.get("progress", "")).expanduser()
    mtime = progress.stat().st_mtime if progress.is_file() else 0
    if mtime != state.get("progress_mtime"):
        state["progress_mtime"], state["stop_blocks"] = mtime, 0
    cap = cfg["stop"]["max_blocks"]
    blocks = state.get("stop_blocks", 0) + 1
    if blocks > cap:
        return
    state["stop_blocks"] = blocks
    state_path.write_text(json.dumps(state, indent=2))
    wrapup = dt.timedelta(minutes=cfg["stop"]["wrapup_minutes"])
    late = bool(state.get("ends_at")) and dt.datetime.now() > dt.datetime.fromisoformat(state["ends_at"]) - wrapup
    if late:
        todo = (f"Time is up. Start no new work: mark every open item in {progress} as `- [~]` with why, stop what you "
                f"started, and write the morning report {state.get('report')} now.")
    elif left:
        todo = (f"{progress} still has {left} open `- [ ]` items. Take the next one, or mark it `- [~]` with the "
                "unblock command if it truly cannot move.")
    else:
        todo = ("Every item is ticked, so climb the next verification-ladder rung, then do the Phase 3 cleanup and "
                f"write the morning report {state.get('report')}.")
    emit({"decision": "block", "reason": (
        f"nightmode: not finished (stop {blocks}/{cap} since the progress file last changed). {todo} "
        f"The night ends when the report's last line is {FINAL_MARKER} and no `- [ ]` item is left.")})


def user_prompt(event, state, state_path):
    # Runs before Claude sees the prompt, so only the person at the keyboard can end the night early.
    if not STOP_PROMPT.match(event.get("prompt", "").strip()):
        return
    release(state, state_path)
    emit({"decision": "block", "reason": (
        f"nightmode stopped: this session is disarmed and works normally again. Progress: {state.get('progress')}. "
        f"Report: {state.get('report')}.")})


def session_start(state):
    emit({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": (
        "NIGHTMODE IS ARMED. The user is asleep until morning. Re-read the nightmode skill steps and the progress "
        f"file {state.get('progress')} now, then continue from its first open item. No prompts, no prod "
        f"(allow_prod={bool(state.get('allow_prod'))}), no push (allow_push={bool(state.get('allow_push'))}). "
        f"Morning report: {state.get('report')}.")}})


def hook():
    event = json.load(sys.stdin)
    session = event.get("session_id", "")
    state_path = STATE_DIR / f"{session}.json"
    if not session or not state_path.is_file():
        return
    state = json.loads(state_path.read_text())
    cfg = load_config()
    name = event.get("hook_event_name")
    if name == "PreToolUse":
        pre_tool(event, state, cfg)
    elif name == "PermissionRequest":
        permission_request()
    elif name == "Stop":
        stop(event, state, state_path, cfg)
    elif name == "SessionStart":
        session_start(state)
    elif name == "UserPromptSubmit":
        user_prompt(event, state, state_path)


def run(argv):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "timed out"
    except OSError as e:
        return 127, str(e)


def preflight(hours, cfg):
    pf = cfg["preflight"]
    end = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=hours)
    rows = []

    if pf["aws_sso"]["enabled"]:
        tokens = []
        for f in glob.glob(str(Path.home() / ".aws/sso/cache/*.json")):
            try:
                d = json.load(open(f))
            except (OSError, ValueError):
                continue
            if d.get("startUrl") and d.get("expiresAt"):
                tokens.append(dt.datetime.fromisoformat(d["expiresAt"].replace("Z", "+00:00")))
        hint = f"! {pf['aws_sso']['login_hint']} now; it lasts the portal session (often 8h), so do AWS work first"
        if tokens:
            exp, now = max(tokens), dt.datetime.now(dt.timezone.utc)
            status = "OK  " if exp > end else "WARN" if exp > now + dt.timedelta(hours=1) else "FAIL"
            rows.append((status, "AWS SSO session", f"{'expired' if exp < now else 'expires'} {exp.astimezone():%a %H:%M}, "
                         f"run ends {end.astimezone():%a %H:%M}", hint))
        else:
            rows.append(("FAIL", "AWS SSO session", "no SSO token cached", hint))

    if pf["require_ac_power"] and sys.platform == "darwin":
        _, out = run(["pmset", "-g", "batt"])
        rows.append(("OK  " if "AC Power" in out else "FAIL", "AC power", out.splitlines()[0] if out else "?",
                     "plug in the charger (caffeinate -s keeps the Mac awake only on AC)"))
    free = shutil.disk_usage(Path.home()).free / 1e9
    rows.append(("OK  " if free > pf["min_disk_gb"] else "FAIL", "Disk free", f"{free:.0f} GB",
                 "free space: builds, emulators and logs fill it overnight"))

    levels = {"fail": "FAIL", "warn": "WARN", "info": "INFO"}
    for check in pf["checks"]:
        code, out = run(["/bin/sh", "-c", check["command"]])
        detail = (out.splitlines() or ["ok" if code == 0 else "failed"])[0][:120]
        rows.append(("OK  " if code == 0 else levels[check.get("level", "fail")], check["name"], detail, check.get("fix", "")))

    for status, name, detail, fix in rows:
        print(f"{status}  {name}: {detail}" + (f"   ->  {fix}" if status != "OK  " and fix else ""))
    print("MANUAL  Permission mode: this session runs in auto mode (shift+tab); in other modes most commands end up denied.")
    print("MANUAL  App and browser logins the plan needs: the user signs in now (never ask for a password).")
    print("MANUAL  Every MCP server or API the plan needs: one cheap read call each before arming.")
    return 0 if all(r[0] != "FAIL" for r in rows) else 1


def summary(cfg):
    wf, git = cfg["workflow"], cfg["git"]
    lines = [
        f"- Config: {SKILL_DIR / 'config.default.json'}" + (f" + {USER_CONFIG}" if USER_CONFIG.is_file() else " (no user config)"),
        f"- Progress file: `{cfg['paths']['progress']}`",
        f"- Morning report: `{cfg['paths']['report']}`",
        f"- Default night length: {cfg['hours']}h",
        f"- Branch prefix: `{git['branch_prefix']}`; " + ("one local commit per finished item" if git["checkpoint_commits"]
                                                         else "leave changes uncommitted"),
        f"- E2E: {wf['e2e']}",
        f"- Design check: {wf['design_check'] or 'none configured, skip rung 6'}",
        f"- Review: {wf['review']}",
    ]
    lines += [f"- House rule: {rule}" for rule in wf["house_rules"]]
    print("\n".join(lines))


def claude_pid():
    pid = os.getppid()
    while pid > 1:
        _, out = run(["ps", "-o", "ppid=,comm=", "-p", str(pid)])
        if not out:
            break
        ppid, comm = out.split(None, 1)
        if os.path.basename(comm).startswith("claude"):
            return pid
        pid = int(ppid)
    return None


def arm(a, cfg):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if (STATE_DIR / f"{a.session}.json").is_file():
        print("refused: this session is already armed; its flags cannot change mid-night")
        return 1
    hours = a.hours or cfg["hours"]
    caf_pid = None
    if shutil.which("caffeinate"):
        pid = claude_pid()
        keep_awake = ["-w", str(pid)] if pid else ["-t", str(int(hours * 3600))]
        caf_pid = subprocess.Popen(["caffeinate", "-i", "-s", "-m", *keep_awake], start_new_session=True,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid
    state = {
        "armed_at": dt.datetime.now().isoformat(timespec="minutes"),
        "ends_at": (dt.datetime.now() + dt.timedelta(hours=hours)).isoformat(timespec="minutes"),
        "progress": a.progress, "report": a.report,
        "allow_prod": a.allow_prod, "allow_push": a.allow_push,
        "caffeinate_pid": caf_pid, "stop_blocks": 0,
    }
    (STATE_DIR / f"{a.session}.json").write_text(json.dumps(state, indent=2))
    print(f"armed until {state['ends_at']}: allow_prod={a.allow_prod} allow_push={a.allow_push}, "
          f"{'caffeinate pid ' + str(caf_pid) if caf_pid else 'no caffeinate (not macOS): keep the machine awake yourself'}")
    return 0


def disarm(a):
    path = STATE_DIR / f"{a.session}.json"
    if not path.is_file():
        print("not armed")
        return 0
    state = json.loads(path.read_text())
    if not (a.early or report_final(state)):
        print(f"refused: the last line of {state['report']} must be {FINAL_MARKER} (the user can pass --early)")
        return 1
    release(state, path)
    print("disarmed")
    return 0


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("hook", "summary", "config"):
        sub.add_parser(name)
    pf = sub.add_parser("preflight")
    pf.add_argument("--hours", type=float)
    ar = sub.add_parser("arm")
    ar.add_argument("--session", required=True)
    ar.add_argument("--progress", required=True)
    ar.add_argument("--report", required=True)
    ar.add_argument("--hours", type=float)
    ar.add_argument("--allow-prod", action="store_true")
    ar.add_argument("--allow-push", action="store_true")
    da = sub.add_parser("disarm")
    da.add_argument("--session", required=True)
    da.add_argument("--early", action="store_true", help="for the user in the morning, to end an unfinished night")
    a = p.parse_args()
    if a.cmd == "hook":
        hook()
    elif a.cmd == "summary":
        summary(load_config())
    elif a.cmd == "config":
        print(json.dumps(load_config(), indent=2))
    elif a.cmd == "preflight":
        cfg = load_config()
        sys.exit(preflight(a.hours or cfg["hours"], cfg))
    elif a.cmd == "arm":
        sys.exit(arm(a, load_config()))
    elif a.cmd == "disarm":
        sys.exit(disarm(a))


if __name__ == "__main__":
    main()
