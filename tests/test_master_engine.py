#!/usr/bin/env python3
"""
Unit & Security Test Suite for Browser Use Master v5.0
Tests SSRF blocking, payment route guardrails, percent-encoding bypass resistance,
credential redaction, upload confinement, and opt-in playbook isolation.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from guardrails import (
    evaluate_upload_file_safety,
    evaluate_url_safety,
    redact_url_for_audit,
    redact_urls_in_text,
    wrap_untrusted_content,
)
from playbook_store import lookup_playbook, save_playbook_entry, set_playbook_enabled


class TestUrlGuardrails(unittest.TestCase):
    def test_allows_normal_https_and_http(self):
        self.assertTrue(evaluate_url_safety("https://github.com/trending")["allowed"])
        self.assertTrue(evaluate_url_safety("http://example.com/docs")["allowed"])
        self.assertTrue(evaluate_url_safety("about:blank")["allowed"])

    def test_blocks_dangerous_protocols_and_ports(self):
        for bad in ["chrome://settings", "file:///etc/passwd", "javascript:alert(1)", "data:text/html,hi"]:
            res = evaluate_url_safety(bad)
            self.assertFalse(res["allowed"], bad)
        self.assertFalse(evaluate_url_safety("http://127.0.0.1:9222/json")["allowed"])
        self.assertFalse(evaluate_url_safety("http://127.0.0.1:28196/api/health")["allowed"])

    def test_blocks_cloud_metadata_and_obfuscated_ips(self):
        ssrf_targets = [
            "http://169.254.169.254/latest/meta-data/",
            "http://0.0.0.0:8080/",
            "http://metadata.google.internal/computeMetadata/v1/",
            "http://2852039166/latest/meta-data/",
            "http://0xa9fea9fe/latest/meta-data/",
            "http://[::ffff:169.254.169.254]/latest/meta-data/",
            "http://[fd00:ec2::254]/",
            "http://100.100.100.200/latest/",
        ]
        for url in ssrf_targets:
            res = evaluate_url_safety(url)
            self.assertFalse(res["allowed"], f"SSRF not blocked: {url}")

    def test_blocks_payment_domains_and_bypass_paths(self):
        payment_targets = [
            "https://checkout.stripe.com/c/pay/cs_test_123",
            "https://www.paypal.com/signin",
            "https://shop.example.com/checkout",
            "https://shop.example.com/a/../billing/invoices",
            "https://shop.example.com/%63heckout",
            "https://shop.example.com/#!checkout",
            "https://pay.example.com/order",
        ]
        for url in payment_targets:
            res = evaluate_url_safety(url)
            self.assertFalse(res["allowed"], f"Payment URL not blocked: {url}")


class TestRedactionAndUploadSafety(unittest.TestCase):
    def test_redacts_tokens_and_jwts(self):
        raw = "https://app.example.com/callback?token=secret123&tab=home#access_token=eyJhbGciOiJIUzI1NiJ9.payload.sig"
        red = redact_url_for_audit(raw)
        self.assertNotIn("secret123", red)
        self.assertNotIn("eyJhbGciOiJIUzI1NiJ9", red)
        self.assertIn("REDACTED", red)
        self.assertIn("tab=home", red)

    def test_redacts_urls_inside_text(self):
        txt = "Visit https://api.example.com/reset/9f8e7d6c5b4a3f2e1d0c9b8a7f6e5d4c?api_key=abc123 now"
        red = redact_urls_in_text(txt)
        self.assertNotIn("abc123", red)
        self.assertNotIn("9f8e7d6c5b4a3f2e1d0c9b8a7f6e5d4c", red)

    def test_upload_confinement(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            staged = Path(tmpdir) / "demo.png"
            staged.write_bytes(b"PNG")
            ok = evaluate_upload_file_safety(str(staged), allowed_dirs=[tmpdir])
            self.assertTrue(ok["allowed"])

            # Sensitive name even inside staging dir must be blocked
            env_file = Path(tmpdir) / ".env"
            env_file.write_text("SECRET=1", encoding="utf-8")
            self.assertFalse(evaluate_upload_file_safety(str(env_file), allowed_dirs=[tmpdir])["allowed"])

            # Symlink inside staging dir must be blocked
            link_path = Path(tmpdir) / "link.png"
            link_path.symlink_to(staged)
            self.assertFalse(evaluate_upload_file_safety(str(link_path), allowed_dirs=[tmpdir])["allowed"])

            # Outside staging dir must be blocked
            self.assertFalse(evaluate_upload_file_safety("/etc/hosts", allowed_dirs=[tmpdir])["allowed"])
            # UNC path must be blocked
            self.assertFalse(evaluate_upload_file_safety("\\\\evil\\share\\a.png", allowed_dirs=[tmpdir])["allowed"])

    def test_untrusted_wrapper(self):
        wrapped = wrap_untrusted_content({"title": "Example"})
        self.assertIn("_untrustedDataNotice", wrapped)
        self.assertEqual(wrapped["title"], "Example")


class TestPlaybookStore(unittest.TestCase):
    def test_opt_in_and_sensitive_selector_blocking(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            self.assertIsNone(lookup_playbook("https://example.com", state_dir=tmpdir))
            with self.assertRaises(RuntimeError):
                save_playbook_entry("example.com", tip="Click Search", state_dir=tmpdir)

            set_playbook_enabled(True, state_dir=tmpdir)
            save_playbook_entry(
                "example.com",
                route_name="Docs",
                route_url="https://example.com/docs?token=secret123",
                selector_name="Search",
                selector_css='input[name="q"]',
                tip="Press Enter after typing",
                state_dir=tmpdir,
            )
            pb = lookup_playbook("https://example.com/anything", state_dir=tmpdir)
            self.assertIsNotNone(pb)
            self.assertNotIn("secret123", pb["routes"]["Docs"])

            with self.assertRaises(ValueError):
                save_playbook_entry(
                    "example.com",
                    selector_name="Password",
                    selector_css='input[type="password"]',
                    state_dir=tmpdir,
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
