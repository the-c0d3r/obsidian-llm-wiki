"""Tests for tool/wiki.py. Run from the repo root: python3 -m unittest"""

from __future__ import annotations

import datetime
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CLI = REPO / "tool" / "wiki.py"
FIXTURE = REPO / "tests" / "fixtures" / "vault"


def run(*args: str, cwd: Path | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(CLI), *args], cwd=cwd, capture_output=True, text=True,
                          env={**os.environ, **(env or {})})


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

    def test_recently_worked_on_newest_first(self) -> None:
        self.assertIn("## Recently worked on", self.wiki("peek").stdout)
        page = self.vault / "wiki/concepts/Interleaving.md"
        page.write_text(page.read_text() + "\nMore.\n")
        git(self.vault, "commit", "-qam", "save: Interleaving")
        recent = self.wiki("peek").stdout.split("## Recently worked on")[1].strip().splitlines()[0]
        self.assertTrue(recent.startswith("concepts/Interleaving, "), recent)

    def test_maintenance_commits_not_listed(self) -> None:
        page = self.vault / "wiki/concepts/Interleaving.md"
        page.write_text(page.read_text() + "\nMore.\n")
        git(self.vault, "commit", "-qam", "migrate: bulk rename of fields")
        out = self.wiki("peek", "--n", "1").stdout
        self.assertIn("migrate: bulk rename", out)
        self.assertNotIn("Recently worked on", out)

    def test_deleted_pages_not_listed(self) -> None:
        git(self.vault, "rm", "-q", "wiki/concepts/Interleaving.md")
        git(self.vault, "commit", "-qm", "merge: Interleaving")
        self.assertNotIn("concepts/Interleaving", self.wiki("peek").stdout)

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

    def test_partial_match_fallback(self) -> None:
        out = self.wiki("find", "interleaving", "quantum").stdout.splitlines()
        self.assertEqual(out[0], "(no page matches every word; pages matching the most words first)")
        self.assertTrue(out[1].startswith("wiki/concepts/Interleaving.md"))

    def test_quoted_phrase_is_split_into_words(self) -> None:
        self.assertEqual(self.wiki("find", "spaced intervals").stdout, self.wiki("find", "spaced", "intervals").stdout)

    def test_full_matches_hide_partial_ones(self) -> None:
        out = self.wiki("find", "spaced", "intervals").stdout
        self.assertNotIn("no page matches", out)
        self.assertNotIn("Interleaving", out)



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

    def test_orphan_ignores_self_links(self) -> None:
        self.page("wiki/concepts/Lonely.md", "I link to [[Lonely]] and [[Interleaving]].\n")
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

    def test_drafted_raw_sources_not_linted(self) -> None:
        self.page(".drafts/op1/pages/raw/articles/capture.md", "Captured text\nwrapped mid sentence.\n", "")
        self.page(".drafts/op1/pages/wiki/sources/capture.md", "From [[Interleaving]].\n")
        r = self.wiki("lint", "--drafts", "op1")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("0 finding(s) in 1 page(s)", r.stdout)

    def test_non_portable_filename(self) -> None:
        self.page("wiki/concepts/Caf\u00e9: Notes.md", "See [[Interleaving]].\n")
        self.assertIn("wiki/concepts/Caf\u00e9: Notes.md:1: filename: not portable", "\n".join(self.findings()))

    def test_unknown_drafts_op(self) -> None:
        r = self.wiki("lint", "--drafts", "nope")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no drafts at .drafts/nope/pages", r.stderr)


