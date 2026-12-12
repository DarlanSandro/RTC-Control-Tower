# Revisão de Consistência Tributária — Catálogo de Casos de Teste (Etapa 5B.1)

**Projeto:** RTC Control Tower  
**Etapa:** 5B.1 — Revisão de Consistência Tributária do Catálogo de Casos de Teste  
**Data da revisão e da consulta normativa:** `2026-12-03`  
**Documentos atualizados:** [12-catalogo-casos-teste-tributario.md](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/architecture/12-catalogo-casos-teste-tributario.md) e [test_cases_5b.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/test_cases_5b.json) (`schema_version 1.1.0`, `39` casos preservados)

---

## 1. Separação explícita entre Validação Técnica e Enquadramento

Todos os **39 casos** passaram a registrar separadamente dois eixos independentes dentro de `resultado_esperado`:

- **`VALIDACAO_TECNICA_RECEITA`:** `ACEITA` (`28` casos) | `REJEITADA` (`4` casos) | `NAO_EXECUTADA` (`7` casos) — representa exclusivamente o veredito da crítica técnica da Calculadora oficial da Receita (`NcmAplicavelService.criticar()`, vigência e `tipo_dfe_classificacao`).
- **`RESULTADO_ENQUADRAMENTO`:** `VALIDADO` (`6` casos) | `PENDENTE` (`19` casos) | `DIVERGENTE` (`4` casos) | `NAO_COBERTO_PELA_BASE` (`9` casos) | `SIMULACAO` (`1` caso).

### 1.1 Auditoria de todos os 9 casos originalmente marcados como `VALIDADO` na Etapa 5B

| ID | Caso | `VALIDACAO_TECNICA_RECEITA` | Estado 5B | Estado 5B.1 (`RESULTADO_ENQUADRAMENTO`) | Fundamento da decisão |
|---|---|---|---|---|---|
| `TC-A01` | Arroz `10063021` alimentação humana + `200003` + `NF-e 55` | `ACEITA` | `VALIDADO` | **`VALIDADO`** *(mantido com justificativa reforçada)* | Condições legais do Anexo I item 1 (Art. 125) comprovadas pelo campo estruturado `FINALIDADE_PRODUTO=ALIMENTACAO_HUMANA` + NCM `10063021` + `NF-e 55` + vigência 2026. Não decorre apenas da crítica técnica. |
| `TC-B01` | Brócolis congelado `07108000` + `200014` | `ACEITA` | `VALIDADO` | **`PENDENTE`** *(rebaixado)* | A exclusão de cogumelos/trufas do Anexo XV item 2 estava apenas em **texto livre** (`DESCRICAO_PRODUTO`/`CARACTERISTICAS_COMPLEMENTARES`), que não pode ser interpretado automaticamente como prova jurídica. |
| `TC-B02` | Cogumelos congelados `07108000` + `200034` | `ACEITA` | `VALIDADO` | **`PENDENTE`** *(rebaixado)* | Embora a crítica técnica aceite `200034` pela linha `(1,1,1)` (`ncma_id=378`), tanto a natureza de cogumelo quanto a condição *"sem adição de açúcar ou de outros edulcorantes"* (Anexo VII item 14) constavam apenas em **texto livre**. |
| `TC-G02` | Redução de 60% em `07108000` (`200034`) | `ACEITA` | `VALIDADO` | **`PENDENTE`** *(rebaixado por coerência com `TC-B02`)* | O cálculo demonstrativo da redução de 60% (`0,36%`/`0,04%`) permanece verificado, mas o enquadramento do produto `07108000` depende de texto livre → `PENDENTE`. |
| `TC-F01` | Primeiro dia de vigência (`2026-01-01`) em `10063021` | `ACEITA` | `VALIDADO` | **`VALIDADO`** *(mantido)* | Cenário estruturado idêntico ao `TC-A01` na fronteira inicial inclusiva (`2026-01-01`). |
| `TC-F06` | Integridade temporal sem sobreposição (`1.7.3`) | `ACEITA` | `VALIDADO` | **`VALIDADO`** *(mantido)* | Cenário estruturado `TC-A01` com `0` sobreposições comprovadas em `percentual_reducao` e `aliquota_referencia`. |
| `TC-G01` | Alíquota de referência teste 2026 | `ACEITA` | `VALIDADO` | **`VALIDADO`** *(mantido)* | Cenário estruturado `TC-A01` com bloco obrigatório `contexto_transicao_2026`. |
| `TC-H01` | `NF-e 55` informada em `10063021` | `ACEITA` | `VALIDADO` | **`VALIDADO`** *(mantido)* | Cenário estruturado `TC-A01` com compatibilidade `tpdf_id=2` verificada. |
| `TC-I01` | Transição ano de teste `2026-06-01` | `ACEITA` | `VALIDADO` | **`VALIDADO`** *(mantido)* | Cenário estruturado `TC-A01` com distinção expressa entre alíquota de teste e valor efetivamente devido. |

