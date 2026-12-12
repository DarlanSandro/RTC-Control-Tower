# Catálogo de Casos de Teste e Resultados Esperados — RTC Control Tower (Etapa 5B)

**Projeto:** RTC Control Tower  
**Etapa:** 5B / Revisões 5B.1 e 5B.2 — Catálogo de Casos de Teste, Procedência Cadastral e Cobertura Normativa 2027 *(sem implementação do motor tributário)*  
**Base oficial de referência:** `https://github.com/ReceitaFederal/calculadora-rtc-regime-regular`  
**Release fixada:** Tag `1.7.3` | Commit `354241487cc78173aa4836084b4a29c4da29d353` | Flyway `V0074`  
**SHA-256 SQLite (`calculadora-pro.db`):** `2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52`  
**Documentos complementares:** [11-mapeamento-regras-tributarias.md](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/architecture/11-mapeamento-regras-tributarias.md), [13-revisao-consistencia-tributaria-5b1.md](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/architecture/13-revisao-consistencia-tributaria-5b1.md) e [14-cobertura-normativa-transicao-2027.md](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/architecture/14-cobertura-normativa-transicao-2027.md)  
**Catálogo estruturado em JSON (39 casos, v1.2.0):** [test_cases_5b.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/test_cases_5b.json)

---

## 1. Objetivo e Princípios Obrigatórios

Este catálogo define **39 casos de teste estruturados** distribuídos em **9 grupos funcionais** para validar, futuramente, o comportamento do motor de auditoria tributária do RTC Control Tower. Todos os cenários seguem rigorosamente os **10 princípios obrigatórios**:

1. **NCM é ponto de partida**, não prova suficiente de enquadramento tributário.
2. **A calculadora oficial da Receita Federal é validadora**, não selecionadora automática de `cClassTrib` por NCM.
3. **A tabela-verdade `(A, E, S)` de `NcmAplicavelService.criticar()`** é a regra oficial de validação (`rejeita` se `!A` ou `(E && !S)`; `aceita` nos demais casos).
4. **Candidato localizado ≠ enquadramento confirmado** (condições textuais em `anxo_texto_item`, tomador e operação precisam ser verificadas).
5. **Valores `NULL` nunca equivalem a alíquota zero, isenção ou não incidência** (caso crítico dos `37/37` registros de IS em `aliquota_ad_valorem`).
6. **`cltr_cd` não é chave única** (15 colisões IBS/CBS × IS); usar sempre `(release_id, cltr_id)` + `situacao_tributaria -> tributo_situacao_tributaria -> tributo`.
7. **Nunca presumir NF-e (55) ou NFC-e (65)** quando o tipo de DF-e não for informado; separar análise cadastral de validação de operação fiscal.
8. **Informações insuficientes geram `PENDENTE`**, nunca classificação presumida.
9. **`000001` (`cltr_id = 1`) não é atribuído automaticamente** a qualquer item sem benefício em `ncm_aplicavel` sem revisão do cenário operacional completo.
10. **Registros fictícios de simulação (`TRTR_ID = 43` / `221001`)** devem receber estado `SIMULACAO` e ser excluídos de qualquer resultado tributário real validado.

---

## 2. Modelo de Dados Cadastrais para os Casos de Teste

