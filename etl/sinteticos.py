"""Gera dados sintéticos para desenvolvimento e testes sem dados reais."""

import argparse
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from etl.config import ANOS_ATIVOS, CAMINHOS
from etl.schema import carregar_dicionario

# SUPOSIÇÃO: Pesos amostrais simulados para refletir tendências esperadas
# no curso de Pedagogia UEFS.
PESOS_CATEGORIAS_SIMULADOS: dict[str, dict[str, float]] = {
    "modalidade_ingresso": {
        "Ampla Concorrência": 0.30,
        "Cota Escola Pública": 0.25,
        "Cota PPI": 0.34,
        "Cota Indígena": 0.03,
        "Cota Quilombola": 0.03,
        "Cota Cigano": 0.01,
        "Cota Trans/Travesti/Transgênero": 0.01,
        "Cota PcD": 0.03,
    },
    "faixa_renda_familiar": {
        "Até 1 SM": 0.32,
        "Mais de 1 a 1,5 SM": 0.28,
        "Mais de 1,5 a 3 SM": 0.24,
        "Mais de 3 a 5 SM": 0.10,
        "Acima de 5 SM": 0.06,
    },
    "tipo_escola_origem": {
        "Pública": 0.72,
        "Privada sem bolsa": 0.08,
        "Privada com bolsa": 0.12,
        "Pública e privada": 0.08,
    },
    "raca_cor": {
        "Preta": 0.28,
        "Parda": 0.48,
        "Branca": 0.16,
        "Amarela": 0.02,
        "Indígena": 0.03,
        "Não declarada": 0.03,
    },
    "genero": {
        "Feminino": 0.78,
        "Masculino": 0.18,
        "Não binário": 0.02,
        "Prefiro não informar": 0.02,
    },
    "situacao_trabalho": {
        "Não trabalha": 0.42,
        "Estágio ou bolsa acadêmica": 0.26,
        "Trabalho formal (CLT/estatutário)": 0.14,
        "Trabalho informal ou autônomo": 0.18,
    },
    # SUPOSIÇÃO: Distribuições simuladas das novas variáveis da PROGRAD.
    "meio_transporte": {
        "A pé/bicicleta": 0.20,
        "Transporte público": 0.40,
        "Transporte próprio": 0.15,
        "Transporte escolar/fretado/carona": 0.25,
    },
    "participa_renda_familiar": {
        "Sim": 0.35,
        "Não": 0.65,
    },
    "tipo_escola_fundamental": {
        "Pública": 0.72,
        "Privada sem bolsa": 0.08,
        "Privada com bolsa": 0.12,
        "Pública e privada": 0.08,
    },
    "expectativa_ensino_superior": {
        "Formação profissional/mercado de trabalho": 0.40,
        "Ascensão social/renda": 0.25,
        "Realização pessoal/conhecimento": 0.25,
        "Outra": 0.10,
    },
    "condicao_moradia": {
        "Casa da família": 0.60,
        "Moradia própria/alugada na cidade": 0.20,
        "Residência universitária": 0.10,
        "Outra": 0.10,
    },
    "lingua_estrangeira": {
        "Nenhuma": 0.45,
        "Inglês": 0.35,
        "Espanhol": 0.15,
        "Outra": 0.05,
    },
    "acesso_computador": {
        "Sim": 0.80,
        "Não": 0.20,
    },
    "acesso_internet": {
        "Sim": 0.92,
        "Não": 0.08,
    },
    # SUPOSIÇÃO: Distribuição uniforme na ausência de frequências reais da PROPAAE.
    "acao_permanencia": {
        "Residência Universitária": 0.125,
        "Restaurante Universitário": 0.125,
        "Auxílio Residente": 0.125,
        "Auxílio Permanência": 0.125,
        "Auxílio Emergencial": 0.125,
        "Apoio a Entidades Estudantis": 0.125,
        "Apoio Psicossocial/Pedagógico/Clínico": 0.125,
        "Apoio a Ações Culturais/Desportivas/Recreativas": 0.125,
    },
    "status_beneficio": {
        "Ativo": 0.65,
        "Concluído": 0.20,
        "Suspenso": 0.08,
        "Indeferido": 0.07,
    },
}


def carregar_mapeamento(
    ano: int,
    diretorio_mapeamentos: Path | None = None,
) -> dict[str, Any]:
    """Carrega o arquivo YAML de mapeamento bruto de um ano específico."""
    base = diretorio_mapeamentos or CAMINHOS.mapeamentos
    caminho = base / f"{ano}.yaml"
    if not caminho.exists():
        raise FileNotFoundError(f"Mapeamento para o ano {ano} não encontrado em {caminho}.")

    with caminho.open("r", encoding="utf-8") as arquivo:
        conteudo = yaml.safe_load(arquivo)

    if not isinstance(conteudo, dict):
        raise ValueError(f"Mapeamento inválido em {caminho}.")
    return conteudo


