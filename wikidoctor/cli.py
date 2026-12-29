"""Command-line entry point."""

import argparse
import sys
from datetime import date
from pathlib import Path

from . import __version__
from .config import Config
from .report import console, html_report, markdown
from .scan import scan


def parser() -> argparse.ArgumentParser:
    arguments = argparse.ArgumentParser(prog="wikidoctor", description="检查本地 Markdown 知识库。")
    arguments.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = arguments.add_subparsers(dest="command", required=True)
    for name, description in (
        ("scan", "运行全部检查"),
        ("check-links", "检查相对链接与标题锚点"),
        ("duplicates", "检查重复段落"),
        ("report", "生成体检报告和修复预览"),
    ):
        command = commands.add_parser(name, help=description)
        command.add_argument("path", type=Path, nargs="?", default=Path("."), help="知识库目录，默认当前目录")
        command.add_argument(
            "--fail-on", choices=("error", "warning", "none"), default="error",
            help="导致退出码为 1 的最低发现级别，默认 error",
        )
        if name in {"scan", "report"}:
            command.add_argument("--today", type=date.fromisoformat, help="用于日期检查的 YYYY-MM-DD，默认本地日期")
        if name == "report":
            command.add_argument("--format", choices=("markdown", "md", "html"), default="markdown")
            command.add_argument("-o", "--output", help="新报告路径，使用 - 输出到终端")
    return arguments


def create_report(result, output: str, format_name: str):
    content = html_report(result) if format_name == "html" else markdown(result)
    if output == "-":
        sys.stdout.write(content)
    else:
        path = Path(output)
        with path.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        print(f"已生成报告 {path.resolve()}")


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        root = args.path.resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError(root)
        config = Config.read(root)
        output = None
        relative_output = None
        if args.command == "report":
            extension = "html" if args.format == "html" else "md"
            output = args.output or f"wikidoctor-report.{extension}"
            if output != "-":
                path = Path(output).resolve()
                if path.is_relative_to(root):
                    relative_output = path.relative_to(root).as_posix()
        today = getattr(args, "today", None) or date.today()
        result = scan(root, config, today, args.command, relative_output)
        if args.command == "report":
            create_report(result, output, args.format)
        else:
            print(console(result))
    except FileExistsError as error:
        print(f"WikiDoctor：输出文件已存在，请选择新的路径（{error.filename}）。", file=sys.stderr)
        return 2
    except (OSError, ValueError, RuntimeError) as error:
        print(f"WikiDoctor：{error}", file=sys.stderr)
        return 2
    return int(
        args.fail_on != "none" and any(
            args.fail_on == "warning" or item.severity == "error" for item in result.findings
        )
    )
