"""Agrega indicadores aplicando supressão primária e secundária (US08)."""

from pathlib import Path
from typing import Any

import pandas as pd

from etl.config import LIMIAR_SUPRESSAO
from etl.schema import carregar_dicionario

COLUNAS_IDENTIFICADORAS_PROIBIDAS = frozenset({"matricula", "nome", "id_pseudo"})

VARIAVEIS_PROGRAD_UNIVARIADAS = (
    "modalidade_ingresso",
    "faixa_renda_familiar",
    "escolaridade_mae",
    "escolaridade_pai",
    "tipo_escola_origem",
    "raca_cor",
    "genero",
    "situacao_trabalho",
)

VARIAVEIS_PROPAAE_UNIVARIADAS = (
    "acao_permanencia",
    "status_beneficio",
)


def _selecionar_candidato_secundario(
    indices_nao_suprimidos: list[Any],
    valores_brutos: pd.Series,
) -> Any | None:
    """Seleciona a segunda menor célula não-nula elegível (ou zero como fallback)."""
    if not indices_nao_suprimidos:
        return None

    positivos = [idx for idx in indices_nao_suprimidos if int(valores_brutos.loc[idx]) > 0]
    if positivos:
        return min(positivos, key=lambda idx: int(valores_brutos.loc[idx]))
    return indices_nao_suprimidos[0]


def _resolver_eixos_supressao(
    colunas: pd.Index,
    col_grupo: str | list[str] | None,
    eixos_supressao: list[list[str]] | None,
) -> list[list[str]]:
    """Normaliza e valida os eixos de agrupamento usados na supressão secundária."""
    if eixos_supressao is not None:
        eixos = [list(eixo) for eixo in eixos_supressao]
    elif col_grupo is None:
        eixos = [[]]
    elif isinstance(col_grupo, str):
        eixos = [[col_grupo]]
    else:
        eixos = [list(col_grupo)]

    for eixo in eixos:
        ausentes = [col for col in eixo if col not in colunas]
        if ausentes:
            raise ValueError(f"Colunas de agrupamento ausentes no DataFrame: {ausentes}.")
    return eixos


def aplicar_supressao(
    df_agregado: pd.DataFrame,
    *,
    col_contagem: str = "n",
    col_grupo: str | list[str] | None = None,
    eixos_supressao: list[list[str]] | None = None,
    limiar: int = LIMIAR_SUPRESSAO,
) -> pd.DataFrame:
    """Aplica supressão primária (0 < n < limiar) e secundária por eixo/agrupamento."""
    if limiar < 1:
        raise ValueError("limiar deve ser maior ou igual a 1.")
    if col_contagem not in df_agregado.columns:
        raise ValueError(f"Coluna de contagem '{col_contagem}' ausente no DataFrame.")

    df = df_agregado.copy().reset_index(drop=True)
    if df.empty:
        df["suprimido"] = pd.Series(dtype=bool)
        df[col_contagem] = pd.Series(dtype="object")
        return df

    eixos = _resolver_eixos_supressao(df.columns, col_grupo, eixos_supressao)
    valores_brutos = pd.to_numeric(df[col_contagem], errors="raise").astype("int64")
    if (valores_brutos < 0).any():
        raise ValueError("Contagens negativas não são permitidas na agregação.")

    suprimido = (valores_brutos > 0) & (valores_brutos < limiar)

    alterado = True
    while alterado:
        alterado = False
        for eixo in eixos:
            if not eixo:
                grupos = [df.index.tolist()]
            else:
                grupos = [
                    grupo.index.tolist()
                    for _, grupo in df.groupby(eixo, dropna=False, sort=False)
                ]

            for indices in grupos:
                suprimidos_grupo = [idx for idx in indices if bool(suprimido.loc[idx])]
                if len(suprimidos_grupo) == 1:
                    nao_suprimidos = [
                        idx for idx in indices if not bool(suprimido.loc[idx])
                    ]
                    candidato = _selecionar_candidato_secundario(
                        nao_suprimidos,
                        valores_brutos,
                    )
                    if candidato is not None:
                        suprimido.loc[candidato] = True
                        alterado = True

    df["suprimido"] = suprimido.astype(bool)
    df[col_contagem] = pd.Series(
        [
            None if bool(suprimido.loc[idx]) else int(valores_brutos.loc[idx])
            for idx in df.index
        ],
        index=df.index,
        dtype="object",
    )
    if "percentual" in df.columns:
        df["percentual"] = pd.Series(
            [
                None if bool(suprimido.loc[idx]) else float(df.loc[idx, "percentual"])
                for idx in df.index
            ],
            index=df.index,
            dtype="object",
        )
    return df


