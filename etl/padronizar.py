"""Padroniza colunas e domínios das planilhas anuais de origem (US05)."""

import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from etl.config import CAMINHOS
from etl.schema import carregar_dicionario
from etl.sinteticos import carregar_mapeamento

FONTES_VALIDAS = {"PROGRAD", "PROPAAE"}
EXTENSOES_SUPORTADAS = (".csv", ".xlsx")


def _validar_fonte(fonte: str) -> str:
    """Normaliza e valida o nome da fonte de dados."""
    fonte_norm = fonte.strip().upper()
    if fonte_norm not in FONTES_VALIDAS:
        raise ValueError(
            f"Fonte desconhecida '{fonte}'. Use uma das opções: {sorted(FONTES_VALIDAS)}."
        )
    return fonte_norm


def _resolver_caminho_entrada(
    ano: int,
    fonte: str,
    diretorio_entrada: Path | None = None,
    caminho_arquivo: Path | None = None,
) -> Path:
    """Localiza o arquivo CSV ou XLSX de entrada para o ano e fonte informados."""
    if caminho_arquivo is not None:
        if not caminho_arquivo.exists():
            raise FileNotFoundError(f"Arquivo de entrada não encontrado: {caminho_arquivo}.")
        if caminho_arquivo.suffix.lower() not in EXTENSOES_SUPORTADAS:
            raise ValueError(
                f"Formato de arquivo não suportado: '{caminho_arquivo.suffix}'. "
                f"Use {EXTENSOES_SUPORTADAS}."
            )
        return caminho_arquivo

    base = diretorio_entrada or CAMINHOS.data_raw
    prefixo = f"{fonte.lower()}_{ano}"
    # SUPOSIÇÃO: Arquivos brutos em data/raw seguem o padrão {fonte}_{ano}.csv ou .xlsx.
    for extensao in EXTENSOES_SUPORTADAS:
        candidato = base / f"{prefixo}{extensao}"
        if candidato.exists():
            return candidato

    raise FileNotFoundError(
        f"Arquivo de entrada para {fonte} ({ano}) não encontrado em {base}. "
        f"Esperado '{prefixo}.csv' ou '{prefixo}.xlsx'."
    )


def ler_arquivo_bruto(
    caminho: Path,
    colunas_texto: set[str] | None = None,
    encoding: str = "utf-8",
) -> pd.DataFrame:
    """Lê planilha CSV ou XLSX garantindo mensagens claras para falhas de arquivo/codificação."""
    if not caminho.exists():
        raise FileNotFoundError(f"Arquivo de entrada não encontrado: {caminho}.")

    extensao = caminho.suffix.lower()
    dtype_map: dict[str, Any] | None = (
        {col: str for col in colunas_texto} if colunas_texto else None
    )

    if extensao == ".csv":
        try:
            df = pd.read_csv(caminho, encoding=encoding, dtype=dtype_map)
        except UnicodeDecodeError as exc:
            raise ValueError(
                f"Falha de codificação ao ler o arquivo CSV '{caminho}' "
                f"com encoding '{encoding}': {exc}."
            ) from exc
        except pd.errors.EmptyDataError as exc:
            raise ValueError(f"O arquivo CSV '{caminho}' está vazio.") from exc
        except pd.errors.ParserError as exc:
            raise ValueError(
                f"Falha de formatação ao analisar o arquivo CSV '{caminho}': {exc}."
            ) from exc
    elif extensao == ".xlsx":
        try:
            df = pd.read_excel(caminho, dtype=dtype_map)
        except ValueError as exc:
            raise ValueError(f"Falha ao ler a planilha XLSX '{caminho}': {exc}.") from exc
    else:
        raise ValueError(
            f"Formato de arquivo não suportado: '{extensao}'. Use {EXTENSOES_SUPORTADAS}."
        )

    df.columns = [str(col).strip() for col in df.columns]
    return df


def _normalizar_coluna_texto(serie: pd.Series) -> pd.Series:
    """Converte valores não nulos para string sem espaços extras, mantendo nulos como NaN."""

    def _limpar(valor: Any) -> Any:
        if pd.isna(valor):
            return np.nan
        texto = str(valor).strip()
        return np.nan if texto == "" else texto

    return serie.map(_limpar).astype("object")


def _normalizar_coluna_categorica(
    serie: pd.Series,
    mapa_valores: dict[str, str] | None = None,
) -> pd.Series:
    """Normaliza categorias brutas para os rótulos canônicos preservando valores nulos."""
    mapa = mapa_valores or {}
    mapa_exato = {str(k).strip(): str(v) for k, v in mapa.items()}
    mapa_lower = {str(k).strip().lower(): str(v) for k, v in mapa.items()}

    def _mapear(valor: Any) -> Any:
        if pd.isna(valor):
            return np.nan
        texto = str(valor).strip()
        if texto == "":
            return np.nan
        if texto in mapa_exato:
            return mapa_exato[texto]
        return mapa_lower.get(texto.lower(), texto)

    return serie.map(_mapear).astype("object")


