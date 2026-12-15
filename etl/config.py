from dataclasses import dataclass
from pathlib import Path

LIMIAR_SUPRESSAO: int = 5
ANOS_ATIVOS: list[int] = [2024, 2025, 2026]

ROOT_DIR: Path = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class CaminhosProjeto:
    """Centraliza os diretórios de entrada, processamento e publicação."""

    root: Path = ROOT_DIR
    data_raw: Path = ROOT_DIR / "data" / "raw"
    data_interim: Path = ROOT_DIR / "data" / "interim"
    data_processed: Path = ROOT_DIR / "data" / "processed"
    data_synthetic: Path = ROOT_DIR / "data" / "synthetic"
    public_data: Path = ROOT_DIR / "web" / "public" / "data"
    mapeamentos: Path = ROOT_DIR / "etl" / "mapeamentos"
    dicionario: Path = ROOT_DIR / "etl" / "dicionario.yaml"


CAMINHOS = CaminhosProjeto()
