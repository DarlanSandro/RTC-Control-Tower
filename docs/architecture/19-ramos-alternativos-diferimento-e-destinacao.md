# Ramos Alternativos do Diferimento e Destinação Direta (Etapa 5C.2.2)

**Projeto:** RTC Control Tower  
**Etapa:** 5C.2.2 — Refinamento das Condições de Destinação Direta e das Hipóteses Alternativas de Diferimento  
**Base oficial utilizada:** Release `1.7.3` (commit `354241487cc78173aa4836084b4a29c4da29d353`, `V0074`)  
**Evidência estruturada:** [engine_5c22.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c22.json)

---

## 1. Destinação Direta no Anexo IX, Item 19 (`TIPO_DESTINACAO_ANIMAL`)

O Anexo IX, item 19 (`anxo_id = 279`) da LC nº 214/2025 abrange sementes e cereais destinados **diretamente à fabricação de ração para animais** ou **diretamente à alimentação animal**, **exceto de animais domésticos**.

Como `DESTINACAO_ANIMAL = PRODUCAO_AGROPECUARIA` isoladamente não comprova destinação direta, foi introduzido o atributo condicional `TIPO_DESTINACAO_ANIMAL`:
- `ALIMENTACAO_DIRETA_ANIMAL` → `SATISFEITA`
- `FABRICACAO_RACAO_ANIMAL` → `SATISFEITA`
- `OUTRA_DESTINACAO` → `NAO_SATISFEITA` (`DIVERGENTE`)
- `NAO_INFORMADO` / ausente → `INFORMACAO_INSUFICIENTE` (`PENDENTE`; descrição comercial **nunca** é usada como prova automática)

---

## 2. Condição Regulatória do MAPA (Art. 138, § 1º — *"quando exigido"*)

O avaliador **não** exige registro no MAPA indiscriminadamente para todos os itens do Anexo IX:
- `registro_mapa_exigido is None` → `INFORMACAO_INSUFICIENTE` (*exige confirmar se a categoria do insumo exige registro no MAPA*).
- `registro_mapa_exigido is False` → `NAO_APLICAVEL`.
- `registro_mapa_exigido is True` e `registro_mapa_confirmado is None` → `INFORMACAO_INSUFICIENTE` (*ausência de comprovante não presume inexistência de registro*).
- `registro_mapa_exigido is True` e `registro_mapa_confirmado is False` → `NAO_SATISFEITA` (`DIVERGENTE`).
- `registro_mapa_exigido is True` e `registro_mapa_confirmado is True` → `SATISFEITA`.

---

## 3. Quatro Ramos Jurídicos Alternativos do Diferimento (`CLTR_ID = 98` / `515001`)

A avaliação do `515001` foi reestruturada em **4 ramos independentes (`LegalBranchEvaluation`)**, sem misturar os requisitos dos caminhos `a` (regime regular + **§ 5º**) com os caminhos `b` (produtor rural não contribuinte + **art. 168** + **§ 3º** + **§ 9º**):

| Ramo | Dispositivo legal | Condições exclusivas do ramo | Encerramento aplicável |
|---|---|---|---|
| **`RAMO_A_I_A`** | Art. 138, § 2º, I, `a` e § 5º | Fornecimento interno + fornecedor regime regular + adquirente regime regular | **§ 5º** (operação subsequente não diferida/isenta/zero — ressalvado § 8º — ou **operação sem emissão de documento fiscal**, § 5º, II) |
| **`RAMO_B_I_B`** | Art. 138, § 2º, I, `b`, § 3º e § 9º | Fornecimento interno + fornecedor regime regular + produtor rural não contribuinte + uso na produção de bem + venda a adquirentes com crédito presumido do **art. 168** + **parcela efetivamente utilizada (§ 3º)** | **§ 9º, I** (redução dos créditos presumidos do art. 168; inciso II vetado) |
| **`RAMO_C_II_A`** | Art. 138, § 2º, II, `a` e § 5º | Importação (`Duimp`) por contribuinte sujeito ao regime regular | **§ 5º** (inclusive § 5º, II) |
| **`RAMO_D_II_B`** | Art. 138, § 2º, II, `b`, § 3º e § 9º | Importação (`Duimp`) por produtor rural não contribuinte + uso na produção de bem + crédito presumido **art. 168** + **parcela efetivamente utilizada (§ 3º)** | **§ 9º, I** (ajuste de créditos presumidos do art. 168) |

### Regra de agregação disjuntiva (`OR`) dos ramos
- **`VALIDADO`:** ao menos 1 ramo integralmente `VALIDADO` e nenhuma condição comum impeditiva (`PRODUTO`, `DOCUMENTAL`, `REGULATORIO`).
- **`DIVERGENTE`:** todos os 4 ramos `DIVERGENTE` ou condição comum `NAO_SATISFEITA`.
- **`PENDENTE`:** nenhum ramo `VALIDADO` e ao menos 1 ramo ainda `PENDENTE` (um ramo `DIVERGENTE` não rejeita automaticamente os demais; um ramo `PENDENTE` não invalida outro ramo `VALIDADO`).

