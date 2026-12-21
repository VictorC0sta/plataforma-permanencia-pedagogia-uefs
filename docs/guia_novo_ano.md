# Guia de Incorporação de Novo Ano Letivo (ex.: 2027)

Este roteiro prático descreve passo a passo como incorporar um novo ano de dados reais (tomando `2027` como exemplo) ao pipeline da plataforma em menos de 1 hora, sem alterar o núcleo do código de validação ou exportação.

---

## 1. Pré-requisitos

Antes de iniciar:
1. O ambiente local está configurado (`uv sync` executado e arquivo `.env` na raiz com a **mesma `PSEUDO_KEY`** utilizada nos anos anteriores, para preservar o pareamento longitudinal do `id_pseudo`).
2. As planilhas recebidas da PROGRAD e da PROPAAE foram colocadas **exclusivamente** na pasta local `data/raw/` (nunca versionada no Git), seguindo a convenção de nomes lida por `etl/padronizar.py`:
   - `data/raw/prograd_2027.csv` (ou `.xlsx`)
   - `data/raw/propaae_2027.csv` (ou `.xlsx`)
3. Crie uma nova branch local a partir da `main` atualizada para registrar apenas o mapeamento, a configuração e os novos agregados públicos:
   ```bash
   git checkout main
   git pull
   git checkout -b feat/dados-2027
   ```

---

## 2. Criar o Mapeamento Anual em `etl/mapeamentos/2027.yaml`

Inspecione os cabeçalhos e as categorias presentes nos arquivos `data/raw/prograd_2027.*` e `data/raw/propaae_2027.*` e crie o arquivo `etl/mapeamentos/2027.yaml` (você pode copiar `etl/mapeamentos/2026.yaml` como ponto de partida).

O arquivo deve traduzir os nomes brutos de colunas e grafias das planilhas de 2027 para os nomes e categorias canônicos definidos em `etl/dicionario.yaml`:

```yaml
# Mapeamento de colunas e categorias brutas para o ano de 2027.
ano: 2027

PROGRAD:
  colunas:
    Nome_Bruto_Matricula: matricula
    Nome_Bruto_Ano: ano_ingresso
    Nome_Bruto_Modalidade: modalidade_ingresso
    Nome_Bruto_Renda: faixa_renda_familiar
    Nome_Bruto_Escolaridade_Mae: escolaridade_mae
    Nome_Bruto_Escolaridade_Pai: escolaridade_pai
    Nome_Bruto_Escola: tipo_escola_origem
    Nome_Bruto_Raca: raca_cor
    Nome_Bruto_Genero: genero
    Nome_Bruto_Trabalho: situacao_trabalho
  categorias:
    modalidade_ingresso:
      "valor_bruto_na_planilha": "Ampla Concorrência"
      # ... mapear todas as variantes encontradas para as categorias de etl/dicionario.yaml
    # Repetir para faixa_renda_familiar, escolaridade_mae, escolaridade_pai,
    # tipo_escola_origem, raca_cor, genero e situacao_trabalho

PROPAAE:
  colunas:
    Nome_Bruto_Matricula: matricula
    Nome_Bruto_Ano_Ref: ano_referencia
    Nome_Bruto_Acao: acao_permanencia
    Nome_Bruto_Status: status_beneficio
  categorias:
    acao_permanencia:
      "valor_bruto_na_planilha": "Residência Universitária"
      # ... mapear para as categorias do Art. 4º da Resolução Consepe nº 050/2018
    status_beneficio:
      "valor_bruto_na_planilha": "Ativo"
```

> **Dica:** se a PROPAAE enviar os dados apenas em **modo agregado** (sem `matricula` e com coluna de contagem `n`), verifique as instruções de formato aceito em `etl/cruzar.py` e `etl/agregar.py` antes de mapear.

---

## 3. Atualizar `ANOS_ATIVOS` em `etl/config.py` (e `etl/dicionario.yaml`)

1. Abra `etl/config.py` e inclua o novo ano na lista `ANOS_ATIVOS`:
   ```python
   ANOS_ATIVOS: list[int] = [2024, 2025, 2026, 2027]
   ```
2. Em `etl/dicionario.yaml`, adicione `2027` ao campo `anos_vigencia` das variáveis correspondentes (caso o questionário permaneça vigente para o novo ano).
3. Se houver alguma **nova categoria oficial** ou **nova variável** que não existia no dicionário, atualize primeiro `etl/dicionario.yaml` (e incremente `versao`) antes de rodar o pipeline.

---

## 4. Executar o Pipeline ETL com Exportação

