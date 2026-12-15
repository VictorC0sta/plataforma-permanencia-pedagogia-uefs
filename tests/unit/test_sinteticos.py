"""Testes unitários do gerador de dados sintéticos (US04)."""

from pathlib import Path

import pandas as pd
import pytest

from etl.config import ANOS_ATIVOS
from etl.schema import get_schema_prograd, get_schema_propaae
from etl.sinteticos import carregar_mapeamento, gerar_sinteticos, main

pytestmark = pytest.mark.unit


def _padronizar_para_validacao(
    df_bruto: pd.DataFrame,
    ano: int,
    fonte: str,
) -> pd.DataFrame:
    """Aplica o mapeamento bruto -> canônico para validar dados sintéticos contra o schema."""
    mapeamento = carregar_mapeamento(ano)[fonte]
    df = df_bruto.rename(columns=mapeamento["colunas"]).copy()
    for coluna, mapa_cat in mapeamento["categorias"].items():
        df[coluna] = df[coluna].replace(mapa_cat)
    return df


def test_idempotencia_por_semente(tmp_path: Path) -> None:
    dir_exec1 = tmp_path / "exec1"
    dir_exec2 = tmp_path / "exec2"
    dir_outra_seed = tmp_path / "exec_seed_99"

    dfs_1 = gerar_sinteticos(seed=42, diretorio_saida=dir_exec1)
    dfs_2 = gerar_sinteticos(seed=42, diretorio_saida=dir_exec2)
    dfs_outra = gerar_sinteticos(seed=99, diretorio_saida=dir_outra_seed)

    assert set(dfs_1.keys()) == set(dfs_2.keys())
    for chave, df1 in dfs_1.items():
        pd.testing.assert_frame_equal(df1, dfs_2[chave])
        arquivo1 = (dir_exec1 / f"{chave}.csv").read_text(encoding="utf-8")
        arquivo2 = (dir_exec2 / f"{chave}.csv").read_text(encoding="utf-8")
        assert arquivo1 == arquivo2

    diferentes = any(not dfs_1[chave].equals(dfs_outra[chave]) for chave in dfs_1)
    assert diferentes


@pytest.mark.parametrize("taxa_esperada", [0.80, 0.60])
def test_taxa_correspondencia_matriculas_entre_prograd_e_propaae(
    tmp_path: Path,
    taxa_esperada: float,
) -> None:
    dfs = gerar_sinteticos(
        seed=42,
        n_prograd=120,
        n_propaae=60,
        taxa_correspondencia=taxa_esperada,
        diretorio_saida=tmp_path,
    )

    todas_prograd: set[str] = set()
    todas_propaae: set[str] = set()

    for ano in ANOS_ATIVOS:
        mapeamento = carregar_mapeamento(ano)
        col_mat_prograd = next(
            bruta
            for bruta, canon in mapeamento["PROGRAD"]["colunas"].items()
            if canon == "matricula"
        )
        col_mat_propaae = next(
            bruta
            for bruta, canon in mapeamento["PROPAAE"]["colunas"].items()
            if canon == "matricula"
        )

        mats_prograd = set(dfs[f"prograd_{ano}"][col_mat_prograd].astype(str))
        mats_propaae = set(dfs[f"propaae_{ano}"][col_mat_propaae].astype(str))

        taxa_anual = len(mats_prograd & mats_propaae) / len(mats_propaae)
        assert abs(taxa_anual - taxa_esperada) <= 0.05

        todas_prograd.update(mats_prograd)
        todas_propaae.update(mats_propaae)

    taxa_geral = len(todas_prograd & todas_propaae) / len(todas_propaae)
    assert abs(taxa_geral - taxa_esperada) <= 0.05


def test_sinteticos_geram_colunas_sujas_nulos_e_validam_apos_padronizacao(
    tmp_path: Path,
) -> None:
    dfs = gerar_sinteticos(seed=42, diretorio_saida=tmp_path)

    schema_prograd = get_schema_prograd()
    schema_propaae = get_schema_propaae()

    colunas_prograd_por_ano: list[tuple[str, ...]] = []
    for ano in ANOS_ATIVOS:
        arquivo_prograd = tmp_path / f"prograd_{ano}.csv"
        arquivo_propaae = tmp_path / f"propaae_{ano}.csv"
        assert arquivo_prograd.exists()
        assert arquivo_propaae.exists()

        df_prograd_bruto = dfs[f"prograd_{ano}"]
        df_propaae_bruto = dfs[f"propaae_{ano}"]
        colunas_prograd_por_ano.append(tuple(df_prograd_bruto.columns))

        df_prograd_pad = _padronizar_para_validacao(df_prograd_bruto, ano=ano, fonte="PROGRAD")
        df_propaae_pad = _padronizar_para_validacao(df_propaae_bruto, ano=ano, fonte="PROPAAE")

        colunas_anulaveis = [
            "faixa_renda_familiar",
            "escolaridade_mae",
            "escolaridade_pai",
            "tipo_escola_origem",
            "raca_cor",
            "genero",
            "situacao_trabalho",
        ]
        assert df_prograd_pad[colunas_anulaveis].isna().any().any()
        assert not df_prograd_pad["matricula"].isna().any()
        assert not df_propaae_pad["matricula"].isna().any()

        schema_prograd.validate(df_prograd_pad, lazy=True)
        schema_propaae.validate(df_propaae_pad, lazy=True)

    assert len(set(colunas_prograd_por_ano)) == len(ANOS_ATIVOS)


def test_taxa_correspondencia_invalida_gera_erro(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        gerar_sinteticos(taxa_correspondencia=1.2, diretorio_saida=tmp_path)

    with pytest.raises(ValueError):
        gerar_sinteticos(taxa_correspondencia=-0.1, diretorio_saida=tmp_path)


def test_cli_sinteticos_executa_e_grava_arquivos(tmp_path: Path) -> None:
    codigo = main(["--seed", "42", "--saida", str(tmp_path)])
    assert codigo == 0

    for ano in ANOS_ATIVOS:
        assert (tmp_path / f"prograd_{ano}.csv").exists()
        assert (tmp_path / f"propaae_{ano}.csv").exists()
