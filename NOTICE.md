# Source and attribution

The files listed in `ALGORITHM_SOURCE.json` were copied unchanged from the
`python/fhsf` directory of `fnir-backend`, commit
`39cf5c317278dad34ee6b909c2d3e4c28c993297`, on 2026-12-01.

The local pipeline follows `python/run_hyperscanning_task.py` from that project:
raw-data preprocessing, channel-level IBC, source-matched long-minus-short
FOI statistics. It replaces the website/SQLite/OSS orchestration with local
input folders, interactive configuration and strict JSON output.

The wavelet implementation identifies the Torrence–Compo FFT wavelet and
Grinsted smoothing algorithms as its references. The existing notice from the
MATLAB reference `wavelet-coherence-master` distribution is preserved in
`licenses/wavelet-coherence-LICENSE.txt`. That notice applies to the referenced
third-party material, not automatically to every file in this repository.

No new project-wide open-source license has been assigned by this extraction.
Original source comments and existing notices are retained.

This repository contains no participant recordings, credentials, cloud API
configuration or analysis results. Tests generate synthetic data locally.
