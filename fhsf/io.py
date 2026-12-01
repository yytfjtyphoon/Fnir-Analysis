from __future__ import annotations

from pathlib import Path
from typing import Any

import h5py
import numpy as np
from scipy.io import savemat

from .models import HomerData, NirsData, SD


def _matlab_array(dataset: h5py.Dataset, *, squeeze: bool = True) -> np.ndarray:
    """Read a MATLAB v7.3 HDF5 dataset into MATLAB-like dimension order."""

    value = np.asarray(dataset)
    if value.ndim > 1:
        value = np.transpose(value)
    if squeeze:
        value = np.squeeze(value)
    return value


def _optional_dataset(group: h5py.Group, key: str, *, squeeze: bool = True) -> np.ndarray | None:
    if key not in group:
        return None
    return _matlab_array(group[key], squeeze=squeeze)


def _scalar_int(value: np.ndarray | None) -> int | None:
    if value is None:
        return None
    return int(np.asarray(value).reshape(-1)[0])


def _read_sd(group: h5py.Group) -> SD:
    meas_list = _matlab_array(group["MeasList"])
    lambda_nm = _matlab_array(group["Lambda"]).reshape(-1)
    src_pos = _optional_dataset(group, "SrcPos")
    det_pos = _optional_dataset(group, "DetPos")
    spatial_unit = _optional_dataset(group, "SpatialUnit")
    n_srcs = _scalar_int(_optional_dataset(group, "nSrcs"))
    n_dets = _scalar_int(_optional_dataset(group, "nDets"))
    return SD(
        meas_list=meas_list.astype(float),
        lambda_nm=lambda_nm.astype(float),
        src_pos=None if src_pos is None else src_pos.astype(float),
        det_pos=None if det_pos is None else det_pos.astype(float),
        spatial_unit=spatial_unit,
        n_srcs=n_srcs,
        n_dets=n_dets,
    )


def _read_common(group: h5py.Group, path: Path | None) -> dict[str, Any]:
    return {
        "path": path,
        "d": _matlab_array(group["d"]).astype(float),
        "s": _matlab_array(group["s"]).astype(float),
        "t": _matlab_array(group["t"]).astype(float).reshape(-1),
        "sd": _read_sd(group["SD"]),
        "aux": _optional_dataset(group, "aux"),
    }


def load_nirs(path: str | Path) -> NirsData:
    """Load a raw Homer `.nirs` file.

    The sample `.nirs` files are MATLAB v7.3 HDF5 files with root keys
    `d`, `s`, `t`, `SD`, and optionally `aux`.
    """

    file_path = Path(path)
    with h5py.File(file_path, "r") as h5:
        if "Homer" in h5:
            raise ValueError(f"{file_path} contains a Homer group; use load_homer()")
        return NirsData(**_read_common(h5, file_path))


def load_homer(path: str | Path) -> HomerData:
    """Load a preprocessed MATLAB `.mat` file containing a `Homer` group."""

    file_path = Path(path)
    with h5py.File(file_path, "r") as h5:
        group = h5["Homer"] if "Homer" in h5 else h5
        common = _read_common(group, file_path)
        return HomerData(
            **common,
            step_re=_optional_dataset(group, "step_re"),
            heart=_optional_dataset(group, "heart"),
            od=_optional_dataset(group, "OD"),
            conc=_optional_dataset(group, "conc"),
        )


def save_homer_mat(homer: HomerData, path: str | Path) -> None:
    """Save a Homer-like structure as a MATLAB-readable `.mat` file.

    This writes v5 MAT files via SciPy. For backend outputs this is usually
    enough; very large files may need HDF5 export instead.
    """

    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sd = {
        "MeasList": homer.sd.meas_list,
        "Lambda": homer.sd.lambda_nm.reshape(-1, 1),
    }
    if homer.sd.src_pos is not None:
        sd["SrcPos"] = homer.sd.src_pos
    if homer.sd.det_pos is not None:
        sd["DetPos"] = homer.sd.det_pos
    if homer.sd.spatial_unit is not None:
        sd["SpatialUnit"] = homer.sd.spatial_unit
    if homer.sd.n_srcs is not None:
        sd["nSrcs"] = homer.sd.n_srcs
    if homer.sd.n_dets is not None:
        sd["nDets"] = homer.sd.n_dets

    payload: dict[str, Any] = {
        "d": homer.d,
        "s": homer.s,
        "t": homer.t.reshape(-1, 1),
        "SD": sd,
    }
    if homer.aux is not None:
        payload["aux"] = homer.aux
    if homer.step_re is not None:
        payload["step_re"] = homer.step_re
    if homer.heart is not None:
        payload["heart"] = homer.heart
    if homer.od is not None:
        payload["OD"] = homer.od
    if homer.conc is not None:
        payload["conc"] = homer.conc

    savemat(output_path, {"Homer": payload}, do_compression=True)


def inspect_file(path: str | Path) -> dict[str, Any]:
    """Return a compact JSON-serializable summary for CLI/debug use."""

    file_path = Path(path)
    with h5py.File(file_path, "r") as h5:
        group = h5["Homer"] if "Homer" in h5 else h5
        sd = _read_sd(group["SD"])
        summary: dict[str, Any] = {
            "path": str(file_path),
            "kind": "homer" if "Homer" in h5 else "nirs",
            "keys": sorted(k for k in group.keys() if k != "#refs#"),
            "d_shape": list(_matlab_array(group["d"]).shape),
            "s_shape": list(_matlab_array(group["s"]).shape),
            "t_length": int(_matlab_array(group["t"]).size),
            "channel_count": sd.channel_count,
            "measurement_count": int(sd.meas_list.shape[0]),
            "lambda_nm": sd.lambda_nm.tolist(),
            "short_channels_one_based": (sd.short_channels() + 1).astype(int).tolist(),
            "long_channel_count": int(len(sd.long_channels())),
        }
        if "conc" in group:
            summary["conc_shape"] = list(_matlab_array(group["conc"]).shape)
        return summary

