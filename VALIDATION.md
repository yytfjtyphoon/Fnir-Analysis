# 本地验证记录

日期：2026-12-01。

## 环境

- Windows x64，系统 build 26200。
- Windows PowerShell 5.1.26100.9818（BAT 实际调用的版本）。
- Python 3.11.9，AMD64。
- 在本项目新建 `.venv`，实际通过启动脚本联网安装 `numpy 2.2.6`、`scipy 1.15.3`、`h5py 3.15.1`；`pip check` 通过。
- 项目路径包含中文及特殊括号，安装、读取文件和输出均成功。

## 已通过的检查

1. `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Run-FNIRS.ps1 -SetupOnly`：创建独立环境、安装和检查依赖成功。
2. `python -B -m unittest discover -s tests -v`：**14 项全部通过**。涵盖完整 IBC/FOI、与直接库调用的数值一致性、缓存/批量/并行计算一致性、预处理 MAT、分组、参数检查、错误输出、部分结果保留、输入哈希不变和来源文件哈希。
3. 通过 `cmd.exe` 真正启动 `Run-FNIRS.bat`，向交互提示输入参数，使用两份临时生成的 HDF5 `.nirs` 文件完成 IBC + FOI：退出码为 0，输出 `finished`，包含 4 条通道对曲线。此项使用 3 次抽样，以验证交互参数传递及执行链路。
4. 从该结果提取 `parameters`，再通过 `main.py --config` 成功重跑，生成另一份独立 JSON，原文件未覆盖。
5. 再次启动 BAT 未重复安装依赖；空 `input` 时退出码为 1，并明确提示没有输入文件。
6. 测试前后输入文件 SHA-256 一致。临时测试输入已清理，生成结果和执行日志留在 Git 忽略的 `.runtime/smoke/`；交付时 `input`、`output` 只保留 `.gitkeep`。
7. 10 个 `fhsf` 数值模块与来源版本的 SHA-256 一致，未改写核心算法。

## 验证范围

本次测试数据全部为程序生成的合成数据，用于软件和计算路径验证。未据此声称算法的临床有效性或与 MATLAB/Homer 完整等价。

已验证本机新建虚拟环境和 Windows 启动流程；未在一台全新、未安装 Python 的电脑上测试，也未逐一运行 Python 3.10、3.12、3.13。Python 本身需用户安装，BAT 负责项目依赖。

真实记录的同步、探头编号、有效通道选择及结果解释仍需按实际实验确认，见 README 的输入要求和算法边界。