| Campo | Obrigatoriedade no cadastro | Valores permitidos / observação |
|---|---|---|
| `COD_PRODUTO` | Obrigatório | Código interno preservado como texto. |
| `DESCRICAO_PRODUTO` | Obrigatório | Essencial para checar restrições textuais de anexos (ex.: cogumelos/trufas, adição de açúcar). |
| `NCM` | Recomendado (obrigatório para regras por NCM) | 8 dígitos preservados como texto (zeros à esquerda). |
| `FINALIDADE_PRODUTO` | Condicional (crítico para desempate de anexos) | `ALIMENTACAO_HUMANA`, `ALIMENTACAO_ANIMAL`, `USO_INDUSTRIAL`, `USO_MEDICINAL`, `OUTRO`, `NAO_INFORMADO`. |
| `DESTINACAO_ANIMAL` | **Condicional** *(exigida apenas quando `FINALIDADE_PRODUTO = ALIMENTACAO_ANIMAL`)* | `ANIMAIS_DOMESTICOS`, `PRODUCAO_AGROPECUARIA`, `OUTROS_ANIMAIS`, `NAO_INFORMADO`. Não exigida para produtos cuja regra não depende dessa distinção. |
| `CARACTERISTICAS_COMPLEMENTARES` | Opcional *(texto livre auxiliar)* | Atributos físicos/composição para revisão humana. **Nunca interpretar automaticamente texto livre como comprovação jurídica de característica legal.** |
| `CEST`, `GTIN`, `UNIDADE_MEDIDA`, `CATEGORIA`, `MARCA`, `ORIGEM` | Opcionais | Não obrigatórios sem comprovação legal; `CEST` é exclusivo de ICMS-ST. |
| `TIPO_DFE` *(campo de operação, fora do cadastro puro)* | Condicional à validação de operação | Quando ausente, não presumir 55 nem 65. |

---

## 3. Separação entre `VALIDACAO_TECNICA_RECEITA` e `RESULTADO_ENQUADRAMENTO`

Todo caso de teste registra explicitamente dois campos independentes em `resultado_esperado`:

1. **`VALIDACAO_TECNICA_RECEITA`:** resultado exclusivo da crítica técnica da Calculadora oficial (`ACEITA`, `REJEITADA`, `NAO_EXECUTADA`).
2. **`RESULTADO_ENQUADRAMENTO`:** veredito tributário consolidado (`VALIDADO`, `PENDENTE`, `DIVERGENTE`, `NAO_COBERTO_PELA_BASE`, `SIMULACAO`). **Aceitação técnica (`ACEITA`) nunca se converte automaticamente em `VALIDADO` sem evidência estruturada das condições legais.**
3. **Procedência da finalidade (5B.2):** cada caso registra `ORIGEM_INFORMACAO_FINALIDADE` (`DECLARACAO_USUARIO`, `DOCUMENTO`, `REVISAO_HUMANA`, `NAO_APLICAVEL`), `STATUS_VERIFICACAO_FINALIDADE` (`NAO_VERIFICADA`, `VERIFICADA_DOCUMENTALMENTE`, `CONFIRMADA_REVISAO_HUMANA`, `NAO_APLICAVEL`) e `CATEGORIA_RELATORIO` (distinguindo *"Validado com base nas informações declaradas"* de *"Validado com evidência documental"*).
4. **Cobertura dupla (5B.2):** cada caso separa `COBERTURA_RELEASE_OFICIAL` (`COBERTO`, `PARCIAL`, `NAO_COBERTO`) de `COBERTURA_NORMATIVA` (`FUNDAMENTO_IDENTIFICADO`, `FUNDAMENTO_PARCIAL`, `PENDENTE_DE_DEFINICAO`, `NAO_IDENTIFICADO`), detalhada em [14-cobertura-normativa-transicao-2027.md](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/architecture/14-cobertura-normativa-transicao-2027.md).

