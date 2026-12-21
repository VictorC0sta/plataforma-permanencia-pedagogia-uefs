from dataclasses import dataclass
from pathlib import Path

LIMIAR_SUPRESSAO: int = 5
ANOS_ATIVOS: list[int] = [2024, 2025, 2026]

MAPA_MODALIDADE_PLURIANUAL: dict[str, str] = {
    "Ampla Concorrência": "Ampla Concorrência",
    "Cota Escola Pública": "Cotas",
    "Cota PPI": "Cotas",
    "Cota Indígena": "Cotas",
    "Cota Quilombola": "Cotas",
    "Cota Cigano": "Cotas",
    "Cota Trans/Travesti/Transgênero": "Cotas",
    "Cota PcD": "Cotas",
}

MAPA_RENDA_PLURIANUAL: dict[str, str] = {
    "Até 1 SM": "Até 1,5 SM",
    "Mais de 1 a 1,5 SM": "Até 1,5 SM",
    "Mais de 1,5 a 3 SM": "Mais de 1,5 SM",
    "Mais de 3 a 5 SM": "Mais de 1,5 SM",
    "Acima de 5 SM": "Mais de 1,5 SM",
}

MAPA_RACA_COR_PLURIANUAL: dict[str, str] = {
    "Preta": "Preta/Parda",
    "Parda": "Preta/Parda",
    "Branca": "Outras",
    "Amarela": "Outras",
    "Indígena": "Outras",
    "Não declarada": "Outras",
}

# SUPOSIÇÃO: residência, restaurante e auxílio residente compõem Moradia/Alimentação.
MAPA_ACAO_PLURIANUAL: dict[str, str] = {
    "Residência Universitária": "Moradia/Alimentação",
    "Restaurante Universitário": "Moradia/Alimentação",
    "Auxílio Residente": "Moradia/Alimentação",
    "Auxílio Permanência": "Demais",
    "Auxílio Emergencial": "Demais",
    "Apoio a Entidades Estudantis": "Demais",
    "Apoio Psicossocial/Pedagógico/Clínico": "Demais",
    "Apoio a Ações Culturais/Desportivas/Recreativas": "Demais",
}

MAPAS_RECLASSIFICACAO_PLURIANUAL: dict[str, dict[str, str]] = {
    "modalidade_ingresso": MAPA_MODALIDADE_PLURIANUAL,
    "faixa_renda_familiar": MAPA_RENDA_PLURIANUAL,
    "raca_cor": MAPA_RACA_COR_PLURIANUAL,
    "acao_permanencia": MAPA_ACAO_PLURIANUAL,
}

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
