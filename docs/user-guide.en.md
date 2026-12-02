<a id="top"></a>

# fNIRS Hyperscanning User Guide

[中文](user-guide.zh-CN.md) | **English** · [Project overview](../README.en.md)

**Developer: HUANG Zepeng** · [zepenghuang@cuhk.edu.hk](mailto:zepenghuang@cuhk.edu.hk)

[Publication and citation](../README.en.md#citation): Zhou, X., Ng, F.F.Y. & Wong, P.C.M. (2026), *Scientific Reports*, 16, 19400. [DOI: 10.1038/s41598-026-50540-z](https://doi.org/10.1038/s41598-026-50540-z).

## Contents

- [System Requirements](#requirements)
- [Windows Installation and Startup](#windows)
- [macOS Installation and Startup](#macos)
- [Dependency Checks and Environment Management](#dependencies)
- [Web Interface Workflow](#workflow)
- [Interface Language Settings](#languages)
- [Run Monitoring and Result Management](#results)
- [Group and Signal Configuration](#groups)
- [Input Directory and File Specifications](#input)
- [Command-Line Parameters](#parameters)
- [JSON Output](#output)
- [Algorithm Workflow and Scope](#algorithm)
- [Command-Line Execution and Repeated Runs](#cli)
- [Project Structure](#structure)
- [Troubleshooting](#troubleshooting)
- [Validation and Maintenance](#validation)

This application reads local `.nirs` or Homer `.mat` files, computes inter-participant channel coherence (IBC) and frequencies of interest (FOI), and saves analysis results in JSON format. It provides a local web interface (GUI) and a command-line interface (CLI) for file selection, Group / Signal configuration, analysis execution and result review.

The analysis code is derived from the hyperscanning workflow in `fnir-backend`. The application operates independently and does not require an account on the original website, a database or an OSS service. Numerical algorithms are located in `fhsf/`; command-line interaction and local file orchestration are implemented in `main.py` and `pipeline.py`. The web interface uses a Python standard-library server that listens only on `127.0.0.1` and does not load external web resources.

![Local analysis results showing the FOI overview, significant bands and summary statistics](images/results-en.jpg)

**Result interface.** All screenshots in this manual were captured from the application running locally on Windows. Result charts display a completed analysis of real CH004 and CH005 example recordings: two Groups of four files, producing 13,068 IBC curves. Values apply to that input and parameter configuration and are not expected outcomes for other datasets. Workflow screenshots below illustrate a single-Group configuration. The example recordings and complete result JSON are not distributed with the repository.

<a id="requirements"></a>

## System Requirements

| Item | Windows | macOS |
|---|---|---|
| Operating system | Windows 10/11 | macOS 12 or later |
| Processor architecture | 64-bit Intel/AMD | Apple Silicon or Intel |
| Python | Standard 64-bit Python 3.10–3.13; installed automatically if no compatible version is available | Standard 64-bit Python 3.10–3.13; manual installation required if no compatible version is available |
| Default launcher | `Run-FNIRS.bat` | `Run-FNIRS.command` |
| Network access | Required for initial installation or dependency repair; configured environments support offline analysis | Required for initial installation or dependency repair; configured environments support offline analysis |

Extract the complete project to a writable directory. The runtime does not require MATLAB, Node.js, LaTeX, Git, Homebrew or a compiler. Python 3.14 and later, experimental free-threaded builds and automatic installation on Windows ARM64 are not currently supported.

<a id="windows"></a>

## Windows Installation and Startup

1. [Download the master branch ZIP archive](https://github.com/yytfjtyphoon/Fnir-Analysis/archive/refs/heads/master.zip) and extract the **complete project** to a writable directory, such as `C:\Fnir-Analysis`. Retain the project directory structure, including all files required by the launcher. Running directly from the archive is not supported.
2. Connect to the Internet, double-click **`Run-FNIRS.bat`**, and keep the launcher window open.
3. The launcher checks for a compatible Python installation. If none is available, it downloads **Python 3.13.17 x64** from python.org, verifies the SHA-256 checksum and Python Software Foundation digital signature, and installs Python for the current user. Administrator privileges and manual PATH configuration are generally not required.
4. The launcher checks dependencies in the project `.venv`, installs missing or incompatible packages, and repairs packages that cannot be imported. Once the checks pass, the local web interface opens automatically. Initial installation time depends on network and device performance.

Use `Run-FNIRS.bat` for subsequent launches. If dependency versions and imports pass verification, the launcher skips downloading and installation and starts the application directly.

If institutional policy prevents automatic Python installation, an administrator should install standard **64-bit Python 3.10–3.13** before the launcher is run again. Compatible installers and checksums are available on the [official Python download page](https://www.python.org/downloads/release/python-31317/).

<a id="macos"></a>

## macOS Installation and Startup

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

### macOS Command-Line Startup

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

<a id="dependencies"></a>

## Dependency Checks and Environment Management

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

<a id="workflow"></a>

## Web Interface Workflow

The following procedure applies to both Windows and macOS. English button labels are used below; select **English** from the language menu at the top right if required.

1. If the browser does not open automatically, copy the `http://127.0.0.1:port/` address displayed in the launcher window into the browser address bar.
2. Within a Group, click **Select files** to select multiple files, or select files individually by row. Each Group must contain at least two synchronized recordings. Click **Add Group** to create additional groups.
3. Click **Next: select pairs**, enter a task name, and configure participant pairs, age, HbO/HbR/HbT, channels and FOI analysis. Review the file mapping and estimated duration, then click **Start analysis**.
4. Monitor elapsed time, estimated remaining time and progress. On completion, click **View result charts**. Previous results and complete JSON downloads are also available through **Run history**.
5. After analysis has finished, click **Quit app** at the top right, then close the browser and launcher windows.

![File grouping with four local recordings and their Input identifiers in Group_1](images/groups-en.jpg)

**File selection and grouping.** The example contains four CH004 recordings. Use **Select files** to import recordings and **↑ / ↓** to arrange Input order. Click **Add Group** for another set of synchronized recordings. The language menu is at the top right.

![Analysis settings for the run name, participant pairs, age, chromophore, channels and FOI](images/settings-en.jpg)

**Pairs and settings.** Enter parameters according to the study protocol, then scroll down to review file mappings and the estimated duration. The displayed settings illustrate the controls only.

Keep the launcher window open throughout analysis. Closing the browser does not stop the background task; revisit the original address to view its status. Unsubmitted Group drafts are not retained after a page refresh. Forcibly closing the launcher may interrupt analysis and leave saved checkpoints marked `running`.

The console launchers are **`Run-Console.bat`** on Windows and **`Run-Console.command`** on macOS. Both check and install dependencies before starting. Enter `q` to exit interaction, or press Ctrl+C to interrupt calculation. All modes preserve source files and save a separate result for each run.

<a id="languages"></a>

## Interface Language Settings

The language menu at the top right supports **Simplified Chinese, Traditional Chinese, English, Japanese, Thai and Korean**. Selecting a language immediately updates forms, validation messages, device estimates, run status, history, result charts and deletion confirmation. No page refresh, file re-upload or analysis restart is required.

Language changes preserve selected files, Group / Signal order, task names, analysis parameters, participant pairs and chart channel selections. The preference is stored in `.runtime/preferences.json` and remains effective after a page refresh, application restart or server-port change. Simplified Chinese is the default on first launch.

File names, custom labels, Group / Signal identifiers and result JSON fields do not change with the interface language. Common operation errors are translated; diagnostics from underlying libraries and the operating system retain their original text for troubleshooting. Unrecognized diagnostics are appended to the error explanation in the selected language. Language settings apply only to the web interface, not to console interaction. All translations are bundled with the project for offline use, without additional dependencies.

<a id="results"></a>

## Run Monitoring and Result Management

### Runtime Estimation

On the settings page, the application reads the CPU model, logical core count and currently available memory, and inspects the input sample count, sampling rate, channel count and selected pairs. A synthetic-signal benchmark then measures local wavelet-computation performance. The benchmark is used only for performance calibration and does not generate analysis charts or result JSON files.

Estimated duration is displayed as a **range**. The benchmark usually takes several seconds to half a minute; slower devices may require more time. Calibration results for the same device and workload are cached for 15 minutes. Click **Benchmark and estimate** to repeat the measurement. Estimates update after parameter changes, and calibration is repeated after migration to another device. The algorithm currently uses the CPU, not the GPU.

![Pre-run file review, CPU and memory information, and estimated processing time](images/estimate-en.jpg)

**Pre-run review.** This estimate applies to one Group of four files on the capture device. Confirm the Group / Signal mappings and parameters before clicking **Start analysis**. Other devices, inputs or settings will produce different estimates.

During analysis, the optimized Windows path updates remaining-time estimates using the number of completed curves. The macOS reference path may not update progress within a group calculation. A separate statistical stage is displayed when FOI processing begins. Power mode, background activity, memory pressure and file structure can affect actual duration; estimates are provided for reference only. If the estimated range is exceeded, the application continues to display the running state. Completion is determined by the actual calculation result. Subsequent runs of similar size on the same device also use previous elapsed times for correction; older results without device information do not contribute to this correction.

### Result Preview

- **FOI overview:** Ranges of the three predefined bands, proportions of significant frequency bins and minimum corrected p-values.
- **Significant frequency bands:** A logarithmic frequency display consistent with the original fNIRS project's result view.
- **Per-frequency statistical curves and tables:** Corrected p-values and detected bands. The chart display of `−log10(p)` is capped at 300; original values are retained in full in the JSON.
- **IBC curves:** Results selected by Group, participant pair and the channels on both sides. Curves are read directly from the result data, without resampling, recalculation or synthetic substitution.
- **File mapping:** Group → Signal → file name, together with parameters and short-/long-channel assignments.

![FOI statistics and an actual IBC curve selected by Group, participant pair and channels](images/curve-en.jpg)

**Inspecting a curve.** Scroll down in the result preview and select the Group, participant pair and channels for both Signals. The screenshot shows the actual curve for `Group_1 / Input_1 ↔ Input_2 / Channel 1 ↔ Channel 1`. Hover over the curve to inspect values at individual frequency points.

IBC-only runs support curve preview. Failed runs retain error information and any saved partial results for inspection. Charts are rendered locally using SVG, without an external CDN, Node.js or online service. The local server reads the result JSON and sends only statistical summaries and the selected curve to the browser. Downloads contain the complete original JSON.

### Run History Retention and Deletion

**Run history** is retained indefinitely by default and remains available after restarting the page or application. Results saved in `output` by earlier versions or the CLI are added to the list automatically. Running tasks cannot be deleted.

![Local run history with status, curve counts, elapsed time, result viewing and deletion controls](images/history-en.jpg)

**Previous results.** Each row represents one analysis. Click **View result** to reopen its charts, or **Delete** to review and confirm the deletion scope. Task names are supplied by the user or import process and do not change with the interface language.

Click **Delete** for a run to review the deletion scope and confirm the operation. On confirmation, that run's result JSON, run record and task configuration managed by current versions are moved to the **Windows Recycle Bin / macOS Trash**. **Original files and imported copies in `input/.gui` are retained**; other tasks are unaffected. macOS uses Finder to move files and may initially require permission for Terminal to control Finder. If permission is denied, an error is displayed and files not yet moved are retained; the application does not perform permanent deletion. To restore a run, restore the files to their original locations and refresh the list. Permanent deletion is performed by the user through the operating system.

History indexes, logs and timing information in `.runtime/runs/` are persistent run data. Back up or migrate both `output/` and `.runtime/runs/` to preserve the complete history. Retain `input/` as well if analysis must be repeated using an existing configuration. These local data are excluded from Git tracking.

<a id="groups"></a>

## Group and Signal Configuration

- **Group:** A set of synchronously acquired recordings, such as `CH004` or `CH005`. Group names are editable and must be nonempty and unique. Groups organize and aggregate recordings; they do not imply a between-group difference test.
- **Signal / Input:** In this application, each identifier, such as `Input_1` or `Input_2`, maps to one file within a Group and is assigned according to table row order.
- **Chromophore:** Select `HbO`, `HbR` or `HbT` on the settings page. This setting is separate from Input numbering. One option is used per run and applies to all Groups. Perform separate runs when results for multiple options are required.
- After multiple files are selected, the interface displays the Input identifier for each file. Use **↑ / ↓** to reorder rows, replace individual files, or add and remove Signals. Identifiers update automatically with the row order and do not require manual entry.
- Keep Input order consistent across Groups according to the study protocol, and review the file mappings before starting analysis.
- Pairing occurs **within each Group**. Selecting `Input_1 ↔ Input_2` applies that pair to every Group. When Group sizes differ, only identifiers present in all Groups are offered for explicit pairing. **Analyze all pairs within each Group** calculates all participant pairs separately within each Group.
- The pre-run review table displays **Group → Signal → file name**. The result field `groups[].signals` retains the same mapping. The order of the `groups[].files` parameter array defines Signal order.

Chromophore options map to the backend parameter as follows:

| Chromophore | `mrs` |
|---|---|
| HbO | `1` |
| HbR | `2` |
| HbT | `3` |

For a preprocessed `conc` array, the application reads by the `mrs` index; it does not infer or reorder HbO/HbR/HbT.

Configuration example:

| Group | Signal | File |
|---|---|---|
| CH004 | Input_1 | CH004_subj1_001.nirs |
| CH004 | Input_2 | CH004_subj2_001.nirs |
| CH005 | Input_1 | CH005_subj1_001.nirs |
| CH005 | Input_2 | CH005_subj2_001.nirs |

The web interface accepts local files from any accessible location, without requiring prior directory reorganization. Selected files are copied to `input/.gui/unique-directory/original-filename`; each copy is stored separately to prevent overwriting files with the same name. Transfers are limited to the local `127.0.0.1` service and do not upload data to the cloud. Local imports have no application-level per-file size limit. The server reads and writes in 1 MiB chunks rather than loading the entire uploaded file into memory. Sufficient disk space is required for the imported copy; memory requirements during analysis depend on the dataset size. File names within a Group must be unique. Removing a Signal only removes its current Group association. Imported copies remain in `input/.gui` and may be deleted manually after all analyses have finished.

If files are already arranged in `input` according to the next section, click **Import input folder** to generate Groups automatically. This uses the existing files without creating additional imported copies, making it suitable for large files. It replaces the current Group draft and excludes the hidden `.gui` directory from scanning. Group names and Input order remain editable after import.

<a id="input"></a>

## Input Directory and File Specifications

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

### Input File Formats

- `.nirs` files must use **MATLAB v7.3 / HDF5** format and contain root fields `d` (light intensity), `t` (time in seconds), `s` (stimulus markers) and `SD`.
- `SD` must contain at least `MeasList` and `Lambda`. The current workflow requires two wavelengths.
- Preprocessed `.mat` files may use a `Homer` group or the root structure and must contain the fields above plus `conc`. The MATLAB dimensions of `conc` are `time × component × channel`, with the second dimension ordered as `HbO, HbR, HbT`; the selected component must exist. The data provider must confirm this order. The application does not read component labels to verify their meaning.
- Older non-HDF5 MAT files and SNIRF files are not supported. Changing a file extension does not convert its format.
- Files within a Group must be synchronized in advance and have matching sampling rates and channel layouts. The application checks sampling intervals, sampling rates and channel ranges. **It does not automatically align recordings using triggers or resample inputs.**
- If paired recordings have different lengths, calculations use the shorter length for that participant pair and record a warning. Cross-group FOI statistics require consistent probe layouts; matching sampling rates and recording durations are recommended. If Groups produce frequency arrays of different lengths, the application preserves IBC results and reports that FOI results cannot be combined.

<a id="parameters"></a>

## Command-Line Parameters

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

<a id="output"></a>

## JSON Output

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

<a id="algorithm"></a>

## Algorithm Workflow and Scope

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

The optimized Windows path processes Groups sequentially, with up to six concurrent channel-pair calculations. The signal cache is managed by actual array byte size and is limited to 25% of initially available memory, capped at 8 GB, with additional space reserved for temporary calculation arrays. This is a cache limit, not a limit on total process memory. Approximately every five seconds, the optimized path updates the web log with completed channel-pair counts, percentages and cache size. `groups[].execution` records the execution engine and scheduling options. Optimization rationale and equivalence checks are documented in [OPTIMIZATION.md](../OPTIMIZATION.md).

<a id="cli"></a>

## Command-Line Execution and Repeated Runs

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

<a id="structure"></a>

## Project Structure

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

<a id="troubleshooting"></a>

## Troubleshooting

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

<a id="validation"></a>

## Validation and Maintenance

Windows automated-test command:

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Tests use temporary synthetic data to check the complete IBC/FOI workflow, agreement with direct algorithm calls, consistency of cached and batched paths, input preservation, error JSON output, parameters and format validation. Numerical-module hashes are compared with `ALGORITHM_SOURCE.json`. Temporary test files are written to `.runtime/tests`.

Validation records are documented in [VALIDATION.md](../VALIDATION.md). Changes to parameters, input formats, installation procedures or output fields should be reflected in this manual and the relevant tests.

[Windows/macOS × Python 3.11/3.13 automated checks passed](https://github.com/yytfjtyphoon/Fnir-Analysis/actions/runs/46836048788), covering initial installation, dependency reuse with package-index access disabled, algorithm regressions, and local web-service startup and shutdown through the launchers. Remote macOS tests used Apple Silicon. The scope of Intel Mac and Finder desktop validation is specified in [VALIDATION.md](../VALIDATION.md).

Add new interface text to all six language dictionaries in `web/locales.json`, and reference it using `t(key, parameters)` or HTML `data-i18n` attributes. Dictionaries must use matching keys and `{parameter}` placeholders. `tests/test_i18n.py` checks dictionary consistency, interface references and preference persistence. JavaScript syntax can be checked with `node --check web/app.js`, `node --check web/i18n.js` and `node --check web/results.js`. Node.js is used only for development validation and is not a user runtime dependency.

On 2026-12-02, the complete web workflow was validated using real example recordings: two Groups of four files, 33 channels and six participant pairs per Group. The run produced 13,068 IBC curves and performed 500 FOI sampling repetitions, with statuses marked `finished`. Measured duration on the test computer was approximately 31 minutes 14 seconds, and peak process working set was approximately 8.55 GiB. These measurements apply only to that input and test device and should not be used directly to predict performance on another device. The optimization retains the original algorithm and the complete selected input scope; exact numerical comparisons are documented in [OPTIMIZATION.md](../OPTIMIZATION.md).

---

[Back to top](#top) · [中文](user-guide.zh-CN.md) · [Project overview](../README.en.md)
