# PRD e Backlog: Plataforma de Perfil e Permanência Estudantil (Pedagogia UEFS)

Versão 0.3 (enxuta) · Dezembro de 2026 · Projeto vinculado a *Políticas Afirmativas e Permanência Estudantil na UEFS*

## 1. Visão geral

**Produto:** pipeline que incorpora anualmente os dados do questionário socioeconômico (CSA/PROGRAD) e de acesso às ações de permanência (PROPAAE), protege esses dados e publica **somente agregados anonimizados** em um painel estático sobre o perfil das/os estudantes de Pedagogia.

**Estratégia:** construir contra um **contrato de dados** (dicionário) e **dados sintéticos**. Quando os dados reais chegarem, a mudança deve se limitar ao mapeamento de colunas por ano.

**Princípio de privacidade:** dado bruto nunca sai da máquina de quem roda o ETL. Só o que já passou por agregação e supressão é publicado.

## 2. Objetivos e métricas

1. Incorporar um ano novo de dados com **um único comando**.
2. Garantir que **nenhum dado identificável** seja publicado.
3. Entregar painéis de perfil socioeconômico e de acesso às ações de permanência.
4. Servir de base ao relatório final de IC e à revisão do PPC.
5. Permitir continuidade por outra pessoa.

| Métrica | Meta |
| --- | --- |
| Tempo para incorporar um ano novo (dados no formato esperado) | menos de 1 hora |
| Células com n < 5 nos arquivos publicados | 0 (teste automático) |
| Cobertura de testes do núcleo do ETL | 80% ou mais (CI falha abaixo disso) |
| Merges na `main` com CI verde | 100% |
| Pessoa nova roda o projeto seguindo o README | em até 1 dia |

## 3. Personas

- **Pesquisador/a-bolsista (mantenedor/a):** roda o ETL e publica. Precisa de comandos simples e erros claros.
- **Coordenação:** extrai tabelas e figuras para o relatório.
- **Colegiado de Pedagogia:** consulta o painel para avaliação do curso e revisão do PPC. Não é técnico.
- **Próximo/a mantenedor/a:** herda o projeto. Precisa de documentação.

## 4. Escopo

**Dentro (v1)**

- Dicionário de dados e dados sintéticos
- ETL em Python: padronizar, pseudonimizar, validar, agregar, suprimir
- Armazenamento em Parquet (local)
- Exportação de agregados como arquivos estáticos (JSON/CSV)
- Painel React + Tailwind estático, publicado no Vercel
- Análise estatística em R/Quarto (substitui o Atlas.ti)
- Documentação de continuidade e governança de dados

**Fora (v1)**

- API em servidor e banco de dados em servidor
- Upload de dados pela interface (dado sensível entra só por linha de comando)
- Microdados em qualquer camada publicada
- Outros cursos (a arquitetura deve permitir, mas não será entregue)
- Modelos preditivos

## 5. Requisitos

### Funcionais

- **RF1:** ingerir arquivos por ano de ingresso (CSV/XLSX) a partir de `data/raw`.
- **RF2:** padronizar colunas e categorias com mapeamento por ano.
- **RF3:** pseudonimizar a matrícula com HMAC e chave fora do repositório.
- **RF4:** validar o esquema e relatar divergências de forma legível.
- **RF5:** gerar agregados com supressão de células com n abaixo do limiar configurável (padrão 5), incluindo supressão secundária.
- **RF6:** cruzar PROGRAD e PROPAAE por `id_pseudo` apenas se houver dado individual; caso contrário, comparar distribuições agregadas.
- **RF7:** exportar agregados como arquivos estáticos consumidos pelo painel.
- **RF8:** exibir painéis com filtros (ano de ingresso, modalidade) e baixar tabelas agregadas em CSV.

### Não funcionais

