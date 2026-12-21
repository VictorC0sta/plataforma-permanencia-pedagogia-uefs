"""Testes unitários de extração e padronização por ano (US05)."""

from pathlib import Path

import pandas as pd
import pytest

from etl.config import ANOS_ATIVOS, CAMINHOS
from etl.padronizar import padronizar_dados
from etl.schema import get_schema_prograd, get_schema_propaae, validar_schema

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("fonte", ["PROGRAD", "PROPAAE"])
def test_padronizacao_tres_anos_sinteticos_para_mesmo_schema(fonte: str) -> None:
    schema_esperado = (
        get_schema_prograd() if fonte == "PROGRAD" else get_schema_propaae()
    )
    colunas_esperadas = set(schema_esperado.columns.keys())

    colunas_por_ano: list[set[str]] = []
    for ano in ANOS_ATIVOS:
        df_pad = padronizar_dados(
            ano=ano,
            fonte=fonte,
            diretorio_entrada=CAMINHOS.data_synthetic,
        )
        assert set(df_pad.columns) == colunas_esperadas
        colunas_por_ano.append(set(df_pad.columns))
        validado = validar_schema(df_pad, fonte=fonte)
        assert len(validado) == len(df_pad)

    assert all(cols == colunas_por_ano[0] for cols in colunas_por_ano)


def test_padronizacao_leitura_xlsx(tmp_path: Path) -> None:
    df_bruto = pd.DataFrame(
        {
            "Num_Matricula": ["202410001", "202410002"],
            "Ano_Ref": [2024, 2024],
            "Tipo_Auxilio_Permanencia": [
                "residencia universitaria",
                "restaurante universitario",
            ],
            "Situacao_Beneficio": ["ATIVO", "Concluido"],
        }
    )
    caminho_xlsx = tmp_path / "propaae_2024.xlsx"
    df_bruto.to_excel(caminho_xlsx, index=False)

    df_pad = padronizar_dados(ano=2024, fonte="PROPAAE", diretorio_entrada=tmp_path)
    assert list(df_pad["acao_permanencia"]) == [
        "Residência Universitária",
        "Restaurante Universitário",
    ]
    assert list(df_pad["status_beneficio"]) == ["Ativo", "Concluído"]
    assert df_pad["matricula"].tolist() == ["202410001", "202410002"]
    validar_schema(df_pad, fonte="PROPAAE")


def test_erro_claro_para_arquivo_inexistente(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="2024"):
        padronizar_dados(ano=2024, fonte="PROGRAD", diretorio_entrada=tmp_path)


def test_erro_claro_para_codificacao_invalida_csv(tmp_path: Path) -> None:
    arquivo_invalido = tmp_path / "propaae_2024.csv"
    conteudo_latin1 = (
        "Num_Matricula,Ano_Ref,Tipo_Auxilio_Permanencia,Situacao_Beneficio\n"
        "202410001,2024,Auxílio Moradia,Concluído\n"
    ).encode("latin-1")
    arquivo_invalido.write_bytes(conteudo_latin1)

    with pytest.raises(ValueError, match="codificação"):
        padronizar_dados(ano=2024, fonte="PROPAAE", diretorio_entrada=tmp_path)


def test_emite_aviso_para_coluna_desconhecida(tmp_path: Path) -> None:
    df_bruto = pd.DataFrame(
        {
            "Num_Matricula": ["202410001"],
            "Ano_Ref": [2024],
            "Tipo_Auxilio_Permanencia": ["Auxílio Moradia"],
            "Situacao_Beneficio": ["Ativo"],
            "Coluna_Desconhecida": ["valor_extra"],
        }
    )
    df_bruto.to_csv(tmp_path / "propaae_2024.csv", index=False, encoding="utf-8")

    with pytest.warns(UserWarning, match="Coluna_Desconhecida"):
        df_pad = padronizar_dados(ano=2024, fonte="PROPAAE", diretorio_entrada=tmp_path)

    assert "Coluna_Desconhecida" in df_pad.columns
    assert "acao_permanencia" in df_pad.columns
