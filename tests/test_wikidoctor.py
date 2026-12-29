import contextlib
import io
import shutil
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path

from wikidoctor.cli import main
from wikidoctor.config import Config
from wikidoctor.scan import scan


class WikiDoctorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.today = date(2026, 1, 10)

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def findings(self, mode="scan"):
        return scan(self.root, Config.read(self.root), self.today, mode)

    def test_markdown_links_have_correct_line_numbers_and_anchors(self):
        self.write("page.md", '# 中文 标题\n# 中文 标题\n<a id="custom"></a>\n')
        self.write("other (1).md", "Setext title\n============\n")
        self.write("asset.bin", "sample asset")
        self.write(
            "知识索引.md",
            "# 索引\n\n[中文](page.md#%E4%B8%AD%E6%96%87-%E6%A0%87%E9%A2%98-1)\n"
            "[空格的路径][guide]\n"
            "[自定义](page.md#custom) ![附件](asset.bin \"标题\") [坏锚点](page.md#missing)\n"
            "\x60[行内代码](missing.md)\x60\n\n~~~md\n[围栏](missing.md)\n~~~\n"
            "<!-- [注释](missing.md) -->\n\n    [缩进代码](missing.md)\n"
            "\n[guide]: <other (1).md#setext-title>\n",
        )
        self.write("AGENTS.md", "# 规则\n\n[失效](not-here.md)\n[越界](../outside.md)")
        result = self.findings("check-links")
        self.assertEqual(
            [(item.path, item.line, item.code) for item in result.findings],
            [
                ("AGENTS.md", 3, "broken-link"),
                ("AGENTS.md", 4, "broken-link"),
                ("知识索引.md", 5, "broken-anchor"),
            ],
        )

    def test_index_coverage_follows_links_and_distinguishes_orphans(self):
        self.write("知识索引.md", "# 索引\n\n[手册](handbook/)")
        self.write("AGENTS.md", "# 根目录规则")
        self.write("handbook/概览.md", "# 手册\n\n[操作](sub/操作.md)")
        self.write("handbook/sub/操作.md", "# 操作")
        self.write("outside/a.md", "[b](b.md)")
        self.write("outside/b.md", "[a](a.md)")
        self.write("outside/empty.md", " \n")
        result = self.findings()
        self.assertEqual(result.governed, result.directories)
        self.assertEqual(
            {item.path for item in result.findings if item.code == "unindexed-page"},
            {"outside/a.md", "outside/b.md", "outside/empty.md"},
        )
        self.assertEqual(
            [(item.code, item.path) for item in result.findings if item.code in {"orphan-page", "empty-page"}],
            [("empty-page", "outside/empty.md"), ("orphan-page", "outside/empty.md")],
        )

    def test_agents_inherit_only_from_ancestors(self):
        self.write("a/AGENTS.md", "[相关规则](../b/AGENTS.md)")
        self.write("a/sub/page.md", "Hello")
        self.write("b/AGENTS.md", " \n")
        self.write("b/sub/page.md", "Hello")
        self.write(".wikidoctor.toml", "index = []")
        result = self.findings()
        self.assertEqual((result.governed, result.directories), (2, 5))
        self.assertEqual(
            {item.path for item in result.findings if item.code == "agents-coverage"},
            {".", "b", "b/sub"},
        )

    def test_rule_based_content_checks(self):
        self.write(".wikidoctor.toml", "index = ['a.md']\nrequire_agents = false\nstale_after_days = 30")
        self.write("a.md", "供测试的说明段落，包含足够多的字符，用于验证重复检测能够忽略换行和连续空格造成的内容差异。\n\n事实.发布状态：待审核\n\n[b](b.md)\n")
        self.write(
            "b.md",
            "供测试的说明段落，包含足够多的字符，用于验证重复检测能够忽略换行和连续空格造成的内容差异。\n\n"
            "- 事实.发布状态：已审核\n- 有效至：2025-12-31\n- 最后确认：2025-01-01\n- 最后更新：2025-02-30\n",
        )
        self.assertEqual(
            [(item.line, item.code) for item in self.findings().findings],
            [(1, "duplicate"), (3, "possible-conflict"), (4, "expired"), (5, "stale"), (6, "invalid-date")],
        )
        self.assertEqual([item.code for item in self.findings("duplicates").findings], ["duplicate"])

    @unittest.skipUnless(shutil.which("git"), "Git is required")
    def test_git_checks_nested_repository_scope_and_ignored_tracked_files(self):
        def git(*args):
            subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

        git("init", "-q")
        self.write("docs/.env", "a harmless fixture")
        self.write("outside.key", "another fixture")
        git("add", ".")
        self.write(".gitignore", "*.env\n")
        root = self.root / "docs"
        result = scan(root, Config(), self.today, "scan")
        self.assertTrue(result.git_checked)
        self.assertEqual(
            {(item.path, item.code) for item in result.findings if item.code.startswith("tracked-")},
            {(".env", "tracked-blocked"), (".env", "tracked-ignored")},
        )

    def test_report_escapes_content_and_does_not_expose_matched_value(self):
        # Deliberately synthetic value matching the assignment heuristic.
        sample = "testOnlyAb1234567"
        self.write("example & notes.md", f"# Example\n\naccess_token = {sample}\n")
        self.write("README.md", "[example](<example & notes.md>)")
        output = self.root / "report.html"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["report", str(self.root), "--format", "html", "-o", str(output)]), 1)
            self.assertEqual(main(["report", str(self.root), "--format", "html", "-o", str(output)]), 2)
            markdown = io.StringIO()
            with contextlib.redirect_stdout(markdown):
                self.assertEqual(main(["report", str(self.root), "-o", "-", "--fail-on", "none"]), 0)
        html = output.read_text(encoding="utf-8")
        self.assertIn("example &amp; notes.md:3", html)
        self.assertIn("修复预览", html)
        self.assertIn("possible-secret", html)
        self.assertNotIn(sample, html)
        self.assertIn("possible-secret", markdown.getvalue())
        self.assertNotIn(sample, markdown.getvalue())

    def test_exclusions_work_with_custom_indexes_and_git_policy(self):
        self.write(".wikidoctor.toml", 'index = ["entry.md"]\nexclude = ["archived"]\nrequire_agents = false\n')
        self.write("entry.md", "# Index\n\n[notes](links.md)")
        self.write("links.md", "# Notes\n\n[link](archived/old.md)")
        self.write("archived/old.md", "[broken](not-here.md)")
        result = self.findings()
        self.assertEqual(result.indexes, ["entry.md"])
        self.assertEqual(result.pages, 2)
        self.assertEqual([(item.path, item.code) for item in result.findings], [("links.md", "broken-link")])
