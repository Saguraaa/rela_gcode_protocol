"""验证协议文档检查脚本。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import check_spec

TEMPLATE = """# <命令字> <名称>

## 命令签名

## 参数

| 参数 | 类型 | 单位 | 范围 | 是否必填 |
| --- | --- | --- | --- | --- |

## 行为

## 对模态状态的影响

## 错误情况

## 与 LinuxCNC 的差异

## Parser 引用
"""


def index_text(rows: list[tuple[str, str, str, str]], unused: list[tuple[str, str]] | None = None) -> str:
    """生成命令总表文本。

    rows 每项依次为命令字、下位机命令名、简要描述与 Parser 实现列；unused 为不采用的命令与原因。
    """
    lines = [
        "# 命令总表",
        "",
        "| LinuxCNC 命令 | 下位机命令名 | 简要描述 | 详细文档 | Parser 实现 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for code, machine_name, description, parser_cell in rows:
        link = f"[{code} 文档](./commands/{check_spec.doc_name(code)})"
        lines.append(f"| {code} | {machine_name} | {description} | {link} | {parser_cell} |")
    lines.extend(["", "## 不采用的命令", "", "| 命令 | 原因 |", "| --- | --- |"])
    for code, reason in unused or []:
        lines.append(f"| {code} | {reason} |")
    lines.append("")
    return "\n".join(lines)


def doc_text(code: str, name: str, *, difference: str = "无。", parser: str = "待填") -> str:
    """生成命令文档文本。

    code 为命令字，name 为名称，difference 为差异章节正文，parser 为 Parser 引用章节正文。
    """
    return f"""# {code} {name}

## 命令签名

```
{code}
```

## 参数

无。

## 行为

测试。

## 对模态状态的影响

无。

## 错误情况

无。

## 与 LinuxCNC 的差异

{difference}

## Parser 引用

