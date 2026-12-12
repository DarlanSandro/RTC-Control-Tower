# Procedência Cadastral e Cobertura Normativa da Transição 2027 (Etapa 5B.2)

**Projeto:** RTC Control Tower  
**Etapa:** 5B.2 — Revisão de Procedência das Informações Cadastrais e Cobertura Normativa de 2027  
**Data da revisão e da consulta às fontes oficiais:** `2026-12-03`  
**Base oficial de referência:** Release `1.7.3` (commit `354241487cc78173aa4836084b4a29c4da29d353`, `V0074`, SQLite SHA-256 `2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52`)  
**Catálogo atualizado:** [test_cases_5b.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/test_cases_5b.json) (`schema_version 1.2.0`, `39` casos preservados) e [12-catalogo-casos-teste-tributario.md](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/architecture/12-catalogo-casos-teste-tributario.md)

---

## 1. Procedência da Finalidade do Produto (`FINALIDADE_PRODUTO`)

No MVP não se exige comprovação documental para todos os produtos, mas o sistema **deve distinguir expressamente** a finalidade declarada pelo usuário da finalidade verificada documentalmente ou por revisão humana.

Todos os 39 casos do catálogo passaram a incluir:
- **`ORIGEM_INFORMACAO_FINALIDADE`:** `DECLARACAO_USUARIO` (`31` casos) | `DOCUMENTO` | `REVISAO_HUMANA` | `NAO_APLICAVEL` (`8` casos sem finalidade informada/aplicável).
- **`STATUS_VERIFICACAO_FINALIDADE`:** `NAO_VERIFICADA` (`31` casos) | `VERIFICADA_DOCUMENTALMENTE` | `CONFIRMADA_REVISAO_HUMANA` | `NAO_APLICAVEL` (`8` casos).

### 1.1 Categorias obrigatórias de relatório (proibição de linguagem imprópria)

Quando `STATUS_VERIFICACAO_FINALIDADE = NAO_VERIFICADA`, é **proibido** usar expressões como *"comprovado"* ou *"verificado documentalmente"*. O relatório deve distinguir explicitamente:

| Categoria de relatório (`CATEGORIA_RELATORIO`) | Significado | Exemplos no catálogo |
|---|---|---|
| **`VALIDADO_COM_BASE_DECLARACAO`** | Condições atendidas a partir de informações declaradas pelo usuário (`DECLARACAO_USUARIO` / `NAO_VERIFICADA`), com aviso expresso dessa limitação. | `TC-A01`, `TC-F01`, `TC-F06`, `TC-G01`, `TC-H01`, `TC-I01`. |
| **`VALIDADO_COM_EVIDENCIA_DOCUMENTAL`** | Condições atendidas com evidência documental verificada (`DOCUMENTO` / `VERIFICADA_DOCUMENTALMENTE`). | Previsto para fluxos com comprovação documental. |
| **`PENDENTE_DE_INFORMACAO`** | Faltam dados cadastrais, DF-e ou condições legais no cadastro. | `TC-A04`, `TC-B03`, `TC-B04`, `TC-F02`, `TC-H04`. |
| **`PENDENTE_DE_REVISAO_HUMANA`** | Múltiplos candidatos, exclusão de benefícios com hipótese `000001`, ou característica presente apenas em texto livre. | `TC-A02`, `TC-A03`, `TC-B01`, `TC-B02`, `TC-C01`–`TC-C04`, `TC-G02`, `TC-H03`. |

---

## 2. Cobertura Normativa de 2027 — Distinção: Lei × TCU × Senado × MP

A ausência de um dado na release `1.7.3` da Receita Federal **não significa inexistência na legislação**. Abaixo separa-se rigorosamente cada camada normativa em **`03/12/2026`**:

### 2.1 O que está previsto em Lei (LC nº 214/2025)
- **IBS (Art. 344 da LC 214/2025):** para fatos geradores ocorridos entre **`01/01/2027` e `31/12/2028`**, incidem:
  - **Alíquota estadual:** **`0,05%`**
  - **Alíquota municipal:** **`0,05%`**
  - *(Total combinado de `0,1%`, observadas as reduções proporcionais dos regimes diferenciados previstas no parágrafo único.)*
