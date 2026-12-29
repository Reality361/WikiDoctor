"""Read the knowledge base and check its Markdown, navigation and rules."""

import difflib
import os
import posixpath
import re
import stat
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import unquote

from .config import DEFAULT_INDEX, Config
from .markdown import Markdown, parse
from .quality import check_content, check_git, check_secrets

MARKDOWN_SUFFIXES = {".md", ".markdown"}
LANDING_PAGES = ("知识索引.md", "index.md", "README.md", "目录.md", "首页.md", "概览.md")
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    path: str
    line: int
    message: str
    fix: str


@dataclass
class Result:
    findings: list[Finding] = field(default_factory=list)
    pages: int = 0
    directories: int = 0
    governed: int = 0
    indexes: list[str] = field(default_factory=list)
    git_checked: bool = False

    def add(self, code, severity, path, line, message, fix):
        self.findings.append(Finding(code, severity, path, line, message, fix))


def inventory(root: Path, config: Config, result: Result, report_path: str | None):
    files = set()
    dirs = {"."}

    def on_error(error):
        relative = Path(error.filename).relative_to(root).as_posix() if error.filename else "."
        result.add("unreadable", "error", relative, 0, "无法读取目录。", "检查目录的访问权限。")

    for parent, names, entries in os.walk(root, onerror=on_error):
        parent = Path(parent)
        for name in names + entries:
            path = parent / name
            relative = path.relative_to(root).as_posix()
            if config.excluded(relative) or relative == report_path:
                if name in names:
                    names.remove(name)
                continue
            try:
                info = path.lstat()
            except OSError:
                result.add("unreadable", "error", relative, 0, "无法读取文件属性。", "检查访问权限后重新扫描。")
                if name in names:
                    names.remove(name)
                continue
            # Skip directory junctions and symbolic links, including links outside the root.
            reparse = getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
            if reparse or stat.S_ISLNK(info.st_mode):
                if name in names:
                    names.remove(name)
                continue
            if stat.S_ISDIR(info.st_mode):
                dirs.add(relative)
            elif stat.S_ISREG(info.st_mode):
                files.add(relative)
    return files, dirs


def link_destination(source: str, target: str) -> tuple[str, str] | None:
    if target.startswith("//") or (SCHEME.match(target) and not re.match(r"^[a-zA-Z]:[/\\]", target)):
        return None
    target, _, fragment = target.partition("#")
    target = unquote(target.partition("?")[0]).replace("\\", "/")
    if target.startswith("/") or re.match(r"^[a-zA-Z]:", target):
        return None
    relative = posixpath.normpath(posixpath.join(posixpath.dirname(source), target)) if target else source
    return relative, unquote(fragment)


def navigation_target(path: str, dirs: set[str], documents: dict[str, Markdown]) -> str:
    if path in dirs:
        for name in LANDING_PAGES:
            candidate = posixpath.normpath(posixpath.join(path, name))
            if candidate in documents:
                return candidate
    return path


def link_fix(source: str, target: str, paths: list[str], outside: bool) -> str:
    if outside:
        return "将目标放在知识库内，再使用库内相对路径。"
    same_name = [item for item in paths if posixpath.basename(item) == posixpath.basename(target)]
    matches = same_name or difflib.get_close_matches(target, paths, n=2, cutoff=0.75)
    if len(matches) == 1 and not any(char in matches[0] for char in "\r\n<>"):
        start = posixpath.dirname(source) or "."
        return f"核对后可将目标改为 <{posixpath.relpath(matches[0], start)}>。"
    return "根据文件的实际位置更新相对路径，或补回缺失的目标。"


