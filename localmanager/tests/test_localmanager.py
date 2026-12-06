import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import netifaces

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import localmanager  # noqa: E402


class TestLocalManager(unittest.TestCase):

    def setUp(self):
        # The app reads/writes ./manager and ./cacheddetails relative to the cwd.
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        cwd = os.getcwd()
        os.chdir(self._tmp.name)
        self.addCleanup(os.chdir, cwd)

        patches = [
            mock.patch.object(netifaces, "gateways",
                              return_value={"default": {netifaces.AF_INET: ("10.0.0.1", "eth0")}}),
            mock.patch.object(netifaces, "ifaddresses",
                              return_value={netifaces.AF_LINK: [{"addr": "aa:bb:cc:dd:ee:ff"}]}),
            mock.patch.object(localmanager, "get_current_git_tag", return_value="v0.0.0"),
            mock.patch.object(localmanager.subprocess, "call", return_value=0),
        ]
        self.mocks = [p.start() for p in patches]
        for p in patches:
            self.addCleanup(p.stop)

        localmanager.app.testing = True
        self.client = localmanager.app.test_client()

    def test_home_without_cached_details(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("aa:bb:cc:dd:ee:ff", response.get_data(as_text=True))

    def test_save_writes_config_and_home_shows_it(self):
        response = self.client.get(
            "/save?manager=http://mgr&url=http://site&name=lobby&rotation=90&zoom=1")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Path("manager").read_text(), "http://mgr")
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn("lobby", page)

    def test_save_writes_frequency(self):
        self.client.get("/save?manager=http://mgr&url=http://site&name=lobby"
                        "&rotation=0&zoom=1&frequency=50")
        self.assertEqual(json.loads(Path("cacheddetails").read_text())["frequency"], "50")
        self.assertIn('value="50"', self.client.get("/").get_data(as_text=True))

    def test_home_with_cache_missing_frequency(self):
        Path("cacheddetails").write_text(json.dumps(
            {"name": "lobby", "url": "http://site", "rotation": "0", "zoom": "1"}))
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn("lobby", page)
        self.assertIn('value="59.94"', page)

    def test_reload_restarts_service(self):
        self.assertEqual(self.client.get("/reload").status_code, 302)
        localmanager.subprocess.call.assert_called_once_with(
            ["systemctl", "restart", "--user", "pikiosk.service"])

    def test_shutdown_powers_off(self):
        self.assertEqual(self.client.get("/shutdown").status_code, 302)
        localmanager.subprocess.call.assert_called_once_with(["poweroff"])

    def test_override_rejects_missing_or_bad_url(self):
        self.assertEqual(self.client.get("/override").status_code, 400)
        self.assertEqual(self.client.get("/override?url=javascript:alert(1)").status_code, 400)
        self.assertEqual(self.client.get("/override?url=relative/path").status_code, 400)
        self.assertEqual(self.client.get("/override?url=http://x%0Ahttp://y").status_code, 400)
        self.assertFalse(Path("override_url").exists())
        localmanager.subprocess.call.assert_not_called()

    def test_override_writes_url_and_restarts_pikiosk(self):
        response = self.client.get("/override?url=https://example.com/page?a=1%26b=2")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Path("override_url").read_text(), "https://example.com/page?a=1&b=2")
        localmanager.subprocess.call.assert_called_once_with(
            ["systemctl", "restart", "--user", "pikiosk.service"])

    def test_override_turns_absolute_path_into_file_url(self):
        self.client.get("/override?url=/opt/pikiosk/testcard.png")
        self.assertEqual(Path("override_url").read_text(), "file:///opt/pikiosk/testcard.png")

    def test_home_shows_pending_and_active_override(self):
        page = self.client.get("/").get_data(as_text=True)
        self.assertNotIn("Currently showing", page)
        self.client.get("/override?url=http://pending.example")
        self.assertIn("http://pending.example", self.client.get("/").get_data(as_text=True))
        Path("override_active").write_text("http://active.example")
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn("Currently showing", page)
        self.assertIn("http://active.example", page)


if __name__ == "__main__":
    unittest.main()
