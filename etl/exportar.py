"""Exporta os agregados suprimidos em JSON e CSV com bloqueio defensivo (US11)."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
import pandas as pd

from etl.config import CAMINHOS, LIMIAR_SUPRESSAO
from etl.schema import carregar_dicionario

COLUNAS_PROIBIDAS_EXPORTACAO = frozenset({"matricula", "nome", "id_pseudo"})


def validar_tabela_exportacao(
    df: pd.DataFrame,
    nome_tabela: str,
    limiar_supressao: int = LIMIAR_SUPRESSAO,
) -> None:
    """Bloqueia exportação se houver identificador proibido ou célula 0 < n < limiar."""
    colunas_proibidas = [
        col
        for col in df.columns
        if str(col).strip().lower() in COLUNAS_PROIBIDAS_EXPORTACAO
    ]
    if colunas_proibidas:
        raise ValueError(
            f"Bloqueio de privacidade na tabela '{nome_tabela}': "
            f"colunas proibidas presentes ({colunas_proibidas})."
        )

    if "n" not in df.columns and "n_grupo" not in df.columns:
        return

    tem_flag_suprimido = "suprimido" in df.columns
    for idx in df.index:
        suprimido = bool(df.loc[idx, "suprimido"]) if tem_flag_suprimido else False
        valor_n = df.loc[idx, "n"] if "n" in df.columns else None

        if suprimido and pd.notna(valor_n):
            raise ValueError(
                f"Bloqueio de privacidade na tabela '{nome_tabela}': "
                f"célula suprimida ainda expõe n={valor_n}."
            )

        if (
            suprimido
            and "percentual" in df.columns
            and pd.notna(df.loc[idx, "percentual"])
        ):
            raise ValueError(
                f"Bloqueio de privacidade na tabela '{nome_tabela}': "
                "célula suprimida ainda expõe percentual."
            )

        if (
            suprimido
            and "n_grupo" in df.columns
            and pd.notna(df.loc[idx, "n_grupo"])
        ):
            raise ValueError(
                f"Bloqueio de privacidade na tabela '{nome_tabela}': "
                f"célula suprimida ainda expõe n_grupo={df.loc[idx, 'n_grupo']}."
            )

        if "n_grupo" in df.columns:
            valor_n_grupo = df.loc[idx, "n_grupo"]
            if not suprimido and pd.isna(valor_n_grupo):
                raise ValueError(
                    f"Bloqueio de privacidade na tabela '{nome_tabela}': "
                    "célula não suprimida sem n_grupo."
                )
        else:
            valor_n_grupo = None

        if pd.notna(valor_n_grupo):
            valor_grupo = float(valor_n_grupo)
            if not suprimido and valor_grupo < limiar_supressao:
                raise ValueError(
                    f"Bloqueio de privacidade na tabela '{nome_tabela}': "
                    "célula não suprimida com "
                    f"n_grupo < {limiar_supressao} (n_grupo={valor_n_grupo})."
                )

        if pd.notna(valor_n):
            valor_num = float(valor_n)
            if (
                "n_grupo" in df.columns
                and not suprimido
                and valor_num < limiar_supressao
            ):
                raise ValueError(
                    f"Bloqueio de privacidade na tabela '{nome_tabela}': "
                    f"célula não suprimida com n < {limiar_supressao} (n={valor_n})."
                )
            if 0 < valor_num < limiar_supressao:
                raise ValueError(
                    f"Bloqueio de privacidade na tabela '{nome_tabela}': "
                    f"célula não suprimida com 0 < n < {limiar_supressao} (n={valor_n})."
                )


def _extrair_anos_disponiveis(tabelas: dict[str, pd.DataFrame]) -> list[int]:
    """Coleta e ordena os anos presentes nas tabelas agregadas."""
    anos: set[int] = set()
    for df in tabelas.values():
        for col_ano in ("ano", "ano_ingresso", "ano_referencia"):
            if col_ano in df.columns:
                valores = pd.to_numeric(df[col_ano].dropna(), errors="coerce").dropna()
                anos.update(int(v) for v in valores)
    return sorted(anos)


def _normalizar_valor_json(valor: Any) -> Any:
    """Converte tipos pandas/numpy em tipos JSON nativos."""
    if valor is None or pd.isna(valor):
        return None
    if isinstance(valor, (np.bool_, bool)):
        return bool(valor)
    if isinstance(valor, (np.integer, int)):
        return int(valor)
    if isinstance(valor, (np.floating, float)):
        return float(valor)
    return str(valor)


def _dataframe_para_registros_json(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Serializa DataFrame para lista de dicionários compatível com json.dumps."""
    registros: list[dict[str, Any]] = []
    for _, linha in df.iterrows():
        registros.append(
            {str(col): _normalizar_valor_json(linha[col]) for col in df.columns}
        )
    return registros