def check_links(documents, files, dirs, result):
    edges = defaultdict(set)
    available = files | dirs
    paths = sorted(available)
    for source, document in documents.items():
        for link in document.links:
            destination = link_destination(source, link.target)
            if destination is None:
                continue
            path, fragment = destination
            outside = path == ".." or path.startswith("../")
            if outside or path not in available:
                message = "相对链接指向知识库外。" if outside else "相对链接的目标不存在或不在扫描范围内。"
                result.add("broken-link", "error", source, link.line, message, link_fix(source, path, paths, outside))
                continue
            page = navigation_target(path, dirs, documents)
            if fragment and page in documents and fragment not in documents[page].anchors:
                suggestions = difflib.get_close_matches(fragment, sorted(documents[page].anchors), n=1, cutoff=0.8)
                fix = "核对标题后更新链接的锚点。"
                if suggestions:
                    fix = f"核对后可尝试锚点 #{suggestions[0]}。"
                result.add("broken-anchor", "error", source, link.line, "目标页找不到链接中的标题锚点。", fix)
                continue
            if not link.image and page in documents and page != source:
                edges[source].add(page)
    return edges


def check_navigation(config, documents, edges, rule_pages, result):
    result.indexes = (
        [name for name in DEFAULT_INDEX if name in documents][:1]
        if config.index is None else [posixpath.normpath(name.replace("\\", "/")) for name in config.index]
    )
    for index in result.indexes:
        if index not in documents:
            result.add("missing-index", "error", index, 0, "配置的索引不存在或无法读取。", "补建索引或更正配置中的路径。")
    indexes = {name for name in result.indexes if name in documents}
    if config.index is None and not indexes:
        result.add("missing-index", "warning", ".", 0, "未找到知识索引入口。", "建立知识索引.md，或在配置中指定入口。")

    incoming = {name for destinations in edges.values() for name in destinations}
    reached = set(indexes)
    queue = deque(indexes)
    while queue:
        for target in edges[queue.popleft()] - reached:
            reached.add(target)
            queue.append(target)

    for page in documents:
        if page in indexes or posixpath.basename(page) == "AGENTS.md":
            continue
        if page not in incoming:
            result.add("orphan-page", "warning", page, 0, "没有其他页面链接到此页。", "从所属主题页或索引添加相对链接。")
        if indexes and page not in reached:
            result.add("unindexed-page", "warning", page, 0, "从知识索引无法沿链接访问此页。", "从索引链接到本页或一个可导航到本页的主题页。")

    directories = {"."}
    for name in documents:
        directories.update(parent.as_posix() for parent in Path(name).parents)
    result.directories = len(directories)
    for directory in sorted(directories):
        rule_paths = [Path(directory, "AGENTS.md"), *(parent / "AGENTS.md" for parent in Path(directory).parents)]
        if any(rule.as_posix() in rule_pages for rule in rule_paths):
            result.governed += 1
        elif config.require_agents:
            result.add("agents-coverage", "warning", directory, 0, "此目录及其上级缺少有效的 AGENTS.md。", "在合适的上级目录补充 AGENTS.md，让子目录继承规则。")


def scan(root: Path, config: Config, today: date, mode: str, output: str | None = None) -> Result:
    result = Result()
    files, dirs = inventory(root, config, result, output)
    documents = {}
    rule_pages = set()
    for name in sorted(files):
        if Path(name).suffix.lower() not in MARKDOWN_SUFFIXES:
            continue
        try:
            text = (root / name).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            result.add("unreadable", "error", name, 0, "页面无法按 UTF-8 读取。", "检查权限和文件编码，再重新扫描。")
            continue
        if not text.strip() and mode in {"scan", "report"}:
            result.add("empty-page", "warning", name, 0, "Markdown 文件为空。", "补充正文，或核对是否需要保留此页。")
        if text.strip() and posixpath.basename(name) == "AGENTS.md":
            rule_pages.add(name)
        documents[name] = parse(text)
    result.pages = len(documents)
    if mode in {"scan", "report", "check-links"}:
        edges = check_links(documents, files, dirs, result)
        if mode != "check-links":
            check_navigation(config, documents, edges, rule_pages, result)
            check_git(root, config, result)
            check_secrets(root, files, result)
    if mode != "check-links":
        check_content(documents, config, today, result, duplicates_only=mode == "duplicates")
    order = {"error": 0, "warning": 1}
    result.findings.sort(key=lambda item: (order[item.severity], item.path, item.line, item.code))
    return result