- **RNF1, privacidade:** `raw` e `interim` nunca versionados; o repositório e o site só contêm agregados suprimidos.
- **RNF2, reprodutibilidade:** ambiente com `uv`; `renv` para o R.
- **RNF3, auditabilidade:** cada execução registra ano, versão do esquema, contagem de linhas e data.
- **RNF4, manutenibilidade:** configuração (limiar, anos, caminhos) em `config.py`.
- **RNF5, acessibilidade:** contraste adequado e texto alternativo nos gráficos.
- **RNF6, qualidade contínua:** nenhuma alteração entra na `main` sem CI verde; nenhum dado novo vai a produção sem passar nos testes de privacidade e sem aprovação manual (ver 6.1).

## 6. Arquitetura e decisões

```
data/raw → interim (pseudonimizado) → processed (Parquet) → agregados (JSON/CSV)
                                                               ↓
                                          web/ (React estático) → Vercel
analise/ (R + Quarto) lê processed/agregados, fora do painel
```

| Decisão | Escolha |
| --- | --- |
| ETL | Python (pandas, pandera) |
| Armazenamento | Parquet local (sem servidor de banco) |
| Publicação | arquivos estáticos gerados pelo ETL |
| Front | React + Vite + Tailwind + Recharts |
| Hospedagem | Vercel; migrável para servidor da universidade, pois o site é estático |
| Análise estatística | R + Quarto (substitui o Atlas.ti) |
| Ambiente | uv (Python), renv (R) |

### 6.1 Estratégia de testes, CI e CD

**Regra central:** o CI nunca recebe dado real. Ele roda apenas com os **sintéticos versionados**. O ETL com dados reais roda só na sua máquina; o que vai ao repositório são agregados que já passaram nos testes de privacidade.

**Testes**

| Camada | O que verifica | Ferramenta |
| --- | --- | --- |
| Unitário (ETL) | padronização por ano, HMAC (mesma chave = mesmo código; sem chave aborta), agregação e supressão primária e secundária | pytest |
| Contrato | dicionário e esquema pandera não divergem; coluna desconhecida gera aviso | pytest + pandera |
| Privacidade | nenhuma célula com n < 5 nos exports; nenhuma coluna identificadora (`matricula`, `nome`, `id_pseudo`) em `web/public/data` | pytest (bloqueante) |
| Higiene do repositório | `data/raw`, `data/interim`, `.env` e chaves não versionados; varredura de segredos | gitleaks + verificação de caminhos |
| Integração | pipeline ponta a ponta com sintéticos; **idempotência** (rodar duas vezes gera o mesmo resultado) | pytest |
| Front | lint, checagem de tipos e build do Vite | ESLint + `vite build` |
| Pós-deploy (smoke) | site responde 200; JSONs carregam; painel renderiza sem erro | script de verificação |

**CI (a cada push e pull request, GitHub Actions)**

1. `lint-python`: ruff.
2. `test-python`: pytest com cobertura; **falha se o núcleo do ETL ficar abaixo de 80%**.
3. `privacidade`: testes de supressão e de colunas proibidas. Bloqueante.
4. `segredos`: gitleaks e verificação de caminhos proibidos.
5. `front`: lint, tipos e build.
6. Proteção da branch `main`: merge só com os cinco jobs verdes.

**CD (Vercel)**

1. **Pull request:** deploy de *preview* automático, para você revisar o painel antes de publicar.
2. **Merge na `main`:** os jobs de CI rodam de novo e, se passarem, o deploy de **produção** aguarda **aprovação manual** (GitHub Environment `producao`). A aprovação é deliberada, porque a publicação de dados novos é uma decisão de privacidade.
3. **Depois do deploy:** smoke test. Se falhar, o rollback é promover o deploy anterior no Vercel ou reverter o commit.
4. Segredos (`VERCEL_TOKEN` etc.) ficam nos *secrets* do GitHub. `PSEUDO_KEY` **nunca** vai ao CI nem ao Vercel.

## 7. Estratégia para começar sem os dados reais