class TestPromote(VaultTest):
    NEW = "wiki/concepts/Retrieval Practice.md"
    NEW_TEXT = PAGE_HEAD.format(title="Retrieval Practice") + "Testing yourself beats rereading. See [[Spaced Repetition]].\n"

    def setUp(self) -> None:
        super().setUp()
        git(self.vault, "config", "user.name", "tester")
        git(self.vault, "config", "user.email", "tester@example.com")

    def draft(self, rel: str, text: str, op: str = "op1") -> None:
        path = self.vault / ".drafts" / op / "pages" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def promote(self, *extra: str, op: str = "op1", msg: str = "ingest: Retrieval practice"):
        return self.wiki("promote", op, "-m", msg, *extra)

    def check(self, *extra: str, op: str = "op1", msg: str = "ingest: Retrieval practice"):
        return self.wiki("check", op, "-m", msg, *extra)

    def head(self) -> tuple[str, list[str]]:
        show = subprocess.run(["git", "-C", str(self.vault), "show", "--name-only", "--format=%s", "HEAD"],
                              capture_output=True, text=True).stdout.split("\n")
        return show[0], [l for l in show[1:] if l]

    def test_dry_run_writes_only_the_diff_file(self) -> None:
        self.draft(self.NEW, self.NEW_TEXT)
        before = snapshot(self.vault)
        r = self.check()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.strip(),
                         "1 to write, 0 unchanged, 0 to delete; diff in .drafts/op1/changes.diff")
        diff = (self.vault / ".drafts/op1/changes.diff").read_text()
        self.assertIn(f"+++ b/{self.NEW}", diff)
        self.assertIn("+Testing yourself beats rereading.", diff)
        self.assertIn("Commit message: ingest: Retrieval practice", diff)
        after = snapshot(self.vault)
        del after[".drafts/op1/changes.diff"]
        self.assertEqual(after, before)

    def test_check_refuses_but_still_writes_diff(self) -> None:
        self.draft(self.NEW, self.NEW_TEXT + "Broken [[Nowhere]].\n")
        r = self.check()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("dead link: [[Nowhere]]", r.stdout)
        self.assertIn("+Broken [[Nowhere]].", (self.vault / ".drafts/op1/changes.diff").read_text())

    def existing_page_with_dead_link(self) -> Path:
        rel = "wiki/concepts/Interleaving.md"
        page = self.vault / rel
        page.write_text(page.read_text() + "\nOld link to [[Gone]].\n")
        git(self.vault, "commit", "-qam", "old dead link")
        self.wiki("draft", "op1", rel)
        return self.vault / ".drafts/op1/pages" / rel

    def test_existing_finding_only_warns(self) -> None:
        copy = self.existing_page_with_dead_link()
        copy.write_text(copy.read_text() + "\nA requested addition.\n")
        r = self.promote()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("existing, not blocking: wiki/concepts/Interleaving.md:", r.stdout)
        self.assertIn("dead link: [[Gone]]", r.stdout)

    def test_new_finding_on_same_page_blocks(self) -> None:
        copy = self.existing_page_with_dead_link()
        copy.write_text(copy.read_text() + "\nNew link to [[Nowhere]].\n")
        r = self.promote()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("dead link: [[Nowhere]]", r.stdout.split("ERR")[0].split("existing, not blocking")[-1])

    def test_link_to_page_deleted_in_same_op_blocks(self) -> None:
        self.draft(self.NEW, self.NEW_TEXT + "See [[Interleaving]].\n")
        sr = self.vault / "wiki/concepts/Spaced Repetition.md"
        self.draft("wiki/concepts/Spaced Repetition.md", sr.read_text().replace("Pairs well with [[Interleaving]].", ""))
        r = self.promote("--delete", "wiki/concepts/Interleaving.md")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Retrieval Practice.md:", r.stdout)
        self.assertIn("dead link: [[Interleaving]]", r.stdout)

    def test_promote_writes_commits_only_op_paths_and_clears_drafts(self) -> None:
        (self.vault / "wiki" / "scratch-note.md").write_text("user's unrelated uncommitted edit\n")
        self.draft(self.NEW, self.NEW_TEXT)
        r = self.promote()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("promoted op1: 1 written, 0 unchanged, 0 deleted, commit", r.stdout)
        written = (self.vault / self.NEW).read_text()
        self.assertEqual(re.sub(r"^(creation|modified)_date: .*\n", "", written, flags=re.M), self.NEW_TEXT)
        self.assertEqual(self.head(), ("ingest: Retrieval practice", [self.NEW]))
        self.assertFalse((self.vault / ".drafts" / "op1").exists())
        self.assertTrue((self.vault / "wiki" / "scratch-note.md").exists())

    def test_promote_reports_new_changed_and_deleted_pages(self) -> None:
        sr = self.vault / "wiki/concepts/Spaced Repetition.md"
        self.draft("wiki/concepts/Spaced Repetition.md",
                   sr.read_text().replace("Pairs well with [[Interleaving]].", "Mix topics in a session too."))
        self.draft(self.NEW, self.NEW_TEXT)
        r = self.promote("--delete", "wiki/concepts/Interleaving.md")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, rf"new +{re.escape(self.NEW)}  \+\d+")
        self.assertIn("changed  wiki/concepts/Spaced Repetition.md  +1 -1", r.stdout)
        self.assertRegex(r.stdout, r"\n +\+Review at increasing intervals\..*Mix topics in a session too\.")
        self.assertNotIn("modified_date", r.stdout)
        self.assertIn("deleted  wiki/concepts/Interleaving.md", r.stdout)
        self.assertIn(f"obsidian://open?vault={self.vault.name}&file=wiki%2Fconcepts%2FSpaced%20Repetition.md", r.stdout)

    def test_new_page_gets_creation_and_modified_date(self) -> None:
        self.draft(self.NEW, self.NEW_TEXT)
        self.promote()
        fm = (self.vault / self.NEW).read_text().split("---")[1]
        self.assertRegex(fm, r"\ncreation_date: \d{4}-\d\d-\d\d \d\d:\d\d\nmodified_date: \d{4}-\d\d-\d\d \d\d:\d\d\n")

    def test_existing_page_keeps_creation_date_and_gets_new_modified_date(self) -> None:
        rel = "wiki/concepts/Interleaving.md"
        page = self.vault / rel
        page.write_text(page.read_text().replace('title: "Interleaving"',
                        'title: "Interleaving"\ncreation_date: 2020-01-02 03:04\nmodified_date: 2020-01-02 03:04'))
        git(self.vault, "commit", "-qam", "dates")
        self.wiki("draft", "op1", rel)
        copy = self.vault / ".drafts/op1/pages" / rel
        copy.write_text(copy.read_text() + "\nMore.\n")
        r = self.promote()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = page.read_text()
        self.assertIn("creation_date: 2020-01-02 03:04", text)
        self.assertNotIn("modified_date: 2020-01-02 03:04", text)
        self.assertRegex(text, r"modified_date: \d{4}-\d\d-\d\d \d\d:\d\d")

    def test_unchanged_page_not_restamped(self) -> None:
        rel = "wiki/concepts/Interleaving.md"
        self.wiki("draft", "op1", rel)
        self.draft(self.NEW, self.NEW_TEXT)
        r = self.promote()
        self.assertIn("1 written, 1 unchanged", r.stdout)
        self.assertNotIn("modified_date", (self.vault / rel).read_text())

    def test_raw_files_not_stamped(self) -> None:
        raw = "raw/articles/new.md"
        self.draft(raw, "---\nurl: x\n---\n\nText.\n")
        self.draft(self.NEW, self.NEW_TEXT)
        self.promote()
        self.assertEqual((self.vault / raw).read_text(), "---\nurl: x\n---\n\nText.\n")

    def test_lint_findings_block(self) -> None:
        self.draft(self.NEW, self.NEW_TEXT + "Broken [[Nowhere]].\n")
        before = snapshot(self.vault)
        r = self.promote()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("dead link: [[Nowhere]]", r.stdout)
        self.assertEqual(snapshot(self.vault), before)

    def test_draft_outside_wiki_or_raw_refused(self) -> None:
        self.draft("notes/x.md", self.NEW_TEXT)
        r = self.promote()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("drafts may only target wiki/ or raw/", r.stdout)

    def test_raw_is_immutable(self) -> None:
        raw = "raw/articles/spaced-repetition-basics.md"
        self.draft(raw, "different content\n")
        r = self.promote()
        self.assertIn("raw sources are immutable", r.stdout)
        self.assertNotEqual(r.returncode, 0)

    def test_identical_raw_is_unchanged(self) -> None:
        raw = "raw/articles/spaced-repetition-basics.md"
        self.draft(raw, (self.vault / raw).read_text())
        self.draft(self.NEW, self.NEW_TEXT)
        r = self.promote()
        self.assertIn("1 written, 1 unchanged", r.stdout)

    def test_uncommitted_user_edit_refused(self) -> None:
        page = self.vault / "wiki/concepts/Interleaving.md"
        page.write_text(page.read_text() + "\nMy unsaved thought.\n")
        self.draft("wiki/concepts/Interleaving.md", PAGE_HEAD.format(title="Interleaving") + "See [[Spaced Repetition]].\n")
        r = self.promote()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("wiki/concepts/Interleaving.md: has uncommitted changes", r.stdout)
        self.assertIn("My unsaved thought.", page.read_text())

    def test_vault_without_commits_named_once(self) -> None:
        shutil.rmtree(self.vault / ".git")                       # history wiped, files kept
        git(self.vault, "init", "-q")
        self.draft("wiki/concepts/Interleaving.md", PAGE_HEAD.format(title="Interleaving") + "See [[Spaced Repetition]].\n")
        r = self.promote()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("vault has no commits", r.stdout)
        self.assertNotIn("uncommitted changes", r.stdout)

    def test_rerun_after_crash_before_commit(self) -> None:
        self.draft(self.NEW, self.NEW_TEXT)
        stamped = self.NEW_TEXT.replace("\n---\n", "\ncreation_date: 2026-01-01 09:00\nmodified_date: 2026-01-01 09:00\n---\n", 1)
        (self.vault / self.NEW).write_text(stamped)             # promote wrote it, then died
        r = self.promote()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("0 written, 1 unchanged", r.stdout)
        self.assertEqual(self.head(), ("ingest: Retrieval practice", [self.NEW]))

    def test_rerun_after_commit_before_cleanup(self) -> None:
        self.draft(self.NEW, self.NEW_TEXT)
        self.promote()
        self.draft(self.NEW, self.NEW_TEXT)                      # drafts survived a crash
        r = self.promote()
        self.assertIn("nothing to commit", r.stdout)
        self.assertFalse((self.vault / ".drafts" / "op1").exists())

    def test_delete_refused_while_linked(self) -> None:
        (self.vault / ".drafts" / "op1").mkdir(parents=True)
        r = self.promote("--delete", "wiki/concepts/Interleaving.md", msg="merge: Interleaving")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("wiki/concepts/Spaced Repetition.md: still links to deleted page [[Interleaving]]", r.stdout)
        self.assertTrue((self.vault / "wiki/concepts/Interleaving.md").exists())

    def test_merge_deletes_page_and_relinks(self) -> None:
        sr = self.vault / "wiki/concepts/Spaced Repetition.md"
        self.draft("wiki/concepts/Spaced Repetition.md",
                   sr.read_text().replace("Pairs well with [[Interleaving]].", "Mix topics in a session too."))
        r = self.promote("--delete", "wiki/concepts/Interleaving.md", msg="merge: Interleaving into Spaced Repetition")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 written, 0 unchanged, 1 deleted", r.stdout)
        self.assertFalse((self.vault / "wiki/concepts/Interleaving.md").exists())
        msg, files = self.head()
        self.assertEqual(sorted(files), ["wiki/concepts/Interleaving.md", "wiki/concepts/Spaced Repetition.md"])

    def test_delete_only_wiki_pages(self) -> None:
        (self.vault / ".drafts" / "op1").mkdir(parents=True)
        r = self.promote("--delete", "raw/articles/spaced-repetition-basics.md", msg="x")
        self.assertIn("only wiki pages can be deleted", r.stdout)

    def test_draft_copies_page_once_for_editing(self) -> None:
        rel = "wiki/concepts/Interleaving.md"
        r = self.wiki("draft", "op1", rel)
        self.assertEqual(r.stdout.strip(), f".drafts/op1/pages/{rel}")
        copy = self.vault / ".drafts/op1/pages" / rel
        self.assertEqual(copy.read_text(), (self.vault / rel).read_text())
        copy.write_text(copy.read_text() + "\nEdited.\n")
        self.wiki("draft", "op1", rel)                       # a second call keeps the edit
        self.assertIn("Edited.", copy.read_text())
        r = self.check()
        self.assertIn("1 to write, 0 unchanged", r.stdout)
        self.assertIn("+Edited.", (self.vault / ".drafts/op1/changes.diff").read_text())

    def test_draft_refuses_non_pages(self) -> None:
        for bad in ["raw/articles/spaced-repetition-basics.md", "wiki/concepts/Nope.md", "../x.md"]:
            self.assertNotEqual(self.wiki("draft", "op1", bad).returncode, 0, bad)

    def test_missing_operation(self) -> None:
        r = self.promote()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no operation at .drafts/op1", r.stderr)

    def test_empty_message_refused(self) -> None:
        self.draft(self.NEW, self.NEW_TEXT)
        r = self.promote(msg="  ")
        self.assertNotEqual(r.returncode, 0)

    def test_non_portable_filename_refused(self) -> None:
        rel = "wiki/concepts/Café — Notes.md"
        self.draft(rel, PAGE_HEAD.format(title="Café — Notes") + "See [[Spaced Repetition]].\n")
        r = self.promote()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("filename: not portable", r.stdout)
        self.assertFalse((self.vault / rel).exists())