| Estado (`RESULTADO_ENQUADRAMENTO`) | Quando aplicar | Subcategorias recomendadas no catálogo |
|---|---|---|
| **`VALIDADO`** | Condições cadastrais, legais, temporais e operacionais (incluindo DF-e) foram verificadas com cobertura da base oficial. **Nunca usar apenas porque a crítica técnica da Receita aceita a combinação.** | `VALIDADO_CENARIO_INFORMADO`, `FRONTEIRA_INICIAL_INCLUSIVA`, `ALIQUOTA_REFERENCIA_TESTE_2026`, `REDUCAO_APLICADA_SOBRE_REFERENCIA_2026`, `VALIDADO_COM_DFE_NFE_55`, `PERIODO_TESTE_2026_NAO_CONFUNDIR_COM_DEVIDO`, `SEM_SOBREPOSICAO_NA_1_7_3_COM_SALVAGUARDA_PARA_FUTURAS_RELEASES`. |
| **`PENDENTE`** | Faltam informações cadastrais, condições legais textuais, tipo de DF-e ou definição operacional para concluir sem presunção. | `INFORMACAO_CADASTRAL_INSUFICIENTE`, `EXCLUSAO_DE_BENEFICIOS_REVISAO_REGRA_GERAL`, `MULTIPLOS_CANDIDATOS_DEPENDENTES_DE_OPERACAO`, `MULTIPLAS_CLASSIFICACOES_CANDIDATAS`, `CONDICAO_LEGAL_NAO_COMPROVADA`, `DESCRICAO_INSUFICIENTE_PARA_EXCECAO_LEGAL`, `ANALISE_CADASTRAL_COMPATIBILIDADE_DFE_NAO_VALIDADA`, `CLASSIFICACAO_SEM_NCM_COM_CONDICAO_SUBJETIVA_NAO_ATENDIDA`, `AUSENCIA_DE_BENEFICIO_NCM_EXIGE_VALIDACAO_OPERACAO`, `DFE_COMPATIVEL_MAS_SEM_TRATAMENTO_CALCULADORA_OFICIAL`, `DESAMBIGUACAO_POR_CLTR_ID_E_TRIBUTO`, `NCM_VIGENTE_NO_ULTIMO_DIA_SEM_OPERACAO_DFE`, `ALIQUOTA_AD_VALOREM_LOCALIZADA_OPERACAO_NAO_VALIDADA`. |
| **`DIVERGENTE`** | Incompatibilidade objetiva e comprovada entre os dados informados e a regra oficial vigente (exceção NCM, DF-e incompatível ou NCM expirado). | `REJEITADO_PELA_CRITICA_OFICIAL_AES`, `INCOMPATIBILIDADE_CLASSIFICACAO_COM_TIPO_DFE`, `INCOMPATIBILIDADE_DFE_E_VIGENCIA_EM_COLISAO`, `NCM_EXPIRADO_NA_DATA_REFERENCIA`. |
| **`NAO_COBERTO_PELA_BASE`** | A data de referência, o tributo ou a alíquota não possui cobertura suficiente na versão `1.7.3` da base oficial (exige atualização da fonte). | `DATA_ANTERIOR_INICIO_VIGENCIA`, `REGRA_EM_ABERTO_MAS_BASE_DESATUALIZADA_PARA_PERIODO`, `AUSENCIA_DE_ALIQUOTA_PARA_PERIODO`, `IS_ALIQUOTA_INDISPONIVEL_NULL_NA_BASE_1_7_3`, `TRANSICAO_2027_BASE_1_7_3_DESATUALIZADA_IS_ANTES_MP_1399`, `VESPERA_EFEITOS_MP_1399_EXIGE_ATUALIZACAO_BASE`, `IS_VIGENTE_MP_1399_MAS_BASE_1_7_3_SEM_ALIQUOTAS`, `PERIODO_FORA_DA_COBERTURA_DA_VERSAO_BASE`, `DESAMBIGUACAO_CLTR_ID_VALIDA_MAS_PERIODO_2027_SEM_ALIQUOTA_BASE`. |
| **`SIMULACAO`** | Resultado originado de registro fictício na base oficial (`TRTR_ID = 43` / `221001`) ou ambiente sintético de demonstração. | `REGISTRO_FICTICIO_TRTR_ID_43`. |

---

## 4. Resumo dos 39 Casos de Teste por Grupo

*(Todos os 18 atributos obrigatórios de cada caso — entrada, dados ausentes, candidatos, tributos, exceções, condições legais, resultado esperado, justificativa, fundamentação, evidência e limitações — constam integralmente em [test_cases_5b.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/test_cases_5b.json).)*

### 4.1 Grupo A — Arroz NCM `10063021` (4 casos)

