# Solicitação Institucional de Dados (UEFS) — PROGRAD e PROPAAE

Documento formal de solicitação de dados vinculado ao projeto **Políticas Afirmativas e Permanência Estudantil na UEFS**, destinado à **Coordenadoria de Seleção e Admissão / Pró-Reitoria de Graduação (CSA/PROGRAD)** e à **Pró-Reitoria de Políticas Afirmativas e Assuntos Estudantis (PROPAAE)**, para composição do banco analítico referente ao curso de **Licenciatura em Pedagogia** (anos de referência **2024 a 2026**).

Este pedido é derivado integralmente do contrato de dados canônico do projeto (`etl/dicionario.yaml`, versão `1.0.0`).

---

## 1. Objetivo da Pesquisa e Finalidade Institucional

Os dados solicitados têm finalidade exclusivamente acadêmica e institucional:

1. **Relatório Final de Iniciação Científica (IC):** analisar o perfil socioeconômico das/os ingressantes de Pedagogia e a relação com o acesso às ações da Política de Assistência Estudantil (Resolução Consepe nº 050/2018).
2. **Subsídio à revisão do Projeto Pedagógico de Curso (PPC):** disponibilizar ao Colegiado de Pedagogia indicadores agregados e anonimizados que orientem ações de acolhimento, acompanhamento acadêmico e redução da evasão.

---

## 2. Modalidades de Atendimento: Dados Individuais Pseudonimizáveis vs. Modo Agregado

O pipeline técnico foi projetado para operar preferencialmente com **dados individuais pseudonimizáveis** e, alternativamente, em **modo agregado**, conforme a viabilidade institucional e o parecer ético/administrativo de cada pró-reitoria.

### 2.1 Cenário Preferencial — Dados Individuais Pseudonimizáveis (com `matricula`)

- **O que é solicitado:** registros individuais de estudantes do curso de Pedagogia (2024–2026) contendo o número de matrícula institucional (`matricula`) acompanhado apenas das variáveis socioeconômicas (PROGRAD) e de acesso a auxílios/bolsas (PROPAAE) listadas na Seção 3.
- **Justificativa estrita da `matricula`:** a `matricula` é necessária **exclusivamente** como chave de ligação para:
  1. Cruzar intersetorialmente o perfil socioeconômico (PROGRAD) com o acesso às ações de permanência (PROPAAE), respondendo quais ações atendem quais perfis estudantis;
  2. Permitir o acompanhamento longitudinal entre coortes de ingresso e anos de referência subsequentes sem duplicação de registros.
- **Descarte imediato e irreversibilidade no pipeline:** no momento da ingestão local pelo ETL (`etl/pseudonimizar.py`), a `matricula` (e qualquer coluna `nome`, caso conste acidentalmente no arquivo entregue) é convertida em um código irreversível (`id_pseudo`) via **HMAC-SHA256** com chave secreta externa (`PSEUDO_KEY`) e **removida imediatamente** das camadas intermediária (`data/interim/`) e processada (`data/processed/`). Os arquivos brutos originais (`data/raw/`) jamais são versionados nem saem da máquina local autorizada.

### 2.2 Cenário Alternativo — Modo Agregado (sem `matricula`)

- **Quando se aplica:** caso a PROGRAD e/ou a PROPAAE optem pelo fornecimento exclusivo de tabulações agregadas (quantitativos por ano e categoria, sem identificadores individuais).
- **Como é tratado pelo sistema:** o módulo de cruzamento (`etl/cruzar.py`) detecta automaticamente a ausência de `id_pseudo` e ativa o **modo agregado**, comparando as distribuições marginais entre perfil de ingresso (PROGRAD) e oferta/acesso às ações de permanência (PROPAAE), sem tentativa de junção individual.
- **Limitação aceita neste cenário:** não é possível gerar tabelas cruzadas diretas indivíduo-a-indivíduo (ex.: `modalidade_ingresso × acao_permanencia`, `faixa_renda_familiar × acao_permanencia`, `raca_cor × acao_permanencia`), preservando-se integralmente os painéis univariados e a análise de tendências por ano.

---

## 3. Escopo Completo das Variáveis Solicitadas (`etl/dicionario.yaml` v1.0.0)

Não são solicitados nomes civis/sociais, CPF, RG, endereço residencial, telefone, e-mail pessoal ou histórico escolar completo de disciplinas. Todas as 22 variáveis especificadas abaixo possuem justificativa explícita de necessidade vinculada aos objetivos da pesquisa.

Como complemento opcional, solicitar registros PROGRAD das coortes 2022–2023, se disponíveis, para ampliar o pareamento de beneficiários PROPAAE de coortes anteriores, e um indicador de matrícula efetiva que diferencie pessoas convocadas de efetivamente matriculadas.