def _preparar_base_categorica(
    df: pd.DataFrame,
    colunas: list[str],
    col_ano: str | None,
    rotulo_ausente: str | None,
) -> pd.DataFrame:
    """Seleciona colunas necessárias e padroniza nulos em categorias."""
    selecionadas = ([col_ano] if col_ano is not None else []) + colunas
    faltantes = [col for col in selecionadas if col not in df.columns]
    if faltantes:
        raise ValueError(f"Colunas ausentes para agregação: {faltantes}.")

    trabalho = df[selecionadas].copy()
    for col in colunas:
        if rotulo_ausente is not None:
            trabalho[col] = trabalho[col].where(trabalho[col].notna(), rotulo_ausente)
        else:
            trabalho = trabalho[trabalho[col].notna()]
        trabalho[col] = trabalho[col].astype(str)

    if col_ano is not None:
        trabalho = trabalho[trabalho[col_ano].notna()].copy()
        trabalho[col_ano] = pd.to_numeric(trabalho[col_ano], errors="raise").astype("int64")

    return trabalho


def _anexar_percentual(
    df_contagem: pd.DataFrame,
    col_grupo_total: str | None,
) -> pd.DataFrame:
    """Calcula percentual sobre o total do grupo (ou total geral da tabela)."""
    df = df_contagem.copy()
    if df.empty:
        df["percentual"] = pd.Series(dtype="object")
        return df

    if col_grupo_total is not None:
        totais = df.groupby(col_grupo_total, sort=False)["n"].transform("sum")
    else:
        totais = pd.Series(df["n"].sum(), index=df.index)

    df["percentual"] = [
        round(float(n_val) * 100.0 / float(tot), 2) if tot > 0 else 0.0
        for n_val, tot in zip(df["n"], totais, strict=True)
    ]
    return df


def agregar_univariada(
    df: pd.DataFrame,
    coluna: str,
    *,
    col_ano: str | None = None,
    categorias: list[str] | None = None,
    limiar: int = LIMIAR_SUPRESSAO,
    rotulo_ausente: str | None = "Não informado",
) -> pd.DataFrame:
    """Agrega contagem e percentual por categoria (e opcionalmente por ano) com supressão."""
    trabalho = _preparar_base_categorica(df, [coluna], col_ano, rotulo_ausente)
    if trabalho.empty:
        colunas_vazias = (["ano"] if col_ano else []) + [
            "categoria",
            "n",
            "percentual",
            "suprimido",
        ]
        return pd.DataFrame(columns=colunas_vazias)

    if col_ano is not None:
        contagem = (
            trabalho.groupby([col_ano, coluna], sort=False)
            .size()
            .rename("n")
            .reset_index()
            .rename(columns={col_ano: "ano", coluna: "categoria"})
        )
        if categorias is not None:
            anos = sorted(int(a) for a in contagem["ano"].unique())
            extras = [
                cat
                for cat in contagem["categoria"].unique()
                if cat not in categorias
            ]
            ordem_cats = list(categorias) + extras
            indice = pd.MultiIndex.from_product(
                [anos, ordem_cats],
                names=["ano", "categoria"],
            )
            contagem = (
                contagem.set_index(["ano", "categoria"])
                .reindex(indice, fill_value=0)
                .reset_index()
            )
        contagem = _anexar_percentual(contagem, col_grupo_total="ano")
        return aplicar_supressao(
            contagem,
            col_contagem="n",
            col_grupo="ano",
            limiar=limiar,
        )

    contagem = (
        trabalho.groupby(coluna, sort=False)
        .size()
        .rename("n")
        .reset_index()
        .rename(columns={coluna: "categoria"})
    )
    if categorias is not None:
        extras = [cat for cat in contagem["categoria"].unique() if cat not in categorias]
        ordem_cats = list(categorias) + extras
        contagem = (
            contagem.set_index("categoria")
            .reindex(ordem_cats, fill_value=0)
            .reset_index()
        )
    contagem = _anexar_percentual(contagem, col_grupo_total=None)
    return aplicar_supressao(contagem, col_contagem="n", col_grupo=None, limiar=limiar)


