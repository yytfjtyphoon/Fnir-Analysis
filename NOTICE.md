# Source and attribution

## Software developer

HUANG Zepeng — [zepenghuang@cuhk.edu.hk](mailto:zepenghuang@cuhk.edu.hk)

## Associated publication

Zhou, X., Ng, F.F.Y. & Wong, P.C.M. Addressing arbitrary choices of frequency
band of interest in fNIRS hyperscanning. *Scientific Reports* **16**, 19400
(2026). [DOI: 10.1038/s41598-026-50540-z](https://doi.org/10.1038/s41598-026-50540-z).

## Numerical code provenance and third-party notices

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