1. **Contrato de dados primeiro.** O dicionário (variável, pergunta original, tipo, categorias, ano) alimenta o gerador sintético, o validador e os agregados.
2. **Sintéticos plausíveis** com as variáveis do plano e as ações da Resolução Consepe nº 050/2018, incluindo **sujeira realista**: colunas com nomes diferentes por ano, grafias variadas, ausentes.
3. **Isolar o que vai mudar:** só `padronizar.py` e o mapeamento por ano dependem do formato real.
4. **Pedido formal de dados já no mês 6**, usando o dicionário como anexo.
5. **Marcar suposições** no código com `# SUPOSIÇÃO:`.

## 8. Backlog

Prioridade MoSCoW (M = deve, S = deveria, C = poderia) e pontos (1, 2, 3, 5, 8) ao lado do título. As histórias abaixo consolidam as 28 da v0.2.

### Fundação e CI/CD

**US01 — Repositório, ambiente e CI** (M, 8)
Como: Pesquisador/a-bolsista (mantenedor/a).
Quero: um repositório com ambiente reproduzível, configuração central e CI que valide cada push.
Para: que qualquer pessoa rode o projeto sem configuração manual e nenhuma alteração quebre o código ou exponha dados.
Critérios de Aceite:
- `uv sync` instala tudo; README com passo a passo; `config.py` concentra limiar, anos e caminhos.
- `.gitignore` bloqueia `data/raw`, `data/interim`, `.env` e chaves.
- CI com os jobs da seção 6.1 (lint, testes com cobertura ≥ 80%, privacidade, segredos, front); `main` protegida.

Testes:
- Válido: push com código correto deixa todos os jobs verdes.
- Inválido: commit com arquivo em `data/raw`, segredo falso ou célula com n = 3 exportada faz o CI falhar e bloqueia o merge.

**US02 — Pipeline de CD no Vercel** (M, 3)
Como: Pesquisador/a-bolsista (mantenedor/a).
Quero: deploy automático com aprovação manual para produção.
Para: publicar o painel com segurança.
Critérios de Aceite:
- Preview em cada pull request; produção só após CI verde e aprovação (Environment `producao`).
- Smoke test pós-deploy e rollback documentado; `PSEUDO_KEY` nunca vai ao CI nem ao Vercel.

Testes:
- Válido: PR gera preview; merge aprovado publica e o smoke test passa.
- Inválido: merge com CI vermelho não gera deploy; produção sem aprovação não publica.

### Contrato de dados e sintéticos

**US03 — Dicionário de dados e esquema validável** (M, 8)
Como: Pesquisador/a.
Quero: um dicionário com todas as variáveis do plano que gere o esquema de validação.
Para: guiar o ETL e o pedido de dados sem que documentação e código divirjam.
Critérios de Aceite:
- Cada variável tem nome padronizado, pergunta original, tipo, categorias, ano de vigência e fonte (PROGRAD ou PROPAAE).
- Marca variáveis identificadoras, quase-identificadoras e sensíveis.
- Esquema pandera derivado do dicionário ou verificado contra ele em teste.

Testes:
- Válido: dicionário completo gera o esquema sem erro.
- Inválido: variável presente no dicionário e ausente no esquema (ou o contrário) faz o teste falhar.

**US04 — Dados sintéticos PROGRAD e PROPAAE** (M, 8)
Como: Desenvolvedor/a.
Quero: dados falsos no formato do questionário (2024 a 2026) e de acesso às ações.
Para: desenvolver sem esperar os dados reais.
Critérios de Aceite:
- Colunas com nomes diferentes por ano, grafias variadas e valores ausentes; semente fixa; versionáveis no Git.
- PROPAAE cobre as ações do Art. 4º da Resolução Consepe nº 050/2018 e compartilha `matricula` com a PROGRAD, com taxa de correspondência configurável.

Testes:
- Válido: mesma semente gera arquivos idênticos; a taxa de correspondência configurada (ex.: 80%) é respeitada.
- Inválido: arquivo sintético sem coluna obrigatória é barrado pelo validador (US07).

### ETL