def _agrupar_variantes_por_canonico(
    mapa_categorias: dict[str, str],
) -> dict[str, list[str]]:
    """Inverte {variante_suja: canonico} para {canonico: [variante_suja, ...]} ordenado."""
    agrupado: dict[str, list[str]] = {}
    for variante, canonico in mapa_categorias.items():
        agrupado.setdefault(canonico, []).append(variante)
    for canonico in agrupado:
        agrupado[canonico].sort()
    return agrupado


def _obter_pesos(nome_variavel: str, categorias: list[str]) -> np.ndarray:
    """Retorna vetor normalizado de probabilidades para as categorias da variável."""
    pesos_definidos = PESOS_CATEGORIAS_SIMULADOS.get(nome_variavel)
    if not pesos_definidos:
        return np.full(len(categorias), 1.0 / len(categorias))

    pesos = np.array([pesos_definidos.get(cat, 1.0) for cat in categorias], dtype=float)
    total = pesos.sum()
    if total <= 0:
        return np.full(len(categorias), 1.0 / len(categorias))
    return pesos / total


def _gerar_coluna_categorica(
    rng: np.random.Generator,
    variavel: dict[str, Any],
    n_linhas: int,
    mapa_variantes: dict[str, list[str]],
    prob_variacao: float = 0.35,
    prob_ausente: float = 0.06,
) -> pd.Series:
    """Gera série categórica com variações de grafia e valores ausentes em colunas anuláveis."""
    categorias = list(variavel["categorias"])
    pesos = _obter_pesos(variavel["nome_padronizado"], categorias)
    amostra = rng.choice(categorias, size=n_linhas, p=pesos)

    valores: list[Any] = []
    for valor_canonico in amostra:
        texto = str(valor_canonico)
        variantes = mapa_variantes.get(texto)
        if variantes and rng.random() < prob_variacao:
            idx = int(rng.integers(0, len(variantes)))
            valores.append(variantes[idx])
        else:
            valores.append(texto)

    serie = pd.Series(valores, dtype="object")
    if bool(variavel.get("nullable", True)) and prob_ausente > 0:
        mascara_nulos = rng.random(n_linhas) < prob_ausente
        serie = serie.mask(mascara_nulos, np.nan)
    return serie


def _gerar_dataframe_fonte(
    rng: np.random.Generator,
    variaveis: list[dict[str, Any]],
    matriculas: list[str],
    ano: int,
    mapeamento_fonte: dict[str, Any],
    prob_ausente: float = 0.06,
) -> pd.DataFrame:
    """Constrói um DataFrame bruto simulado aplicando nomes de colunas e grafias do ano."""
    n_linhas = len(matriculas)
    categorias_brutas = mapeamento_fonte.get("categorias", {})
    colunas_brutas_para_canonicas = mapeamento_fonte.get("colunas", {})
    canonica_para_bruta = {
        canonica: bruta for bruta, canonica in colunas_brutas_para_canonicas.items()
    }

    dados: dict[str, Any] = {}
    for variavel in variaveis:
        nome = variavel["nome_padronizado"]
        tipo = variavel["tipo"]
        nome_coluna_saida = canonica_para_bruta.get(nome, nome)

        if nome == "matricula":
            dados[nome_coluna_saida] = pd.Series(matriculas, dtype="object")
        elif tipo == "int":
            # SUPOSIÇÃO: Campo inteiro anual preenchido com o próprio ano de referência/ingresso.
            dados[nome_coluna_saida] = pd.Series([ano] * n_linhas, dtype="int64")
        elif tipo == "category":
            variantes = _agrupar_variantes_por_canonico(categorias_brutas.get(nome, {}))
            dados[nome_coluna_saida] = _gerar_coluna_categorica(
                rng=rng,
                variavel=variavel,
                n_linhas=n_linhas,
                mapa_variantes=variantes,
                prob_ausente=prob_ausente,
            )
        else:
            dados[nome_coluna_saida] = pd.Series(
                [f"{nome}_{i}" for i in range(n_linhas)],
                dtype="object",
            )

    return pd.DataFrame(dados)


