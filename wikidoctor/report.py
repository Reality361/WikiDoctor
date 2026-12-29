"""Render scan results without copying matched credentials or paragraphs."""

import html
import re
from collections import Counter

from .scan import Finding, Result


def severity_label(severity: str) -> str:
    return {"error": "错误", "warning": "提醒"}[severity]


def location(item: Finding) -> str:
    return f"{item.path}:{item.line}" if item.line else item.path


def summary(result: Result) -> str:
    counts = Counter(item.severity for item in result.findings)
    return f"{result.pages} 个 Markdown 文件 · {counts['error']} 个错误 · {counts['warning']} 条提醒"


def overview(result: Result) -> list[str]:
    return [
        summary(result),
        f"AGENTS.md 覆盖目录 {result.governed}/{result.directories}",
        "索引入口 " + ("、".join(result.indexes) or "无"),
        "Git 跟踪 " + ("已检查" if result.git_checked else "未检查"),
    ]


def console(result: Result) -> str:
    lines = [summary(result)]
    for item in result.findings:
        lines.append(f"{severity_label(item.severity)} [{item.code}] {location(item)} · {item.message}")
        lines.append(f"  {item.fix}")
    return "\n".join(lines)


def markdown_escape(value: str) -> str:
    return re.sub(r"([\\\x60*_{}\[\]<>()#!|])", r"\\\1", value.replace("\n", " ").replace("\r", " "))


def markdown(result: Result) -> str:
    lines = ["# WikiDoctor 体检报告", ""]
    lines.extend(f"- {markdown_escape(value)}" for value in overview(result))
    lines.extend(["", "## 问题与修复预览", ""])
    for item in result.findings:
        lines.append(f"- **{severity_label(item.severity)}** [{item.code}] {markdown_escape(location(item))}")
        lines.append(f"  - {markdown_escape(item.message)}")
        lines.append(f"  - {markdown_escape(item.fix)}")
    if not result.findings:
        lines.append("当前规则未发现问题。")
    return "\n".join(lines) + "\n"


def html_report(result: Result) -> str:
    rows = []
    for item in result.findings:
        cells = (severity_label(item.severity), item.code, location(item), item.message, item.fix)
        rows.append("<tr>" + "".join(f"<td>{html.escape(value)}</td>" for value in cells) + "</tr>")
    table = (
        "<table><thead><tr><th scope='col'>级别</th><th scope='col'>检查项</th>"
        "<th scope='col'>位置</th><th scope='col'>发现</th><th scope='col'>修复预览</th></tr></thead>"
        "<tbody>" + "\n".join(rows) + "</tbody></table>"
        if rows else "<p>当前规则未发现问题。</p>"
    )
    facts = "".join(f"<li>{html.escape(value)}</li>" for value in overview(result))
    return f"""<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>WikiDoctor 体检报告</title>
<style>
body {{ margin: 0; color: #172b2a; background: #f3f7f6; font: 1rem/1.6 system-ui, sans-serif; }}
main {{ max-width: 76rem; margin: 2rem auto; padding: 0 1.25rem 2rem; }}
h1, h2 {{ line-height: 1.2; }}
ul {{ padding-left: 1.2rem; }}
.table {{ overflow-x: auto; }}
table {{ width: 100%; border-collapse: collapse; background: white; }}
th, td {{ text-align: left; vertical-align: top; padding: .6rem .8rem; border-bottom: 1px solid #d7e2df; }}
th {{ background: #dcece8; }}
td:nth-child(3) {{ overflow-wrap: anywhere; }}
</style>
<main>
<h1>WikiDoctor 体检报告</h1>
<ul>{facts}</ul>
<h2>问题与修复预览</h2>
<div class="table">{table}</div>
</main>
</html>
"""
