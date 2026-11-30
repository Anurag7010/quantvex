import numpy as np
import pandas as pd
import pytest

from evals.pit import data

AS_OF = "2025-01-02"


def _synthetic(n=600):
    idx = pd.bdate_range("2023-01-02", periods=n)
    close = 100 * np.cumprod(1 + 0.01 * np.sin(np.arange(n)))
    return pd.DataFrame({"Close": close}, index=idx)


@pytest.fixture
def full(monkeypatch):
    df = _synthetic()
    monkeypatch.setattr(data, "load_full", lambda t: df.copy())
    return df


def test_no_row_on_or_after_as_of(full):
    assert (full.index >= pd.Timestamp(AS_OF)).any()  # the future exists in the source
    assert data.history("X", AS_OF).index.max() < pd.Timestamp(AS_OF)
    f = data.features("X", AS_OF)
    assert pd.Timestamp(f["last_date"]) < pd.Timestamp(AS_OF)
    assert f["dist_52w_high"] <= 0


@pytest.mark.parametrize("poison", [1e9, np.nan])
def test_future_corruption_does_not_change_features(full, monkeypatch, poison):
    clean = data.features("X", AS_OF)
    bad = full.copy()
    bad.loc[bad.index >= pd.Timestamp(AS_OF), "Close"] = poison
    monkeypatch.setattr(data, "load_full", lambda t: bad)
    assert data.features("X", AS_OF) == clean


def test_too_few_rows(monkeypatch):
    monkeypatch.setattr(data, "load_full", lambda t: _synthetic(252))
    with pytest.raises(ValueError):
        data.features("X", "2030-01-01")
