# Avaliador Determinístico das Condições Legais (Etapa 5C.2)

**Projeto:** RTC Control Tower  
**Etapa:** 5C.2 / Revisões 5C.2.1 e 5C.2.2 — Avaliador Determinístico das Condições Legais por Escopo e Ramos Alternativos *(sem cálculo financeiro de IBS/CBS/IS)*  
**Base oficial utilizada:** Release `1.7.3` | Commit `354241487cc78173aa4836084b4a29c4da29d353` | Flyway `V0074`  
**Módulo principal:** [condition_evaluator.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/src/rtc_control_tower/engine/condition_evaluator.py)  
**Complementos:** [18-condicoes-por-escopo-e-diferimento.md](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/architecture/18-condicoes-por-escopo-e-diferimento.md) e [19-ramos-alternativos-diferimento-e-destinacao.md](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/architecture/19-ramos-alternativos-diferimento-e-destinacao.md)  
**Evidências de execução:** [engine_5c2.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c2.json), [engine_5c21.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c21.json) e [engine_5c22.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c22.json)

---

## 1. Arquitetura do Avaliador

O avaliador opera **individualmente sobre cada classificação candidata** (`CandidateClassification` oriunda de `CANDIDATOS_COM_RESTRICAO_NCM` ou de `classificacoes_por_codigo_informado`). As **129 classificações informativas** de `CLASSIFICACOES_SEM_VINCULO_NCM_APLICAVEL` permanecem estritamente fora do avaliador automático, garantindo que nunca sejam tratadas como candidatos automáticos do produto.

### Estruturas implementadas (`condition_evaluator.py`)
- **`ConditionEvaluationState`:** `SATISFEITA`, `NAO_SATISFEITA`, `INFORMACAO_INSUFICIENTE`, `NAO_APLICAVEL`, `NAO_IMPLEMENTADA`.
- **`ConditionType`:** `REGISTRO_FICTICIO_SIMULACAO`, `VIGENCIA_COBERTURA_BASE`, `COMPATIBILIDADE_NCM_CRITICA_OFICIAL`, `COMPATIBILIDADE_DFE`, `FINALIDADE_PRODUTO`, `DESTINACAO_ANIMAL`, `CARACTERISTICA_FISICA_OU_COMPOSICAO`, `TOMADOR_ESPECIFICO`, `CONDICAO_OPERACIONAL_DIFERIMENTO`, `CONDICAO_OPERACIONAL_GERAL`, `CONDICAO_TEXTUAL_NAO_ESTRUTURADA`.
- **`ConditionEvaluation`:** registra `condition_id`, `descricao`, `cltr_id`, `tributos`, `tipo_condicao`, `informacao_necessaria`, `informacao_fornecida`, `origem_informacao`, `estado`, `justificativa`, `fundamentacao_legal`, `referencia_fonte` e `limitacao_conhecida`.
- **`ClassificationEligibility`:** consolida o resultado global independente da classificação (`VALIDADO`, `PENDENTE`, `DIVERGENTE`, `NAO_COBERTO_PELA_BASE`, `SIMULACAO`), mantendo `validacao_tecnica_receita` independente e preservando `categoria_relatorio` (`VALIDADO_COM_BASE_DECLARACAO` × `VALIDADO_COM_EVIDENCIA_DOCUMENTAL`).

---

## 2. Critérios de Decisão Global por Classificação

Uma condição atendida **nunca compensa** outra condição desconhecida ou não implementada. A agregação determinística (`_aggregate_result`) segue ordem estrita:

1. **`SIMULACAO`:** se `eh_simulacao_trtr_43 == True` (`TRTR_ID = 43` / `221001`).
2. **`NAO_COBERTO_PELA_BASE`:** se a data de referência estiver fora da cobertura tarifária da release `1.7.3` (`< 2026` ou `>= 2027`), preservando a separação `COBERTURA_RELEASE_OFICIAL` × `COBERTURA_NORMATIVA`.
3. **`DIVERGENTE`:** se houver ao menos uma condição obrigatória **`NAO_SATISFEITA`** (incompatibilidade objetiva demonstrada: crítica `A/E/S` rejeitada, DF-e incompatível em `tipo_dfe_classificacao`, finalidade incompatível com o Anexo I ou `DESTINACAO_ANIMAL = ANIMAIS_DOMESTICOS` frente ao Anexo IX item 19).
4. **`PENDENTE`:** se não houver incompatibilidade objetiva, mas existir ao menos uma condição **`INFORMACAO_INSUFICIENTE`** ou **`NAO_IMPLEMENTADA`** (ex.: texto livre em `07108000`, ausência de DF-e, ausência de qualificação de diferimento no Anexo IX, ausência de perfil do tomador).
5. **`VALIDADO`:** somente quando **todas** as condições necessárias forem `SATISFEITA`, com procedência preservada (`VALIDADO_COM_BASE_DECLARACAO` quando `STATUS_VERIFICACAO_FINALIDADE = NAO_VERIFICADA`, ou `VALIDADO_COM_EVIDENCIA_DOCUMENTAL` quando verificado documentalmente).

