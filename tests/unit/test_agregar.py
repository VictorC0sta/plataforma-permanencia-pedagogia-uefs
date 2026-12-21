"""Testes unitários de agregação e supressão primária/secundária (US08)."""

import pandas as pd
import pytest

from etl.agregar import (
    agregar_cruzada,
    agregar_indicadores,
    agregar_plurianual,
    agregar_taxa_acesso,
    agregar_univariada,
    aplicar_supressao,
)
from etl.config import CAMINHOS, LIMIAR_SUPRESSAO
from etl.exportar import validar_tabela_exportacao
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


def test_inferencia_recolapsa_modalidades_antes_da_supressao() -> None:
    linhas = []
    for modalidade, quantidade in (
        ("Cota Indígena", 2),
        ("Cota Quilombola", 2),
        ("Cota Cigano", 2),
        ("Cota Trans/Travesti/Transgênero", 2),
        ("Ampla Concorrência", 6),
    ):
        linhas.extend(
            [
                {
                    "ano_referencia": 2024,
                    "modalidade_ingresso": modalidade,
                    "acao_permanencia": "Auxílio Permanência",
                }
            ]
            * quantidade
        )

    tabelas = agregar_indicadores(df_cruzado=pd.DataFrame(linhas), limiar=5)

    inferencia = tabelas["cruzamento_modalidade_acao_inferencia"].set_index(
        "modalidade_ingresso"
    )
    assert inferencia.loc["Outras cotas", "n"] == 8
    assert bool(inferencia.loc["Outras cotas", "suprimido"]) is False
    assert inferencia.loc["Ampla Concorrência", "n"] == 6


def test_agregar_plurianual_recolapsa_categorias_sem_ano() -> None:
    linhas = []
    for modalidade, acao in (
        ("Ampla Concorrência", "Auxílio Permanência"),
        ("Cota Indígena", "Residência Universitária"),
    ):
        linhas.extend(
            [
                {
                    "ano_referencia": 2024,
                    "modalidade_ingresso": modalidade,
                    "acao_permanencia": acao,
                }
            ]
            * 6
        )

    resultado = agregar_plurianual(
        pd.DataFrame(linhas),
        "modalidade_ingresso",
        "acao_permanencia",
    )

    assert "ano" not in resultado.columns
    assert set(resultado["modalidade_ingresso"]) == {
        "Ampla Concorrência",
        "Cotas",
    }
    assert set(resultado["acao_permanencia"]) == {
        "Demais",
        "Moradia/Alimentação",
    }
    assert set(resultado["n"]) == {6}


def test_agregar_indicadores_gera_tres_tabelas_plurianuais() -> None:
    linhas = []
    for valores in (
        (
            "Ampla Concorrência",
            "Até 1 SM",
            "Parda",
            "Auxílio Permanência",
        ),
        (
            "Cota Indígena",
            "Mais de 1,5 a 3 SM",
            "Branca",
            "Residência Universitária",
        ),
    ):
        linhas.extend(
            [
                {
                    "modalidade_ingresso": valores[0],
                    "faixa_renda_familiar": valores[1],
                    "raca_cor": valores[2],
                    "acao_permanencia": valores[3],
                }
            ]
            * 6
        )

    tabelas = agregar_indicadores(df_cruzado=pd.DataFrame(linhas))

    for nome in (
        "plurianual_modalidade_acao",
        "plurianual_renda_acao",
        "plurianual_raca_acao",
    ):
        assert nome in tabelas
        assert "ano" not in tabelas[nome].columns
        assert set(tabelas[nome]["n"]) == {6}

    assert set(tabelas["plurianual_modalidade_acao"]["modalidade_ingresso"]) == {
        "Ampla Concorrência",
        "Cotas",
    }
    assert set(tabelas["plurianual_renda_acao"]["faixa_renda_familiar"]) == {
        "Até 1,5 SM",
        "Mais de 1,5 SM",
    }
    assert set(tabelas["plurianual_raca_acao"]["raca_cor"]) == {
        "Preta/Parda",
        "Outras",
    }


