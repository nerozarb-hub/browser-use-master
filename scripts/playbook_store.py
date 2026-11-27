#!/usr/bin/env python3
"""
Opt-in Site Playbook Store for Browser Use Master v5.0
Caches verified domain routes, stable CSS selectors, and UI quirk tips locally
so repeat visits bypass landing-page discovery. Strictly opt-in (disabled by default).
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from guardrails import evaluate_url_safety, redact_url_for_audit, redact_urls_in_text

MAX_SITES = 120
MAX_ROUTES_PER_SITE = 18
MAX_SELECTORS_PER_SITE = 12
MAX_TIPS_PER_SITE = 12

SENSITIVE_SELECTOR_RX = re.compile(
    r"(?:password|passwd|passcode|pwd|one-time|otp|2fa|totp|cvv|cvc|secret|pin|token|sms|verify|captcha|code|auth)",
    re.IGNORECASE,
)


def get_playbook_path(state_dir: Optional[str] = None) -> Path:
    base = Path(state_dir) if state_dir else (Path.home() / ".browser-use-master")
    base.mkdir(parents=True, exist_ok=True)
    return base / "playbooks.json"


def _default_store() -> Dict[str, Any]:
    return {"version": 1, "enabled": False, "updatedAt": 0, "sites": {}}


def load_store(state_dir: Optional[str] = None) -> Dict[str, Any]:
    p = get_playbook_path(state_dir)
    if not p.exists():
        return _default_store()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("sites"), dict):
            return data
    except Exception:
        pass
    return _default_store()


def save_store(store: Dict[str, Any], state_dir: Optional[str] = None) -> None:
    p = get_playbook_path(state_dir)
    store["updatedAt"] = int(time.time() * 1000)
    p.write_text(json.dumps(store, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def set_playbook_enabled(enabled: bool, state_dir: Optional[str] = None) -> Dict[str, Any]:
    store = load_store(state_dir)
    store["enabled"] = bool(enabled)
    save_store(store, state_dir)
    return {"enabled": store["enabled"], "siteCount": len(store["sites"])}


def normalize_domain(url_or_domain: str) -> str:
    if not url_or_domain or not isinstance(url_or_domain, str):
        return ""
    raw = url_or_domain.strip()
    if not raw:
        return ""
    try:
        u = urlparse(raw if "://" in raw else f"https://{raw}")
        return (u.hostname or "").lower().rstrip(".")
    except Exception:
        return ""


def lookup_playbook(url_or_domain: str, state_dir: Optional[str] = None) -> Optional[Dict[str, Any]]:
    store = load_store(state_dir)
    if not store.get("enabled"):
        return None
    domain = normalize_domain(url_or_domain)
    if not domain or not evaluate_url_safety(f"https://{domain}/")["allowed"]:
        return None
    entry = store["sites"].get(domain)
    if not entry:
        return None
    return {"domain": domain, **entry}


def save_playbook_entry(
    domain_or_url: str,
    *,
    route_name: Optional[str] = None,
    route_url: Optional[str] = None,
    selector_name: Optional[str] = None,
    selector_css: Optional[str] = None,
    tip: Optional[str] = None,
    state_dir: Optional[str] = None,
) -> Dict[str, Any]:
    store = load_store(state_dir)
    if not store.get("enabled"):
        raise RuntimeError("Site Playbooks are opt-in and currently disabled. Enable first.")
    domain = normalize_domain(domain_or_url)
    if not domain or not evaluate_url_safety(f"https://{domain}/")["allowed"]:
        raise ValueError(f"Blocked or invalid domain: {domain_or_url}")

    sites = store["sites"]
    if domain not in sites:
        if len(sites) >= MAX_SITES:
            oldest = min(sites.keys(), key=lambda k: sites[k].get("updatedAt", 0))
            del sites[oldest]
        sites[domain] = {"routes": {}, "selectors": {}, "tips": [], "updatedAt": 0}

    bucket = sites[domain]
    if route_name and route_url:
        if not evaluate_url_safety(route_url)["allowed"]:
            raise ValueError("Route URL blocked by guardrails")
        clean_url = redact_url_for_audit(route_url)
        if len(bucket["routes"]) >= MAX_ROUTES_PER_SITE and route_name not in bucket["routes"]:
            first_key = next(iter(bucket["routes"]))
            del bucket["routes"][first_key]
        bucket["routes"][route_name[:64]] = clean_url

    if selector_name and selector_css:
        if SENSITIVE_SELECTOR_RX.search(selector_name) or SENSITIVE_SELECTOR_RX.search(selector_css):
            raise ValueError("Refusing to store sensitive selector in playbook")
        if len(bucket["selectors"]) >= MAX_SELECTORS_PER_SITE and selector_name not in bucket["selectors"]:
            first_key = next(iter(bucket["selectors"]))
            del bucket["selectors"][first_key]
        bucket["selectors"][selector_name[:48]] = selector_css[:140]

    if tip and tip.strip():
        clean_tip = redact_urls_in_text(tip.strip())[:200]
        if clean_tip not in bucket["tips"]:
            if len(bucket["tips"]) >= MAX_TIPS_PER_SITE:
                bucket["tips"].pop(0)
            bucket["tips"].append(clean_tip)

    bucket["updatedAt"] = int(time.time() * 1000)
    save_store(store, state_dir)
    return {"domain": domain, **bucket}
