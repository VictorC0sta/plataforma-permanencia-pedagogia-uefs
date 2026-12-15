"""Executa validações de qualidade, integridade e conformidade dos dados (US07)."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
import pandera.errors as pa_errors
import pandera.pandas as pa

from etl.schema import get_schema_prograd, get_schema_propaae

# SUPOSIÇÃO: Limiar padrão de 20% para emissão de aviso de taxa de nulos em colunas anuláveis.
LIMIAR_NULOS_AVISO_PADRAO: float = 0.20
COLUNAS_PII_PROIBIDAS = frozenset({"matricula", "nome"})

Severidade = Literal["erro", "aviso"]


@dataclass(frozen=True)
class Divergencia:
    """Representa uma divergência encontrada durante a validação do DataFrame."""

    variavel: str
    linha: int | str | None
    motivo: str
    severidade: Severidade
    valor_encontrado: Any = None


@dataclass(frozen=True)
class RelatorioValidacao:
    """Consolida erros bloqueantes e avisos de validação em formato estruturado e legível."""

    fonte: str
    total_linhas: int
    erros_bloqueantes: tuple[Divergencia, ...]
    avisos: tuple[Divergencia, ...]

    @property
    def valido(self) -> bool:
        """Retorna True quando não há erros bloqueantes."""
        return len(self.erros_bloqueantes) == 0

    def formatar(self) -> str:
        """Gera relatório textual legível separando erros bloqueantes de avisos."""
        status = "APROVADO" if self.valido else "REPROVADO"
        linhas = [
            f"Relatório de Validação ({self.fonte}) — {status} ({self.total_linhas} linhas)",
            f"Erros bloqueantes ({len(self.erros_bloqueantes)}):",
        ]
        if not self.erros_bloqueantes:
            linhas.append("  Nenhum erro bloqueante.")
        else:
            for item in self.erros_bloqueantes:
                linha_txt = f"linha {item.linha}" if item.linha is not None else "schema"
                linhas.append(
                    f"  - variável: {item.variavel} | {linha_txt} | motivo: {item.motivo}"
                )

        linhas.append(f"Avisos ({len(self.avisos)}):")
        if not self.avisos:
            linhas.append("  Nenhum aviso.")
        else:
            for item in self.avisos:
                linha_txt = f"linha {item.linha}" if item.linha is not None else "schema"
                linhas.append(
                    f"  - variável: {item.variavel} | {linha_txt} | motivo: {item.motivo}"
                )

        return "\n".join(linhas)

    def __str__(self) -> str:
        return self.formatar()


class ErroValidacao(ValueError):
    """Exceção levantada quando há erros bloqueantes e levantar_erro=True."""

    def __init__(self, relatorio: RelatorioValidacao) -> None:
        self.relatorio = relatorio
        super().__init__(relatorio.formatar())


def _obter_schema_base(
    fonte: str,
    caminho_dicionario: Path | None = None,
) -> tuple[str, pa.DataFrameSchema]:
    """Obtém o schema Pandera correspondente à fonte informada."""
    fonte_norm = fonte.strip().upper()
    if fonte_norm == "PROGRAD":
        return fonte_norm, get_schema_prograd(caminho_dicionario=caminho_dicionario)
    if fonte_norm == "PROPAAE":
        return fonte_norm, get_schema_propaae(caminho_dicionario=caminho_dicionario)
    raise ValueError(f"Fonte desconhecida '{fonte}'. Use 'PROGRAD' ou 'PROPAAE'.")


def _adaptar_schema_pseudonimizado(schema_base: pa.DataFrameSchema) -> pa.DataFrameSchema:
    """Substitui a coluna 'matricula' por 'id_pseudo' preservando todas as demais regras."""
    novas_colunas: dict[str, pa.Column] = {}
    for nome, coluna in schema_base.columns.items():
        if nome == "matricula":
            novas_colunas["id_pseudo"] = pa.Column(str, nullable=coluna.nullable)
        else:
            novas_colunas[nome] = coluna

    return pa.DataFrameSchema(
        novas_colunas,
        strict=schema_base.strict,
        coerce=schema_base.coerce,
        name=schema_base.name,
    )


def _normalizar_linha(valor_indice: Any) -> int | str | None:
    """Normaliza o índice de linha retornado pelo Pandera para int, str ou None."""
    if valor_indice is None or pd.isna(valor_indice):
        return None
    if isinstance(valor_indice, (int, np.integer)):
        return int(valor_indice)
    if isinstance(valor_indice, float) and valor_indice.is_integer():
        return int(valor_indice)
    return str(valor_indice)


def _traduzir_falha_pandera(row: pd.Series) -> Divergencia:
    """Converte uma linha de failure_cases do Pandera em Divergencia legível."""
    check = str(row.get("check", ""))
    coluna = row.get("column")
    failure_case = row.get("failure_case")
    linha = _normalizar_linha(row.get("index"))

    if check == "column_in_dataframe":
        variavel = str(failure_case)
        return Divergencia(
            variavel=variavel,
            linha=None,
            motivo=f"Coluna obrigatória '{variavel}' ausente.",
            severidade="erro",
            valor_encontrado=failure_case,
        )

    if check == "column_in_schema":
        variavel = str(failure_case)
        return Divergencia(
            variavel=variavel,
            linha=None,
            motivo=f"Coluna extra '{variavel}' não prevista no schema.",
            severidade="aviso",
            valor_encontrado=failure_case,
        )

    variavel = str(coluna) if pd.notna(coluna) else str(failure_case)
    if check.startswith("dtype("):
        return Divergencia(
            variavel=variavel,
            linha=linha,
            motivo=f"Tipo inválido: esperado {check}, encontrado '{failure_case}'.",
            severidade="erro",
            valor_encontrado=failure_case,
        )

    if check == "not_nullable":
        return Divergencia(
            variavel=variavel,
            linha=linha,
            motivo="Valor nulo não permitido para coluna obrigatória.",
            severidade="erro",
            valor_encontrado=None,
        )

    if check.startswith("isin("):
        return Divergencia(
            variavel=variavel,
            linha=linha,
            motivo=f"Valor '{failure_case}' fora das categorias permitidas.",
            severidade="erro",
            valor_encontrado=failure_case,
        )

    return Divergencia(
        variavel=variavel,
        linha=linha,
        motivo=f"Falha na regra '{check}' (valor encontrado: '{failure_case}').",
        severidade="erro",
        valor_encontrado=failure_case,
    )


def _coletar_falhas_schema(
    exc: pa_errors.SchemaErrors | pa_errors.SchemaError,
) -> list[Divergencia]:
    """Extrai divergências estruturadas de SchemaErrors ou SchemaError do Pandera."""
    failure_cases = getattr(exc, "failure_cases", None)
    if isinstance(failure_cases, pd.DataFrame) and not failure_cases.empty:
        df_falhas = failure_cases.copy()
        if "column" not in df_falhas.columns:
            nome_schema = getattr(getattr(exc, "schema", None), "name", None)
            df_falhas["column"] = nome_schema
        if "check" not in df_falhas.columns:
            df_falhas["check"] = str(getattr(exc, "check", "validacao_schema"))
        if "index" not in df_falhas.columns:
            df_falhas["index"] = None
        return [_traduzir_falha_pandera(row) for _, row in df_falhas.iterrows()]

    nome_coluna = str(getattr(getattr(exc, "schema", None), "name", "<desconhecida>"))
    return [
        Divergencia(
            variavel=nome_coluna,
            linha=None,
            motivo=str(exc),
            severidade="erro",
        )
    ]


def validar_dados(
    df: pd.DataFrame,
    fonte: str,
    *,
    caminho_dicionario: Path | None = None,
    pseudonimizado: bool | None = None,
    limiar_nulos: float = LIMIAR_NULOS_AVISO_PADRAO,
    levantar_erro: bool = False,
) -> RelatorioValidacao:
    """Valida um DataFrame padronizado (e pseudonimizado) usando Pandera com lazy=True."""
    if not 0.0 <= limiar_nulos <= 1.0:
        raise ValueError("limiar_nulos deve estar entre 0.0 e 1.0.")

    fonte_norm, schema_base = _obter_schema_base(fonte, caminho_dicionario=caminho_dicionario)

    esperar_pseudonimizado = (
        pseudonimizado
        if pseudonimizado is not None
        else ("id_pseudo" in df.columns or "matricula" not in df.columns)
    )
    schema_alvo = (
        _adaptar_schema_pseudonimizado(schema_base) if esperar_pseudonimizado else schema_base
    )

    erros: list[Divergencia] = []
    avisos: list[Divergencia] = []

    colunas_proibidas_presentes: list[str] = []
    if esperar_pseudonimizado:
        colunas_proibidas_presentes = [
            col for col in df.columns if str(col).strip().lower() in COLUNAS_PII_PROIBIDAS
        ]
        for col in colunas_proibidas_presentes:
            erros.append(
                Divergencia(
                    variavel=str(col),
                    linha=None,
                    motivo=(
                        f"Coluna identificadora '{col}' não deve existir após pseudonimização."
                    ),
                    severidade="erro",
                )
            )

    colunas_esperadas = set(schema_alvo.columns.keys())
    colunas_extras = [
        col
        for col in df.columns
        if col not in colunas_esperadas and col not in colunas_proibidas_presentes
    ]
    for col in colunas_extras:
        avisos.append(
            Divergencia(
                variavel=str(col),
                linha=None,
                motivo=f"Coluna extra '{col}' não prevista no schema {fonte_norm}.",
                severidade="aviso",
            )
        )

    total_linhas = len(df)
    if total_linhas == 0:
        avisos.append(
            Divergencia(
                variavel="<tabela>",
                linha=None,
                motivo="DataFrame vazio (0 linhas).",
                severidade="aviso",
            )
        )
    else:
        for nome_col, definicao in schema_alvo.columns.items():
            if nome_col in df.columns and definicao.nullable:
                taxa_nulos = float(df[nome_col].isna().mean())
                if taxa_nulos > limiar_nulos:
                    avisos.append(
                        Divergencia(
                            variavel=nome_col,
                            linha=None,
                            motivo=(
                                f"Taxa de nulos ({taxa_nulos:.1%}) acima do esperado "
                                f"({limiar_nulos:.1%})."
                            ),
                            severidade="aviso",
                            valor_encontrado=taxa_nulos,
                        )
                    )

    colunas_para_remover = colunas_proibidas_presentes + colunas_extras
    df_para_validar = df.drop(columns=colunas_para_remover) if colunas_para_remover else df

    try:
        schema_alvo.validate(df_para_validar, lazy=True)
    except (pa_errors.SchemaErrors, pa_errors.SchemaError) as exc:
        for divergencia in _coletar_falhas_schema(exc):
            if divergencia.severidade == "aviso":
                avisos.append(divergencia)
            else:
                erros.append(divergencia)

    relatorio = RelatorioValidacao(
        fonte=fonte_norm,
        total_linhas=total_linhas,
        erros_bloqueantes=tuple(erros),
        avisos=tuple(avisos),
    )

    if levantar_erro and not relatorio.valido:
        raise ErroValidacao(relatorio)

    return relatorio
