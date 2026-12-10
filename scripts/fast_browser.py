#!/usr/bin/env python3
"""
Browser Use Master v5.0 — Hyper-Speed Quad-Engine Automation Runtime
Merges:
  1. Browser Use CDP Daemon & Cloud v4 Architecture (AXTree, Compositor Clicks, Cloud Stealth)
  2. Chrome Live for Antigravity Patterns (1-Roundtrip Batch, Concurrent Extract, Scoped Modal Snapshots,
     Quadratic Bezier Stealth Clicks, Native Dialog Handling, Playbooks & Ironclad Guardrails)
  3. Tencent BrowserSkill (`bsk`) Agent Window Auto-Fallback when Chrome extension bridge is connected.

Zero external Python dependencies required when operating via `bsk`; auto-uses `browser_harness` CDP when present.
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from guardrails import (
    evaluate_upload_file_safety,
    evaluate_url_safety,
    redact_url_for_audit,
    redact_urls_in_text,
    wrap_untrusted_content,
)
from playbook_store import lookup_playbook
import bsk_bridge as _bsk_bridge

_HAS_HARNESS = False
try:
    from browser_harness import admin as _bh_admin
    from browser_harness import helpers as _bh
    _HAS_HARNESS = True
except Exception:
    _bh = None
    _bh_admin = None

DEFAULT_HARNESS_PYTHON = "/Users/hamsa/.local/share/uv/tools/browser-use/bin/python"

# Single-pass Shadow DOM + display:contents + Modal-Priority + Read-Side Redacted Snapshot JS
_SCOPED_SNAPSHOT_JS = r"""
((opts) => {
  const limit = Math.min(200, Math.max(10, Number(opts.maxItems || 80)));
  const customScopeSel = opts.selector ? String(opts.selector).trim() : '';
  const SELECTORS = 'a[href], button, input, textarea, select, [role="button"], [role="link"], [role="textbox"], [role="searchbox"], [role="combobox"], [role="checkbox"], [role="radio"], [role="switch"], [role="tab"], [role="menuitem"], [role="option"], [contenteditable]:not([contenteditable="false"]), summary, [tabindex]:not([tabindex="-1"])';

  const getOpenShadow = (n) => {
    try { return n && n.shadowRoot && typeof n.shadowRoot.querySelectorAll === 'function' ? n.shadowRoot : null; }
    catch { return null; }
  };

  function queryScopeDeep(root, sel, depth = 0) {
    if (!root || depth > 6) return null;
    try {
      const hit = root.querySelector(sel);
      if (hit) return hit;
    } catch { return null; }
    for (const el of root.querySelectorAll('*')) {
      const sr = getOpenShadow(el);
      if (sr) {
        const hit = queryScopeDeep(sr, sel, depth + 1);
        if (hit) return hit;
      }
    }
    return null;
  }

  function collectDeep(root, sel, depth = 0, acc = []) {
    if (!root || depth > 6 || acc.length >= 1500) return acc;
    try {
      for (const el of root.querySelectorAll(sel)) {
        acc.push(el);
        if (acc.length >= 1500) return acc;
      }
    } catch {}
    for (const el of root.querySelectorAll('*')) {
      const sr = getOpenShadow(el);
      if (sr) collectDeep(sr, sel, depth + 1, acc);
      if (acc.length >= 1500) break;
    }
    return acc;
  }

  const visCache = new WeakMap();
  const isSingleVisible = (el) => {
    if (!(el instanceof Element)) return true;
    if (visCache.has(el)) return visCache.get(el);
    const cs = getComputedStyle(el);
    const fSize = parseFloat(cs.fontSize);
    const clipP = String(cs.clipPath || '').trim().toLowerCase();
    let ok = cs.display !== 'none' && cs.visibility !== 'hidden' && cs.visibility !== 'collapse' && cs.opacity !== '0'
      && cs.contentVisibility !== 'hidden' && !(Number.isFinite(fSize) && fSize < 1)
      && clipP !== 'inset(100%)' && clipP !== 'inset(50%)';
    if (ok && cs.display !== 'contents' && typeof el.checkVisibility === 'function') {
      ok = el.checkVisibility({ checkVisibilityCSS: true, checkOpacity: true });
    }
    visCache.set(el, ok);
    return ok;
  };

  const isFlatVisible = (startEl) => {
    let cur = startEl;
    const seen = new Set();
    while (cur && !seen.has(cur)) {
      seen.add(cur);
      if (!isSingleVisible(cur)) return false;
      const sl = cur.assignedSlot;
      if (sl) { cur = sl; continue; }
      const rn = cur.getRootNode ? cur.getRootNode() : null;
      cur = cur.parentElement || (rn && rn.host ? rn.host : null);
    }
    return true;
  };

  const isPriorityOverlay = (el) => {
    if (el.closest && el.closest('dialog[open], [role="dialog"], [aria-modal="true"], [role="alertdialog"]')) return true;
    if (el.closest && el.closest('header, nav, [role="navigation"], [role="banner"]')) return false;
    let cur = el;
    while (cur && cur !== document.body && cur !== document.documentElement) {
      if (cur instanceof Element && getComputedStyle(cur).position === 'fixed') return true;
      cur = cur.parentElement;
    }
    return false;
  };

  const isBotChallenge =
    /^(?:Just a moment|Client Challenge|Attention Required! \| Cloudflare|Checking your browser)/i.test((document.title || '').trim()) ||
    Boolean(document.querySelector('#challenge-running, #cf-challenge-running, iframe[src*="challenges.cloudflare.com"]'));

  const scopeRoot = customScopeSel ? queryScopeDeep(document, customScopeSel) : null;
  if (customScopeSel && !scopeRoot) {
    return {
      title: document.title,
      url: location.href,
      botChallenge: isBotChallenge,
      elements: [],
      alerts: ['Scoped container not found: ' + customScopeSel],
      excerpt: ''
    };
  }

  const raw = collectDeep(scopeRoot || document, SELECTORS);
  const visible = [];
  for (const node of raw) {
    if (visible.length >= 800) break;
    if (!isFlatVisible(node)) continue;
    const rect = node.getBoundingClientRect();
    if (rect.width < 4 || rect.height < 4) continue;
    visible.push({ node, rect });
  }

  let chosen = visible;
  if (!scopeRoot && visible.length > limit) {
    const prio = [];
    const reg = [];
    for (const item of visible) {
      if (isPriorityOverlay(item.node)) prio.push(item);
      else reg.push(item);
    }
    chosen = prio.length > 0 && prio.length < limit
      ? [...reg.slice(0, limit - prio.length), ...prio]
      : (prio.length >= limit ? prio.slice(0, limit) : visible.slice(0, limit));
  } else {
    chosen = visible.slice(0, limit);
  }

  const elements = [];
  for (let i = 0; i < chosen.length; i++) {
    const { node, rect } = chosen[i];
    node.setAttribute('data-bum-idx', String(i));
    const tag = node.tagName.toLowerCase();
    const role = (node.getAttribute('role') || '').toLowerCase() || tag;
    const inputType = tag === 'input' ? String(node.type || 'text').toLowerCase() : '';
    const autoAttr = String(node.getAttribute('autocomplete') || '').toLowerCase();
    const tSec = String(getComputedStyle(node).webkitTextSecurity || '').toLowerCase();
    const isSensitive = inputType === 'password' || (tSec && tSec !== 'none') || /password|one-time-code|cc-/.test(autoAttr);
    const isBtnInput = tag === 'input' && /^(?:button|submit|reset)$/i.test(inputType);
    const isUserField = (tag === 'input' && !isBtnInput) || tag === 'textarea' || tag === 'select' || node.isContentEditable || /^(?:textbox|searchbox|combobox|spinbutton)$/.test(role);

    let label = node.getAttribute('aria-label') || node.getAttribute('placeholder') || '';
    if (!label && !isUserField && !isSensitive) {
      label = (node.innerText || node.textContent || '').replace(/\s+/g, ' ').trim();
    }
    if (!label && isBtnInput) label = node.value || '';
    if (!label) label = node.getAttribute('title') || (isSensitive ? '(password)' : '');
    label = String(label).replace(/\s+/g, ' ').trim().slice(0, 90);

    const flags = [];
    if (node.disabled || node.getAttribute('aria-disabled') === 'true') flags.push('DISABLED');
    if (node.checked || node.getAttribute('aria-checked') === 'true') flags.push('checked');
    if (node.selected || node.getAttribute('aria-selected') === 'true') flags.push('selected');
    const exp = node.getAttribute('aria-expanded');
    if (exp === 'true' || exp === 'false') flags.push('expanded=' + exp);

    let selector = `[data-bum-idx="${i}"]`;
    const testId = node.getAttribute('data-testid');
    if (!isSensitive && testId && /^[\w.:-]{1,64}$/.test(testId)) selector = `[data-testid="${testId}"]`;
    else if (!isSensitive && node.id && /^[a-zA-Z][\w-]{1,48}$/.test(node.id) && !/\d{4,}/.test(node.id)) selector = `#${node.id}`;

    elements.push({
      idx: i,
      role,
      tag,
      label,
      selector,
      x: Math.round((rect.left + rect.width / 2) * 10) / 10,
      y: Math.round((rect.top + rect.height / 2) * 10) / 10,
      ...(flags.length ? { flags } : {})
    });
  }

  const alerts = [];
  for (const al of document.querySelectorAll('[role="alert"], [aria-live="assertive"], .error, .alert-danger')) {
    if (!isFlatVisible(al)) continue;
    const t = (al.innerText || '').replace(/\s+/g, ' ').trim();
    if (t) alerts.push(t.slice(0, 140));
    if (alerts.length >= 5) break;
  }

  const excerptRoot = scopeRoot || document.querySelector('main, [role="main"]') || document.body;
  const excerpt = excerptRoot ? (excerptRoot.innerText || '').replace(/\s+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim().slice(0, 2500) : '';

  return {
    title: document.title,
    url: location.href,
    botChallenge: isBotChallenge,
    elements,
    alerts,
    excerpt
  };
})
"""

_CLEAN_EXTRACT_JS = r"""
((scrollSteps) => {
  return (async () => {
    const isBotChallenge =
      /^(?:Just a moment|Client Challenge|Attention Required! \| Cloudflare|Checking your browser)/i.test((document.title || '').trim()) ||
      Boolean(document.querySelector('#challenge-running, #cf-challenge-running, iframe[src*="challenges.cloudflare.com"]'));

    if (!isBotChallenge) {
      for (let i = 0; i < Math.min(5, Math.max(0, Number(scrollSteps || 0))); i++) {
        window.scrollBy(0, Math.round(window.innerHeight * 0.85));
        await new Promise((r) => setTimeout(r, 250));
      }
    }

    const SKIP_CLOSEST = 'style, script, noscript, template, textarea, select, input, [contenteditable]:not([contenteditable="false"]), [role="textbox"], .CodeMirror, .cm-editor, .monaco-editor, [hidden], [aria-hidden="true"]';
    const getOpenShadow = (n) => {
      try { return n && n.shadowRoot && typeof n.shadowRoot.querySelectorAll === 'function' ? n.shadowRoot : null; }
      catch { return null; }
    };

    const collectVisibleText = (root, maxChars) => {
      if (!root) return '';
      const parts = [];
      let acc = 0;
      const queue = [root];
      const seen = new Set();
      while (queue.length > 0 && acc < maxChars) {
        const curRoot = queue.shift();
        if (!curRoot || seen.has(curRoot)) continue;
        seen.add(curRoot);
        if (typeof curRoot.querySelectorAll === 'function' && seen.size <= 64) {
          for (const el of curRoot.querySelectorAll('*')) {
            const sr = getOpenShadow(el);
            if (sr && !seen.has(sr)) queue.push(sr);
          }
        }
        const tw = document.createTreeWalker(curRoot, NodeFilter.SHOW_TEXT);
        let tn;
        while ((tn = tw.nextNode())) {
          const par = tn.assignedSlot || tn.parentElement;
          if (!par) continue;
          if (par.closest && par.closest(SKIP_CLOSEST)) continue;
          const cs = getComputedStyle(par);
          if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') continue;
          const txt = (tn.nodeValue || '').trim();
          if (!txt) continue;
          parts.push(txt);
          acc += txt.length + 1;
          if (acc >= maxChars) break;
        }
      }
      return parts.join(' ').replace(/[ \t]{2,}/g, ' ').trim();
    };

    let bestText = '';
    for (const m of document.querySelectorAll('main, [role="main"]')) {
      const t = collectVisibleText(m, 20000);
      if (t.length > bestText.length) bestText = t;
    }
    if (bestText.length < 160) {
      const arts = document.querySelectorAll('article');
      if (arts.length === 1) {
        const t = collectVisibleText(arts[0], 20000);
        if (t.length > bestText.length) bestText = t;
      }
    }
    if (bestText.length < 160 && document.body) {
      const t = collectVisibleText(document.body, 20000);
      if (t.length > bestText.length) bestText = t;
    }

    const imgs = new Set();
    for (const img of document.querySelectorAll('img')) {
      const src = img.currentSrc || img.src || '';
      if (/^https?:\/\//i.test(src) && (img.naturalWidth >= 280 || img.width >= 280)) imgs.add(src);
    }

    return {
      title: document.title,
      finalUrl: location.href,
      ...(isBotChallenge ? { botChallenge: true, challengeHint: 'Anti-bot challenge detected; escalate to Cloud v4 or human relay.' } : {}),
      text: bestText.slice(0, 18000),
      images: Array.from(imgs).slice(0, 24)
    };
  })();
})
"""


def _assert_safe_url(url: str) -> None:
    res = evaluate_url_safety(url)
    if not res["allowed"]:
        raise RuntimeError(f"[GUARDRAIL:{res['code']}] {res['reason']}")


def _bsk_available() -> bool:
    return bool(_bsk_bridge.connected_browsers())


def _select_backend(requested: str = "auto") -> str:
    """auto: a connected bsk browser (your real, logged-in profile) wins; CDP is the fallback.
    Set BUM_PREFER=cdp to flip the order. An explicit --backend is always honoured."""
    if requested == "cdp":
        return "cdp"
    if requested == "bsk":
        if not _bsk_available():
            raise RuntimeError(_bsk_bridge.connect_hint())
        return "bsk"
    prefer = os.environ.get("BUM_PREFER", "bsk").lower()
    order = ["cdp", "bsk"] if prefer == "cdp" else ["bsk", "cdp"]
    for be in order:
        if be == "bsk" and _bsk_available():
            return "bsk"
        if be == "cdp" and _HAS_HARNESS:
            try:
                _bh_admin.ensure_daemon()
                return "cdp"
            except Exception:
                pass
    raise RuntimeError("No live browser backend found. " + _bsk_bridge.connect_hint())


# ---------------------------------------------------------------------------
# Backend 1: Direct CDP (`browser_harness`) Helpers
# ---------------------------------------------------------------------------

def _handle_open_dialog_if_any(accept: Optional[bool], prompt_text: Optional[str]) -> Optional[Dict[str, Any]]:
    if accept is None:
        return None
    try:
        info = _bh.page_info()
        if isinstance(info, dict) and "dialog" in info:
            dlg = info["dialog"]
            params: Dict[str, Any] = {"accept": bool(accept)}
            if accept and prompt_text is not None:
                params["promptText"] = str(prompt_text)
            _bh.cdp("Page.handleJavaScriptDialog", **params)
            return {"handledDialog": dlg}
    except Exception:
        pass
    return None


def _stealth_bezier_click(x: float, y: float, start_x: float = 120.0, start_y: float = 120.0) -> None:
    ctrl_x = (start_x + x) / 2.0 + (random.random() - 0.5) * 28.0
    ctrl_y = (start_y + y) / 2.0 - (10.0 + random.random() * 18.0)
    schedule = [(0.1819, 0.009), (0.3826, 0.010), (0.5877, 0.012), (0.7661, 0.015), (0.9000, 0.019), (1.0000, 0.022)]
    for t_val, wait_s in schedule:
        inv = 1.0 - t_val
        mx = round((inv * inv * start_x + 2 * inv * t_val * ctrl_x + t_val * t_val * x) * 10) / 10
        my = round((inv * inv * start_y + 2 * inv * t_val * ctrl_y + t_val * t_val * y) * 10) / 10
        _bh.cdp("Input.dispatchMouseEvent", type="mouseMoved", x=mx, y=my)
        time.sleep(wait_s + random.uniform(0.0, 0.006))
    _bh.cdp("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=1)
    time.sleep(random.uniform(0.045, 0.098))
    _bh.cdp("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", buttons=0, clickCount=1)


def _fast_click_xy(x: float, y: float, clicks: int = 1) -> None:
    _bh.cdp("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", buttons=1, clickCount=clicks)
    _bh.cdp("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", buttons=0, clickCount=clicks)


def _resolve_target_xy_cdp(target: Union[int, str], last_elements: List[Dict[str, Any]]) -> tuple[float, float, str]:
    if isinstance(target, int):
        for el in last_elements:
            if el.get("idx") == target:
                return float(el["x"]), float(el["y"]), el.get("selector", "")
        res = _bh.js(f"""(() => {{
            const e = document.querySelector('[data-bum-idx="{target}"]');
            if (!e) return null;
            e.scrollIntoView({{block:'center', inline:'center'}});
            const r = e.getBoundingClientRect();
            return {{x: r.left + r.width/2, y: r.top + r.height/2}};
        }})()""")
        if res:
            return float(res["x"]), float(res["y"]), f'[data-bum-idx="{target}"]'
        raise RuntimeError(f"Element index [{target}] not found on page")

    target_str = str(target).strip()
    res = _bh.js(f"""(() => {{
        let e = null;
        try {{ e = document.querySelector({json.dumps(target_str)}); }} catch {{}}
        if (!e) {{
            const needle = {json.dumps(target_str.lower())};
            for (const cand of document.querySelectorAll('a,button,input,textarea,select,[role="button"],[role="link"]')) {{
                const txt = (cand.innerText || cand.getAttribute('aria-label') || cand.getAttribute('placeholder') || '').trim().toLowerCase();
                if (txt && txt.includes(needle)) {{ e = cand; break; }}
            }}
        }}
        if (!e) return null;
        e.scrollIntoView({{block:'center', inline:'center'}});
        const r = e.getBoundingClientRect();
        return {{x: r.left + r.width/2, y: r.top + r.height/2}};
    }})()""")
    if res:
        return float(res["x"]), float(res["y"]), target_str

    nodes = _bh.cdp("Accessibility.getFullAXTree").get("nodes", [])
    needle = target_str.lower()
    for n in nodes:
        name = (n.get("name", {}).get("value") or "").lower()
        bid = n.get("backendDOMNodeId")
        if needle in name and bid:
            box = _bh.cdp("DOM.getBoxModel", backendNodeId=bid).get("model", {}).get("content", [])
            if len(box) >= 8:
                return sum(box[0::2]) / 4.0, sum(box[1::2]) / 4.0, target_str
    raise RuntimeError(f"Target not found: {target!r}")


# ---------------------------------------------------------------------------
# Backend 2: BSK (`bsk` Agent Window) Helpers
# ---------------------------------------------------------------------------

def _bsk_cmd(args: List[str], timeout: int = 30) -> Dict[str, Any]:
    proc = subprocess.run([_bsk_bridge.find_bsk() or "bsk", *args], text=True, capture_output=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"bsk {' '.join(args[:2])} failed: {proc.stderr.strip() or proc.stdout.strip()}")
    txt = proc.stdout.strip()
    if not txt:
        return {}
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        return {"raw": txt}


def _bsk_eval(
    session_id: str,
    expr: str,
    tab_id: Optional[str] = None,
    context_id: Optional[str] = None,
    observation_id: Optional[str] = None,
) -> Any:
    args = ["evaluate", expr, "--session", session_id, "--json"]
    if tab_id:
        args.extend(["--tab-id", str(tab_id)])
    if context_id:
        args.extend(["--context", str(context_id)])
    if observation_id:
        args.extend(["--observation", str(observation_id)])
    else:
        args.append("--unverified")
    res = _bsk_cmd(args)
    if isinstance(res, dict):
        if res.get("ok") is False:
            raise RuntimeError(res.get("error") or str(res))
        return res.get("value", res.get("result", res))
    return res


def _bsk_sync(session_id: str, tab_id: Optional[str] = None) -> Dict[str, Any]:
    args = ["cooperate", "sync", "--session", session_id, "--settle", "--json"]
    if tab_id:
        args.extend(["--tab-id", str(tab_id)])
    return _bsk_cmd(args)


def _run_batch_bsk(steps: List[Dict[str, Any]], tab_id: Optional[str] = None) -> Dict[str, Any]:
    t_start = time.perf_counter()
    for step in steps:
        if step.get("url"):
            _assert_safe_url(str(step["url"]).strip())
    sess = _bsk_cmd(_bsk_bridge.session_start_args())
    sid = sess["session_id"]
    cur_tab: Optional[str] = str(tab_id) if tab_id else None
    ctx_id: Optional[str] = None
    obs_id: Optional[str] = None
    has_navigated_initial = False
    last_elements: List[Dict[str, Any]] = []
    step_results: List[Dict[str, Any]] = []
    final_snapshot: Optional[Dict[str, Any]] = None

    def _sync_state(target_tab: Optional[str] = None) -> Dict[str, Any]:
        nonlocal ctx_id, obs_id, cur_tab
        last_err: Optional[Exception] = None
        for _ in range(4):
            try:
                s = _bsk_sync(sid, target_tab or cur_tab)
                ctx_id = s.get("context_id") or ctx_id
                obs_id = s.get("observation_id") or (s.get("observation") or {}).get("observation_id") or obs_id
                if s.get("tab_id"):
                    cur_tab = str(s["tab_id"])
                return s
            except Exception as exc:
                last_err = exc
                time.sleep(0.2)
        raise last_err  # type: ignore[misc]

    def _wait_ready(target_tab: Optional[str], timeout_s: float = 10.0) -> None:
        _sync_state(target_tab)
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            try:
                st = _bsk_eval(sid, "document.readyState", target_tab, ctx_id, obs_id)
                if st in {"interactive", "complete"}:
                    return
            except Exception:
                _sync_state(target_tab)
            time.sleep(0.1)

    _COALESCE_FAST_JS = r"""
((subSteps) => {
  return (async () => {
    const outResults = [];
    for (const st of subSteps) {
      const t0 = performance.now();
      const act = st.action;
      let res = {};
      if (act === 'snapshot') {
        res = (_SNAP_FN)({selector: st.selector || null, maxItems: st.maxItems || 80});
      } else if (act === 'type') {
        const tgt = st.target;
        const sel = typeof tgt === 'number' ? `[data-bum-idx="${tgt}"]` : String(tgt);
        const e = document.querySelector(sel);
        if (!e) throw new Error('Type target not found: ' + sel + ' (title=' + document.title + ', url=' + location.href + ')');
        e.focus();
        const proto = e.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
        const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
        const val = String(st.text || '');
        if (setter) setter.call(e, val);
        else e.value = val;
        e.dispatchEvent(new Event('input', {bubbles: true}));
        e.dispatchEvent(new Event('change', {bubbles: true}));
        if (st.submit) {
          if (e.form) e.form.requestSubmit();
          else e.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', keyCode: 13, bubbles: true}));
        }
        res = {typedLength: val.length, submitted: Boolean(st.submit), backend: 'bsk-coalesced'};
      } else if (act === 'click') {
        const tgt = st.target;
        const sel = typeof tgt === 'number' ? `[data-bum-idx="${tgt}"]` : String(tgt);
        let e = null;
        try { e = document.querySelector(sel); } catch {}
        if (!e) {
          const needle = String(tgt).toLowerCase();
          for (const c of document.querySelectorAll('a,button,input,textarea,select,[role="button"],[role="link"]')) {
            const t = (c.innerText || c.getAttribute('aria-label') || '').trim().toLowerCase();
            if (t && t.includes(needle)) { e = c; break; }
          }
        }
        if (!e) throw new Error('Click target not found: ' + String(tgt));
        e.scrollIntoView({block: 'center', inline: 'center'});
        e.click();
        res = {clicked: tgt, selector: sel, backend: 'bsk-coalesced'};
      } else if (act === 'scroll') {
        const dir = String(st.direction || 'down').toLowerCase();
        const amt = Number(st.amount || 600);
        if (dir === 'top') window.scrollTo(0, 0);
        else if (dir === 'bottom') window.scrollTo(0, document.documentElement.scrollHeight);
        else window.scrollBy(0, dir === 'down' ? amt : -amt);
        res = {scrolled: dir, amount: amt};
      } else if (act === 'extract') {
        res = await (_EXT_FN)(Number(st.scrollSteps || 0));
      }
      outResults.push({action: act, ms: Math.round((performance.now() - t0) * 100) / 100, result: res});
    }
    return outResults;
  })();
})
"""

    def _is_coalesceable(st: Dict[str, Any]) -> bool:
        a = str(st.get("action") or "").strip().lower()
        if a in {"snapshot", "extract", "scroll"}:
            return True
        if a in {"type", "click"}:
            return not bool(st.get("stealth", False)) and st.get("acceptDialog") is None
        return False

    try:
        idx = 0
        while idx < len(steps):
            # Coalesce contiguous in-page fast DOM actions into ONE single evaluate call (up to 70x faster!)
            if _is_coalesceable(steps[idx]):
                group = []
                start_idx = idx
                while idx < len(steps) and _is_coalesceable(steps[idx]):
                    group.append(steps[idx])
                    idx += 1
                if len(group) >= 1:
                    t_grp = time.perf_counter()
                    if not ctx_id:
                        _sync_state(cur_tab)
                    js_bundle = (
                        _COALESCE_FAST_JS
                        .replace("_SNAP_FN", _SCOPED_SNAPSHOT_JS)
                        .replace("_EXT_FN", _CLEAN_EXTRACT_JS)
                    )
                    batch_out = None
                    for attempt in range(2):
                        try:
                            batch_out = _bsk_eval(sid, f"({js_bundle})({json.dumps(group)})", cur_tab, ctx_id, None)
                            break
                        except Exception:
                            if attempt == 1:
                                raise
                            _sync_state(cur_tab)
                    wall_ms = round((time.perf_counter() - t_grp) * 1000, 2)
                    for g_i, item in enumerate(batch_out or []):
                        act = item["action"]
                        res = item["result"]
                        if act == "snapshot" and isinstance(res, dict):
                            if res.get("url"):
                                _assert_safe_url(res["url"])
                                res["url"] = redact_url_for_audit(res["url"])
                            if res.get("excerpt"):
                                res["excerpt"] = redact_urls_in_text(res["excerpt"])
                            snap = wrap_untrusted_content(res)
                            last_elements = snap.get("elements", [])
                            final_snapshot = snap
                            res_summary = {"elementCount": len(last_elements), "title": snap.get("title", ""), "botChallenge": snap.get("botChallenge", False)}
                        elif act == "extract" and isinstance(res, dict):
                            if res.get("finalUrl"):
                                _assert_safe_url(res["finalUrl"])
                                res["finalUrl"] = redact_url_for_audit(res["finalUrl"])
                            if res.get("text"):
                                res["text"] = redact_urls_in_text(res["text"])
                            res_summary = wrap_untrusted_content(res)
                        else:
                            res_summary = res
                        step_results.append({
                            "step": start_idx + g_i,
                            "action": act,
                            "ms": item.get("ms", 0),
                            "coalescedWallMs": wall_ms if g_i == 0 else None,
                            "result": res_summary,
                        })
                    continue

            step = steps[idx]
            action = str(step.get("action") or "").strip().lower()
            t_step = time.perf_counter()
            out: Dict[str, Any] = {}

            if action == "open":
                url = str(step["url"]).strip()
                _assert_safe_url(url)
                if not has_navigated_initial and not cur_tab:
                    nav = _bsk_cmd(["navigate", url, "--session", sid, "--wait-until", "domcontentloaded", "--timeout", "20s", "--json"])
                    has_navigated_initial = True
                    cur_tab = str(nav.get("tab_id") or "") or cur_tab
                else:
                    if not ctx_id:
                        _sync_state(cur_tab)
                    cr_args = ["tab", "create", "--url", url, "--no-active", "--session", sid, "--json"]
                    if ctx_id:
                        cr_args.extend(["--context", ctx_id])
                    if obs_id:
                        cr_args.extend(["--observation", obs_id])
                    cr = _bsk_cmd(cr_args)
                    cur_tab = str(cr.get("tab_id") or "") or cur_tab
                if step.get("wait", True):
                    _wait_ready(cur_tab, float(step.get("timeout", 10.0)))
                else:
                    _sync_state(cur_tab)
                pb = lookup_playbook(url)
                out = {"tabId": cur_tab, "url": redact_url_for_audit(url), **({"playbook": pb} if pb else {})}

            elif action == "navigate":
                url = str(step["url"]).strip()
                _assert_safe_url(url)
                if not ctx_id:
                    _sync_state(cur_tab)
                args = ["navigate", url, "--session", sid, "--wait-until", "domcontentloaded", "--timeout", "20s", "--json"]
                if cur_tab:
                    args.extend(["--tab-id", cur_tab])
                if ctx_id:
                    args.extend(["--context", ctx_id])
                nav = _bsk_cmd(args)
                cur_tab = str(nav.get("tab_id") or cur_tab or "")
                if step.get("wait", True):
                    _wait_ready(cur_tab, float(step.get("timeout", 10.0)))
                else:
                    _sync_state(cur_tab)
                out = {"url": redact_url_for_audit(url)}

            elif action == "wait":
                if step.get("selector"):
                    sel = json.dumps(str(step["selector"]))
                    deadline = time.time() + float(step.get("timeout", 10.0))
                    found = False
                    while time.time() < deadline:
                        try:
                            if not ctx_id:
                                _sync_state(cur_tab)
                            if _bsk_eval(sid, f"Boolean(document.querySelector({sel}))", cur_tab, ctx_id, None):
                                found = True
                                break
                        except Exception:
                            try:
                                _sync_state(cur_tab)
                            except Exception:
                                pass
                        time.sleep(0.2)
                    out = {"selector": step["selector"], "found": found}
                else:
                    ms = min(15000, max(0, int(step.get("ms", 300))))
                    time.sleep(ms / 1000.0)
                    out = {"waitedMs": ms}

            elif action == "snapshot":
                _sync_state(cur_tab)
                expr = f"({_SCOPED_SNAPSHOT_JS})({json.dumps({'selector': step.get('selector'), 'maxItems': int(step.get('maxItems', 80))})})"
                raw = _bsk_eval(sid, expr, cur_tab, ctx_id, obs_id)
                if not isinstance(raw, dict):
                    raw = {"title": "", "url": "", "elements": [], "alerts": [], "excerpt": ""}
                if raw.get("url"):
                    _assert_safe_url(raw["url"])
                    raw["url"] = redact_url_for_audit(raw["url"])
                if raw.get("excerpt"):
                    raw["excerpt"] = redact_urls_in_text(raw["excerpt"])
                snap = wrap_untrusted_content(raw)
                last_elements = snap.get("elements", [])
                final_snapshot = snap
                out = {"elementCount": len(last_elements), "title": snap.get("title", ""), "botChallenge": snap.get("botChallenge", False)}

            elif action == "click":
                tgt = step["target"]
                use_stealth = bool(step.get("stealth", False))
                sel = f'[data-bum-idx="{tgt}"]' if isinstance(tgt, int) else str(tgt)
                if not use_stealth and not step.get("acceptDialog"):
                    if not ctx_id:
                        _sync_state(cur_tab)
                    clicked_ok = _bsk_eval(
                        sid,
                        f"""(() => {{
                            let e = null;
                            try {{ e = document.querySelector({json.dumps(sel)}); }} catch {{}}
                            if (!e) {{
                                const needle = {json.dumps(str(tgt).lower())};
                                for (const c of document.querySelectorAll('a,button,input,textarea,select,[role="button"],[role="link"]')) {{
                                    const t = (c.innerText || c.getAttribute('aria-label') || '').trim().toLowerCase();
                                    if (t && t.includes(needle)) {{ e = c; break; }}
                                }}
                            }}
                            if (!e) return false;
                            e.scrollIntoView({{block:'center', inline:'center'}});
                            e.click();
                            return true;
                        }})()""",
                        cur_tab,
                        ctx_id,
                        None,
                    )
                    if not clicked_ok:
                        raise RuntimeError(f"Click target not found: {tgt!r}")
                    out = {"clicked": tgt, "selector": sel, "backend": "bsk-fast"}
                else:
                    _sync_state(cur_tab)
                    args = ["click", "--selector", sel, "--session", sid, "--context", ctx_id, "--json"]
                    if obs_id:
                        args.extend(["--observation", obs_id])
                    if cur_tab:
                        args.extend(["--tab-id", cur_tab])
                    _bsk_cmd(args)
                    out = {"clicked": tgt, "selector": sel, "backend": "bsk-stealth"}

            elif action == "type":
                tgt = step["target"]
                text = str(step.get("text", ""))
                use_stealth = bool(step.get("stealth", False))
                sel = f'[data-bum-idx="{tgt}"]' if isinstance(tgt, int) else str(tgt)
                if not use_stealth:
                    if not ctx_id:
                        _sync_state(cur_tab)
                    typed_ok = _bsk_eval(
                        sid,
                        f"""(() => {{
                            const e = document.querySelector({json.dumps(sel)});
                            if (!e) return false;
                            e.focus();
                            const proto = e.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
                            const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set;
                            if (setter) setter.call(e, {json.dumps(text)});
                            else e.value = {json.dumps(text)};
                            e.dispatchEvent(new Event('input', {{bubbles:true}}));
                            e.dispatchEvent(new Event('change', {{bubbles:true}}));
                            if ({'true' if step.get('submit') else 'false'}) {{
                                if (e.form) e.form.requestSubmit();
                                else e.dispatchEvent(new KeyboardEvent('keydown', {{key:'Enter',keyCode:13,bubbles:true}}));
                            }}
                            return true;
                        }})()""",
                        cur_tab,
                        ctx_id,
                        None,
                    )
                    if not typed_ok:
                        raise RuntimeError(f"Type target not found: {tgt!r}")
                    out = {"typedLength": len(text), "submitted": bool(step.get("submit")), "backend": "bsk-fast"}
                else:
                    _sync_state(cur_tab)
                    args = ["fill", "--selector", sel, "--value", text, "--session", sid, "--context", ctx_id, "--json"]
                    if obs_id:
                        args.extend(["--observation", obs_id])
                    if cur_tab:
                        args.extend(["--tab-id", cur_tab])
                    _bsk_cmd(args)
                    if step.get("submit"):
                        time.sleep(0.08)
                        _sync_state(cur_tab)
                        pargs = ["press", "Enter", "--selector", sel, "--session", sid, "--context", ctx_id, "--json"]
                        if obs_id:
                            pargs.extend(["--observation", obs_id])
                        if cur_tab:
                            pargs.extend(["--tab-id", cur_tab])
                        _bsk_cmd(pargs)
                    out = {"typedLength": len(text), "submitted": bool(step.get("submit")), "backend": "bsk-stealth"}

            elif action == "scroll":
                if not ctx_id or not obs_id:
                    _sync_state(cur_tab)
                direction = str(step.get("direction", "down")).lower()
                amount = int(step.get("amount", 600))
                if direction == "top":
                    _bsk_eval(sid, "window.scrollTo(0, 0)", cur_tab, ctx_id, obs_id)
                elif direction == "bottom":
                    _bsk_eval(sid, "window.scrollTo(0, document.documentElement.scrollHeight)", cur_tab, ctx_id, obs_id)
                else:
                    dy = amount if direction == "down" else -amount
                    wargs = ["wheel", "--delta-y", str(dy), "--session", sid, "--context", ctx_id, "--json"]
                    if obs_id:
                        wargs.extend(["--observation", obs_id])
                    if cur_tab:
                        wargs.extend(["--tab-id", cur_tab])
                    _bsk_cmd(wargs)
                out = {"scrolled": direction, "amount": amount}

            elif action == "extract":
                _sync_state(cur_tab)
                res = _bsk_eval(sid, f"({_CLEAN_EXTRACT_JS})({int(step.get('scrollSteps', 0))})", cur_tab, ctx_id, obs_id)
                if isinstance(res, dict) and res.get("finalUrl"):
                    _assert_safe_url(res["finalUrl"])
                    res["finalUrl"] = redact_url_for_audit(res["finalUrl"])
                if isinstance(res, dict) and res.get("text"):
                    res["text"] = redact_urls_in_text(res["text"])
                out = wrap_untrusted_content(res if isinstance(res, dict) else {"raw": res})

            elif action == "download":
                # Captures a real browser download (e.g. AI Studio .wav) straight to disk. Needs a live ctx.
                _sync_state(cur_tab)
                tgt = step.get("target")
                sel = (f'[data-bum-idx="{tgt}"]' if isinstance(tgt, int) else str(tgt)) if tgt is not None else None
                dargs = _bsk_bridge.download_args(str(step["out"]), sid, selector=sel, tab_id=cur_tab,
                                                  timeout=str(step.get("timeout", "2m")))
                if ctx_id:
                    dargs += ["--context", ctx_id]
                res = _bsk_cmd(dargs, timeout=180)
                out = {"downloaded": str(step["out"]), "result": res, "backend": "bsk"}

            elif action == "upload":
                _sync_state(cur_tab)
                tgt = step.get("target")
                sel = (f'[data-bum-idx="{tgt}"]' if isinstance(tgt, int) else str(tgt)) if tgt is not None else None
                files = step["files"] if isinstance(step.get("files"), list) else [step["file"]]
                uargs = _bsk_bridge.upload_args(files, sid, selector=sel, tab_id=cur_tab)
                if ctx_id:
                    uargs += ["--context", ctx_id]
                out = {"uploaded": len(files), "result": _bsk_cmd(uargs, timeout=180), "backend": "bsk"}

            elif action == "done":
                out = {"summary": step.get("summary", "Completed"), "sessionStopped": True}

            else:
                raise ValueError(f"Unsupported batch action at step {idx}: {action!r}")

            step_results.append({
                "step": idx,
                "action": action,
                "ms": round((time.perf_counter() - t_step) * 1000, 2),
                "result": out,
            })
            idx += 1
    finally:
        subprocess.run([_bsk_bridge.find_bsk() or "bsk", "session", "stop", sid], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    return {
        "ok": True,
        "backend": "bsk",
        "totalMs": round((time.perf_counter() - t_start) * 1000, 2),
        "completedSteps": len(step_results),
        "stepResults": step_results,
        "finalSnapshot": final_snapshot,
    }


def _extract_many_bsk(urls: List[str], scroll_steps: int = 1) -> Dict[str, Any]:
    t0 = time.perf_counter()
    target_urls = [str(u).strip() for u in urls[:8] if str(u).strip()]
    for u in target_urls:
        _assert_safe_url(u)

    sess = _bsk_cmd(_bsk_bridge.session_start_args())
    sid = sess["session_id"]
    results: List[Dict[str, Any]] = []
    cur_tab: Optional[str] = None
    c_id: Optional[str] = None

    try:
        o_id: Optional[str] = None
        for u in target_urls:
            try:
                if cur_tab is not None:
                    try:
                        s_pre = _bsk_sync(sid, cur_tab)
                        c_id = s_pre.get("context_id") or c_id
                        o_id = s_pre.get("observation_id") or o_id
                    except Exception:
                        pass
                nav_args = ["navigate", u, "--session", sid, "--wait-until", "domcontentloaded", "--timeout", "20s", "--json"]
                if cur_tab:
                    nav_args.extend(["--tab-id", cur_tab])
                if c_id:
                    nav_args.extend(["--context", c_id])
                if o_id:
                    nav_args.extend(["--observation", o_id])
                nav = _bsk_cmd(nav_args)
                cur_tab = str(nav.get("tab_id") or cur_tab or "") or None
                o_id = None

                item = None
                for attempt in range(2):
                    try:
                        s = _bsk_sync(sid, cur_tab)
                        c_id = s.get("context_id") or c_id
                        o_id = s.get("observation_id") or o_id
                        item = _bsk_eval(sid, f"({_CLEAN_EXTRACT_JS})({int(scroll_steps)})", cur_tab, c_id, None)
                        break
                    except Exception:
                        if attempt == 1:
                            raise
                        time.sleep(0.25)

                if not isinstance(item, dict):
                    results.append({"url": u, "text": "", "images": []})
                    continue
                if item.get("finalUrl"):
                    _assert_safe_url(item["finalUrl"])
                    item["finalUrl"] = redact_url_for_audit(item["finalUrl"])
                if item.get("text"):
                    item["text"] = redact_urls_in_text(item["text"])
                results.append(item)
            except Exception as exc:
                results.append({"url": u, "error": str(exc)})
    finally:
        subprocess.run([_bsk_bridge.find_bsk() or "bsk", "session", "stop", sid], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    return wrap_untrusted_content({
        "ok": True,
        "backend": "bsk",
        "totalMs": round((time.perf_counter() - t0) * 1000, 2),
        "count": len(results),
        "items": results,
    })


# ---------------------------------------------------------------------------
# Unified Public API
# ---------------------------------------------------------------------------

def take_snapshot(
    selector: Optional[str] = None,
    max_items: int = 80,
    ax_fallback: bool = False,
    backend: str = "auto",
) -> Dict[str, Any]:
    be = _select_backend(backend)
    if be == "bsk":
        res = _run_batch_bsk([{"action": "snapshot", "selector": selector, "maxItems": max_items}])
        return res["finalSnapshot"] or {}

    raw = _bh.js(f"({_SCOPED_SNAPSHOT_JS})({json.dumps({'selector': selector, 'maxItems': max_items})})")
    if not isinstance(raw, dict):
        raw = {"title": "", "url": "", "elements": [], "alerts": [], "excerpt": ""}

    if ax_fallback and len(raw.get("elements", [])) == 0:
        nodes = _bh.cdp("Accessibility.getFullAXTree").get("nodes", [])
        ax_els = []
        for n in nodes:
            role = n.get("role", {}).get("value", "")
            name = (n.get("name", {}).get("value") or "").strip()
            bid = n.get("backendDOMNodeId")
            if role in {"button", "link", "textbox", "combobox", "checkbox", "tab", "menuitem"} and name and bid:
                try:
                    q = _bh.cdp("DOM.getBoxModel", backendNodeId=bid)["model"]["content"]
                    ax_els.append({
                        "idx": len(ax_els), "role": role, "tag": role, "label": name[:90], "selector": "",
                        "x": round(sum(q[0::2]) / 4.0, 1), "y": round(sum(q[1::2]) / 4.0, 1),
                    })
                except Exception:
                    continue
            if len(ax_els) >= max_items:
                break
        raw["elements"] = ax_els

    if raw.get("url"):
        raw["url"] = redact_url_for_audit(raw["url"])
    if raw.get("excerpt"):
        raw["excerpt"] = redact_urls_in_text(raw["excerpt"])
    return wrap_untrusted_content(raw)


def run_batch(
    steps: List[Dict[str, Any]],
    tab_id: Optional[str] = None,
    stealth: bool = False,
    backend: str = "auto",
) -> Dict[str, Any]:
    be = _select_backend(backend)
    if be == "bsk":
        return _run_batch_bsk(steps, tab_id=tab_id)

    t_start = time.perf_counter()
    if tab_id:
        _bh.switch_tab(tab_id)
    else:
        _bh.ensure_real_tab()
    try:
        _bh.cdp("Page.enable")
    except Exception:
        pass

    created_worker_tabs: List[str] = []
    last_elements: List[Dict[str, Any]] = []
    step_results: List[Dict[str, Any]] = []
    final_snapshot: Optional[Dict[str, Any]] = None
    last_xy = (120.0, 120.0)

    for idx, step in enumerate(steps):
        action = str(step.get("action") or "").strip().lower()
        t_step = time.perf_counter()
        out: Dict[str, Any] = {}

        if action == "open":
            url = str(step["url"]).strip()
            _assert_safe_url(url)
            tid = _bh.new_tab(url)
            created_worker_tabs.append(tid)
            if step.get("wait", True):
                _bh.wait_for_load(timeout=float(step.get("timeout", 15.0)))
            info = _bh.page_info()
            if "url" in info:
                _assert_safe_url(info["url"])
                info["url"] = redact_url_for_audit(info["url"])
            pb = lookup_playbook(url)
            out = {"tabId": tid, "page": info, **({"playbook": pb} if pb else {})}

        elif action == "navigate":
            url = str(step["url"]).strip()
            _assert_safe_url(url)
            _bh.goto_url(url)
            if step.get("wait", True):
                _bh.wait_for_load(timeout=float(step.get("timeout", 15.0)))
            info = _bh.page_info()
            if "url" in info:
                _assert_safe_url(info["url"])
                info["url"] = redact_url_for_audit(info["url"])
            out = {"page": info}

        elif action == "wait":
            if step.get("selector"):
                found = _bh.wait_for_element(str(step["selector"]), timeout=float(step.get("timeout", 10.0)), visible=bool(step.get("visible", False)))
                out = {"selector": step["selector"], "found": found}
            elif step.get("networkIdle"):
                out = {"networkIdle": _bh.wait_for_network_idle(timeout=float(step.get("timeout", 10.0)))}
            else:
                ms = min(15000, max(0, int(step.get("ms", 300))))
                time.sleep(ms / 1000.0)
                out = {"waitedMs": ms}

        elif action == "snapshot":
            snap = take_snapshot(selector=step.get("selector"), max_items=int(step.get("maxItems", 80)), ax_fallback=bool(step.get("axFallback", False)), backend="cdp")
            last_elements = snap.get("elements", [])
            final_snapshot = snap
            out = {"elementCount": len(last_elements), "title": snap.get("title", ""), "botChallenge": snap.get("botChallenge", False)}

        elif action == "click":
            cx, cy, _ = _resolve_target_xy_cdp(step["target"], last_elements)
            use_stealth = bool(step.get("stealth", stealth))
            if use_stealth:
                _stealth_bezier_click(cx, cy, last_xy[0], last_xy[1])
            else:
                _fast_click_xy(cx, cy, clicks=int(step.get("clicks", 1)))
            last_xy = (cx, cy)
            dlg = _handle_open_dialog_if_any(step.get("acceptDialog"), step.get("promptText"))
            out = {"clicked": step["target"], "x": cx, "y": cy, "mode": "stealth" if use_stealth else "fast", **(dlg or {})}

        elif action == "type":
            cx, cy, resolved_sel = _resolve_target_xy_cdp(step["target"], last_elements)
            _fast_click_xy(cx, cy)
            last_xy = (cx, cy)
            if step.get("clear", True):
                ua = _bh.cdp("Browser.getVersion").get("userAgent", "")
                mods = 4 if ("Mac OS X" in ua or "Macintosh" in ua) else 2
                sa = {"key": "a", "code": "KeyA", "modifiers": mods, "windowsVirtualKeyCode": 65, "nativeVirtualKeyCode": 65, "commands": ["SelectAll"]}
                _bh.cdp("Input.dispatchKeyEvent", type="rawKeyDown", **sa)
                _bh.cdp("Input.dispatchKeyEvent", type="keyUp", **{k: v for k, v in sa.items() if k != "commands"})
                _bh.press_key("Backspace")
            text = str(step.get("text", ""))
            _bh.type_text(text)
            if step.get("framework") and resolved_sel and not resolved_sel.startswith("[data-bum-idx"):
                _bh.js(f"(() => {{ const e = document.querySelector({json.dumps(resolved_sel)}); if (e) {{ e.dispatchEvent(new Event('input', {{bubbles:true}})); e.dispatchEvent(new Event('change', {{bubbles:true}})); }} }})()")
            if step.get("submit"):
                _bh.press_key("Enter")
            dlg = _handle_open_dialog_if_any(step.get("acceptDialog"), step.get("promptText"))
            out = {"typedLength": len(text), "submitted": bool(step.get("submit")), **(dlg or {})}

        elif action == "scroll":
            direction = str(step.get("direction", "down")).lower()
            amount = int(step.get("amount", 600))
            if direction == "top":
                _bh.js("window.scrollTo(0, 0)")
            elif direction == "bottom":
                _bh.js("window.scrollTo(0, document.documentElement.scrollHeight)")
            else:
                _bh.scroll(last_xy[0], last_xy[1], dy=amount if direction == "down" else -amount)
            out = {"scrolled": direction, "amount": amount}

        elif action == "upload":
            files = step.get("files") or ([step["file"]] if step.get("file") else [])
            safe_files = []
            for fp in files:
                chk = evaluate_upload_file_safety(str(fp))
                if not chk["allowed"]:
                    raise RuntimeError(f"[GUARDRAIL:{chk['code']}] {chk['reason']}")
                safe_files.append(chk["resolvedPath"])
            _bh.upload_file(str(step.get("target", 'input[type="file"]')), safe_files)
            out = {"uploaded": len(safe_files)}

        elif action == "extract":
            res = _bh.js(f"({_CLEAN_EXTRACT_JS})({int(step.get('scrollSteps', 0))})")
            if isinstance(res, dict) and res.get("finalUrl"):
                _assert_safe_url(res["finalUrl"])
                res["finalUrl"] = redact_url_for_audit(res["finalUrl"])
            if isinstance(res, dict) and res.get("text"):
                res["text"] = redact_urls_in_text(res["text"])
            out = wrap_untrusted_content(res if isinstance(res, dict) else {"raw": res})

        elif action == "done":
            closed = []
            for tid in created_worker_tabs:
                try:
                    _bh.close_tab(tid)
                    closed.append(tid)
                except Exception:
                    pass
            created_worker_tabs.clear()
            out = {"closedWorkerTabs": closed, "summary": step.get("summary", "Completed")}

        else:
            raise ValueError(f"Unsupported batch action at step {idx}: {action!r}")

        step_results.append({
            "step": idx, "action": action, "ms": round((time.perf_counter() - t_step) * 1000, 2), "result": out,
        })

    return {
        "ok": True,
        "backend": "cdp",
        "totalMs": round((time.perf_counter() - t_start) * 1000, 2),
        "completedSteps": len(step_results),
        "stepResults": step_results,
        "finalSnapshot": final_snapshot,
    }


def extract_many(urls: List[str], scroll_steps: int = 1, timeout_per_tab: float = 15.0, backend: str = "auto") -> Dict[str, Any]:
    be = _select_backend(backend)
    if be == "bsk":
        return _extract_many_bsk(urls, scroll_steps=scroll_steps)

    t0 = time.perf_counter()
    target_urls = [str(u).strip() for u in urls[:8] if str(u).strip()]
    for u in target_urls:
        _assert_safe_url(u)

    try:
        orig_tab = _bh.current_tab()["targetId"]
    except Exception:
        orig_tab = None

    worker_tabs: List[Dict[str, Any]] = []
    results: List[Dict[str, Any]] = []
    try:
        for u in target_urls:
            tid = _bh.cdp("Target.createTarget", url="about:blank", background=True)["targetId"]
            sid = _bh.cdp("Target.attachToTarget", targetId=tid, flatten=True)["sessionId"]
            _bh.cdp("Page.navigate", session_id=sid, url=u)
            worker_tabs.append({"url": u, "tid": tid, "sid": sid, "done": False})

        deadline = time.time() + timeout_per_tab
        while time.time() < deadline:
            pending = [w for w in worker_tabs if not w["done"]]
            if not pending:
                break
            for w in pending:
                try:
                    r = _bh.cdp("Runtime.evaluate", session_id=w["sid"], expression="document.readyState", returnByValue=True)
                    if r.get("result", {}).get("value") == "complete":
                        w["done"] = True
                except Exception:
                    pass
            if any(not w["done"] for w in worker_tabs):
                time.sleep(0.12)

        for w in worker_tabs:
            try:
                r = _bh.cdp("Runtime.evaluate", session_id=w["sid"], expression=f"({_CLEAN_EXTRACT_JS})({int(scroll_steps)})", returnByValue=True, awaitPromise=True)
                item = r.get("result", {}).get("value") or {"url": w["url"], "text": "", "images": []}
                if item.get("finalUrl"):
                    _assert_safe_url(item["finalUrl"])
                    item["finalUrl"] = redact_url_for_audit(item["finalUrl"])
                if item.get("text"):
                    item["text"] = redact_urls_in_text(item["text"])
                results.append(item)
            except Exception as exc:
                results.append({"url": w["url"], "error": str(exc)})
    finally:
        for w in worker_tabs:
            try:
                _bh.cdp("Target.closeTarget", targetId=w["tid"])
            except Exception:
                pass
        if orig_tab:
            try:
                _bh.switch_tab(orig_tab)
            except Exception:
                pass

    return wrap_untrusted_content({"ok": True, "backend": "cdp", "totalMs": round((time.perf_counter() - t0) * 1000, 2), "count": len(results), "items": results})


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0] in {"-h", "--help"}:
        print("Usage:")
        print("  fast_browser.py snapshot [--selector CSS] [--max 80] [--ax] [--backend auto|cdp|bsk]")
        print("  fast_browser.py batch <steps.json | -> [--stealth] [--backend auto|cdp|bsk]")
        print("  fast_browser.py extract <url1> [url2 ...] [--backend auto|cdp|bsk]")
        print("  fast_browser.py bsk {status|hint|selfcheck|update [--apply]}   # Tencent BrowserSkill bridge")
        return 0

    backend = "auto"
    if "--backend" in args:
        bi = args.index("--backend")
        if bi + 1 < len(args):
            backend = args[bi + 1]

    cmd = args[0]
    if cmd == "bsk":
        return _bsk_bridge.main(args[1:])

    if cmd == "snapshot":
        sel, max_items, ax = None, 80, False
        i = 1
        while i < len(args):
            if args[i] == "--selector" and i + 1 < len(args):
                sel = args[i + 1]; i += 2
            elif args[i] == "--max" and i + 1 < len(args):
                max_items = int(args[i + 1]); i += 2
            elif args[i] == "--ax":
                ax = True; i += 1
            elif args[i] == "--backend":
                i += 2
            else:
                i += 1
        if backend in {"auto", "cdp"} and _HAS_HARNESS:
            try:
                _bh_admin.ensure_daemon()
                _bh.ensure_real_tab()
            except Exception:
                pass
        print(json.dumps(take_snapshot(selector=sel, max_items=max_items, ax_fallback=ax, backend=backend), indent=2))
        return 0

    if cmd == "batch":
        stealth = "--stealth" in args
        skip = set()
        if "--backend" in args:
            bi = args.index("--backend")
            skip.update({bi, bi + 1})
        src = next((a for idx, a in enumerate(args[1:], 1) if idx not in skip and not a.startswith("--")), "-")
        raw_json = sys.stdin.read() if src == "-" else Path(src).read_text(encoding="utf-8")
        payload = json.loads(raw_json)
        steps = payload["steps"] if isinstance(payload, dict) else payload
        tab_id = payload.get("tabId") if isinstance(payload, dict) else None
        print(json.dumps(run_batch(steps, tab_id=tab_id, stealth=stealth, backend=backend), indent=2))
        return 0

    if cmd == "extract":
        skip = set()
        if "--backend" in args:
            bi = args.index("--backend")
            skip.update({bi, bi + 1})
        urls = [a for idx, a in enumerate(args[1:], 1) if idx not in skip and not a.startswith("--")]
        print(json.dumps(extract_many(urls, backend=backend), indent=2))
        return 0

    print(f"Unknown command: {cmd}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