Rode o comando único apontando para o ano novo (com `--exportar` para atualizar `web/public/data/` consolidando todos os anos em `data/processed/`):

```bash
uv run python -m etl.pipeline --ano 2027 --exportar
```

### O que observar na saída do terminal:
1. **Avisos de padronização (`UserWarning`):** se alguma coluna extra da planilha bruta não estiver no mapeamento, será emitido aviso legível indicando a coluna desconhecida.
2. **Erros bloqueantes de validação (`ErroValidacao`):** caso exista valor de categoria não mapeado ou nulo em coluna obrigatória (`matricula`, `ano_ingresso`, `modalidade_ingresso`, `ano_referencia`, `acao_permanencia`), o relatório lista exatamente `variavel`, `linha` e `motivo`. Ajuste `etl/mapeamentos/2027.yaml` e execute novamente (o pipeline é idempotente: rodar duas vezes não duplica partições).
3. **Log estruturado JSON (`pipeline_concluido`):** confirme:
   - `ano`: `2027`
   - `linhas_prograd` e `linhas_propaae`: compatíveis com as planilhas recebidas
   - `modo_cruzamento`: `"individual"` (quando há `id_pseudo` nas duas fontes) ou `"agregado"`
   - `taxa_correspondencia`: proporção de pareamento relatada
   - `total_arquivos_exportados`: arquivos atualizados em `web/public/data/` (incluindo `manifesto.json`).

---

## 5. Conferir Testes de Privacidade, Higiene e Cobertura

Antes de qualquer commit, execute toda a suíte de testes e linting localmente:

```bash
uv run ruff check etl tests scripts
uv run pytest -m privacy
uv run pytest -m hygiene
uv run pytest --cov=etl --cov-fail-under=80
```

Confirme especificamente:
- `pytest -m privacy` **verde**: garante que nenhuma célula em `web/public/data/` possui `0 < n < 5`, que células suprimidas não expõem `n` ou `percentual`, e que nenhuma coluna `matricula`, `nome` ou `id_pseudo` aparece nos arquivos exportados.
- `pytest -m hygiene` **verde** e `git status` limpo de arquivos sensíveis: confirme que `data/raw/`, `data/interim/`, `data/processed/` e `.env` **não** aparecem rastreados pelo Git.

---

## 6. Revisão Visual, Pull Request e Aprovação Manual de Deploy

1. Inspecione os dados atualizados localmente no painel React e no relatório Quarto:
   ```bash
   cd web
   npm run lint
   npx tsc --noEmit
   npm run build
   npm run dev
   ```
   Verifique no navegador se `2027` aparece no filtro de anos, se os gráficos atualizam corretamente e se categorias suprimidas exibem aviso em vez de `0`.
   Opcionalmente, renderize `analise/relatorio_ic.qmd` (`quarto render analise/relatorio_ic.qmd`) para conferir as análises estatísticas atualizadas.

2. Faça commit apenas dos arquivos permitidos (`etl/config.py`, `etl/dicionario.yaml`, `etl/mapeamentos/2027.yaml` e `web/public/data/`):
   ```bash
   git add etl/config.py etl/dicionario.yaml etl/mapeamentos/2027.yaml web/public/data/
   git status
   git commit -m "feat(dados): incorpora ano letivo de 2027"
   git push -u origin feat/dados-2027
   ```

3. **Pull Request e CI/Preview:**
   - Abra um Pull Request para `main`.
   - Aguarde os 5 jobs do CI (`.github/workflows/ci.yml`) ficarem verdes: `lint-python`, `test-python`, `privacidade`, `segredos` e `front`.
   - O workflow de CD (`.github/workflows/cd.yml`) publicará automaticamente um **Deploy de Preview no Vercel** no PR. Revise o preview antes do merge.

4. **Merge e Aprovação Manual em Produção:**
   - Após revisão e merge na `main`, o workflow `cd.yml` executará novamente e pausará no **GitHub Environment `producao`** aguardando **aprovação manual** da pessoa mantenedora/coordenação (decisão deliberada de privacidade antes de expor novos agregados em produção).
   - Após aprovar no GitHub Actions (*Review deployments* → *Approve and deploy*), verifique o site em produção e o resultado do smoke test pós-deploy. Em caso de falha, faça rollback promovendo o deploy anterior no painel do Vercel ou revertendo o commit na `main`.

5. **Pós-publicação (Governança):**
   - Cumpra o prazo de retenção e descarte seguro dos arquivos brutos em `data/raw/` conforme `docs/governanca_lgpd.md`.
