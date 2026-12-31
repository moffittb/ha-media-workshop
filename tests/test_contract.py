"""Synthetic data only. Exercise the parser without starting Home Assistant."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "media_workshop"
spec = importlib.util.spec_from_file_location("preview_api", COMPONENT / "api.py")
api = importlib.util.module_from_spec(spec)
# Parsing needs no HTTP transport. Loading the package normally would start HA imports.
with patch.dict(sys.modules, {"aiohttp": object()}):
    spec.loader.exec_module(api)


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.reading = dict(
            version=1, paused=False, pending=2, ownership="locked",
            storage="ok", dependencies="ok", free_gib=42, last_outcome=None,
            recent=dict.fromkeys(api.OUTCOMES, 0), active_phase="downloading",
            percent=None, speed_bps=0, eta_seconds=None,
        )

    def test_measurements(self):
        result = api.parse(json.dumps(self.reading).encode())
        self.assertIsNone(result["percent"])
        self.assertEqual(result["speed_bps"], 0)

    def test_unexpected_data(self):
        for extra in ({"version": 2}, {"title": "Synthetic"}, {"pending": -1},
                      {"percent": 105}, {"active_phase": None}):
            with self.assertRaises(api.Failure):
                api.parse(json.dumps(self.reading | extra).encode())

    def test_layout(self):
        info = json.loads((COMPONENT / "manifest.json").read_text())
        self.assertEqual(info["domain"], api.DOMAIN)
        self.assertEqual(info["requirements"], [])
        self.assertTrue(info["config_flow"])
        self.assertEqual(info["name"], json.loads((ROOT / "hacs.json").read_text())["name"])
        self.assertTrue((COMPONENT / "brand" / "icon.png").is_file())
        labels = json.loads((COMPONENT / "translations" / "en.json").read_text())
        self.assertIn("reauth_confirm", labels["config"]["step"])
