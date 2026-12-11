# RELA-GCODE协议仓库

本仓库定义上位机与下位机之间使用的 GCODE协议。协议以 LinuxCNC GCODE为基础，只保留 RELA 项目用得上的命令，一个命令对应一个需求操作。仓库同时存放下位机 Parser，每条命令的解析部分引用到对应代码位置。

## 目录

- `spec/00-overview.md`：总则，包含程序结构、坐标与轴、单位、字格式、行号与注释、模态状态、错误应答。
- `spec/commands-index.md`：命令总表，命令的唯一登记处。
- `spec/commands/`：命令文档，一个命令一个文件，模板为 `TEMPLATE.md`。
- `parser/`：下位机 Parser 源码或快照。
- `conformance/`：检测用例。
- `reference/linuxcnc/`：LinuxCNC 参考文档。
- `tools/`：检查脚本。

## 阅读顺序

1. `spec/00-overview.md`
2. `spec/commands-index.md`
3. `spec/commands/` 中的各命令文档

## 当前版本

0.1.0 的上位机导出要求、兼容性变化和下位机待办见[五轴设备文件交接](RELA-DEVICE-HANDOFF.md)。
