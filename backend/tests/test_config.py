"""Datasets do backend pelo ambiente (mudança invert-env-dataset-naming)."""

import pytest

from app.config import Settings


@pytest.mark.parametrize(
    ("ambiente", "gold", "forecast"),
    [("dev", "gold_dev", "forecast_dev"), ("hml", "gold_hml", "forecast_hml"), ("prod", "gold", "forecast")],
)
def test_datasets_pelo_ambiente(monkeypatch, ambiente, gold, forecast):
    for v in ("BQ_DATASET_GOLD", "BQ_DATASET_FORECAST"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("ATLAS_ENV", ambiente)
    s = Settings(_env_file=None)
    assert (s.bq_dataset_gold, s.bq_dataset_forecast) == (gold, forecast)


def test_silver_pelo_ambiente(monkeypatch):
    monkeypatch.delenv("BQ_DATASET_SILVER", raising=False)
    for ambiente, silver in (("dev", "silver_dev"), ("hml", "silver_hml"), ("prod", "silver")):
        monkeypatch.setenv("ATLAS_ENV", ambiente)
        assert Settings(_env_file=None).bq_dataset_silver == silver


def test_sem_ambiente_e_dev(monkeypatch):
    for v in ("ATLAS_ENV", "BQ_DATASET_GOLD", "BQ_DATASET_FORECAST"):
        monkeypatch.delenv(v, raising=False)
    assert Settings(_env_file=None).bq_dataset_gold == "gold_dev"


def test_variaveis_sobrepoem(monkeypatch):
    monkeypatch.setenv("ATLAS_ENV", "prod")
    monkeypatch.setenv("BQ_DATASET_GOLD", "gold_teste")
    monkeypatch.delenv("BQ_DATASET_FORECAST", raising=False)
    s = Settings(_env_file=None)
    assert (s.bq_dataset_gold, s.bq_dataset_forecast) == ("gold_teste", "forecast")


def test_ambiente_invalido_falha(monkeypatch):
    monkeypatch.setenv("ATLAS_ENV", "teste")
    with pytest.raises(ValueError):
        Settings(_env_file=None)