{parser}
"""


class CheckSpecTest(unittest.TestCase):
    """验证检查脚本的各项规则。"""

    def setUp(self) -> None:
        """建立临时仓库目录。"""
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name)
        commands = self.root / "spec" / "commands"
        commands.mkdir(parents=True)
        (self.root / "spec" / "00-overview.md").write_text("# 协议总则\n", encoding="utf-8")
        (commands / "TEMPLATE.md").write_text(TEMPLATE, encoding="utf-8")

    def tearDown(self) -> None:
        """删除临时仓库目录。"""
        self._temp.cleanup()

    def write(self, index: str, docs: dict[str, str]) -> None:
        """写入命令总表与命令文档。index 为总表文本，docs 为文件名到文档文本的映射。"""
        (self.root / "spec" / "commands-index.md").write_text(index, encoding="utf-8")
        for name, text in docs.items():
            (self.root / "spec" / "commands" / name).write_text(text, encoding="utf-8")

    def findings(self) -> list[check_spec.Finding]:
        """运行检查并返回全部问题。"""
        return check_spec.check(self.root)

    def messages(self) -> list[str]:
        """运行检查并返回全部问题说明。"""
        return [finding.message for finding in self.findings()]

    def test_valid_repo_passes(self) -> None:
        """验证格式正确的仓库没有发现问题。"""
        self.write(
            index_text([("G0", "G0", "快速定位移动", "待填")]),
            {"g0.md": doc_text("G0", "快速定位移动")},
        )
        self.assertEqual(self.findings(), [])

    def test_missing_section_is_reported(self) -> None:
        """验证缺少章节时报告问题。"""
        document = doc_text("G0", "快速定位移动").replace("## 行为", "## 动作")
        self.write(index_text([("G0", "G0", "快速定位移动", "待填")]), {"g0.md": document})
        self.assertIn(check_spec.Kind.SECTION, {finding.kind for finding in self.findings()})

    def test_section_order_is_reported(self) -> None:
        """验证章节顺序不同时报告问题。"""
        document = doc_text("G0", "快速定位移动").replace(
            "## 行为\n\n测试。\n\n## 对模态状态的影响\n\n无。\n\n## 错误情况\n\n无。",
            "## 错误情况\n\n无。\n\n## 行为\n\n测试。\n\n## 对模态状态的影响\n\n无。",
        )
        self.write(index_text([("G0", "G0", "快速定位移动", "待填")]), {"g0.md": document})
        self.assertIn("顺序与模板不一致", "".join(self.messages()))

    def test_title_code_mismatch_is_reported(self) -> None:
        """验证标题命令字与总表不一致时报告问题。"""
        self.write(
            index_text([("G0", "G0", "快速定位移动", "待填")]),
            {"g0.md": doc_text("G1", "快速定位移动")},
        )
        self.assertIn(check_spec.Kind.TITLE, {finding.kind for finding in self.findings()})

    def test_orphan_document_is_reported(self) -> None:
        """验证未登记的命令文档报告问题。"""
        self.write(
            index_text([("G0", "G0", "快速定位移动", "待填")]),
            {"g0.md": doc_text("G0", "快速定位移动"), "g1.md": doc_text("G1", "直线进给移动")},
        )
        self.assertIn("命令文档未在命令总表登记", "".join(self.messages()))

    def test_parser_reference_mismatch_is_reported(self) -> None:
        """验证文档与总表的 Parser 引用不一致时报告问题。"""
        document = doc_text("G0", "快速定位移动", parser="parser/src/parser.c:parse_g0")
        self.write(index_text([("G0", "G0", "快速定位移动", "待填")]), {"g0.md": document})
        self.assertIn(check_spec.Kind.PARSER, {finding.kind for finding in self.findings()})

    def test_parser_reference_format_is_reported(self) -> None:
        """验证 Parser 引用格式不正确时报告问题。"""
        reference = "C:/src/parser.c:parse_g0"
        document = doc_text("G0", "快速定位移动", parser=reference)
        self.write(index_text([("G0", "G0", "快速定位移动", reference)]), {"g0.md": document})
        self.assertIn("引用格式不正确", "".join(self.messages()))

    def test_file_name_rule_is_reported(self) -> None:
        """验证命令文档文件名不符合规则时报告问题。"""
        self.write(
            index_text([("G0", "G0", "快速定位移动", "待填")]).replace("./commands/g0.md", "./commands/g0x.md"),
            {"g0x.md": doc_text("G0", "快速定位移动")},
        )
        self.assertIn("文档文件名应为", "".join(self.messages()))

    def test_missing_unused_table_is_reported(self) -> None:
        """验证缺少不采用的命令表时报告问题。"""
        index = index_text([("G0", "G0", "快速定位移动", "待填")]).split("## 不采用的命令")[0]
        self.write(index, {"g0.md": doc_text("G0", "快速定位移动")})
        self.assertIn("不采用的命令", "".join(self.messages()))

    def test_unused_command_with_document_is_reported(self) -> None:
        """验证不采用的命令存在文档时报告问题。"""
        self.write(
            index_text([("G0", "G0", "快速定位移动", "待填")], unused=[("G20", "英寸")]),
            {"g0.md": doc_text("G0", "快速定位移动"), "g20.md": doc_text("G20", "英寸单位")},
        )
        self.assertIn(check_spec.Kind.UNUSED, {finding.kind for finding in self.findings()})

    def test_pending_difference_is_reported(self) -> None:
        """验证差异章节写待定时报告问题。"""
        document = doc_text("G0", "快速定位移动", difference="待定")
        self.write(index_text([("G0", "G0", "快速定位移动", "待填")]), {"g0.md": document})
        self.assertIn("与 LinuxCNC 的差异", "".join(self.messages()))

    def test_invalid_code_is_reported(self) -> None:
        """验证命令字不合法时报告问题。"""
        self.write(index_text([("G", "G", "快速定位移动", "待填")]), {})
        self.assertIn(check_spec.Kind.CODE, {finding.kind for finding in self.findings()})


if __name__ == "__main__":
    unittest.main()