**US05 — Extração e padronização por ano** (M, 8)
Como: Pesquisador/a-bolsista (mantenedor/a).
Quero: ler CSV/XLSX por ano e levar tudo a um esquema único por meio de um mapeamento por ano.
Para: resolver mudanças do questionário em um só lugar.
Critérios de Aceite:
- Erro claro se o arquivo não existir ou a codificação falhar.
- Categorias normalizadas (renda, escolaridade); coluna desconhecida gera aviso, não falha silenciosa.

Testes:
- Válido: três anos com colunas diferentes saem no mesmo esquema.
- Inválido: arquivo ausente ou com codificação errada gera mensagem clara; coluna nova gera aviso.

**US06 — Pseudonimização da matrícula** (M, 3)
Como: Responsável pelos dados.
Quero: que a matrícula vire `id_pseudo` por HMAC.
Para: que nenhuma identificação siga adiante no pipeline.
Critérios de Aceite:
- Mesma matrícula e mesma chave geram o mesmo código; chaves diferentes geram códigos diferentes.
- Sem `PSEUDO_KEY` o pipeline aborta; matrícula e nome não existem em `interim` nem depois.

Testes:
- Válido: a mesma matrícula em dois anos gera o mesmo `id_pseudo`.
- Inválido: rodar sem chave aborta; busca por matrícula ou nome em `interim` e `processed` não encontra nada.

**US07 — Validação de esquema** (M, 3)
Como: Pesquisador/a-bolsista (mantenedor/a).
Quero: um relatório legível de divergências.
Para: corrigir o arquivo sem ler o código.
Critérios de Aceite:
- Lista variável, linha e motivo; separa erros bloqueantes de avisos.

Testes:
- Válido: arquivo correto passa sem erros.
- Inválido: valor fora das categorias gera erro bloqueante indicando variável e linha.

**US08 — Agregação com supressão de células pequenas** (M, 5)
Como: Responsável pelos dados.
Quero: tabelas agregadas sem células abaixo do limiar.
Para: impedir a reidentificação de estudantes.
Critérios de Aceite:
- Nenhuma célula com n abaixo do limiar (padrão 5, configurável) sai do pipeline.
- Supressão secundária: a célula suprimida não pode ser recuperada por subtração dos totais.

Testes:
- Válido: célula com n = 5 passa; célula com n = 4 é suprimida.
- Inválido: célula suprimida que seria recuperável pelos totais também é suprimida; o teste falha se não for.

**US09 — Orquestração por ano e armazenamento** (M, 5)
Como: Pesquisador/a-bolsista (mantenedor/a).
Quero: `python -m etl.pipeline --ano 2027` gravando `processed` em Parquet particionado por ano.
Para: incorporar um ano novo com um comando.
Critérios de Aceite:
- Idempotente: rodar duas vezes não duplica dados.
- Log da execução com ano, linhas, versão do esquema e data.

Testes:
- Válido: duas execuções do mesmo ano geram resultado idêntico.
- Inválido: ano sem arquivo gera erro claro e nada é gravado parcialmente.

**US10 — Cruzamento PROGRAD × PROPAAE** (C, 5)
Como: Pesquisador/a.
Quero: ligar o perfil ao acesso às ações por `id_pseudo`.
Para: responder quais ações são mais acessadas por qual perfil.
Critérios de Aceite:
- Relata taxa de correspondência e registros sem par.
- Modo agregado como padrão quando a PROPAAE enviar só quantitativos.

Testes:
- Válido: sintéticos com 80% de correspondência relatam cerca de 80%.
- Inválido: dado agregado, sem matrícula, não tenta junção individual e segue no modo agregado sem erro.

### Publicação e painel (React + Tailwind)

**US11 — Exportação de agregados estáticos** (M, 3)
Como: Desenvolvedor/a.
Quero: que o ETL grave os agregados suprimidos em `web/public/data` (JSON/CSV).
Para: alimentar o painel sem API nem banco em servidor.
Critérios de Aceite:
- Só agregados; cada arquivo traz versão e data de geração.

