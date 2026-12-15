"""Testes unitários de agregação e supressão primária/secundária (US08)."""

import pandas as pd
import pytest

from etl.agregar import (
    agregar_cruzada,
    agregar_indicadores,
    agregar_univariada,
    aplicar_supressao,
)
from etl.config import CAMINHOS, LIMIAR_SUPRESSAO
from etl.padronizar import padronizar_dados
from etl.pseudonimizar import pseudonimizar

pytestmark = pytest.mark.unit


def test_limiar_primario_cinco_passa_e_quatro_suprime() -> None:
    df_contagem = pd.DataFrame(
        {
            "categoria": ["A", "B", "C", "D"],
            "n": [0, 4, 5, 12],
        }
    )

    resultado = aplicar_supressao(df_contagem, limiar=LIMIAR_SUPRESSAO)
    por_cat = resultado.set_index("categoria")

    assert por_cat.loc["A", "n"] == 0
    assert bool(por_cat.loc["A", "suprimido"]) is False

    assert por_cat.loc["B", "n"] is None
    assert bool(por_cat.loc["B", "suprimido"]) is True

    # Com uma única célula primária suprimida (B=4), C=5 é a segunda menor não-nula.
    assert por_cat.loc["C", "n"] is None
    assert bool(por_cat.loc["C", "suprimido"]) is True

    assert por_cat.loc["D", "n"] == 12
    assert bool(por_cat.loc["D", "suprimido"]) is False


def test_cinco_passa_quando_nao_e_alvo_de_supressao_secundaria() -> None:
    df_contagem = pd.DataFrame(
        {
            "categoria": ["A", "B", "C", "D"],
            "n": [2, 4, 5, 19],
        }
    )

    resultado = aplicar_supressao(df_contagem, limiar=5)
    por_cat = resultado.set_index("categoria")

    assert bool(por_cat.loc["A", "suprimido"]) is True
    assert bool(por_cat.loc["B", "suprimido"]) is True
    assert por_cat.loc["C", "n"] == 5
    assert bool(por_cat.loc["C", "suprimido"]) is False
    assert por_cat.loc["D", "n"] == 19
    assert bool(por_cat.loc["D", "suprimido"]) is False


def test_supressao_secundaria_univariada_impede_recuperacao_pelo_total() -> None:
    linhas = (
        [{"ano": 2024, "raca_cor": "Indígena"}] * 4
        + [{"ano": 2024, "raca_cor": "Amarela"}] * 7
        + [{"ano": 2024, "raca_cor": "Branca"}] * 20
        + [{"ano": 2024, "raca_cor": "Parda"}] * 69
    )
    df = pd.DataFrame(linhas)

    agregado = agregar_univariada(df, "raca_cor", col_ano="ano", limiar=5)
    suprimidos = agregado[agregado["suprimido"]]
    visiveis = agregado[~agregado["suprimido"]]

    assert len(suprimidos) == 2
    assert set(suprimidos["categoria"]) == {"Indígena", "Amarela"}
    assert all(val is None for val in suprimidos["n"])
    assert all(val is None for val in suprimidos["percentual"])

    total_real = len(df)
    soma_visiveis = int(visiveis["n"].sum())
    assert total_real - soma_visiveis == 11


def test_supressao_secundaria_em_tabela_cruzada_protege_linhas_e_colunas() -> None:
    linhas = (
        [{"mod": "A", "acao": "X"}] * 3
        + [{"mod": "A", "acao": "Y"}] * 10
        + [{"mod": "B", "acao": "X"}] * 20
        + [{"mod": "B", "acao": "Y"}] * 30
    )
    df = pd.DataFrame(linhas)

    cruzada = agregar_cruzada(df, "mod", "acao", limiar=5)

    for _, grupo_linha in cruzada.groupby("mod"):
        qtd_sup = int(grupo_linha["suprimido"].sum())
        assert qtd_sup != 1

    for _, grupo_col in cruzada.groupby("acao"):
        qtd_sup = int(grupo_col["suprimido"].sum())
        assert qtd_sup != 1


def test_agregar_indicadores_sinteticos_sem_celulas_pequenas(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PSEUDO_KEY", "chave-teste-agregar")
    df_prograd = pseudonimizar(
        padronizar_dados(2024, "PROGRAD", diretorio_entrada=CAMINHOS.data_synthetic)
    )
    df_propaae = pseudonimizar(
        padronizar_dados(2024, "PROPAAE", diretorio_entrada=CAMINHOS.data_synthetic)
    )

    tabelas = agregar_indicadores(df_prograd=df_prograd, df_propaae=df_propaae)
    assert "prograd_modalidade_ingresso" in tabelas
    assert "propaae_acao_permanencia" in tabelas

    for tabela in tabelas.values():
        assert "matricula" not in tabela.columns
        assert "id_pseudo" not in tabela.columns
        valores_visiveis = tabela.loc[~tabela["suprimido"], "n"]
        assert all(val == 0 or val >= LIMIAR_SUPRESSAO for val in valores_visiveis)
