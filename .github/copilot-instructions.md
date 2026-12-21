# Instrucoes para Copilot

## Comandos

Execute a partir da raiz do repositorio, salvo indicacao contraria.

- Dependencias Python: `uv sync`
- Lint Python: `uv run ruff check etl tests scripts`
- Testes Python: `uv run pytest`
- Um teste: `uv run pytest tests/unit/test_agregar.py::test_limiar_primario_cinco_passa_e_quatro_suprime`
- Teste de uma suite: `uv run pytest -m privacy` (tambem existem `unit`, `contract`, `hygiene` e `integration`)
- Cobertura exigida no CI: `uv run pytest --cov=etl --cov-fail-under=80`
- Front-end, em `web/`: `npm install`, `npm run lint`, `npx tsc --noEmit` e `npm run build`
- Desenvolvimento web, em `web/`: `npm run dev`

## Arquitetura

O projeto processa dados anuais da PROGRAD e da PROPAAE com um ETL Python local e publica apenas agregados estaticos, consumidos pelo painel React/TypeScript em `web/`. O fluxo principal e `etl/padronizar.py` -> `etl/pseudonimizar.py` -> `etl/validar.py` -> `etl/cruzar.py` -> `etl/agregar.py` -> `etl/exportar.py`; `etl/pipeline.py` orquestra essas etapas e grava dados locais em Parquet. O painel le os arquivos de `web/public/data/`; nao ha API ou banco de dados em producao. `analise/relatorio_ic.qmd` usa esses agregados para gerar o relatorio estatistico.

`etl/dicionario.yaml` e o contrato canonico de variaveis, categorias e tipos, do qual os schemas Pandera sao derivados. `etl/mapeamentos/{ano}.yaml` adapta cabecalhos e categorias de cada planilha anual a esse contrato. Consulte `docs/guia_novo_ano.md` antes de incorporar outro ano.

## Convencoes especificas

- Idioma do codigo, comentarios e documentacao: portugues. Mantenha as alteracoes pontuais; nao reescreva arquivos inteiros.
- Nunca leia nem edite manualmente arquivos em `web/public/data/`; regenere-os com `python -m etl.pipeline`.
- Nao altere `web/src/`, arquivos de CI ou `uv.lock`.
- Preserve a supressao primaria e secundaria para `n < 5`; nenhuma coluna `matricula`, `nome` ou `id_pseudo` pode ser exportada.
- Mantenha a cobertura de testes em pelo menos 80%, o Ruff limpo e `pytest -m privacy` verde.
- Marque novas suposicoes no codigo com `# SUPOSIÇÃO:`.
- Preserve a separacao entre contrato canonico e variacoes anuais: atualizacoes de cabecalhos e rotulos pertencem ao mapeamento do ano; novas variaveis ou categorias oficiais exigem atualizacao do dicionario e dos anos de vigencia.
- PROGRAD e PROPAAE podem ser cruzadas por `id_pseudo` no modo individual ou processadas como agregados quando nao ha identificadores individuais. Nao presuma que ambas as fontes sempre tem registros individuais.
- Dados reais e arquivos `.env` sao exclusivamente locais e nunca devem ser versionados ou enviados ao CI. A `PSEUDO_KEY` deve permanecer fora de servicos hospedados; use a mesma chave local para preservar o pareamento longitudinal. Dados sinteticos deterministicos sao usados em testes e CI.
- Arquivos em `web/public/data/` sao publicaveis: exporte somente agregados validados. O limiar padrao e `n < 5`, com supressao primaria e secundaria; celulas suprimidas nao podem expor `n` nem `percentual`. Nao trate valores suprimidos como zero em analises.
- Ao alterar o ETL, mantenha coerentes dicionario, mapeamentos, testes de contrato e exportacao. As suites de privacidade e higiene cobrem requisitos distintos e devem continuar passando.
- Consulte `docs/governanca_lgpd.md` para regras de privacidade e `docs/decisoes.md` para decisoes e limitacoes metodologicas.
