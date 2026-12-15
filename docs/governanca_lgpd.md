# Política de Governança de Dados, Conformidade LGPD e Guarda de Chaves

Política institucional de privacidade, segurança operacional e continuidade do projeto **Plataforma de Perfil e Permanência Estudantil (Pedagogia UEFS)**, vinculado ao projeto *Políticas Afirmativas e Permanência Estudantil na UEFS*.

---

## 1. Base Legal e Finalidade Institucional

### 1.1 Finalidade Específica
O tratamento dos dados tem finalidade estritamente vinculada a duas entregas acadêmico-institucionais no âmbito da Universidade Estadual de Feira de Santana (UEFS):
1. Elaboração do **relatório final de Iniciação Científica (IC)** sobre perfil socioeconômico e acesso às ações da Política de Assistência Estudantil (Resolução Consepe nº 050/2018);
2. Subsídio diagnóstico ao **Colegiado do Curso de Licenciatura em Pedagogia** para avaliação institucional e **revisão do Projeto Pedagógico de Curso (PPC)**.

É vedado qualquer uso comercial, disciplinar, avaliativo individual ou alheio à pesquisa e ao planejamento pedagógico do curso.

### 1.2 Enquadramento Legal (LGPD — Lei nº 13.709/2018)
- **Art. 7º, III e IV:** tratamento pela administração pública (autarquia/universidade estadual) para execução/avaliação de políticas públicas e realização de estudos por órgão de pesquisa, com anonimização sempre que possível.
- **Art. 11, II, "b" e "c":** tratamento de dados pessoais sensíveis (origem racial/étnica, renda, gênero e condição de beneficiário/a de assistência estudantil) indispensável ao exercício regular de políticas públicas afirmativas e estudos por órgão de pesquisa, garantida a anonimização na publicação.
- **Art. 12:** os produtos publicados em `web/public/data/` consistem exclusivamente em tabelas agregadas com supressão primária e secundária (`n < 5`), não sendo passíveis de reversão ou identificação individual.
- **Art. 6º (Princípios):** finalidade, adequação, necessidade (minimização), transparência, segurança e prevenção.

---

## 2. Arquitetura de Execução e Matriz de Controle de Acesso

O sistema é dividido em **camada local sensível** (máquina autorizada da/o pesquisador/a-bolsista ou estação institucional) e **camada pública/estática** (repositório Git, GitHub Actions CI/CD e Vercel).

- **Onde o ETL com dados reais roda:** exclusivamente na máquina local da/o mantenedor/a autorizado/a.
- **O que entra no Git e no CI/CD:** apenas código-fonte, testes, dicionário, mapeamentos anuais, **dados sintéticos** (`data/synthetic/`) e os **agregados suprimidos** (`web/public/data/`). O CI nunca recebe dados reais nem a `PSEUDO_KEY`.

| Camada / Diretório | Conteúdo | Versionado no Git? | Onde reside | Quem acessa |
| --- | --- | --- | --- | --- |
| `data/raw/` | Planilhas brutas recebidas da PROGRAD e PROPAAE (pode conter `matricula`) | **Nunca** (bloqueado em `.gitignore` + CI) | Máquina local autorizada (criptografada/protegida por senha) | Pesquisador/a-bolsista mantenedor/a e Coordenação do projeto |
| `data/interim/` | Arquivos Parquet padronizados e já pseudonimizados (`id_pseudo`), sem `matricula` nem `nome` | **Nunca** (bloqueado em `.gitignore` + CI) | Máquina local autorizada | Pesquisador/a-bolsista mantenedor/a e Coordenação do projeto |
| `data/processed/` | Partições Parquet por ano (`ano=AAAA/dados.parquet`) validadas e pseudonimizadas | **Nunca** (bloqueado em `.gitignore` + CI) | Máquina local autorizada | Pesquisador/a-bolsista mantenedor/a, Coordenação e análise local em R |
| `data/synthetic/` | CSVs sintéticos com semente determinística para desenvolvimento e CI | **Sim** | Repositório Git e CI | Público/Equipe do projeto (sem dados reais) |
| `web/public/data/` | Agregados em JSON/CSV com supressão primária e secundária (`n < 5`) e `manifesto.json` | **Sim** | Repositório Git + Painel Vercel | Público ou Colegiado (conforme decisão da Seção 3.2) |
| `.env` | Variável secreta `PSEUDO_KEY` | **Nunca** (bloqueado em `.gitignore` + Gitleaks) | Máquina local autorizada | Apenas mantenedor/a durante execução do ETL |

---

## 3. Regras de Exposição Pública e Alternativas de Acesso Restrito