FAKE_DEFUDDLE = """import json, sys
url = sys.argv[2]
assert sys.argv[3:] == ["--json", "--md"], sys.argv
if "fail" in url:
    sys.exit("fetch error: 403")
page = {"title": "", "author": "", "published": "", "site": "example"}
if "short" in url:
    page["content"] = "Subscribe to read."
elif "chart" in url:
    labels = '<title>Reward by model</title><text x="1">Opus 0.77</text><text x="2">Haiku 0.43</text>' if "bare" not in url else ''
    geometry = '<path d="' + 'M 1 2 L 3 4 ' * 400 + '"/>'
    page["content"] = ("# Article\\n\\n" + "Full article text. " * 60 + '\\n\\n<svg viewBox="0 0 9 9" aria-label="Bar chart of reward">'
                       + labels + geometry + '</svg>\\n\\nAfter the chart.')
else:
    page["content"] = "# Article\\n\\n" + "Full article text. " * 60
if "essay" in url:
    page.update(title='The "Bitter" Lesson', author="Rich Sutton", published="2019-03-13T00:00:00+00:00")
print(json.dumps(page))
"""


class TestCapture(VaultTest):

    def setUp(self) -> None:
        super().setUp()
        fake = self.tmp / "fake_defuddle.py"
        fake.write_text(FAKE_DEFUDDLE)
        self.env = {"WIKI_DEFUDDLE": f"{sys.executable} {fake}"}
        self.today = datetime.date.today().isoformat()

    def capture(self, *args: str):
        return run("capture", *args, "--vault", str(self.vault), env=self.env)

    def test_saves_into_op_drafts_with_frontmatter(self) -> None:
        r = self.capture("https://example.com/posts/My-Great_Post.html", "--op", "op1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rel = f".drafts/op1/pages/raw/articles/my-great-post-{self.today}.md"
        self.assertEqual(r.stdout.strip(), f"{rel} | 182 words")
        text = (self.vault / rel).read_text()
        self.assertTrue(text.startswith(f'---\nurl: "https://example.com/posts/My-Great_Post.html"\nfetched: {self.today}\n'))
        self.assertIn("Full article text.", text)

    def test_title_author_and_date_kept_in_frontmatter(self) -> None:
        self.capture("https://a.example/essay.html", "--op", "op1")
        text = (self.vault / f".drafts/op1/pages/raw/articles/essay-{self.today}.md").read_text()
        self.assertTrue(text.startswith('---\nurl: "https://a.example/essay.html"\ntitle: "The \\"Bitter\\" Lesson"\n'
                                        f'author: "Rich Sutton"\npublished: 2019-03-13\nfetched: {self.today}\n'), text)

    def test_several_urls_and_research_dir(self) -> None:
        r = self.capture("https://a.example/x", "https://b.example/x", "--op", "op1", "--dir", "raw/research/topic")
        lines = r.stdout.splitlines()
        self.assertTrue(lines[0].startswith(f".drafts/op1/pages/raw/research/topic/x-{self.today}.md"))
        self.assertTrue(lines[1].startswith(f".drafts/op1/pages/raw/research/topic/x-{self.today}-2.md"))

    def test_existing_raw_file_not_overwritten(self) -> None:
        existing = self.vault / f"raw/articles/x-{self.today}.md"
        existing.write_text("keep me")
        r = self.capture("https://a.example/x", "--op", "op1")
        self.assertIn(f"raw/articles/x-{self.today}-2.md", r.stdout)
        self.assertEqual(existing.read_text(), "keep me")

    def test_failure_and_short_page_reported(self) -> None:
        r = self.capture("https://a.example/fail", "https://a.example/short", "https://a.example/ok", "--op", "op1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("FAILED https://a.example/fail: fetch error: 403", r.stdout)
        self.assertIn("FAILED https://a.example/short: only 18 characters", r.stdout)
        self.assertIn(f"raw/articles/ok-{self.today}.md", r.stdout)

    def test_svg_replaced_by_its_text(self) -> None:
        r = self.capture("https://a.example/chart", "--op", "op1")
        text = (self.vault / f".drafts/op1/pages/raw/articles/chart-{self.today}.md").read_text()
        self.assertIn("[figure: Bar chart of reward; Reward by model; Opus 0.77; Haiku 0.43]", text)
        self.assertNotIn("<svg", text)
        self.assertNotIn("M 1 2", text)
        self.assertIn("After the chart.", text)

    def test_svg_without_text_is_marked(self) -> None:
        self.capture("https://a.example/bare-chart", "--op", "op1")
        text = (self.vault / f".drafts/op1/pages/raw/articles/bare-chart-{self.today}.md").read_text()
        self.assertIn("[figure: Bar chart of reward]", text)

    def test_dir_must_be_under_raw(self) -> None:
        r = self.capture("https://a.example/x", "--op", "op1", "--dir", "wiki/concepts")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--dir must be a folder under raw/", r.stderr)

    def test_promote_fills_source_hash_from_captured_raw(self) -> None:
        git(self.vault, "config", "user.name", "tester")
        git(self.vault, "config", "user.email", "tester@example.com")
        self.capture("https://a.example/x", "--op", "op1")
        raw_rel = f"raw/articles/x-{self.today}.md"
        page = self.vault / ".drafts/op1/pages/wiki/sources/x.md"
        page.parent.mkdir(parents=True)
        page.write_text(f'---\ntitle: "x"\nsummary: "s"\nsource: "[[{raw_rel}]]"\n---\n\nSee [[Spaced Repetition]].\n')
        r = self.wiki("promote", "op1", "-m", "ingest: x")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        expected = hashlib.sha256((self.vault / raw_rel).read_bytes()).hexdigest()
        self.assertIn(f'source: "[[{raw_rel}]]"\nsource_hash: {expected}\n', (self.vault / "wiki/sources/x.md").read_text())
        self.assertEqual(self.wiki("lookup", "--source", raw_rel).stdout.strip(),
                         f"ingested:{self.today}:wiki/sources/x.md:unchanged")

    def test_captured_draft_promotes(self) -> None:
        git(self.vault, "config", "user.name", "tester")
        git(self.vault, "config", "user.email", "tester@example.com")
        self.capture("https://a.example/x", "--op", "op1")
        r = self.wiki("promote", "op1", "-m", "ingest: x")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.vault / f"raw/articles/x-{self.today}.md").is_file())


