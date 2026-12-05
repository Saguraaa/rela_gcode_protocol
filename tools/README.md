# 检查脚本

## check_spec.py

检查协议文档的一致性，使用 Python 3.11 及以上版本与标准库。

```text
python tools/check_spec.py [--root 仓库根目录]
```

检查内容：

- 命令总表格式正确，命令字合法，下位机命令名与简要描述非空。
- 总表每行的详细文档存在，文件名符合命名规则，标题中的命令字与总表一致。
- 命令文档的章节与顺序与 `TEMPLATE.md` 一致。
- "与 LinuxCNC 的差异"章节非空。
- 命令文档的"Parser 引用"与总表的"Parser 实现"一致，引用格式合法。
- 不采用的命令没有对应的命令文档。
- `spec/commands/` 中没有未登记的命令文档。

检查通过时退出码为 0，发现问题时输出问题位置并返回 1。

## 测试

```text
python -m unittest discover -s tools -p "test_*.py"
```