### 3.1 Regras de Supressão Estatística (`LIMIAR_SUPRESSAO = 5`)
Toda tabela destinada à camada `web/public/data/` passa obrigatoriamente por `etl/agregar.py` e pela validação bloqueante de `etl/exportar.py`:
1. **Proibição de identificadores:** nenhuma tabela exportada pode conter as colunas `matricula`, `nome` ou `id_pseudo`.
2. **Supressão primária (`0 < n < 5`):** qualquer célula com contagem positiva estritamente menor que `LIMIAR_SUPRESSAO` (padrão `5`, configurável em `etl/config.py`) tem os campos `n` e `percentual` convertidos para `null` (JSON) / vazio (CSV) e recebe `suprimido: true`.
3. **Supressão secundária (proteção contra subtração de totais):** dentro de cada eixo de agrupamento (por ano e, nas tabelas cruzadas, nos dois eixos `linha` e `coluna`), se houver exatamente **uma** célula suprimida, a segunda menor célula elegível também é suprimida iterativamente até que nenhuma contagem oculta possa ser deduzida por diferença em relação aos totais marginais.
4. **Bloqueio automatizado no CI:** o job `privacidade` (`pytest -m privacy`) e a checagem de segurança (`validar_tabela_exportacao`) falham e bloqueiam qualquer merge na branch `main` se houver célula com `0 < n < 5` exposta ou coluna identificadora em `web/public/data/`.

### 3.2 Exposição Pública vs. Acesso Restrito ao Colegiado
Por padrão, a hospedagem no **Vercel** disponibiliza os arquivos estáticos em URL pública. Caso o **Colegiado de Pedagogia** ou a **Coordenação do projeto** opte por manter o painel em **acesso restrito** (apenas para docentes do Colegiado e equipe da pesquisa), as seguintes alternativas são suportadas sem alteração na lógica de negócio, pois a aplicação é 100% estática:

1. **Opção A — Painel público com agregados suprimidos (padrão v1):** mantém publicação no Vercel apenas com agregados `n >= 5`, alinhado à transparência ativa de indicadores institucionais anonimizados.
2. **Opção B — Proteção nativa no Vercel (Vercel Authentication / Password Protection):** restringe a URL do projeto no Vercel por senha institucional ou conta autorizada, sem alterar o código do repositório.
3. **Opção C — Migração para intranet/servidor institucional da UEFS:** gerar o bundle estático (`cd web && npm run build` em `web/dist/`) e publicá-lo em servidor HTTP interno da UEFS protegido por VPN ou autenticação institucional (SSO/LDAP UEFS).

---

## 4. Prazo de Retenção e Descarte Seguro dos Arquivos Brutos (`data/raw/`)

| Camada | Prazo máximo de retenção | Critério de encerramento e descarte |
| --- | --- | --- |
| `data/raw/` (dados brutos com `matricula`) | **Até 30 dias após a validação e consolidação anual** em `data/processed/` ou, no máximo, **até a aprovação do relatório final de IC** (o que ocorrer primeiro, limitado a 12 meses). | **Descarte seguro obrigatório:** após conferência dos logs de execução e exportação dos agregados, remover os arquivos de forma permanente (sem manter cópias na lixeira, em e-mails pessoais, nuvens comerciais ou dispositivos USB). Em Windows/Linux, utilizar remoção segura com sobrescrita quando disponível (`cipher /w` / `shred`) e limpar cópias temporárias locais. |
| `data/interim/` (Parquet pseudonimizado intermediário) | Durante o ciclo ativo de processamento do ano ou **até a conclusão do relatório final de IC**. | Exclusão definitiva da máquina local após confirmação da integridade de `data/processed/` e dos agregados públicos. |
| `data/processed/` (Parquet pseudonimizado particionado por ano) | Vigência do projeto de pesquisa e revisões do ciclo do PPC (revisão anual pela Coordenação). | Pode ser mantido localmente em ambiente institucional controlado enquanto houver continuidade da série histórica com a mesma `PSEUDO_KEY`, sem conter `matricula` nem `nome`. |
| `web/public/data/` (agregados anônimos `n >= 5`) | Permanente (arquivo histórico do curso e do projeto). | Não contém dados pessoais ou identificáveis. |

**Registro de descarte:** recomenda-se registrar data, arquivos descartados e responsável pela exclusão junto à documentação interna da Coordenação do projeto.

---

## 5. Procedimento Operacional de Gestão da `PSEUDO_KEY`

