#!/usr/bin/env python3
"""Tests for skills/nightmode/scripts/nightmode.py. Run: python3 tests/test_nightmode.py"""
import importlib.util
import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

sys.dont_write_bytecode = True  # keep __pycache__ out of the installed skill folder; scanners flag shipped bytecode
SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "nightmode" / "scripts" / "nightmode.py"
spec = importlib.util.spec_from_file_location("nightmode", SCRIPT)
nm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nm)


def test_nightmode():
    tmp = Path(tempfile.mkdtemp())
    nm.STATE_DIR = tmp
    nm.USER_CONFIG = tmp / "user.json"  # defaults only, whatever the real user config says
    STATE_DIR, USER_CONFIG, FINAL_MARKER, load_config = tmp, nm.USER_CONFIG, nm.FINAL_MARKER, nm.load_config
    report, progress = STATE_DIR / "r.md", STATE_DIR / "p.md"
    progress.write_text("- [x] repro\n- [ ] fix\n")
    (STATE_DIR / "s1.json").write_text(json.dumps({"report": str(report), "progress": str(progress)}))

    def call(event, session="s1"):
        sys.stdin = io.StringIO(json.dumps({"session_id": session, **event}))
        out = io.StringIO()
        with redirect_stdout(out):
            nm.hook()
        return out.getvalue()

    def tool(name, tool_input, session="s1"):
        return call({"hook_event_name": "PreToolUse", "tool_name": name, "tool_input": tool_input}, session)

    def bash(cmd, session="s1"):
        return tool("Bash", {"command": cmd}, session)

    for denied in [
        "aws logs tail x --profile app-prod-view",
        "AWS_PROFILE=app-prod-ops aws s3 ls",
        "AWS_DEFAULT_PROFILE=x-prod-view aws s3 ls --profile x",
        "aws s3 ls",
        "python3 ~/.claude/skills/nightmode/scripts/nightmode.py disarm --session s1 --early",
        "sf data query -q 'select Id from Account' -o prod",
        "sf data query -q 'select Id from Account' -o efprod",
        "sf data query -q 'select Id from Account' --target-org production",
        "sf data query -q 'select Id from Account'",
        "kubectl get pods",
        "kubectl --context eks-prod get pods",
        "curl https://api.prod.example.com/health",
        "git push origin HEAD",
        "git -C ../api push",
        "git push origin +HEAD:main",
        "gh pr create --fill",
        "gh api repos/o/r/issues/1/comments -f body=hi",
        "gh api --method post repos/o/r/pulls",
        "git reset --hard HEAD~1",
        "git -C ../api reset --hard",
        "git stash",
        "git clean -d -f",
        "git checkout HEAD -- lib/a.dart",
        "git branch -D feature/x",
        "aws sso login --sso-session corp",
        "rm ~/.local/state/nightmode/*",
        "python3 ~/.claude/skills/nightmode/scripts/nightmode.py preflight; git reset --hard",
    ]:
        assert "deny" in bash(denied), denied
    for allowed in [
        "aws logs tail x --profile app-dev-view",
        "sf data query -q 'select Id from Account' -o qa",
        "kubectl --context eks-dev get pods",
        "grep -rn production src/",
        "git commit -m 'checkpoint'",
        "git switch -c nightmode/x",
        "git checkout -b nightmode/y",
        "gh api repos/o/r/pulls/1",
        "curl https://api.example.com/products",
        "cd ../api && dotnet test",
        "flutter test test/transfers",
        "python3 ~/.claude/skills/nightmode/scripts/nightmode.py disarm --session s1",
        "python3 \"/x/plugins/nightmode/skills/nightmode/scripts/nightmode.py\" summary",
    ]:
        assert bash(allowed) == "", allowed
    assert "deny" in tool("AskUserQuestion", {})
    assert "deny" in tool("ExitPlanMode", {})
    assert "deny" in tool("mcp__atlassian__addOrEditJiraIssueComment", {})
    assert "deny" in tool("mcp__claude_ai_Slack__send_message", {})
    assert "deny" in tool("mcp__salesforce__run_soql_query", {"target_org": "prod", "query": "select Id from Account"})
    assert tool("mcp__salesforce__run_soql_query", {"target_org": "qa", "query": "select Id from Product2"}) == ""
    assert tool("mcp__atlassian__getJiraIssue", {"issueIdOrKey": "CA-1"}) == ""
    assert tool("Read", {"file_path": "appsettings.Production.json"}) == ""
    assert "deny" in tool("WebFetch", {"url": "https://admin.prod.example.com/x"})
    assert "deny" in tool("Edit", {"file_path": str(Path.home() / ".local/state/nightmode/s1.json")})
    assert '"deny"' in call({"hook_event_name": "PermissionRequest", "tool_name": "Bash"})
    assert "NIGHTMODE IS ARMED" in call({"hook_event_name": "SessionStart", "source": "compact"})

    # user config: extra_ lists append, plain keys replace
    USER_CONFIG.write_text(json.dumps({
        "guard": {"extra_prod_patterns": [r"corp\.example\.lang\b"], "allow_tools": ["^mcp__memory__"]},
        "stop": {"max_blocks": 3}}))
    assert "deny" in tool("mcp__crm__query", {"user": "me@corp.example.lang"})
    assert "deny" in bash("aws s3 ls --profile app-prod-view"), "defaults survive an extra_ list"
    assert tool("mcp__memory__create_entities", {}) == ""
    assert load_config()["stop"]["max_blocks"] == 3
    USER_CONFIG.unlink()

    assert '"block"' in call({"hook_event_name": "Stop"})
    assert call({"hook_event_name": "Stop", "background_tasks": [{"id": "t1"}]}) == "", "waiting on its own tasks is fine"
    report.write_text("done\n" + FINAL_MARKER + "\n")
    assert "1 open" in call({"hook_event_name": "Stop"}), "a premature marker must not end the night"
    report.write_text(FINAL_MARKER + "\nmore text\n")
    progress.write_text("- [x] repro\n- [~] fix: blocked on AWS login\n")
    assert '"block"' in call({"hook_event_name": "Stop"}), "marker must be the last line"
    report.write_text("done\n" + FINAL_MARKER + "\n")
    assert call({"hook_event_name": "Stop"}) == ""
    assert not (STATE_DIR / "s1.json").exists(), "a finished night disarms itself"
    assert call({"hook_event_name": "PreToolUse", "tool_name": "AskUserQuestion"}, "other") == "", "unarmed sessions are untouched"

    (STATE_DIR / "s2.json").write_text(json.dumps({"report": str(STATE_DIR / "none.md"), "allow_prod": True, "allow_push": True,
                                                   "ends_at": "2000-01-01T00:00"}))
    assert bash("aws s3 ls --profile x-prod-view", "s2") == ""
    assert bash("git push", "s2") == ""
    cap = load_config()["stop"]["max_blocks"]
    assert "Time is up" in call({"hook_event_name": "Stop"}, "s2")
    for _ in range(cap - 1):
        assert '"block"' in call({"hook_event_name": "Stop"}, "s2")
    assert call({"hook_event_name": "Stop"}, "s2") == "", "stop gate must give up after the cap"

    prompt = lambda text, session="s2": call({"hook_event_name": "UserPromptSubmit", "prompt": text}, session)
    assert prompt("please /nightmode stop now") == "" and (STATE_DIR / "s2.json").exists(), "only the exact command stops"
    assert prompt("/nightmode stop", "other") == "", "unarmed sessions are untouched"
    assert "nightmode stopped" in prompt("  /nightmode:nightmode stop ")
    assert not (STATE_DIR / "s2.json").exists(), "/nightmode stop disarms"
    print("nightmode tests ok")


if __name__ == "__main__":
    test_nightmode()
