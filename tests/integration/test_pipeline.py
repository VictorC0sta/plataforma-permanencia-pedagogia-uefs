"""Testes de integração ponta a ponta e idempotência do pipeline ETL (US09)."""

import json
import logging
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

import etl.pipeline as pipeline_mod
from etl.config import ANOS_ATIVOS, CAMINHOS
from etl.pipeline import criar_parser, executar_pipeline, main

pytestmark = pytest.mark.integration


def test_pipeline_completo_sinteticos_e_log_estruturado(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setenv("PSEUDO_KEY", "chave-integracao-sinteticos")
    dir_interim = tmp_path / "interim"
    dir_processed = tmp_path / "processed"
    dir_public = tmp_path / "public_data"

    caplog.set_level(logging.INFO, logger="etl.pipeline")

    registros = []
    for ano in ANOS_ATIVOS:
        reg = executar_pipeline(
            ano,
            dir_entrada=CAMINHOS.data_synthetic,
            dir_interim=dir_interim,
            dir_processed=dir_processed,
            dir_public=dir_public,
            exportar=(ano == ANOS_ATIVOS[-1]),
        )
        registros.append(reg)

    assert len(registros) == len(ANOS_ATIVOS)
    for ano, reg in zip(ANOS_ATIVOS, registros, strict=True):
        assert reg.ano == ano
        assert reg.linhas_prograd == 120
        assert reg.linhas_propaae == 60
        assert reg.linhas_total == 180
        assert reg.versao_esquema
        assert reg.timestamp

        part_prograd = dir_processed / "prograd" / f"ano={ano}" / "dados.parquet"
        part_propaae = dir_processed / "propaae" / f"ano={ano}" / "dados.parquet"
        assert part_prograd.exists()
        assert part_propaae.exists()

        df_p = pd.read_parquet(part_prograd)
        df_a = pd.read_parquet(part_propaae)
        assert len(df_p) == 120
        assert len(df_a) == 60
        assert "matricula" not in df_p.columns
        assert "nome" not in df_p.columns
        assert "matricula" not in df_a.columns
        assert "nome" not in df_a.columns

    logs_json = [json.loads(rec.message) for rec in caplog.records]
    assert len(logs_json) == len(ANOS_ATIVOS)
    for ano, log_item in zip(ANOS_ATIVOS, logs_json, strict=True):
        assert log_item["ano"] == ano
        assert log_item["linhas_total"] == 180
        assert log_item["versao_esquema"]
        assert log_item["timestamp"]
        assert "registros_veteranos_sem_par" in log_item

    manifesto = json.loads((dir_public / "manifesto.json").read_text(encoding="utf-8"))
    assert manifesto["anos_disponiveis"] == sorted(ANOS_ATIVOS)
    assert "cruzamento_modalidade_acao" in manifesto["tabelas"]


def test_idempotencia_duas_execucoes_mesmo_ano_sem_duplicar(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PSEUDO_KEY", "chave-idempotencia")
    dir_interim = tmp_path / "interim"
    dir_processed = tmp_path / "processed"
    dir_public = tmp_path / "public_data"

    executar_pipeline(
        2024,
        dir_entrada=CAMINHOS.data_synthetic,
        dir_interim=dir_interim,
        dir_processed=dir_processed,
        dir_public=dir_public,
        exportar=True,
    )
    prograd_1 = pd.read_parquet(dir_processed / "prograd" / "ano=2024" / "dados.parquet")
    propaae_1 = pd.read_parquet(dir_processed / "propaae" / "ano=2024" / "dados.parquet")
    export_1 = json.loads(
        (dir_public / "prograd_modalidade_ingresso.json").read_text(encoding="utf-8")
    )["dados"]

    executar_pipeline(
        2024,
        dir_entrada=CAMINHOS.data_synthetic,
        dir_interim=dir_interim,
        dir_processed=dir_processed,
        dir_public=dir_public,
        exportar=True,
    )
    prograd_2 = pd.read_parquet(dir_processed / "prograd" / "ano=2024" / "dados.parquet")
    propaae_2 = pd.read_parquet(dir_processed / "propaae" / "ano=2024" / "dados.parquet")
    export_2 = json.loads(
        (dir_public / "prograd_modalidade_ingresso.json").read_text(encoding="utf-8")
    )["dados"]

    pd.testing.assert_frame_equal(prograd_1, prograd_2)
    pd.testing.assert_frame_equal(propaae_1, propaae_2)
    assert export_1 == export_2


def test_falha_limpa_sem_gravacao_parcial_quando_arquivo_nao_existe(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PSEUDO_KEY", "chave-falha-limpa")
    dir_entrada = tmp_path / "entrada"
    dir_entrada.mkdir(parents=True, exist_ok=True)
    dir_interim = tmp_path / "interim"
    dir_processed = tmp_path / "processed"
    dir_public = tmp_path / "public_data"

    # Cria apenas PROGRAD de 2024 sem PROPAAE para garantir atomicidade entre fontes.
    conteudo_prograd = (CAMINHOS.data_synthetic / "prograd_2024.csv").read_text(encoding="utf-8")
    (dir_entrada / "prograd_2024.csv").write_text(conteudo_prograd, encoding="utf-8")

    with pytest.raises(FileNotFoundError, match="PROPAAE"):
        executar_pipeline(
            2024,
            dir_entrada=dir_entrada,
            dir_interim=dir_interim,
            dir_processed=dir_processed,
            dir_public=dir_public,
            exportar=True,
        )

    assert not dir_interim.exists() or not list(dir_interim.rglob("*"))
    assert not dir_processed.exists() or not list(dir_processed.rglob("*"))
    assert not dir_public.exists() or not list(dir_public.rglob("*"))

    with pytest.raises(FileNotFoundError, match="2099"):
        executar_pipeline(
            2099,
            dir_entrada=CAMINHOS.data_synthetic,
            dir_interim=dir_interim,
            dir_processed=dir_processed,
            dir_public=dir_public,
            exportar=True,
        )


def test_cli_pipeline_aceita_dir_entrada_e_exportar(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PSEUDO_KEY", "chave-cli")
    caminhos_teste = replace(
        CAMINHOS,
        data_interim=tmp_path / "interim",
        data_processed=tmp_path / "processed",
        public_data=tmp_path / "public_data",
    )
    monkeypatch.setattr(pipeline_mod, "CAMINHOS", caminhos_teste)

    parser = criar_parser()
    args = parser.parse_args(
        ["--ano", "2024", "--dir-entrada", str(CAMINHOS.data_synthetic), "--exportar"]
    )
    assert args.ano == 2024
    assert args.dir_entrada == CAMINHOS.data_synthetic
    assert args.exportar is True

    codigo = main(
        ["--ano", "2024", "--dir-entrada", str(CAMINHOS.data_synthetic), "--exportar"]
    )
    assert codigo == 0
    assert (caminhos_teste.data_processed / "prograd" / "ano=2024" / "dados.parquet").exists()
    assert (caminhos_teste.public_data / "manifesto.json").exists()
