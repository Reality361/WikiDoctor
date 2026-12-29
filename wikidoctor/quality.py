"""Rule-based content checks and local Git checks."""

import os
import re
import subprocess
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

from .config import matches

DATE_FIELD = re.compile(
    r"^\s*(?:[-*+]\s+)?(?:\*\*)?(有效至|过期日期|最后确认|最后更新|"
    r"expires(?:_on)?|last[_ ]?(?:checked|reviewed|updated))(?:\*\*)?\s*[:：]\s*(?:\*\*)?"
    r"(\d{4}-\d{2}-\d{2})(?![\d-])",
    re.I,
)
FACT = re.compile(r"^\s*(?:[-*+]\s+)?(?:fact[. ]|事实[.．])([^:：]+)[:：]\s*(.+?)\s*$", re.I)
SECRET_PATTERNS = (
    ("私钥标记", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")),
    ("GitHub 令牌格式", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b")),
    ("AWS 访问密钥标识格式", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("明文凭据赋值", re.compile(
        r"""(?ix) \b(?:api[_-]?key|access[_-]?token|secret[_-]?key|password|密码|密钥)
        ["']?\s*[:=]\s*["']?([A-Za-z0-9_./+~!@%=-]{8,})"""
    )),
)
TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".toml", ".ini", ".cfg", ".json", ".yaml", ".yml", ".env", ".csv"}
MAX_TEXT_BYTES = 2 * 1024 * 1024
EXPIRY_KEYS = {"有效至", "过期日期", "expires", "expires_on"}


def normalized(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def check_dates(path, line, text, today, config, result):
    match = DATE_FIELD.match(text)
    if match is None:
        return
    try:
        stated = date.fromisoformat(match[2])
    except ValueError:
        result.add("invalid-date", "warning", path, line, "日期字段的日期无效。", "改为有效的 YYYY-MM-DD 日期。")
        return
    expiry = match[1].lower() in EXPIRY_KEYS
    if expiry and stated < today:
        result.add("expired", "warning", path, line, f"有效期已于 {stated} 结束。", "核实最新信息后更新有效期，或标记为历史记录。")
    elif not expiry and config.stale_after_days and (today - stated).days > config.stale_after_days:
        result.add("stale", "warning", path, line, f"距最后更新或确认已超过 {config.stale_after_days} 天。", "重新核实内容并记录确认日期。")


def check_content(documents, config, today, result, duplicates_only=False):
    seen = {}
    facts = defaultdict(list)
    for path, document in documents.items():
        for line, text in document.paragraphs:
            key = normalized(text)
            if len(key) < config.duplicate_min_chars:
                continue
            if key in seen:
                other_path, other_line = seen[key]
                result.add("duplicate", "warning", path, line, f"段落与 {other_path} 第 {other_line} 行相同。", "核对语境后保留主要页面，并在其他位置添加链接。")
            else:
                seen[key] = (path, line)

        if not duplicates_only:
            for line, text in enumerate(document.prose, 1):
                check_dates(path, line, text, today, config, result)
                fact = FACT.fullmatch(text)
                if fact and fact[1].strip() and fact[2].strip():
                    facts[normalized(fact[1]).casefold()].append((normalized(fact[2]).casefold(), path, line))

    for items in facts.values():
        first_value, first_path, first_line = items[0]
        for value, path, line in items[1:]:
            if value != first_value:
                result.add(
                    "possible-conflict", "warning", path, line,
                    f"同名事实字段与 {first_path} 第 {first_line} 行取值不同。",
                    "核对两处来源和日期，确认是否为不同时间、范围或同一事实。",
                )


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    env = {name: value for name, value in os.environ.items() if name.upper() not in {
        "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_PREFIX",
    }}
    return subprocess.run(
        ["git", "-C", str(root), *args],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, timeout=15, check=False,
    )


def secret_kind(text: str) -> str | None:
    for label, regex in SECRET_PATTERNS:
        match = regex.search(text)
        if match and (
            not match.lastindex
            or not re.match(r"(?:example|sample|dummy|placeholder|your[_-]|change[_-]?me|redacted)", match[1], re.I)
        ):
            return label
    return None


def git_paths(output: bytes) -> set[str]:
    return {item.decode("utf-8", errors="replace") for item in output.split(b"\0") if item}


def check_git(root: Path, config, result):
    try:
        repo = git(root, "rev-parse", "--is-inside-work-tree")
        if repo.returncode or repo.stdout.strip() != b"true":
            return
        tracked = git(root, "ls-files", "-z", "--cached", "--", ".")
        ignored = git(root, "ls-files", "-z", "--cached", "--ignored", "--exclude-standard", "--", ".")
        if tracked.returncode or ignored.returncode:
            raise OSError
    except FileNotFoundError:
        return
    except (OSError, subprocess.TimeoutExpired):
        result.add("git-unavailable", "warning", ".", 0, "无法读取 Git 跟踪清单。", "检查 Git 和仓库状态后重新扫描。")
        return
    result.git_checked = True
    ignored_paths = git_paths(ignored.stdout)
    for path in sorted(git_paths(tracked.stdout)):
        if config.excluded(path):
            continue
        if path in ignored_paths:
            result.add("tracked-ignored", "warning", path, 0, "Git 仍在跟踪匹配忽略规则的文件。", "审核后用 git rm --cached 取消跟踪，保留本地文件。")
        if matches(path, config.git_blocked) and not matches(path, config.git_allowed):
            result.add("tracked-blocked", "warning", path, 0, "Git 正在跟踪匹配敏感文件或原始资料规则的文件。", "核对资料的同步权限和忽略规则。")


def check_secrets(root: Path, files, result):
    for path in sorted(files):
        file = root / path
        if file.suffix.lower() not in TEXT_SUFFIXES and not file.name.lower().startswith(".env"):
            continue
        try:
            if file.stat().st_size > MAX_TEXT_BYTES:
                continue
            text = file.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            continue
        for line, content in enumerate(text.splitlines(), 1):
            kind = secret_kind(content)
            if kind:
                result.add("possible-secret", "error", path, line, f"发现疑似{kind}。", "在本地核对并移除真实凭据。若已公开，撤销或轮换该凭据。")