Testes:
- Válido: arquivos exportados sem célula pequena e sem coluna identificadora.
- Inválido: export com `id_pseudo` ou com n < 5 reprova o teste de privacidade e o CI.

**US12 — Painel de perfil socioeconômico e página "Sobre"** (S, 8)
Como: Membro do Colegiado de Pedagogia.
Quero: ver renda, escolaridade dos pais, origem escolar e modalidade de ingresso, com filtro por ano, e uma página que explique fontes e limitações.
Para: conhecer o perfil do curso e interpretar os números com cuidado.
Critérios de Aceite:
- Aviso quando uma categoria foi suprimida; texto alternativo e contraste adequado nos gráficos.
- Layout responsivo (Vite, Tailwind, Recharts).

Testes:
- Válido: trocar o ano atualiza todos os gráficos.
- Inválido: categoria suprimida aparece com aviso, não como zero; arquivo de dados ausente exibe mensagem amigável.

**US13 — Painel de ações de permanência** (S, 5)
Como: Coordenação do projeto.
Quero: ver quais ações são mais acessadas, por ano.
Para: avaliar o Programa de Permanência Estudantil.
Critérios de Aceite:
- Frequência por ação e ano, com filtros e aviso de supressão.

Testes:
- Válido: ranking de ações confere com o agregado exportado.
- Inválido: ação sem registros no ano aparece como "sem dados" sem quebrar a tela.

**US14 — Cruzamentos e exportação em CSV** (C, 5)
Como: Coordenação do projeto.
Quero: cruzar perfil e ação e baixar a tabela agregada.
Para: usar os dados no relatório final.
Critérios de Aceite:
- O CSV baixado é idêntico à tabela exibida, com as mesmas supressões.

Testes:
- Válido: CSV baixado bate com a tabela da tela.
- Inválido: cruzamento com células pequenas sai suprimido também no CSV.

### Governança e análise

**US15 — Pedido formal de dados** (M, 2)
Como: Coordenação do projeto.
Quero: o pedido a PROGRAD e PROPAAE gerado a partir do dicionário.
Para: solicitar exatamente o que precisamos, já no mês 6.
Critérios de Aceite:
- Distingue dado individual de agregado e justifica a matrícula para o cruzamento.
- Indica a base legal e o parecer ético/LGPD necessários.

Testes (revisão):
- Válido: o documento lista todas as variáveis do dicionário.
- Inválido: variável sem justificativa de necessidade é sinalizada na revisão.

**US16 — Política de dados, LGPD e guarda da chave** (M, 4)
Como: Coordenação do projeto.
Quero: registrar base legal, finalidade, retenção, acesso e o procedimento de guarda da `PSEUDO_KEY`.
Para: respaldar o uso dos dados e não perder a ligação entre anos.
Critérios de Aceite:
- Define onde o sistema roda, quem acessa, se o painel é público e por quanto tempo `raw` é mantido.
- Procedimento de guarda e transferência da chave aprovado pela coordenação.

Testes (revisão):
- Válido: coordenação aprova o documento.
- Inválido: checklist com item faltante (ex.: prazo de retenção de `raw`) impede marcar a história como pronta.

**US17 — Documentação de continuidade** (M, 3)
Como: Próximo/a mantenedor/a.
Quero: o guia "Como adicionar um ano novo" e o registro de decisões (`docs/decisoes.md`).
Para: dar continuidade sem depender de quem construiu.
Critérios de Aceite:
- Guia validado por alguém que não escreveu o código.
- Decisões registradas: pseudonimização, supressão, stack e limites do projeto.

Testes:
- Válido: pessoa nova roda o projeto do zero seguindo o README em até 1 dia.
- Inválido: passo ambíguo apontado pela pessoa vira correção no guia antes de fechar a história.

