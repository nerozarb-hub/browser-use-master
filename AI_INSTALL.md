# AI Automated Setup Guide (`AI_INSTALL.md`)

Follow these deterministic steps to install and verify **Browser Use Master v5.0**.

---

## Step 1 — Verify Prerequisites

- **Python `>= 3.11`** and **`uv`** (for `browser-use` CLI):
  ```bash
  uv tool install browser-use
  browser-use --doctor
  ```
- **Google Chrome / Chromium** running locally. On macOS, if Chrome prompts *"Allow remote debugging?"*, keep the command running and approve in a second shell via:
  ```bash
  browser-use mac-approve
  ```

---

## Step 2 — Install the Skill

Clone this repository directly into your agent skills directory:

- **Workspace Skills (Antigravity / Codex / Cursor)**:
  ```bash
  git clone https://github.com/nerozarb-hub/browser-use-master.git .agents/skills/browser-use-master
  ```
- **Global Antigravity Config**:
  ```bash
  git clone https://github.com/nerozarb-hub/browser-use-master.git ~/.gemini/config/skills/browser-use-master
  ```

---

## Step 3 — Run Security & Guardrail Self-Test

```bash
python3 -m unittest discover -s tests -v
```

Confirm all guardrail, redaction, and playbook isolation tests pass (`OK`).

---

## Step 4 — Optional Companion Engines

- **Mode B (`chrome-live` Signed-In Tab Sharing + 0-Token Live Preview)**:
  Install [chrome-live-for-antigravity](https://github.com/CHANPAJN/chrome-live-for-antigravity) if you want `Alt+Shift+L` one-key tab sharing, auto-collapsed background tab groups, and inline `ui://` screencast cards inside chat.
- **Mode C (`bsk` Tencent BrowserSkill)**:
  If `bsk` is installed, run `bsk status --json` before borrowing user tabs.
- **Mode D (Browser Use Cloud v4 Stealth Fleet)**:
  Get an API key at [cloud.browser-use.com](https://cloud.browser-use.com) and authenticate once:
  ```bash
  printf '%s' "$BROWSER_USE_API_KEY" | browser-use auth login --api-key-stdin
  ```
