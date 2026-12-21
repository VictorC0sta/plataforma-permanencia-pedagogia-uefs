"""Testes de contrato entre o dicionário de dados, mapeamentos e schemas Pandera."""

import copy
from pathlib import Path

import pandas as pd
import pandera as pa
import pandera.errors as pa_errors
import pytest
import yaml

from etl.config import ANOS_ATIVOS, CAMINHOS
from etl.schema import (
    CAMPOS_OBRIGATORIOS_VARIAVEL,
    SENSIBILIDADES_VALIDAS,
    TIPOS_SUPORTADOS,
    carregar_dicionario,
    get_schema_prograd,
    get_schema_propaae,
    validar_schema,
)
from etl.sinteticos import carregar_mapeamento

pytestmark = pytest.mark.contract

VARIAVEIS_ESPERADAS_PROGRAD = {
    "matricula",
    "ano_ingresso",
    "modalidade_ingresso",
    "faixa_renda_familiar",
    "escolaridade_mae",
    "escolaridade_pai",
    "tipo_escola_origem",
    "raca_cor",
    "genero",
    "situacao_trabalho",
}

VARIAVEIS_ESPERADAS_PROPAAE = {
    "matricula",
    "ano_referencia",
    "acao_permanencia",
    "status_beneficio",
}


def _extrair_check_isin(coluna: pa.Column) -> set[str] | None:
    """Extrai o conjunto de valores permitidos do Check.isin de uma coluna Pandera."""
    for check in coluna.checks:
        if check.name == "isin":
            return set(check.statistics["allowed_values"])
    return None


@pytest.mark.parametrize(
    ("fonte", "variaveis_esperadas"),
    [
        ("PROGRAD", VARIAVEIS_ESPERADAS_PROGRAD),
        ("PROPAAE", VARIAVEIS_ESPERADAS_PROPAAE),
    ],
)
def test_dicionario_possui_campos_e_variaveis_obrigatorias(
    fonte: str,
    variaveis_esperadas: set[str],
) -> None:
    dicionario = carregar_dicionario()
    variaveis = dicionario["fontes"][fonte]["variaveis"]
    nomes = {var["nome_padronizado"] for var in variaveis}

    assert variaveis_esperadas.issubset(nomes)

    for var in variaveis:
        for campo in CAMPOS_OBRIGATORIOS_VARIAVEL:
            assert campo in var, f"Campo '{campo}' ausente em {fonte}.{var.get('nome_padronizado')}"

        assert var["fonte"] == fonte
        assert var["tipo"] in TIPOS_SUPORTADOS
        assert var["sensibilidade"] in SENSIBILIDADES_VALIDAS
        assert set(ANOS_ATIVOS).issubset(set(var["anos_vigencia"]))

        if var["tipo"] == "category":
            assert isinstance(var["categorias"], list)
            assert len(var["categorias"]) > 0


@pytest.mark.parametrize(
    ("fonte", "factory_schema"),
    [
        ("PROGRAD", get_schema_prograd),
        ("PROPAAE", get_schema_propaae),
    ],
)
def test_schema_reflete_exatamente_dicionario(
    fonte: str,
    factory_schema,
) -> None:
    dicionario = carregar_dicionario()
    variaveis = dicionario["fontes"][fonte]["variaveis"]
    schema = factory_schema()

    nomes_dicionario = {var["nome_padronizado"] for var in variaveis}
    nomes_schema = set(schema.columns.keys())

    faltantes_no_schema = nomes_dicionario - nomes_schema
    extras_no_schema = nomes_schema - nomes_dicionario
    assert not faltantes_no_schema, f"Variáveis ausentes no schema {fonte}: {faltantes_no_schema}"
    assert not extras_no_schema, f"Variáveis extras no schema {fonte}: {extras_no_schema}"

    for var in variaveis:
        nome = var["nome_padronizado"]
        coluna = schema.columns[nome]

        assert coluna.nullable == bool(var.get("nullable", True))

        if var["tipo"] == "int":
            assert "int" in str(coluna.dtype).lower()
            assert _extrair_check_isin(coluna) is None
        elif var["tipo"] == "string":
            assert "str" in str(coluna.dtype).lower()
            assert _extrair_check_isin(coluna) is None
        elif var["tipo"] == "category":
            assert "str" in str(coluna.dtype).lower()
            permitidos = _extrair_check_isin(coluna)
            assert permitidos is not None, f"Check.isin ausente em {fonte}.{nome}"
            assert permitidos == set(var["categorias"])


