"""Orquestra a execução ponta a ponta do pipeline ETL por ano de referência (US09)."""

import argparse
import json
import logging
import os
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pandas as pd

from etl.agregar import agregar_indicadores
from etl.config import CAMINHOS, LIMIAR_SUPRESSAO
from etl.cruzar import cruzar_bases
from etl.exportar import exportar_agregados
from etl.padronizar import padronizar_dados
from etl.pseudonimizar import _verificar_ausencia_identificadores, pseudonimizar
from etl.schema import carregar_dicionario
from etl.validar import validar_dados

logger = logging.getLogger("etl.pipeline")


@dataclass(frozen=True)
class RegistroExecucao:
    """Resumo estruturado de uma execução do pipeline ETL."""

    ano: int
    linhas_prograd: int
    linhas_propaae: int
    linhas_total: int
    versao_esquema: str
    timestamp: str
    caminhos_processed: tuple[Path, ...]
    exportado: bool = False
    arquivos_exportados: tuple[Path, ...] = ()
    modo_cruzamento: str | None = None
    taxa_correspondencia: float | None = None
    registros_veteranos_sem_par: int | None = None

    def como_dict(self) -> dict[str, object]:
        """Converte o registro para dicionário serializável em JSON."""
        return {
            "evento": "pipeline_concluido",
            "ano": self.ano,
            "linhas_prograd": self.linhas_prograd,
            "linhas_propaae": self.linhas_propaae,
            "linhas_total": self.linhas_total,
            "versao_esquema": self.versao_esquema,
            "timestamp": self.timestamp,
            "caminhos_processed": [str(p) for p in self.caminhos_processed],
            "exportado": self.exportado,
            "total_arquivos_exportados": len(self.arquivos_exportados),
            "modo_cruzamento": self.modo_cruzamento,
            "taxa_correspondencia": self.taxa_correspondencia,
            "registros_veteranos_sem_par": self.registros_veteranos_sem_par,
        }


def _gravar_interim_atomico(
    itens: list[tuple[Path, str, int, pd.DataFrame]],
) -> list[Path]:
    """Grava arquivos Parquet em data/interim via arquivos temporários com rollback."""
    token = uuid4().hex
    pendentes: list[tuple[Path, Path]] = []
    try:
        for destino_dir, fonte, ano, df in itens:
            _verificar_ausencia_identificadores(df)
            destino_dir.mkdir(parents=True, exist_ok=True)
            alvo = destino_dir / f"{fonte.lower()}_{ano}.parquet"
            tmp = destino_dir / f".tmp_{fonte.lower()}_{ano}_{token}.parquet"
            df.to_parquet(tmp, index=False)
            pendentes.append((tmp, alvo))

        finais: list[Path] = []
        for tmp, alvo in pendentes:
            os.replace(tmp, alvo)
            finais.append(alvo)
        return finais
    except Exception:
        for tmp, _ in pendentes:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
        raise


def _gravar_particoes_atomicas(
    particoes: list[tuple[Path, int, pd.DataFrame]],
) -> list[Path]:
    """Grava partições Parquet ano={ano} de forma idempotente e atômica."""
    token = uuid4().hex
    preparadas: list[tuple[Path, Path, Path]] = []
    backups: list[tuple[Path, Path]] = []

    try:
        for base_dir, ano, df in particoes:
            _verificar_ausencia_identificadores(df)
            base_dir.mkdir(parents=True, exist_ok=True)
            tmp_dir = base_dir / f".tmp_ano_{ano}_{token}"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            tmp_arquivo = tmp_dir / "dados.parquet"
            df.to_parquet(tmp_arquivo, index=False)
            destino_dir = base_dir / f"ano={ano}"
            backup_dir = base_dir / f".bak_ano_{ano}_{token}"
            preparadas.append((tmp_dir, destino_dir, backup_dir))

        finais: list[Path] = []
        for tmp_dir, destino_dir, backup_dir in preparadas:
            if destino_dir.exists():
                destino_dir.rename(backup_dir)
                backups.append((destino_dir, backup_dir))
            tmp_dir.rename(destino_dir)
            finais.append(destino_dir / "dados.parquet")

        for _, backup_dir in backups:
            if backup_dir.exists():
                shutil.rmtree(backup_dir, ignore_errors=True)

        return finais
    except Exception:
        for tmp_dir, destino_dir, _ in preparadas:
            if tmp_dir.exists():
                shutil.rmtree(tmp_dir, ignore_errors=True)
            if destino_dir.exists() and not any(d == destino_dir for d, _ in backups):
                shutil.rmtree(destino_dir, ignore_errors=True)
        for destino_dir, backup_dir in backups:
            if backup_dir.exists() and not destino_dir.exists():
                backup_dir.rename(destino_dir)
        raise


def _ler_particoes_processed(base_dir: Path) -> pd.DataFrame:
    """Lê todas as partições ano=*/dados.parquet gravadas em processed."""
    if not base_dir.exists():
        return pd.DataFrame()

    arquivos = sorted(base_dir.glob("ano=*/dados.parquet"))
    if not arquivos:
        return pd.DataFrame()

    partes: list[pd.DataFrame] = []
    for arquivo in arquivos:
        df_parte = pd.read_parquet(arquivo)
        ano_str = arquivo.parent.name.split("=", 1)[1]
        df_parte["ano"] = int(ano_str)
        partes.append(df_parte)

    return pd.concat(partes, ignore_index=True)