class TestInit(unittest.TestCase):
    ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp)

    def test_new_vault_is_usable(self) -> None:
        vault = self.tmp / "my vault"
        r = run("init", str(vault), env=self.ENV)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("committed", r.stdout)
        for rel in [".vault-meta/vault.json", "wiki/index.base", "wiki/sources/.gitkeep"]:
            self.assertTrue((vault / rel).is_file(), rel)
        self.assertEqual(run("lint", "--vault", str(vault)).returncode, 0)
        self.assertIn("init: obsidian-llm-wiki vault", run("peek", "--vault", str(vault)).stdout)

    def test_non_empty_dir_refused_untouched(self) -> None:
        (self.tmp / "notes.md").write_text("mine")
        r = run("init", str(self.tmp), env=self.ENV)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), ["notes.md"])

    def test_inside_another_repo_gets_its_own(self) -> None:
        outer = self.tmp / "outer"
        outer.mkdir()
        git(outer, "init", "-q")
        r = run("init", str(outer / "vault"), env=self.ENV)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((outer / "vault" / ".git").is_dir())
        log = subprocess.run(["git", "-C", str(outer), "log", "--oneline"], capture_output=True, text=True)
        self.assertNotEqual(log.returncode, 0)   # outer repo still has no commits


class FakeOllama(http.server.BaseHTTPRequestHandler):
    """Bag-of-words embeddings in 64 dims; identical texts get identical vectors."""
    models = ["nomic-embed-text:latest"]
    embed_inputs: list[str] = []

    def log_message(self, *args) -> None:
        pass

    def reply(self, payload: dict) -> None:
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        self.reply({"models": [{"name": m} for m in self.models]})

    def do_POST(self) -> None:
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        vectors = []
        for text in payload["input"]:
            FakeOllama.embed_inputs.append(text)
            v = [0.0] * 64
            for word in re.findall(r"[a-z]+", text.lower()):
                v[int(hashlib.md5(word.encode()).hexdigest(), 16) % 64] += 1
            vectors.append(v)
        self.reply({"embeddings": vectors})


