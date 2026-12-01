from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass(slots=True)
class SD:
    """Source-detector geometry and measurement metadata.

    `meas_list` follows the file order: source, detector, and two metadata
    columns. Some Homer files store wavelength index in column 3, while the
    shared sample stores it in column 4. Source and detector ids remain 1-based
    because they come directly from the `.nirs` file.
    """

    meas_list: np.ndarray
    lambda_nm: np.ndarray
    src_pos: np.ndarray | None = None
    det_pos: np.ndarray | None = None
    spatial_unit: np.ndarray | None = None
    n_srcs: int | None = None
    n_dets: int | None = None

    @property
    def measurements_per_wavelength(self) -> int:
        wavelengths = max(1, int(len(self.lambda_nm)))
        return int(self.meas_list.shape[0] // wavelengths)

    @property
    def channel_count(self) -> int:
        return self.measurements_per_wavelength

    def first_wavelength_rows(self) -> np.ndarray:
        return self.meas_list[: self.measurements_per_wavelength]

    @property
    def wavelength_column(self) -> int:
        """Return zero-based column index that carries wavelength ids."""

        expected = max(1, len(self.lambda_nm))
        for column in (2, 3):
            if len(np.unique(self.meas_list[:, column])) == expected:
                return column
        return 2

    def short_channels(self, detector_threshold: float = 15) -> np.ndarray:
        """Return zero-based short-channel indices.

        The MATLAB code uses `MeasList(:, 2) > 15` on the first wavelength rows.
        """

        rows = self.first_wavelength_rows()
        return np.flatnonzero(rows[:, 1] > detector_threshold)

    def long_channels(self, detector_threshold: float = 15) -> np.ndarray:
        rows = self.first_wavelength_rows()
        return np.flatnonzero(rows[:, 1] <= detector_threshold)

    def channel_distance(self, channel_index: int) -> float:
        """Return source-detector distance for a zero-based channel index.

        Falls back to 1.0 when geometry is unavailable, preserving relative
        dynamics for downstream coherence calculations.
        """

        if self.src_pos is None or self.det_pos is None:
            return 1.0

        row = self.meas_list[channel_index]
        src_idx = int(row[0]) - 1
        det_idx = int(row[1]) - 1
        if src_idx < 0 or det_idx < 0:
            return 1.0
        if src_idx >= len(self.src_pos) or det_idx >= len(self.det_pos):
            return 1.0

        distance = float(np.linalg.norm(self.src_pos[src_idx] - self.det_pos[det_idx]))
        return distance if distance > 0 else 1.0


@dataclass(slots=True)
class NirsData:
    path: Path | None
    d: np.ndarray
    s: np.ndarray
    t: np.ndarray
    sd: SD
    aux: np.ndarray | None = None

    @property
    def fs(self) -> float:
        if len(self.t) < 2:
            raise ValueError("Cannot estimate sampling frequency from fewer than 2 samples")
        return float(1.0 / np.nanmedian(np.diff(self.t)))


@dataclass(slots=True)
class HomerData:
    path: Path | None
    d: np.ndarray
    s: np.ndarray
    t: np.ndarray
    sd: SD
    aux: np.ndarray | None = None
    step_re: np.ndarray | None = None
    heart: np.ndarray | None = None
    od: np.ndarray | None = None
    conc: np.ndarray | None = None

    @property
    def fs(self) -> float:
        if len(self.t) < 2:
            raise ValueError("Cannot estimate sampling frequency from fewer than 2 samples")
        return float(1.0 / np.nanmedian(np.diff(self.t)))