### 3.1 Fonte: CSA/PROGRAD — Questionário Socioeconômico e Perfil de Ingresso

| Nome padronizado | Pergunta / Descrição (`etl/dicionario.yaml`) | Tipo / Nulável | Categorias esperadas | Classificação de sensibilidade | Justificativa de necessidade |
| --- | --- | --- | --- | --- | --- |
| `matricula` | Número de matrícula institucional da/o estudante | `string` (obrigatório) | — *(suprimida no cenário agregado)* | `identificadora` | Chave exclusiva para pseudonimização imediata (`id_pseudo` via HMAC-SHA256) visando ao cruzamento longitudinal e intersetorial PROGRAD × PROPAAE; descartada logo após a ingestão. |
| `ano_ingresso` | Ano de ingresso no curso de Pedagogia | `int` (obrigatório) | Anos vigentes: `2024`, `2025`, `2026` | `quase-identificadora` | Permite estratificar as coortes anuais de ingressantes e acompanhar a evolução temporal do perfil discente para a revisão do PPC. |
| `modalidade_ingresso` | Modalidade/categoria de ingresso na graduação | `category` (obrigatório) | `Ampla Concorrência`; `Cota Escola Pública`; `Cota PPI`; `Cota Indígena`; `Cota Quilombola`; `Cota Cigano`; `Cota Trans/Travesti/Transgênero`; `Cota PcD` | `sensivel` | Variável central para avaliar o alcance das políticas afirmativas de reserva de vagas da UEFS no curso de Pedagogia e sua relação com a permanência. |
| `faixa_renda_familiar` | Qual a renda mensal bruta total da sua família (em salários mínimos)? | `category` (anulável) | `Até 1 SM`; `Mais de 1 a 1,5 SM`; `Mais de 1,5 a 3 SM`; `Mais de 3 a 5 SM`; `Acima de 5 SM` | `sensivel` | Indicador primário de vulnerabilidade socioeconômica para dimensionar a demanda potencial por auxílios e bolsas estudantis. |
| `escolaridade_mae` | Qual o nível máximo de escolaridade concluído pela sua mãe ou responsável feminina? | `category` (anulável) | `Sem escolaridade`; `Ensino Fundamental incompleto`; `Ensino Fundamental completo`; `Ensino Médio incompleto`; `Ensino Médio completo`; `Ensino Superior incompleto`; `Ensino Superior completo ou pós-graduação` | `quase-identificadora` | Proxy consolidada na literatura educacional para capital cultural e escolarização familiar de primeira geração no ensino superior. |
| `escolaridade_pai` | Qual o nível máximo de escolaridade concluído pelo seu pai ou responsável masculino? | `category` (anulável) | `Sem escolaridade`; `Ensino Fundamental incompleto`; `Ensino Fundamental completo`; `Ensino Médio incompleto`; `Ensino Médio completo`; `Ensino Superior incompleto`; `Ensino Superior completo ou pós-graduação` | `quase-identificadora` | Complementa a caracterização de escolarização familiar intergeracional e eventuais assimetrias socioeconômicas de origem. |
| `tipo_escola_origem` | Em que tipo de escola você cursou a maior parte do Ensino Médio? | `category` (anulável) | `Pública`; `Privada sem bolsa`; `Privada com bolsa`; `Pública e privada` | `quase-identificadora` | Contextualiza a trajetória escolar prévia das/os ingressantes e subsidia o cruzamento com a modalidade de ingresso. |
| `raca_cor` | Como você se autodeclara quanto à raça/cor? | `category` (anulável) | `Preta`; `Parda`; `Branca`; `Amarela`; `Indígena`; `Não declarada` | `sensivel` | Essencial para monitorar a composição étnico-racial do curso e verificar a equidade de acesso às políticas de permanência. |
| `genero` | Com qual gênero você se identifica? | `category` (anulável) | `Feminino`; `Masculino`; `Não binário`; `Prefiro não informar` | `sensivel` | Permite caracterizar o perfil de gênero historicamente predominante em Pedagogia e identificar necessidades específicas (ex.: demanda por auxílio-creche). |
| `situacao_trabalho` | Qual é a sua situação atual de trabalho ou ocupação? | `category` (anulável) | `Não trabalha`; `Estágio ou bolsa acadêmica`; `Trabalho formal (CLT/estatutário)`; `Trabalho informal ou autônomo` | `quase-identificadora` | Analisa a conciliação entre trabalho e estudos, fator determinante para a permanência e integralização curricular no curso. |
| `meio_transporte` | Qual meio de transporte você utiliza com maior frequência para chegar à universidade? | `category` (anulável) | `A pé/bicicleta`; `Transporte público`; `Transporte próprio`; `Transporte escolar/fretado/carona` | `quase-identificadora` | Identifica barreiras de deslocamento e subsidia a análise da necessidade de apoio de transporte para acesso e permanência no curso. |
| `participa_renda_familiar` | Você participa da renda familiar? | `category` (anulável) | `Sim`; `Não` | `quase-identificadora` | Permite avaliar responsabilidades de contribuição financeira no domicílio e sua relação com a permanência estudantil. |
| `tipo_escola_fundamental` | Em que tipo de escola você cursou a maior parte do Ensino Fundamental? | `category` (anulável) | `Pública`; `Privada sem bolsa`; `Privada com bolsa`; `Pública e privada` | `quase-identificadora` | Complementa a caracterização da trajetória escolar anterior ao ingresso no Ensino Médio e no ensino superior. |
| `expectativa_ensino_superior` | Qual é sua principal expectativa em relação ao ensino superior? | `category` (anulável) | `Formação profissional/mercado de trabalho`; `Ascensão social/renda`; `Realização pessoal/conhecimento`; `Outra` | `publica` | Caracteriza as expectativas formativas e profissionais das/os ingressantes e orienta ações de acolhimento e planejamento pedagógico. |
| `condicao_moradia` | Qual é sua condição de moradia durante o período letivo? | `category` (anulável) | `Casa da família`; `Moradia própria/alugada na cidade`; `Residência universitária`; `Outra` | `quase-identificadora` | Contextualiza a situação habitacional e permite analisar possíveis necessidades de assistência estudantil relacionadas à moradia. |
| `lingua_estrangeira` | Qual língua estrangeira você conhece ou estuda? | `category` (anulável) | `Nenhuma`; `Inglês`; `Espanhol`; `Outra` | `publica` | Descreve repertórios linguísticos de ingresso e pode subsidiar ações de apoio acadêmico e acesso a materiais de estudo. |
| `acesso_computador` | Você tem acesso a computador? | `category` (anulável) | `Sim`; `Não` | `publica` | Dimensiona o acesso a equipamento necessário para atividades acadêmicas e identifica possível demanda por inclusão digital. |
| `acesso_internet` | Você tem acesso à internet? | `category` (anulável) | `Sim`; `Não` | `publica` | Dimensiona as condições de conectividade para participação em atividades acadêmicas e acesso a recursos educacionais. |