| ID | Cenário | Entradas-chave | Candidatos aceitos `(A,E,S)` / rejeitados | Estado esperado | Motivo / por que não presumir |
|---|---|---|---|---|---|
| `TC-A01` | Arroz alimentação humana | `ALIMENTACAO_HUMANA`, `NF-e (55)`, `2026-06-01` | Aceitos: `200003` (`14`), `200038` (`49`), `515001` (`98`), `000001` (`1`). Rejeitado: `200034` (`45`, `A=1/E=1/S=0`). | **`VALIDADO`** (`cltr_id=14`, `200003`, 100%) | Anexo I item 1 (Art. 125) satisfeito + NF-e 55 compatível. `DESTINACAO_ANIMAL` não exigida. |
| `TC-A02` | Arroz cães e gatos (pet) | `ALIMENTACAO_ANIMAL` + `ANIMAIS_DOMESTICOS`, `NF-e (55)` | Todos os benefícios por NCM (`14`, `45`, `49`, `98`) descartados por condição legal. | **`PENDENTE`** (hipótese `000001` para revisão) | Anexo I exige consumo humano; Anexo IX item 19 exclui expressamente *"animais domésticos"*. `000001` não é atribuído automaticamente sem checar outras hipóteses operacionais. |
| `TC-A03` | Arroz animais de produção agropecuária | `ALIMENTACAO_ANIMAL` + `PRODUCAO_AGROPECUARIA`, `NF-e (55)` | Elegíveis no Anexo IX item 19: `200038` (`49`, 60%) e `515001` (`98`, diferimento 60%). | **`PENDENTE`** | Impossível escolher entre `200038` e `515001` sem dados da operação/destinatário sobre diferimento (Art. 138, § 2º). |
| `TC-A04` | Arroz sem finalidade ou destinação informada | `NAO_INFORMADO`, sem `TIPO_DFE` | `14`, `49`, `98`, `1` | **`PENDENTE`** | NCM isolado não distingue consumo humano, agropecuário ou pet; DF-e não pode ser presumido. |

### 4.2 Grupo B — Hortícolas congelados NCM `07108000` e `V0073` (4 casos)

| ID | Cenário | Entradas-chave | `VALIDACAO_TECNICA_RECEITA` | `RESULTADO_ENQUADRAMENTO` | Motivo |
|---|---|---|---|---|---|
| `TC-B01` | Brócolis congelado (não excepcionado) | `ALIMENTACAO_HUMANA`, texto livre *"brócolis"*, `NF-e (55)` | `ACEITA` (`200014` pós-`V0073`, `A=1/E=0/S=1`) | **`PENDENTE`** (hipótese `200014`) | Exclusão de cogumelo/trufa está apenas em texto livre; não pode ser presumida como prova jurídica automática. |
| `TC-B02` | Cogumelos congelados sem açúcar | `ALIMENTACAO_HUMANA`, texto livre *"cogumelo sem açúcar"*, `NF-e (55)` | `ACEITA` (`200034` pela linha `(1,1,1)` via `ncma_id=378`) | **`PENDENTE`** (hipótese `200034`) | Comprova a linha `(1,1,1)` na crítica técnica, mas ser cogumelo e não conter açúcar/edulcorantes constam apenas em texto livre. |
| `TC-B03` | Trufas congeladas sem confirmação de açúcares/edulcorantes | `ALIMENTACAO_HUMANA`, trufa, `NF-e (55)` | `ACEITA` | **`PENDENTE`** (hipótese `200034`) | Condição *"sem adição de açúcar ou de outros edulcorantes"* não comprovada no cadastro. |
| `TC-B04` | Descrição insuficiente (*"Outros produtos hortícolas congelados"*) | `ALIMENTACAO_HUMANA`, sem `TIPO_DFE` | `ACEITA` | **`PENDENTE`** | Descrição repete a NCM e não distingue hortícola geral de cogumelo/trufa. |

### 4.3 Grupo C — Múltiplas classificações (4 casos)

