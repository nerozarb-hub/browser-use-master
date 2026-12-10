#!/usr/bin/env python3
"""
Tests for the Tencent BrowserSkill (bsk) bridge. No bsk binary or browser is needed:
`_help_text`, `connected_browsers` and the filesystem are faked.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import bsk_bridge as bridge  # noqa: E402
import fast_browser as fb  # noqa: E402

FULL_HELP = {
    "session start": "--json --browser <BROWSER> --agent-name <NAME> --no-focus",
}


def fake_help(table):
    return lambda path: table.get(path, "")


class TestFlagProbing(unittest.TestCase):
    def test_flag_match_is_exact_not_substring(self):
        with mock.patch.object(bridge, "_help_text", fake_help({"x": "--no-focus-ever"})):
            self.assertFalse(bridge.flag_supported("x", "--no-focus"))
        with mock.patch.object(bridge, "_help_text", fake_help({"x": "  --no-focus  Do not focus"})):
            self.assertTrue(bridge.flag_supported("x", "--no-focus"))

    def test_session_start_adapts_when_upstream_drops_a_flag(self):
        with mock.patch.object(bridge, "_help_text", fake_help({"session start": "--json --agent-name <N>"})):
            args = bridge.session_start_args()
        self.assertNotIn("--no-focus", args)
        self.assertIn("--agent-name", args)

    def test_session_start_pins_browser_profile_from_env(self):
        with mock.patch.object(bridge, "_help_text", fake_help(FULL_HELP)), \
                mock.patch.dict(os.environ, {"BSK_BROWSER": "work-chrome"}):
            args = bridge.session_start_args()
        self.assertEqual(args[args.index("--browser") + 1], "work-chrome")


class TestSelfcheck(unittest.TestCase):
    def test_reports_renamed_flag_as_drift(self):
        table = {path: "Usage: " + " ".join(flags) for path, flags in bridge.REQUIRED.items()}
        table["download"] = "--out --session --json"  # upstream removed --overwrite etc.
        with mock.patch.object(bridge, "find_bsk", return_value="/fake/bsk"), \
                mock.patch.object(bridge, "_help_text", fake_help(table)), \
                mock.patch.object(bridge, "status", return_value={"browsers": []}), \
                mock.patch.object(bridge, "version", return_value="9.9.9"):
            rep = bridge.selfcheck()
        self.assertFalse(rep["ok"])
        self.assertIn("--overwrite", rep["drift"]["download"])
        self.assertIn("chromewebstore.google.com", rep["hint"])

    def test_clean_when_everything_present(self):
        table = {path: "Usage: " + " ".join(flags) for path, flags in bridge.REQUIRED.items()}
        with mock.patch.object(bridge, "find_bsk", return_value="/fake/bsk"), \
                mock.patch.object(bridge, "_help_text", fake_help(table)), \
                mock.patch.object(bridge, "status", return_value={"browsers": [{"id": "b1"}]}), \
                mock.patch.object(bridge, "version", return_value="0.6.0"):
            rep = bridge.selfcheck()
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["browsers_connected"], 1)


class TestFileGuardrails(unittest.TestCase):
    def test_download_confined_to_home_and_not_secret_dirs(self):
        home = Path.home()
        for bad in ["/etc/passwd", str(home / ".ssh" / "id_rsa"), str(home / ".bsk" / "x")]:
            with self.assertRaises(ValueError, msg=bad):
                bridge.download_args(bad, "sid")

    def test_download_allows_normal_home_path(self):
        with tempfile.TemporaryDirectory(dir=str(Path.home())) as d:
            args = bridge.download_args(str(Path(d) / "vo.wav"), "sid", selector="#dl")
        self.assertIn("--out", args)
        self.assertEqual(args[args.index("--selector") + 1], "#dl")

    def test_upload_rejects_sensitive_files(self):
        with self.assertRaises(ValueError):
            bridge.upload_args([str(Path.home() / ".env")], "sid")


class TestBackendSelection(unittest.TestCase):
    def test_connected_bsk_beats_cdp_by_default(self):
        with mock.patch.object(bridge, "connected_browsers", return_value=[{"id": "b1"}]), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("BUM_PREFER", None)
            self.assertEqual(fb._select_backend("auto"), "bsk")

    def test_explicit_bsk_without_browser_explains_how_to_connect(self):
        with mock.patch.object(bridge, "connected_browsers", return_value=[]):
            with self.assertRaises(RuntimeError) as cm:
                fb._select_backend("bsk")
        self.assertIn("BrowserSkill", str(cm.exception))

    def test_explicit_cdp_is_always_honoured(self):
        self.assertEqual(fb._select_backend("cdp"), "cdp")


if __name__ == "__main__":
    unittest.main()