def gerar_sinteticos(
    anos: list[int] | None = None,
    n_prograd: int = 120,
    n_propaae: int = 60,
    seed: int = 42,
    taxa_correspondencia: float = 0.80,
    diretorio_saida: Path | None = None,
    caminho_dicionario: Path | None = None,
    diretorio_mapeamentos: Path | None = None,
) -> dict[str, pd.DataFrame]:
    """Gera CSVs brutos sintéticos de PROGRAD e PROPAAE com semente determinística.

    # SUPOSIÇÃO: ``taxa_correspondencia`` representa a fração de matrículas distintas na
    # PROPAAE que possuem par correspondente na base da PROGRAD do mesmo ano, enquanto a
    # fração restante representa beneficiárias/os de coortes anteriores fora da janela.
    """
    if not 0.0 <= taxa_correspondencia <= 1.0:
        raise ValueError("taxa_correspondencia deve estar entre 0.0 e 1.0.")
    if n_prograd <= 0 or n_propaae <= 0:
        raise ValueError("n_prograd e n_propaae devem ser maiores que zero.")

    anos_alvo = list(anos) if anos is not None else list(ANOS_ATIVOS)
    saida = diretorio_saida or CAMINHOS.data_synthetic
    saida.mkdir(parents=True, exist_ok=True)

    dicionario = carregar_dicionario(caminho_dicionario)
    variaveis_prograd = dicionario["fontes"]["PROGRAD"]["variaveis"]
    variaveis_propaae = dicionario["fontes"]["PROPAAE"]["variaveis"]

    rng = np.random.default_rng(seed)
    resultados: dict[str, pd.DataFrame] = {}

    for ano in anos_alvo:
        mapeamento = carregar_mapeamento(ano, diretorio_mapeamentos=diretorio_mapeamentos)

        # SUPOSIÇÃO: Matrícula institucional formatada com prefixo do ano e sequencial de 4 dígitos.
        matriculas_prograd = [f"{ano}1{idx:04d}" for idx in range(1, n_prograd + 1)]

        n_correspondentes = round(n_propaae * taxa_correspondencia)
        n_sem_par = n_propaae - n_correspondentes

        usar_reposicao = n_correspondentes > len(matriculas_prograd)
        selecionadas = rng.choice(
            matriculas_prograd,
            size=n_correspondentes,
            replace=usar_reposicao,
        )
        matriculas_sem_par = [f"{ano - 2}9{idx:04d}" for idx in range(1, n_sem_par + 1)]
        matriculas_propaae = [str(m) for m in selecionadas] + matriculas_sem_par
        permutacao = rng.permutation(len(matriculas_propaae))
        matriculas_propaae = [matriculas_propaae[int(i)] for i in permutacao]

        df_prograd = _gerar_dataframe_fonte(
            rng=rng,
            variaveis=variaveis_prograd,
            matriculas=matriculas_prograd,
            ano=ano,
            mapeamento_fonte=mapeamento["PROGRAD"],
        )
        df_propaae = _gerar_dataframe_fonte(
            rng=rng,
            variaveis=variaveis_propaae,
            matriculas=matriculas_propaae,
            ano=ano,
            mapeamento_fonte=mapeamento["PROPAAE"],
        )

        chave_prograd = f"prograd_{ano}"
        chave_propaae = f"propaae_{ano}"
        df_prograd.to_csv(saida / f"{chave_prograd}.csv", index=False, encoding="utf-8")
        df_propaae.to_csv(saida / f"{chave_propaae}.csv", index=False, encoding="utf-8")

        resultados[chave_prograd] = df_prograd
        resultados[chave_propaae] = df_propaae

    return resultados


def criar_parser() -> argparse.ArgumentParser:
    """Cria o parser CLI para geração de dados sintéticos."""
    parser = argparse.ArgumentParser(
        prog="python -m etl.sinteticos",
        description="Gera arquivos CSV brutos sintéticos (PROGRAD e PROPAAE).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Semente determinística para geração aleatória (padrão: 42).",
    )
    parser.add_argument(
        "--taxa-correspondencia",
        type=float,
        default=0.80,
        help="Proporção de matrículas da PROPAAE presentes na PROGRAD (padrão: 0.80).",
    )
    parser.add_argument(
        "--n-prograd",
        type=int,
        default=120,
        help="Quantidade de registros por ano na PROGRAD (padrão: 120).",
    )
    parser.add_argument(
        "--n-propaae",
        type=int,
        default=60,
        help="Quantidade de registros por ano na PROPAAE (padrão: 60).",
    )
    parser.add_argument(
        "--anos",
        type=int,
        nargs="+",
        default=ANOS_ATIVOS,
        help="Anos de referência a gerar (padrão: anos ativos do config.py).",
    )
    parser.add_argument(
        "--saida",
        type=Path,
        default=CAMINHOS.data_synthetic,
        help="Diretório de saída dos CSVs sintéticos.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada da CLI do gerador de sintéticos."""
    parser = criar_parser()
    args = parser.parse_args(argv)
    gerar_sinteticos(
        anos=args.anos,
        n_prograd=args.n_prograd,
        n_propaae=args.n_propaae,
        seed=args.seed,
        taxa_correspondencia=args.taxa_correspondencia,
        diretorio_saida=args.saida,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
