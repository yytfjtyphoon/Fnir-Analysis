# fNIRS Hyperscanning

**中文** | [English](README.en.md)

**开发者：HUANG Zepeng** · [zepenghuang@cuhk.edu.hk](mailto:zepenghuang@cuhk.edu.hk)

用于本地 fNIRS hyperscanning 分析的 Python 程序，提供网页界面与命令行入口。从 `.nirs` / Homer `.mat` 文件计算 IBC 与 FOI，查看结果图，并导出完整 JSON。

[![Windows / macOS checks](https://github.com/yytfjtyphoon/Fnir-Analysis/actions/workflows/launchers.yml/badge.svg?branch=master)](https://github.com/yytfjtyphoon/Fnir-Analysis/actions/workflows/launchers.yml?query=branch%3Amaster)

[安装](#installation) · [使用说明](docs/user-guide.zh-CN.md) · [核心模块](#modules) · [论文与引用](#citation) · [问题反馈](https://github.com/yytfjtyphoon/Fnir-Analysis/issues)

## 主要功能

- **本地分析**：数据仅在本机处理，服务监听 `127.0.0.1`；环境就绪后支持离线使用。
- **文件与参数配置**：设置 Group / Signal、配对、Channels、Chromophore 及 FOI 参数；本地导入不设单文件大小上限。
- **结果与运行记录**：提供设备估时、运行进度、FOI 图表、可选择的 IBC 曲线、JSON 下载及持久化历史记录。
- **多语言界面**：简体中文、繁體中文、English、日本語、ไทย、한국어，可在网页右上角切换。

![本地运行结果：FOI 概览、显著频段与统计摘要](docs/images/results-zh.jpg)

*本图为 Windows 本地运行截图，来自 CH004、CH005 示例记录的已完成分析。数值仅对应该次输入与参数；示例记录和完整结果 JSON 不随仓库提供。*

<a id="installation"></a>

## 安装

[下载 master 分支 ZIP](https://github.com/yytfjtyphoon/Fnir-Analysis/archive/refs/heads/master.zip)，将完整项目解压至可写目录；或使用 Git：

```bash
git clone --branch master https://github.com/yytfjtyphoon/Fnir-Analysis.git
cd Fnir-Analysis
```

### Windows

适用于 Windows 10/11、64 位 Intel/AMD 设备。

1. 接通网络，双击 **`Run-FNIRS.bat`**。
2. 启动器检查 Python 和依赖；缺少兼容 Python 时自动安装，缺失、版本不符或损坏的依赖自动补装或修复。
3. 检查完成后自动打开网页。分析期间保持启动窗口开启。

### macOS

适用于 macOS 12 或更新版本、Apple Silicon 或 Intel 设备。

1. 如尚未安装标准 64 位 Python 3.10–3.13，先按[安装说明](docs/user-guide.zh-CN.md#macos)安装官方 universal2 Python，并运行安装器附带的 `Install Certificates.command`。
2. 接通网络，双击 **`Run-FNIRS.command`**。启动器检查并配置依赖，随后打开网页。
3. 若无法通过双击启动，在项目目录的终端执行：

```bash
bash Run-FNIRS.command
```

两种系统均使用项目专用 `.venv`。后续启动时，已满足要求的依赖跳过安装。用户运行无需 Node.js、MATLAB 或 LaTeX；下载 ZIP 的用户也无需安装 Git。完整要求与故障处理见[使用说明](docs/user-guide.zh-CN.md#requirements)。

## 使用说明

选择文件并配置 **Group / Signal** → **下一步** 设置参数 → 核对文件与预计用时 → **开始分析** → 查看结果图或下载 JSON。

运行记录保存在本机，重启后可继续查看，通过 **删除** 按钮自行管理。网页导入按 1 MiB 分块写入；大文件也可预先放入 `input/`，通过 **导入 input 文件夹** 直接使用，避免生成额外的导入副本。

| 文档 | 内容 |
|---|---|
| [完整使用说明](docs/user-guide.zh-CN.md) | Windows / macOS 安装、逐步操作与真实界面截图 |
| [输入与分组](docs/user-guide.zh-CN.md#groups) | Group / Signal 对应关系及[输入格式](docs/user-guide.zh-CN.md#input) |
| [结果与输出](docs/user-guide.zh-CN.md#results) | 估时、图表、历史记录及 [JSON 字段](docs/user-guide.zh-CN.md#output) |
| [命令行与重复运行](docs/user-guide.zh-CN.md#cli) | 文本交互、固定参数配置与重复分析 |
| [算法流程与适用范围](docs/user-guide.zh-CN.md#algorithm) | 处理流程、统计约定与适用限制 |
| [优化说明](OPTIMIZATION.md) / [验证记录](VALIDATION.md) | 性能优化依据、数值一致性与实际验证范围 |

完整英文版入口：[English overview](README.en.md) · [English user guide](docs/user-guide.en.md)。

<a id="modules"></a>

## 核心模块

| 模块 | 职责 |
|---|---|
| [`fhsf/`](fhsf/) | 输入读取、预处理、小波、IBC 与 FOI 数值算法 |
| [`pipeline.py`](pipeline.py) | 本地分组、输入检查、算法调用与 JSON 输出 |
| [`compact_ibc.py`](compact_ibc.py) / [`execution.py`](execution.py) | 计算调度、缓存与并行选项 |
| [`local_gui.py`](local_gui.py) / [`web/`](web/) | 本地网页服务、参数表单、六语言界面与结果图 |
| [`runtime_estimate.py`](runtime_estimate.py) / [`run_store.py`](run_store.py) | 设备估时与运行记录管理 |
| [`bootstrap.py`](bootstrap.py) / [`main.py`](main.py) | 环境准备与命令行入口 |

Windows 默认使用优化计算路径，macOS 使用原库参考路径。执行差异及验证范围见[算法说明](docs/user-guide.zh-CN.md#algorithm)与[验证记录](VALIDATION.md)。

<a id="citation"></a>

## 论文与引用

在研究中使用本项目时，请引用以下论文：

> Zhou, X., Ng, F.F.Y. & Wong, P.C.M. Addressing arbitrary choices of frequency band of interest in fNIRS hyperscanning. *Scientific Reports* **16**, 19400 (2026). https://doi.org/10.1038/s41598-026-50540-z

[阅读论文](https://doi.org/10.1038/s41598-026-50540-z) · [引用元数据（CITATION.cff）](CITATION.cff)

## 参与贡献

可通过 [Issues](https://github.com/yytfjtyphoon/Fnir-Analysis/issues) 报告问题或提出建议，请注明操作系统、Python 版本、复现步骤及相关错误信息。

代码贡献请 Fork 仓库，在独立分支修改并提交 Pull Request。提交前执行[验证章节](docs/user-guide.zh-CN.md#validation)中的检查，并同步更新中英文文档。运行依赖列于 [`requirements.txt`](requirements.txt)。

## 算法来源与许可

数值算法源自 `fnir-backend` 的 hyperscanning 流程；来源版本与文件哈希见 [`ALGORITHM_SOURCE.json`](ALGORITHM_SOURCE.json)。来源说明及已有第三方许可见 [`NOTICE.md`](NOTICE.md) 与 [`licenses/`](licenses/)。本仓库尚未指定项目级开源许可证。
