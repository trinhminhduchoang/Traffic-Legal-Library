import re
import unittest

from config import APP_NAME, APP_VERSION, BASE_DIR


class ReleaseVersionTests(unittest.TestCase):
    def test_version_file_matches_application_version(self):
        version_file = (BASE_DIR / "VERSION").read_text(encoding="utf-8").strip()
        self.assertEqual(version_file, APP_VERSION)

    def test_release_version_uses_semantic_version_format(self):
        self.assertRegex(APP_VERSION, re.compile(r"^\d+\.\d+\.\d+$"))
        self.assertEqual(APP_NAME, "TrafficLaw Library")


if __name__ == "__main__":
    unittest.main()