### 3.2 Fonte: PROPAAE — Registros de Acesso às Ações de Permanência (Resolução Consepe nº 050/2018)

| Nome padronizado | Pergunta / Descrição (`etl/dicionario.yaml`) | Tipo / Nulável | Categorias esperadas | Classificação de sensibilidade | Justificativa de necessidade |
| --- | --- | --- | --- | --- | --- |
| `matricula` | Número de matrícula institucional da/o estudante beneficiária/o | `string` (obrigatório) | — *(suprimida no cenário agregado)* | `identificadora` | Chave exclusiva para pareamento via `id_pseudo` com os dados da PROGRAD, permitindo identificar a cobertura das ações segundo renda, raça/cor e cota de ingresso; descartada após pseudonimização. |
| `ano_referencia` | Ano de referência do acesso à ação de permanência | `int` (obrigatório) | Anos vigentes: `2024`, `2025`, `2026` | `publica` | Delimita a série histórica anual de atendimento do Programa de Permanência Estudantil. |
| `acao_permanencia` | Modalidade/ação de permanência estudantil acessada (Art. 4º Resolução Consepe nº 050/2018) | `category` (obrigatório) | `Residência Universitária`; `Restaurante Universitário`; `Auxílio Residente`; `Auxílio Permanência`; `Auxílio Emergencial`; `Apoio a Entidades Estudantis`; `Apoio Psicossocial/Pedagógico/Clínico`; `Apoio a Ações Culturais/Desportivas/Recreativas` | `sensivel` | Permite mensurar a frequência e o perfil de atendimento de cada modalidade prevista na Resolução Consepe nº 050/2018. |
| `status_beneficio` | Situação atual do benefício ou solicitação na PROPAAE | `category` (anulável) | `Ativo`; `Concluído`; `Suspenso`; `Indeferido` | `sensivel` | Diferencia benefícios efetivamente ativos/concluídos de solicitações indeferidas ou suspensas, evitando distorções na avaliação da demanda reprimida. |

> **Nota sobre campos opcionais no modo agregado:** caso a entrega ocorra em modo agregado (Seção 2.2), as colunas `matricula` são omitidas e substituídas por uma coluna de contagem (`n`, `quantidade` ou `total`) associada às dimensões solicitadas por ano de referência.

---

## 4. Fundamentação Ética e Legal (LGPD e Parecer Institucional/CEP)