- **CBS (Art. 347 da LC 214/2025):** para **`2027` e `2028`**, aplica-se a alíquota de referência geral **reduzida em `0,1` ponto percentual** (exceto combustíveis submetidos ao regime específico dos arts. 172 a 180).
- **Competência e aplicação provisória (Art. 349 da LC 214/2025):** compete ao **Senado Federal** fixar a alíquota de referência da CBS (2027–2033) por Resolução (prazo até `15 de dezembro`), a partir dos cálculos técnicos do TCU (arredondamento ao décimo mais próximo — art. 349, § 14). **Mecanismo de aplicação provisória:** se o Senado não editar a Resolução no prazo legal, aplicam-se provisoriamente as alíquotas apuradas pelo TCU até a deliberação definitiva.

### 2.2 O que foi calculado pelo TCU (Acórdão nº 2.933/2026)
- No **Acórdão nº 2.933/2026 – TCU – Plenário** (processo `TC 006.529/2026-7`, rel. Min. Vital do Rêgo, sessão extraordinária de **`28/10/2026`**):
  - **Alíquota de referência da CBS para 2027:** calculada tecnicamente em `11,3468%` e arredondada para **`11,3%`** (art. 349, § 14 da LC 214/2025).
  - **Redutor para compras públicas (2027):** **`44,2%`** (art. 370 da LC 214/2025).

### 2.3 O que já foi (ou ainda NÃO foi) formalmente fixado pelo Senado Federal em `03/12/2026`
- Em **`03/12/2026`**, a alíquota de referência da CBS para 2027 **ainda NÃO foi formalmente fixada por Resolução do Senado Federal**.
- A matéria encontra-se em discussão/deliberação na Comissão de Assuntos Econômicos (CAE) e no Senado, com prazo legal até **`15/12/2026`**. Portanto, `11,3%` deve ser tratado exclusivamente como **proposta técnica calculada pelo TCU**, jamais como percentual já fixado em Resolução do Senado.

### 2.4 Imposto Seletivo — MP nº 1.399/2026 (fonte normativa independente da base `1.7.3`)
- **Publicação:** **`04/11/2026`** (edição extra do DOU).
- **Dispositivos centrais:**
  - **Art. 15:** o Poder Executivo encaminhará ao Congresso Nacional, até `31/05/2027`, projeto de lei estabelecendo as alíquotas do IS aplicáveis a partir de `01/01/2028`.
  - **Art. 19:** *"Esta Medida Provisória entra em vigor na data de sua publicação, produzindo efeitos a partir de 2 de fevereiro de 2027 e permanecerá em vigor até o início da produção de efeitos da lei prevista no art. 15."*
- **Anexos I a V, produtos alcançados e critérios:** alíquotas-base, fatores de conversão (pela exclusão de ICMS/PIS/COFINS da base) e critérios ambientais/eficiência energética/sustentabilidade/reciclabilidade para veículos, aeronaves, embarcações, produtos fumígenos, bebidas alcoólicas, bebidas açucaradas, concursos de prognósticos e bens minerais extraídos (alinhados ao Anexo XVII da LC 214/2025), com pontos sujeitos a regulamentação infralegal.
- **Situação legislativa em `03/12/2026`:** em tramitação no Congresso Nacional; **Comissão Mista** instalada em **`02/12/2026`** (Pres. Sen. Eliziane Gama; Rel. Dep. Reginaldo Lopes); prazo inicial de 60 dias previsto até **`12/02/2027`**, prorrogável por igual período. Sujeita a emendas, conversão em lei ou perda de eficácia.
- **Relação com os `37/37` valores `NULL` em `aliquota_ad_valorem` na base `1.7.3`:** trata-se de **ausência de dado na release `1.7.3`** (nunca alíquota zero ou isenção), coexistindo com **existência de norma transitória em tramitação (MP 1.399/2026)**, **pendência de regulamentação** e **necessidade de atualização da fonte oficial**.

---

## 3. Matriz de Separação: `COBERTURA_RELEASE_OFICIAL` × `COBERTURA_NORMATIVA`

Todos os 39 casos separam explicitamente o que a release `1.7.3` cobre do que a legislação vigente/em tramitação prevê:

