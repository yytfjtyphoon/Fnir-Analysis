# fNIRS Hyperscanning 使用说明

本程序用于读取本地 `.nirs` 或 Homer `.mat` 文件，计算跨参与者通道相干性（IBC）及感兴趣频段（FOI），并以 JSON 格式保存分析结果。程序提供本地网页界面（GUI）和命令行界面（CLI），支持文件选择、Group / Signal 配置、分析执行及结果查看。

分析代码源自 `fnir-backend` 的 hyperscanning 任务流程，可独立运行，无需原网站账号、数据库或 OSS 服务。数值算法模块位于 `fhsf/`，命令行交互及本地文件调度由 `main.py`、`pipeline.py` 实现。网页界面通过 Python 标准库提供本地服务，仅监听 `127.0.0.1`，不加载外部网页资源。

## 系统要求

| 项目 | Windows | macOS |
|---|---|---|
| 操作系统 | Windows 10/11 | macOS 12 或更新版本 |
| 处理器架构 | 64 位 Intel/AMD | Apple Silicon 或 Intel |
| Python | 标准 64 位 Python 3.10–3.13；缺少兼容版本时自动安装 | 标准 64 位 Python 3.10–3.13；缺少兼容版本时需先手动安装 |
| 默认启动入口 | `Run-FNIRS.bat` | `Run-FNIRS.command` |
| 网络条件 | 首次安装或修复依赖时需要联网；环境就绪后支持离线分析 | 首次安装或修复依赖时需要联网；环境就绪后支持离线分析 |

项目须完整解压至可写目录。运行环境不依赖 MATLAB、Node.js、LaTeX、Git、Homebrew 或编译器。Python 3.14 及更新版本、实验性 free-threaded 构建，以及 Windows ARM64 自动安装暂不在支持范围内。

## Windows 安装与启动