| ID | NCM | Qtd. candidatos | Aceitos `(A,E,S)` | Rejeitados `(A,E,S)` | Estado esperado | Fator ausente que impede escolha única |
|---|---|---:|---|---|---|---|
| `TC-C01` | `15131900` | 5 | `200011`, `200033`, `200034`, `200038`, `515001` | — | **`PENDENTE`** | Finalidade, composição enteral/parenteral e perfil do tomador (órgão público). |
| `TC-C02` | `25010090` | 5 | `200003`, `200011`, `200033`, `200038`, `515001` | — | **`PENDENTE`** | Finalidade (Cesta Básica × nutrição clínica × sal pecuário × industrial). |
| `TC-C03` | `07011000` | 4 | `200014`, `200038`, `515001` | `200034` (`encm_id=38`, `0701`) | **`PENDENTE`** | Certificação legal de semente e enquadramento em diferimento. |
| `TC-C04` | `07020000` | 4 | `200014`, `200038`, `515001` | `200034` (`encm_id=39`, `07020000`) | **`PENDENTE`** | Finalidade e DF-e não informados. |

### 4.4 Grupo D — Colisões de código CST / `cClassTrib` (3 casos)

| ID | Código colidido | `cltr_id` IBS/CBS | `cltr_id` IS | Data | Estado esperado | Comprovação |
|---|---|---:|---:|---|---|---|
| `TC-D01` | `000001` (CST `000`) | `1` (Tributação integral) | `139` (1º fornecimento IS) | `2026-06-01` | **`PENDENTE`** | Separa `cltr_id=1` de `139` via `tributo_situacao_tributaria` e vigência (`IS` só em 2027+). |
| `TC-D02` | `200003` (CST `200`) | `14` (Anexo I Cesta Básica) | `153` (Remessa por conta e ordem IS) | `2027-06-01` | **`NAO_COBERTO_PELA_BASE`** | Em 2027 ambos estão vigentes na tabela `tributo`; só `cltr_id + tributo` resolve a colisão. |
| `TC-D03` | `400001` (CST `400`) | `69` (Transporte coletivo) | `161` (Exportação IS) | `2026-06-01` | **`DIVERGENTE`** | `cltr_id=69` incompatível com `NF-e (55)` e `cltr_id=161` fora de vigência em 2026. |

### 4.5 Grupo E — Classificações sem restrição NCM (3 casos)

- **`TC-E01` (`000001` / `cltr_id=1`, NCM `85171300`):** `qtd_ncma = 0` → **`PENDENTE`** (não atribuir `000001` automaticamente sem validar operação/DF-e).
- **`TC-E02` (`200002` / `cltr_id=13`, NCM `10063021`):** `qtd_ncma = 0` (Art. 110 — bem de capital para produtor rural não contribuinte ou TAC) → **`PENDENTE`** (ausência de linha em `ncm_aplicavel` não torna o benefício aplicável a qualquer produto).
- **`TC-E03` (`200034` / `cltr_id=45`, NCM `10063021`):** rejeitado pela crítica oficial `(A=1, E=1, S=0)` → **`DIVERGENTE`**.

### 4.6 Grupo F — Vigências e fronteiras temporais (6 casos)

- **`TC-F01` (Primeiro dia `2026-01-01`):** `200003` + `aliquota_referencia` vigentes (intervalo fechado `BETWEEN`) → **`VALIDADO`**.
- **`TC-F02` (Último dia `2026-01-31`):** NCM `65061000` (`ncm_fim_vigencia = 2026-01-31`) ainda válido no último dia → **`PENDENTE`** (por falta de DF-e/operação).
- **`TC-F03` (Um dia antes `2025-12-31`):** antes do início de vigência de IBS/CBS (`2026-01-01`) → **`NAO_COBERTO_PELA_BASE`**.
- **`TC-F04` (Um dia depois `2026-02-01`):** NCM `65061000` expirado após `2026-01-31` (assim como `cltr_id=64` expira em `2026-01-02`) → **`DIVERGENTE`**.
- **`TC-F05` (`fim_vigencia IS NULL` em `2027-06-01`):** regra `200003` em aberto, mas `aliquota_referencia` encerra em `2026-12-31` → **`NAO_COBERTO_PELA_BASE`** (separa vigência da regra de cobertura da versão `1.7.3`).
- **`TC-F06` (Sobreposição de períodos):** consulta na base `1.7.3` comprovou **0 sobreposições** em `percentual_reducao` e `aliquota_referencia`; registra salvaguarda obrigatória de erro/pendência caso futuras versões contenham sobreposição.

