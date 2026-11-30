"""Configuração por variáveis de ambiente (nenhuma credencial no código ou na imagem)."""

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# sufixo dos datasets por ambiente: prod usa os nomes limpos (mudança invert-env-dataset-naming)
SUFIXOS = {"dev": "_dev", "hml": "_hml", "prod": ""}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gcp_project: str = "ppgcc-dengue-project"
    # Ambiente: decide os datasets (gold_dev/forecast_dev em dev, *_hml em hml, gold/forecast em prod),
    # pelo mesmo mapa do Airflow, do dbt e do atlas_ml. BQ_DATASET_GOLD/BQ_DATASET_FORECAST sobrepõem.
    atlas_env: Literal["dev", "hml", "prod"] = "dev"
    bq_dataset_gold: str | None = None
    bq_dataset_forecast: str | None = None
    # geometrias das regiões (rota /geo/{pais}); BQ_DATASET_SILVER sobrepõe
    bq_dataset_silver: str | None = None
    # Figuras dos modelos: só este bucket e o prefixo forecast/ são lidos (conta de leitura própria)
    forecast_bucket: str = "ppgcc-bucket"
    forecast_prefix: str = "forecast/"
    bq_location: str | None = None
    # Credencial: GOOGLE_APPLICATION_CREDENTIALS (caminho, padrão do Google) ou o JSON da
    # service account inteiro nesta variável (variável de stack no Portainer)
    google_application_credentials_json: str | None = None
    # Trava de custo por consulta (bytes faturados); a consulta acima disso falha
    max_bytes_billed: int = 1024**3

    # Vazio desliga o cache (cada requisição consulta o BigQuery)
    redis_url: str | None = None
    redis_timeout_seconds: float = 0.25
    cache_ttl_seconds: int = 24 * 3600
    # Validade da "geração" de cada tabela (last_modified do BigQuery) guardada no Redis:
    # depois de um dbt build, as respostas novas aparecem em até esse tempo
    generation_ttl_seconds: int = 300

    @model_validator(mode="after")
    def _datasets_do_ambiente(self) -> "Settings":
        sufixo = SUFIXOS[self.atlas_env]
        self.bq_dataset_gold = self.bq_dataset_gold or f"gold{sufixo}"
        self.bq_dataset_forecast = self.bq_dataset_forecast or f"forecast{sufixo}"
        self.bq_dataset_silver = self.bq_dataset_silver or f"silver{sufixo}"
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