def _preparar_csv(
    df: pd.DataFrame,
    versao_esquema: str,
    data_geracao: str,
) -> pd.DataFrame:
    """Adiciona metadados mínimos ao CSV mantendo valores suprimidos vazios."""
    df_csv = df.copy()
    for col in ("n", "percentual"):
        if col in df_csv.columns:
            df_csv[col] = df_csv[col].where(df_csv[col].notna(), pd.NA)
    df_csv["versao_esquema"] = versao_esquema
    df_csv["data_geracao"] = data_geracao
    return df_csv


def _gravar_arquivos_atomicos(pendentes: list[tuple[Path, str]]) -> list[Path]:
    """Grava pares (destino, conteudo_texto) via arquivos temporários com rollback."""
    temporarios: list[tuple[Path, Path]] = []
    token = uuid4().hex
    try:
        for destino, conteudo in pendentes:
            tmp_path = destino.parent / f".tmp_{destino.name}_{token}"
            tmp_path.write_text(conteudo, encoding="utf-8")
            temporarios.append((tmp_path, destino))

        finais: list[Path] = []
        for tmp_path, destino in temporarios:
            os.replace(tmp_path, destino)
            finais.append(destino)
        return finais
    except Exception:
        for tmp_path, _ in temporarios:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
        raise


def exportar_agregados(
    tabelas: dict[str, pd.DataFrame],
    *,
    diretorio_saida: Path | None = None,
    limiar_supressao: int = LIMIAR_SUPRESSAO,
    versao_esquema: str | None = None,
    data_geracao: str | None = None,
    anos_disponiveis: list[int] | None = None,
    caminho_dicionario: Path | None = None,
) -> list[Path]:
    """Valida e exporta todas as tabelas agregadas em JSON e CSV para publicação estática."""
    if not tabelas:
        raise ValueError("Nenhuma tabela agregada fornecida para exportação.")

    for nome_tabela, df in tabelas.items():
        validar_tabela_exportacao(
            df,
            nome_tabela=nome_tabela,
            limiar_supressao=limiar_supressao,
        )

    versao = versao_esquema or str(carregar_dicionario(caminho_dicionario)["versao"])
    timestamp = data_geracao or datetime.now(UTC).isoformat()
    anos = (
        sorted(int(a) for a in anos_disponiveis)
        if anos_disponiveis is not None
        else _extrair_anos_disponiveis(tabelas)
    )

    destino_dir = diretorio_saida or CAMINHOS.public_data
    destino_dir.mkdir(parents=True, exist_ok=True)

    pendentes: list[tuple[Path, str]] = []
    for nome_tabela, df in sorted(tabelas.items()):
        metadados_tabela = {
            "tabela": nome_tabela,
            "versao_esquema": versao,
            "data_geracao": timestamp,
            "limiar_supressao": limiar_supressao,
            "anos_disponiveis": anos,
        }
        payload_json = {
            "metadados": metadados_tabela,
            "dados": _dataframe_para_registros_json(df),
        }
        conteudo_json = json.dumps(payload_json, ensure_ascii=False, indent=2)
        pendentes.append((destino_dir / f"{nome_tabela}.json", conteudo_json))

        df_csv = _preparar_csv(df, versao_esquema=versao, data_geracao=timestamp)
        conteudo_csv = df_csv.to_csv(index=False, na_rep="")
        pendentes.append((destino_dir / f"{nome_tabela}.csv", conteudo_csv))

    manifesto = {
        "versao_esquema": versao,
        "data_geracao": timestamp,
        "limiar_supressao": limiar_supressao,
        "anos_disponiveis": anos,
        "tabelas": sorted(tabelas.keys()),
    }
    pendentes.append(
        (
            destino_dir / "manifesto.json",
            json.dumps(manifesto, ensure_ascii=False, indent=2),
        )
    )

    return _gravar_arquivos_atomicos(pendentes)


def exportar_json(
    tabelas: dict[str, pd.DataFrame],
    *,
    diretorio_saida: Path | None = None,
    limiar_supressao: int = LIMIAR_SUPRESSAO,
    versao_esquema: str | None = None,
    data_geracao: str | None = None,
    anos_disponiveis: list[int] | None = None,
    caminho_dicionario: Path | None = None,
) -> list[Path]:
    """Alias compatível que exporta os agregados suprimidos em JSON e CSV."""
    return exportar_agregados(
        tabelas,
        diretorio_saida=diretorio_saida,
        limiar_supressao=limiar_supressao,
        versao_esquema=versao_esquema,
        data_geracao=data_geracao,
        anos_disponiveis=anos_disponiveis,
        caminho_dicionario=caminho_dicionario,
    )