O tratamento dos dados solicitados observa integralmente a **Lei Geral de Proteção de Dados Pessoais (LGPD — Lei nº 13.709/2018)** e os princípios éticos de pesquisa envolvendo seres humanos:

1. **Base Legal e Finalidade (Art. 7º, III e IV; Art. 11, II, "b" e "c" da LGPD):**
   - Tratamento realizado no âmbito de universidade pública para **execução e avaliação de políticas públicas** (políticas afirmativas e assistência estudantil) e **realização de estudos por órgão de pesquisa**, garantindo-se, sempre que possível, a anonimização dos dados pessoais.
2. **Princípio da Minimização e Necessidade (Art. 6º, III da LGPD):**
   - Solicitam-se exclusivamente as 22 variáveis descritas no contrato de dados, vedando-se a inclusão de nomes, documentos civis ou dados de contato. A variável `matricula` tem uso estritamente transitório para pseudonimização criptográfica.
3. **Anonimização na Publicação e Supressão Estatística (Art. 12 da LGPD):**
   - Nenhuma informação individual ou microdado é publicado. Todos os arquivos exportados passam por agregação e **supressão primária (`0 < n < 5`) e secundária** (`etl/agregar.py`), impedindo a reidentificação direta ou por subtração dos totais marginais.
   - O bloqueio automático em `etl/exportar.py` e nos testes de privacidade (`pytest -m privacy`) impede qualquer exportação contendo `matricula`, `nome`, `id_pseudo` ou células abaixo do limiar de supressão.
4. **Necessidade de Parecer Institucional e do Comitê de Ética em Pesquisa (CEP/UEFS):**
   - A disponibilização de bases individuais contendo `matricula` e categorias sensíveis (`raca_cor`, `faixa_renda_familiar`, `genero`, `acao_permanencia`) deve ser submetida à **apreciação institucional das pró-reitorias envolvidas** e, conforme enquadramento da pesquisa com dados individuais secundários não publicamente disponíveis (Resolução CNS nº 510/2016 e Resolução CNS nº 466/2012), à **submissão/parecer do Comitê de Ética em Pesquisa (CEP/UEFS)** antes do recebimento dos arquivos individuais.
   - Enquanto não houver parecer favorável para dados individuais (ou caso a instituição delibere pelo fornecimento restrito), o pedido permanece plenamente viável no **cenário alternativo em modo agregado** (dados já anonimizados na origem, nos termos do art. 12 da LGPD).

---

## 5. Formato de Entrega, Prazos e Canal Seguro

- **Formato preferencial:** planilhas `.csv` (codificação UTF-8) ou `.xlsx`, organizadas por ano (`2024`, `2025`, `2026`) e por órgão (`prograd_{ano}` e `propaae_{ano}`). Variações de nomenclatura de colunas ou grafia de categorias não exigem retrabalho manual dos órgãos fornecedores, pois são normalizadas por mapeamento anual (`etl/mapeamentos/{ano}.yaml`).
- **Canal de transferência:** entrega direta por canal institucional oficial da UEFS (e-mail institucional com arquivo compactado protegido por senha entregue por canal distinto, ou mídia institucional entregue presencialmente à Coordenação do projeto), vedado o tráfego por repositórios Git, nuvens pessoais não institucionais ou aplicativos de mensagens.
- **Cronograma previsto:** solicitação protocolada a partir do Mês 6 do plano de trabalho (fev/2027), para recepção e incorporação ao ambiente seguro local da pesquisa.

---

## 6. Termo de Responsabilidade e Sigilo

A equipe executora do projeto (Coordenação docente e Pesquisador/a-bolsista de Iniciação Científica) compromete-se a:

1. Utilizar os dados exclusivamente para os objetivos descritos na Seção 1;
2. Manter os arquivos brutos (`data/raw/`) exclusivamente em estação de trabalho local protegida por senha e controle de acesso, sem versionamento em Git ou envio para serviços de CI/CD;
3. Executar a pseudonimização imediata por HMAC-SHA256 com guarda restrita da chave `PSEUDO_KEY`, conforme política registrada em `docs/governanca_lgpd.md`;
4. Publicar e compartilhar com o Colegiado de Pedagogia e em relatórios acadêmicos apenas tabelas agregadas com supressão de células pequenas (`n < 5`), sem qualquer possibilidade de identificação individual das/os discentes;
5. Realizar o descarte seguro dos arquivos brutos ao término do prazo de retenção definido na política de governança de dados.

**Responsáveis pelo Pedido:**
- Coordenação do Projeto *Políticas Afirmativas e Permanência Estudantil na UEFS* — Departamento de Educação / Colegiado de Pedagogia (UEFS)
- Pesquisador/a-Bolsista de Iniciação Científica (IC)
