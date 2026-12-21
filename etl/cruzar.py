"""Realiza o cruzamento entre PROGRAD e PROPAAE por id_pseudo ou modo agregado (US10)."""

from dataclasses import dataclass
from typing import Literal

import pandas as pd

from etl.agregar import (
    VARIAVEIS_PROGRAD_UNIVARIADAS,
    VARIAVEIS_PROPAAE_UNIVARIADAS,
    agregar_univariada,
    aplicar_supressao,
)
from etl.config import LIMIAR_SUPRESSAO

COLUNAS_PII_PROIBIDAS = frozenset({"matricula", "nome"})
COLUNAS_CONTAGEM_AGREGADA = ("n", "quantidade", "total", "contagem")


@dataclass(frozen=True)
class MetricasCruzamento:
    """Métricas de auditoria do cruzamento entre PROGRAD e PROPAAE."""

    modo: Literal["individual", "agregado"]
    total_prograd: int
    total_propaae: int
    registros_pareados: int
    registros_sem_par_propaae: int
    registros_veteranos_sem_par: int
    registros_sem_par_prograd: int
    total_sem_par: int
    taxa_correspondencia: float


@dataclass(frozen=True)
class ResultadoCruzamento:
    """Resultado completo do cruzamento (DataFrame integrado e métricas de auditoria)."""

    dados: pd.DataFrame
    metricas: MetricasCruzamento
    tabelas_agregadas: dict[str, pd.DataFrame]


def _validar_ausencia_pii(df: pd.DataFrame, fonte: str) -> None:
    """Bloqueia dados ainda identificados por matrícula ou nome antes do cruzamento."""
    proibidas = [
        col
        for col in df.columns
        if str(col).strip().lower() in COLUNAS_PII_PROIBIDAS
    ]
    if proibidas:
        raise ValueError(
            f"Falha de privacidade na base {fonte}: colunas identificadoras presentes "
            f"({proibidas}). Execute a pseudonimização antes de cruzar."
        )


def _detectar_coluna_contagem(df: pd.DataFrame) -> str | None:
    """Identifica eventual coluna de contagem em tabela já agregada."""
    mapa_lower = {str(col).strip().lower(): str(col) for col in df.columns}
    for candidata in COLUNAS_CONTAGEM_AGREGADA:
        if candidata in mapa_lower:
            return mapa_lower[candidata]
    return None


def _executar_cruzamento_individual(
    df_prograd: pd.DataFrame,
    df_propaae: pd.DataFrame,
    how: Literal["inner", "left"],
) -> ResultadoCruzamento:
    """Cruza registros individuais por id_pseudo e calcula métricas de auditoria."""
    prograd_limpo = df_prograd.copy()
    propaae_limpo = df_propaae.copy()

    if "ano_ingresso" in prograd_limpo.columns:
        prograd_limpo = prograd_limpo.sort_values("ano_ingresso")
    prograd_unico = prograd_limpo.drop_duplicates(subset=["id_pseudo"], keep="last").copy()

    if "ano" in prograd_unico.columns and "ano_ingresso" in prograd_unico.columns:
        prograd_unico = prograd_unico.drop(columns=["ano"])
    if "ano" in propaae_limpo.columns and "ano_referencia" in propaae_limpo.columns:
        propaae_limpo = propaae_limpo.drop(columns=["ano"])

    ids_prograd = set(prograd_unico["id_pseudo"].dropna().astype(str))
    ids_propaae = set(propaae_limpo["id_pseudo"].dropna().astype(str))

    mascara_pareados = propaae_limpo["id_pseudo"].notna() & (
        propaae_limpo["id_pseudo"].astype(str).isin(ids_prograd)
    )
    registros_pareados = int(mascara_pareados.sum())
    total_propaae = len(propaae_limpo)
    total_prograd = len(prograd_unico)
    registros_sem_par_propaae = total_propaae - registros_pareados
    registros_sem_par_prograd = int(
        (
            prograd_unico["id_pseudo"].isna()
            | ~prograd_unico["id_pseudo"].astype(str).isin(ids_propaae)
        ).sum()
    )
    total_sem_par = registros_sem_par_propaae + registros_sem_par_prograd
    taxa_correspondencia = (
        round(registros_pareados / total_propaae, 6) if total_propaae > 0 else 0.0
    )

    df_integrado = propaae_limpo.merge(
        prograd_unico,
        on="id_pseudo",
        how=how,
        suffixes=("_propaae", "_prograd"),
    )

    metricas = MetricasCruzamento(
        modo="individual",
        total_prograd=total_prograd,
        total_propaae=total_propaae,
        registros_pareados=registros_pareados,
        registros_sem_par_propaae=registros_sem_par_propaae,
        registros_veteranos_sem_par=registros_sem_par_propaae,
        registros_sem_par_prograd=registros_sem_par_prograd,
        total_sem_par=total_sem_par,
        taxa_correspondencia=taxa_correspondencia,
    )
    return ResultadoCruzamento(
        dados=df_integrado,
        metricas=metricas,
        tabelas_agregadas={},
    )


