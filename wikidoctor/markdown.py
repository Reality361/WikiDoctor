"""Parse the Markdown structures used by the checks, retaining source lines."""

import html
import re
import unicodedata
from dataclasses import dataclass

FENCE = re.compile(r"^ {0,3}(?:>\s*)*(\x60{3,}|~{3,})(.*)$")
COMMENT = re.compile(r"<!--[\s\S]*?(?:-->|\Z)")
REFERENCE = re.compile(r"^ {0,3}\[(?!\^)((?:\\.|[^\\\]])+)\]:[ \t]*(.+)$")
ATX = re.compile(r"^ {0,3}#{1,6}(?:[ \t]+(.*)|$)")
SETEXT = re.compile(r"^ {0,3}(?:=+|-+)\s*$")
CODE_SPAN = re.compile(r"(?<!\x60)(\x60+)(?!\x60).*?(?<!\x60)\1(?!\x60)", re.S)
SPECIAL = re.compile(r"\\([!-/:-@\[-\x60{-~])")
LABEL = re.compile(r"\[((?:\\.|[^\[\]\\]|\[(?:\\.|[^\]\\])*\])*)\]")
REFERENCE_LABEL = re.compile(r"\[((?:\\.|[^\[\]\\])*)\]")
CUSTOM_ANCHOR = re.compile(r"""<(?:a|span)\b[^>]*?\s(?:id|name)\s*=\s*(["'])(.*?)\1""", re.I)
TITLE = re.compile(r"""(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\((?:\\.|[^)\\])*\))""", re.S)


@dataclass(frozen=True)
class Link:
    line: int
    target: str
    image: bool


@dataclass
class Markdown:
    links: list[Link]
    anchors: set[str]
    paragraphs: list[tuple[int, str]]
    prose: list[str]


def unescape(value: str) -> str:
    return html.unescape(SPECIAL.sub(r"\1", value))


def reference_key(label: str) -> str:
    return " ".join(unescape(label).casefold().split())


def blank(match: re.Match) -> str:
    return "".join("\n" if char == "\n" else " " for char in match[0])


def escaped(text: str, index: int) -> bool:
    start = index
    while start > 0 and text[start - 1] == "\\":
        start -= 1
    return (index - start) % 2 == 1


def destination(text: str, start: int, inline: bool) -> tuple[str, int] | None:
    if start >= len(text):
        return None
    if text[start] == "<":
        closing = re.search(r"(?<!\\)>", text[start + 1 :].split("\n", 1)[0])
        if closing is None:
            return None
        end = start + 1 + closing.start()
        return unescape(text[start + 1 : end]), end + 1

    end = start
    depth = 0
    while end < len(text) and not text[end].isspace():
        char = text[end]
        if char == "\\" and end + 1 < len(text):
            end += 2
            continue
        if char == "(":
            depth += 1
        if char == ")":
            if depth == 0 and inline:
                break
            depth -= 1
        end += 1
    if depth != 0:
        return None
    return unescape(text[start:end]), end


def read_links(text: str, first_line: int, references: dict[str, str]):
    end = 0
    for label in LABEL.finditer(text):
        if label.start() < end or escaped(text, label.start()):
            continue
        end = label.end()
        target = None
        if text[end : end + 1] == "(":
            start = end + 1
            while start < len(text) and text[start].isspace():
                start += 1
            result = destination(text, start, inline=True)
            if result is not None:
                candidate, stop = result
                rest = stop
                while rest < len(text) and text[rest].isspace():
                    rest += 1
                title = TITLE.match(text, rest) if rest > stop else None
                if title is not None:
                    rest = title.end()
                    while rest < len(text) and text[rest].isspace():
                        rest += 1
                if text[rest : rest + 1] == ")":
                    target, end = candidate, rest + 1
        else:
            key = reference_key(label[1])
            reference = REFERENCE_LABEL.match(text, end)
            if reference is not None:
                key = reference_key(reference[1]) or key
                end = reference.end()
            target = references.get(key)
        if target is not None:
            image_at = label.start() - 1
            is_image = image_at >= 0 and text[image_at] == "!" and not escaped(text, image_at)
            yield Link(first_line + text.count("\n", 0, label.start()), target, is_image)


