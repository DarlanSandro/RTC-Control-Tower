# Condições Legais por Escopo, Separação 200038 × 515001 e Art. 7º-A (Etapa 5C.2.1)

**Projeto:** RTC Control Tower  
**Etapa:** 5C.2.1 / Refinamento 5C.2.2 — Auditoria das Condições Legais por Escopo e Separação entre Redução de Alíquota e Diferimento  
**Base oficial auditada:** Release `1.7.3` (commit `354241487cc78173aa4836084b4a29c4da29d353`, `V0074`)  
**Refinamento de ramos A/B/C/D e destinação direta (5C.2.2):** [19-ramos-alternativos-diferimento-e-destinacao.md](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/architecture/19-ramos-alternativos-diferimento-e-destinacao.md)  
**Evidências específicas:** [engine_5c21.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c21.json) e [engine_5c22.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c22.json)

---

## 1. Mapeamento Confirmado na Base Oficial `1.7.3`: `CLTR_ID = 49` (`200038`) × `CLTR_ID = 98` (`515001`)

| Atributo na base `1.7.3` | `CLTR_ID = 49` (`200038`) | `CLTR_ID = 98` (`515001`) |
|---|---|---|
| **CST (`situacao_tributaria`)** | `200` (`sitr_id = 4` — *Alíquota reduzida*) | `515` (`sitr_id = 11` — *Diferimento com redução de alíquota*) |
| **Tratamento (`tratamento_tributario`)** | `trtr_id = 13` — *Alíquota reduzida em 60%* | `trtr_id = 21` — *Diferimento com redução de alíquota* |
| **Tributos e `percentual_reducao`** | `CBS`, `IBSUF`, `IBSMun` — `60.0000%` | `CBS`, `IBSUF`, `IBSMun` — `60.0000%` |
| **Fundamentação (`fundamentacao_legal`)** | `fdlg_id = 49` — **Art. 138** (caput e § 1º) | `fdlg_id = 98` — **Art. 138, § 2º** (§§ 2º e seguintes) |
| **DF-e aceitos (`tipo_dfe_classificacao`)** | `NF-e (55)`, `NFC-e (65)`, `NFS-e (91)`, `Duimp (96)` | `NF-e (55)`, `NFS-e (91)`, `Duimp (96)` (**não aceita `NFC-e 65`**) |
| **Anexos vinculados a `10063021`** | Anexo IX, item 10 (`anxo_id=270`) e **item 19 (`anxo_id=279` — *"exceto de animais domésticos"*)** | Mesmos itens do Anexo IX (`270` e `279`) |

---

## 2. Escopo das Condições (`ESCOPO_CONDICAO`)

Toda `ConditionEvaluation` agora carrega explicitamente `escopo_condicao` (`ESCOPO_CONDICAO`):

| Escopo | O que avalia | Exemplos no avaliador |
|---|---|---|
| **`PRODUTO`** | Atributos inerentes ao item | Crítica `A/E/S`, `FINALIDADE_PRODUTO`, `DESTINACAO_ANIMAL`, características físicas/composição. |
| **`REGULATORIO`** | Exigências normativas e registros em órgãos reguladores | Registro no **MAPA** (Art. 138, § 1º, quando exigido), vigência da release, bloqueio de `TRTR_ID = 43`. |
| **`DOCUMENTAL`** | Compatibilidade do documento fiscal | `TIPO_DFE` × `tipo_dfe_classificacao` (`NF-e 55`, `NFC-e 65`, etc.). |
| **`FORNECEDOR`** | Regime tributário do remetente | Fornecedor sujeito ao regime regular do IBS/CBS (Art. 138, § 2º, I) ou importação (§ 2º, II). |
| **`ADQUIRENTE`** | Perfil jurídico do destinatário | Adquirente no regime regular ou produtor rural não contribuinte elegível ao art. 168 (Art. 138, § 2º, 'a'/'b'); órgão público (`200011`); produtor rural/TAC (`200002`). |
| **`OPERACAO`** | Condições da transação comercial | Uso dos insumos na produção de bens, parcela efetivamente utilizada, ausência de encerramento do diferimento (Art. 138, §§ 2º+); exclusão de regimes em `000001`. |

