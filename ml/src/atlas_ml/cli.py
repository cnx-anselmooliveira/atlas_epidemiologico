"""Linha de comando `atlas-ml` (o mesmo comando local, no container e no Airflow)."""

from __future__ import annotations

import os
import sys

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

# Console do Windows (cp1252) não codifica os emojis que o MLflow imprime ao encerrar a run
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure") and (_stream.encoding or "").lower() not in ("utf-8", "utf8"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

import typer  # noqa: E402

from atlas_ml import __version__  # noqa: E402
from atlas_ml.config import ConfigError, load_settings  # noqa: E402

app = typer.Typer(help="Atlas da Dengue — treino e promoção de modelos.", no_args_is_help=True)


def _fail(message: str) -> None:
    typer.secho(f"erro: {message}", fg=typer.colors.RED, err=True)
    raise typer.Exit(code=1)


@app.command()
def info() -> None:
    """Mostra versão, ambiente e destino do MLflow."""
    typer.echo(f"atlas-ml {__version__}")
    try:
        s = load_settings()
    except ConfigError as exc:
        typer.echo(f"configuração: {exc}")
        return
    typer.echo(f"ambiente: {s.atlas_env} · imagem: {s.atlas_image_tag} · mlflow: {s.mlflow_tracking_uri}")


@app.command()
def train(
    experiment: str = typer.Argument(..., help="Nome do experimento (ex.: example)."),
    register: bool = typer.Option(False, "--register", help="Registra o modelo no registro do MLflow."),
    seed: int = typer.Option(42, help="Semente do experimento de exemplo."),
) -> None:
    """Treina um experimento e registra a run no MLflow."""
    from atlas_ml.experiments import EXPERIMENTS

    if experiment not in EXPERIMENTS:
        _fail(f"experimento desconhecido '{experiment}'. Disponíveis: {', '.join(sorted(EXPERIMENTS))}")
    try:
        settings = load_settings()
        _ = settings.git_sha  # falha cedo se o commit for desconhecido
        result = EXPERIMENTS[experiment](settings, seed=seed, register=register)
    except ConfigError as exc:
        _fail(str(exc))
    metrics = " ".join(f"{k}={v:.4f}" for k, v in result.metrics.items())
    typer.echo(f"run_id={result.run_id} {metrics}")
    if result.model_version:
        typer.echo(f"model_version={result.model_version}")


