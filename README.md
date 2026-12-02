# fNIRS Hyperscanning

[中文](README.zh-CN.md) | **English**

A Python application for local fNIRS hyperscanning analysis, with web and command-line interfaces. Compute IBC and FOI from `.nirs` / Homer `.mat` files, inspect result charts, and export complete JSON results.

[![Windows / macOS checks](https://github.com/yytfjtyphoon/Fnir-Analysis/actions/workflows/launchers.yml/badge.svg?branch=master)](https://github.com/yytfjtyphoon/Fnir-Analysis/actions/workflows/launchers.yml?query=branch%3Amaster)

[Publication and developer](#citation) · [Installation](#installation) · [User guide](docs/user-guide.en.md) · [Core modules](#modules) · [Report an issue](https://github.com/yytfjtyphoon/Fnir-Analysis/issues)

<a id="citation"></a>

## Publication and Developer

If you use this project in your research, please cite the following publication:

> Zhou, X., Ng, F.F.Y. & Wong, P.C.M. Addressing arbitrary choices of frequency band of interest in fNIRS hyperscanning. *Scientific Reports* **16**, 19400 (2026). https://doi.org/10.1038/s41598-026-50540-z

[Read the article](https://doi.org/10.1038/s41598-026-50540-z) · [Citation metadata (CITATION.cff)](CITATION.cff)

**Developer: HUANG Zepeng** · [zepenghuang@cuhk.edu.hk](mailto:zepenghuang@cuhk.edu.hk)

## Features

- **Local analysis:** Data are processed on the local computer. The server listens on `127.0.0.1`; analysis can run offline once the environment is ready.
- **File and parameter configuration:** Set Group / Signal assignments, pairs, Channels, Chromophore and FOI parameters. Local imports have no application-level per-file size limit.
- **Results and run history:** View device-based runtime estimates, progress, FOI charts and selectable IBC curves. Download JSON and retain run history across restarts.
- **Multilingual interface:** Switch between 简体中文, 繁體中文, English, 日本語, ไทย and 한국어 from the menu at the top right of the web interface.

![Local results showing the FOI overview, significant bands and summary statistics](docs/images/results-en.jpg)

*Screenshot captured from a local Windows run using the CH004 and CH005 example recordings. Values apply only to that input and parameter configuration. Example recordings and complete result JSON are not distributed with the repository.*

<a id="installation"></a>

## Installation

[Download the master branch ZIP](https://github.com/yytfjtyphoon/Fnir-Analysis/archive/refs/heads/master.zip) and extract the complete project to a writable directory, or clone it with Git:

```bash
git clone --branch master https://github.com/yytfjtyphoon/Fnir-Analysis.git
cd Fnir-Analysis
```

### Windows

Supported configuration: Windows 10/11 on 64-bit Intel/AMD hardware.

1. Connect to the Internet and double-click **`Run-FNIRS.bat`**.
2. The launcher checks Python and dependencies, installs a compatible Python if required, and installs or repairs missing, incompatible or unusable dependencies.
3. The web interface opens when checks finish. Keep the launcher window open during analysis.

### macOS

Supported configuration: macOS 12 or later on Apple Silicon or Intel hardware.

1. If standard 64-bit Python 3.10–3.13 is not installed, follow the [installation instructions](docs/user-guide.en.md#macos) to install official universal2 Python and run the supplied `Install Certificates.command`.
2. Connect to the Internet and double-click **`Run-FNIRS.command`**. The launcher checks and prepares dependencies, then opens the web interface.
3. If double-clicking is unavailable, open Terminal in the project directory and run:

```bash
bash Run-FNIRS.command
```

Both platforms use a project-specific `.venv`. Subsequent launches skip installation when dependencies meet the requirements. Node.js, MATLAB and LaTeX are not required to run the application; Git is also unnecessary when using the ZIP download. See the [user guide](docs/user-guide.en.md#requirements) for complete requirements and troubleshooting.

## Documentation

Select files and configure **Group / Signal** → choose **Next** to set parameters → review files and estimated time → **Start analysis** → inspect result charts or download JSON.

Run history is stored locally and remains available after restarting. Use **Delete** to manage results. The server imports files in 1 MiB chunks. Large files can also be placed in `input/` and accessed through **Import input folder**, avoiding additional imported copies.

| Document | Contents |
|---|---|
| [Complete user guide](docs/user-guide.en.md) | Windows / macOS installation, step-by-step instructions and actual interface screenshots |
| [Input grouping](docs/user-guide.en.md#groups) | Group / Signal mappings and [input formats](docs/user-guide.en.md#input) |
| [Results and output](docs/user-guide.en.md#results) | Runtime estimates, charts, history and [JSON fields](docs/user-guide.en.md#output) |
| [Command-line execution](docs/user-guide.en.md#cli) | Console interaction, fixed configurations and repeated analyses |
| [Algorithm workflow and scope](docs/user-guide.en.md#algorithm) | Processing steps, statistical conventions and limitations |
| [Optimization notes](OPTIMIZATION.md) / [Validation records](VALIDATION.md) | Performance rationale, numerical equivalence and validation scope; technical records in Chinese |

Full Chinese edition: [Chinese overview](README.zh-CN.md) · [Chinese user guide](docs/user-guide.zh-CN.md).

<a id="modules"></a>

## Core Modules

| Module | Responsibility |
|---|---|
| [`fhsf/`](fhsf/) | Input loading, preprocessing, wavelets, IBC and FOI numerical algorithms |
| [`pipeline.py`](pipeline.py) | Local grouping, input validation, algorithm invocation and JSON output |
| [`compact_ibc.py`](compact_ibc.py) / [`execution.py`](execution.py) | Computation scheduling, caching and parallel options |
| [`local_gui.py`](local_gui.py) / [`web/`](web/) | Local web service, configuration forms, six interface languages and result charts |
| [`runtime_estimate.py`](runtime_estimate.py) / [`run_store.py`](run_store.py) | Runtime estimation and persistent run management |
| [`bootstrap.py`](bootstrap.py) / [`main.py`](main.py) | Environment setup and command-line entry point |

Windows uses an optimized calculation path by default; macOS uses the original library's reference path. Execution differences and validation scope are described in the [algorithm guide](docs/user-guide.en.md#algorithm) and [validation records](VALIDATION.md).

## Contributing

Use [Issues](https://github.com/yytfjtyphoon/Fnir-Analysis/issues) to report problems or suggest improvements. Include the operating system, Python version, reproduction steps and relevant error messages.

To contribute code, fork the repository, make changes on a separate branch and submit a Pull Request. Run the checks in the [validation section](docs/user-guide.en.md#validation) and update both language editions before submitting. Runtime dependencies are listed in [`requirements.txt`](requirements.txt).

## Algorithm Source and Licensing

The numerical algorithms originate from the hyperscanning workflow in `fnir-backend`. Source revisions and file hashes are recorded in [`ALGORITHM_SOURCE.json`](ALGORITHM_SOURCE.json). Attribution and existing third-party notices are provided in [`NOTICE.md`](NOTICE.md) and [`licenses/`](licenses/). No project-wide open-source license has been assigned to this repository.
