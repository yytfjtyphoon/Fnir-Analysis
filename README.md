# fNIRS Hyperscanning 使用说明 / User Manual

[中文说明](#chinese-manual) | [English Manual](#english-manual)

<a id="chinese-manual"></a>

## 中文说明

本程序用于读取本地 `.nirs` 或 Homer `.mat` 文件，计算跨参与者通道相干性（IBC）及感兴趣频段（FOI），并以 JSON 格式保存分析结果。程序提供本地网页界面（GUI）和命令行界面（CLI），支持文件选择、Group / Signal 配置、分析执行及结果查看。

分析代码源自 `fnir-backend` 的 hyperscanning 任务流程，可独立运行，无需原网站账号、数据库或 OSS 服务。数值算法模块位于 `fhsf/`，命令行交互及本地文件调度由 `main.py`、`pipeline.py` 实现。网页界面通过 Python 标准库提供本地服务，仅监听 `127.0.0.1`，不加载外部网页资源。

![本地分析结果：FOI 概览、显著频段及统计摘要](docs/images/results-zh.jpg)

**结果界面。** 本说明书配图均截取自 Windows 本地运行的网页。结果图来自已完成的 CH004、CH005 示例记录分析：2 个 Group，每组 4 份文件，共生成 13,068 条 IBC 曲线。图中数值对应该次输入及参数，不代表其他数据的预期结果。操作截图以下方单组配置为例；示例原始记录及完整结果 JSON 不随仓库发布。

### 系统要求

| 项目 | Windows | macOS |
|---|---|---|
| 操作系统 | Windows 10/11 | macOS 12 或更新版本 |
| 处理器架构 | 64 位 Intel/AMD | Apple Silicon 或 Intel |
| Python | 标准 64 位 Python 3.10–3.13；缺少兼容版本时自动安装 | 标准 64 位 Python 3.10–3.13；缺少兼容版本时需先手动安装 |
| 默认启动入口 | `Run-FNIRS.bat` | `Run-FNIRS.command` |
| 网络条件 | 首次安装或修复依赖时需要联网；环境就绪后支持离线分析 | 首次安装或修复依赖时需要联网；环境就绪后支持离线分析 |

项目须完整解压至可写目录。运行环境不依赖 MATLAB、Node.js、LaTeX、Git、Homebrew 或编译器。Python 3.14 及更新版本、实验性 free-threaded 构建，以及 Windows ARM64 自动安装暂不在支持范围内。

### Windows 安装与启动

1. [下载 master 分支 ZIP 压缩包](https://github.com/yytfjtyphoon/Fnir-Analysis/archive/refs/heads/master.zip)，将**完整项目**解压至可写目录，例如 `C:\Fnir-Analysis`。启动脚本须与其余项目文件保存在同一目录结构中，不支持在压缩包内直接运行。
2. 接通网络后，双击 **`Run-FNIRS.bat`**，并保持启动窗口开启。
3. 启动器检查可用的 Python 版本。未检测到兼容版本时，自动从 python.org 下载 **Python 3.13.17 x64**，校验 SHA-256 及 Python Software Foundation 数字签名，然后安装至当前用户目录。通常无需管理员权限或手动配置 PATH。
4. 启动器检查项目 `.venv` 中的依赖包，安装缺失或版本不符的依赖，并修复无法导入的依赖。检查通过后，程序自动打开本地网页。首次安装耗时取决于网络及设备性能。

后续启动仍使用 `Run-FNIRS.bat`。依赖版本及导入检查均通过时，启动器跳过下载与安装，直接启动程序。

若机构策略禁止自动安装 Python，应由管理员安装标准 **64 位 Python 3.10–3.13**，再运行启动器。[Python 官方下载页](https://www.python.org/downloads/release/python-31317/)提供兼容安装包及校验值。

### macOS 安装与启动

macOS 启动器负责依赖包检查、安装及程序启动。首次使用时，如设备尚未安装兼容的 Python，须先通过官方安装器完成安装。

1. 下载项目 master 分支 ZIP 压缩包，将完整项目解压至可写目录，例如 `~/Documents/Fnir-Analysis`。
2. 如已安装标准 **64 位 Python 3.10–3.13**，可跳过此步骤。否则，从 [Python 3.13.17 官方页面](https://www.python.org/downloads/release/python-31317/)下载 **macOS installer / universal2**，打开 `.pkg` 并按提示安装。系统可能要求输入管理员密码。安装完成后，运行 `/Applications/Python 3.13/Install Certificates.command`。启动器不使用 Apple 自带的 `/usr/bin/python3`，无需安装 Xcode。安装流程详见 [Python 官方 macOS 安装说明](https://docs.python.org/3.13/using/mac.html#installation-steps)。
3. 双击 **`Run-FNIRS.command`**。启动器自动检查并安装依赖，随后打开本地网页。

若脚本缺少执行权限，可在「终端」执行以下命令。第一行路径须替换为实际项目目录；此方式同样执行自动依赖检查与安装：

```bash
cd "$HOME/Documents/Fnir-Analysis"
bash Run-FNIRS.command
```

如需通过双击启动，可在项目目录执行以下命令，为启动脚本赋予执行权限：

```bash
chmod +x Run-FNIRS.command Run-Console.command
```

启动过程无需手动激活虚拟环境或执行 `sudo pip`。Apple Silicon 设备建议使用原生 ARM64 Python。`.venv` 应在目标设备上创建，不应从 Windows 或其他 Mac 设备复制。macOS 依赖采用预编译 wheel 安装，不在目标设备上编译科学计算库。

为保持数值一致性，macOS 使用原算法库的未缓存、单线程参考计算路径，结果中记录 `engine: reference`。该路径的运行时间可能长于 Windows 优化路径。预计用时基于同一参考路径测量，以范围形式显示；单组计算期间，进度可能暂时保持不变。实际耗时保存在运行记录中。

#### macOS 命令行启动

完成 Python 安装后，可通过 `bootstrap.py` 检查依赖并启动程序。以下示例使用 `python3.13`；使用其他兼容版本时，应替换为对应的命令名：

```bash
cd "$HOME/Documents/Fnir-Analysis"
python3.13 -B bootstrap.py                 # 检查依赖后打开网页
python3.13 -B bootstrap.py --setup-only    # 仅检查并安装运行依赖
python3.13 -B bootstrap.py --console       # 检查依赖后进入文本交互
```

运行环境配置完成后，可直接执行以下命令：

```bash
.venv/bin/python3 -B main.py --list
.venv/bin/python3 -B main.py --config config.local.json
.venv/bin/python3 -B local_gui.py
```

`config.local.json` 须参照 `examples/config.json` 预先配置。命令行模式从项目 `input/` 读取文件；双击 `Run-Console.command` 可启动文本交互界面。

### 依赖检查与环境管理

- Windows 与 macOS 共用 `bootstrap.py`，每次启动前检查 Python 版本、依赖版本及实际导入情况。
- 固定依赖版本为 `numpy==2.2.6`、`scipy==1.15.3`、`h5py==3.15.1`。符合版本要求且可正常导入的依赖包跳过安装；缺失或版本不符的包按固定版本安装，无法正常导入的包单独重装。
- 依赖安装至**项目专用 `.venv`**，不复用或修改系统 Python 及其他软件环境中的依赖包。
- 缺少 pip 时自动安装；需要安装依赖且 pip 版本过旧时，下载固定版本的官方 wheel，校验 SHA-256 后更新项目内的 pip。所有依赖均可用时，不因 pip 更新而访问网络。
- `.venv` 损坏、版本不兼容或来自其他系统时，先备份至 `.runtime/venv-backup-*`，再重新创建。该操作保留 `input`、`output` 及历史记录。下载失败后可重新运行启动器；仅在检查通过后启动分析程序。
- 首次安装或修复依赖需要联网。环境就绪后支持离线分析。临时文件与下载缓存位于 `.runtime/`。

Windows 仅检查并安装依赖的命令：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Run-FNIRS.ps1 -SetupOnly
```

macOS 对应命令为 `bash Run-FNIRS.command --setup-only`。项目迁移至其他设备后，应在目标设备上重新配置运行环境。

### 网页操作流程

以下操作适用于 Windows 与 macOS。

1. 若浏览器未自动打开，将启动窗口中的 `http://127.0.0.1:端口/` 地址复制至浏览器地址栏。
2. 在 Group 中点击 **选择多份文件**，或逐行选择文件。每组须包含至少两份同步记录；添加其他组时，点击 **新增 Group**。
3. 点击 **下一步**，填写任务名称，选择配对、年龄、HbO/HbR/HbT、通道和是否执行 FOI；核对文件表及预计用时后点击 **开始分析**。
4. 运行时查看已用时间、预计剩余时间及进度。完成后点击 **查看结果图**；也可在 **运行记录** 中打开历史结果、下载完整 JSON。
5. 分析结束后点击页面右上角 **退出程序**，再关闭浏览器及启动窗口。

![文件分组：Group_1 中的四份本地记录及 Input 编号](docs/images/groups-zh.jpg)

**文件选择与分组。** 图中演示 CH004 的四份记录。通过 **选择多份文件** 导入记录，使用 **↑ / ↓** 调整 Input 顺序；需要分析其他同步记录组时，点击 **新增 Group**。语言切换菜单位于页面右上角。

![分析设置：任务名称、组内配对、年龄、血红蛋白类型、通道及 FOI](docs/images/settings-zh.jpg)

**配对与参数。** 按研究方案填写参数，随后向下滚动，核对文件对应关系及预计用时。图示参数仅用于说明控件位置。

分析期间须保持启动窗口开启。关闭网页不会停止后台任务，重新访问原地址可查看运行状态。未提交的分组草稿在页面刷新后不予保留。强行关闭启动窗口可能导致分析中断，已保存检查点的状态可能仍为 `running`。

Windows 文本交互入口为 **`Run-Console.bat`**，macOS 为 **`Run-Console.command`**。两个入口均在启动前检查并安装依赖。输入 `q` 退出交互，按 Ctrl+C 中断计算。各运行模式均保留源文件，每次分析单独保存结果。

### 界面语言设置

页面右上角的语言菜单支持 **简体中文、繁體中文、English、日本語、ไทย、한국어**。选择后立即更新表单、校验提示、设备估时、运行状态、历史记录、结果图表及删除确认，无需刷新网页，也不会重新上传文件或重新运行分析。

切换语言时，程序保留已选文件、Group / Signal 顺序、任务名称、分析参数、人员配对及结果图的通道选择。语言偏好保存在 `.runtime/preferences.json`，页面刷新、程序重启或服务端口变更后仍然有效。首次启动默认使用简体中文。

文件名、自定义名称、Group / Signal 编号及结果 JSON 字段不随语言设置变更。常见操作错误提供对应语言的提示；底层库及系统诊断保留原文，以供故障排查。无法识别的诊断附于当前语言的错误说明之后。语言设置仅适用于网页界面，不改变命令行交互语言。全部界面翻译随项目提供，支持离线使用，无需额外安装依赖。

### 运行监控与结果管理

#### 运行时间估算

进入参数页后，程序读取本机 CPU 型号、逻辑核心数及当前可用内存，并检查输入文件的采样点数、采样率、通道数及所选配对。随后通过合成信号基准测试测量本机小波计算性能。该测试仅用于性能校准，不生成分析结果图表或结果 JSON。

预计用时以**范围**形式显示。性能测试通常需要数秒至半分钟，低性能设备可能需要更长时间。同一设备及计算规模的校准缓存保留 15 分钟；点击 **检测设备并估算** 可重新执行测量。修改参数后自动更新估算结果，迁移至其他设备后重新校准。当前算法使用 CPU 计算，不使用 GPU。

![运行前核对表及本机 CPU、内存和预计用时](docs/images/estimate-zh.jpg)

**运行前核对。** 图中为单组四份文件在截图设备上的估算范围。确认 Group / Signal 对应关系及参数后，点击 **开始分析**。其他设备、输入或参数会产生不同的估算结果。

分析期间，Windows 优化路径根据已完成曲线数更新预计剩余时间；macOS 参考路径在单组计算期间可能不更新进度。进入 FOI 计算后，界面显示相应统计阶段。电源模式、后台任务、内存压力及文件结构均可能影响实际耗时，估算范围仅供参考。超出估算范围时，程序继续显示运行状态，完成状态以实际计算结果为准。同一设备上后续执行相近规模的任务时，估算会参考已完成运行的实际耗时；不含设备信息的旧版结果不参与校正。

#### 结果预览

- **FOI 概览**：三个预设频段的范围、显著频率点比例及最小校正 p 值。
- **显著频段图**：使用对数频率坐标，与原 fNIRS 项目的结果展示一致。
- **逐频率统计曲线及表格**：显示校正 p 值及检测频段。图表中 `−log10(p)` 的显示上限为 300，原始数值完整保存在 JSON 中。
- **IBC 曲线**：按 Group、人员配对及两侧通道选择对应分析结果。曲线直接读取结果数据，不进行重采样、重新计算或模拟替换。
- **文件对应关系**：保留 Group → Signal → 文件名、参数与长短通道。

![真实结果中的 FOI 统计表与可按 Group、人员及通道选择的 IBC 曲线](docs/images/curve-zh.jpg)

**查看指定曲线。** 打开结果后向下滚动，在 IBC 曲线区域依次选择 Group、人员配对及两侧通道。图中显示真实结果中 `Group_1 / Input_1 ↔ Input_2 / Channel 1 ↔ Channel 1` 的曲线；鼠标悬停可读取频率点数值。

仅执行 IBC 的任务支持曲线预览；分析失败时，可查看错误信息及已保存的部分结果。图表通过本地 SVG 渲染，不依赖外部 CDN、Node.js 或联网服务。结果 JSON 由本地服务读取，网页仅接收统计摘要及当前所选曲线；下载文件保留完整原始 JSON。

#### 运行记录保留与删除

**运行记录** 默认长期保留，重启网页或程序后仍可查看。旧版及 CLI 在 `output` 中保存的结果会自动加入列表。运行中的任务不能删除。

![本地运行记录列表：状态、曲线数量、耗时、查看结果及删除入口](docs/images/history-zh.jpg)

**历史结果。** 每行对应一次分析，可通过 **查看结果** 重新打开图表，或通过 **删除** 查看并确认清理范围。截图中的任务名称由用户或导入流程生成，不随界面语言变更。

点击运行记录对应的 **删除** 按钮后，界面显示删除范围并请求确认。确认后，该次结果 JSON、运行记录及新版本管理的任务配置移至 **Windows 回收站 / macOS 废纸篓**。**原始文件和 `input/.gui` 导入副本予以保留**，其他任务不受影响。macOS 通过 Finder 执行移动，首次操作可能需要授予终端控制 Finder 的权限。权限被拒绝时，程序显示错误并保留尚未移动的文件，不执行永久删除。如需恢复，应将文件还原至原位置后刷新列表；永久清理由用户通过操作系统完成。

历史索引、日志及估时信息保存在 `.runtime/runs/`，该目录属于持久化运行数据。备份或迁移完整历史时，应同时保留 `output/` 与 `.runtime/runs/`；如需使用原配置重新分析，还须保留 `input/`。上述本地数据均由 Git 忽略规则排除。

### Group 与 Signal 配置

- **Group**：一组同步采集的记录，例如 `CH004`、`CH005`。名称可编辑，须非空且互不重复。Group 仅用于组织和汇总记录，不代表系统会进行组间差异检验。
- **Signal / Input**：组内输入记录的编号，例如 `Input_1`、`Input_2`；每个编号对应一份文件，通常是一位参与者的一次记录。文件可包含多个测量通道及血红蛋白分量，Input 编号不表示通道编号或 HbO/HbR/HbT。
- **分析分量**：参数页的 **血红蛋白类型 / Chromophore** 用于选择参与相干性计算的血红蛋白浓度变化序列。每次运行选择一个分量，统一应用于所有 Group、参与者及所选通道；例如选择 HbO 时，计算双方的 HbO 序列之间的相干性。分别分析 HbO、HbR 和 HbT 时，须分别运行三次。
- 批量选择文件后，界面显示各文件对应的 Input 编号。可通过 **↑ / ↓** 调整顺序，或逐行更换文件、添加及移除 Signal。编号根据行顺序自动更新，无需手动输入。
- 各组相同 Input 编号应代表相同角色或位置。例如，定义 `Input_1=母亲`、`Input_2=婴儿` 时，各组均应保持该对应关系。
- 配对在**同组内部**执行。勾选 `Input_1 ↔ Input_2` 时会应用于每个组；不同组人数不同时，仅显示所有组共同存在的编号。选择“所有配对”则各组分别计算该组全部人员对。
- 运行前的核对表显示 **Group → Signal → 文件名**；结果字段 `groups[].signals` 保留相同对应关系。参数 `groups[].files` 的数组顺序与 Signal 顺序一致。

分析分量与后端参数的对应关系：

| 界面选项 | `mrs` | 分析序列 |
|---|---|---|
| HbO | `1` | 氧合血红蛋白浓度变化 Δ[HbO] |
| HbR | `2` | 脱氧血红蛋白浓度变化 Δ[HbR] |
| HbT | `3` | 总血红蛋白浓度变化 Δ[HbT] = Δ[HbO] + Δ[HbR] |

原始光强输入经预处理后生成上述三个分量。对于已预处理的 `conc` 数组，程序按既有分量顺序读取，不根据数据自动识别或重排 HbO/HbR/HbT。

配置示例：

| Group | Signal | 文件 |
|---|---|---|
| CH004 | Input_1 | CH004_subj1_001.nirs |
| CH004 | Input_2 | CH004_subj2_001.nirs |
| CH005 | Input_1 | CH005_subj1_001.nirs |
| CH005 | Input_2 | CH005_subj2_001.nirs |

网页界面支持选择任意可访问位置的本地文件，无需预先调整目录结构。所选文件复制至 `input/.gui/唯一目录/原文件名`，各副本独立保存，避免同名覆盖。文件仅传输至本机 `127.0.0.1` 服务，不上传云端。单文件上限为 2 GB，同一 Group 内的文件名须唯一。移除 Signal 仅解除当前分组关系，已导入副本仍保存在 `input/.gui`；如需清理，应在全部分析结束后手动删除。

如输入文件已按下节规范存放于 `input`，可点击 **导入 input 文件夹** 自动生成分组。该操作将替换当前分组草稿，不扫描隐藏目录 `.gui`。导入后可修改组名及 Input 顺序。

### 输入目录与文件规范

文件夹导入及命令行模式使用以下目录结构。

单组数据存放于 `input` 根目录：

```text
input/
  person_01.nirs
  person_02.nirs
```

多组数据按直接子目录分组，每个子目录对应一个 Group，目录内每个文件对应一个 Input：

```text
input/
  Group_A/
    person_01.nirs
    person_02.nirs
  Group_B/
    person_01.nirs
    person_02.nirs
```

根目录文件和子文件夹可以同时存在，分别作为不同组。仅扫描一层子目录，不递归扫描更深目录。文件按名称排序，窗口会明确显示 `Input_1`、`Input_2` 与文件名的对应关系。每个选中的 Group 至少包含两个文件。

#### 输入文件格式

- `.nirs` 必须是 **MATLAB v7.3 / HDF5** 格式，根字段包含 `d`（光强）、`t`（时间，秒）、`s`（刺激标记）和 `SD`。
- `SD` 至少包含 `MeasList` 和 `Lambda`。当前流程要求两个波长。
- 已预处理 `.mat` 支持 `Homer` 组或根结构，包含上述字段及 `conc`。`conc` 的 MATLAB 维度为 `时间 × 血红蛋白成分 × 通道`，第二维按 `HbO、HbR、HbT` 排列；所选分量必须存在。该顺序须由数据提供方确认，程序不读取分量名称来验证其含义。
- 不支持非 HDF5 格式的旧版 MAT 文件或 SNIRF 文件。修改扩展名不构成文件格式转换。
- 同组文件应事先完成时间同步，采样率和通道布局一致。程序检查采样间隔、采样率、通道范围等；**不自动根据触发器对齐，也不自动重采样**。
- 同组参与者的记录长度不同时，每个人员对按较短记录长度计算，并在输出中记录警告。跨组 FOI 统计要求探头布局一致，并建议采用一致的采样率及记录时长。若各组生成的频率数组长度不同，程序保留 IBC 结果并提示 FOI 无法合并。

### 命令行参数说明

| 提示 | 示例 / 默认值 | 含义 |
|---|---|---|
| Groups | `all` 或 `1,2` | 选择扫描出的组 |
| Age | `7` | 年龄（岁），用于原始光强的 DPF 计算；一次运行使用同一年龄参数 |
| Chromophore | `1` | `1=HbO`、`2=HbR`、`3=HbT`；不是 Signal 文件编号 |
| Connections | `all` 或 `1-2,1-3` | 每组内要分析的参与者配对；Input 编号从 1 开始 |
| Channels | `all` 或 `1,2,5`、`1-5` | 配对双方共同选用的通道集合 |
| Run FOI | `y` | 是否在 IBC 后继续长减短通道统计；`n` 只输出 IBC |
| Advanced settings | `n` | 默认不修改频段、首尾裁剪、抽样次数等参数 |

`all` 连接表示每组内所有不同人员的无重复配对。指定连接必须在每个选定组中存在。

通道计算采用配对双方所选通道的全部组合。例如，选择三个通道时，每个人员对计算 `3 × 3 = 9` 个跨通道组合；选择 33 个通道及 6 个人员对时，共计算 `33 × 33 × 6 = 6534` 条相干性曲线。记录长度及组合数量增加时，计算耗时和内存需求相应增加。

高级参数默认值：频率 `0.0099–2.01 Hz`、首尾各裁剪 `0` 秒、FOI 抽样 `500` 次、随机种子 `42`。最大分析频率须低于输入采样率的一半。

**FOI 分析须包含可匹配的短通道与长通道。** 本算法沿用原项目的探头约定，将 `SD.MeasList` 中探测器编号 `>15` 的通道判定为短通道，并按光源编号进行匹配。该规则不依据实际距离识别通道。输入数据不含短通道时，可设置 `Run FOI = n`，仅执行 IBC 分析。

### JSON 输出说明

每次运行生成一个独立文件。主要字段如下：

| 字段 | 内容 |
|---|---|
| `status` | `finished`、`failed` 或 `cancelled`；处理中保存的检查点为 `running` |
| `parameters` | 本次完整参数、Group 与相对文件路径 |
| `algorithmSource` | 数值模块来源版本及 SHA-256 |
| `groups[].records[]` | `subjectPair`、`channelPair`、`condition`、`frequency` 和 `coherence` |
| `groups[].signals[]` | `signalName`（Input 编号）、`fileName`（原文件名）、`file`（input 内相对路径） |
| `groups[].shortChannels/longChannels` | 按原探头约定识别的长短通道 |
| `totalRecordCount` | IBC 曲线记录总数 |
| `foi` | 各频率 p 值、校正 p 值、显著标记、预设/检测频段及抽样稳定性 |
| `warnings` | 长度截断、无效通道组合等说明 |
| `error` | 失败原因；仅失败或中断时出现 |
| `elapsedSeconds` | 运行耗时 |

结果文件采用 UTF-8 编码，非有限数值 NaN/Infinity 转换为标准 JSON 的 `null`。所有成功计算的 IBC 记录完整保留，不按原网页版本的数量限制截断。每个 Group 计算完成后保存一次检查点；后续 FOI 失败时，已完成的 IBC 仍可查看，整体状态标记为 `failed`。分析开始前发生的配置 JSON 语法错误或交互输入错误仅在命令行窗口显示。

`foi.ppStats` 的数组维度为 `频率 × 通道排除比例 × 抽样规模`；`foi.indexSum` 为 `抽样规模 × 通道排除比例 × 预设频段`。本入口只使用排除比例 0。预设 FOI 是频率数组的索引范围 `27–36`、`44–58`、`69–81`，不是固定 Hz 区间，应读取输出中的实际频率。

### 算法流程与适用范围

```text
读取本地文件 → 去阶跃 → 光密度 → DPF / HbO、HbR、HbT
             → 所选人员及通道对的 Morlet 小波平方相干性 → 时间平均 IBC
             → 长通道 IBC − 匹配短通道 IBC
             → 逐频率右尾单样本 t 检验 → Bonferroni 校正
             → 随机抽样稳定性 → JSON
```

本程序沿用源项目的以下实现与限制：

- 原始数据预处理采用近似消光系数表及去阶跃流程，未调用小波运动伪迹校正，不构成完整 Homer/MATLAB 流程的严格等价实现。
- 每个文件视为一个 condition，不按 `s` 触发器分段。不同 Group 的记录在 FOI 阶段汇总，不执行 Group A 与 Group B 的组间差异检验。
- FOI 汇总通道对比列执行 t 检验，未先按参与者对求均值；多个通道对比不应直接视为独立被试。
- 抽样稳定性分析通过重复抽取人员对并执行检验实现，不通过打乱条件标签建立零分布，未实现 SCI 驱动的通道比例剔除。
- IBC 是 0–1 范围的小波平方相干性，不是模型预测、诊断分数或最终临床结论。

本地封装提供输入检查、严格 JSON 输出、完整记录保存及可重复随机种子；`fhsf/` 数值模块保持来源版本不变。Windows 默认使用 `compact_ibc.py` 调度原小波及平滑内核：复用单信号准备结果、复制必要数组以释放 FFT 补零空间，并保留输出频率所需的完整尺度平滑边界。**计算保留全部所选文件、通道、采样点及输出频率，并保持原浮点精度。** macOS 使用原库未缓存、单线程参考路径。

Windows 优化路径按 Group 顺序处理，通道对最多 6 路并行。信号缓存按实际数组字节数管理，容量为启动时空闲内存的 25%，最高 8 GB，并为计算临时数组预留空间。该数值仅限制缓存容量，不限制进程总内存。优化路径约每 5 秒在网页日志中更新已完成通道对数量、百分比及缓存大小。`groups[].execution` 记录执行引擎与调度选项。优化依据及等价性验证详见 [OPTIMIZATION.md](OPTIMIZATION.md)。

### 命令行与重复运行

Windows 手动准备环境：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B main.py
```

无需激活虚拟环境。安装后查看扫描结果：

```powershell
.\.venv\Scripts\python.exe -B main.py --list
```

使用固定参数重新运行分析时，应参照 `examples/config.json` 创建 `config.local.json`，并将占位文件名替换为实际输入文件路径，然后执行：

```powershell
.\.venv\Scripts\python.exe -B main.py --config config.local.json
```

配置文件中的输入路径均相对于项目 `input/`，不相对于配置文件所在目录。仓库仅提供参数模板，不包含真实记录。已有结果 JSON 的 `parameters` 对象可作为后续运行的配置。自定义配置建议保存为 `config.local.json`，该文件已由 Git 忽略规则排除；提交至仓库的示例配置应保留占位文件名。

### 项目结构

```text
Run-FNIRS.bat / Run-FNIRS.ps1  Windows GUI 启动、虚拟环境及依赖准备
Run-Console.bat                Windows 命令行交互入口
Run-FNIRS.command             macOS GUI 启动及 Python 查找
Run-Console.command           macOS 文本交互入口
bootstrap.py                  两系统共用：检查、补装、修复依赖及启动
local_gui.py / web/index.html 本地服务、网页结构及后台分析调度
web/app.js                   文件选择、参数设置及分析操作
web/i18n.js / locales.json    六语言字典、界面切换及偏好保存
web/results.js / results.css  估时、运行记录、FOI 图表和可切换 IBC 曲线
runtime_estimate.py            设备性能测试、计算规模估算及本机历史校正
run_store.py                   持久化记录、结果读取及系统回收站/废纸篓操作
main.py                       命令行交互与参数读取
pipeline.py                   本地分组、输入验证、IBC/FOI 调用及 JSON 输出
execution.py                  按可用内存选择原算法的缓存与并行选项
compact_ibc.py                 Windows 默认缓存、精确尺度边界及通道对调度
fhsf/                         原数值算法模块
input/                        本地输入数据
output/                       每次运行的结果 JSON
examples/config.json          非交互配置示例
tests/                        人工合成数据测试和计算一致性测试
ALGORITHM_SOURCE.json         来源提交及数值模块文件哈希
NOTICE.md / licenses/         来源与已有第三方许可说明
.runtime/runs/                本机运行记录及日志（长期保留，不入 Git）
.runtime/preferences.json     本机语言偏好（不入 Git）
.github/workflows/launchers.yml Windows / macOS 启动及回归检查
.venv/ / .runtime/            环境、估时缓存及测试临时文件（不入 Git）
```

`input`、`output` 中的数据、日志、虚拟环境、`.env` 及 `*.local.json` 均由 Git 忽略规则排除；两个数据目录仅跟踪 `.gitkeep`。输入副本与分析结果应分别保存于 `input` 和 `output`，避免将本地数据纳入版本管理。

### 常见故障与处理

- **Windows 未检测到兼容 Python**：启动器自动安装兼容版本。若机构策略阻止安装，应由管理员安装标准 64 位 Python 3.10–3.13 后重新运行。
- **macOS 未检测到兼容 Python**：按 macOS 安装步骤配置标准 universal2 Python，再运行 `.command`。Apple 系统自带 Python 及 Python 3.14 以上版本不在本项目支持范围内。
- **macOS 脚本无法通过双击启动**：在终端进入项目目录后执行 `bash Run-FNIRS.command`，或按安装章节为脚本赋予执行权限。
- **macOS 下载发生证书错误**：执行官方安装器附带的 `Install Certificates.command`，保留 SSL 证书校验。机构网络要求代理时，应使用机构提供的代理配置。
- **本地网页未自动打开**：将启动窗口显示的 `http://127.0.0.1:端口/` 地址复制至浏览器地址栏。端口由程序自动选择，无需配置公网访问。
- **页面刷新后分组草稿丢失**：未提交的分组仅保存在当前页面，须重新配置。已提交任务的运行状态仍可查看。
- **依赖下载失败**：检查网络及代理配置后重新运行启动器。已下载文件优先使用缓存；依赖检查未通过时，分析程序不予启动。
- **未检测到输入文件**：检查文件扩展名及目录层级，确认每组至少包含两份记录；可通过 `main.py --list` 检查扫描结果。
- **HDF5 / file signature 错误**：输入文件不符合受支持的 MATLAB v7.3/HDF5 格式，应从数据生成软件重新导出兼容文件。
- **FOI 通道匹配失败**：检查探头编号、长短通道及所选通道。仅需计算相干性时，可选择 IBC-only。
- **计算时间较长或进度暂未更新**：计算量随人员配对数、通道组合数及记录长度增加。Windows 优化路径定期更新进度；信号准备阶段及 macOS 单组参考计算期间，进度可能暂时保持不变。
- **迁移目录后虚拟环境不可用**：重新运行启动器，不可用的 `.venv` 将备份至 `.runtime/venv-backup-*` 后重建。应保留 `input`、`output` 及 `.runtime/runs` 中的数据。

### 验证与维护

Windows 自动化测试命令：

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

测试使用临时生成的合成数据，检查完整 IBC/FOI 流程、与直接算法调用的一致性、缓存/批量路径的一致性、输入文件保留、错误 JSON、参数和格式检查。数值模块哈希也会与 `ALGORITHM_SOURCE.json` 比对。测试临时文件写入 `.runtime/tests`。

验证记录详见 [VALIDATION.md](VALIDATION.md)。参数、输入格式、安装方式或输出字段发生变更时，应同步更新本说明及相关测试。

[Windows/macOS × Python 3.11/3.13 自动检查已通过](https://github.com/yytfjtyphoon/Fnir-Analysis/actions/runs/46836048788)，覆盖首次安装、禁止访问包索引时复用依赖、算法回归，以及通过启动器启动和退出本地网页服务。macOS 远端测试采用 Apple Silicon；Intel Mac 与 Finder 桌面操作的验证范围详见 [VALIDATION.md](VALIDATION.md)。

新增界面文案应同步添加至 `web/locales.json` 的六种语言字典，并使用 `t(key, parameters)` 或 HTML 的 `data-i18n` 引用。六份字典须保持相同键名及 `{parameter}` 占位符；`tests/test_i18n.py` 检查字典一致性、界面引用及偏好保存。JavaScript 语法可通过 `node --check web/app.js`、`node --check web/i18n.js`、`node --check web/results.js` 检查。Node.js 仅用于开发验证，不属于用户运行依赖。

2026-12-02 已完成真实示例的完整网页流程验证：2 组 × 4 份文件、33 通道、每组 6 个人员配对，共生成 13,068 条 IBC 曲线，并执行 500 次 FOI 抽样，状态均为 `finished`。本机实测耗时约 31 分 14 秒，进程峰值工作集约 8.55 GiB。上述数据仅代表该次输入及测试设备，不能直接用于推定其他设备的性能。优化保留原算法及全部所选输入范围，精确一致性对照详见 [OPTIMIZATION.md](OPTIMIZATION.md)。

---

<a id="english-manual"></a>

## English Manual

This application reads local `.nirs` or Homer `.mat` files, computes inter-participant channel coherence (IBC) and frequencies of interest (FOI), and saves analysis results in JSON format. It provides a local web interface (GUI) and a command-line interface (CLI) for file selection, Group / Signal configuration, analysis execution and result review.

The analysis code is derived from the hyperscanning workflow in `fnir-backend`. The application operates independently and does not require an account on the original website, a database or an OSS service. Numerical algorithms are located in `fhsf/`; command-line interaction and local file orchestration are implemented in `main.py` and `pipeline.py`. The web interface uses a Python standard-library server that listens only on `127.0.0.1` and does not load external web resources.

![Local analysis results showing the FOI overview, significant bands and summary statistics](docs/images/results-en.jpg)

**Result interface.** All screenshots in this manual were captured from the application running locally on Windows. Result charts display a completed analysis of real CH004 and CH005 example recordings: two Groups of four files, producing 13,068 IBC curves. Values apply to that input and parameter configuration and are not expected outcomes for other datasets. Workflow screenshots below illustrate a single-Group configuration. The example recordings and complete result JSON are not distributed with the repository.

### System Requirements

| Item | Windows | macOS |
|---|---|---|
| Operating system | Windows 10/11 | macOS 12 or later |
| Processor architecture | 64-bit Intel/AMD | Apple Silicon or Intel |
| Python | Standard 64-bit Python 3.10–3.13; installed automatically if no compatible version is available | Standard 64-bit Python 3.10–3.13; manual installation required if no compatible version is available |
| Default launcher | `Run-FNIRS.bat` | `Run-FNIRS.command` |
| Network access | Required for initial installation or dependency repair; configured environments support offline analysis | Required for initial installation or dependency repair; configured environments support offline analysis |

Extract the complete project to a writable directory. The runtime does not require MATLAB, Node.js, LaTeX, Git, Homebrew or a compiler. Python 3.14 and later, experimental free-threaded builds and automatic installation on Windows ARM64 are not currently supported.

### Windows Installation and Startup

1. [Download the master branch ZIP archive](https://github.com/yytfjtyphoon/Fnir-Analysis/archive/refs/heads/master.zip) and extract the **complete project** to a writable directory, such as `C:\Fnir-Analysis`. Retain the project directory structure, including all files required by the launcher. Running directly from the archive is not supported.
2. Connect to the Internet, double-click **`Run-FNIRS.bat`**, and keep the launcher window open.
3. The launcher checks for a compatible Python installation. If none is available, it downloads **Python 3.13.17 x64** from python.org, verifies the SHA-256 checksum and Python Software Foundation digital signature, and installs Python for the current user. Administrator privileges and manual PATH configuration are generally not required.
4. The launcher checks dependencies in the project `.venv`, installs missing or incompatible packages, and repairs packages that cannot be imported. Once the checks pass, the local web interface opens automatically. Initial installation time depends on network and device performance.

Use `Run-FNIRS.bat` for subsequent launches. If dependency versions and imports pass verification, the launcher skips downloading and installation and starts the application directly.

If institutional policy prevents automatic Python installation, an administrator should install standard **64-bit Python 3.10–3.13** before the launcher is run again. Compatible installers and checksums are available on the [official Python download page](https://www.python.org/downloads/release/python-31317/).

### macOS Installation and Startup

The macOS launcher checks and installs Python packages and starts the application. If a compatible Python installation is not already available, install Python using the official installer before first use.

1. Download the project master branch ZIP archive and extract the complete project to a writable directory, such as `~/Documents/Fnir-Analysis`.
2. Skip this step if standard **64-bit Python 3.10–3.13** is already installed. Otherwise, download the **macOS installer / universal2** package from the [official Python 3.13.17 page](https://www.python.org/downloads/release/python-31317/), open the `.pkg`, and follow the installation instructions. An administrator password may be required. After installation, execute `/Applications/Python 3.13/Install Certificates.command`. The launcher does not use Apple's `/usr/bin/python3`, and Xcode is not required. Refer to the [official Python macOS installation instructions](https://docs.python.org/3.13/using/mac.html#installation-steps) for details.
3. Double-click **`Run-FNIRS.command`**. The launcher checks and installs dependencies, then opens the local web interface.

If the script does not have execution permission, run the following commands in Terminal. Replace the first-line directory with the actual project location. This method performs the same automatic dependency checks and installation:

```bash
cd "$HOME/Documents/Fnir-Analysis"
bash Run-FNIRS.command
```

To enable double-click startup, execute the following command in the project directory to grant execution permission:

```bash
chmod +x Run-FNIRS.command Run-Console.command
```

Manual virtual-environment activation and `sudo pip` are not required. Native ARM64 Python is recommended on Apple Silicon. Create `.venv` on the target device; do not copy it from Windows or another Mac. macOS dependencies are installed from precompiled wheels, without compiling scientific libraries on the target device.

To preserve numerical consistency, macOS uses the original library's uncached, single-threaded reference calculation, recorded as `engine: reference` in the results. This path may take longer than the optimized Windows path. Duration estimates are measured using the same reference path and displayed as a range. Progress may temporarily remain unchanged during a group calculation. Actual elapsed time is retained in the run record.

#### macOS Command-Line Startup

After installing Python, use `bootstrap.py` to check dependencies and start the application. The examples below use `python3.13`; substitute the command for another compatible Python version if required:

```bash
cd "$HOME/Documents/Fnir-Analysis"
python3.13 -B bootstrap.py                 # Check dependencies and open the web interface
python3.13 -B bootstrap.py --setup-only    # Check and install dependencies only
python3.13 -B bootstrap.py --console       # Check dependencies and start console interaction
```

Once the environment is configured, the following commands can be executed directly:

```bash
.venv/bin/python3 -B main.py --list
.venv/bin/python3 -B main.py --config config.local.json
.venv/bin/python3 -B local_gui.py
```

Prepare `config.local.json` using `examples/config.json` as a template before running a configured analysis. Console mode reads files from the project `input/` directory. Double-clicking `Run-Console.command` also starts the text interface.

### Dependency Checks and Environment Management

- Windows and macOS share `bootstrap.py`, which checks the Python version, dependency versions and actual package imports before each launch.
- Required versions are `numpy==2.2.6`, `scipy==1.15.3` and `h5py==3.15.1`. Packages with the correct version that import successfully are retained. Missing or incompatible packages are installed at the required versions; packages that cannot be imported are reinstalled individually.
- Dependencies are installed in the **project-specific `.venv`**. Packages in the system Python or other applications' environments are neither reused nor modified.
- If pip is missing, it is installed automatically. If dependencies need installation and pip is outdated, the launcher downloads a fixed official wheel, verifies its SHA-256 checksum and updates pip inside the project environment. It does not access the network solely to update pip when all dependencies are usable.
- A damaged, incompatible or foreign-system `.venv` is backed up to `.runtime/venv-backup-*` before recreation. Input files, output files and run history are preserved. If a download fails, rerun the launcher. Analysis starts only after the environment checks pass.
- Initial installation and dependency repair require Internet access. Once configured, the environment supports offline analysis. Temporary files and download caches are stored in `.runtime/`.

To check and install dependencies without starting the application on Windows:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Run-FNIRS.ps1 -SetupOnly
```

The macOS equivalent is `bash Run-FNIRS.command --setup-only`. When migrating the project to another device, configure the runtime environment again on that device.

### Web Interface Workflow

The following procedure applies to both Windows and macOS. English button labels are used below; select **English** from the language menu at the top right if required.

1. If the browser does not open automatically, copy the `http://127.0.0.1:port/` address displayed in the launcher window into the browser address bar.
2. Within a Group, click **Select files** to select multiple files, or select files individually by row. Each Group must contain at least two synchronized recordings. Click **Add Group** to create additional groups.
3. Click **Next: select pairs**, enter a task name, and configure participant pairs, age, HbO/HbR/HbT, channels and FOI analysis. Review the file mapping and estimated duration, then click **Start analysis**.
4. Monitor elapsed time, estimated remaining time and progress. On completion, click **View result charts**. Previous results and complete JSON downloads are also available through **Run history**.
5. After analysis has finished, click **Quit app** at the top right, then close the browser and launcher windows.

![File grouping with four local recordings and their Input identifiers in Group_1](docs/images/groups-en.jpg)

**File selection and grouping.** The example contains four CH004 recordings. Use **Select files** to import recordings and **↑ / ↓** to arrange Input order. Click **Add Group** for another set of synchronized recordings. The language menu is at the top right.

![Analysis settings for the run name, participant pairs, age, chromophore, channels and FOI](docs/images/settings-en.jpg)

**Pairs and settings.** Enter parameters according to the study protocol, then scroll down to review file mappings and the estimated duration. The displayed settings illustrate the controls only.

Keep the launcher window open throughout analysis. Closing the browser does not stop the background task; revisit the original address to view its status. Unsubmitted Group drafts are not retained after a page refresh. Forcibly closing the launcher may interrupt analysis and leave saved checkpoints marked `running`.

The console launchers are **`Run-Console.bat`** on Windows and **`Run-Console.command`** on macOS. Both check and install dependencies before starting. Enter `q` to exit interaction, or press Ctrl+C to interrupt calculation. All modes preserve source files and save a separate result for each run.

### Interface Language Settings

The language menu at the top right supports **Simplified Chinese, Traditional Chinese, English, Japanese, Thai and Korean**. Selecting a language immediately updates forms, validation messages, device estimates, run status, history, result charts and deletion confirmation. No page refresh, file re-upload or analysis restart is required.

Language changes preserve selected files, Group / Signal order, task names, analysis parameters, participant pairs and chart channel selections. The preference is stored in `.runtime/preferences.json` and remains effective after a page refresh, application restart or server-port change. Simplified Chinese is the default on first launch.

File names, custom labels, Group / Signal identifiers and result JSON fields do not change with the interface language. Common operation errors are translated; diagnostics from underlying libraries and the operating system retain their original text for troubleshooting. Unrecognized diagnostics are appended to the error explanation in the selected language. Language settings apply only to the web interface, not to console interaction. All translations are bundled with the project for offline use, without additional dependencies.

### Run Monitoring and Result Management

#### Runtime Estimation

On the settings page, the application reads the CPU model, logical core count and currently available memory, and inspects the input sample count, sampling rate, channel count and selected pairs. A synthetic-signal benchmark then measures local wavelet-computation performance. The benchmark is used only for performance calibration and does not generate analysis charts or result JSON files.

Estimated duration is displayed as a **range**. The benchmark usually takes several seconds to half a minute; slower devices may require more time. Calibration results for the same device and workload are cached for 15 minutes. Click **Benchmark and estimate** to repeat the measurement. Estimates update after parameter changes, and calibration is repeated after migration to another device. The algorithm currently uses the CPU, not the GPU.

![Pre-run file review, CPU and memory information, and estimated processing time](docs/images/estimate-en.jpg)

**Pre-run review.** This estimate applies to one Group of four files on the capture device. Confirm the Group / Signal mappings and parameters before clicking **Start analysis**. Other devices, inputs or settings will produce different estimates.

During analysis, the optimized Windows path updates remaining-time estimates using the number of completed curves. The macOS reference path may not update progress within a group calculation. A separate statistical stage is displayed when FOI processing begins. Power mode, background activity, memory pressure and file structure can affect actual duration; estimates are provided for reference only. If the estimated range is exceeded, the application continues to display the running state. Completion is determined by the actual calculation result. Subsequent runs of similar size on the same device also use previous elapsed times for correction; older results without device information do not contribute to this correction.

#### Result Preview

- **FOI overview:** Ranges of the three predefined bands, proportions of significant frequency bins and minimum corrected p-values.
- **Significant frequency bands:** A logarithmic frequency display consistent with the original fNIRS project's result view.
- **Per-frequency statistical curves and tables:** Corrected p-values and detected bands. The chart display of `−log10(p)` is capped at 300; original values are retained in full in the JSON.
- **IBC curves:** Results selected by Group, participant pair and the channels on both sides. Curves are read directly from the result data, without resampling, recalculation or synthetic substitution.
- **File mapping:** Group → Signal → file name, together with parameters and short-/long-channel assignments.

![FOI statistics and an actual IBC curve selected by Group, participant pair and channels](docs/images/curve-en.jpg)

**Inspecting a curve.** Scroll down in the result preview and select the Group, participant pair and channels for both Signals. The screenshot shows the actual curve for `Group_1 / Input_1 ↔ Input_2 / Channel 1 ↔ Channel 1`. Hover over the curve to inspect values at individual frequency points.

IBC-only runs support curve preview. Failed runs retain error information and any saved partial results for inspection. Charts are rendered locally using SVG, without an external CDN, Node.js or online service. The local server reads the result JSON and sends only statistical summaries and the selected curve to the browser. Downloads contain the complete original JSON.

#### Run History Retention and Deletion

**Run history** is retained indefinitely by default and remains available after restarting the page or application. Results saved in `output` by earlier versions or the CLI are added to the list automatically. Running tasks cannot be deleted.

![Local run history with status, curve counts, elapsed time, result viewing and deletion controls](docs/images/history-en.jpg)

**Previous results.** Each row represents one analysis. Click **View result** to reopen its charts, or **Delete** to review and confirm the deletion scope. Task names are supplied by the user or import process and do not change with the interface language.

Click **Delete** for a run to review the deletion scope and confirm the operation. On confirmation, that run's result JSON, run record and task configuration managed by current versions are moved to the **Windows Recycle Bin / macOS Trash**. **Original files and imported copies in `input/.gui` are retained**; other tasks are unaffected. macOS uses Finder to move files and may initially require permission for Terminal to control Finder. If permission is denied, an error is displayed and files not yet moved are retained; the application does not perform permanent deletion. To restore a run, restore the files to their original locations and refresh the list. Permanent deletion is performed by the user through the operating system.

History indexes, logs and timing information in `.runtime/runs/` are persistent run data. Back up or migrate both `output/` and `.runtime/runs/` to preserve the complete history. Retain `input/` as well if analysis must be repeated using an existing configuration. These local data are excluded from Git tracking.

### Group and Signal Configuration

- **Group:** A set of synchronously acquired recordings, such as `CH004` or `CH005`. Group names are editable and must be nonempty and unique. Groups organize and aggregate recordings; they do not imply a between-group difference test.
- **Signal / Input:** An input-recording identifier within a Group, such as `Input_1` or `Input_2`. Each identifier maps to one file, typically one recording from one participant. A file may contain multiple measurement channels and hemoglobin components; its Input identifier does not identify a channel or HbO/HbR/HbT.
- **Analysis component:** The **Chromophore** setting selects the hemoglobin concentration-change time series used for coherence analysis. One component is selected per run and applied to all Groups, participants and selected channels. Selecting HbO, for example, computes coherence between the two participants' HbO time series. To analyze HbO, HbR and HbT separately, perform three runs.
- After multiple files are selected, the interface displays the Input identifier for each file. Use **↑ / ↓** to reorder rows, replace individual files, or add and remove Signals. Identifiers update automatically with the row order and do not require manual entry.
- The same Input identifier should represent the same role or position in every Group. For example, if `Input_1=mother` and `Input_2=infant`, retain that mapping across all Groups.
- Pairing occurs **within each Group**. Selecting `Input_1 ↔ Input_2` applies that pair to every Group. When Group sizes differ, only identifiers present in all Groups are offered for explicit pairing. **Analyze all pairs within each Group** calculates all participant pairs separately within each Group.
- The pre-run review table displays **Group → Signal → file name**. The result field `groups[].signals` retains the same mapping. The order of the `groups[].files` parameter array defines Signal order.

Analysis components map to the backend parameter as follows:

| Interface option | `mrs` | Analyzed time series |
|---|---|---|
| HbO | `1` | Change in oxyhemoglobin concentration, Δ[HbO] |
| HbR | `2` | Change in deoxyhemoglobin concentration, Δ[HbR] |
| HbT | `3` | Change in total hemoglobin concentration, Δ[HbT] = Δ[HbO] + Δ[HbR] |

Preprocessing raw light-intensity inputs produces these three components. For a preprocessed `conc` array, the application reads the existing component order; it does not infer or reorder HbO/HbR/HbT from the data.

Configuration example:

| Group | Signal | File |
|---|---|---|
| CH004 | Input_1 | CH004_subj1_001.nirs |
| CH004 | Input_2 | CH004_subj2_001.nirs |
| CH005 | Input_1 | CH005_subj1_001.nirs |
| CH005 | Input_2 | CH005_subj2_001.nirs |

The web interface accepts local files from any accessible location, without requiring prior directory reorganization. Selected files are copied to `input/.gui/unique-directory/original-filename`; each copy is stored separately to prevent overwriting files with the same name. Transfers are limited to the local `127.0.0.1` service and do not upload data to the cloud. The maximum individual file size is 2 GB, and file names within a Group must be unique. Removing a Signal only removes its current Group association. Imported copies remain in `input/.gui` and may be deleted manually after all analyses have finished.

If files are already arranged in `input` according to the next section, click **Import input folder** to generate Groups automatically. This replaces the current Group draft and excludes the hidden `.gui` directory from scanning. Group names and Input order remain editable after import.

### Input Directory and File Specifications

Folder import and console mode use the following directory structures.

For a single Group, place files in the `input` root:

```text
input/
  person_01.nirs
  person_02.nirs
```

For multiple Groups, each immediate subdirectory represents one Group, and each file within it represents one Input:

```text
input/
  Group_A/
    person_01.nirs
    person_02.nirs
  Group_B/
    person_01.nirs
    person_02.nirs
```

Root-level files and subdirectories may coexist and are treated as separate Groups. Only one subdirectory level is scanned; deeper directories are not searched recursively. Files are sorted by name, and the interface displays their `Input_1`, `Input_2`, etc. mappings. Every selected Group must contain at least two files.

#### Input File Formats

- `.nirs` files must use **MATLAB v7.3 / HDF5** format and contain root fields `d` (light intensity), `t` (time in seconds), `s` (stimulus markers) and `SD`.
- `SD` must contain at least `MeasList` and `Lambda`. The current workflow requires two wavelengths.
- Preprocessed `.mat` files may use a `Homer` group or the root structure and must contain the fields above plus `conc`. The MATLAB dimensions of `conc` are `time × hemoglobin component × channel`, with the second dimension ordered as `HbO, HbR, HbT`; the selected component must exist. The data provider must confirm this order. The application does not read component labels to verify their meaning.
- Older non-HDF5 MAT files and SNIRF files are not supported. Changing a file extension does not convert its format.
- Files within a Group must be synchronized in advance and have matching sampling rates and channel layouts. The application checks sampling intervals, sampling rates and channel ranges. **It does not automatically align recordings using triggers or resample inputs.**
- If paired recordings have different lengths, calculations use the shorter length for that participant pair and record a warning. Cross-group FOI statistics require consistent probe layouts; matching sampling rates and recording durations are recommended. If Groups produce frequency arrays of different lengths, the application preserves IBC results and reports that FOI results cannot be combined.

### Command-Line Parameters

| Prompt | Example / default | Description |
|---|---|---|
| Groups | `all` or `1,2` | Select the Groups found during scanning |
| Age | `7` | Age in years, used for DPF calculation from raw light intensity; one age applies to the entire run |
| Chromophore | `1` | `1=HbO`, `2=HbR`, `3=HbT`; separate from Signal file identifiers |
| Connections | `all` or `1-2,1-3` | Participant pairs to analyze within each Group; Input numbering starts at 1 |
| Channels | `all`, `1,2,5` or `1-5` | The channel set selected for both members of each pair |
| Run FOI | `y` | Whether to perform long-minus-short-channel statistics after IBC; `n` outputs IBC only |
| Advanced settings | `n` | Retain default frequency limits, trimming, sampling repetitions and other settings |

The `all` connection setting selects every unique pair of different participants within each Group. Explicitly selected connections must exist in every selected Group.

Channel calculations include all combinations of the selected channels on both participants. For example, three selected channels produce `3 × 3 = 9` cross-channel combinations per participant pair. With 33 channels and six participant pairs, the total is `33 × 33 × 6 = 6534` coherence curves. Longer recordings and additional combinations increase processing time and memory requirements.

Advanced defaults are a frequency range of `0.0099–2.01 Hz`, trimming of `0` seconds at each end, `500` FOI sampling repetitions and random seed `42`. The maximum analysis frequency must be below half the input sampling rate.

**FOI analysis requires matching short and long channels.** Following the source project's probe convention, channels with detector identifiers `>15` in `SD.MeasList` are classified as short channels and matched by source identifier. This rule does not classify channels by physical distance. If the input contains no short channels, set `Run FOI = n` to perform IBC analysis only.

### JSON Output

Each run generates a separate result file. The principal fields are listed below.

| Field | Contents |
|---|---|
| `status` | `finished`, `failed` or `cancelled`; checkpoints saved during processing are marked `running` |
| `parameters` | Complete run parameters, Groups and relative file paths |
| `algorithmSource` | Source version and SHA-256 hashes of the numerical modules |
| `groups[].records[]` | `subjectPair`, `channelPair`, `condition`, `frequency` and `coherence` |
| `groups[].signals[]` | `signalName` (Input identifier), `fileName` (original file name) and `file` (path relative to input) |
| `groups[].shortChannels/longChannels` | Short and long channels identified using the source probe convention |
| `totalRecordCount` | Total number of IBC curve records |
| `foi` | Per-frequency p-values, corrected p-values, significance flags, predefined/detected bands and sampling stability |
| `warnings` | Length truncation, invalid channel combinations and other warnings |
| `error` | Failure reason, included only on failure or interruption |
| `elapsedSeconds` | Run duration in seconds |

Result files use UTF-8 encoding. Non-finite NaN/Infinity values are converted to standard JSON `null`. All successfully computed IBC records are retained without the original web version's record-count truncation. A checkpoint is saved after each Group completes. If subsequent FOI processing fails, completed IBC results remain available and the overall status is marked `failed`. Configuration JSON syntax errors or interactive input errors occurring before analysis starts are reported only in the console window.

The dimensions of `foi.ppStats` are `frequency × channel-exclusion proportion × sample size`; those of `foi.indexSum` are `sample size × channel-exclusion proportion × predefined band`. This application uses only exclusion proportion 0. The predefined FOIs are frequency-array index ranges `27–36`, `44–58` and `69–81`, not fixed intervals in Hz. Read the output frequency values to determine their actual ranges.

### Algorithm Workflow and Scope

```text
Read local files → Step removal → Optical density → DPF / HbO, HbR, HbT
                 → Morlet wavelet squared coherence for selected participant/channel pairs
                 → Time-averaged IBC
                 → Long-channel IBC − Matched short-channel IBC
                 → Per-frequency right-tailed one-sample t-test → Bonferroni correction
                 → Random-sampling stability → JSON
```

The application retains the following implementations and limitations of the source project:

- Raw-data preprocessing uses an approximate extinction-coefficient table and step removal. It does not apply wavelet motion-artifact correction and is not a strictly equivalent implementation of the complete Homer/MATLAB workflow.
- Each file is treated as one condition; recordings are not segmented using `s` triggers. Records from different Groups are aggregated during FOI processing, without a Group A versus Group B difference test.
- FOI t-tests aggregate channel-contrast columns without first averaging by participant pair. Multiple channel contrasts should not be treated directly as independent participants.
- Sampling stability is assessed by repeatedly sampling participant pairs and rerunning the test. It does not construct a null distribution by shuffling condition labels, and SCI-driven proportional channel exclusion is not implemented.
- IBC is wavelet squared coherence in the range 0–1. It is not a model prediction, diagnostic score or final clinical conclusion.

The local application adds input validation, strict JSON output, complete record retention and reproducible random seeds. Numerical modules in `fhsf/` remain unchanged from the recorded source version. On Windows, `compact_ibc.py` schedules the original wavelet and smoothing kernels, reuses single-signal preparation results, copies required arrays to release FFT zero-padding storage, and retains the complete scale-smoothing boundaries required for the output frequencies. **All selected files, channels, samples and output frequencies are retained at the original floating-point precision.** macOS uses the original library's uncached, single-threaded reference path.

The optimized Windows path processes Groups sequentially, with up to six concurrent channel-pair calculations. The signal cache is managed by actual array byte size and is limited to 25% of initially available memory, capped at 8 GB, with additional space reserved for temporary calculation arrays. This is a cache limit, not a limit on total process memory. Approximately every five seconds, the optimized path updates the web log with completed channel-pair counts, percentages and cache size. `groups[].execution` records the execution engine and scheduling options. Optimization rationale and equivalence checks are documented in [OPTIMIZATION.md](OPTIMIZATION.md).

### Command-Line Execution and Repeated Runs

To prepare the environment manually on Windows:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B main.py
```

Virtual-environment activation is not required. To inspect discovered input files after installation:

```powershell
.\.venv\Scripts\python.exe -B main.py --list
```

For repeated analysis with fixed parameters, create `config.local.json` using `examples/config.json` as a template. Replace placeholder file names with actual input paths, then run:

```powershell
.\.venv\Scripts\python.exe -B main.py --config config.local.json
```

Input paths in configuration files are always relative to the project `input/` directory, not to the configuration file's directory. The repository provides a parameter template and does not include real recordings. The `parameters` object from an existing result JSON can be used as a subsequent run configuration. Save custom configurations as `config.local.json`, which is excluded from Git tracking. Example configurations committed to the repository should retain placeholder file names.

### Project Structure

```text
Run-FNIRS.bat / Run-FNIRS.ps1   Windows GUI launcher, virtual environment and dependency setup
Run-Console.bat               Windows console launcher
Run-FNIRS.command             macOS GUI launcher and Python detection
Run-Console.command           macOS console launcher
bootstrap.py                  Shared dependency checks, installation, repair and startup
local_gui.py / web/index.html Local server, web structure and background analysis scheduling
web/app.js                    File selection, parameter settings and analysis controls
web/i18n.js / locales.json    Six-language dictionaries, switching and preference persistence
web/results.js / results.css  Timing estimates, run history, FOI charts and selectable IBC curves
runtime_estimate.py           Device benchmarks, workload estimation and local history correction
run_store.py                  Persistent records, result retrieval and Recycle Bin / Trash operations
main.py                       Console interaction and parameter loading
pipeline.py                   Local grouping, input validation, IBC/FOI invocation and JSON output
execution.py                  Original-library cache and parallel options based on available memory
compact_ibc.py                Windows default cache, exact scale boundaries and channel-pair scheduling
fhsf/                         Original numerical algorithm modules
input/                        Local input data
output/                       Result JSON files from individual runs
examples/config.json          Non-interactive configuration example
tests/                        Synthetic-data tests and numerical consistency tests
ALGORITHM_SOURCE.json         Source commit and numerical-module file hashes
NOTICE.md / licenses/         Source attribution and existing third-party license information
.runtime/runs/                Persistent local run records and logs; excluded from Git
.runtime/preferences.json     Local language preference; excluded from Git
.github/workflows/launchers.yml Windows / macOS launcher and regression checks
.venv/ / .runtime/            Environment, timing caches and temporary test files; excluded from Git
```

Data in `input` and `output`, logs, virtual environments, `.env` and `*.local.json` are excluded by Git ignore rules; only `.gitkeep` is tracked in the two data directories. Store input copies in `input` and analysis results in `output` to keep local data outside version control.

### Troubleshooting

- **No compatible Python detected on Windows:** The launcher installs a compatible version automatically. If institutional policy prevents installation, an administrator should install standard 64-bit Python 3.10–3.13 before the launcher is run again.
- **No compatible Python detected on macOS:** Install standard universal2 Python as described in the macOS installation section, then run the `.command` launcher. Apple's system Python and Python 3.14 or later are outside the supported configuration.
- **macOS script cannot be launched by double-clicking:** Open Terminal in the project directory and execute `bash Run-FNIRS.command`, or grant execution permission as described in the installation section.
- **Certificate error during a macOS download:** Execute `Install Certificates.command` supplied by the official installer. Retain SSL certificate verification. If the institutional network requires a proxy, use its approved proxy configuration.
- **Local web interface does not open automatically:** Copy the `http://127.0.0.1:port/` address from the launcher window into the browser address bar. The port is selected automatically; public network access is not required.
- **Group draft is lost after a page refresh:** Unsubmitted Groups exist only in the current page and must be configured again. Submitted task status remains available.
- **Dependency download fails:** Check network and proxy settings, then rerun the launcher. Previously downloaded files are reused from the cache where available. Analysis does not start until dependency checks pass.
- **No input files detected:** Verify file extensions and directory depth, and ensure each Group contains at least two recordings. Use `main.py --list` to inspect scan results.
- **HDF5 / file signature error:** The input is not in the supported MATLAB v7.3/HDF5 format. Export a compatible file from the data-generation software.
- **FOI channel matching fails:** Verify probe identifiers, short/long channels and the selected channel set. Select IBC-only if only coherence is required.
- **Long processing time or temporarily unchanged progress:** Workload increases with participant pairs, channel combinations and recording length. The optimized Windows path updates progress periodically; progress may remain unchanged during signal preparation or a macOS reference calculation for one Group.
- **Virtual environment is unusable after moving the directory:** Rerun the launcher. The unusable `.venv` is backed up to `.runtime/venv-backup-*` before recreation. Retain data in `input`, `output` and `.runtime/runs`.

### Validation and Maintenance

Windows automated-test command:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Tests use temporary synthetic data to check the complete IBC/FOI workflow, agreement with direct algorithm calls, consistency of cached and batched paths, input preservation, error JSON output, parameters and format validation. Numerical-module hashes are compared with `ALGORITHM_SOURCE.json`. Temporary test files are written to `.runtime/tests`.

Validation records are documented in [VALIDATION.md](VALIDATION.md). Changes to parameters, input formats, installation procedures or output fields should be reflected in this manual and the relevant tests.

[Windows/macOS × Python 3.11/3.13 automated checks passed](https://github.com/yytfjtyphoon/Fnir-Analysis/actions/runs/46836048788), covering initial installation, dependency reuse with package-index access disabled, algorithm regressions, and local web-service startup and shutdown through the launchers. Remote macOS tests used Apple Silicon. The scope of Intel Mac and Finder desktop validation is specified in [VALIDATION.md](VALIDATION.md).

Add new interface text to all six language dictionaries in `web/locales.json`, and reference it using `t(key, parameters)` or HTML `data-i18n` attributes. Dictionaries must use matching keys and `{parameter}` placeholders. `tests/test_i18n.py` checks dictionary consistency, interface references and preference persistence. JavaScript syntax can be checked with `node --check web/app.js`, `node --check web/i18n.js` and `node --check web/results.js`. Node.js is used only for development validation and is not a user runtime dependency.

On 2026-12-02, the complete web workflow was validated using real example recordings: two Groups of four files, 33 channels and six participant pairs per Group. The run produced 13,068 IBC curves and performed 500 FOI sampling repetitions, with statuses marked `finished`. Measured duration on the test computer was approximately 31 minutes 14 seconds, and peak process working set was approximately 8.55 GiB. These measurements apply only to that input and test device and should not be used directly to predict performance on another device. The optimization retains the original algorithm and the complete selected input scope; exact numerical comparisons are documented in [OPTIMIZATION.md](OPTIMIZATION.md).
