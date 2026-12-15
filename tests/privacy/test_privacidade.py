"""Testes bloqueantes de privacidade e exportação segura (US11)."""

import json
from pathlib import Path

import pandas as pd
import pytest

from etl.config import ANOS_ATIVOS, CAMINHOS, LIMIAR_SUPRESSAO
from etl.exportar import exportar_agregados
from etl.pipeline import executar_pipeline

pytestmark = pytest.mark.privacy

COLUNAS_PROIBIDAS = frozenset({"matricula", "nome", "id_pseudo"})


def _inspecionar_diretorio_exportado(diretorio: Path) -> tuple[int, int]:
    """Verifica todos os JSONs e CSVs quanto a PII e células 0 < n < LIMIAR_SUPRESSAO."""
    arquivos_json = sorted(diretorio.glob("*.json"))
    arquivos_csv = sorted(diretorio.glob("*.csv"))

    for caminho_json in arquivos_json:
        conteudo = json.loads(caminho_json.read_text(encoding="utf-8"))
        if not isinstance(conteudo, dict) or "dados" not in conteudo:
            continue

        registros = conteudo["dados"]
        assert isinstance(registros, list), f"Estrutura inválida em {caminho_json}."
        for registro in registros:
            chaves = {str(k).strip().lower() for k in registro}
            proibidas = chaves & COLUNAS_PROIBIDAS
            assert not proibidas, f"Colunas proibidas em {caminho_json}: {proibidas}."

            if registro.get("suprimido") is True:
                assert registro.get("n") is None, f"Célula suprimida exposta em {caminho_json}."
                assert registro.get("percentual") is None

            valor_n = registro.get("n")
            if valor_n is not None:
                assert not (0 < int(valor_n) < LIMIAR_SUPRESSAO), (
                    f"Célula pequena (n={valor_n}) encontrada em {caminho_json}."
                )

    for caminho_csv in arquivos_csv:
        df = pd.read_csv(caminho_csv)
        colunas = {str(col).strip().lower() for col in df.columns}
        proibidas = colunas & COLUNAS_PROIBIDAS
        assert not proibidas, f"Colunas proibidas em {caminho_csv}: {proibidas}."

        if "n" in df.columns:
            for val in df["n"].dropna():
                assert not (0 < float(val) < LIMIAR_SUPRESSAO), (
                    f"Célula pequena (n={val}) encontrada em {caminho_csv}."
                )

    return len(arquivos_json), len(arquivos_csv)


def test_exportacao_sintetica_e_public_data_sem_pii_nem_celulas_pequenas(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PSEUDO_KEY", "chave-privacidade-sinteticos")
    dir_interim = tmp_path / "interim"
    dir_processed = tmp_path / "processed"
    dir_public = tmp_path / "public_data"

    for ano in ANOS_ATIVOS:
        executar_pipeline(
            ano,
            dir_entrada=CAMINHOS.data_synthetic,
            dir_interim=dir_interim,
            dir_processed=dir_processed,
            dir_public=dir_public,
            exportar=(ano == ANOS_ATIVOS[-1]),
        )

    qtd_json, qtd_csv = _inspecionar_diretorio_exportado(dir_public)
    assert qtd_json >= 2
    assert qtd_csv >= 1

    manifesto = json.loads((dir_public / "manifesto.json").read_text(encoding="utf-8"))
    assert manifesto["versao_esquema"]
    assert manifesto["data_geracao"]
    assert manifesto["limiar_supressao"] == LIMIAR_SUPRESSAO
    assert manifesto["anos_disponiveis"] == sorted(ANOS_ATIVOS)

    exemplo_json = json.loads(
        (dir_public / "prograd_modalidade_ingresso.json").read_text(encoding="utf-8")
    )
    metadados = exemplo_json["metadados"]
    assert metadados["versao_esquema"] == manifesto["versao_esquema"]
    assert metadados["data_geracao"]
    assert metadados["limiar_supressao"] == LIMIAR_SUPRESSAO
    assert metadados["anos_disponiveis"] == sorted(ANOS_ATIVOS)

    if CAMINHOS.public_data.exists():
        tem_exports_reais = any(CAMINHOS.public_data.glob("*.json")) or any(
            CAMINHOS.public_data.glob("*.csv")
        )
        if tem_exports_reais:
            _inspecionar_diretorio_exportado(CAMINHOS.public_data)


@pytest.mark.parametrize("coluna_proibida", ["matricula", "nome", "id_pseudo"])
def test_bloqueio_defensivo_rejeita_colunas_identificadoras(
    tmp_path: Path,
    coluna_proibida: str,
) -> None:
    df_invalido = pd.DataFrame(
        {
            coluna_proibida: ["valor_1"],
            "categoria": ["Ampla Concorrência"],
            "n": [15],
            "suprimido": [False],
        }
    )

    with pytest.raises(ValueError, match=coluna_proibida):
        exportar_agregados(
            {"tabela_invalida": df_invalido},
            diretorio_saida=tmp_path,
        )

    assert not list(tmp_path.glob("*"))


def test_bloqueio_defensivo_rejeita_celula_abaixo_do_limiar(tmp_path: Path) -> None:
    df_celula_pequena = pd.DataFrame(
        {
            "ano": [2024, 2024],
            "categoria": ["Ampla Concorrência", "Cota PcD"],
            "n": [25, 4],
            "suprimido": [False, False],
        }
    )

    with pytest.raises(ValueError, match="0 < n < 5"):
        exportar_agregados(
            {"tabela_insegura": df_celula_pequena},
            diretorio_saida=tmp_path,
        )

    assert not list(tmp_path.glob("*"))


def test_bloqueio_defensivo_rejeita_suprimido_com_n_preenchido(tmp_path: Path) -> None:
    df_vazado = pd.DataFrame(
        {
            "ano": [2024],
            "categoria": ["Cota PcD"],
            "n": [3],
            "suprimido": [True],
        }
    )

    with pytest.raises(ValueError, match="suprimida"):
        exportar_agregados(
            {"tabela_vazada": df_vazado},
            diretorio_saida=tmp_path,
        )

    assert not list(tmp_path.glob("*"))