1. [下载 master 分支 ZIP 压缩包](https://github.com/yytfjtyphoon/Fnir-Analysis/archive/refs/heads/master.zip)，将**完整项目**解压至可写目录，例如 `C:\Fnir-Analysis`。启动脚本须与其余项目文件保存在同一目录结构中，不支持在压缩包内直接运行。
2. 接通网络后，双击 **`Run-FNIRS.bat`**，并保持启动窗口开启。
3. 启动器检查可用的 Python 版本。未检测到兼容版本时，自动从 python.org 下载 **Python 3.13.17 x64**，校验 SHA-256 及 Python Software Foundation 数字签名，然后安装至当前用户目录。通常无需管理员权限或手动配置 PATH。
4. 启动器检查项目 `.venv` 中的依赖包，安装缺失或版本不符的依赖，并修复无法导入的依赖。检查通过后，程序自动打开本地网页。首次安装耗时取决于网络及设备性能。

后续启动仍使用 `Run-FNIRS.bat`。依赖版本及导入检查均通过时，启动器跳过下载与安装，直接启动程序。

若机构策略禁止自动安装 Python，应由管理员安装标准 **64 位 Python 3.10–3.13**，再运行启动器。[Python 官方下载页](https://www.python.org/downloads/release/python-31317/)提供兼容安装包及校验值。

## macOS 安装与启动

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

### macOS 命令行启动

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

## 依赖检查与环境管理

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

## 网页操作流程

以下操作适用于 Windows 与 macOS。

1. 若浏览器未自动打开，将启动窗口中的 `http://127.0.0.1:端口/` 地址复制至浏览器地址栏。
2. 在 Group 中点击 **选择多份文件**，或逐行选择文件。每组须包含至少两份同步记录；添加其他组时，点击 **新增 Group**。
3. 点击 **下一步**，填写任务名称，选择配对、年龄、HbO/HbR/HbT、通道和是否执行 FOI；核对文件表及预计用时后点击 **开始分析**。
4. 运行时查看已用时间、预计剩余时间及进度。完成后点击 **查看结果图**；也可在 **运行记录** 中打开历史结果、下载完整 JSON。
5. 分析结束后点击页面右上角 **退出程序**，再关闭浏览器及启动窗口。

分析期间须保持启动窗口开启。关闭网页不会停止后台任务，重新访问原地址可查看运行状态。未提交的分组草稿在页面刷新后不予保留。强行关闭启动窗口可能导致分析中断，已保存检查点的状态可能仍为 `running`。

Windows 文本交互入口为 **`Run-Console.bat`**，macOS 为 **`Run-Console.command`**。两个入口均在启动前检查并安装依赖。输入 `q` 退出交互，按 Ctrl+C 中断计算。各运行模式均保留源文件，每次分析单独保存结果。

## 界面语言设置

页面右上角的语言菜单支持 **简体中文、繁體中文、English、日本語、ไทย、한국어**。选择后立即更新表单、校验提示、设备估时、运行状态、历史记录、结果图表及删除确认，无需刷新网页，也不会重新上传文件或重新运行分析。

切换语言时，程序保留已选文件、Group / Signal 顺序、任务名称、分析参数、人员配对及结果图的通道选择。语言偏好保存在 `.runtime/preferences.json`，页面刷新、程序重启或服务端口变更后仍然有效。首次启动默认使用简体中文。

文件名、自定义名称、Group / Signal 编号及结果 JSON 字段不随语言设置变更。常见操作错误提供对应语言的提示；底层库及系统诊断保留原文，以供故障排查。无法识别的诊断附于当前语言的错误说明之后。语言设置仅适用于网页界面，不改变命令行交互语言。全部界面翻译随项目提供，支持离线使用，无需额外安装依赖。

## 运行监控与结果管理

### 运行时间估算

进入参数页后，程序读取本机 CPU 型号、逻辑核心数及当前可用内存，并检查输入文件的采样点数、采样率、通道数及所选配对。随后通过合成信号基准测试测量本机小波计算性能。该测试仅用于性能校准，不生成分析结果图表或结果 JSON。

预计用时以**范围**形式显示。性能测试通常需要数秒至半分钟，低性能设备可能需要更长时间。同一设备及计算规模的校准缓存保留 15 分钟；点击 **检测设备并估算** 可重新执行测量。修改参数后自动更新估算结果，迁移至其他设备后重新校准。当前算法使用 CPU 计算，不使用 GPU。

分析期间，Windows 优化路径根据已完成曲线数更新预计剩余时间；macOS 参考路径在单组计算期间可能不更新进度。进入 FOI 计算后，界面显示相应统计阶段。电源模式、后台任务、内存压力及文件结构均可能影响实际耗时，估算范围仅供参考。超出估算范围时，程序继续显示运行状态，完成状态以实际计算结果为准。同一设备上后续执行相近规模的任务时，估算会参考已完成运行的实际耗时；不含设备信息的旧版结果不参与校正。

### 结果预览

- **FOI 概览**：三个预设频段的范围、显著频率点比例及最小校正 p 值。
- **显著频段图**：使用对数频率坐标，与原 fNIRS 项目的结果展示一致。
- **逐频率统计曲线及表格**：显示校正 p 值及检测频段。图表中 `−log10(p)` 的显示上限为 300，原始数值完整保存在 JSON 中。
- **IBC 曲线**：按 Group、人员配对及两侧通道选择对应分析结果。曲线直接读取结果数据，不进行重采样、重新计算或模拟替换。
- **文件对应关系**：保留 Group → Signal → 文件名、参数与长短通道。

仅执行 IBC 的任务支持曲线预览；分析失败时，可查看错误信息及已保存的部分结果。图表通过本地 SVG 渲染，不依赖外部 CDN、Node.js 或联网服务。结果 JSON 由本地服务读取，网页仅接收统计摘要及当前所选曲线；下载文件保留完整原始 JSON。

### 运行记录保留与删除

**运行记录** 默认长期保留，重启网页或程序后仍可查看。旧版及 CLI 在 `output` 中保存的结果会自动加入列表。运行中的任务不能删除。

点击运行记录对应的 **删除** 按钮后，界面显示删除范围并请求确认。确认后，该次结果 JSON、运行记录及新版本管理的任务配置移至 **Windows 回收站 / macOS 废纸篓**。**原始文件和 `input/.gui` 导入副本予以保留**，其他任务不受影响。macOS 通过 Finder 执行移动，首次操作可能需要授予终端控制 Finder 的权限。权限被拒绝时，程序显示错误并保留尚未移动的文件，不执行永久删除。如需恢复，应将文件还原至原位置后刷新列表；永久清理由用户通过操作系统完成。

历史索引、日志及估时信息保存在 `.runtime/runs/`，该目录属于持久化运行数据。备份或迁移完整历史时，应同时保留 `output/` 与 `.runtime/runs/`；如需使用原配置重新分析，还须保留 `input/`。上述本地数据均由 Git 忽略规则排除。

## Group 与 Signal 配置

- **Group**：一组同步采集的记录，例如 `CH004`、`CH005`。名称可编辑，须非空且互不重复。Group 仅用于组织和汇总记录，不代表系统会进行组间差异检验。
- **Signal**：组内的一份输入文件，按顺序编号为 `Input_1`、`Input_2` 等。Signal 表示文件身份；HbO/HbR/HbT 则由参数页的 **Chromophore / 血红蛋白类型** 单独设置。
- 批量选择文件后，界面显示各文件对应的 Input 编号。可通过 **↑ / ↓** 调整顺序，或逐行更换文件、添加及移除 Signal。编号根据行顺序自动更新，无需手动输入。
- 各组相同 Input 编号应代表相同角色或位置。例如，定义 `Input_1=母亲`、`Input_2=婴儿` 时，各组均应保持该对应关系。
- 配对在**同组内部**执行。勾选 `Input_1 ↔ Input_2` 时会应用于每个组；不同组人数不同时，仅显示所有组共同存在的编号。选择“所有配对”则各组分别计算该组全部人员对。
- 运行前的核对表显示 **Group → Signal → 文件名**；结果字段 `groups[].signals` 保留相同对应关系。参数 `groups[].files` 的数组顺序与 Signal 顺序一致。

配置示例：

| Group | Signal | 文件 |
|---|---|---|
| CH004 | Input_1 | CH004_subj1_001.nirs |
| CH004 | Input_2 | CH004_subj2_001.nirs |
| CH005 | Input_1 | CH005_subj1_001.nirs |
| CH005 | Input_2 | CH005_subj2_001.nirs |

网页界面支持选择任意可访问位置的本地文件，无需预先调整目录结构。所选文件复制至 `input/.gui/唯一目录/原文件名`，各副本独立保存，避免同名覆盖。文件仅传输至本机 `127.0.0.1` 服务，不上传云端。单文件上限为 2 GB，同一 Group 内的文件名须唯一。移除 Signal 仅解除当前分组关系，已导入副本仍保存在 `input/.gui`；如需清理，应在全部分析结束后手动删除。

如输入文件已按下节规范存放于 `input`，可点击 **导入 input 文件夹** 自动生成分组。该操作将替换当前分组草稿，不扫描隐藏目录 `.gui`。导入后可修改组名及 Input 顺序。

## 输入目录与文件规范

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

### 输入文件格式

- `.nirs` 必须是 **MATLAB v7.3 / HDF5** 格式，根字段包含 `d`（光强）、`t`（时间，秒）、`s`（刺激标记）和 `SD`。
- `SD` 至少包含 `MeasList` 和 `Lambda`。当前流程要求两个波长。
- 已预处理 `.mat` 支持 `Homer` 组或根结构，包含上述字段及 `conc`。`conc` 的 MATLAB 维度为 `时间 × 血红蛋白成分 × 通道`。
- 不支持非 HDF5 格式的旧版 MAT 文件或 SNIRF 文件。修改扩展名不构成文件格式转换。
- 同组文件应事先完成时间同步，采样率和通道布局一致。程序检查采样间隔、采样率、通道范围等；**不自动根据触发器对齐，也不自动重采样**。
- 同组参与者的记录长度不同时，每个人员对按较短记录长度计算，并在输出中记录警告。跨组 FOI 统计要求探头布局一致，并建议采用一致的采样率及记录时长。若各组生成的频率数组长度不同，程序保留 IBC 结果并提示 FOI 无法合并。

## 命令行参数说明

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

## JSON 输出说明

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

## 算法流程与适用范围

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

## 命令行与重复运行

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

## 项目结构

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

## 常见故障与处理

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

## 验证与维护

Windows 自动化测试命令：

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

测试使用临时生成的合成数据，检查完整 IBC/FOI 流程、与直接算法调用的一致性、缓存/批量路径的一致性、输入文件保留、错误 JSON、参数和格式检查。数值模块哈希也会与 `ALGORITHM_SOURCE.json` 比对。测试临时文件写入 `.runtime/tests`。

验证记录详见 [VALIDATION.md](VALIDATION.md)。参数、输入格式、安装方式或输出字段发生变更时，应同步更新本说明及相关测试。

[Windows/macOS × Python 3.11/3.13 自动检查已通过](https://github.com/yytfjtyphoon/Fnir-Analysis/actions/runs/46836048788)，覆盖首次安装、禁止访问包索引时复用依赖、算法回归，以及通过启动器启动和退出本地网页服务。macOS 远端测试采用 Apple Silicon；Intel Mac 与 Finder 桌面操作的验证范围详见 [VALIDATION.md](VALIDATION.md)。

新增界面文案应同步添加至 `web/locales.json` 的六种语言字典，并使用 `t(key, parameters)` 或 HTML 的 `data-i18n` 引用。六份字典须保持相同键名及 `{parameter}` 占位符；`tests/test_i18n.py` 检查字典一致性、界面引用及偏好保存。JavaScript 语法可通过 `node --check web/app.js`、`node --check web/i18n.js`、`node --check web/results.js` 检查。Node.js 仅用于开发验证，不属于用户运行依赖。

2026-12-02 已完成真实示例的完整网页流程验证：2 组 × 4 份文件、33 通道、每组 6 个人员配对，共生成 13,068 条 IBC 曲线，并执行 500 次 FOI 抽样，状态均为 `finished`。本机实测耗时约 31 分 14 秒，进程峰值工作集约 8.55 GiB。上述数据仅代表该次输入及测试设备，不能直接用于推定其他设备的性能。优化保留原算法及全部所选输入范围，精确一致性对照详见 [OPTIMIZATION.md](OPTIMIZATION.md)。

## English Operating Instructions

### Installation and Startup

Download the [master branch ZIP archive](https://github.com/yytfjtyphoon/Fnir-Analysis/archive/refs/heads/master.zip)
and extract the complete project to a writable directory.

**Windows 10/11 x64:** Double-click `Run-FNIRS.bat`. The launcher detects a
compatible Python installation. If none is available, it downloads the official
Python 3.13.17 x64 installer, verifies its checksum and digital signature, and
installs Python for the current user. It then prepares the project-specific
`.venv` and opens the local web interface. Manual PATH configuration is not required.

**macOS 12 or later, Apple Silicon or Intel:** A standard 64-bit Python 3.10–3.13
installation is required. If necessary, install Python using the
[official Python 3.13.17 universal2 installer](https://www.python.org/downloads/release/python-31317/),
which supports both architectures. After installation, execute
`/Applications/Python 3.13/Install Certificates.command`, then double-click
`Run-FNIRS.command`. If the script cannot be launched from Finder, execute the
following commands in Terminal, substituting the actual project directory:

```bash
cd "$HOME/Documents/Fnir-Analysis"
bash Run-FNIRS.command
```

Both launchers verify dependency versions and imports. Packages that satisfy
these checks are retained; missing or incompatible packages are installed, and
packages that fail to import are repaired. Dependencies are isolated in `.venv`.
Neither `sudo pip` nor Node.js, MATLAB, LaTeX, Homebrew or a compiler is required.
Initial installation and dependency repair require Internet access; a configured
environment supports offline analysis. Unusable virtual environments are backed
up before recreation, preserving input data and analysis results. Python 3.14 or
later, experimental free-threaded builds and automatic installation on Windows
ARM64 are not supported.

On macOS, `python3.13 -B bootstrap.py` prepares dependencies and opens the web
interface; `python3.13 -B bootstrap.py --console` starts console interaction;
`python3.13 -B bootstrap.py --setup-only` prepares dependencies without starting
the application. Substitute the Python command if a different supported version
is installed.

macOS uses the original uncached, single-threaded reference calculation to
preserve numerical agreement with the reference implementation. Execution may
take longer than the optimized Windows path. Time estimates are calibrated using
the same reference path; progress may remain unchanged during a group calculation.

### Web Interface Operation

1. Select **English** from the language menu at the top right. The interface also supports Simplified Chinese, Traditional Chinese, Japanese, Thai and Korean. The language preference is saved locally and retained across restarts. Selected files, parameters and chart selections are preserved when changing languages.
2. Create and name the required Groups. Select at least two synchronized `.nirs` or preprocessed Homer `.mat` files per group. Files must use MATLAB v7.3/HDF5 format. Each row represents one Signal (`Input_1`, `Input_2`, etc.); adjust the row order to maintain consistent participant roles across groups.
3. Configure connections, age, chromophore, channels and optional FOI analysis. Review the Group/Signal/file mapping and estimated duration, then start the analysis.
4. Keep the launcher window open throughout the analysis. On completion, review the result charts or download the complete JSON file. Results are saved as separate files in `output/`, including Signal-to-filename mappings.
5. After the analysis has finished, select the exit control at the top right to stop the application, then close the browser and launcher windows.

File names, custom labels, result JSON fields and technical logs retain their
original content. All interface translations are bundled for offline use.
Selected files are copied to local `input/.gui/` directories and are not uploaded
to a cloud service.

### Runtime Estimates and Results

The settings page estimates a duration range using a brief CPU benchmark and the
selected data size. Estimates are indicative and may vary with device load and
memory availability. Results include FOI summaries, significant frequency bands
and selectable IBC curves, rendered locally without external services.

Run history is retained across application restarts. Deletion requires
confirmation and moves the selected run's result, catalogue entry and managed
configuration to the Windows Recycle Bin or macOS Trash. Source files and
imported copies are retained. macOS may require permission for Terminal to
control Finder. Backups of run history must include both `.runtime/runs/` and
`output/`.

### Console Operation and Analysis Scope

Use `Run-Console.bat` on Windows or `Run-Console.command` on macOS. Both launchers
check and prepare dependencies before starting console interaction. Input files
are read from `input/` or its immediate group subdirectories. Press Enter to
accept a default value, or enter `q` to exit.

For repeated analysis with fixed parameters, create `config.local.json` using
`examples/config.json` as a template. Input paths are relative to `input/`.
Execute `.venv/bin/python3 -B main.py --config config.local.json` on macOS or
`.\.venv\Scripts\python.exe -B main.py --config config.local.json` on Windows.

FOI requires source-matched short and long channels. Short-channel classification
follows the source project's detector-ID-above-15 convention. The pipeline does
not align triggers, resample inputs, segment conditions, perform group-difference
testing or apply SCI-based channel exclusion. The algorithm scope and limitations
are specified in the corresponding section of this manual.
