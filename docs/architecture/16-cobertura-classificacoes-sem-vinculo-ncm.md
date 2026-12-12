# Cobertura de Classificações sem Vínculo Específico em `NCM_APLICAVEL` (Etapa 5C.1.1)

**Projeto:** RTC Control Tower  
**Etapa:** 5C.1.1 — Complementação da Cobertura de Classificações sem Vínculo Específico em `NCM_APLICAVEL`  
**Base oficial analisada:** Release `1.7.3` (commit `354241487cc78173aa4836084b4a29c4da29d353`, `V0074`, SQLite SHA-256 `2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52`)  
**Evidência específica das 156 classificações e casos 5C.1.1:** [engine_5c11_no_ncm_link.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c11_no_ncm_link.json)

---

## 1. Inventário Comprovado das 156 Classificações sem Vínculo em `NCM_APLICAVEL`

Das **202** classificações tributárias existentes na release `1.7.3`, **46** possuem vínculos em `NCM_APLICAVEL` e **156** não possuem. A consulta somente leitura em `rtc_reference` comprovou que essas 156 classificações **não** são aplicáveis indistintamente a qualquer produto:

| Dimensão analisada (release `1.7.3`) | Quantidade | Observação técnica |
|---|---:|---|
| Total sem registro em `NCM_APLICAVEL` | `156` | `100%` pertencem ao grupo `CBS, IBSMun, IBSUF`. |
| Vigentes em `2026-06-01` | `153` | `3` classificações (`cltr_id = 64, 65, 66`) tiveram vigência apenas em `2026-01-01`. |
| Exclusivas de serviços (`cltr_nomenclatura = 'NBS'`) vigentes em 2026 | `24` | Excluídas da coleção informativa de mercadorias por padrão (`exclude_nbs_only=True`). |
| Não exclusivas de `NBS` vigentes em `2026-06-01` | **`129`** | `71` com `NCM`, `56` com `NBS ou NCM`, `2` com `Não possui`. |
| Com `cltr_anexo` preenchido (mesmo sem `NCM_APLICAVEL`) | `37` | Remetem a anexos da LC 214/2025 por critérios de operação, serviço ou bem específico. |
| Com `cltr_tmes_id` preenchido (FK `tomador_especifico`) | `0` | As condições subjetivas de tomador (ex.: produtor rural/TAC em `200002`) constam no texto da descrição e fundamentação legal. |
| Com `TRTR_ID = 43` (*Alíquota fixa fictícia*) | `1` | `cltr_id = 67` (`221001`) — sinalizada explicitamente como simulação em `limitacoes_aplicacao`. |

No código Java oficial (`NcmAplicavelService.criticar()`), quando `!repository.tem(cltr_id, data)`, a calculadora apenas omite a crítica de NCM — o que **nunca** significa que qualquer mercadoria possa receber automaticamente aquela classificação (por exemplo, `200002` exige bem de capital adquirido por produtor rural não contribuinte ou TAC, Art. 110; `400001` restringe-se a transporte coletivo em `BP-e`/`NFS-e`).

---

## 2. Separação Estrutural no Resultado do Motor

O resultado de `DeterministicTaxEngine.analyze_product()` (`EngineAnalysisResult.to_dict()`) passou a expor **duas coleções disjuntas**:

1. **`CANDIDATOS_COM_RESTRICAO_NCM`** (`classificacoes_candidatas`): exclusivamente as classificações localizadas por prefixo na tabela `NCM_APLICAVEL`, com avaliação `A/E/S`, anexos e exceções.
2. **`CLASSIFICACOES_SEM_VINCULO_NCM_APLICAVEL`** (`classificacoes_sem_vinculo_ncm_aplicavel`): coleção **estritamente informativa** (as `129` classificações vigentes não exclusivas de `NBS` em `2026-06-01`), preservando para cada item:
   - `cltr_id`, `cltr_cd`, `tributos`, `descricao`, `fundamentacao_legal`, `inicio_vigencia`, `fim_vigencia`, `outras_condicoes_identificadas` e `limitacoes_aplicacao`.
   - Nenhuma classificação dessa coleção é atribuída automaticamente ao produto (inclusive `000001`).