def _normalizar_coluna_inteira(serie: pd.Series, nullable: bool) -> pd.Series:
    """Converte série numérica válida para inteiro; mantém original se houver erro de tipo."""
    try:
        numerica = pd.to_numeric(serie, errors="raise")
    except (TypeError, ValueError):
        return serie

    nao_nulos = numerica.dropna()
    if not nao_nulos.empty and not (nao_nulos % 1 == 0).all():
        return serie

    if nullable:
        return numerica.astype("Int64")
    if numerica.isna().any():
        return serie
    return numerica.astype("int64")


def padronizar_dataframe(
    df_bruto: pd.DataFrame,
    ano: int,
    fonte: str,
    diretorio_mapeamentos: Path | None = None,
    caminho_dicionario: Path | None = None,
) -> pd.DataFrame:
    """Padroniza colunas e categorias de um DataFrame bruto usando o mapeamento do ano."""
    fonte_norm = _validar_fonte(fonte)
    mapeamento_anual = carregar_mapeamento(ano, diretorio_mapeamentos=diretorio_mapeamentos)
    if fonte_norm not in mapeamento_anual:
        raise ValueError(f"Fonte '{fonte_norm}' ausente no mapeamento do ano {ano}.")

    dicionario = carregar_dicionario(caminho_dicionario)
    variaveis_dict = {
        var["nome_padronizado"]: var for var in dicionario["fontes"][fonte_norm]["variaveis"]
    }

    bloco_fonte = mapeamento_anual[fonte_norm]
    mapa_colunas: dict[str, str] = {
        str(k).strip(): str(v).strip() for k, v in bloco_fonte.get("colunas", {}).items()
    }
    mapa_categorias: dict[str, dict[str, str]] = bloco_fonte.get("categorias", {})

    df = df_bruto.copy()
    df.columns = [str(col).strip() for col in df.columns]

    for col in df.columns:
        if col in mapa_colunas:
            destino = mapa_colunas[col]
            if destino not in variaveis_dict:
                warnings.warn(
                    f"Coluna mapeada '{col}' -> '{destino}' em {fonte_norm} ({ano}) "
                    "não consta no dicionário de dados.",
                    UserWarning,
                    stacklevel=2,
                )
        elif col not in variaveis_dict:
            warnings.warn(
                f"Coluna desconhecida '{col}' em {fonte_norm} ({ano}) "
                "não está mapeada no dicionário.",
                UserWarning,
                stacklevel=2,
            )

    df = df.rename(columns=mapa_colunas)
    if df.columns.duplicated().any():
        duplicadas = sorted(set(df.columns[df.columns.duplicated()]))
        raise ValueError(
            f"Colunas duplicadas após padronização em {fonte_norm} ({ano}): {duplicadas}."
        )

    for nome_var, definicao in variaveis_dict.items():
        if nome_var not in df.columns:
            continue

        tipo = definicao["tipo"]
        nullable = bool(definicao.get("nullable", True))
        if tipo == "string":
            df[nome_var] = _normalizar_coluna_texto(df[nome_var])
        elif tipo == "category":
            df[nome_var] = _normalizar_coluna_categorica(
                df[nome_var],
                mapa_valores=mapa_categorias.get(nome_var),
            )
        elif tipo == "int":
            df[nome_var] = _normalizar_coluna_inteira(df[nome_var], nullable=nullable)

    return df


def padronizar_dados(
    ano: int,
    fonte: str,
    diretorio_entrada: Path | None = None,
    diretorio_mapeamentos: Path | None = None,
    caminho_dicionario: Path | None = None,
    caminho_arquivo: Path | None = None,
    encoding: str = "utf-8",
) -> pd.DataFrame:
    """Lê a planilha anual (CSV/XLSX) e retorna DataFrame no esquema canônico."""
    fonte_norm = _validar_fonte(fonte)
    mapeamento_anual = carregar_mapeamento(ano, diretorio_mapeamentos=diretorio_mapeamentos)
    if fonte_norm not in mapeamento_anual:
        raise ValueError(f"Fonte '{fonte_norm}' ausente no mapeamento do ano {ano}.")

    dicionario = carregar_dicionario(caminho_dicionario)
    vars_texto = {
        var["nome_padronizado"]
        for var in dicionario["fontes"][fonte_norm]["variaveis"]
        if var["tipo"] == "string"
    }
    mapa_colunas: dict[str, str] = mapeamento_anual[fonte_norm].get("colunas", {})
    colunas_texto_brutas = {
        bruta for bruta, canonica in mapa_colunas.items() if canonica in vars_texto
    } | vars_texto

    caminho = _resolver_caminho_entrada(
        ano=ano,
        fonte=fonte_norm,
        diretorio_entrada=diretorio_entrada,
        caminho_arquivo=caminho_arquivo,
    )
    df_bruto = ler_arquivo_bruto(
        caminho,
        colunas_texto=colunas_texto_brutas,
        encoding=encoding,
    )
    return padronizar_dataframe(
        df_bruto=df_bruto,
        ano=ano,
        fonte=fonte_norm,
        diretorio_mapeamentos=diretorio_mapeamentos,
        caminho_dicionario=caminho_dicionario,
    )
