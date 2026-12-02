# fNIRS Hyperscanning · 本地 GUI / CLI

从本地 `.nirs` / Homer `.mat` 文件计算跨参与者通道相干性（IBC）和感兴趣频段（FOI），把结果保存为 JSON。Windows 双击 `Run-FNIRS.bat`；macOS 使用 `Run-FNIRS.command`。启动器检查并准备依赖，然后在本地网页选择文件、设置 Group / Signal 并开始分析。

分析代码来自 `fnir-backend` 的 hyperscanning 任务流程。项目可独立运行，不需要原网站、账号、数据库或 OSS 服务。数值算法放在 `fhsf/`，命令行及本地文件调度放在 `main.py`、`pipeline.py`。GUI 使用 Python 标准库启动仅监听 `127.0.0.1` 的本地服务，网页不加载外部资源。

## 安装与启动：Windows

适用 Windows 10/11、64 位 Intel/AMD 电脑。

1. [下载 master 分支 ZIP](https://github.com/yytfjtyphoon/Fnir-Analysis/archive/refs/heads/master.zip)，**解压整个项目**，例如放在 `C:\Fnir-Analysis`。不要在压缩包内直接运行，也不要只复制 BAT。
2. 联网后双击 **`Run-FNIRS.bat`**，保持启动窗口开启。
3. 脚本先查找可用 Python；没有兼容版本时，自动从 python.org 下载 **Python 3.13.17 x64**，校验 SHA-256 与 Python Software Foundation 数字签名，再安装到当前用户目录。通常不需要管理员权限，不要求手动配置 PATH。
4. 自动检查项目 `.venv` 中的依赖，缺失或版本不符时安装，无法加载时修复；准备好后自动打开网页。首次下载需要几分钟。

下次仍双击同一个 BAT。依赖齐全时只检查，不重复下载或安装；分析可离线运行。不安装 MATLAB、Node.js、LaTeX、Git 或编译器。Windows ARM64 暂不属于自动安装的支持范围。

若单位策略禁止自动安装 Python，请管理员安装普通 **64 位 Python 3.10–3.13**，再运行 BAT。[官方兼容版本下载页](https://www.python.org/downloads/release/python-31317/)提供安装包及校验值。不要安装实验性的 free-threaded 版本来运行此项目。

## 安装与启动：macOS

适用 macOS 12 或更新版本，支持 Apple Silicon（M 系列）和 Intel。Mac 也有启动脚本；首次安装 Python 由用户通过官方安装器完成，后续 Python 包的检查、补装和网页启动自动进行。

1. 下载上面的项目 ZIP，解压到可写目录，例如 `~/Documents/Fnir-Analysis`。
2. 若已有普通 **64 位 Python 3.10–3.13**，跳过此步。否则从 [Python 3.13.17 官方页面](https://www.python.org/downloads/release/python-31317/)下载 **macOS installer / universal2**，打开 `.pkg` 按提示安装；系统可能要求管理员密码。完成后运行 `/Applications/Python 3.13/Install Certificates.command`。不使用 Apple 自带的 `/usr/bin/python3`，也不要求安装 Xcode 或 Homebrew。[官方 macOS 安装说明](https://docs.python.org/3.13/using/mac.html#installation-steps)
3. 双击 **`Run-FNIRS.command`**，等待依赖准备和网页打开。

如果下载的脚本没有执行权限，在「终端」输入以下命令；请把第一行路径换成实际项目目录。这种方式同样自动检查并安装依赖：

```bash
cd "$HOME/Documents/Fnir-Analysis"
bash Run-FNIRS.command
```

若希望以后直接双击，可在该目录执行一次：

```bash
chmod +x Run-FNIRS.command Run-Console.command
```

每次启动不需要激活虚拟环境，不需要 `sudo pip`。使用 Apple Silicon 时建议使用原生 ARM64 Python；不要把 Windows 或另一台 Mac 的 `.venv` 一起复制过来。macOS 安装依赖使用预编译 wheel，不会尝试现场编译科学计算库。

Mac 分析自动使用原算法库的未缓存、单线程参考计算路径，避免不同平台优化引起的浮点末位差异；结果记录 `engine: reference`。因此 Mac 可能比 Windows 的优化路径慢。Mac 的预计用时也测量同一参考路径，仍是粗略范围；参考路径计算一组数据时，进度可能保持不变，请等待该组完成。实际用时会保留在运行记录中。

### Mac 纯命令行方式

安装 Python 后，可以直接调用同一个自动准备入口（示例使用 `python3.13`，已有其他兼容版本时替换命令名）：

```bash
cd "$HOME/Documents/Fnir-Analysis"
python3.13 -B bootstrap.py                 # 检查依赖后打开网页
python3.13 -B bootstrap.py --setup-only    # 只准备环境，适合提前联网安装
python3.13 -B bootstrap.py --console       # 检查依赖后进入文本交互
```

环境准备好后，也可直接执行：

```bash
.venv/bin/python3 -B main.py --list
.venv/bin/python3 -B main.py --config config.local.json
.venv/bin/python3 -B local_gui.py
```

`config.local.json` 须先按 `examples/config.json` 填好；命令行模式从项目 `input/` 读取文件。双击 `Run-Console.command` 也可进入同一文本交互。

## 自动依赖检查的规则

- 两种系统共用 `bootstrap.py`：每次检查 Python 版本、依赖版本和实际导入是否成功，再启动程序。
- 固定依赖为 `numpy==2.2.6`、`scipy==1.15.3`、`h5py==3.15.1`。已正确安装的包跳过，只安装缺失/版本不符的包；导入损坏的包单独重装。
- 包全部放在**本项目 `.venv`**。其他软件或系统 Python 中的包不算项目依赖，不修改它们；首次为本项目安装一次即可。
- 缺少 pip 时自动准备，需要装包且 pip 过旧时自动更新项目的 pip；下载固定的官方 wheel 并校验 SHA-256。依赖已齐全时不为更新 pip 而联网。
- `.venv` 损坏、版本不兼容或来自另一系统时，先保留到 `.runtime/venv-backup-*`，再重建；不会删除 `input`、`output` 或历史记录。下载失败可重新运行，只有验证通过才启动分析。
- 首次安装或补装依赖需要联网；环境齐全后可离线。项目目录须可写，不要放在只读介质或压缩包内。临时文件和下载缓存位于 `.runtime/`。

Windows 只准备环境的命令：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Run-FNIRS.ps1 -SetupOnly
```

Mac 对应命令是 `bash Run-FNIRS.command --setup-only`。移动到另一台电脑后应在新电脑上重新准备环境。

## 网页如何使用（两种系统相同）

1. 若浏览器未自动打开，复制启动窗口中的 `http://127.0.0.1:端口/` 地址打开。
2. 在 Group 中点击 **选择多份文件**，或逐行选择文件；每组至少两份同步记录。需要更多组时点击 **新增 Group**。
3. 点击 **下一步**，填写任务名称，选择配对、年龄、HbO/HbR/HbT、通道和是否执行 FOI；核对文件表及预计用时后点击 **开始分析**。
4. 运行时查看已用时间、预计剩余时间及进度。完成后点击 **查看结果图**；也可在 **运行记录** 中打开历史结果、下载完整 JSON。
5. 分析结束后点击页面右上角 **退出程序**，再关闭浏览器及启动窗口。

分析期间保持启动窗口开启。关闭网页不会停止后台任务，重新打开同一网址可查看状态；未提交的分组草稿不跨页面刷新保存。请不要强行关闭启动窗口，否则当前分析可能中断，已有检查点可能仍显示 `running`。

Windows 文本交互入口为 **`Run-Console.bat`**，Mac 为 **`Run-Console.command`**；这两个入口也会先检查和准备依赖。输入 `q` 退出交互，Ctrl+C 中断计算。所有模式都不会修改源文件或覆盖上一次结果。

## 界面语言

页面右上角的语言菜单支持 **简体中文、繁體中文、English、日本語、ไทย、한국어**。选择后立即更新表单、校验提示、设备估时、运行状态、历史记录、结果图表及删除确认，无需刷新网页，也不会重新上传文件或重新运行分析。

切换时保留已选文件、Group / Signal 顺序、任务名称、分析参数、勾选的人员配对及结果图的通道选择。语言偏好保存在项目 `.runtime/preferences.json`，刷新网页、重启程序或启动端口改变后仍会使用上次选择；首次使用默认简体中文。

文件名、用户填写的名称、Group / Signal 编号和结果 JSON 字段保持原样。底层库及系统的技术日志保留原文，方便排查；常见用户错误会翻译，无法识别的诊断显示在当前语言的错误说明后。此语言设置用于网页 GUI，不改变命令行交互语言。所有翻译随项目离线提供，不增加安装依赖。

## 预计用时、结果图及运行记录

### 预计用时

进入参数页后，程序读取本机 CPU 型号、逻辑核心数和当前可用内存，并检查文件中的采样点数、采样率、通道数及所选配对。随后使用短暂的合成信号计算来测量本机实际小波处理速度；它仅用于性能校准，不会生成可被误认为分析结果的图表或 JSON。

页面显示预计用时的**范围**。短测一般需要数秒至半分钟，较慢设备可能更久；相同设备和工作规模的短测缓存保留 15 分钟，点击 **检测设备并估算** 可强制重新测量。更改参数后自动更新；移动到不同电脑后重新校准。当前算法使用 CPU，不使用 GPU。

开始分析后按实际完成曲线数更新预计剩余时间；进入 FOI 时显示单独的统计阶段。电源模式、后台任务、内存压力和不同文件布局会影响耗时，估算不是完成期限。若超过估计范围，页面继续显示计算状态，不会把计时归零当作任务完成。同一设备后续相近规模的任务还会参考已完成运行的实际耗时；旧版没有设备记录的结果不用于这项校正。

### 结果预览

- **FOI 概览**：三个预设频段的范围、显著频率点比例及最小校正 p 值。
- **显著频段图**：使用对数频率坐标，与原 fNIRS 项目的结果展示一致。
- **逐频率统计曲线及表格**：显示校正 p 值及检测频段；绘图中的 `−log10(p)` 最高显示到 300，完整原值仍在 JSON 中。
- **IBC 曲线**：切换 Group、人员配对、两侧通道查看对应真实结果。曲线不做重采样、重新计算或模拟替换。
- **文件对应关系**：保留 Group → Signal → 文件名、参数与长短通道。

仅 IBC 的运行也可查看曲线；失败运行可查看错误和已保存的部分结果。图表使用本地 SVG 渲染，不依赖外部 CDN、Node.js 或联网服务。大 JSON 由本地服务读取，网页仅接收统计摘要和当前选中的曲线，下载时仍为完整原始 JSON。

### 保留与删除

**运行记录** 默认长期保留，重启网页或程序后仍可查看。旧版及 CLI 在 `output` 中保存的结果会自动加入列表。运行中的任务不能删除。

点击某行 **删除** 后会先说明范围，再由用户确认：将该次结果 JSON、运行记录以及新版本管理的任务配置移到 **Windows 回收站 / macOS 废纸篓**。**原始文件和 `input/.gui` 导入副本不会删除**，其他任务不受影响。Mac 通过 Finder 完成移动，首次可能提示允许终端控制 Finder；若拒绝则报错并保留尚未移动的文件，不会改为永久删除。需要恢复时在回收站/废纸篓还原到原位置，再刷新列表；永久清理由用户自行操作。

历史索引、日志和估时信息保存在 `.runtime/runs/`，请勿将这个目录当作可随意删除的缓存。备份或搬迁完整历史时应同时保留 `output/` 与 `.runtime/runs/`；要复跑旧配置还需保留 `input/`。这些本地数据都被 Git 忽略。

## Group 和 Signal 如何指定

- **Group**：一组同步采集的记录，例如 `CH004`、`CH005`。名称可编辑，须非空且互不重复。Group 仅用于组织和汇总记录，不代表系统会进行组间差异检验。
- **Signal**：组内一份输入文件，依次编号 `Input_1`、`Input_2`……。它不同于 HbO/HbR/HbT；后者在参数页称为 **Chromophore / 血红蛋白类型**。
- 批量选文件后，界面明确显示文件对应的 Input。使用 **↑ / ↓** 调整顺序；可以逐行更换文件、增加或移除 Signal。编号随行顺序变化，不需要手动输入编号。
- 各组相同 Input 编号应代表相同角色或位置。例如 `Input_1=母亲`、`Input_2=婴儿`，就应在每组保持这个顺序。
- 配对在**同组内部**执行。勾选 `Input_1 ↔ Input_2` 时会应用于每个组；不同组人数不同时，仅显示所有组共同存在的编号。选择“所有配对”则各组分别计算该组全部人员对。
- 运行前的核对表显示 **Group → Signal → 文件名**；结果 `groups[].signals` 保留相同对应关系。参数中的 `groups[].files` 数组顺序就是 Signal 顺序。

示例：

| Group | Signal | 文件 |
|---|---|---|
| CH004 | Input_1 | CH004_subj1_001.nirs |
| CH004 | Input_2 | CH004_subj2_001.nirs |
| CH005 | Input_1 | CH005_subj1_001.nirs |
| CH005 | Input_2 | CH005_subj2_001.nirs |

GUI 可直接选择电脑上任意位置的本地文件，无需预先整理文件夹。文件会复制到项目 `input/.gui/唯一目录/原文件名`，每份独立保存，同名文件不会覆盖。文件选择只把数据送到本机 `127.0.0.1`，不上传云端。单文件上限 2 GB；同一 Group 不接受重复文件名，以便核对。移除 Signal 仅移除当前分组关系，导入副本仍留在 `input/.gui`，需清理时可在所有分析结束后手动删除。

已经按下文整理好 `input` 的用户，可点击 **导入 input 文件夹** 填充界面（会替换当前分组草稿）；`.gui` 隐藏目录不会被自动扫描。随后仍可改名和调整 Input 顺序。

## 文件夹导入 / 命令行：input 如何摆放

单组：直接把文件放在 `input` 根目录。

```text
input/
  person_01.nirs
  person_02.nirs
```

多组：每个直接子文件夹是一组，组内每个文件是一个 Input。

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

### 文件内容要求

- `.nirs` 必须是 **MATLAB v7.3 / HDF5** 格式，根字段包含 `d`（光强）、`t`（时间，秒）、`s`（刺激标记）和 `SD`。
- `SD` 至少包含 `MeasList` 和 `Lambda`。当前流程要求两个波长。
- 已预处理 `.mat` 支持 `Homer` 组或根结构，包含上述字段及 `conc`。`conc` 的 MATLAB 维度为 `时间 × 血红蛋白成分 × 通道`。
- 旧版非 HDF5 MAT 文件、SNIRF 文件不支持，不能仅修改扩展名解决。
- 同组文件应事先完成时间同步，采样率和通道布局一致。程序检查采样间隔、采样率、通道范围等；**不自动根据触发器对齐，也不自动重采样**。
- 同组两个人长度不同时，每一对只使用较短长度，输出记录警告。为了跨组 FOI 统计，各组需使用一致的探头布局，并建议采用一致的采样率、记录时长；若生成的频率数组长度不同，程序保留 IBC 并明确提示 FOI 无法合并。

## 命令行窗口中输入什么

| 提示 | 示例 / 默认值 | 含义 |
|---|---|---|
| Groups | `all` 或 `1,2` | 选择扫描出的组 |
| Age | `7` | 年龄（岁），用于原始光强的 DPF 计算；一次运行使用同一年龄参数 |
| Chromophore | `1` | `1=HbO`、`2=HbR`、`3=HbT`；不是 Signal 文件编号 |
| Connections | `all` 或 `1-2,1-3` | 每组内要分析的参与者配对；Input 编号从 1 开始 |
| Channels | `all` 或 `1,2,5`、`1-5` | 两个人共同选用的通道集合 |
| Run FOI | `y` | 是否在 IBC 后继续长减短通道统计；`n` 只输出 IBC |
| Advanced settings | `n` | 默认不修改频段、首尾裁剪、抽样次数等参数 |

`all` 连接表示每组内所有不同人员的无重复配对。指定连接必须在每个选定组中存在。

选择三个通道会在每个人对上计算 `3 × 3 = 9` 个跨通道组合，并非只比较同编号通道。33 通道、6 个人对，理论上需计算 `33 × 33 × 6 = 6534` 条相干性曲线；记录越长、组合越多，耗时和内存越大。

进阶默认值：频率 `0.0099–2.01 Hz`、首尾各裁剪 `0` 秒、FOI 抽样 `500` 次、随机种子 `42`。最大分析频率必须低于输入采样率的一半。

**FOI 必须选到可匹配的短通道和长通道。** 本算法按 `SD.MeasList` 的探测器编号 `>15` 判为短通道，按光源编号匹配，沿用原项目的探头约定。该规则不是通用的实际距离识别。若数据没有短通道，可选择 `Run FOI = n` 完成 IBC 分析。

## 输出 JSON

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

JSON 为 UTF-8，无法计算的 NaN/Infinity 写成标准 JSON 的 `null`。所有成功计算的 IBC 记录均保留，不做网页版本的数量截断。每个 Group 完成后保存一次检查点；后续 FOI 失败时已完成的 IBC 仍可查看，但整体状态为 `failed`，不会假报成功。开始分析前的 JSON 语法或交互输入错误只在窗口提示。

`foi.ppStats` 的数组维度为 `频率 × 通道排除比例 × 抽样规模`；`foi.indexSum` 为 `抽样规模 × 通道排除比例 × 预设频段`。本入口只使用排除比例 0。预设 FOI 是频率数组的索引范围 `27–36`、`44–58`、`69–81`，不是固定 Hz 区间，应读取输出中的实际频率。

## 算法流程及边界

```text
读取本地文件 → 去阶跃 → 光密度 → DPF / HbO、HbR、HbT
             → 所选人员及通道对的 Morlet 小波平方相干性 → 时间平均 IBC
             → 长通道 IBC − 匹配短通道 IBC
             → 逐频率右尾单样本 t 检验 → Bonferroni 校正
             → 随机抽样稳定性 → JSON
```

以下沿用源项目的实现，使用前应了解其含义：

- 原始数据预处理使用近似消光系数表和去阶跃流程，没有调用小波运动伪迹校正。不是完整的 Homer/MATLAB 严格等价实现。
- 每个文件视为一个 condition，不按 `s` 触发器分段。不同 Group 的记录在 FOI 阶段汇总，没有做 Group A 与 Group B 的组间差异检验。
- FOI 汇总通道对比列进行 t 检验，没有先按参与者对求均值；多个通道对比不能自动理解成独立被试。
- 抽样稳定性是反复抽取人员对再检验，不是通过打乱条件标签建立零分布。没有实现 SCI 驱动的通道比例剔除。
- IBC 是 0–1 范围的小波平方相干性，不是模型预测、诊断分数或最终临床结论。

本地封装增加了输入检查、严格 JSON、完整记录保存和可重复随机种子；`fhsf/` 原数值模块保持来源版本不变。默认使用 `compact_ibc.py` 调度同一套小波及平滑内核：复用单信号准备结果、复制必要数组以释放 FFT 补零空间，并保留输出频率所需的完整尺度平滑边界。**不减少文件、通道、采样点或输出频率，不改用低精度浮点数。**

Group 顺序处理，通道对最多 6 路并行；信号缓存按实际数组字节数淘汰，容量为启动时空闲内存的 25%，最高 8 GB，另为计算临时数组预留空间。这是缓存容量上限，不是进程内存硬限制。网页日志每约 5 秒显示已完成通道对数量、百分比和缓存大小；`groups[].execution` 记录执行引擎与调度选项。优化依据及等价性验证见 [OPTIMIZATION.md](OPTIMIZATION.md)。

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

需要固定参数复跑时，编辑 `examples/config.json`，把占位文件名改为自己的路径，再运行：

```powershell
.\.venv\Scripts\python.exe -B main.py --config examples/config.json
```

配置中的文件路径始终相对于项目 `input/`，而非配置文件目录。示例只是参数模板，仓库不包含真实记录。可从结果 JSON 复制 `parameters` 对象作为下一次配置。自己的配置建议另存为 `config.local.json`（已被 Git 忽略），避免把真实文件名写回示例。

## 项目结构

```text
Run-FNIRS.bat / Run-FNIRS.ps1  Windows GUI 启动、虚拟环境及依赖准备
Run-Console.bat                保留原有命令行交互入口
Run-FNIRS.command             macOS GUI 启动及 Python 查找
Run-Console.command           macOS 文本交互入口
bootstrap.py                  两系统共用：检查、补装、修复依赖及启动
local_gui.py / web/index.html 本地服务、网页结构及后台分析调度
web/app.js                   文件选择、参数设置及分析操作
web/i18n.js / locales.json    六语言字典、界面切换及偏好保存
web/results.js / results.css  估时、运行记录、FOI 图表和可切换 IBC 曲线
runtime_estimate.py            设备短测、工作规模估算和本机历史校正
run_store.py                   持久化记录、结果读取及系统回收站/废纸篓操作
main.py                       命令行交互与参数读取
pipeline.py                   本地分组、输入验证、IBC/FOI 调用及 JSON 输出
execution.py                  按可用内存选择原算法的缓存与并行选项
compact_ibc.py                 默认的紧凑缓存、精确尺度边界与通道对调度
fhsf/                         原数值算法模块
input/                        用户放入数据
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

`input`、`output` 的内容、日志、虚拟环境、`.env` 和 `*.local.json` 均被 Git 忽略，仅保留两个数据目录的 `.gitkeep`。请把数据和结果放在这两个目录，避免放到其他未被忽略的位置。

## 常见问题

- **Windows 找不到 Python**：BAT 会自动安装兼容版本；若被单位策略拦截，请管理员安装 64 位 Python 3.10–3.13 后重试。
- **Mac 找不到 Python**：按上面的 Mac 教程安装普通 universal2 Python，再打开 `.command`；系统自带 Python 和 3.14/3.15 不用于本项目。
- **Mac 脚本无法双击**：在终端进入项目目录后运行 `bash Run-FNIRS.command`，或按上文赋予执行权限。
- **Mac 下载报证书错误**：运行官方安装器附带的 `Install Certificates.command`；不要关闭 SSL 校验。单位网络需要代理时使用单位提供的配置。
- **GUI 网页未打开**：将启动窗口显示的 `http://127.0.0.1:端口/` 复制到浏览器，端口由程序自动选择；不需公网或防火墙放行。
- **刷新后看不到草稿**：未运行的分组只保存在当前页面，请重新选择。已提交分析的运行状态仍可查看。
- **首次依赖下载失败**：检查网络/代理，再运行启动器；已下载依赖会使用缓存，不会在缺少依赖时继续分析。
- **没有输入文件**：确认扩展名、目录层级，每组至少两份记录；先运行 `--list` 查看。
- **HDF5 / file signature 错误**：文件不是支持的 MATLAB v7.3/HDF5 格式，需先在数据制作端导出正确格式。
- **FOI 无法匹配**：检查探头编号、短长通道及所选通道；仅需相干性时选择 IBC-only。
- **计算耗时较长**：相干性计算按人员对和通道对展开，默认引擎会定期显示数量和百分比。信号准备期间进度可能短暂停留；全通道长记录的计算量仍较大。
- **移动目录后环境损坏**：重新运行启动器；不可用的 `.venv` 会保留到 `.runtime/venv-backup-*` 并重新建立。不要删除 `input`、`output` 或 `.runtime/runs`。

## 验证及维护

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

测试使用临时生成的合成数据，检查完整 IBC/FOI 流程、与直接算法调用的一致性、缓存/批量路径的一致性、输入文件保留、错误 JSON、参数和格式检查。数值模块哈希也会与 `ALGORITHM_SOURCE.json` 比对。测试临时文件写入 `.runtime/tests`。

实际验证记录保存在 `VALIDATION.md`。修改参数、输入格式、安装方式或输出字段时，请同步修改本 README 和相关测试。

[Windows/macOS × Python 3.11/3.13 自动检查已通过](https://github.com/yytfjtyphoon/Fnir-Analysis/actions/runs/46836048788)，包含首次安装、禁止访问包索引时复用依赖、算法回归及启动器打开/退出本地网页服务。Mac 远端使用 Apple Silicon；Intel Mac 与 Finder 桌面操作的验证范围见 [VALIDATION.md](VALIDATION.md)。

界面新增文案请统一添加至 `web/locales.json` 的六种语言，并使用 `t(key, parameters)` 或 HTML 的 `data-i18n` 引用。六份字典须保持相同键名及 `{parameter}` 占位符；`tests/test_i18n.py` 检查一致性、界面引用及偏好保存。维护 JavaScript 时还可运行 `node --check web/app.js`、`node --check web/i18n.js`、`node --check web/results.js`；Node 仅用于开发检查，不是用户运行依赖。

2026-12-02 已通过真实示例的完整网页流程：2 组 × 4 份文件、33 通道、每组 6 个人员配对，共 13,068 条 IBC 曲线及 500 次 FOI 抽样，状态均为 `finished`。本机实测约 31 分 14 秒，进程峰值工作集约 8.55 GiB；这是此次数据和机器的记录，不是其他电脑的性能承诺。优化保留原算法和全部输入范围，精确一致性对照见 [OPTIMIZATION.md](OPTIMIZATION.md)。

## English quick start

Download and extract the **master** branch ZIP as a whole folder.

**Windows 10/11 x64:** double-click `Run-FNIRS.bat`. It uses an existing compatible
Python, or downloads the official Python 3.13.17 x64 installer, verifies its
checksum and signature, and installs it for the current user. It then prepares
the project's `.venv` and opens the local web GUI. No manual PATH setup is needed.

**macOS 12+ (Apple Silicon or Intel):** install standard 64-bit Python 3.10–3.13
once if needed. The [official Python 3.13.17 universal2 installer](https://www.python.org/downloads/release/python-31317/)
supports both architectures. Complete `Install Certificates.command` in
`/Applications/Python 3.13/`, then double-click `Run-FNIRS.command`. If Finder
cannot execute it, run the following in Terminal (replace the folder path):

```bash
cd "$HOME/Documents/Fnir-Analysis"
bash Run-FNIRS.command
```

Both launchers check pinned versions and actual imports, skip ready packages,
install only missing/mismatched packages, and repair broken packages. Dependencies
are private to `.venv`; no `sudo pip`, Node.js, MATLAB, LaTeX, Homebrew or compiler
is needed. First setup/repair needs Internet; ready environments work offline.
Unusable environments are backed up before rebuilding, preserving input/results.
Python 3.14+ and experimental free-threaded builds are not supported by these pins.

For Terminal use on Mac: `python3.13 -B bootstrap.py` opens the GUI,
`python3.13 -B bootstrap.py --console` opens text interaction, and
`python3.13 -B bootstrap.py --setup-only` only prepares dependencies.

Mac uses the original uncached, single-threaded reference calculation to preserve
exact numerical agreement on that platform. It may run slower than the optimized
Windows path. Its time estimate benchmarks the same reference path; progress may
remain unchanged while a group is being calculated.

Choose **English** from the language menu at the top right. The GUI also supports
Simplified Chinese, Traditional Chinese, Japanese, Thai and Korean. Switching
language preserves selected files, settings and chart selections. Your choice
is saved locally across restarts, including changes to the local server port.
File names, user-entered names, result JSON fields and technical logs retain
their original content. Translations are bundled for offline use.

Create and rename Groups in the GUI. Select at least two synchronized `.nirs`
or preprocessed Homer `.mat` files per group. Each row is a Signal (`Input_1`,
`Input_2`, etc.); use the arrows to adjust ordering and keep roles consistent
across groups. Files are copied into local `input/.gui/`, never sent to a cloud
server. Supported files must use MATLAB v7.3/HDF5 format. Select connections,
age, chromophore, channels and optional FOI, review the Group/Signal/file table,
then start. Results go to unique JSON files in `output/`, including explicit
Signal-to-filename mappings. Keep the launcher open until analysis completes.

The settings page estimates a time range using a short CPU benchmark and the
selected data size; remaining time updates during computation. Results include
FOI summaries, significant frequency bands and selectable IBC curves, rendered
entirely offline. Run history survives restarts. Delete moves only that run's
result, catalogue entry and managed configuration to the Windows Recycle Bin or macOS Trash;
source files and imported copies are retained. Keep `.runtime/runs/` with
`output/` when backing up local history.

For console interaction, use `Run-Console.bat` on Windows or `Run-Console.command`
on macOS; this mode discovers files in
`input/` or its immediate group subfolders. Press Enter for defaults or q to quit.

For reproducible runs, edit `examples/config.json` and run
`python main.py --config examples/config.json` in the prepared environment.
FOI requires source-matched short and long channels. Short channels follow the
source project's detector-ID-above-15 convention. The pipeline does not align
triggers, resample inputs, split conditions, perform group-difference testing,
or apply SCI-based channel exclusion. See the algorithm boundaries above.