def _agregar_propaae_fallback(
    df_propaae: pd.DataFrame,
    col_contagem: str | None,
    limiar_supressao: int,
) -> tuple[dict[str, pd.DataFrame], int]:
    """Gera distribuições agregadas da PROPAAE quando não há id_pseudo."""
    tabelas: dict[str, pd.DataFrame] = {}
    col_ano = (
        "ano_referencia"
        if "ano_referencia" in df_propaae.columns
        else ("ano" if "ano" in df_propaae.columns else None)
    )

    if col_contagem is not None:
        contagens = pd.to_numeric(df_propaae[col_contagem], errors="raise").fillna(0)
        total_propaae = int(contagens.sum())

        for var in VARIAVEIS_PROPAAE_UNIVARIADAS:
            if var not in df_propaae.columns:
                continue
            chaves = ([col_ano] if col_ano is not None else []) + [var]
            trabalho = df_propaae[chaves].copy()
            trabalho["n"] = contagens.astype("int64")
            trabalho[var] = trabalho[var].fillna("Não informado").astype(str)
            agrupado = trabalho.groupby(chaves, sort=False)["n"].sum().reset_index()
            agrupado = agrupado.rename(columns={var: "categoria"})
            if col_ano is not None:
                agrupado = agrupado.rename(columns={col_ano: "ano"})
                totais = agrupado.groupby("ano", sort=False)["n"].transform("sum")
                agrupado["percentual"] = [
                    round(float(n_v) * 100.0 / float(t), 2) if t > 0 else 0.0
                    for n_v, t in zip(agrupado["n"], totais, strict=True)
                ]
                tabelas[f"propaae_{var}"] = aplicar_supressao(
                    agrupado,
                    col_contagem="n",
                    col_grupo="ano",
                    limiar=limiar_supressao,
                )
            else:
                total = float(agrupado["n"].sum())
                agrupado["percentual"] = [
                    round(float(n_v) * 100.0 / total, 2) if total > 0 else 0.0
                    for n_v in agrupado["n"]
                ]
                tabelas[f"propaae_{var}"] = aplicar_supressao(
                    agrupado,
                    col_contagem="n",
                    col_grupo=None,
                    limiar=limiar_supressao,
                )
        return tabelas, total_propaae

    total_propaae = len(df_propaae)
    for var in VARIAVEIS_PROPAAE_UNIVARIADAS:
        if var in df_propaae.columns:
            tabelas[f"propaae_{var}"] = agregar_univariada(
                df_propaae,
                var,
                col_ano=col_ano,
                limiar=limiar_supressao,
            )
    return tabelas, total_propaae


def _executar_modo_agregado(
    df_prograd: pd.DataFrame,
    df_propaae: pd.DataFrame,
    limiar_supressao: int,
) -> ResultadoCruzamento:
    """Executa comparação por distribuições agregadas quando falta id_pseudo."""
    tabelas: dict[str, pd.DataFrame] = {}

    col_ano_prograd = (
        "ano_ingresso"
        if "ano_ingresso" in df_prograd.columns
        else ("ano" if "ano" in df_prograd.columns else None)
    )
    for var in VARIAVEIS_PROGRAD_UNIVARIADAS:
        if var in df_prograd.columns:
            tabelas[f"prograd_{var}"] = agregar_univariada(
                df_prograd,
                var,
                col_ano=col_ano_prograd,
                limiar=limiar_supressao,
            )

    col_contagem_propaae = _detectar_coluna_contagem(df_propaae)
    tabelas_propaae, total_propaae = _agregar_propaae_fallback(
        df_propaae,
        col_contagem=col_contagem_propaae,
        limiar_supressao=limiar_supressao,
    )
    tabelas.update(tabelas_propaae)

    blocos_resumo: list[pd.DataFrame] = []
    for nome_tabela, df_tab in tabelas.items():
        fonte, _, variavel = nome_tabela.partition("_")
        copia = df_tab.copy()
        copia.insert(0, "variavel", variavel)
        copia.insert(0, "fonte", fonte.upper())
        if "ano" not in copia.columns:
            copia.insert(2, "ano", pd.NA)
        blocos_resumo.append(copia)

    if blocos_resumo:
        df_resumo = pd.concat(blocos_resumo, ignore_index=True)
    else:
        df_resumo = pd.DataFrame(
            columns=["fonte", "variavel", "ano", "categoria", "n", "percentual", "suprimido"]
        )

    total_prograd = len(df_prograd)
    metricas = MetricasCruzamento(
        modo="agregado",
        total_prograd=total_prograd,
        total_propaae=total_propaae,
        registros_pareados=0,
        registros_sem_par_propaae=total_propaae,
        registros_veteranos_sem_par=total_propaae,
        registros_sem_par_prograd=total_prograd,
        total_sem_par=total_propaae + total_prograd,
        taxa_correspondencia=0.0,
    )
    return ResultadoCruzamento(
        dados=df_resumo,
        metricas=metricas,
        tabelas_agregadas=tabelas,
    )


def cruzar_bases(
    df_prograd: pd.DataFrame,
    df_propaae: pd.DataFrame,
    *,
    how: Literal["inner", "left"] = "inner",
    limiar_supressao: int = LIMIAR_SUPRESSAO,
) -> ResultadoCruzamento:
    """Cruza PROGRAD e PROPAAE por id_pseudo ou segue no modo agregado como fallback."""
    _validar_ausencia_pii(df_prograd, "PROGRAD")
    _validar_ausencia_pii(df_propaae, "PROPAAE")

    if "id_pseudo" in df_prograd.columns and "id_pseudo" in df_propaae.columns:
        return _executar_cruzamento_individual(df_prograd, df_propaae, how=how)

    return _executar_modo_agregado(df_prograd, df_propaae, limiar_supressao=limiar_supressao)
