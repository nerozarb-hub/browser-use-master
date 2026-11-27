# Reverse-Engineered Browser Use Cloud API (v4 Architecture)

This document details the reverse-engineered internal architecture, REST endpoints, WebSocket protocols, and data models of **Browser Use Cloud** (`cloud.browser-use.com` / `api.browser-use.com`).

---

## 1. System Architecture Overview

```
                      ┌──────────────────────────────────────┐
                      │    Browser Use Cloud Orchestrator    │
                      │       (FastAPI / Uvicorn / K8s)      │
                      └──────────────────┬───────────────────┘
                                         │
             ┌───────────────────────────┼───────────────────────────┐
             │                           │                           │
             ▼                           ▼                           ▼
   ┌───────────────────┐       ┌───────────────────┐       ┌───────────────────┐
   │  Agent Runner v4  │       │  Managed Browsers │       │ WebRTC / LiveView │
   │  (Autonomous LLM) │       │ (Stealth Chromium)│       │  Interactive Hub  │
   └─────────┬─────────┘       └─────────┬─────────┘       └─────────┬─────────┘
             │                           │                           │
             ▼                           ▼                           ▼
   Fast LLM Inference          Residential Egress          Low-latency Canvas
   (ChatBrowserUse ~800ms)     (Geo-Proxy Pool: US, UK)    WebSocket Stream
```

---

## 2. Authentication & Base URLs

- **API Base URL**: `https://api.browser-use.com/api/v4` (V2 and V3 supported for backward compatibility)
- **Web Dashboard**: `https://cloud.browser-use.com`
- **Required Header**:
  ```http
  X-Browser-Use-API-Key: bu_your_api_key_here
  Content-Type: application/json
  ```
- **CLI Authentication**:
  ```bash
  browser-use auth login
  # Or via stdin
  printf '%s' "$BROWSER_USE_API_KEY" | browser-use auth login --api-key-stdin
  browser-use auth status
  ```

---

## 3. Core REST API Endpoints

### 3.1 Managed Cloud Browsers (Direct CDP Fleet)

#### **Create Cloud Browser**
`POST /api/v4/browsers`

**Request Body:**
```json
{
  "cloud_profile_id": "optional-uuid-string",
  "cloud_proxy_country_code": "us",
  "cloud_timeout": 60,
  "enableRecording": true
}
```
- `cloud_proxy_country_code`: `us`, `uk`, `fr`, `it`, `jp`, `au`, `de`, `fi`, `ca`, `in`
- `cloud_timeout`: Timeout in minutes (1–15 for free tier, up to 240 for paid tier)
- `enableRecording`: Enables full video and trace capture viewable on cloud dashboard.

**Response Body:**
```json
{
  "id": "br_9f82a17c_4821",
  "status": "running",
  "liveUrl": "https://cloud.browser-use.com/live/br_9f82a17c_4821?token=...",
  "cdpUrl": "wss://api.browser-use.com/cdp/br_9f82a17c_4821?token=...",
  "timeoutAt": "2026-11-08T23:45:00Z",
  "startedAt": "2026-11-08T22:45:00Z",
  "finishedAt": null
}
```

#### **Stop Cloud Browser**
`PATCH /api/v4/browsers/{id}`

**Request Body:**
```json
{
  "action": "stop"
}
```

**Response Body:**
```json
{
  "id": "br_9f82a17c_4821",
  "status": "stopped",
  "finishedAt": "2026-11-08T22:52:14Z"
}
```

---

### 3.2 Hosted Agent Runs (v4 Agent)

#### **Create Agent Run**
`POST /api/v4/runs`

**Request Body:**
```json
{
  "task": "Navigate to https://example.com/pricing, extract all tier names, monthly costs, and feature lists.",
  "outputSchema": {
    "type": "object",
    "properties": {
      "tiers": {
        "type": "array",
        "items": {
          "type": "object",
          "properties": {
            "name": {"type": "string"},
            "price": {"type": "string"},
            "features": {"type": "array", "items": {"type": "string"}}
          },
          "required": ["name", "price"]
        }
      }
    }
  },
  "model": "browser-use-fast",
  "browserSettings": {
    "proxyCountry": "us",
    "stealth": true,
    "recordVideo": true
  },
  "maxCostUsd": 0.50
}
```

#### **Poll Run Status (Lightweight Fast Check)**
`GET /api/v4/runs/{run_id}/status`

**Response:**
```json
{
  "id": "run_01jcad892...",
  "status": "running", // "completed" | "failed" | "cancelled" | "running"
  "currentStep": 4,
  "costUsd": 0.042
}
```

#### **Retrieve Full Run Results**
`GET /api/v4/runs/{run_id}`

**Response:**
```json
{
  "id": "run_01jcad892...",
  "status": "completed",
  "output": {
    "tiers": [
      {"name": "Starter", "price": "$19/mo", "features": ["1 user", "Basic analytics"]},
      {"name": "Pro", "price": "$49/mo", "features": ["5 users", "Advanced analytics", "API access"]}
    ]
  },
  "trajectory": [
    {"step": 1, "action": "navigate", "url": "https://example.com"},
    {"step": 2, "action": "click", "ref": "@e4", "target": "Pricing Link"}
  ],
  "liveUrl": "https://cloud.browser-use.com/live/...",
  "recordingUrl": "https://cloud.browser-use.com/recordings/rec_01jcad...",
  "totalCostUsd": 0.086
}
```

#### **Interactive Session Queue (Mid-Run Intervention)**
`POST /api/v4/sessions/{session_id}/queue`

**Request Body:**
```json
{
  "text": "Click on the annual billing toggle first before extracting the prices.",
  "interrupt": false
}
```

---

## 4. Anti-Bot Stealth, Live Proxy Rotation & CAPTCHA Solver

Cloud browsers deploy a custom Chromium engine patch set plus live v4/v1.0 runtime controls:
1. `navigator.webdriver` is explicitly deleted from the prototype chain.
2. WebGL vendor strings spoof standard hardware (NVIDIA GeForce / Apple M-series).
3. AudioContext noise injection prevents audio-fingerprint correlation.
4. Canvas rendering introduces subtle non-deterministic pixel dithering.
5. **Built-in CAPTCHA Solver (`Browser(captcha_solver=True)` / `solve_captcha()`)**: Cloud browsers automatically solve common CAPTCHAs; agents wait for `solve_captcha()` instead of clicking challenges manually.
6. **Live Proxy Rotation (`rotate_proxy('us' | 'de')`)**: When hitting `403`/`429` or an IP block, `await browser.rotate_proxy('de')` swaps the exit IP mid-session while keeping all open tabs, cookies, and logins intact.
7. **Cloud Model Tiers & Cloud CDP URLs**:
   - Models: `bu-4.0-pro` (most capable), `bu-fast` (medium reasoning), `bu-ultrafast` (low-latency priority tier), `bu-smart`.
   - Cloud CDP format: `https://<id>.cdp.browser-use.com`.
   - Credential protection: pass `sensitive_data` and use `type_secret(name)` so secrets stay redacted from tool outputs and checkpoints.
