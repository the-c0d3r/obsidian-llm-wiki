"""Tests for tool/wiki.py. Run from the repo root: python3 -m unittest"""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CLI = REPO / "tool" / "wiki.py"
FIXTURE = REPO / "tests" / "fixtures" / "vault"


def run(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CLI), *args],
                          cwd=cwd, capture_output=True, text=True)


def snapshot(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.parts}


def git(vault: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(vault), "-c", "user.name=test", "-c", "user.email=test@example.com",
                    *args], check=True, capture_output=True)


class VaultTest(unittest.TestCase):
    """Each test works on a fresh copy of the fixture vault, under git with three operations."""

    OPERATIONS = ["ingest: Spaced repetition basics", "save: Study schedule", "query: Interleaving"]

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = self.tmp / "vault"
        shutil.copytree(FIXTURE, self.vault)
        git(self.vault, "init", "-q")
        git(self.vault, "add", ".")
        for message in self.OPERATIONS:
            git(self.vault, "commit", "-q", "--allow-empty", "-m", message)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    def wiki(self, *args: str) -> subprocess.CompletedProcess:
        return run(*args, "--vault", str(self.vault))


class TestVaultResolution(VaultTest):

    def test_vault_flag(self) -> None:
        r = self.wiki("peek")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_inside_vault_without_flag(self) -> None:
        r = run("peek", cwd=self.vault)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_unrelated_directory_fails_without_writes(self) -> None:
        other = self.tmp / "elsewhere"
        other.mkdir()
        before = snapshot(self.tmp)
        r = run("peek", cwd=other)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not a vault", r.stderr)
        self.assertEqual(snapshot(self.tmp), before)


class TestPeek(VaultTest):

    def test_hot_cache_without_frontmatter(self) -> None:
        out = self.wiki("peek").stdout
        self.assertIn("Active Threads", out)
        self.assertNotIn("type: meta", out)

    def test_recent_operations_newest_first(self) -> None:
        out = self.wiki("peek", "--n", "2").stdout
        self.assertLess(out.index("query: Interleaving"), out.index("save: Study schedule"))
        self.assertNotIn("ingest: Spaced repetition basics", out)

    def test_page_count_excludes_special_files(self) -> None:
        self.assertIn("Pages: 3", self.wiki("peek").stdout)

    def test_lists_unfinished_ops(self) -> None:
        self.assertNotIn("Unfinished", self.wiki("peek").stdout)
        (self.vault / ".drafts" / "ingest-20260113-a").mkdir(parents=True)
        self.assertIn("Unfinished operations in .drafts/: ingest-20260113-a", self.wiki("peek").stdout)

    def test_vault_without_git(self) -> None:
        shutil.rmtree(self.vault / ".git")
        r = self.wiki("peek")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("(no git history)", r.stdout)


class TestFind(VaultTest):

    def test_title_match_prints_path_title_summary(self) -> None:
        out = self.wiki("find", "interleaving").stdout.strip()
        self.assertEqual(out, "wiki/concepts/Interleaving.md | Interleaving | "
                              "Mixing different topics or problem types within one study session.")

    def test_alias_block_list(self) -> None:
        self.assertIn("Spaced Repetition.md", self.wiki("find", "distributed").stdout)

    def test_tag_inline_list(self) -> None:
        self.assertIn("Spaced Repetition.md", self.wiki("find", "memory").stdout)

    def test_all_words_must_match(self) -> None:
        out = self.wiki("find", "learning", "mixing").stdout
        self.assertIn("Interleaving.md", out)
        self.assertNotIn("Spaced Repetition.md", out)

    def test_title_hits_first(self) -> None:
        lines = self.wiki("find", "spaced").stdout.splitlines()
        self.assertTrue(lines[0].startswith("wiki/concepts/Spaced Repetition.md"))

    def test_limit(self) -> None:
        out = self.wiki("find", "learning", "--limit", "1").stdout
        self.assertIn("(2 more; add words to narrow the search)", out)

    def test_special_files_excluded(self) -> None:
        self.assertEqual(self.wiki("find", "hot", "cache").stdout.strip(), "(no matches)")


PAGE_HEAD = '---\ntitle: "{title}"\nsummary: "test page"\n---\n\n'