| Casos | Ano | `COBERTURA_RELEASE_OFICIAL` | `COBERTURA_NORMATIVA` | Síntese da diferença |
|---|---|---|---|---|
| Casos de 2026 (`29` casos, exceto `TC-G06`) | `2026` | `COBERTO` | `FUNDAMENTO_IDENTIFICADO` | Release `1.7.3` cobre integralmente o período de teste 2026 da LC 214/2025. |
| `TC-F03` (`2025-12-31`) | `2025` | `NAO_COBERTO` | `FUNDAMENTO_IDENTIFICADO` | Data anterior ao início legal da reforma (`01/01/2026`). |
| `TC-G06` (`TRTR_ID = 43`) | `2026` | `NAO_COBERTO` | `PENDENTE_DE_DEFINICAO` | Registro fictício de simulação (`221001`); excluído de enquadramento real. |
| `TC-D02`, `TC-F05`, `TC-G04`, `TC-G05`, `TC-I02`, `TC-I03`, `TC-I04` | `2027` | **`PARCIAL`** | **`FUNDAMENTO_PARCIAL`** | **Release `1.7.3`:** classificações/reduções IBS/CBS em aberto, mas sem alíquotas 2027 e `37/37` IS `NULL`. **Normas:** IBS Art. 344 definido em lei (`0,05%`+`0,05%`); CBS Art. 347 + TCU `11,3%` aguardando Resolução do Senado; IS na MP 1.399/2026 (efeitos `02/02/2027`, Comissão Mista). |
| `TC-I05` (`2028-06-01`) | `2028` | **`PARCIAL`** | **`PENDENTE_DE_DEFINICAO`** | IBS Art. 344 e CBS Art. 347 previstos em lei, mas IS 2028 depende do PL do Art. 15 da MP 1.399/2026 (até `31/05/2027`) e alíquotas dependem de Resolução do Senado. |

---

## 4. Registro Rastreável de Fontes Oficiais (Consulta em `2026-12-03`)

| Norma / Documento | Artigo / Dispositivo | URL oficial | Publicação | Consulta | Vigência / Produção de efeitos | Situação normativa em `03/12/2026` |
|---|---|---|---|---|---|---|
| **Emenda Constitucional nº 132/2023** | Arts. 153 VIII, 156-A e 195 V da CF/88 | https://www.planalto.gov.br/ccivil_03/constituicao/emendas/emc/emc132.htm | `2023-12-20` | `2026-12-03` | Transição 2026–2033 | Vigente (promulgada) |
| **Lei Complementar nº 214/2025** | Arts. 14, 125, 135, 138, 148, 344, 347, 349, 350, 370 e Anexos I, VI, VII, IX, XV e XVII | https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm | `2025-01-16` | `2026-12-03` | Teste `2026`; IBS `0,05%+0,05%` e CBS `-0,1 p.p.` em `2027–2028` | Vigente (sancionada e publicada) |
| **Acórdão nº 2.933/2026 – TCU – Plenário** (`TC 006.529/2026-7`) | Cálculo CBS 2027 (art. 349 § 14) e redutor compras públicas (art. 370) | https://portal.tcu.gov.br/ | `2026-10-28` | `2026-12-03` | Proposta CBS `11,3%` (`11,3468%`) e redutor `44,2%` para `2027` | Aprovado pelo TCU; não substitui Resolução do Senado |
| **Deliberação do Senado Federal (CAE / Plenário)** | Art. 349 da LC 214/2025 | https://www.senado.leg.br/ | *(pendente)* | `2026-12-03` | Prazo legal até `2026-12-15` para vigência em `2027` | **Pendente de Resolução** em `03/12/2026` |
| **Medida Provisória nº 1.399/2026** | Arts. 1º–19 (Arts. 15 e 19) e Anexos I–V | https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/mpv/mpv1399.htm e https://www.congressonacional.leg.br/ | `2026-11-04` (DOU extra) | `2026-12-03` | Vigor `04/11/2026`; **efeitos a partir de `02/02/2027`** | Em tramitação na Comissão Mista (instalada `02/12/2026`; prazo inicial `12/02/2027`) |
| **Calculadora RTC — Receita Federal** | Release `1.7.3` (`calculadora-pro.db`, `V0074`) | https://github.com/ReceitaFederal/calculadora-rtc-regime-regular | Release `1.7.3` | `2026-12-03` | Alíquotas de referência restritas a `2026-12-31`; `37/37` IS `NULL` | Base oficial carregada e reconciliada em `rtc_reference` |
