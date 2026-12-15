"""Aplica pseudonimização irreversível em identificadores pessoais (US06)."""

import hashlib
import hmac
import os
from pathlib import Path

import pandas as pd

from etl.config import CAMINHOS

COLUNAS_IDENTIFICADORAS_PROIBIDAS = frozenset({"matricula", "nome"})


def _ler_chave_dotenv(caminho_env: Path) -> str | None:
    """Lê PSEUDO_KEY de um arquivo .env local, caso exista."""
    if not caminho_env.exists() or not caminho_env.is_file():
        return None

    for linha_bruta in caminho_env.read_text(encoding="utf-8").splitlines():
        linha = linha_bruta.strip()
        if not linha or linha.startswith("#"):
            continue
        if linha.startswith("export "):
            linha = linha[len("export ") :].strip()
        chave_env, separador, valor = linha.partition("=")
        if separador != "=":
            continue
        if chave_env.strip() == "PSEUDO_KEY":
            valor_limpo = valor.strip()
            if (
                len(valor_limpo) >= 2
                and valor_limpo[0] == valor_limpo[-1]
                and valor_limpo[0] in {'"', "'"}
            ):
                valor_limpo = valor_limpo[1:-1]
            return valor_limpo
    return None


def obter_pseudo_key(caminho_env: Path | None = None) -> str:
    """Obtém PSEUDO_KEY de os.environ (ou .env local); aborta com RuntimeError se ausente/vazia."""
    if "PSEUDO_KEY" in os.environ:
        chave = os.environ["PSEUDO_KEY"]
    else:
        arquivo_env = caminho_env if caminho_env is not None else CAMINHOS.root / ".env"
        chave = _ler_chave_dotenv(arquivo_env) or ""

    if not chave or not chave.strip():
        raise RuntimeError(
            "PSEUDO_KEY ausente ou vazia. Defina a variável de ambiente PSEUDO_KEY "
            "ou configure-a em um arquivo .env local antes de executar o pipeline."
        )
    return chave


def gerar_id_pseudo(matricula: str | int, chave: str) -> str:
    """Gera identificador pseudonimizado determinístico via HMAC-SHA256."""
    if not chave or not chave.strip():
        raise RuntimeError("PSEUDO_KEY ausente ou vazia.")

    matricula_normalizada = str(matricula).strip()
    if not matricula_normalizada:
        raise ValueError("Matrícula vazia não pode ser pseudonimizada.")

    return hmac.new(
        chave.encode("utf-8"),
        matricula_normalizada.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def _verificar_ausencia_identificadores(df: pd.DataFrame) -> None:
    """Garante que nenhuma coluna identificadora proibida permaneça no DataFrame."""
    restantes = [
        col
        for col in df.columns
        if str(col).strip().lower() in COLUNAS_IDENTIFICADORAS_PROIBIDAS
    ]
    if restantes:
        raise RuntimeError(
            f"Falha de privacidade: colunas identificadoras ainda presentes: {restantes}."
        )


def salvar_interim(
    df_pseudonimizado: pd.DataFrame,
    ano: int,
    fonte: str,
    diretorio_interim: Path | None = None,
) -> Path:
    """Grava o DataFrame já pseudonimizado em data/interim somente após validar remoção de PII."""
    _verificar_ausencia_identificadores(df_pseudonimizado)

    destino_dir = diretorio_interim or CAMINHOS.data_interim
    destino_dir.mkdir(parents=True, exist_ok=True)
    fonte_norm = fonte.strip().lower()
    caminho_saida = destino_dir / f"{fonte_norm}_{ano}.parquet"
    df_pseudonimizado.to_parquet(caminho_saida, index=False)
    return caminho_saida


def pseudonimizar(
    df: pd.DataFrame,
    *,
    ano: int | None = None,
    fonte: str | None = None,
    diretorio_interim: Path | None = None,
    salvar: bool = False,
    chave: str | None = None,
    caminho_env: Path | None = None,
) -> pd.DataFrame:
    """Substitui 'matricula' por 'id_pseudo' (HMAC-SHA256) e remove 'matricula' e 'nome'."""
    chave_efetiva = chave if chave is not None else obter_pseudo_key(caminho_env=caminho_env)
    if not chave_efetiva or not chave_efetiva.strip():
        raise RuntimeError("PSEUDO_KEY ausente ou vazia.")

    if "matricula" not in df.columns:
        raise ValueError("Coluna obrigatória 'matricula' ausente para pseudonimização.")

    if df["matricula"].isna().any():
        raise ValueError("Coluna 'matricula' contém valores nulos e não pode ser pseudonimizada.")

    ids_pseudo = df["matricula"].map(lambda valor: gerar_id_pseudo(valor, chave_efetiva))

    colunas_para_remover = [
        col
        for col in df.columns
        if str(col).strip().lower() in COLUNAS_IDENTIFICADORAS_PROIBIDAS
    ]
    df_resultado = df.drop(columns=colunas_para_remover).copy()
    df_resultado.insert(0, "id_pseudo", ids_pseudo.astype("object"))

    _verificar_ausencia_identificadores(df_resultado)

    if salvar or diretorio_interim is not None:
        if ano is None or fonte is None:
            raise ValueError("Informe 'ano' e 'fonte' para gravar o arquivo em data/interim.")
        salvar_interim(
            df_resultado,
            ano=ano,
            fonte=fonte,
            diretorio_interim=diretorio_interim,
        )

    return df_resultado
