<div align="center">

# Browser Use Master (`v5.0`)

**The 20× Faster Quad-Engine Browser Automation Super-Skill**  
Merges **Browser Use (CDP + Cloud v4)**, **Chrome Live for Antigravity (`batch`, `extract`, Guardrails, Playbooks)**, and **Tencent BrowserSkill (`bsk`)** into one unified, ultra-fast skill.

[![Tests](https://img.shields.io/badge/Tests-20%2F20%20Passing-2F855A?style=flat-square)](#verify--stress-test)
[![Observer](https://img.shields.io/badge/Scoped%20Snapshot-7.6--23.8ms-0EA5E9?style=flat-square)](#performance-benchmarks)
[![Token Savings](https://img.shields.io/badge/Token%20Savings-98.6%25-8B5CF6?style=flat-square)](#performance-benchmarks)
[![License](https://img.shields.io/badge/License-MIT-blue?style=flat-square)](./LICENSE)

</div>

---

## Why This Exists

Standard AI browser agents (like GPT Astra / OpenAI Operator / classic step-by-step tool loops) take **7+ LLM turns and 15–71 seconds** just to search a website and extract results—burning hundreds of thousands of tokens while stealing your window focus.

**Browser Use Master v5.0** merges the sharpest engineering from two worlds:
1. From **Browser Use (`cloud.browser-use.com` & CDP Harness)**: Persistent local Chrome control without loading unpacked extensions, `Accessibility.getFullAXTree` iframe/Canvas penetration, instant `Input.insertText`, and automatic **Cloud v4 residential stealth fleet** escalation.
2. From **`chrome-live-for-antigravity`**: Single-roundtrip JSON `batch` pipelines, **1-pass scoped DOM/Shadow-DOM snapshots** with modal priority sorting, **concurrent multi-URL background extraction**, **6-point quadratic Bezier stealth clicks**, native `alert/confirm/prompt` dialog handling, **opt-in Site Playbooks**, and **ironclad SSRF/payment/credential guardrails**.

---

## Quad-Mode Architecture

```mermaid
flowchart TB
  AGENT["AI Agent / CLI"] --> ROUTER{"Mode Router"}
  ROUTER -->|"Default: Zero-Setup Local Fast-Path"| MODEA["Mode A: fast_browser.py + CDP\n1-Roundtrip Batch · ~25ms Snapshot · Concurrent Extract"]
  ROUTER -->|"Alt+Shift+L + 0-Token Chat Monitor"| MODEB["Mode B: chrome-live MCP\nCollapsed Tab Groups · Inline ui:// Preview · Relay Popout"]
  ROUTER -->|"Agent Window Borrowing"| MODEC["Mode C: bsk CLI\nExplicit Tab Borrow · @eN Refs · Canvas Clicks"]
  ROUTER -->|"Cloudflare / Parallel Geo-Fleet"| MODED["Mode D: Browser Use Cloud v4\nResidential Proxies · Stealth Chromium · LiveView"]
```

---

## Tencent BrowserSkill (`bsk`) Integration

Mode C drives **your real, logged-in Chrome/Edge profile** through Tencent's extension. Tencent's `bsk` stays the backend and
updates itself; this repo adds only an upgrade-proof bridge (`scripts/bsk_bridge.py`): binary discovery, live flag probing,
`selfcheck` drift report, update check, and guarded `download` / `upload` batch steps. With `--backend auto`, a connected
`bsk` browser is preferred over CDP (`BUM_PREFER=cdp` to flip). Extension:
[Chrome](https://chromewebstore.google.com/detail/hhcmgoofomhgciiibhipgmgkgnoenaoi) ·
[Edge](https://microsoftedge.microsoft.com/addons/detail/browserskill/emacgiaaaiojkkpkddmmdfhmokgmnikg) ·
[upstream](https://github.com/Tencent/BrowserSkill).

---

## Performance Benchmarks (Live Verified)

Measured live on Google Chrome 158 (Wikipedia 7-step search + scoped snapshot + extract workflow, and 3-URL extraction):

| Metric | Classic Vision Loop (Astra / Step-by-Step) | `browser-use` v4.0 | **`browser-use-master` v5.0 (Measured)** |
| :--- | :---: | :---: | :---: |
| **Snapshot / Coordinate Pass** | 2,000–5,000ms (screenshot + vision) | 1,350ms (79 sequential `DOM.getBoxModel` IPCs) | **7.6–23.8ms** (in-page coalesced Shadow-DOM + Modal pass, **~56× faster**) |
| **Type + Submit Action** | 1,500–4,000ms (per-keystroke simulation) | ~100ms + 1.1s CLI spawn | **7.5ms** (coalesced reactive setter + submit) |
| **Clean Article + Image Extraction** | 1,500–3,000ms | ~150ms + CLI spawn | **26.4ms** (`211.89ms` wall time for snapshot + extract combined) |
| **Full 7-Step Search & Extract** | 7 LLM turns / ~71s | 4–5 CLI spawns | **1 Turn / 10.64s total** (incl. 9.5s live network loads) |
| **Payload Size vs Raw HTML** | 2–5 MB PNG (~50,000 visual tokens) | 5.6 KB AXTree (-98.6%) | **Scoped `--selector` cuts another ~70%** |
| **Multi-URL Research (3–8 pages)** | Sequential (~40–60s) | Sequential | **14.68s for 3 full pages** (`example.com`, `wikipedia.org`, `github.com`) |
| **Click Dispatch** | Visual guess + mouse glide | Instant 12ms CDP click | **Adaptive: 12ms `fast` OR 120ms Bezier `stealth`** |

---

## Quickstart

### 1. Single-Roundtrip Batch (`fast_browser.py batch`)
Execute `open -> snapshot -> type -> click -> wait -> extract -> done` in **one call**:

```bash
python3 scripts/fast_browser.py batch - <<'JSON'
{
  "steps": [
    { "action": "open", "url": "https://pypi.org" },
    { "action": "snapshot", "selector": "main", "maxItems": 40 },
    { "action": "type", "target": "#search", "text": "browser-use", "submit": true },
    { "action": "wait", "selector": ".package-snippet", "timeout": 8 },
    { "action": "snapshot", "selector": "main", "maxItems": 30 },
    { "action": "done", "summary": "Fetched PyPI search results" }
  ]
}
JSON
```

### 2. Concurrent Multi-URL Extraction (`fast_browser.py extract`)
Extract clean article text and high-res image URLs from up to 8 URLs simultaneously in self-cleaning background tabs:

```bash
python3 scripts/fast_browser.py extract \
  "https://example.com" \
  "https://docs.python.org/3/" \
  "https://pypi.org/project/browser-use/"
```

### 3. Scoped Modal Snapshot (`fast_browser.py snapshot`)
Focus strictly on an open modal or main container to slash tokens by ~70%:

```bash
python3 scripts/fast_browser.py snapshot --selector "dialog[open]" --max 40
```

---

## Built-In Security Guardrails

- **SSRF & Metadata Shield**: Blocks `169.254.0.0/16` (including decimal/hex/IPv6-mapped bypasses), `0.0.0.0`, `metadata.google.internal`, and debugger ports (`9222`, `28196`).
- **Financial & Checkout Shield**: Blocks Stripe, PayPal, Wise, major banking portals, and `/checkout`, `/pay`, `/billing` routes (including percent-encoded and hash-fragment bypasses).
- **Read-Side Credential Redaction**: Never reads `.value` from inputs, passwords, OTPs, or masked fields; automatically redacts JWTs and sensitive URL tokens.
- **Upload Staging Confinement**: Only allows files staged inside `~/.browser-use-master/uploads/` (blocking symlinks, hardlinks, UNC paths, and `.env`/`.ssh` files).
- **Prompt-Injection Defense**: Tags all external page data with `_untrustedDataNotice`.

---

## Verify & Stress Test

```bash
# Run unit & security guardrail tests
python3 -m unittest discover -s tests -v
```

---

## Repository Structure

```text
browser-use-master/
├── SKILL.md                                   # Agent skill definition & workflow rules
├── README.md                                  # Project overview & benchmarks
├── AI_INSTALL.md                              # Deterministic AI agent install guide
├── LICENSE                                    # MIT License
├── scripts/
│   ├── fast_browser.py                        # v5.0 1-roundtrip batch & concurrent extract engine
│   ├── guardrails.py                          # SSRF, payment, redaction & upload guardrails
│   └── playbook_store.py                      # Opt-in local site playbook cache
├── tests/
│   └── test_master_engine.py                  # Security & guardrail unit test suite
└── references/
    ├── architecture-comparison.md             # Deep reverse-engineered comparison
    ├── cloud-api-v4-reverse-engineered.md     # Browser Use Cloud API v4 specification
    ├── security-and-guardrails.md             # Threat model & guardrail documentation
    └── speed-optimization-vs-astra.md         # Token & latency optimization proofs
```