class TestLint(VaultTest):

    def page(self, rel: str, text: str, head: str = PAGE_HEAD) -> None:
        path = self.vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(head.format(title=path.stem) + text)

    def findings(self, *extra: str) -> list[str]:
        r = self.wiki("lint", *extra)
        return r.stdout.splitlines()[:-1]

    def test_clean_vault(self) -> None:
        r = self.wiki("lint")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("0 finding(s) in 3 page(s)", r.stdout)

    def test_dead_link_with_line_and_exit_code(self) -> None:
        self.page("wiki/concepts/A.md", "See [[Interleaving]].\n\nAnd [[Nowhere]].\n")
        r = self.wiki("lint")
        self.assertEqual(r.returncode, 1)
        self.assertIn("wiki/concepts/A.md:8: dead link: [[Nowhere]]", r.stdout)

    def test_alias_heading_path_and_embed_links_resolve(self) -> None:
        (self.vault / "_attachments").mkdir()
        (self.vault / "_attachments" / "chart.png").write_bytes(b"png")
        self.page("wiki/concepts/A.md", "[[Interleaving|mixing]] [[Spaced Repetition#History]] "
                                        "[[concepts/Interleaving]] ![[chart.png]] [[interleaving]]\n")
        self.assertNotIn("dead link", "\n".join(self.findings()))

    def test_missing_attachment_is_dead(self) -> None:
        self.page("wiki/concepts/A.md", "See [[Interleaving]] ![[missing.png]]\n")
        self.assertIn("wiki/concepts/A.md:6: dead link: [[missing.png]]", self.findings())

    def test_links_in_code_ignored(self) -> None:
        self.page("wiki/concepts/A.md", "See [[Interleaving]] and `[[Nope]]`.\n\n```\n[[Nope]]\n```\n")
        self.assertNotIn("dead link", "\n".join(self.findings()))

    def test_dead_link_in_frontmatter(self) -> None:
        head = '---\ntitle: "{title}"\nsummary: "s"\nrelated:\n  - "[[Nope]]"\n---\n\n'
        self.page("wiki/concepts/A.md", "See [[Interleaving]].\n", head)
        self.assertIn("wiki/concepts/A.md:5: dead link: [[Nope]]", self.findings())

    def test_missing_summary_and_frontmatter(self) -> None:
        self.page("wiki/concepts/A.md", "See [[B]].\n", '---\ntitle: "{title}"\n---\n\n')
        self.page("wiki/concepts/B.md", "See [[A]].\n", "")
        out = self.findings()
        self.assertIn("wiki/concepts/A.md:1: frontmatter: no summary", out)
        self.assertIn("wiki/concepts/B.md:1: frontmatter: missing", out)

    def test_hard_wrap(self) -> None:
        self.page("wiki/concepts/A.md",
                  "# Heading\nFirst line of a paragraph\nthat continues here.\n\n"
                  "- list item\n- another item\n\n| a | b |\n| - | - |\n\nSee [[Interleaving]].\n")
        wraps = [f for f in self.findings() if "hard wrap" in f]
        self.assertEqual(wraps, ["wiki/concepts/A.md:8: hard wrap: sentence continues on a new line"])

    def test_intentional_line_breaks_not_wraps(self) -> None:
        self.page("wiki/concepts/A.md",
                  "**Source:** example.com, 2026\n**Date:** 2026\n\n"
                  "Run this first\n```\nls\n```\nthen check the output. See [[Interleaving]].\n"
                  "A sentence ends here.\nanother starts lowercase.\n")
        self.assertNotIn("hard wrap", "\n".join(self.findings()))

    def test_escaped_pipe_in_table_link(self) -> None:
        self.page("wiki/concepts/A.md", "| page |\n| - |\n| [[Interleaving\\|mixing]] |\n")
        self.assertNotIn("dead link", "\n".join(self.findings()))

    def test_orphan_ignores_hot_cache_and_self_links(self) -> None:
        self.page("wiki/concepts/Lonely.md", "I link to [[Lonely]] and [[Interleaving]].\n")
        hot = self.vault / "wiki" / "hot.md"
        hot.write_text(hot.read_text() + "\n- [[Lonely]]\n")
        self.assertIn("wiki/concepts/Lonely.md:1: orphan: no page links here", self.findings())

    def test_drafts_resolve_against_vault_and_each_other(self) -> None:
        pages_dir = ".drafts/op1/pages/wiki/concepts"
        self.page(f"{pages_dir}/New A.md", "See [[New B]] and [[Interleaving]] and [[Missing]].\n")
        self.page(f"{pages_dir}/New B.md", "Unlinked draft, no orphan check.\n")
        r = self.wiki("lint", "--drafts", "op1")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout.splitlines(), [
            "wiki/concepts/New A.md:6: dead link: [[Missing]]",
            "1 finding(s) in 2 page(s)",
        ])

    def test_unknown_drafts_op(self) -> None:
        r = self.wiki("lint", "--drafts", "nope")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no drafts at .drafts/nope/pages", r.stderr)


class TestLookup(VaultTest):
    PAGE = "wiki/sources/spaced-repetition-basics.md"
    RAW = "raw/articles/spaced-repetition-basics.md"

    def test_url_match_ignores_trailing_slash(self) -> None:
        out = self.wiki("lookup", "--url", "https://example.com/spaced-repetition-basics/").stdout
        self.assertEqual(out.strip(), f"ingested:2026-01-10:{self.PAGE}")

    def test_unknown_url_is_new(self) -> None:
        out = self.wiki("lookup", "--url", "https://example.com/other").stdout
        self.assertEqual(out.strip(), "new")

    def test_source_unchanged(self) -> None:
        out = self.wiki("lookup", "--source", self.RAW).stdout
        self.assertEqual(out.strip(), f"ingested:2026-01-10:{self.PAGE}:unchanged")

    def test_source_changed(self) -> None:
        with (self.vault / self.RAW).open("a") as f:
            f.write("\nEdited.\n")
        out = self.wiki("lookup", "--source", self.RAW).stdout
        self.assertEqual(out.strip(), f"ingested:2026-01-10:{self.PAGE}:changed")

    def test_source_missing_raw_file(self) -> None:
        (self.vault / self.RAW).unlink()
        out = self.wiki("lookup", "--source", self.RAW).stdout
        self.assertEqual(out.strip(), f"ingested:2026-01-10:{self.PAGE}:missing")

    def test_source_folder_page_found_whatever_its_type(self) -> None:
        page = self.vault / self.PAGE
        page.write_text(page.read_text().replace("type: source", "type: article"))
        out = self.wiki("lookup", "--url", "https://example.com/spaced-repetition-basics").stdout
        self.assertEqual(out.strip(), f"ingested:2026-01-10:{self.PAGE}")

    def test_unrecorded_source_is_new(self) -> None:
        out = self.wiki("lookup", "--source", "raw/articles/other.md").stdout
        self.assertEqual(out.strip(), "new")


if __name__ == "__main__":
    unittest.main()
