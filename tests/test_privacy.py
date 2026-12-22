"""Privacy scan: no home-directory paths or real e-mail addresses anywhere in git history."""

from __future__ import annotations

import re
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# Built from parts so this file does not match itself.
HOME_PATH = re.compile("/" + "Users/[A-Za-z0-9._-]+/|/" + "home/[A-Za-z0-9._-]+/")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_EMAIL = re.compile(r"@(users\.noreply\.github\.com|example\.(com|org|net|invalid))$")


class TestPrivacy(unittest.TestCase):

    def history(self) -> str:
        r = subprocess.run(["git", "-C", str(REPO), "log", "--all", "-p", "--format=%an <%ae>%n%B"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            self.skipTest("not a git checkout")
        return r.stdout

    def test_no_home_paths(self) -> None:
        hits = sorted(set(HOME_PATH.findall(self.history())))
        self.assertEqual(hits, [], "home-directory paths in history")

    def test_only_example_or_noreply_emails(self) -> None:
        hits = sorted({e for e in EMAIL.findall(self.history()) if not ALLOWED_EMAIL.search(e)})
        self.assertEqual(hits, [], "real e-mail addresses in history")


if __name__ == "__main__":
    unittest.main()