### 4.7 Grupo G — Alíquotas, reduções, `NULL` e simulação (6 casos)

- **`TC-G01` (Alíquota de referência 2026):** `CBS 0,9000%`, `IBSUF 0,1000%`, `IBSMun 0,0000%` com marcação explícita de período de teste → **`VALIDADO`**.
- **`TC-G02` (Percentual de redução ≠ alíquota efetiva):** `pere_valor = 60,0000%` sobre `0,90%`/`0,10%` resulta em `0,36%`/`0,04%` (nunca 60%). `VALIDACAO_TECNICA_RECEITA = ACEITA`; `RESULTADO_ENQUADRAMENTO = PENDENTE` (coerente com `TC-B02`, pois a característica do produto `07108000` consta apenas em texto livre).
- **`TC-G03` (Alíquota *ad valorem* numérica):** `010001` (`cltr_id=5`, `aadv_ids 39..41`: `0,9000`/`0,1000`/`0,0000`) → **`PENDENTE`** (sem operação completa).
- **`TC-G04` (Ausência de valor em 2027):** `ALIQUOTA_PADRAO` vazia (`V0015`) e `aliquota_referencia` encerrada em `2026-12-31` → **`NAO_COBERTO_PELA_BASE`**.
- **`TC-G05` (IS com `37/37` valores `NULL`):** `aadv_valor IS NULL` em todos os 37 registros de IS (`afterMigrate.sql`) → **`NAO_COBERTO_PELA_BASE`** (jamais converter para 0% ou isenção).
- **`TC-G06` (`TRTR_ID = 43` / `cltr_cd = 221001`):** descrição oficial *"Alíquota fixa fictícia"* (`V0056`, valores `3,2850%`/`0,3650%`) → **`SIMULACAO`** (excluído de qualquer resultado real validado).

### 4.8 Grupo H — Cenários de Documento Fiscal / DF-e (4 casos)

- **`TC-H01` (`NF-e 55` informada):** compatível com `200003` (`tpdf_id=2`) → **`VALIDADO`**.
- **`TC-H02` (`NFC-e 65` informada com `515001`):** `515001` (`cltr_id=98`) aceita apenas `NF-e (55)`, `NFS-e (91)` e `Duimp (96)` — **não aceita `NFC-e (65)`** → **`DIVERGENTE`**.
- **`TC-H03` (`Duimp 96` informada com `200003`):** vinculada em `tipo_dfe_classificacao`, porém `tipo_dfe.tpdf_b_possui_tratamento_calculadora = FALSE` → **`PENDENTE`**.
- **`TC-H04` (DF-e não informado):** mantém `200003` como candidato cadastral aderente, **não presume 55 nem 65** e registra `compatibilidade_dfe_validada = false` → **`PENDENTE`**.

---

## 5. Cenários de Transição Tributária (Grupo I — 5 casos) e Fontes Legais Oficiais

### 5.1 Marcos normativos oficiais pesquisados

| Norma | Publicação / meio | Produção de efeitos / vigência | Impacto na validação tributária |
|---|---|---|---|
| **Emenda Constitucional nº 132/2023** | 20/12/2023 (DOU) | Transição gradual 2026–2033 | Institui constitucionalmente IBS, CBS e Imposto Seletivo (IS). |
| **Lei Complementar nº 214/2025** | 16/01/2025 (DOU / Planalto) | Período de teste em **01/01/2026**; CBS plena e extinção de PIS/COFINS em **01/01/2027** | Define alíquotas de teste de 2026 (`CBS 0,9%` e `IBS 0,1%`) compensáveis com PIS/COFINS ou dispensadas mediante cumprimento de obrigações acessórias. **Alíquota de teste ≠ valor efetivamente devido.** |
| **Medida Provisória nº 1.399/2026** | **04/11/2026** (edição extra do DOU — Planalto / gov.br / Congresso Nacional; consultado em `2026-12-03`) | **Art. 19:** entra em vigor na publicação (`04/11/2026`), **produzindo efeitos a partir de 02/02/2027** (anterioridade nonagesimal) até o início da lei prevista no art. 15. **Situação em `03/12/2026`:** em tramitação na Comissão Mista (instalada em `02/12/2026`; Pres. Sen. Eliziane Gama; Rel. Dep. Reginaldo Lopes; prazo inicial até `12/02/2027`, prorrogável por 60 dias). | Regulamenta alíquotas transitórias do **IS** para 2027. **Obrigatório acompanhar alterações, conversão em lei ou perda de eficácia.** A base `1.7.3` não determina isoladamente o IS em 2027 (`37/37` valores `NULL`), e **não se presume ausência de incidência ou alíquota zero antes de `02/02/2027`**. |

