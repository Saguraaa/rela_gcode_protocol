"""检查协议文档的一致性。"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

MAIN_HEADER = ("LinuxCNC 命令", "下位机命令名", "简要描述", "详细文档", "Parser 实现")
UNUSED_HEADER = ("命令", "原因")
CODE_PATTERN = re.compile(r"^(?:G\d+(?:\.\d+)?|M\d+)$")
PARSER_PATTERN = re.compile(r"^parser/[A-Za-z0-9_./-]+:[A-Za-z_][A-Za-z0-9_]*$")
LINK_PATTERN = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
TITLE_PATTERN = re.compile(r"^#\s+(\S+)\s+\S")
SECTION_PATTERN = re.compile(r"^##\s+(.+?)\s*$")
SEPARATOR_PATTERN = re.compile(r"^:?-{3,}:?$")
FENCE = "```"
PENDING_PARSER = "待填"
PENDING_DIFFERENCE = "待定"


class Kind(StrEnum):
    """问题类别。"""

    TABLE = "table"
    CODE = "code"
    DOC = "doc"
    TITLE = "title"
    SECTION = "section"
    CONTENT = "content"
    PARSER = "parser"
    UNUSED = "unused"


@dataclass(slots=True)
class Row:
    """总表中的一行。cells 表示单元格，line 表示行号（从 1 计）。"""

    cells: list[str]
    line: int


@dataclass(slots=True)
class Document:
    """命令文档的标题与章节。title_code 表示标题中的命令字，sections 表示章节顺序，contents 表示各章节正文。"""

    title_code: str
    sections: list[str]
    contents: dict[str, str]


@dataclass(slots=True)
class Finding:
    """一条检查问题。kind 表示类别，path 表示文件，line 表示行号，message 表示说明。"""

    kind: Kind
    path: str
    line: int | None
    message: str


def read_lines(path: Path) -> list[str]:
    """读取文本文件的所有行，返回去掉行尾换行的列表。path 表示文件路径。"""
    return path.read_text(encoding="utf-8-sig").splitlines()


def split_row(line: str) -> list[str] | None:
    """把表格行拆成单元格，返回单元格列表；不是表格行时返回 None。line 表示一行文本。"""
    text = line.strip()
    if len(text) < 2 or not (text.startswith("|") and text.endswith("|")):
        return None
    return [cell.strip() for cell in text[1:-1].split("|")]


def is_separator(cells: list[str]) -> bool:
    """判断一行是否为表格的分隔行。cells 表示拆分后的单元格。"""
    return all(SEPARATOR_PATTERN.fullmatch(cell) for cell in cells)


def find_table(lines: list[str], header: tuple[str, ...]) -> tuple[list[Row], int] | None:
    """查找表头为 header 的表格，返回数据行与表头行号（从 1 计）；找不到时返回 None。

    lines 表示文件各行，header 表示表头的单元格文本。
    """
    wanted = list(header)
    for index in range(len(lines) - 1):
        if split_row(lines[index]) != wanted:
            continue
        separator = split_row(lines[index + 1])
        if separator is None or len(separator) != len(wanted) or not is_separator(separator):
            return None
        rows = []
        cursor = index + 2
        while cursor < len(lines):
            cells = split_row(lines[cursor])
            if cells is None:
                break
            rows.append(Row(cells, cursor + 1))
            cursor += 1
        return rows, index + 1
    return None


def parse_document(lines: list[str]) -> Document:
    """解析命令文档的标题与章节。lines 表示文档各行。"""
    title_code = ""
    sections: list[str] = []
    contents: dict[str, str] = {}
    current: str | None = None
    buffer: list[str] = []
    in_fence = False
    for line in lines:
        if line.strip().startswith(FENCE):
            in_fence = not in_fence
        if not in_fence:
            title = TITLE_PATTERN.match(line)
            if title is not None and not title_code and not sections:
                title_code = title.group(1)
                continue
            section = SECTION_PATTERN.match(line)
            if section is not None:
                if current is not None:
                    contents[current] = "\n".join(buffer).strip()
                current = section.group(1)
                sections.append(current)
                buffer = []
                continue
        if current is not None:
            buffer.append(line)
    if current is not None:
        contents[current] = "\n".join(buffer).strip()
    return Document(title_code, sections, contents)


def doc_name(code: str) -> str:
    """返回命令字对应的命令文档文件名。code 表示命令字，例如 G91.1。"""
    return f"{code.lower().replace('.', '_')}.md"


def check(root: Path) -> list[Finding]:
    """检查仓库中的协议文档，返回发现的问题列表。root 表示仓库根目录。"""
    spec = root / "spec"
    index_path = spec / "commands-index.md"
    overview_path = spec / "00-overview.md"
    template_path = spec / "commands" / "TEMPLATE.md"
    findings: list[Finding] = []

    def add(kind: Kind, path: Path, line: int | None, message: str) -> None:
        findings.append(Finding(kind, display(path), line, message))

    def display(path: Path) -> str:
        try:
            return path.relative_to(root).as_posix()
        except ValueError:
            return path.as_posix()

    if not overview_path.exists():
        add(Kind.DOC, overview_path, None, "缺少协议总则")
    if not index_path.exists():
        add(Kind.DOC, index_path, None, "缺少命令总表")
        return findings
    if not template_path.exists():
        add(Kind.DOC, template_path, None, "缺少命令文档模板")
        return findings

    required = parse_document(read_lines(template_path)).sections
    lines = read_lines(index_path)
    main = find_table(lines, MAIN_HEADER)
    if main is None:
        add(Kind.TABLE, index_path, None, "找不到命令总表，或表头与分隔行格式不正确")
        return findings
    rows, _ = main

    registered: set[str] = set()
    codes: dict[str, int] = {}
    documents: set[Path] = set()
    for row in rows:
        if len(row.cells) != len(MAIN_HEADER):
            add(Kind.TABLE, index_path, row.line, f"命令总表应有 {len(MAIN_HEADER)} 列，实际为 {len(row.cells)} 列")
            continue
        code, machine_name, description, doc_cell, parser_cell = row.cells
        if not CODE_PATTERN.fullmatch(code):
            add(Kind.CODE, index_path, row.line, f"命令字不合法：{code!r}")
            continue
        if code in codes:
            add(Kind.CODE, index_path, row.line, f"命令字重复登记：{code}（首次出现在第 {codes[code]} 行）")
        else:
            codes[code] = row.line
        registered.add(code)
        if not machine_name:
            add(Kind.TABLE, index_path, row.line, f"{code} 的下位机命令名为空")
        if not description:
            add(Kind.TABLE, index_path, row.line, f"{code} 的简要描述为空")

        link = LINK_PATTERN.search(doc_cell)
        if link is None:
            add(Kind.DOC, index_path, row.line, f"{code} 的详细文档列缺少文档链接")
            continue
        target = (index_path.parent / link.group(1)).resolve()
        if target.parent != (spec / "commands").resolve():
            add(Kind.DOC, index_path, row.line, f"{code} 的详细文档不在 spec/commands 目录内")
            continue
        if target.name != doc_name(code):
            add(Kind.DOC, index_path, row.line, f"{code} 的文档文件名应为 {doc_name(code)}，实际为 {target.name}")
        if not target.exists():
            add(Kind.DOC, index_path, row.line, f"{code} 的详细文档不存在：{display(target)}")
            continue
        documents.add(target)
        document = parse_document(read_lines(target))
        if document.title_code != code:
            add(Kind.TITLE, target, 1, f"标题中的命令字应为 {code}，实际为 {document.title_code or '空'}")
        if document.sections != required:
            missing = [name for name in required if name not in document.sections]
            extra = [name for name in document.sections if name not in required]
            details = []
            if missing:
                details.append("缺少" + "、".join(missing))
            if extra:
                details.append("多余" + "、".join(extra))
            if not details:
                details.append("顺序与模板不一致")
            add(Kind.SECTION, target, None, "章节与模板不一致：" + "；".join(details))
        difference = document.contents.get("与 LinuxCNC 的差异", "")
        if not difference or difference == PENDING_DIFFERENCE:
            add(Kind.CONTENT, target, None, "“与 LinuxCNC 的差异”必须写明“无”或具体差异")
        parser = document.contents.get("Parser 引用", "")
        if not parser:
            add(Kind.CONTENT, target, None, "“Parser 引用”章节为空")
        elif parser == PENDING_PARSER:
            if parser_cell != PENDING_PARSER:
                add(Kind.PARSER, target, None, f"文档写“{PENDING_PARSER}”，总表写“{parser_cell}”")
        else:
            if not PARSER_PATTERN.fullmatch(parser):
                add(Kind.PARSER, target, None, f"引用格式不正确：{parser}，应为 parser/<路径>:<函数名>")
            if parser_cell != parser:
                add(Kind.PARSER, target, None, f"文档写“{parser}”，总表写“{parser_cell}”")

    commands_dir = spec / "commands"
    for path in sorted(commands_dir.glob("*.md")):
        if path.name == "TEMPLATE.md":
            continue
        if path.resolve() not in documents:
            add(Kind.DOC, path, None, "命令文档未在命令总表登记")

    unused = find_table(lines, UNUSED_HEADER)
    if unused is None:
        add(Kind.TABLE, index_path, None, "缺少“不采用的命令”表，或表头与分隔行格式不正确")
    else:
        unused_rows, _ = unused
        for row in unused_rows:
            if len(row.cells) != len(UNUSED_HEADER):
                add(Kind.TABLE, index_path, row.line, f"不采用的命令表应有 {len(UNUSED_HEADER)} 列")
                continue
            code, reason = row.cells
            if not CODE_PATTERN.fullmatch(code):
                add(Kind.UNUSED, index_path, row.line, f"命令字不合法：{code!r}")
                continue
            if code in registered:
                add(Kind.UNUSED, index_path, row.line, f"{code} 同时出现在命令总表中")
            if not reason:
                add(Kind.UNUSED, index_path, row.line, f"{code} 缺少不采用的原因")
            path = commands_dir / doc_name(code)
            if path.exists():
                add(Kind.UNUSED, path, None, f"{code} 不采用，不应保留命令文档")

    findings.sort(key=lambda finding: (finding.path, finding.line or 0))
    return findings


def format_finding(finding: Finding) -> str:
    """把一条问题格式化为一行文本。finding 表示检查问题。"""
    location = finding.path if finding.line is None else f"{finding.path}:{finding.line}"
    return f"{location}: {finding.message}"


def main(argv: list[str] | None = None) -> int:
    """运行检查脚本，返回进程退出码。argv 表示命令行参数。"""
    parser = argparse.ArgumentParser(description="检查协议文档的一致性。")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="仓库根目录，默认为脚本所在仓库。",
    )
    arguments = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    findings = check(arguments.root.resolve())
    for finding in findings:
        print(format_finding(finding))
    if findings:
        print(f"发现 {len(findings)} 个问题。")
        return 1
    print("检查通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