class TestDupes(VaultTest):

    def setUp(self) -> None:
        super().setUp()
        FakeOllama.models = ["nomic-embed-text:latest"]
        FakeOllama.embed_inputs = []
        self.server = http.server.HTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        twin = self.vault / "wiki/concepts/Mixed Practice.md"
        twin.write_text((self.vault / "wiki/concepts/Interleaving.md").read_text()
                        .replace('title: "Interleaving"', 'title: "Mixed Practice"'))

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def dupes(self, *extra: str):
        return self.wiki("dupes", "--ollama", self.url, *extra)

    def test_reports_planted_duplicate_only(self) -> None:
        r = self.dupes("--threshold", "0.95")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        self.assertRegex(lines[0], r"^0\.9\d\d \| wiki/concepts/Interleaving.md \| wiki/concepts/Mixed Practice.md$")
        self.assertIn("1 pair(s) at or above 0.95 among 3 pages (3 embedded, 0 cached)", lines[-1])

    def test_cache_reused_and_only_changed_page_reembedded(self) -> None:
        self.dupes()
        self.assertEqual(len(FakeOllama.embed_inputs), 3)
        self.assertIn("(0 embedded, 3 cached)", self.dupes().stdout)
        page = self.vault / "wiki/concepts/Interleaving.md"
        page.write_text(page.read_text() + "\nNew paragraph.\n")
        self.assertIn("(1 embedded, 2 cached)", self.dupes().stdout)
        self.assertTrue((self.vault / ".vault-meta/dupes-cache.json").is_file())

    def test_model_change_invalidates_cache(self) -> None:
        FakeOllama.models.append("mxbai-embed-large:latest")
        self.dupes()
        self.assertIn("(3 embedded, 0 cached)", self.dupes("--model", "mxbai-embed-large").stdout)

    def test_meta_pages_skipped(self) -> None:
        (self.vault / "wiki/meta").mkdir()
        (self.vault / "wiki/meta/report.md").write_text('---\ntype: meta\ntitle: "r"\n---\n\nReport.\n')
        self.assertIn("among 3 pages", self.dupes().stdout)

    def test_model_not_pulled(self) -> None:
        r = self.dupes("--model", "missing-model")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("ollama pull missing-model", r.stderr)

    def test_ollama_down(self) -> None:
        r = self.wiki("dupes", "--ollama", "http://127.0.0.1:9")    # discard port: nothing listens
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Ollama not reachable", r.stderr)

    def test_remote_host_refused_without_contact(self) -> None:
        r = self.wiki("dupes", "--ollama", "http://example.com:11434")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("is not local", r.stderr)
        self.assertEqual(FakeOllama.embed_inputs, [])


