#!/usr/bin/env python3
"""
bsk_bridge.py - thin, upgrade-proof bridge to Tencent BrowserSkill (`bsk`).

Design: Tencent's `bsk` binary + Chrome/Edge extension stay the *backend* and update
themselves (`bsk update`, daemon auto-update). This file never vendors or pins bsk
behaviour; it discovers the binary, probes `--help` for the flags it needs, and falls
back gracefully when Tencent renames or removes one. `selfcheck` reports any drift.

Stdlib only. CLI:  python3 scripts/bsk_bridge.py {status|hint|selfcheck|update [--apply]}
"""

from __future__ import annotations

import functools
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

CHROME_STORE_URL = "https://chromewebstore.google.com/detail/hhcmgoofomhgciiibhipgmgkgnoenaoi"
EDGE_STORE_URL = "https://microsoftedge.microsoft.com/addons/detail/browserskill/emacgiaaaiojkkpkddmmdfhmokgmnikg"
UPSTREAM_REPO = "https://github.com/Tencent/BrowserSkill"
AGENT_NAME = "browser-use-master"

STATE_DIR = Path(os.path.expanduser("~/.browser-use-master"))
DOWNLOAD_DIR = STATE_DIR / "downloads"
UPDATE_STAMP = STATE_DIR / "bsk_update_check.json"

# Every bsk subcommand/flag Browser Use Master depends on. `selfcheck` verifies these
# against the *installed* bsk so an upstream rename shows up immediately.
REQUIRED: Dict[str, List[str]] = {
    "session start": ["--json", "--browser", "--agent-name"],
    "session stop": [],
    "cooperate": ["--session", "--tab-id", "--settle", "--json"],
    "navigate": ["--session", "--tab-id", "--wait-until", "--timeout", "--json"],
    "evaluate": ["--session", "--tab-id", "--json", "--unverified"],
    "tab create": ["--url", "--no-active", "--session", "--json"],
    "click": ["--selector", "--session", "--context", "--json"],
    "fill": ["--selector", "--value", "--session", "--context", "--json"],
    "press": ["--selector", "--session", "--context", "--json"],
    "wheel": ["--delta-y", "--session", "--context", "--json"],
    "download": ["--out", "--selector", "--ref", "--session", "--timeout", "--overwrite", "--json"],
    "upload": ["--file", "--selector", "--ref", "--session", "--json"],
    "browsers": ["--json"],
    "status": ["--json"],
    "update": ["--check", "--yes", "--json"],
}


@functools.lru_cache(maxsize=1)
def find_bsk() -> Optional[str]:
    """Locate the bsk executable: $BSK_BIN, PATH, $BSK_INSTALL_DIR, then ~/.local/bin."""
    cands = [os.environ.get("BSK_BIN"), shutil.which("bsk")]
    if os.environ.get("BSK_INSTALL_DIR"):
        cands.append(str(Path(os.path.expanduser(os.environ["BSK_INSTALL_DIR"])) / "bsk"))
    cands.append(str(Path.home() / ".local" / "bin" / "bsk"))
    for c in cands:
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def run(args: List[str], timeout: int = 30) -> subprocess.CompletedProcess:
    exe = find_bsk()
    if not exe:
        raise RuntimeError(f"bsk not found. Install the CLI/extension: {UPSTREAM_REPO}")
    return subprocess.run([exe, *args], text=True, capture_output=True, timeout=timeout)


def version() -> Optional[str]:
    try:
        m = re.search(r"(\d+\.\d+\.\d+\S*)", run(["--version"], 5).stdout)
        return m.group(1) if m else None
    except Exception:
        return None


def status() -> Optional[Dict[str, Any]]:
    try:
        p = run(["status", "--json"], 15)
        return json.loads(p.stdout) if p.returncode == 0 else None
    except Exception:
        return None


def connected_browsers() -> List[Dict[str, Any]]:
    st = status()
    return list(st.get("browsers") or []) if st else []


def connect_hint() -> str:
    return (
        "No browser is connected to bsk. Install the BrowserSkill extension in the Chrome profile you are "
        f"logged into: {CHROME_STORE_URL} (Edge: {EDGE_STORE_URL}). Keep a window of that profile open, "
        "then run `bsk doctor` / `bsk browsers`."
    )


@functools.lru_cache(maxsize=64)
def _help_text(path: str) -> str:
    try:
        p = run([*path.split(), "--help"], 8)
        return p.stdout + p.stderr
    except Exception:
        return ""


def flag_supported(path: str, flag: str) -> bool:
    """True if `bsk <path> --help` advertises `flag` (probed live, so upstream changes are honoured)."""
    return re.search(rf"(?<![\w-]){re.escape(flag)}(?![\w-])", _help_text(path)) is not None