---

## 4. Cobertura dos 10 Casos Obrigatórios da Etapa 5C.2.2

Todos os 10 casos foram implementados em [test_deferral_branches_5c22.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/tests/integration/test_deferral_branches_5c22.py) e evidenciados em [engine_5c22.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c22.json), com todos os cenários simulados explicitamente identificados (`cenario_simulado_para_teste = True`). O catálogo original de 39 casos (`test_cases_5b.json`) permanece intacto.

---

## 5. Refinamentos da Etapa 5C.2.3 — Condições Regulatórias e Ciclo de Vida do Diferimento

### 5.1 Separação do Requisito MAPA entre `200038` e `515001`
- **`CONDICAO_REGISTRO_MAPA_REDUCAO_60` (`CLTR_ID = 49` / `200038`):** expressamente vinculada ao **Art. 138, § 1º** (*"quando exigido"*) para a redução de 60% prevista no caput.
- **`CONDICAO_REGULATORIA_DIFERIMENTO` (`CLTR_ID = 98` / `515001`):** o motor **não transporta automaticamente** a exigência do § 1º como restrição impeditiva aos ramos do § 2º. Ausência de informação de MAPA não bloqueia `515001`, registrando-se a eventual extensão como **pendência de validação jurídica/regulamentar**.

### 5.2 Separação entre Elegibilidade e Eventos de Encerramento (Art. 138, §§ 5º a 9º)
Para `CLTR_ID = 98` (`515001`), o motor expõe `DeferralLifecycleEvaluation` com os 4 campos estruturados:
- **`ELEGIBILIDADE_DIFERIMENTO`:** avalia somente os requisitos positivos de entrada nos Ramos A, B, C ou D (`SATISFEITA`, `NAO_SATISFEITA`, `INFORMACAO_INSUFICIENTE`).
- **`MANUTENCAO_DIFERIMENTO`:** avalia a ausência de eventos de encerramento após atendida a elegibilidade (`SATISFEITA`, `NAO_SATISFEITA`, `INFORMACAO_INSUFICIENTE`, `NAO_APLICAVEL`).
- **`EVENTO_ENCERRAMENTO_DIFERIMENTO`:** identifica o evento ocorrido quando há encerramento:
  - `ART_138_PAR_5_INC_I_OPERACAO_POSTERIOR_NAO_DIFERIDA` (Ramos A e C — § 5º, I);
  - `ART_138_PAR_5_INC_II_OPERACAO_SEM_DOCUMENTO_FISCAL` (Ramos A e C — § 5º, II);
  - `ART_138_PAR_9_INC_I_REDUCAO_CREDITOS_PRESUMIDOS_ART_168` (Ramos B e D — § 9º, I).
- **`STATUS_DIFERIMENTO`:**
  - `NAO_AVALIADO`: análise cadastral sem contexto operacional suficiente (jamais afirma `ATIVO` ou `ENCERRADO` sem dados operacionais);
  - `ELEGIVEL`: elegibilidade atendida, sem confirmação sobre eventos de encerramento;
  - `ATIVO`: elegibilidade e manutenção confirmadas (sem evento de encerramento);
  - `ENCERRADO`: elegibilidade atendida, porém encerrado por evento do § 5º ou § 9º, I;
  - `NAO_APLICAVEL`: nenhum dos 4 ramos do § 2º foi atendido.
- **Veto ao Art. 138, § 9º, II:** registrado explicitamente em `nota_inciso_ii_par_9_vetado` (veto presidencial mantido pelo Congresso Nacional; nenhuma hipótese substitutiva fictícia foi criada).

### 5.3 Distinção Normativa Explícita
| Categoria | Conteúdo |
|---|---|
| **Confirmado no texto legal (LC nº 214/2025)** | Vínculo do registro MAPA ("quando exigido") à redução de 60% do caput (Art. 138, § 1º); 4 ramos do diferimento (Art. 138, § 2º, I/II, `a`/`b`); eventos de encerramento do § 5º, I e II (alíneas `a`); encerramento do § 9º, I (alíneas `b` / art. 168, § 3º) e manutenção do veto ao § 9º, II. |
| **Pendente de validação jurídica/regulamentar** | Eventual extensão interpretativa do requisito MAPA (§ 1º) às operações de diferimento (§ 2º); lista exaustiva infralegal de quais itens do Anexo IX exigem registro MAPA; detalhamento operacional do ajuste de créditos presumidos do art. 168, § 3º após o veto ao § 9º, II. |

**Testes e evidências da Etapa 5C.2.3:** [test_regulatory_and_lifecycle_5c23.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/tests/integration/test_regulatory_and_lifecycle_5c23.py) (9 cenários obrigatórios) e [engine_5c23.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c23.json).