---

## 3. Cobertura dos Cenários Obrigatórios (Resultados Reais em `engine_5c2.json`)

| Cenário | Classificações avaliadas individualmente | Resultado por classificação |
|---|---|---|
| **`TC-A01`** (Arroz `10063021` humano + `NF-e 55`) | `14` (`200003`), `45` (`200034`), `49` (`200038`), `98` (`515001`) | `14`: **`VALIDADO`** (`VALIDADO_COM_BASE_DECLARACAO`); `45`, `49`, `98`: **`DIVERGENTE`**. |
| **`TC-A02`** (Arroz `10063021` pet + `NF-e 55`) | `14`, `45`, `49`, `98` | Todos os 4 benefícios: **`DIVERGENTE`** (Anexo I exige humano; Anexo IX item 19 exclui animais domésticos). `000001` **não** é atribuído automaticamente. |
| **`TC-A03`** (Arroz `10063021` produção agropecuária + `NF-e 55`) | `14`, `45`, `49`, `98` | `14`, `45`: **`DIVERGENTE`**; `49` (`200038`) e `98` (`515001`): **`PENDENTE`** (condição operacional de diferimento Art. 138 § 2º). |
| **`TC-A04`** (Arroz `10063021` finalidade desconhecida) | `14`, `45`, `49`, `98` | `45`: **`DIVERGENTE`** (`A/E/S`); `14`, `49`, `98`: **`PENDENTE`** (`INFORMACAO_INSUFICIENTE`). |
| **`TC-B01` a `TC-B04`** (Hortícolas `07108000` pós-`V0073`) | `25` (`200014`), `45` (`200034`), `49`, `98` | `25` e `45`: **`PENDENTE`** em todos os 4 cenários (texto livre registrado apenas para revisão humana; nunca aceito como comprovação jurídica). |
| **`TC-C01` a `TC-C04`** (`15131900`, `25010090`, `07011000`, `07020000`) | 4 a 5 candidatos por NCM | Cada candidato avaliado separadamente (nenhum `VALIDADO` automaticamente; `45` `DIVERGENTE` em `07011000` e `07020000`). |
| **`TC-E01`–`TC-E03` e `5C11-01`** | `200002` (`13`), `200034` (`45`), `01012100` (0 candidatos) | `200002`: **`PENDENTE`** (Art. 110); `200034` em `10063021`: **`DIVERGENTE`**; `01012100`: `0` avaliações automáticas e `129` informativas separadas. |

---

## 4. Limitações e Regras Ainda Não Implementadas

1. **Itens de Anexos sem estruturação individual:** além do Anexo I item 1 (arroz), Anexo IX item 19 (cereais ração/alimentação animal exceto pet), Anexo XV item 2 (`07108000`), Anexo VII item 14 (`07108000`), Anexo VI (`200011`/`200033`), `000001` e `200002`, demais itens textuais de anexos (como `200008`/`200031` em `85171300` ou sementes certificadas do Anexo IX item 10) são explicitamente marcados como **`NAO_IMPLEMENTADA`** → `PENDENTE`.
2. **Sem cálculo de tributos:** alíquotas efetivas e valores de IBS, CBS e IS permanecem fora do escopo desta etapa.
3. **Sem avaliação de texto livre por regex ou IA:** características físicas/composição em texto livre nunca produzem `SATISFEITA` automaticamente.
4. **Atualização 5C.2.3 (Condições regulatórias e ciclo de vida do diferimento):** o requisito MAPA do Art. 138, § 1º é avaliado como `CONDICAO_REGISTRO_MAPA_REDUCAO_60` em `200038` e não é transportado automaticamente como bloqueio para `515001` (`CONDICAO_REGULATORIA_DIFERIMENTO`). Para `515001`, a saída inclui `ELEGIBILIDADE_DIFERIMENTO`, `MANUTENCAO_DIFERIMENTO`, `EVENTO_ENCERRAMENTO_DIFERIMENTO` e `STATUS_DIFERIMENTO` (`NAO_AVALIADO`, `ELEGIVEL`, `ATIVO`, `ENCERRADO`, `NAO_APLICAVEL`). Detalhes em [19-ramos-alternativos-diferimento-e-destinacao.md](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/architecture/19-ramos-alternativos-diferimento-e-destinacao.md) e [engine_5c23.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c23.json).