### 5.2 Casos de transição do Grupo I

| ID | Data de referência | Contexto normativo | Comportamento da base `1.7.3` | Estado esperado |
|---|---|---|---|---|
| `TC-I01` | `2026-06-01` | Período de teste 2026 (LC 214/2025) | `aliquota_referencia` vigente (`0,9%`/`0,1%`); IS fora de vigência | **`VALIDADO`** *(com aviso explícito: alíquota de teste ≠ valor efetivamente devido)* |
| `TC-I02` | `2027-01-15` | Transição 2027 (CBS plena; IS ainda antes da MP 1.399/2026) | `aliquota_referencia` encerrada em `2026-12-31`; `tributo` marca IS em `2027-01-01` com `aadv_valor = NULL` | **`NAO_COBERTO_PELA_BASE`** *(exigir atualização da base)* |
| `TC-I03` | `2027-02-01` | Véspera dos efeitos da MP 1.399/2026 (último dia da noventena) | IS ainda sem cobrança efetiva; base `1.7.3` sem parâmetros de 2027 | **`NAO_COBERTO_PELA_BASE`** |
| `TC-I04` | `2027-02-02` | Início da produção de efeitos da MP 1.399/2026 para o IS | Classificações de IS existem, mas `37/37` alíquotas são `NULL` na `1.7.3` | **`NAO_COBERTO_PELA_BASE`** *(nunca presumir ou hardcodear alíquotas fora da base oficial)* |
| `TC-I05` | `2028-06-01` | Exercício pós-transição 2027 | Sem cobertura tarifária na release `1.7.3` | **`NAO_COBERTO_PELA_BASE`** |

---

## 6. Matriz de Cobertura (Regras e Relacionamentos da Etapa 5A × Casos da Etapa 5B)

| # | Regra ou relacionamento mapeado na Etapa 5A | Casos de teste que cobrem |
|---:|---|---|
| 1 | `ncm -> ncm_aplicavel` (prefixo 2–8 dígitos sem FK física) | `TC-A01`, `TC-A02`, `TC-A03`, `TC-A04`, `TC-B01`, `TC-C01`, `TC-C02`, `TC-C03`, `TC-C04` |
| 2 | Tabela-verdade `(A, E, S)` — linha `(1, 0, 1)` aceito | `TC-A01`, `TC-B01`, `TC-C01`, `TC-C02` |
| 3 | Tabela-verdade `(A, E, S)` — linha `(1, 1, 0)` rejeitado | `TC-A01`, `TC-A02`, `TC-C03`, `TC-C04`, `TC-E03` |
| 4 | Tabela-verdade `(A, E, S)` — linha `(1, 1, 1)` reaberto sem exceção | `TC-B02`, `TC-B03`, `TC-B04` |
| 5 | `ncm_aplicavel -> anexo` (`anxo_texto_item` com condições textuais) | `TC-A01`, `TC-A02`, `TC-A03`, `TC-B01`, `TC-B02`, `TC-B03`, `TC-B04` |
| 6 | Migração `V0073` (exclusão de `ENCM_ID = 67` em `07108000`) | `TC-B01`, `TC-B02`, `TC-B03`, `TC-B04` |
| 7 | Colisões de `cltr_cd` entre IBS/CBS e IS (`cltr_id + tributo`) | `TC-D01`, `TC-D02`, `TC-D03` |
| 8 | `situacao_tributaria -> tributo_situacao_tributaria -> tributo` | `TC-A01`, `TC-D01`, `TC-D02`, `TC-D03`, `TC-G05` |
| 9 | Classificações sem linha em `ncm_aplicavel` (`156/202`) e não atribuição automática de `000001` | `TC-A02`, `TC-E01`, `TC-E02` |
| 10 | Vigências em intervalo fechado (início, fim, véspera, posterior, `NULL`, sobreposição) | `TC-F01`, `TC-F02`, `TC-F03`, `TC-F04`, `TC-F05`, `TC-F06` |
| 11 | `aliquota_referencia` (2026) e ausência em 2027+ (`V0015`/`V0053`) | `TC-G01`, `TC-G04`, `TC-I01`, `TC-I05` |
| 12 | `percentual_reducao` (redução ≠ alíquota efetiva) | `TC-A01`, `TC-G02` |
| 13 | `aliquota_ad_valorem` (numéricos reais + `37/37 NULL` de IS) | `TC-G03`, `TC-G05`, `TC-I04` |
| 14 | `tratamento_tributario` fictício `TRTR_ID = 43` (`221001` → `SIMULACAO`) | `TC-G06` |
| 15 | `tipo_dfe -> tipo_dfe_classificacao` (`55`, `65`, `Duimp`, não informado) | `TC-H01`, `TC-H02`, `TC-H03`, `TC-H04` |
| 16 | Transição tributária 2026–2027 e MP 1.399/2026 (`02/02/2027`) | `TC-I01`, `TC-I02`, `TC-I03`, `TC-I04`, `TC-I05` |

