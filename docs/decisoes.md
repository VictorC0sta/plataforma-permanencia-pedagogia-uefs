# Registro de Decisões Técnicas e Metodológicas

Este documento consolida as principais decisões arquiteturais, de privacidade e metodológicas adotadas na **Plataforma de Perfil e Permanência Estudantil (Pedagogia UEFS)** para garantir transparência e continuidade do projeto.

---

## 1. Contexto

O projeto integra o plano de trabalho *Políticas Afirmativas e Permanência Estudantil na UEFS*, cujo objetivo é incorporar anualmente os registros socioeconômicos de ingressantes (CSA/PROGRAD) e de acesso às ações da Política de Assistência Estudantil (PROPAAE — Resolução Consepe nº 050/2018), gerando indicadores para o relatório final de Iniciação Científica (IC) e para a revisão do Projeto Pedagógico de Curso (PPC) de Pedagogia.

Como os dados institucionais reais chegam em momentos distintos e envolvem informações pessoais e sensíveis, o sistema foi construído contra um **contrato de dados canônico** (`etl/dicionario.yaml`) e **dados sintéticos determinísticos** (`etl/sinteticos.py`), isolando a lógica de negócio de variações anuais de planilhas.

---

## 2. Decisões Arquiteturais

### 2.1 Arquitetura Estática sem Servidor ou Banco de Dados
- **Decisão:** executar o ETL localmente com armazenamento em **Parquet particionado por ano** (`data/processed/prograd/ano=AAAA/dados.parquet` e `data/processed/propaae/ano=AAAA/dados.parquet`) e publicar apenas **arquivos estáticos agregados (JSON/CSV)** em `web/public/data/` para consumo direto por uma SPA em React no Vercel.
- **Justificativa:**
  - Elimina custos e manutenção de servidor de API ou banco de dados em produção;
  - Reduz drasticamente a superfície de ataque e o risco de vazamento de microdados, pois **nenhum registro individual** (nem mesmo pseudonimizado) é hospedado na nuvem ou no Git;
  - Permite migração imediata para um servidor institucional da UEFS (basta servir o build estático `web/dist/`), caso o Colegiado decida restringir o acesso à intranet.

### 2.2 Stack Tecnológica
| Camada | Escolha | Motivação |
| --- | --- | --- |
| Gerenciamento Python | `uv` + `pyproject.toml` | Instalação rápida, determinística (`uv sync`) e reprodutível entre máquinas e CI. |
| ETL e Validação | `pandas`, `pandera`, `pyarrow`, `pyyaml` | Leitura de CSV/XLSX, escrita colunar em Parquet e derivação dinâmica de schemas Pandera diretamente de `etl/dicionario.yaml` (evitando divergência entre código e documentação). |
| Qualidade e Privacidade | `pytest`, `pytest-cov`, `ruff`, `gitleaks` | Bloqueio automático de células pequenas, colunas identificadoras, segredos e cobertura abaixo de 80% no CI. |
| Painel Interativo | React + TypeScript + Vite + Tailwind CSS + Recharts | Interface leve, responsiva, acessível e sem dependência de backend. |
| Análise Estatística | R + Quarto + `renv` (`analise/`) | Substitui o uso manual do Atlas.ti por relatórios reprodutíveis com tabelas descritivas e testes inferenciais diretamente sobre os agregados exportados. |
| Hospedagem e CD | Vercel + GitHub Actions | Preview automático por Pull Request e aprovação manual obrigatória no GitHub Environment `producao`. |

### 2.3 Contrato de Dados Primeiro e Mapeamentos Isolados por Ano
- **Decisão:** centralizar todas as variáveis e domínios válidos em `etl/dicionario.yaml` e isolar variações de cabeçalhos e grafias anuais em `etl/mapeamentos/{ano}.yaml`.
- **Justificativa:** quando uma nova planilha anual muda nomes de colunas ou rótulos, a adaptação se limita ao YAML do ano correspondente e à lista `ANOS_ATIVOS` em `etl/config.py`, sem reescrever o pipeline.

---

## 3. Decisões de Privacidade e Segurança

### 3.1 Pseudonimização via HMAC-SHA256 com Chave Externa (`PSEUDO_KEY`)
- **Decisão:** converter `matricula` em `id_pseudo` usando `HMAC-SHA256` (`etl/pseudonimizar.py`) com chave secreta `PSEUDO_KEY` carregada exclusivamente de variável de ambiente / `.env` local (nunca versionada). O pipeline aborta imediatamente (`RuntimeError`) se `PSEUDO_KEY` estiver ausente ou vazia.
- **Justificativa:**
  - Hash simples (`SHA-256(matricula)`) sem segredo é vulnerável a ataques de dicionário/força bruta, já que matrículas universitárias seguem padrões previsíveis de ano e sequência;
  - `HMAC-SHA256` com chave secreta externa impede a reversão por terceiros sem posse da chave, ao mesmo tempo que é **determinístico**: a mesma `matricula` gera exatamente o mesmo `id_pseudo` entre PROGRAD e PROPAAE e entre diferentes anos letivos, viabilizando o cruzamento longitudinal.

