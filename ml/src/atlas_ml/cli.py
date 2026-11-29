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


# ordem do treino de um horizonte: as bases do ensemble (catboost, svr, lstm) antes dele
ORDEM_TODOS = ("baseline_bayes", "chronos", "catboost", "svr", "lstm", "ensemble")
BASES_ENSEMBLE = ("catboost", "svr", "lstm")


def horizontes_da_tarefa(pedidos: list[int], indice: str | None, total: str | None) -> list[int]:
    """Horizontes que esta tarefa treina.

    Num Cloud Run Job com várias tarefas (CLOUD_RUN_TASK_COUNT > 1), cada tarefa fica com um horizonte
    (o de posição CLOUD_RUN_TASK_INDEX); tarefa sobrando não treina nada. Com uma tarefa, todos.
    """
    if total and int(total) > 1:
        i = int(indice or 0)
        return [pedidos[i]] if i < len(pedidos) else []
    return list(pedidos)


@app.command("treinar-todos")
def treinar_todos(
    pipeline_run: str = typer.Option(..., "--pipeline-run", help="Execução (tag atlas.pipeline_run)."),
    horizontes: str = typer.Option("1,2,3,4", "--horizontes", help="Horizontes, separados por vírgula."),
    modelos: str = typer.Option(",".join(ORDEM_TODOS), "--modelos", help="Modelos, separados por vírgula."),
    janela: int = typer.Option(12, "--janela", help="Semanas de histórico."),
    semente: int = typer.Option(42, "--semente"),
    data_version: str = typer.Option("", "--data-version", help="Versão da gold esperada (tabela@data)."),
    notebook_sha: str = typer.Option(
        "local", "--notebook-sha", help="Commit dos notebooks; 'local' usa a cópia da imagem."
    ),
    fonte: str = typer.Option("", "--fonte", help="Tabela projeto.dataset.tabela no lugar da gold."),
    saida_gcs: str = typer.Option(
        "",
        "--saida-gcs",
        envvar="ATLAS_NOTEBOOKS_GCS",
        help="gs://bucket/prefixo onde ficam os notebooks executados (<execução>/h<h>/<modelo>.ipynb).",
    ),
) -> None:
    """Treina todos os modelos nos horizontes pedidos, executando o notebook de cada um (Cloud Run Job).

    O ensemble usa as runs de CatBoost, SVR e LSTM desta mesma execução e horizonte. A falha de um
    modelo não interrompe os outros (o ensemble só é pulado sem nenhuma base); o código de saída é 1
    se algum falhou. Cada notebook executado (inclusive o que falhou, até a célula do erro) vai para
    `--saida-gcs`, além do artefato `notebook/` da run no MLflow. Com várias tarefas no Job, cada uma
    treina um horizonte. A última linha é `ATLAS_RESULT=<json>` com o resumo.
    """
    import json
    import tempfile
    import time

    from atlas_ml.forecast import gcs
    from atlas_ml.forecast import notebook as nb

    try:
        pedidos = sorted({int(h) for h in horizontes.split(",") if h.strip()})
    except ValueError:
        _fail(f"--horizontes deve ser uma lista de números; recebido {horizontes!r}")
    if not pedidos or any(not 1 <= h <= 4 for h in pedidos):
        _fail(f"--horizontes deve ter valores de 1 a 4; recebido {horizontes!r}")
    lista = [m.strip() for m in modelos.split(",") if m.strip()]
    desconhecidos = [m for m in lista if m not in nb.MODEL_NOTEBOOKS]
    if not lista or desconhecidos:
        _fail(f"modelo(s) desconhecido(s) {desconhecidos or lista}. Use: {', '.join(nb.MODEL_NOTEBOOKS)}")
    lista = [m for m in ORDEM_TODOS if m in lista]
    if saida_gcs:
        try:
            gcs.parse_gs(saida_gcs)
        except ValueError as exc:
            _fail(str(exc))
    meus = horizontes_da_tarefa(
        pedidos, os.environ.get("CLOUD_RUN_TASK_INDEX"), os.environ.get("CLOUD_RUN_TASK_COUNT")
    )
    if not meus:
        typer.echo(f"tarefa {os.environ.get('CLOUD_RUN_TASK_INDEX')}: nenhum horizonte para treinar")
        return
    try:
        settings = load_settings()
        _ = settings.git_sha  # falha cedo se o commit for desconhecido
    except ConfigError as exc:
        _fail(str(exc))

    import mlflow

    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    pasta = nb.fetch_notebooks(notebook_sha)
    os.environ["ATLAS_NOTEBOOKS_DIR"] = str(pasta)
    if notebook_sha and notebook_sha != nb.LOCAL:
        os.environ["ATLAS_NOTEBOOK_SHA"] = notebook_sha  # vira a tag atlas.notebook_sha das runs
    typer.echo(
        f"=== execução {pipeline_run} | horizontes {meus} | modelos {lista} | notebooks {notebook_sha}\n"
        f"ambiente: {settings.atlas_env} | imagem: {settings.atlas_image_tag} ({settings.git_sha}) | "
        f"MLflow: {settings.mlflow_tracking_uri} | notebooks executados: {saida_gcs or '(só no MLflow)'}"
    )
    destino = gcs.join_gs(saida_gcs, nb.run_dir(pipeline_run).name) if saida_gcs else ""
    resumo: list[dict] = []
    inicio = time.perf_counter()
    for h in meus:
        bases: dict[str, str] = {}
        for modelo in lista:
            linha: dict = {"modelo": modelo, "horizonte": h}
            if modelo == "ensemble" and not bases:
                linha.update(status="pulado", erro="nenhuma base (catboost, svr, lstm) concluiu")
                typer.secho(f"PULADO ensemble h{h}: {linha['erro']}", fg=typer.colors.YELLOW, err=True)
                resumo.append(linha)
                continue
            nome = f"train-{modelo}-h{h}"
            out_dir = nb.run_dir(pipeline_run) / modelo
            params = nb.model_notebook_params(
                h, janela, semente, pipeline_run, data_version, fonte, bases if modelo == "ensemble" else None
            )
            typer.echo(f"\n=== {modelo}, horizonte {h} | parâmetros: {params}")
            t0 = time.perf_counter()
            try:
                resultado = nb.run_model_notebook(modelo, params, out_dir, nome, notebook_sha or None)
                if not resultado.get("run_id"):
                    raise RuntimeError("o notebook terminou sem devolver o run_id da run do MLflow")
                linha.update(
                    status="ok",
                    run_id=resultado["run_id"],
                    model_version=resultado.get("model_version"),
                    metrics=resultado.get("metrics") or {},
                )
                if modelo in BASES_ENSEMBLE:
                    bases[modelo] = resultado["run_id"]
            except Exception as exc:  # papermill traz a célula que falhou na mensagem
                linha.update(status="falhou", erro=f"{type(exc).__name__}: {str(exc)[:4000]}")
            linha["segundos"] = round(time.perf_counter() - t0)
            executado = out_dir / f"{nome}.ipynb"
            if destino and executado.is_file():
                try:
                    linha["notebook_gcs"] = gcs.upload(
                        executado, gcs.join_gs(destino, f"h{h}", f"{modelo}.ipynb")
                    )
                except Exception as exc:
                    typer.secho(f"AVISO: notebook de {modelo} h{h} não foi ao bucket: {exc}", err=True)
            if linha["status"] == "ok":
                nrmse = linha["metrics"].get("test_nrmse_mean")
                versao = linha.get("model_version") or "-"
                typer.echo(
                    f"concluído {modelo} h{h} em {linha['segundos'] / 60:.1f} min | run {linha['run_id']} | "
                    f"versão {versao} | NRMSE {nrmse if nrmse is not None else '-'}"
                )
            else:
                typer.secho(
                    f"FALHOU {modelo} h{h} depois de {linha['segundos'] / 60:.1f} min: {linha['erro']}",
                    fg=typer.colors.RED,
                    err=True,
                )
            resumo.append(linha)
        if destino:
            with tempfile.TemporaryDirectory() as tmp:
                arq = os.path.join(tmp, "resumo.json")
                with open(arq, "w", encoding="utf-8") as f:
                    json.dump(
                        [r for r in resumo if r["horizonte"] == h],
                        f,
                        ensure_ascii=False,
                        indent=2,
                        default=str,
                    )
                try:
                    gcs.upload(arq, gcs.join_gs(destino, f"h{h}", "resumo.json"))
                except Exception as exc:
                    typer.secho(f"AVISO: resumo do horizonte {h} não foi ao bucket: {exc}", err=True)
    falhas = [f"{r['modelo']}-h{r['horizonte']}" for r in resumo if r["status"] != "ok"]
    minutos = (time.perf_counter() - inicio) / 60
    typer.echo(f"\n=== fim: {len(resumo) - len(falhas)}/{len(resumo)} ok em {minutos:.1f} min")
    for r in resumo:
        typer.echo(
            f"  {r['modelo']:<15} h{r['horizonte']}  {r['status']:<7} {r.get('segundos', 0) / 60:5.1f} min"
        )
    typer.echo("ATLAS_RESULT=" + json.dumps({"pipeline_run": pipeline_run, "treinos": resumo}, default=str))
    if falhas:
        _fail(f"treinos sem sucesso: {', '.join(falhas)}")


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