@app.command("treinar-modelo")
def treinar_modelo(
    modelo: str = typer.Option(
        ..., "--modelo", help="baseline_bayes, chronos, catboost, svr, lstm ou ensemble."
    ),
    horizonte: int = typer.Option(..., "--horizonte", help="Semanas à frente (1 a 4)."),
    pipeline_run: str = typer.Option(..., "--pipeline-run", help="Execução (tag atlas.pipeline_run)."),
    janela: int = typer.Option(12, "--janela", help="Semanas de histórico."),
    semente: int = typer.Option(42, "--semente"),
    data_version: str = typer.Option("", "--data-version", help="Versão da gold esperada (tabela@data)."),
    notebook_sha: str = typer.Option(
        "local", "--notebook-sha", help="Commit dos notebooks; 'local' usa a cópia da imagem."
    ),
    fonte: str = typer.Option("", "--fonte", help="Tabela projeto.dataset.tabela no lugar da gold."),
    base_runs: str = typer.Option(
        "", "--base-runs", help='Só no ensemble: JSON {"catboost": "<run_id>", ...}.'
    ),
) -> None:
    """Treina um modelo num horizonte executando o notebook dele e registra a run no MLflow.

    É o que a tarefa `treinar` das DAGs de modelo faz, para rodar num container (Cloud Run Job).
    A última linha é `ATLAS_RESULT=<json>` com run_id, versão registrada e métricas de teste.
    """
    import json
    import time

    from atlas_ml.forecast import notebook as nb

    if modelo not in nb.MODEL_NOTEBOOKS:
        _fail(f"modelo desconhecido '{modelo}'. Use: {', '.join(nb.MODEL_NOTEBOOKS)}")
    if not 1 <= horizonte <= 4:
        _fail(f"horizonte deve ser de 1 a 4; recebido {horizonte}")
    bases = None
    if base_runs:
        try:
            bases = json.loads(base_runs)
        except json.JSONDecodeError as exc:
            _fail(f"--base-runs não é JSON válido: {exc}")
        if not isinstance(bases, dict):
            _fail('--base-runs deve ser um objeto JSON {"modelo": "run_id"}')
    try:
        settings = load_settings()
        _ = settings.git_sha  # falha cedo se o commit for desconhecido
    except ConfigError as exc:
        _fail(str(exc))

    import mlflow

    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    nome = f"train-{modelo}-h{horizonte}"
    out_dir = nb.run_dir(pipeline_run) / modelo
    params = nb.model_notebook_params(horizonte, janela, semente, pipeline_run, data_version, fonte, bases)
    typer.echo(f"=== {modelo}, horizonte {horizonte} semana(s) à frente | execução {pipeline_run}")
    typer.echo(
        f"ambiente: {settings.atlas_env} | imagem: {settings.atlas_image_tag} ({settings.git_sha}) | "
        f"MLflow: {settings.mlflow_tracking_uri}"
    )
    t0 = time.perf_counter()
    try:
        pasta = nb.fetch_notebooks(notebook_sha)
        os.environ["ATLAS_NOTEBOOKS_DIR"] = str(pasta)
        if notebook_sha and notebook_sha != nb.LOCAL:
            os.environ["ATLAS_NOTEBOOK_SHA"] = notebook_sha  # vira a tag atlas.notebook_sha da run
        typer.echo(f"notebook: {pasta / modelo / (modelo + '.ipynb')} (versão {notebook_sha})")
        typer.echo(f"parâmetros enviados ao notebook: {params}")
        resultado = nb.run_model_notebook(modelo, params, out_dir, nome, notebook_sha or None)
    except Exception as exc:  # papermill traz a célula que falhou na mensagem
        minutos = (time.perf_counter() - t0) / 60
        erro = f"{type(exc).__name__}: {str(exc)[:4000]}"
        typer.secho(
            f"FALHOU {modelo} h{horizonte} depois de {minutos:.1f} min: {erro}", fg=typer.colors.RED, err=True
        )
        raise typer.Exit(code=1) from exc
    minutos = (time.perf_counter() - t0) / 60
    metricas = resultado.get("metrics") or {}
    typer.echo(f"concluído em {minutos:.1f} min | run do MLflow: {resultado.get('run_id')}")
    typer.echo(f"versão registrada: {resultado.get('model_version') or '(não registrou)'}")
    for chave, valor in sorted(metricas.items()):
        typer.echo(f"  {chave}  {valor:.6g}" if valor is not None else f"  {chave}  -")
    saida = {"run_id": resultado.get("run_id"), "model_version": resultado.get("model_version")}
    typer.echo("ATLAS_RESULT=" + json.dumps({**saida, "metrics": metricas}, default=str))
    if not resultado.get("run_id"):
        _fail("o notebook terminou sem devolver o run_id da run do MLflow")


@app.command()
def promote(
    name: str = typer.Argument(..., help="Nome do modelo registrado (ex.: atlas-example)."),
    version: str = typer.Option(..., "--version", help="Versão a promover."),
    to: str = typer.Option(..., "--to", help="Destino: hml ou prod."),
    by: str = typer.Option(None, "--by", help="Autor da promoção (padrão: usuário do MLflow/sistema)."),
) -> None:
    """Promove uma versão para @hml ou @prod, respeitando a ordem dev → hml → prod."""
    import mlflow

    from atlas_ml.registry import PromotionError
    from atlas_ml.registry import promote as do_promote

    try:
        settings = load_settings()
        mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
        do_promote(name, version, to, actor=by)  # type: ignore[arg-type]
    except (ConfigError, PromotionError) as exc:
        _fail(str(exc))
    typer.echo(f"{name} v{version} → @{to}")


if __name__ == "__main__":
    app()