---

## 2. Ajuste do Modelo de Entrada Excel (`PRODUTOS`)

Incorporado em `modelo_entrada_excel` no JSON e no documento `12`:
- **`FINALIDADE_PRODUTO`:** opcional (enumeração fechada); necessária para desempatar anexos condicionados à destinação.
- **`DESTINACAO_ANIMAL`:** opcional e **condicional** a `FINALIDADE_PRODUTO == 'ALIMENTACAO_ANIMAL'`; nunca exigida quando a regra não depende de destinação animal.
- **`CARACTERISTICAS_COMPLEMENTARES`:** opcional, **texto livre auxiliar** (`interpretacao_automatica_como_prova_juridica = false`). O futuro motor **não** pode interpretar automaticamente texto livre como comprovação jurídica de característica legal.

---

## 3. Cobertura Granular da Base por Informação Tributária (2027 e posteriores)

Todos os 39 casos agora carregam o bloco estruturado `cobertura_base_por_informacao`, diferenciando explicitamente **5 dimensões**:
1. `classificacao` (ex.: em 2027, classificações de IBS/CBS com `fim_vigencia IS NULL` existem na base `1.7.3` — não se classifica todo o ano de 2027 como genericamente ausente);
2. `aliquota` (ausente para CBS/IBS em 2027+ e `NULL_INDISPONIVEL` para os 37 registros de IS);
3. `vigencia` (aberta para classificações, encerrada em `2026-12-31` para `aliquota_referencia`, e desatualizada frente ao Art. 19 da MP 1.399/2026 para IS);
4. `atualizacao_normativa` (`ATUALIZADA_PARA_PERIODO_TESTE_2026` vs. `DESATUALIZADA_EM_RELACAO_A_MP_1399_2026_E_PARAMETROS_2027`);
5. `tributos` (`CBS`, `IBSUF`, `IBSMun`, `IS` individualizados) + lista `lacunas_cobertura_base`.

---

## 4. Revisão Normativa — MP nº 1.399/2026 e Transição 2026

### 4.1 MP nº 1.399/2026 (consulta em `2026-12-03`)
- **Publicação:** **04/11/2026** (edição extra do Diário Oficial da União — Planalto / gov.br).
- **Art. 19 (texto oficial):** *"Art. 19. Esta Medida Provisória entra em vigor na data de sua publicação, produzindo efeitos a partir de 2 de fevereiro de 2027 e permanecerá em vigor até o início da produção de efeitos da lei prevista no art. 15."*
- **Situação legislativa em `2026-12-03` (Congresso Nacional / Senado Federal):** em tramitação; **Comissão Mista** instalada em **02/12/2026** (Presidente: Senadora Eliziane Gama; Relator: Deputado Federal Reginaldo Lopes); prazo inicial de 60 dias com encerramento previsto em **12/02/2027**, prorrogável por igual período.
- **Governança obrigatória:** acompanhar emendas/alterações na Comissão Mista, conversão em lei ou eventual perda de eficácia.
- **Impacto em `TC-I02` a `TC-I05`:** a release `1.7.3` não é suficiente para determinar isoladamente a situação tributária do IS em todos os cenários de 2027, e **não se presume ausência de incidência nem alíquota zero antes de `02/02/2027`** (`presume_ausencia_incidencia_ou_aliquota_zero_antes_mp = false`).

### 4.2 Transição de 2026 (LC nº 214/2025)
Todos os **30 casos datados em 2026** passaram a carregar `contexto_transicao_2026` confirmando:
- `ano_de_teste = true`
- `aliquota_teste_diferente_de_valor_devido = true`
- `condicionado_cumprimento_obrigacoes_acessorias = true`
- `presume_recolhimento_ou_dispensa_automatica = false`