def executar_pipeline(
    ano: int,
    *,
    dir_entrada: Path | None = None,
    dir_interim: Path | None = None,
    dir_processed: Path | None = None,
    dir_public: Path | None = None,
    dir_mapeamentos: Path | None = None,
    caminho_dicionario: Path | None = None,
    caminho_env: Path | None = None,
    exportar: bool = False,
    limiar_supressao: int = LIMIAR_SUPRESSAO,
) -> RegistroExecucao:
    """Executa padronização, pseudonimização, validação, escrita Parquet e exportação."""
    entrada = dir_entrada or CAMINHOS.data_raw
    interim = dir_interim or CAMINHOS.data_interim
    processed = dir_processed or CAMINHOS.data_processed
    public_dir = dir_public or CAMINHOS.public_data

    dicionario = carregar_dicionario(caminho_dicionario)
    versao_esquema = str(dicionario["versao"])

    df_prograd_pad = padronizar_dados(
        ano=ano,
        fonte="PROGRAD",
        diretorio_entrada=entrada,
        diretorio_mapeamentos=dir_mapeamentos,
        caminho_dicionario=caminho_dicionario,
    )
    df_propaae_pad = padronizar_dados(
        ano=ano,
        fonte="PROPAAE",
        diretorio_entrada=entrada,
        diretorio_mapeamentos=dir_mapeamentos,
        caminho_dicionario=caminho_dicionario,
    )

    df_prograd_pseudo = pseudonimizar(
        df_prograd_pad,
        salvar=False,
        caminho_env=caminho_env,
    )
    df_propaae_pseudo = pseudonimizar(
        df_propaae_pad,
        salvar=False,
        caminho_env=caminho_env,
    )

    validar_dados(
        df_prograd_pseudo,
        fonte="PROGRAD",
        caminho_dicionario=caminho_dicionario,
        pseudonimizado=True,
        levantar_erro=True,
    )
    validar_dados(
        df_propaae_pseudo,
        fonte="PROPAAE",
        caminho_dicionario=caminho_dicionario,
        pseudonimizado=True,
        levantar_erro=True,
    )

    _gravar_interim_atomico(
        [
            (interim, "PROGRAD", ano, df_prograd_pseudo),
            (interim, "PROPAAE", ano, df_propaae_pseudo),
        ]
    )
    caminhos_processed = _gravar_particoes_atomicas(
        [
            (processed / "prograd", ano, df_prograd_pseudo),
            (processed / "propaae", ano, df_propaae_pseudo),
        ]
    )

    arquivos_exportados: list[Path] = []
    modo_cruzamento: str | None = None
    taxa_correspondencia: float | None = None
    registros_veteranos_sem_par: int | None = None

    if exportar:
        df_prograd_all = _ler_particoes_processed(processed / "prograd")
        df_propaae_all = _ler_particoes_processed(processed / "propaae")

        resultado_cruz = cruzar_bases(
            df_prograd_all,
            df_propaae_all,
            limiar_supressao=limiar_supressao,
        )
        modo_cruzamento = resultado_cruz.metricas.modo
        taxa_correspondencia = resultado_cruz.metricas.taxa_correspondencia
        registros_veteranos_sem_par = (
            resultado_cruz.metricas.registros_veteranos_sem_par
        )

        df_cruzado_ind = (
            resultado_cruz.dados
            if resultado_cruz.metricas.modo == "individual"
            else None
        )
        tabelas = agregar_indicadores(
            df_prograd=df_prograd_all,
            df_propaae=df_propaae_all,
            df_cruzado=df_cruzado_ind,
            limiar=limiar_supressao,
            caminho_dicionario=caminho_dicionario,
        )
        arquivos_exportados = exportar_agregados(
            tabelas,
            diretorio_saida=public_dir,
            limiar_supressao=limiar_supressao,
            versao_esquema=versao_esquema,
            caminho_dicionario=caminho_dicionario,
        )

    timestamp = datetime.now(UTC).isoformat()
    registro = RegistroExecucao(
        ano=ano,
        linhas_prograd=len(df_prograd_pseudo),
        linhas_propaae=len(df_propaae_pseudo),
        linhas_total=len(df_prograd_pseudo) + len(df_propaae_pseudo),
        versao_esquema=versao_esquema,
        timestamp=timestamp,
        caminhos_processed=tuple(caminhos_processed),
        exportado=exportar,
        arquivos_exportados=tuple(arquivos_exportados),
        modo_cruzamento=modo_cruzamento,
        taxa_correspondencia=taxa_correspondencia,
        registros_veteranos_sem_par=registros_veteranos_sem_par,
    )
    logger.info(json.dumps(registro.como_dict(), ensure_ascii=False))
    return registro


def criar_parser() -> argparse.ArgumentParser:
    """Cria o parser CLI para execução do pipeline por ano de referência."""
    parser = argparse.ArgumentParser(
        prog="python -m etl.pipeline",
        description="Orquestrador do pipeline ETL de permanência em Pedagogia (UEFS).",
    )
    parser.add_argument(
        "--ano",
        type=int,
        required=True,
        help="Ano de referência para processamento dos dados.",
    )
    parser.add_argument(
        "--dir-entrada",
        type=Path,
        default=CAMINHOS.data_raw,
        help="Diretório com os arquivos de entrada (ex.: data/raw ou data/synthetic).",
    )
    parser.add_argument(
        "--exportar",
        action="store_true",
        default=False,
        help="Atualiza os agregados públicos em web/public/data/ após processar.",
    )
    parser.add_argument(
        "--limiar-supressao",
        type=int,
        default=LIMIAR_SUPRESSAO,
        help="Limiar mínimo de células exibidas (padrão: 5).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada da CLI do pipeline."""
    if not logging.getLogger().handlers and not logger.handlers:
        logging.basicConfig(level=logging.INFO, format="%(message)s")

    parser = criar_parser()
    args = parser.parse_args(argv)
    executar_pipeline(
        args.ano,
        dir_entrada=args.dir_entrada,
        exportar=args.exportar,
        limiar_supressao=args.limiar_supressao,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
