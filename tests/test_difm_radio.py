import asyncio
import os
import stat
import sys
import tempfile
import unittest
from unittest import mock

os.environ["DIFM_RADIO_STATE"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import difm_radio as d

KEY = "abcdef0123456789"


def ch(key, name, tags=(), about=""):
    return {"key": key, "name": name, "tags": list(tags), "about": about, "logo": ""}


CAT = [ch("vocaltrance", "Vocal Trance", ["Trance", "Vocal"]), ch("trance", "Trance", ["Trance"]),
       ch("techno", "Techno", ["Techno"], "hypnotic, near trance"), ch("deephouse", "Deep House", ["House"])]


class Search(unittest.TestCase):
    def keys(self, *a):
        return [c["key"] for c in d.search(CAT, *a)]

    def test_search(self):
        self.assertEqual(self.keys(), [c["key"] for c in CAT])
        self.assertEqual(self.keys(None, None), [c["key"] for c in CAT])
        self.assertEqual(self.keys("trance"), ["trance", "vocaltrance", "techno"])
        self.assertEqual(self.keys("DI.FM deephouse"), ["deephouse"])
        self.assertEqual(self.keys("di.fm"), [c["key"] for c in CAT])
        self.assertEqual(self.keys("", "house"), ["deephouse"])
        self.assertEqual(self.keys("jazz"), [])

    def test_limit(self):
        self.assertEqual(len(d.search([ch(str(i), "x") for i in range(101)])), 60)

    def test_catalog(self):
        chans = [{"key": k, "name": k, "images": {"square": "//h/a.png{?size}"}} for k in ("a", "b", "dead")]
        filters = [{"key": "popular", "name": "Popular", "genre": False, "channels": [{"key": "b"}, {"key": "a"}]},
                   {"key": "house", "name": "House", "genre": True, "channels": [{"key": "a"}]}]
        out = d.build_catalog(chans, filters, [{"key": "a"}, {"key": "b"}])
        self.assertEqual([c["key"] for c in out], ["b", "a"])
        self.assertEqual(out[1]["tags"], ["House"])
        self.assertEqual(out[0]["logo"], "https://h/a.png?size=300x300")


class Settings(unittest.TestCase):
    def setUp(self):
        if os.path.exists(d.SETTINGS):
            os.remove(d.SETTINGS)
        self.app = d.App()
        self.app.catalog = CAT

    def save(self, problem="", **v):
        with mock.patch.object(d, "check_key", return_value=problem):
            return asyncio.run(self.app.settings_save({"values": v}))

    def test_flow(self):
        with self.assertRaises(d.ica.Error):
            asyncio.run(self.app.radio_search({}))
        self.assertIn("errors", self.save(listen_key=None))
        self.assertIn("errors", self.save(listen_key="a&b=c/../x"))
        self.assertIn("errors", self.save("refused", listen_key=KEY))
        self.assertFalse(os.path.exists(d.SETTINGS))
        self.assertEqual(self.save(listen_key=KEY, quality="premium_high"), {})
        self.assertEqual(stat.S_IMODE(os.stat(d.SETTINGS).st_mode), 0o600)
        self.assertEqual(self.save(listen_key=None, quality="premium"), {})
        self.assertEqual(d.load_settings(), {"listen_key": KEY, "quality": "premium"})
        self.assertNotIn(KEY, str(asyncio.run(self.app.settings_get({}))))
        s = asyncio.run(self.app.radio_search({"query": "trance"}))["stations"][0]
        self.assertEqual(s["url"], f"https://listen.di.fm/premium/trance.pls?listen_key={KEY}")
        self.assertEqual(s["bitrate"], 128)


if __name__ == "__main__":
    unittest.main()