def agregar_cruzada(
    df: pd.DataFrame,
    col_linha: str,
    col_coluna: str,
    *,
    col_ano: str | None = None,
    limiar: int = LIMIAR_SUPRESSAO,
    rotulo_ausente: str | None = "Não informado",
) -> pd.DataFrame:
    """Agrega tabela cruzada entre duas variáveis com supressão nos eixos linha e coluna."""
    trabalho = _preparar_base_categorica(df, [col_linha, col_coluna], col_ano, rotulo_ausente)
    if trabalho.empty:
        colunas_vazias = (["ano"] if col_ano else []) + [
            col_linha,
            col_coluna,
            "n",
            "percentual",
            "suprimido",
        ]
        return pd.DataFrame(columns=colunas_vazias)

    chaves = ([col_ano] if col_ano is not None else []) + [col_linha, col_coluna]
    contagem = trabalho.groupby(chaves, sort=True).size().rename("n").reset_index()

    if col_ano is not None:
        contagem = contagem.rename(columns={col_ano: "ano"})
        contagem = _anexar_percentual(contagem, col_grupo_total="ano")
        eixos = [["ano", col_linha], ["ano", col_coluna]]
    else:
        contagem = _anexar_percentual(contagem, col_grupo_total=None)
        eixos = [[col_linha], [col_coluna]]

    return aplicar_supressao(
        contagem,
        col_contagem="n",
        eixos_supressao=eixos,
        limiar=limiar,
    )


def _agregar_pre_agregado(
    df: pd.DataFrame,
    coluna: str,
    *,
    col_contagem: str = "n",
    col_ano: str | None = None,
    limiar: int = LIMIAR_SUPRESSAO,
) -> pd.DataFrame:
    """Reagrega tabela já consolidada (ex.: PROPAAE agregada) aplicando supressão."""
    chaves = ([col_ano] if col_ano is not None else []) + [coluna]
    trabalho = df[chaves + [col_contagem]].copy()
    trabalho[coluna] = trabalho[coluna].fillna("Não informado").astype(str)
    trabalho[col_contagem] = pd.to_numeric(trabalho[col_contagem], errors="raise").astype("int64")

    agrupado = trabalho.groupby(chaves, sort=False)[col_contagem].sum().reset_index()
    agrupado = agrupado.rename(columns={coluna: "categoria", col_contagem: "n"})
    if col_ano is not None:
        agrupado = agrupado.rename(columns={col_ano: "ano"})
        agrupado = _anexar_percentual(agrupado, col_grupo_total="ano")
        return aplicar_supressao(agrupado, col_contagem="n", col_grupo="ano", limiar=limiar)

    agrupado = _anexar_percentual(agrupado, col_grupo_total=None)
    return aplicar_supressao(agrupado, col_contagem="n", col_grupo=None, limiar=limiar)


def _obter_categorias_dicionario(
    caminho_dicionario: Path | None,
) -> dict[str, list[str]]:
    """Extrai o mapeamento {variavel: [categorias]} do dicionário canônico."""
    dicionario = carregar_dicionario(caminho_dicionario)
    mapa: dict[str, list[str]] = {}
    for bloco_fonte in dicionario["fontes"].values():
        for var in bloco_fonte.get("variaveis", []):
            cats = var.get("categorias")
            if isinstance(cats, list):
                mapa[var["nome_padronizado"]] = [str(c) for c in cats]
    return mapa


def _validar_seguranca_tabelas(
    tabelas: dict[str, pd.DataFrame],
    limiar: int,
) -> None:
    """Assegura que nenhuma tabela gerada contém PII ou célula 0 < n < limiar."""
    for nome, tabela in tabelas.items():
        cols_proibidas = [
            col
            for col in tabela.columns
            if str(col).strip().lower() in COLUNAS_IDENTIFICADORAS_PROIBIDAS
        ]
        if cols_proibidas:
            raise ValueError(
                f"Tabela agregada '{nome}' contém colunas proibidas: {cols_proibidas}."
            )
        if "n" in tabela.columns:
            valores_validos = tabela["n"].dropna()
            for val in valores_validos:
                if 0 < int(val) < limiar:
                    raise ValueError(
                        f"Tabela agregada '{nome}' contém célula não suprimida com n={val}."
                    )


