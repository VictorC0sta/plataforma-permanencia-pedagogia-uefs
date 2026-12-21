"""Testes unitários do cruzamento PROGRAD × PROPAAE e modo agregado (US10)."""

import pandas as pd
import pytest

from etl.config import CAMINHOS
from etl.cruzar import cruzar_bases
from etl.padronizar import padronizar_dados
from etl.pseudonimizar import pseudonimizar

pytestmark = pytest.mark.unit


def test_cruzamento_por_id_pseudo_sinteticos_com_taxa_correspondencia(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PSEUDO_KEY", "chave-teste-cruzamento")
    df_prograd = pseudonimizar(
        padronizar_dados(2024, "PROGRAD", diretorio_entrada=CAMINHOS.data_synthetic)
    )
    df_propaae = pseudonimizar(
        padronizar_dados(2024, "PROPAAE", diretorio_entrada=CAMINHOS.data_synthetic)
    )

    resultado = cruzar_bases(df_prograd, df_propaae)

    assert resultado.metricas.modo == "individual"
    assert resultado.metricas.total_prograd == len(df_prograd)
    assert resultado.metricas.total_propaae == len(df_propaae)
    assert resultado.metricas.registros_pareados == 48
    assert resultado.metricas.registros_sem_par_propaae == 12
    assert resultado.metricas.registros_veteranos_sem_par == 12
    assert resultado.metricas.taxa_correspondencia == pytest.approx(0.80, abs=0.02)
    assert resultado.metricas.total_sem_par == (
        resultado.metricas.registros_sem_par_propaae
        + resultado.metricas.registros_sem_par_prograd
    )
    assert len(resultado.dados) == resultado.metricas.registros_pareados
    assert "modalidade_ingresso" in resultado.dados.columns
    assert "acao_permanencia" in resultado.dados.columns


def test_fallback_automatico_para_modo_agregado_sem_id_pseudo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PSEUDO_KEY", "chave-teste-agregado")
    df_prograd = pseudonimizar(
        padronizar_dados(2024, "PROGRAD", diretorio_entrada=CAMINHOS.data_synthetic)
    )
    df_propaae_agregada = pd.DataFrame(
        {
            "ano_referencia": [2024, 2024, 2024],
            "acao_permanencia": [
                "Auxílio Moradia",
                "Alimentação / Bandejão",
                "Auxílio-Creche",
            ],
            "n": [15, 22, 3],
        }
    )

    resultado = cruzar_bases(df_prograd, df_propaae_agregada, limiar_supressao=5)

    assert resultado.metricas.modo == "agregado"
    assert resultado.metricas.registros_pareados == 0
    assert resultado.metricas.registros_veteranos_sem_par == 40
    assert resultado.metricas.taxa_correspondencia == 0.0
    assert resultado.metricas.total_propaae == 40
    assert "propaae_acao_permanencia" in resultado.tabelas_agregadas
    assert "prograd_modalidade_ingresso" in resultado.tabelas_agregadas

    tab_propaae = resultado.tabelas_agregadas["propaae_acao_permanencia"]
    suprimidos = tab_propaae[tab_propaae["suprimido"]]
    assert len(suprimidos) == 2
    assert all(val is None for val in suprimidos["n"])


def test_cruzamento_rejeita_dados_nao_pseudonimizados() -> None:
    df_prograd = pd.DataFrame(
        {
            "matricula": ["202410001"],
            "modalidade_ingresso": ["Ampla Concorrência"],
        }
    )
    df_propaae = pd.DataFrame(
        {
            "id_pseudo": ["abc"],
            "acao_permanencia": ["Auxílio Moradia"],
        }
    )

    with pytest.raises(ValueError, match="privacidade"):
        cruzar_bases(df_prograd, df_propaae)
