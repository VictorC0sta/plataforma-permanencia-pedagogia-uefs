# Plataforma de Permanência — Pedagogia UEFS

Plataforma de análise, governança e visualização de indicadores do perfil socioeconômico (CSA/PROGRAD) e do acesso às ações de permanência estudantil (PROPAAE — Resolução Consepe nº 050/2018) no curso de Licenciatura em Pedagogia da **UEFS**.

> **Princípio de privacidade:** dados brutos (`data/raw/`), intermediários (`data/interim/`) e processados (`data/processed/`) nunca são versionados nem saem da máquina local de quem executa o ETL. Apenas agregados anonimizados com supressão primária e secundária (`n < 5`) são exportados para `web/public/data/`.

---

## Arquitetura e Estrutura do Projeto

```text
data/raw (local) ─▶ etl/ (padroniza, pseudonimiza, valida, agrega, suprime)
                       ├─▶ data/interim & data/processed (Parquet local, não versionado)
                       └─▶ web/public/data/ (JSON/CSV estáticos suprimidos)
                             ├─▶ web/ (Painel React + Vite + Tailwind + Recharts → Vercel)
                             └─▶ analise/ (Relatório estatístico em R + Quarto)
```

| Diretório / Arquivo | Finalidade |
| --- | --- |
| `etl/` | Pipeline Python (`dicionario.yaml`, `config.py`, `sinteticos.py`, `padronizar.py`, `pseudonimizar.py`, `validar.py`, `cruzar.py`, `agregar.py`, `exportar.py`, `pipeline.py`) e mapeamentos anuais em `etl/mapeamentos/`. |
| `data/synthetic/` | Dados sintéticos determinísticos (2024–2026) usados no desenvolvimento e no CI. |
| `web/` | Painel web estático em React + TypeScript + Tailwind + Recharts; arquivos publicados ficam em `web/public/data/`. |
| `analise/` | Relatório estatístico reprodutível em R/Quarto (`relatorio_ic.qmd`), `DESCRIPTION` e configuração `renv` (`.Rprofile`). |
| `docs/` | Documentação de solicitação institucional (`pedido_dados.md`), governança e LGPD (`governanca_lgpd.md`), guia de novo ano (`guia_novo_ano.md`) e decisões técnicas (`decisoes.md`). |
| `tests/` | Suítes de testes unitários, de contrato, privacidade (`-m privacy`), higiene (`-m hygiene`) e integração. |

---

## Pré-requisitos

- **Git**
- **Python 3.11+** e **[uv](https://docs.astral.sh/uv/)**
- **Node.js 20+** e **npm** (para o painel em `web/`)
- **R 4.3+**, **Quarto CLI** e pacote R `renv` (opcional, apenas para renderizar `analise/relatorio_ic.qmd`)

---

## Setup Inicial (do zero em menos de 1 dia)

### 1. Clonar o repositório e instalar dependências Python

```bash
git clone <URL_DO_REPOSITORIO>
cd plataforma-permanencia-pedagogia-uefs
uv sync
```

### 2. Configurar a chave local de pseudonimização (`.env`)

Crie seu arquivo `.env` local a partir do modelo (o `.env` está bloqueado no `.gitignore` e nunca deve ser commitado):

```bash
cp .env.example .env
```

Gere uma chave secreta forte e defina-a em `PSEUDO_KEY` no arquivo `.env`:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

> Para uso com dados reais em produção local, utilize a `PSEUDO_KEY` institucional sob guarda da Coordenação (ver [`docs/governanca_lgpd.md`](docs/governanca_lgpd.md)).

### 3. Configurar o ambiente do painel web (opcional para front-end)

```bash
cd web
npm install
cd ..
```

### 4. Configurar o ambiente R / Quarto com `renv` (opcional para análise estatística)

No diretório `analise/`, há o arquivo `DESCRIPTION` com as dependências mínimas (`jsonlite`, `dplyr`, `tidyr`, `ggplot2`, `knitr`, `rmarkdown`) e o `.Rprofile` preparado para ativar o `renv` de forma segura caso já tenha sido inicializado.

Para inicializar ou restaurar o ambiente R pela primeira vez dentro de `analise/`:

```bash
cd analise
Rscript -e "if (!requireNamespace('renv', quietly = TRUE)) install.packages('renv'); if (file.exists('renv.lock')) renv::restore() else renv::init()"
cd ..
```

Para renderizar o relatório estatístico (que lê diretamente os agregados reais de `web/public/data/`):

```bash
quarto render analise/relatorio_ic.qmd
```

---

## Testes e Qualidade

Execute os testes Python (o CI exige cobertura mínima de **80%** no núcleo `etl/`):

```bash
uv run ruff check etl tests scripts
uv run pytest
```

Para executar suítes específicas:

```bash
uv run pytest -m privacy    # Bloqueio de n < 5 e ausência de identificadores em web/public/data/
uv run pytest -m hygiene    # Garante que dados sensíveis e .env não estão versionados
uv run pytest --cov=etl --cov-fail-under=80
```

Para validar o painel web:

```bash
cd web
npm run lint
npx tsc --noEmit
npm run build
```

---

## Execução do Pipeline Completo

### Com dados sintéticos (para testes locais sem dados reais)

1. (Opcional) Regere os CSVs sintéticos determinísticos:
   ```bash
   uv run python -m etl.sinteticos
   ```
2. Execute o pipeline para os anos ativos (2024, 2025 e 2026) exportando os agregados suprimidos para `web/public/data/`:
   ```bash
   uv run python -m etl.pipeline --ano 2024 --dir-entrada data/synthetic --exportar
   uv run python -m etl.pipeline --ano 2025 --dir-entrada data/synthetic --exportar
   uv run python -m etl.pipeline --ano 2026 --dir-entrada data/synthetic --exportar
   ```

### Com dados reais (`data/raw/`)

Coloque os arquivos `prograd_{ano}.csv` (ou `.xlsx`) e `propaae_{ano}.csv` (ou `.xlsx`) em `data/raw/` e execute:

```bash
uv run python -m etl.pipeline --ano 2024 --exportar
```

Para visualizar o painel web localmente após exportar:

```bash
cd web
npm run dev
```

---

## Documentação Complementar

- **Pedido formal de dados (PROGRAD e PROPAAE):** [`docs/pedido_dados.md`](docs/pedido_dados.md)
- **Política de dados, LGPD e guarda da `PSEUDO_KEY`:** [`docs/governanca_lgpd.md`](docs/governanca_lgpd.md)
- **Como adicionar um ano novo (ex.: 2027):** [`docs/guia_novo_ano.md`](docs/guia_novo_ano.md)
- **Decisões técnicas e limitações metodológicas:** [`docs/decisoes.md`](docs/decisoes.md)