def agregar_indicadores(
    df_prograd: pd.DataFrame | None = None,
    df_propaae: pd.DataFrame | None = None,
    df_cruzado: pd.DataFrame | None = None,
    *,
    limiar: int = LIMIAR_SUPRESSAO,
    caminho_dicionario: Path | None = None,
) -> dict[str, pd.DataFrame]:
    """Gera o conjunto padrão de tabelas agregadas (univariadas e cruzadas) suprimidas."""
    categorias_dict = _obter_categorias_dicionario(caminho_dicionario)
    tabelas: dict[str, pd.DataFrame] = {}

    if df_prograd is not None and not df_prograd.empty:
        col_ano_prograd = "ano_ingresso" if "ano_ingresso" in df_prograd.columns else None
        for var in VARIAVEIS_PROGRAD_UNIVARIADAS:
            if var in df_prograd.columns:
                tabelas[f"prograd_{var}"] = agregar_univariada(
                    df_prograd,
                    var,
                    col_ano=col_ano_prograd,
                    categorias=categorias_dict.get(var),
                    limiar=limiar,
                )

        pares_prograd = (
            ("prograd_modalidade_renda", "modalidade_ingresso", "faixa_renda_familiar"),
            ("prograd_escola_modalidade", "tipo_escola_origem", "modalidade_ingresso"),
        )
        for nome_tab, col_a, col_b in pares_prograd:
            if col_a in df_prograd.columns and col_b in df_prograd.columns:
                tabelas[nome_tab] = agregar_cruzada(
                    df_prograd,
                    col_a,
                    col_b,
                    col_ano=col_ano_prograd,
                    limiar=limiar,
                )

    if df_propaae is not None and not df_propaae.empty:
        col_ano_propaae = "ano_referencia" if "ano_referencia" in df_propaae.columns else None
        eh_pre_agregado = (
            "n" in df_propaae.columns
            and "id_pseudo" not in df_propaae.columns
            and "matricula" not in df_propaae.columns
        )
        for var in VARIAVEIS_PROPAAE_UNIVARIADAS:
            if var not in df_propaae.columns:
                continue
            if eh_pre_agregado:
                tabelas[f"propaae_{var}"] = _agregar_pre_agregado(
                    df_propaae,
                    var,
                    col_contagem="n",
                    col_ano=col_ano_propaae,
                    limiar=limiar,
                )
            else:
                tabelas[f"propaae_{var}"] = agregar_univariada(
                    df_propaae,
                    var,
                    col_ano=col_ano_propaae,
                    categorias=categorias_dict.get(var),
                    limiar=limiar,
                )

        if (
            not eh_pre_agregado
            and "acao_permanencia" in df_propaae.columns
            and "status_beneficio" in df_propaae.columns
        ):
            tabelas["propaae_acao_status"] = agregar_cruzada(
                df_propaae,
                "acao_permanencia",
                "status_beneficio",
                col_ano=col_ano_propaae,
                limiar=limiar,
            )

    if df_cruzado is not None and not df_cruzado.empty:
        col_ano_cruz = (
            "ano_referencia"
            if "ano_referencia" in df_cruzado.columns
            else ("ano_ingresso" if "ano_ingresso" in df_cruzado.columns else None)
        )
        pares_cruzados = (
            ("cruzamento_modalidade_acao", "modalidade_ingresso", "acao_permanencia"),
            ("cruzamento_renda_acao", "faixa_renda_familiar", "acao_permanencia"),
            ("cruzamento_raca_acao", "raca_cor", "acao_permanencia"),
        )
        for nome_tab, col_a, col_b in pares_cruzados:
            if col_a in df_cruzado.columns and col_b in df_cruzado.columns:
                tabelas[nome_tab] = agregar_cruzada(
                    df_cruzado,
                    col_a,
                    col_b,
                    col_ano=col_ano_cruz,
                    limiar=limiar,
                )

    _validar_seguranca_tabelas(tabelas, limiar=limiar)
    return tabelas