def session_start_args() -> List[str]:
    """`bsk session start` args that work on the installed bsk. Optional flags are probed, never assumed."""
    args = ["session", "start", "--json"]
    if flag_supported("session start", "--agent-name"):
        args += ["--agent-name", AGENT_NAME]
    browser = os.environ.get("BSK_BROWSER")  # pin a profile when several browsers are connected
    if browser and flag_supported("session start", "--browser"):
        args += ["--browser", browser]
    if flag_supported("session start", "--no-focus"):  # older bsk builds
        args.append("--no-focus")
    return args


def _safe_out_path(raw: str) -> Path:
    out = Path(os.path.expanduser(raw)).resolve()
    home = Path.home().resolve()
    blocked = {".ssh", ".aws", ".gnupg", ".bsk", ".config", ".gemini"}
    if home not in out.parents or any(part in blocked for part in out.relative_to(home).parts):
        raise ValueError(f"download destination not allowed: {out}")
    return out


def download_args(out: str, session_id: str, selector: Optional[str] = None, ref: Optional[str] = None,
                  tab_id: Optional[str] = None, timeout: str = "2m") -> List[str]:
    """Args for `bsk download` (captures a real browser download, e.g. AI Studio .wav, to disk)."""
    dest = _safe_out_path(out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    args = ["download", "--out", str(dest), "--overwrite", "--session", session_id, "--timeout", timeout, "--json"]
    if selector:
        args += ["--selector", selector]
    elif ref:
        args += ["--ref", ref]
    if tab_id:
        args += ["--tab-id", str(tab_id)]
    return args


def upload_args(files: List[str], session_id: str, selector: Optional[str] = None, ref: Optional[str] = None,
                tab_id: Optional[str] = None) -> List[str]:
    """Args for `bsk upload`. Every file passes the master upload guardrails first."""
    from guardrails import evaluate_upload_file_safety

    args = ["upload", "--session", session_id, "--json"]
    for f in files:
        verdict = evaluate_upload_file_safety(f)
        if not verdict["allowed"]:
            raise ValueError(f"[GUARDRAIL:{verdict['code']}] {verdict['reason']}")
        args += ["--file", str(Path(os.path.expanduser(f)).resolve())]
    if selector:
        args += ["--selector", selector]
    elif ref:
        args += ["--ref", ref]
    if tab_id:
        args += ["--tab-id", str(tab_id)]
    return args


def check_update(apply: bool = False) -> Dict[str, Any]:
    """Ask Tencent's own updater. Never reimplements it. `apply=True` runs `bsk update --yes`."""
    p = run(["update", "--check", "--json"], 20)
    info: Dict[str, Any]
    try:
        info = json.loads(p.stdout)
    except Exception:
        info = {"raw": (p.stdout or p.stderr).strip()}
    if apply:
        u = run(["update", "--yes", "--json"], 180)
        info["applied"] = u.returncode == 0
        info["apply_output"] = (u.stdout or u.stderr).strip()[:500]
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    UPDATE_STAMP.write_text(json.dumps({"checked_at": int(time.time()), "installed": version()}))
    return info


def selfcheck() -> Dict[str, Any]:
    """Compare what Browser Use Master calls against the installed bsk. Reports drift, changes nothing."""
    if not find_bsk():
        return {"ok": False, "error": "bsk not installed", "hint": UPSTREAM_REPO}
    missing: Dict[str, List[str]] = {}
    for path, flags in REQUIRED.items():
        text = _help_text(path)
        if not text.strip():
            missing[path] = ["<subcommand missing>"]
            continue
        gone = [f for f in flags if not flag_supported(path, f)]
        if gone:
            missing[path] = gone
    st = status() or {}
    return {
        "ok": not missing,
        "bsk_version": version(),
        "daemon_running": bool(st),
        "browsers_connected": len(st.get("browsers") or []),
        "drift": missing,
        "hint": None if st.get("browsers") else connect_hint(),
    }


def main(argv: List[str]) -> int:
    cmd = argv[0] if argv else "status"
    if cmd == "status":
        out = {"bsk": find_bsk(), "version": version(), "browsers": connected_browsers()}
        if not out["browsers"]:
            out["hint"] = connect_hint()
    elif cmd == "hint":
        out = {"hint": connect_hint()}
    elif cmd == "selfcheck":
        out = selfcheck()
    elif cmd == "update":
        out = check_update(apply="--apply" in argv)
    else:
        print("usage: bsk_bridge.py {status|hint|selfcheck|update [--apply]}", file=sys.stderr)
        return 2
    print(json.dumps(out, indent=2))
    return 0 if out.get("ok", True) else 1


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main(sys.argv[1:]))
