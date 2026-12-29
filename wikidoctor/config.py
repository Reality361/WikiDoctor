"""Configuration for a knowledge base."""

import fnmatch
import tomllib
from dataclasses import dataclass
from pathlib import Path

REPORT_NAMES = ("wikidoctor-report.md", "wikidoctor-report.html")
DEFAULT_EXCLUDE = (".git", ".hg", ".svn", ".obsidian", ".trash", ".venv", "node_modules", *REPORT_NAMES)
DEFAULT_INDEX = ("知识索引.md", "index.md", "README.md", "目录.md", "首页.md")
DEFAULT_BLOCKED = (
    ".env", ".env.*", "*.key", "*.pem", "*.p12", "*.pfx", "id_rsa", "id_ed25519",
    "*.pdf", "*.docx", "*.pptx", "private/*", "raw/*", "sources/raw/*", "私有/*", "原始资料/*",
)


@dataclass(frozen=True)
class Config:
    index: tuple[str, ...] | None = None
    exclude: tuple[str, ...] = ()
    git_blocked: tuple[str, ...] = DEFAULT_BLOCKED
    git_allowed: tuple[str, ...] = (".env.example", ".env.sample", ".env.template")
    require_agents: bool = True
    duplicate_min_chars: int = 40
    stale_after_days: int = 0

    @classmethod
    def read(cls, root: Path) -> "Config":
        path = root / ".wikidoctor.toml"
        if path.is_symlink() or not path.exists():
            return cls()
        with path.open("rb") as handle:
            data = tomllib.load(handle)
        options = {}
        for key, value in data.items():
            if key in {"index", "exclude", "git_blocked", "git_allowed"}:
                if not isinstance(value, list) or not all(isinstance(x, str) and x.strip() for x in value):
                    raise ValueError(f"{key} 必须是非空字符串组成的数组")
                if key == "index" and any(
                    Path(item).anchor or ".." in Path(item.replace("\\", "/")).parts or ":" in item
                    for item in value
                ):
                    raise ValueError("index 必须使用库内相对路径")
                options[key] = tuple(value)
            elif key in {"duplicate_min_chars", "stale_after_days"}:
                if type(value) is not int or value < (1 if key == "duplicate_min_chars" else 0):
                    raise ValueError(f"{key} 的整数值超出范围")
                options[key] = value
            elif key == "require_agents" and type(value) is bool:
                options[key] = value
            else:
                raise ValueError(f"未知配置项或类型不正确：{key}")
        return cls(**options)

    def excluded(self, path: str) -> bool:
        return matches(path, DEFAULT_EXCLUDE + self.exclude)


def matches(path: str, patterns: tuple[str, ...]) -> bool:
    return any(
        fnmatch.fnmatchcase(path if "/" in pattern else path.rsplit("/", 1)[-1], pattern)
        for pattern in patterns
    )