**Separação prática entre `200038` e `515001` (atualizada na Etapa 5C.2.3):**
- **`200038` (Art. 138, caput e § 1º):** avalia apenas `PRODUTO`, `DOCUMENTAL` e `REGULATORIO` (`CONDICAO_REGISTRO_MAPA_REDUCAO_60`). **Nunca exige dados de `FORNECEDOR`, `ADQUIRENTE` ou `OPERACAO` do § 2º.**
- **`515001` (Art. 138, §§ 2º e seguintes):** avalia `PRODUTO`, `DOCUMENTAL`, `REGULATORIO` (`CONDICAO_REGULATORIA_DIFERIMENTO` — **sem transportar automaticamente o bloqueio do § 1º**) **e** os 4 ramos alternativos (`FORNECEDOR`, `ADQUIRENTE`, `OPERACAO`), expondo separadamente o ciclo de vida do diferimento (`ELEGIBILIDADE_DIFERIMENTO`, `MANUTENCAO_DIFERIMENTO`, `EVENTO_ENCERRAMENTO_DIFERIMENTO`, `STATUS_DIFERIMENTO`). Em análise puramente cadastral, permanece `PENDENTE` com `STATUS_DIFERIMENTO = NAO_AVALIADO` (jamais `ATIVO`, `ENCERRADO` ou `DIVERGENTE`). Evidência: [engine_5c23.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c23.json).

---

## 3. Regra de Precedência — Art. 7º-A da LC nº 214/2025 (incluído pela LC nº 227/2026)

Conforme o **Art. 7º-A** da LC nº 214/2025 (incluído pela **Lei Complementar nº 227, de 13 de janeiro de 2026**, consultado em `planalto.gov.br`), quando mais de um instituto puder alcançar a mesma operação, prevalece a ordem:

1. **Redução a zero de alíquota**;
2. **Suspensão com conversão em alíquota zero**;
3. **Isenção**;
4. **Diferimento** *(ex.: `515001`)*;
5. **Outras reduções de alíquota** *(ex.: `200038` — 60%)*.

**Parágrafo único (não cumulatividade):** reduções de alíquota não se acumulam, salvo previsão expressa; inexistindo previsão expressa, prevalece a **maior redução**.

*(Nesta etapa a precedência do Art. 7º-A é documentada para governança do futuro estágio operacional, sem implementar seleção automática baseada apenas na ordem.)*

---

## 4. Separação entre `RESULTADO_CLASSIFICACAO` e `RESULTADO_CONSOLIDADO_PRODUTO`

- **`RESULTADO_CLASSIFICACAO`:** veredito individual de cada candidato em `avaliacoes_condicoes_por_classificacao`.
- **`RESULTADO_CONSOLIDADO_PRODUTO`:** veredito global do produto. **Nunca retorna `DIVERGENTE` global apenas porque um ou mais benefícios específicos foram rejeitados.** Quando todos os benefícios em `NCM_APLICAVEL` forem `DIVERGENTE` (ex.: `TC-A02` arroz pet), o produto consolidado permanece **`PENDENTE`**, sem utilizar `000001` como fallback automático.

---

## 5. Auditoria da 1ª Execução com Código `1` na Etapa 5C.2

Durante a Etapa 5C.2, a primeira execução do script/pytest falhou com código `1` por um erro puramente estrutural de Python (`TypeError: non-default argument 'estrutura_aliquotas' follows default argument 'avaliacoes_por_codigo_informado'`) na dataclass `EngineAnalysisResult` em `engine_result.py`, causado pela inserção dos novos campos opcionais antes de campos sem valor padrão. Os dois campos foram movidos para o final da dataclass e todas as execuções subsequentes passaram integralmente (`60 passed`).