---

## 7. Separação Epistêmica (Fatos × Comportamento Java × Legislação × Inferências × Lacunas)

- **Fatos confirmados na base oficial `1.7.3` (`rtc_reference`):** 22 tabelas (`25.062` linhas), 15 colisões de `cltr_cd`, `37/37` valores `NULL` de IS em `aliquota_ad_valorem`, `aliquota_referencia` restrita a `2026-01-01..2026-12-31`, `TRTR_ID = 43` (*"Alíquota fixa fictícia"*), `0` sobreposições em `percentual_reducao` e `aliquota_referencia`, NCM `65061000` com `fim_vigencia = 2026-01-31`, `515001` sem vínculo com `NFC-e (65)`, `Duimp` com `tpdf_b_possui_tratamento_calculadora = FALSE`, e texto literal do Anexo IX item 19 (*"exceto de animais domésticos"*) e Anexo XV item 2 (*"exceto os cogumelos e trufas..."*).
- **Comportamento confirmado no código Java oficial:** tabela-verdade `(A, E, S)` em `NcmAplicavelService.criticar()`, intervalo fechado `BETWEEN inicio AND COALESCE(fim, :data)` em todos os repositórios, ausência de crítica NCM quando `!repository.tem(cltr_id, data)`, e `ORDER BY LENGTH DESC LIMIT 1` exclusivo de `AliquotaAdValoremProdutoRepository`.
- **Fundamento legal identificado:** EC 132/2023; LC 214/2025 (16/01/2025 — Arts. 110, 125, 133 § 1º, 135, 138 e § 2º, 146 § 2º, 148, 157, 409 § 2º, 412 I, 426 e Anexos I, VI, VII, IX, XV); MP nº 1.399/2026 (publicada em edição extra do DOU em 04/11/2026, produção de efeitos em 02/02/2027, vigência transitória até 31/12/2027, em tramitação em Comissão Mista).
- **Inferências técnicas:** definição da taxonomia de subcategorias dos 5 estados e da salvaguarda contra futuras sobreposições de vigência (`TC-F06`).
- **Informações ainda insuficientes / pendências abertas:**
  1. Atualização futura da base oficial da Receita Federal contendo as alíquotas definitivas de 2027 (Resolução do Senado) e as alíquotas do IS pós-MP 1.399/2026 (e eventual conversão em lei).
  2. Definição de como o futuro motor (Etapa 5C+) receberá `DESTINACAO_ANIMAL` e `CARACTERISTICAS_COMPLEMENTARES` na planilha Excel de entrada (colunas opcionais adicionais na aba `PRODUTOS` ou preenchimento assistido na revisão de pendências).
