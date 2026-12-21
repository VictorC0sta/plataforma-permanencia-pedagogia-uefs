"""Testes unitários de validação de esquema e geração de relatório (US07)."""

import numpy as np
import pandas as pd
import pytest

from etl.config import ANOS_ATIVOS, CAMINHOS
from etl.padronizar import padronizar_dados
from etl.pseudonimizar import pseudonimizar
from etl.validar import ErroValidacao, validar_dados

pytestmark = pytest.mark.unit


def _df_propaae_valido() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id_pseudo": ["a" * 64, "b" * 64, "c" * 64],
            "ano_referencia": [2024, 2024, 2024],
            "acao_permanencia": [
                "Residência Universitária",
                "Restaurante Universitário",
                "Auxílio Permanência",
            ],
            "status_beneficio": ["Ativo", "Concluído", "Suspenso"],
        }
    )


def test_aprovacao_dataframe_valido_e_fluxo_sintetico(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    relatorio_simples = validar_dados(_df_propaae_valido(), fonte="PROPAAE")
    assert relatorio_simples.valido is True
    assert relatorio_simples.erros_bloqueantes == ()
    assert relatorio_simples.avisos == ()
    assert "APROVADO" in relatorio_simples.formatar()

    monkeypatch.setenv("PSEUDO_KEY", "chave-validacao-sinteticos")
    for ano in ANOS_ATIVOS:
        for fonte in ("PROGRAD", "PROPAAE"):
            df_pad = padronizar_dados(
                ano=ano,
                fonte=fonte,
                diretorio_entrada=CAMINHOS.data_synthetic,
            )
            df_pseudo = pseudonimizar(df_pad)
            relatorio = validar_dados(df_pseudo, fonte=fonte)
            assert relatorio.valido is True
            assert relatorio.erros_bloqueantes == ()


def test_valor_fora_das_categorias_gera_erro_bloqueante_com_variavel_e_linha() -> None:
    df = _df_propaae_valido()
    df.loc[1, "acao_permanencia"] = "Auxílio Inexistente"

    relatorio = validar_dados(df, fonte="PROPAAE")
    texto = relatorio.formatar()

    assert relatorio.valido is False
    assert len(relatorio.erros_bloqueantes) == 1
    erro = relatorio.erros_bloqueantes[0]
    assert erro.variavel == "acao_permanencia"
    assert erro.linha == 1
    assert "Auxílio Inexistente" in erro.motivo

    assert "REPROVADO" in texto
    assert "acao_permanencia" in texto
    assert "linha 1" in texto
    assert "Erros bloqueantes (1)" in texto

    with pytest.raises(ErroValidacao, match="acao_permanencia"):
        validar_dados(df, fonte="PROPAAE", levantar_erro=True)


def test_coluna_obrigatoria_ausente_e_tipo_invalido_sao_bloqueantes() -> None:
    df_sem_coluna = _df_propaae_valido().drop(columns=["acao_permanencia"])
    rel_sem_col = validar_dados(df_sem_coluna, fonte="PROPAAE")
    assert rel_sem_col.valido is False
    assert any(err.variavel == "acao_permanencia" for err in rel_sem_col.erros_bloqueantes)

    df_tipo_invalido = _df_propaae_valido()
    df_tipo_invalido["ano_referencia"] = pd.Series(["2024", "invalido", "2024"], dtype="object")
    rel_tipo = validar_dados(df_tipo_invalido, fonte="PROPAAE")
    assert rel_tipo.valido is False
    assert any(err.variavel == "ano_referencia" for err in rel_tipo.erros_bloqueantes)


def test_separa_avisos_de_coluna_extra_e_nulos_acima_do_esperado() -> None:
    df = _df_propaae_valido()
    df["coluna_extra_nao_mapeada"] = ["x", "y", "z"]
    df["status_beneficio"] = pd.Series([np.nan, np.nan, "Ativo"], dtype="object")

    relatorio = validar_dados(df, fonte="PROPAAE", limiar_nulos=0.20)
    assert relatorio.valido is True
    assert relatorio.erros_bloqueantes == ()
    assert len(relatorio.avisos) == 2

    variaveis_avisos = {aviso.variavel for aviso in relatorio.avisos}
    assert variaveis_avisos == {"coluna_extra_nao_mapeada", "status_beneficio"}
    texto = relatorio.formatar()
    assert "Avisos (2)" in texto
    assert "coluna_extra_nao_mapeada" in texto
    assert "status_beneficio" in texto


def test_reprova_se_matricula_ou_nome_persistirem_apos_pseudonimizacao() -> None:
    df = _df_propaae_valido()
    df["matricula"] = ["202410001", "202410002", "202410003"]

    relatorio = validar_dados(df, fonte="PROPAAE", pseudonimizado=True)
    assert relatorio.valido is False
    assert any(err.variavel == "matricula" for err in relatorio.erros_bloqueantes)