def test_taxa_acesso_usa_denominador_prograd_e_deduplica_estudantes() -> None:
    df_prograd = pd.DataFrame(
        [
            {
                "id_pseudo": f"id-{i}",
                "ano_ingresso": 2024,
                "modalidade_ingresso": "Ampla Concorrência",
                "faixa_renda_familiar": "Até 1 SM",
                "raca_cor": "Parda",
            }
            for i in range(10)
        ]
    )
    df_prograd = pd.concat([df_prograd, df_prograd.iloc[[0]]], ignore_index=True)

    linhas_cruzadas = []
    for estudante in range(6):
        linhas_cruzadas.append(
            {
                "id_pseudo": f"id-{estudante}",
                "ano_ingresso": 2024,
                "modalidade_ingresso": "Ampla Concorrência",
                "faixa_renda_familiar": "Até 1 SM",
                "raca_cor": "Parda",
                "acao_permanencia": "Auxílio Permanência",
            }
        )
    for estudante in (0, 1, 6, 7, 8):
        linhas_cruzadas.append(
            {
                "id_pseudo": f"id-{estudante}",
                "ano_ingresso": 2024,
                "modalidade_ingresso": "Ampla Concorrência",
                "faixa_renda_familiar": "Até 1 SM",
                "raca_cor": "Parda",
                "acao_permanencia": "Auxílio Emergencial",
            }
        )
    linhas_cruzadas.append(linhas_cruzadas[0].copy())
    df_cruzado = pd.DataFrame(linhas_cruzadas)

    tabelas = agregar_indicadores(df_prograd=df_prograd, df_cruzado=df_cruzado)

    modalidade = tabelas["taxa_acesso_modalidade"].iloc[0]
    assert modalidade["n_grupo"] == 10
    assert modalidade["n"] == 9
    assert modalidade["percentual"] == 90.0

    por_acao = tabelas["taxa_acesso_modalidade_acao"].set_index(
        ["modalidade_ingresso", "acao_permanencia"]
    )
    modalidade_acao = ("Ampla Concorrência", "Auxílio Permanência")
    assert por_acao.loc[modalidade_acao, "n_grupo"] == 10
    assert por_acao.loc[modalidade_acao, "n"] == 6
    assert por_acao.loc[modalidade_acao, "percentual"] == 60.0
    modalidade_emergencial = ("Ampla Concorrência", "Auxílio Emergencial")
    assert por_acao.loc[modalidade_emergencial, "n"] == 5
    assert por_acao.loc[modalidade_emergencial, "percentual"] == 50.0


def test_taxa_acesso_suprime_linha_primaria_secundaria_e_denominador_pequeno() -> None:
    prograd = []
    cruzado = []
    for grupo, total, acessaram, ano in (
        ("Primário", 8, 4, 2024),
        ("Secundário", 10, 6, 2024),
        ("Grupo pequeno", 4, 4, 2025),
    ):
        for i in range(total):
            estudante = f"{grupo}-{i}"
            prograd.append(
                {"id_pseudo": estudante, "ano_ingresso": ano, "grupo": grupo}
            )
            if i < acessaram:
                cruzado.append(
                    {"id_pseudo": estudante, "ano_ingresso": ano, "grupo": grupo}
                )

    resultado = agregar_taxa_acesso(
        pd.DataFrame(cruzado),
        pd.DataFrame(prograd),
        "grupo",
        "ano_ingresso",
        limiar=5,
    )

    assert resultado["suprimido"].all()
    assert resultado[["n_grupo", "n", "percentual"]].isna().all().all()


def test_validar_exportacao_verifica_n_grupo() -> None:
    linha_nao_suprimida = pd.DataFrame(
        {"n": [5], "n_grupo": [4], "percentual": [125.0], "suprimido": [False]}
    )
    with pytest.raises(ValueError, match="n_grupo <"):
        validar_tabela_exportacao(linha_nao_suprimida, "taxa")

    linha_suprimida = pd.DataFrame(
        {"n": [None], "n_grupo": [10], "percentual": [None], "suprimido": [True]}
    )
    with pytest.raises(ValueError, match="n_grupo="):
        validar_tabela_exportacao(linha_suprimida, "taxa")
