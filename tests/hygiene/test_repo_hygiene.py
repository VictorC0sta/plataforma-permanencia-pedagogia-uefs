from pathlib import Path

import pytest


@pytest.mark.hygiene
def test_gitignore_bloqueia_caminhos_sensiveis() -> None:
    """Garante que diretórios de dados sensíveis e .env estejam no .gitignore."""
    root = Path(__file__).resolve().parents[2]
    gitignore = root / ".gitignore"
    assert gitignore.exists(), ".gitignore não encontrado na raiz do repositório."

    linhas = {
        linha.strip()
        for linha in gitignore.read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.strip().startswith("#")
    }

    esperados = ("data/raw", "data/interim", "data/processed", ".env")
    for caminho in esperados:
        assert any(
            linha == caminho or linha == f"{caminho}/" for linha in linhas
        ), f"Caminho obrigatório ausente no .gitignore: {caminho}"
