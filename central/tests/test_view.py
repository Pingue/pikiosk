import importlib.util
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

# The module name contains a hyphen, so it can't be imported normally.
_APP_PATH = Path(__file__).resolve().parent.parent / "pikiosk-central.py"


def _load_app(db_path):
    os.environ["DB_PATH"] = db_path
    spec = importlib.util.spec_from_file_location("pikiosk_central", _APP_PATH)
    module = importlib.util.module_from_spec(spec)
    # Register the module so Flask resolves templates/static relative to this
    # file rather than the current working directory.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.app


class TestView(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        app = _load_app(os.path.join(self._tmp.name, "db.sqlite3"))
        app.testing = True
        self.client = app.test_client()

    def test_home_route(self):
        self.assertEqual(self.client.get('/').status_code, 200)

    def test_checkin_requires_mac(self):
        self.assertEqual(self.client.get('/checkin').status_code, 400)

    def test_checkin_unknown_mac(self):
        response = self.client.get('/checkin?mac=aa:bb:cc:dd:ee:ff')
        self.assertEqual(response.status_code, 400)

    def test_pi_registers_unconfigured_device(self):
        response = self.client.get('/pi?mac=aa:bb:cc:dd:ee:ff&ip=10.0.0.2')
        self.assertEqual(response.status_code, 404)
        self.assertIn("No configuration", response.get_data(as_text=True))

    def test_action_rejects_invalid_mac(self):
        self.assertEqual(self.client.get('/reboot?mac=nope').status_code, 400)

    def test_action_unknown_mac(self):
        self.assertEqual(self.client.get('/reboot?mac=aa:bb:cc:dd:ee:ff').status_code, 404)

    def _register_pi(self, mac='aa:bb:cc:dd:ee:ff'):
        self.client.get(f'/pi?mac={mac}&ip=10.0.0.2')

    def test_shutdown_and_configure_call_pi(self):
        self._register_pi()
        with mock.patch('requests.get') as get:
            for action in ('shutdown', 'configure'):
                response = self.client.get(f'/{action}?mac=aa:bb:cc:dd:ee:ff')
                self.assertEqual(response.status_code, 200)
                get.assert_called_with(f'http://10.0.0.2/{action}', timeout=(5, 10))

    def test_action_read_timeout_is_accepted(self):
        self._register_pi()
        with mock.patch('requests.get', side_effect=requests.exceptions.ReadTimeout):
            self.assertEqual(self.client.get('/configure?mac=aa:bb:cc:dd:ee:ff').status_code, 202)

    def test_action_unreachable_pi(self):
        self._register_pi()
        with mock.patch('requests.get', side_effect=requests.exceptions.ConnectionError):
            self.assertEqual(self.client.get('/shutdown?mac=aa:bb:cc:dd:ee:ff').status_code, 502)

    def test_frequency_round_trip(self):
        self.client.get('/update?mac=aa:bb:cc:dd:ee:ff&name=x&url=http://e.com'
                        '&rotation=0&zoom=1.5&frequency=50')
        data = self.client.get('/pi?mac=aa:bb:cc:dd:ee:ff').get_json()
        self.assertEqual(data["frequency"], 50)
        self.assertEqual(data["zoom"], 1.5)

    def test_update_unknown_originalmac(self):
        response = self.client.get('/update?originalmac=11:22:33:44:55:66'
                                   '&mac=aa:bb:cc:dd:ee:ff&name=x&url=http://e.com')
        self.assertEqual(response.status_code, 404)

    def test_update_then_pi_returns_config(self):
        self.client.get('/update?mac=aa:bb:cc:dd:ee:ff&name=lobby'
                        '&url=http://example.com&rotation=0&zoom=1')
        data = self.client.get('/pi?mac=aa:bb:cc:dd:ee:ff').get_json()
        self.assertEqual(data["name"], "lobby")
        self.assertEqual(data["status"], 0)

    def test_delete_unknown_mac(self):
        self.assertEqual(self.client.get('/delete?mac=nope').status_code, 404)

    def test_forget_unknown_mac(self):
        self.assertEqual(self.client.get('/forget?mac=nope').status_code, 404)

    def test_forget_removes_device(self):
        self.client.get('/update?mac=aa:bb:cc:dd:ee:ff&name=x&url=http://e.com'
                        '&rotation=0&zoom=1')
        self.assertEqual(self.client.get('/forget?mac=aa:bb:cc:dd:ee:ff').status_code, 200)
        self.assertEqual(self.client.get('/forget?mac=aa:bb:cc:dd:ee:ff').status_code, 404)

    def test_testcard_requires_valid_state(self):
        self._register_pi()
        self.assertEqual(self.client.get('/testcard?mac=aa:bb:cc:dd:ee:ff').status_code, 400)
        self.assertEqual(
            self.client.get('/testcard?mac=aa:bb:cc:dd:ee:ff&state=bogus').status_code, 400)

    def test_testcard_calls_pi(self):
        self._register_pi()
        with mock.patch('requests.get') as get:
            response = self.client.get('/testcard?mac=aa:bb:cc:dd:ee:ff&state=on')
            self.assertEqual(response.status_code, 200)
            get.assert_called_with('http://10.0.0.2/testcard/on', timeout=(5, 10))

    def test_testcard_does_not_change_configured_url(self):
        self.client.get('/update?mac=aa:bb:cc:dd:ee:ff&name=a&url=http://e.com'
                        '&rotation=0&zoom=1')
        self.client.get('/pi?mac=aa:bb:cc:dd:ee:ff&ip=10.0.0.2')
        with mock.patch('requests.get'):
            self.client.get('/testcard?mac=aa:bb:cc:dd:ee:ff&state=on')
        data = self.client.get('/pi?mac=aa:bb:cc:dd:ee:ff').get_json()
        self.assertEqual(data['url'], 'http://e.com')

    def test_testcardall_requires_valid_state(self):
        self.assertEqual(self.client.get('/testcardall').status_code, 400)

    def test_testcardall_calls_every_configured_pi(self):
        self.client.get('/update?mac=aa:bb:cc:dd:ee:ff&name=a&url=http://e.com'
                        '&rotation=0&zoom=1')
        self.client.get('/update?mac=11:22:33:44:55:66&name=b&url=http://e.com'
                        '&rotation=0&zoom=1')
        self.client.get('/pi?mac=aa:bb:cc:dd:ee:ff&ip=10.0.0.2')
        self.client.get('/pi?mac=11:22:33:44:55:66&ip=10.0.0.3')
        with mock.patch('requests.get') as get:
            response = self.client.get('/testcardall?state=off')
            self.assertEqual(response.status_code, 200)
            self.assertEqual(get.call_count, 2)
            get.assert_any_call('http://10.0.0.2/testcard/off', timeout=(5, 10))
            get.assert_any_call('http://10.0.0.3/testcard/off', timeout=(5, 10))

    def test_testcardall_skips_unreachable_pi(self):
        self.client.get('/update?mac=aa:bb:cc:dd:ee:ff&name=a&url=http://e.com'
                        '&rotation=0&zoom=1')
        self.client.get('/pi?mac=aa:bb:cc:dd:ee:ff&ip=10.0.0.2')
        with mock.patch('requests.get', side_effect=requests.exceptions.ConnectionError):
            response = self.client.get('/testcardall?state=on')
            self.assertEqual(response.status_code, 200)


class TestSchemaMigration(unittest.TestCase):

    def test_adds_frequency_to_existing_db(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db_path = os.path.join(tmp.name, "db.sqlite3")
        con = sqlite3.connect(db_path)
        con.execute('CREATE TABLE pis (mac TEXT PRIMARY KEY, name TEXT, last_seen_ip TEXT, last_seen_timestamp INTEGER, url TEXT, rotation INT, zoom INT, version TEXT, os TEXT, hardware TEXT)')
        con.execute("INSERT INTO pis (mac, name, url) VALUES ('aa:bb:cc:dd:ee:ff', 'old', 'http://e.com')")
        con.commit()
        con.close()

        client = _load_app(db_path).test_client()
        data = client.get('/pi?mac=aa:bb:cc:dd:ee:ff').get_json()
        self.assertEqual(data["name"], "old")
        self.assertIn("frequency", data)
        self.assertIsNone(data["frequency"])


if __name__ == '__main__':
    unittest.main()