Quando `CANDIDATOS_COM_RESTRICAO_NCM` estiver vazia (ex.: NCM `01012100`), o motor **não** utiliza a expressão *"nenhuma classificação aplicável"*: informa explicitamente que não há correspondência específica em `NCM_APLICAVEL` e aponta a coleção informativa `CLASSIFICACOES_SEM_VINCULO_NCM_APLICAVEL` junto às pendências.

---

## 3. Casos Complementares da Etapa 5C.1.1 (sem alterar o catálogo original de 39 casos)

O catálogo [test_cases_5b.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/test_cases_5b.json) permaneceu **100% intacto** (39 casos preservados). Foram validados os seguintes cenários complementares próprios da 5C.1.1:

- **`5C11-01` (NCM `01012100` — sem vínculo em `NCM_APLICAVEL`):** `CANDIDATOS_COM_RESTRICAO_NCM = []`, `CLASSIFICACOES_SEM_VINCULO_NCM_APLICAVEL` com `129` itens (incluindo `000001`, `200002` com Art. 110 e `221001` sinalizado com `TRTR_ID=43`), estado `PENDENTE`, sem atribuição automática de `000001` e sem usar *"nenhuma classificação aplicável"*.
- **`5C11-02` (NCM `85171300` — duas correspondências específicas):** `CANDIDATOS_COM_RESTRICAO_NCM` com `{19, 42}` (`200008` e `200031`), `CLASSIFICACOES_SEM_VINCULO_NCM_APLICAVEL` com `129` itens, interseção vazia entre as duas coleções (`isdisjoint = True`), estado `PENDENTE`.
- **Revisão de `TC-E01`, `TC-E02` e `TC-E03`:** confirmados tanto a ausência de atribuição automática de `000001` (`TC-E01` / `5C11-01`), a preservação das condições subjetivas de `200002` (`TC-E02`), quanto a rejeição objetiva `DIVERGENTE` de `200034` em `10063021` (`TC-E03`).

---

## 4. Auditoria Transparente das Execuções com Código de Saída `1` na Etapa 5C.1

Em atendimento à Seção 5, registram-se todas as execuções da Etapa 5C.1 que retornaram código `1`, sua causa exata e o tratamento dado:

| # | Comando executado na Etapa 5C.1 | Código | Causa real | Tratamento aplicado |
|---:|---|---:|---|---|
| 1 | `pytest tests/unit/test_engine_components.py tests/integration/test_deterministic_engine_5c1.py -v` (1ª execução) | `1` | **2 falhas genuínas reveladas pela base real `1.7.3`:** (a) em `test_group_d` (`2026-06-01`), `cltr_id = 139` (`000001` de IS) tem `cltr_inicio_vigencia = 2027-01-01`, logo o filtro de vigência do motor excluiu `139` corretamente em 2026; (b) em `test_group_e`, o NCM `85171300` possui 2 vínculos reais em `ncm_aplicavel`, diferindo da suposição inicial de `TC-E01`. | **Comportamento esperado do motor confirmado.** O teste `test_group_d` passou a validar `2026-06-01` (apenas IBS/CBS) e `2027-06-01` (ambos `IBS/CBS` e `IS` vigentes); em `test_group_e` adicionou-se o NCM real `01012100` (sem vínculo) e documentou-se a divergência empírica de `85171300` sem alterar o catálogo 5B. |
| 2 | Consulta ad-hoc via `python -c "..."` no Windows PowerShell 5.1 | `1` | Erro de sintaxe do parser do PowerShell 5.1 com aspas duplas escapadas dentro de `python -c` (`ParserError: MissingArgument`). | **Ajuste de execução:** consulta movida para script Python dedicado (`scratch/run_engine_5c1_evidence.py`), conforme boas práticas do ambiente PowerShell 5.1. |
| 3 | `pytest -v` (2ª execução completa — 50 passed, 1 failed) | `1` | Em `test_group_e`, o teste esperou `{18, 19}` para `85171300`, mas a base oficial `1.7.3` retornou `{19, 42}` (`200008` e `200031`, ambos do Anexo V). | **Ajuste de assertiva no teste e na documentação** para refletir exatamente os IDs reais `{19, 42}` presentes na base oficial `1.7.3` (nenhuma falha foi ocultada nem mascarada). |
