import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot import build_signal, ema, rsi


def test_rsi_neutral_for_short_series():
    assert rsi(np.array([100.0, 101.0])) == 50.0


def test_ema_returns_last_value():
    values = np.array([1.0, 2.0, 3.0])
    assert ema(values, 2)[-1] > 2.0


def test_long_signal_has_target_above_entry():
    h4 = {"ema20": 110.0, "ema50": 100.0}
    h1 = {
        "ema20": 108.0,
        "ema50": 102.0,
        "price": 109.0,
        "rsi": 55.0,
        "volume_ratio": 1.2,
        "atr_pct": 1.0,
    }
    signal = build_signal("BTC/USDT", h4, h1)
    assert signal["direction"] == "LONG"
    assert signal["target"] > signal["entry"]