**US18 — Relatório estatístico em R/Quarto** (C, 5)
Como: Pesquisador/a.
Quero: documentos Quarto com descritivas, qui-quadrado e Cramér's V sobre tabelas de contingência.
Para: sustentar a análise do relatório final de IC, no lugar do Atlas.ti.
Critérios de Aceite:
- Funciona com dado agregado; ambiente restaurado com `renv`.
- Escopo mínimo, pois o R é novo para o mantenedor.

Testes:
- Válido: o relatório renderiza com os agregados sintéticos sem erro.
- Inválido: tabela com célula suprimida é tratada (excluída ou sinalizada), sem calcular estatística distorcida.

**Total:** 91 pontos (76 entre M e S; 15 em C: US10, US14 e US18).

## 9. Metas mensais (≈ 10 h/semana, ≈ 40 h/mês)

Alinhadas ao cronograma do plano de trabalho. Mês 1 = set/2026.

| Mês | Período | Meta (critério de conclusão) | Histórias | Pts |
| --- | --- | --- | --- | --- |
| 6 | fev/27 | Repositório rodando, **CI verde na `main`**, dicionário pronto e **pedido de dados enviado** | US01, US03, US15 | 18 |
| 7 | mar/27 | Sintéticos PROGRAD e PROPAAE versionados; política de dados e guarda da chave aprovadas | US04, US16 | 12 |
| 8 | abr/27 | ETL lê, padroniza e pseudonimiza os sintéticos | US05, US06 | 11 |
| 9 | mai/27 | **Marco:** `--ano` roda ponta a ponta, com validação e agregados suprimidos | US07, US08, US09 | 13 |
| 10 | jun/27 | Agregados exportados; **CD ativo**; painel de perfil no Vercel (estudar R em paralelo) | US02, US11, US12 | 14 |
| 11 | jul/27 | Painel de ações; **adaptação aos dados reais** (revisar `# SUPOSIÇÃO:`); cruzamento se houver dado individual | US13, US10 | 10 |
| 12 | ago/27 | Guia de continuidade; análise em R; apoio ao relatório final | US17, US18, US14 | 13 |

**Regra de atraso:** se o mês estourar, cortar nesta ordem: US14, US18, US10, US13. Nunca cortar US01 (CI), US06, US08, US16 e US17.

**Gatilhos:** quando os dados reais chegarem, antecipar a adaptação. Se só chegarem agregados, descartar a US10 e usar o modo agregado.

## 10. Riscos

| Risco | Mitigação |
| --- | --- |
| Formato real diferente do previsto | Isolar em `padronizar.py`; sintéticos com sujeira realista; mês 11 de adaptação |
| PROPAAE enviar só agregados | Modo agregado como padrão; decidir o tipo de pedido no mês 6 |
| Atraso na liberação dos dados | Desenvolver contra o contrato e os sintéticos |
| Reidentificação por categorias pequenas | Supressão primária e secundária; revisar categorias muito granulares |
| Painel público no Vercel | Publicar só agregados suprimidos; decidir acesso em US16 |
| Perda da chave de pseudonimização | US16 |
| Troca de bolsista | US17, testes e CI |
| Curva de aprendizado em React e R | Escopo mínimo; US14 e US18 são "poderia" |

## 11. Definição de pronto

- Código com testes passando no CI (todos os jobs da seção 6.1 verdes).
- Nenhum dado real ou chave no repositório.
- Documentação atualizada (dicionário, decisões ou README).
- Critérios de aceite da história verificados.
- Para publicação: preview revisado, aprovação manual dada e smoke test aprovado.

## 12. Questões em aberto

1. PROGRAD e PROPAAE enviarão dado **individual** (com matrícula) ou **agregado**?
2. O projeto precisa de parecer de comitê de ética para tratar dados com matrícula?
3. Quem guarda a `PSEUDO_KEY` institucionalmente?
4. O painel será público ou restrito ao Colegiado e ao grupo? (Vercel é público por padrão.)
5. Há interesse em estender a outros cursos? Se sim, incluir `curso` no esquema desde já.