A variável `PSEUDO_KEY` alimenta o algoritmo `HMAC-SHA256` em `etl/pseudonimizar.py`. **A mesma matrícula só produz o mesmo `id_pseudo` entre anos distintos (2024, 2025, 2026, 2027...) se a mesma `PSEUDO_KEY` for preservada.** A perda da chave impede o cruzamento longitudinal de anos anteriores com novos anos sem reprocessar os dados brutos (que já podem ter sido descartados).

### 5.1 Geração da Chave
- A chave deve ter alta entropia (mínimo recomendado de **256 bits / 32 bytes aleatórios**, ex.: 64 caracteres hexadecimais).
- Nunca reutilizar a string ilustrativa do `.env.example` (`troque-por-uma-chave-secreta-local`).
- Exemplo de geração segura local (sem salvar no histórico do shell nem enviar à rede):
  ```bash
  python -c "import secrets; print(secrets.token_hex(32))"
  ```

### 5.2 Armazenamento Local Seguro (`.env`)
1. Copiar `.env.example` para `.env` na raiz do projeto apenas na máquina autorizada.
2. Inserir `PSEUDO_KEY=<valor_gerado>` no arquivo `.env`.
3. Garantir que `.env` **nunca** seja adicionado ao Git (`git status` não deve listá-lo; `.gitignore` e o job `segredos` com `gitleaks` no CI atuam como barreiras redundantes).
4. **Proibição absoluta:** `PSEUDO_KEY` nunca deve ser cadastrada em *GitHub Secrets*, variáveis de ambiente de CI, configurações do Vercel, scripts versionados ou mensagens de texto não criptografadas.

### 5.3 Backup Institucional
- A cópia de salvaguarda da `PSEUDO_KEY` fica sob responsabilidade da **Coordenação do projeto (docente responsável)** em cofre institucional seguro (gerenciador de senhas institucional com cofre criptografado ou envelope lacrado em armário físico trancado na sala da Coordenação/Departamento, **separado fisicamente** dos arquivos de dados brutos).
- Deve existir ao menos uma cópia de custódia com a Coordenação para evitar perda por defeito de computador ou desligamento de bolsista.

### 5.4 Transferência entre Bolsistas e Coordenação
Na entrada de novo/a bolsista ou troca de mantenedor/a:
1. A Coordenação valida o vínculo formal da/o novo/a bolsista com o projeto e coleta assinatura de ciência desta política e do termo de sigilo.
2. A `PSEUDO_KEY` é transmitida **presencialmente ou por canal institucional criptografado** (nunca por e-mail em texto aberto, WhatsApp ou commit).
3. A/o bolsista anterior remove imediatamente de sua máquina pessoal o arquivo `.env`, eventuais pastas `data/raw/`, `data/interim/` e `data/processed/`, confirmando o descarte à Coordenação.
4. **Quando rotacionar a chave:** apenas em caso de suspeita ou confirmação de vazamento/comprometimento da `PSEUDO_KEY`. Nesse caso, documenta-se o incidente e reprocessa-se toda a série histórica disponível a partir dos dados autorizados, pois `id_pseudo` antigos não serão compatíveis com os novos.

---

## 6. Controles de Versionamento, Auditoria e Checklist de Aprovação

- **Auditoria do ETL:** cada execução de `python -m etl.pipeline` emite log JSON estruturado (`RegistroExecucao`) com `ano`, `linhas_prograd`, `linhas_propaae`, `linhas_total`, `versao_esquema`, `timestamp`, `modo_cruzamento` e `taxa_correspondencia`.
- **Barreiras no GitHub (`ci.yml`):** `lint-python`, `test-python` (cobertura ≥ 80%), `privacidade` (`pytest -m privacy`), `segredos` (`gitleaks` + bloqueio de `data/raw`, `data/interim`, `data/processed`, `.env`, `*.pem`, `*.key`) e `front`.
- **Aprovação manual de publicação (`cd.yml`):** deploy em produção no Vercel exige CI verde e aprovação humana no GitHub Environment `producao`.

### Checklist de Conformidade (US16)
- [x] Finalidade institucional e base legal LGPD definidas (Seção 1).
- [x] Ambiente de execução do ETL e matriz de controle de acesso por camada definidos (Seção 2).
- [x] Regra de exposição pública (`LIMIAR_SUPRESSAO = 5`, primária e secundária) e alternativas de acesso restrito ao Colegiado registradas (Seção 3).
- [x] Prazo de retenção e procedimento de descarte seguro de `data/raw/` estabelecidos (Seção 4).
- [x] Procedimentos de geração, armazenamento em `.env`, backup institucional e transferência da `PSEUDO_KEY` especificados (Seção 5).
- [ ] Aprovação formal registrada pela Coordenação do projeto.