def heading_slug(value: str) -> str:
    value = re.sub(r"\[([^\]]+)\](?:\([^)]*\)|\[[^\]]*\])", r"\1", value)
    value = re.sub(r"<[^>]+>", "", value)
    value = re.sub(r"(?<!\w)(_{1,3})(?=\S)(.+?)\1(?!\w)", r"\2", value)
    value = unescape(value).lower()
    return "".join(
        "-" if char.isspace() else char
        for char in value.strip()
        if char.isalnum() or char.isspace() or char in "_-" or unicodedata.category(char) in {"Mn", "Mc"}
    )


def visible_text(text: str) -> str:
    lines = []
    fence = None
    for line in text.splitlines():
        match = FENCE.match(line)
        if fence:
            if match and match[1][0] == fence[0] and len(match[1]) >= len(fence) and not match[2].strip():
                fence = None
            lines.append("")
        elif match and (match[1][0] == "~" or "\x60" not in match[2]):
            fence = match[1]
            lines.append("")
        elif line.startswith(("    ", "\t")) and (not lines or not lines[-1].strip()):
            # Keep subsequent indented lines in the same code block blank.
            lines.append("")
        else:
            lines.append(line)
    return COMMENT.sub(blank, "\n".join(lines))


def parse(text: str) -> Markdown:
    visible = visible_text(text)
    lines = visible.split("\n")
    references = {}
    anchors = set()
    heading_anchors = set()
    headings = set()
    blocks = []
    block = []

    def finish_block():
        if block:
            blocks.append((block[0][0], "\n".join(value for _, value in block)))
            block.clear()

    for index, line in enumerate(lines):
        for custom in CUSTOM_ANCHOR.finditer(CODE_SPAN.sub(blank, line)):
            anchors.add(unescape(custom[2]))
        reference = REFERENCE.match(line)
        if reference:
            data = destination(reference[2], 0, inline=False)
            if data is not None and (not reference[2][data[1] :].strip() or
                                    TITLE.fullmatch(reference[2][data[1] :].strip())):
                references.setdefault(reference_key(reference[1]), data[0])
                finish_block()
                continue

        atx = ATX.match(line)
        previous = lines[index - 1] if index else ""
        if atx:
            heading = re.sub(r"(?:^|[ \t]+)#+[ \t]*$", "", atx[1] or "")
            headings.add(index + 1)
        elif SETEXT.fullmatch(line) and previous.strip() and block and not re.match(
            r"^\s*(?:[-+*>]\s|\d+[.)]\s)", previous
        ):
            heading = "\n".join(value for _, value in block)
            headings.update(number for number, _ in block)
            headings.add(index + 1)
        else:
            if not line.strip():
                finish_block()
            else:
                block.append((index + 1, line))
            continue

        slug = heading_slug(heading)
        if slug:
            unique = slug
            suffix = 1
            while unique in heading_anchors:
                unique = f"{slug}-{suffix}"
                suffix += 1
            heading_anchors.add(unique)
        if atx:
            finish_block()
            blocks.append((index + 1, heading))
        else:
            finish_block()

    finish_block()
    paragraphs = []
    links = []
    for number, value in blocks:
        without_code = CODE_SPAN.sub(blank, value)
        links.extend(read_links(without_code, number, references))
        if number not in headings:
            normalized = " ".join(without_code.split())
            if normalized and not normalized.startswith(("#", "|", ">", "<")):
                paragraphs.append((number, normalized))
    return Markdown(links, anchors | heading_anchors, paragraphs, CODE_SPAN.sub(blank, visible).split("\n"))