### 3.2 Supressão Primária e Secundária (`LIMIAR_SUPRESSAO = 5`)
- **Decisão:** suprimir qualquer célula com `0 < n < 5` (`suprimido: true`, `n: null`, `percentual: null`) e aplicar **supressão secundária iterativa** por eixos de agrupamento (`etl/agregar.py`).
- **Justificativa:**
  - Em cursos específicos (como Pedagogia por ano de ingresso), combinações raras (ex.: `Cota Cigano × Apoio Psicossocial/Pedagógico/Clínico`) podem ter 1 a 4 estudantes, permitindo reidentificação indireta;
  - A supressão apenas primária é insuficiente quando os totais marginais ou percentuais permitem recuperar uma única célula oculta por subtração. Por isso, quando há exatamente uma célula suprimida em um grupo/eixo, a segunda menor célula elegível também é suprimida.
  - Em tabelas cruzadas, a supressão secundária é aplicada simultaneamente nos eixos linha e coluna (`[["ano", col_linha], ["ano", col_coluna]]` ou `[[col_linha], [col_coluna]]`).

---

## 4. Decisões Metodológicas e Estatísticas

### 4.1 Categorias de Ações de Permanência
- categorias derivadas do plano de trabalho; conferir com o texto oficial da Resolução antes do envio do pedido

### 4.2 Categorias de Modalidade de Ingresso
- **Decisão:** distinguir as modalidades `Cota Indígena`, `Cota Quilombola`, `Cota Cigano` e `Cota Trans/Travesti/Transgênero`, sem presumir que registros combinados possam ser desambiguados.
- **Mapeamento:** códigos combinados como `QI` não são atribuídos a uma dessas modalidades sem confirmação da fonte; devem ser esclarecidos antes da padronização.
- **Privacidade e inferência:** essas quatro categorias tendem a ser suprimidas (`n < 5`). Para inferência, o ETL as agrupa como `Outras cotas` antes da supressão na tabela `cruzamento_modalidade_acao_inferencia`, usada em `analise/relatorio_ic.qmd`; a tabela descritiva preserva as oito modalidades.

### 4.3 Estratégia Dual de Cruzamento (`individual` vs. `agregado`)
- **Decisão:** cruzar PROGRAD e PROPAAE por `id_pseudo` quando ambas as bases dispõem de registros individuais pseudonimizados; caso contrário (ex.: PROPAAE enviar apenas totais agregados sem `matricula`), ativar automaticamente o **modo agregado** em `etl/cruzar.py`.
- **Justificativa:** garante que o projeto entregue valor analítico completo independentemente da decisão administrativa/ética sobre cessão de dados individuais.

### 4.4 Tratamento de Supressão nas Análises Estatísticas em R/Quarto (`analise/relatorio_ic.qmd`)
- **Decisão:** filtrar explicitamente células com `suprimido == TRUE` ou `is.na(n)` antes do cálculo do teste qui-quadrado ($\chi^2$) e do coeficiente **Cramér's V**, emitindo nota metodológica automática sempre que células forem removidas. Excluir células suprimidas evita tratá-las como zero, mas introduz viés porque permanecem apenas células maiores; a mitigação é usar tabelas plurianuais com categorias recolapsadas.
- **Justificativa:** células suprimidas representam valores reais entre `1` e `4` (ou ocultos por proteção secundária), **não** zeros estruturais. Substituir `NA` por `0` distorceria artificialmente os totais marginais, os graus de liberdade e a estatística $\chi^2$. Quando a matriz remanescente após filtragem possuir menos de 2 linhas ou 2 colunas válidas, o teste é omitido com aviso explícito.

### 4.5 Limitações Metodológicas e de Escopo (v1)
1. **Escopo curricular:** a v1 cobre exclusivamente o curso de Licenciatura em Pedagogia (embora a arquitetura comporte extensão futura com adição de coluna `curso`).
2. **Suposições pré-dados reais:** itens marcados com `# SUPOSIÇÃO:` no código e em `etl/dicionario.yaml` refletem o formato esperado antes da recepção integral das planilhas reais e deverão ser validados/ajustados na etapa de adaptação aos dados reais.
3. **Efeito da supressão em tabelas esparsas:** em cruzamentos altamente segmentados por ano único, a proteção de privacidade (`n < 5`) pode suprimir grande parte das caselas, recomendando-se a consolidação plurianual (ex.: 2024–2026) para inferência estatística com $\chi^2$ e Cramér's V.
4. **Ausência de inferência causal ou modelos preditivos:** o projeto tem caráter descritivo, diagnóstico e associativo (não realiza predição individual de evasão).
5. **Indisponibilidade de cruzamento no modo agregado:** caso alguma fonte forneça apenas agregados, não será possível mensurar associações individuais entre perfil socioeconômico e acesso a auxílios específicos.
6. **Cobertura de coortes:** o cruzamento cobre apenas ingressantes 2024–2026; beneficiários de coortes anteriores ficam sem par.

---

## 5. Histórico de Revisões

| Versão | Data | Descrição |
| --- | --- | --- |
| `1.0` | Dez/2026 | Consolidação inicial das decisões arquiteturais, de privacidade (HMAC-SHA256, supressão `n < 5`) e metodológicas (modo dual e tratamento estatístico em R/Quarto) para a entrega v1. |
