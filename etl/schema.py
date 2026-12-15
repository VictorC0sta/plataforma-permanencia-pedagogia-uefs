"""Define os schemas de validação Pandera derivados dinamicamente do dicionário."""

from pathlib import Path
from typing import Any

import pandas as pd
import pandera.pandas as pa
import yaml

from etl.config import CAMINHOS

CAMPOS_OBRIGATORIOS_VARIAVEL = (
    "nome_padronizado",
    "pergunta_original",
    "tipo",
    "categorias",
    "anos_vigencia",
    "fonte",
    "sensibilidade",
)
TIPOS_SUPORTADOS = {"string", "int", "category"}
SENSIBILIDADES_VALIDAS = {
    "identificadora",
    "quase-identificadora",
    "sensivel",
    "publica",
}


def carregar_dicionario(caminho_dicionario: Path | None = None) -> dict[str, Any]:
    """Carrega e valida a estrutura básica do arquivo de dicionário YAML."""
    caminho = caminho_dicionario or CAMINHOS.dicionario
    with caminho.open("r", encoding="utf-8") as arquivo:
        conteudo = yaml.safe_load(arquivo)

    if not isinstance(conteudo, dict) or "fontes" not in conteudo:
        raise ValueError(f"Dicionário inválido em {caminho}: chave 'fontes' ausente.")

    return conteudo


def _validar_definicao_variavel(variavel: dict[str, Any], fonte_esperada: str) -> None:
    """Garante que a variável possui todos os campos exigidos pelo contrato."""
    faltantes = [campo for campo in CAMPOS_OBRIGATORIOS_VARIAVEL if campo not in variavel]
    if faltantes:
        nome = variavel.get("nome_padronizado", "<desconhecida>")
        raise ValueError(f"Variável '{nome}' sem campos obrigatórios: {faltantes}.")

    nome = variavel["nome_padronizado"]
    tipo = variavel["tipo"]
    if tipo not in TIPOS_SUPORTADOS:
        raise ValueError(f"Tipo inválido '{tipo}' para a variável '{nome}'.")

    if variavel["fonte"] != fonte_esperada:
        raise ValueError(
            f"Variável '{nome}' declara fonte '{variavel['fonte']}', "
            f"esperado '{fonte_esperada}'."
        )

    if variavel["sensibilidade"] not in SENSIBILIDADES_VALIDAS:
        raise ValueError(
            f"Sensibilidade inválida '{variavel['sensibilidade']}' na variável '{nome}'."
        )

    if tipo == "category":
        categorias = variavel["categorias"]
        if not isinstance(categorias, list) or not categorias:
            raise ValueError(
                f"Variável categórica '{nome}' deve definir uma lista não vazia em 'categorias'."
            )


def _construir_coluna(variavel: dict[str, Any]) -> pa.Column:
    """Constrói uma coluna Pandera a partir da especificação de uma variável."""
    tipo = variavel["tipo"]
    nullable = bool(variavel.get("nullable", True))

    if tipo == "string":
        return pa.Column(str, nullable=nullable)

    if tipo == "int":
        dtype: Any = "Int64" if nullable else int
        return pa.Column(dtype, nullable=nullable)

    categorias = list(variavel["categorias"])
    return pa.Column(
        str,
        checks=[pa.Check.isin(categorias)],
        nullable=nullable,
    )


def _construir_schema_fonte(
    fonte: str,
    caminho_dicionario: Path | None = None,
) -> pa.DataFrameSchema:
    """Constrói o DataFrameSchema Pandera para uma fonte do dicionário."""
    dicionario = carregar_dicionario(caminho_dicionario)
    bloco_fonte = dicionario["fontes"].get(fonte)
    if not isinstance(bloco_fonte, dict) or "variaveis" not in bloco_fonte:
        raise ValueError(f"Fonte '{fonte}' ausente ou malformada no dicionário.")

    colunas: dict[str, pa.Column] = {}
    for variavel in bloco_fonte["variaveis"]:
        _validar_definicao_variavel(variavel, fonte_esperada=fonte)
        nome = variavel["nome_padronizado"]
        if nome in colunas:
            raise ValueError(f"Variável duplicada '{nome}' na fonte '{fonte}'.")
        colunas[nome] = _construir_coluna(variavel)

    return pa.DataFrameSchema(colunas, strict=True, coerce=False, name=fonte)


def get_schema_prograd(caminho_dicionario: Path | None = None) -> pa.DataFrameSchema:
    """Retorna o DataFrameSchema Pandera para os dados padronizados da PROGRAD."""
    return _construir_schema_fonte("PROGRAD", caminho_dicionario=caminho_dicionario)


def get_schema_propaae(caminho_dicionario: Path | None = None) -> pa.DataFrameSchema:
    """Retorna o DataFrameSchema Pandera para os dados padronizados da PROPAAE."""
    return _construir_schema_fonte("PROPAAE", caminho_dicionario=caminho_dicionario)


def validar_schema(
    df: pd.DataFrame,
    fonte: str,
    caminho_dicionario: Path | None = None,
) -> pd.DataFrame:
    """Valida um DataFrame padronizado contra o schema da fonte informada."""
    fonte_normalizada = fonte.upper()
    if fonte_normalizada == "PROGRAD":
        schema = get_schema_prograd(caminho_dicionario=caminho_dicionario)
    elif fonte_normalizada == "PROPAAE":
        schema = get_schema_propaae(caminho_dicionario=caminho_dicionario)
    else:
        raise ValueError(f"Fonte desconhecida '{fonte}'. Use 'PROGRAD' ou 'PROPAAE'.")

    return schema.validate(df, lazy=True)