def test_detecta_variavel_extra_ou_ausente_entre_dicionario_e_schema(tmp_path: Path) -> None:
    dicionario_base = carregar_dicionario()
    schema_real = get_schema_prograd()

    dicionario_com_extra = copy.deepcopy(dicionario_base)
    dicionario_com_extra["fontes"]["PROGRAD"]["variaveis"].append(
        {
            "nome_padronizado": "variavel_extra_nao_prevista",
            "pergunta_original": "Pergunta extra",
            "tipo": "string",
            "categorias": None,
            "anos_vigencia": [2024, 2025, 2026],
            "fonte": "PROGRAD",
            "sensibilidade": "publica",
            "nullable": True,
        }
    )
    caminho_extra = tmp_path / "dicionario_extra.yaml"
    caminho_extra.write_text(
        yaml.safe_dump(dicionario_com_extra, allow_unicode=True),
        encoding="utf-8",
    )
    schema_com_extra = get_schema_prograd(caminho_dicionario=caminho_extra)
    assert set(schema_com_extra.columns) - set(schema_real.columns) == {
        "variavel_extra_nao_prevista"
    }

    dicionario_sem_var = copy.deepcopy(dicionario_base)
    dicionario_sem_var["fontes"]["PROGRAD"]["variaveis"] = [
        var
        for var in dicionario_sem_var["fontes"]["PROGRAD"]["variaveis"]
        if var["nome_padronizado"] != "raca_cor"
    ]
    caminho_reduzido = tmp_path / "dicionario_reduzido.yaml"
    caminho_reduzido.write_text(
        yaml.safe_dump(dicionario_sem_var, allow_unicode=True),
        encoding="utf-8",
    )
    schema_reduzido = get_schema_prograd(caminho_dicionario=caminho_reduzido)
    assert set(schema_real.columns) - set(schema_reduzido.columns) == {"raca_cor"}


@pytest.mark.parametrize("ano", ANOS_ATIVOS)
def test_mapeamentos_anuais_consistentes_com_dicionario(ano: int) -> None:
    dicionario = carregar_dicionario()
    mapeamento = carregar_mapeamento(ano, diretorio_mapeamentos=CAMINHOS.mapeamentos)

    for fonte in ("PROGRAD", "PROPAAE"):
        variaveis = {
            var["nome_padronizado"]: var for var in dicionario["fontes"][fonte]["variaveis"]
        }
        bloco = mapeamento[fonte]

        colunas_canonicas_mapeadas = set(bloco["colunas"].values())
        assert colunas_canonicas_mapeadas == set(variaveis.keys())

        for nome_var, mapa_cat in bloco["categorias"].items():
            assert nome_var in variaveis
            assert variaveis[nome_var]["tipo"] == "category"
            categorias_validas = set(variaveis[nome_var]["categorias"])
            assert set(mapa_cat.values()).issubset(categorias_validas)


def test_validar_schema_rejeita_categoria_invalida_e_coluna_faltante() -> None:
    df_valido = pd.DataFrame(
        {
            "matricula": ["202410001"],
            "ano_referencia": [2024],
            "acao_permanencia": ["Residência Universitária"],
            "status_beneficio": ["Ativo"],
        }
    )
    validado = validar_schema(df_valido, fonte="PROPAAE")
    assert len(validado) == 1

    df_categoria_invalida = df_valido.copy()
    df_categoria_invalida["acao_permanencia"] = ["Ação Inexistente"]
    with pytest.raises((pa_errors.SchemaError, pa_errors.SchemaErrors)):
        validar_schema(df_categoria_invalida, fonte="PROPAAE")

    df_sem_matricula = df_valido.drop(columns=["matricula"])
    with pytest.raises((pa_errors.SchemaError, pa_errors.SchemaErrors)):
        validar_schema(df_sem_matricula, fonte="PROPAAE")
