"""Testes unitários e de privacidade da pseudonimização da matrícula (US06)."""

from pathlib import Path

import pandas as pd
import pytest

from etl.pseudonimizar import pseudonimizar

pytestmark = [pytest.mark.unit, pytest.mark.privacy]


def test_determinismo_mesma_matricula_mesma_chave_em_anos_distintos(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PSEUDO_KEY", "chave-secreta-deterministica")

    df_2024 = pd.DataFrame(
        {
            "matricula": ["202410001", "202410002"],
            "ano_referencia": [2024, 2024],
            "acao_permanencia": ["Auxílio Moradia", "Auxílio Transporte"],
            "status_beneficio": ["Ativo", "Ativo"],
        }
    )
    df_2025 = pd.DataFrame(
        {
            "matricula": [" 202410001 ", "202510009"],
            "ano_referencia": [2025, 2025],
            "acao_permanencia": ["Alimentação / Bandejão", "Auxílio-Creche"],
            "status_beneficio": ["Concluído", "Ativo"],
        }
    )

    res_2024 = pseudonimizar(df_2024)
    res_2025 = pseudonimizar(df_2025)

    assert res_2024.loc[0, "id_pseudo"] == res_2025.loc[0, "id_pseudo"]
    assert res_2024.loc[0, "id_pseudo"] != res_2024.loc[1, "id_pseudo"]
    assert len(str(res_2024.loc[0, "id_pseudo"])) == 64


def test_chaves_diferentes_geram_hashes_diferentes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    df = pd.DataFrame(
        {
            "matricula": ["202410001"],
            "ano_referencia": [2024],
        }
    )

    monkeypatch.setenv("PSEUDO_KEY", "chave-alpha")
    res_alpha = pseudonimizar(df)

    monkeypatch.setenv("PSEUDO_KEY", "chave-beta")
    res_beta = pseudonimizar(df)

    assert res_alpha.loc[0, "id_pseudo"] != res_beta.loc[0, "id_pseudo"]


def test_ausencia_ou_vazio_de_pseudo_key_levanta_runtime_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    df = pd.DataFrame({"matricula": ["202410001"], "ano_referencia": [2024]})
    env_inexistente = tmp_path / ".env_ausente"

    monkeypatch.delenv("PSEUDO_KEY", raising=False)
    with pytest.raises(RuntimeError, match="PSEUDO_KEY"):
        pseudonimizar(df, caminho_env=env_inexistente)

    monkeypatch.setenv("PSEUDO_KEY", "   ")
    with pytest.raises(RuntimeError, match="PSEUDO_KEY"):
        pseudonimizar(df, caminho_env=env_inexistente)


def test_suporte_opcional_a_arquivo_dotenv(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("PSEUDO_KEY", raising=False)
    arquivo_env = tmp_path / ".env"
    arquivo_env.write_text('PSEUDO_KEY="chave-do-dotenv"\n', encoding="utf-8")

    df = pd.DataFrame({"matricula": ["202410001"], "ano_referencia": [2024]})
    resultado = pseudonimizar(df, caminho_env=arquivo_env)

    monkeypatch.setenv("PSEUDO_KEY", "chave-do-dotenv")
    resultado_env = pseudonimizar(df)
    assert resultado.loc[0, "id_pseudo"] == resultado_env.loc[0, "id_pseudo"]


def test_remove_matricula_e_nome_no_retorno_e_em_interim(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("PSEUDO_KEY", "chave-segura")
    df = pd.DataFrame(
        {
            "matricula": ["202410001", "202410002"],
            "nome": ["Maria Silva", "João Souza"],
            "ano_referencia": [2024, 2024],
            "acao_permanencia": ["Auxílio Moradia", "Auxílio Transporte"],
            "status_beneficio": ["Ativo", "Concluído"],
        }
    )

    resultado = pseudonimizar(
        df,
        ano=2024,
        fonte="PROPAAE",
        diretorio_interim=tmp_path,
        salvar=True,
    )

    assert "id_pseudo" in resultado.columns
    assert "matricula" not in resultado.columns
    assert "nome" not in resultado.columns

    arquivo_interim = tmp_path / "propaae_2024.parquet"
    assert arquivo_interim.exists()
    df_lido = pd.read_parquet(arquivo_interim)
    assert "id_pseudo" in df_lido.columns
    assert "matricula" not in df_lido.columns
    assert "nome" not in df_lido.columns