class TestGuard(VaultTest):

    def guard(self, file_path: str, cwd: Path | None = None, tool: str = "Edit") -> subprocess.CompletedProcess:
        event = {"tool_name": tool, "tool_input": {"file_path": file_path}, "cwd": str(cwd or self.vault)}
        return subprocess.run([sys.executable, str(CLI), "guard"], input=json.dumps(event),
                              capture_output=True, text=True)

    def test_blocks_wiki_and_raw(self) -> None:
        for rel in ["wiki/concepts/Interleaving.md", "raw/articles/new.md", "wiki/index.base"]:
            r = self.guard(str(self.vault / rel))
            self.assertEqual(r.returncode, 2, rel)
            self.assertIn("review gate", r.stderr)

    def test_relative_path_resolved_against_cwd(self) -> None:
        self.assertEqual(self.guard("wiki/concepts/Interleaving.md").returncode, 2)

    def test_allows_drafts_meta_and_other_files(self) -> None:
        for rel in [".drafts/op1/pages/wiki/concepts/X.md", ".vault-meta/vault.json", "notes.md"]:
            self.assertEqual(self.guard(str(self.vault / rel)).returncode, 0, rel)

    def test_allows_files_outside_any_vault(self) -> None:
        other = self.tmp / "project" / "wiki" / "page.md"
        self.assertEqual(self.guard(str(other), cwd=self.tmp).returncode, 0)

    def test_notebook_path_and_bad_input(self) -> None:
        event = {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": str(self.vault / "wiki/x.ipynb")}}
        r = subprocess.run([sys.executable, str(CLI), "guard"], input=json.dumps(event), capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        r = subprocess.run([sys.executable, str(CLI), "guard"], input="not json", capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)

    def test_hooks_json_commands(self) -> None:
        hooks = json.loads((REPO / "hooks" / "hooks.json").read_text())["hooks"]
        env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(REPO)}
        start = hooks["SessionStart"][0]["hooks"][0]["command"]
        r = subprocess.run(["bash", "-c", start], cwd=self.vault, capture_output=True, text=True, env=env)
        self.assertIn("obsidian-llm-wiki vault", r.stdout)
        self.assertIn("Recent operations", r.stdout)
        r = subprocess.run(["bash", "-c", start], cwd=self.tmp, capture_output=True, text=True, env=env)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        guard = hooks["PreToolUse"][0]["hooks"][0]["command"]
        event = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(self.vault / "wiki/a.md")}})
        r = subprocess.run(["bash", "-c", guard], input=event, capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 2)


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

    def test_source_as_plain_path(self) -> None:
        page = self.vault / self.PAGE
        page.write_text(page.read_text().replace(f'source: "[[{self.RAW}]]"', f"source: {self.RAW}"))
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

    def test_legacy_created_field(self) -> None:
        page = self.vault / self.PAGE
        page.write_text(page.read_text().replace("creation_date: 2026-01-10 09:30", "created: 2026-01-09"))
        out = self.wiki("lookup", "--url", "https://example.com/spaced-repetition-basics").stdout
        self.assertEqual(out.strip(), f"ingested:2026-01-09:{self.PAGE}")

    def test_unrecorded_source_is_new(self) -> None:
        out = self.wiki("lookup", "--source", "raw/articles/other.md").stdout
        self.assertEqual(out.strip(), "new")


if __name__ == "__main__":
    unittest.main()
