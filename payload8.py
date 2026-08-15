# payload8.py
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, getcontext
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd


# -----------------------------
# Encoding / decoding utilities
# -----------------------------

def encode_payload8(x: int, y: int, s: int, r: int) -> int:
    """
    Encode XXYYSSRR into an integer in [0, 99_999_999].
    All inputs must be 0..99.
    """
    for name, v in (("x", x), ("y", y), ("s", s), ("r", r)):
        if not (0 <= int(v) <= 99):
            raise ValueError(f"{name} must be in 0..99, got {v}")
    return int(x) * 10_000_00 + int(y) * 10_000 + int(s) * 100 + int(r)


def payload8_int_to_str(n: int) -> str:
    if not (0 <= int(n) <= 99_999_999):
        raise ValueError(f"payload8_int must be 0..99_999_999, got {n}")
    return f"{int(n):08d}"


def decode_payload8(n: int) -> Dict[str, int]:
    s = payload8_int_to_str(n)
    return {
        "XX": int(s[0:2]),
        "YY": int(s[2:4]),
        "SS": int(s[4:6]),
        "RR": int(s[6:8]),
    }


# -----------------------------
# Deterministic bucketing
# -----------------------------

def z_to_bucket_0_99(z: pd.Series, clip: float = 3.0) -> pd.Series:
    """
    Deterministically map z-score to integer bucket 0..99 using fixed clipping.
    bucket = round(((clip(z,-c,c)+c)/(2c))*99)
    """
    zc = z.clip(-clip, clip)
    scaled = (zc + clip) / (2.0 * clip)  # 0..1
    b = (scaled * 99.0).round().astype("Int64")
    return b


def z_abs_to_ss_0_98(z: pd.Series, clip: float = 3.0) -> pd.Series:
    """
    Deterministic SS in 0..98 based on abs(z).
    Larger |z| => larger SS (more "eventful"/informative).
    SS = round(min(|z|, clip)/clip * 98)
    """
    za = z.abs().clip(0, clip)
    ss = ((za / clip) * 98.0).round().astype("Int64")
    return ss


# -----------------------------
# Main computation
# -----------------------------

@dataclass(frozen=True)
class Payload8Config:
    close_col: str = "close"     # will also try "Close" if missing
    ret_window: int = 20         # min lookback for return stats
    vol_window: int = 20         # rolling window for volatility (std of returns)
    clip_z: float = 3.0

    # Missing reason codes (RR) when SS=99
    RR_INSUFFICIENT_LOOKBACK: int = 1
    RR_NAN_OR_VENDOR_GAP: int = 2
    RR_OTHER: int = 3


def compute_payload8(df: pd.DataFrame, config: Optional[Payload8Config] = None) -> pd.DataFrame:
    """
    Returns df copy with:
      payload8_int (Int64)
      payload8_str (string)
    Optionally also returns debug columns XX,YY,SS,RR if you want (kept internal here).

    Missing policy:
      - If required inputs missing: SS=99, RR set to reason code, XX=YY=00.
      - Required inputs: close present, return z computed, vol z computed.
    """
    cfg = config or Payload8Config()

    out = df.copy()

    # resolve close column
    if cfg.close_col in out.columns:
        close = out[cfg.close_col].astype("float64")
    elif "Close" in out.columns:
        close = out["Close"].astype("float64")
    else:
        # No price column => everything missing
        n = len(out)
        payload_int = pd.Series([encode_payload8(0, 0, 99, cfg.RR_OTHER)] * n, index=out.index, dtype="Int64")
        out["payload8_int"] = payload_int
        out["payload8_str"] = payload_int.map(payload8_int_to_str)
        return out

    # returns
    ret = close.pct_change()

    # Return z-score using expanding stats after ret_window
    ret_mean = ret.expanding(min_periods=cfg.ret_window).mean()
    ret_std = ret.expanding(min_periods=cfg.ret_window).std(ddof=0)
    ret_z = (ret - ret_mean) / (ret_std.replace(0, np.nan))

    # Volatility (rolling) then z-score using expanding stats after vol_window
    vol = ret.rolling(cfg.vol_window, min_periods=cfg.vol_window).std(ddof=0)
    vol_mean = vol.expanding(min_periods=cfg.vol_window).mean()
    vol_std = vol.expanding(min_periods=cfg.vol_window).std(ddof=0)
    vol_z = (vol - vol_mean) / (vol_std.replace(0, np.nan))

    # Determine missing reasons
    # NaN/gap: close is NaN
    is_gap = close.isna()

    # insufficient lookback: ret_z or vol_z NaN (but close not NaN)
    is_insufficient = (~is_gap) & (ret_z.isna() | vol_z.isna())

    # "other": any other weirdness (rare)
    is_other_missing = (~is_gap) & (~is_insufficient) & (ret.isna() | vol.isna())

    # Compute buckets where available
    XX = z_to_bucket_0_99(ret_z, clip=cfg.clip_z)
    YY = z_to_bucket_0_99(vol_z, clip=cfg.clip_z)
    SS = z_abs_to_ss_0_98(ret_z, clip=cfg.clip_z)
    RR = pd.Series(np.zeros(len(out), dtype="int64"), index=out.index)

    # Apply missing policy
    RR = RR.where(~is_insufficient, cfg.RR_INSUFFICIENT_LOOKBACK)
    RR = RR.where(~is_gap, cfg.RR_NAN_OR_VENDOR_GAP)
    RR = RR.where(~is_other_missing, cfg.RR_OTHER)

    missing_any = is_gap | is_insufficient | is_other_missing

    XX = XX.where(~missing_any, 0)
    YY = YY.where(~missing_any, 0)
    SS = SS.where(~missing_any, 99)

    # Ensure int ranges / types
    XX = XX.fillna(0).astype("Int64")
    YY = YY.fillna(0).astype("Int64")
    SS = SS.fillna(99).astype("Int64")
    RR = RR.fillna(cfg.RR_OTHER).astype("Int64")

    # Encode to int payload
    payload_int = (XX * 10_000_00 + YY * 10_000 + SS * 100 + RR).astype("Int64")
    out["payload8_int"] = payload_int
    out["payload8_str"] = payload_int.map(payload8_int_to_str)

    return out


# -----------------------------
# Display-only combined score
# -----------------------------

def combined_score_display(base_score: str | int | float | Decimal, payload8_str: str) -> str:
    """
    Display-only: base_score + payload8/1e8 without relying on float storage.
    Returns a string like "12.00123456" or "-3.99000001".
    """
    getcontext().prec = 28
    base = Decimal(str(base_score))
    frac = Decimal(int(payload8_str)) / Decimal("100000000")
    val = base + frac
    # Force exactly 8 digits after decimal in display
    sign = "-" if val.is_signed() else ""
    val_abs = -val if val.is_signed() else val
    int_part = int(val_abs)
    frac_part = int((val_abs - Decimal(int_part)) * Decimal("100000000"))
    return f"{sign}{int_part}.{frac_part:08d}"
