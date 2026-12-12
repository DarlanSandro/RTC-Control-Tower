# Reconciliação Canônica da Base Oficial (SQLite 1.7.3 × PostgreSQL Local) — Etapa 4.1

**Projeto:** RTC Control Tower  
**Data da execução:** 03/12/2026  
**Veredito técnico:** **APROVADO** *(correspondência integral de todos os 25.062 registros e 100% dos campos nas 22 tabelas)*  
**Evidência estruturada:** [docs/test_evidence/canonical_reconciliation_1_7_3.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/canonical_reconciliation_1_7_3.json)  
**Módulo implementador (somente leitura):** [data_engineering/validation/canonical_reconciler.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/data_engineering/validation/canonical_reconciler.py)

> **Restrições respeitadas:** Verificação executada estritamente em modo somente leitura (`?mode=ro` no SQLite e `conn.read_only = True` no PostgreSQL local `127.0.0.1:54322`). Nenhuma alteração foi feita no SQLite oficial, nas releases existentes ou em outros schemas; nenhum acesso ao Supabase remoto e nenhum `git add`/`commit`/`push`.

---

## 1. Fontes comparadas e resolução dinâmica da release

| Item | Valor verificado |
|---|---|
| **SQLite oficial** | `C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\calculadora-rtc-regime-regular\calculadora\db\calculadora-pro.db` |
| **PostgreSQL local** | `127.0.0.1:54322` (`schema = rtc_reference`, `read_only = True`) |
| **Versão / Commit oficial** | `1.7.3` / `354241487cc78173aa4836084b4a29c4da29d353` |
| **SHA-256 SQLite oficial** | `2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52` |
| **Release resolvida dinamicamente** | `release_id = 9` *(obtido por consulta de metadados, nunca fixo no código)* |
| **Releases ativas no PostgreSQL local** | **`1`** de `13` (`is_active = TRUE` exclusivo da release oficial `1.7.3`) |

---

## 2. Metodologia de serialização canônica

Para cada uma das **22 tabelas** carregadas em `rtc_reference`:
1. Os registros do SQLite são lidos em modo `?mode=ro` e transformados exatamente pelo contrato oficial do ETL (`transform_dataset`).
2. Os registros do PostgreSQL são lidos em modo `read_only = True` para o `release_id` resolvido dinamicamente, ordenados pela respectiva chave primária (`ORDER BY <pk>`).
3. As colunas comuns (excluindo `release_id`) são verificadas em conjunto exato e ordenadas pela posição ordinal do schema PostgreSQL.
4. Cada valor é convertido em envelope tipado determinístico (`canonicalize_value`):
   - `None` → `{"t":"null"}` (distinto de `""`, `0` e `False`);
   - `bool` → `{"t":"bool","v":true|false}` (separado de `int`);
   - `int` → `{"t":"int","v":<inteiro exato>}`;
   - `Decimal` → `{"t":"dec","v":"<numérico normalizado sem zeros artificiais à direita e sem notação científica>"}` (zero arredondamento);
   - `date` → `{"t":"date","v":"YYYY-MM-DD"}`;
   - `datetime` → `{"t":"ts","v":"<ISO-8601 UTC>"}`;
   - `str` → `{"t":"str","v":"<texto integral preservando acentos, espaços e quebras de linha>"}`.
5. Calcula-se o **SHA-256 por registro** (JSON determinístico com `ensure_ascii=False`, `sort_keys=True`) e o **SHA-256 agregado da tabela** (hash da lista ordenada de `[pk, record_sha256]`).

---

## 3. Resultado da comparação integral das 22 tabelas

*(Hashes exibidos pelos 12 primeiros hexadecimais; os hashes SHA-256 completos de 64 caracteres constam em [canonical_reconciliation_1_7_3.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/canonical_reconciliation_1_7_3.json).)*

| Tabela | SQLite | PostgreSQL | Corresp. | Ausentes PG | Adicionais PG | Campos Div. | SHA-256 SQLite (12c) | SHA-256 PG (12c) | Resultado |
|---|---:|---:|---:|---:|---:|---:|---|---|---|
| `tributo` | 4 | 4 | 4 | 0 | 0 | 0 | `D57A06812D5F` | `D57A06812D5F` | **MATCH** |
| `situacao_tributaria` | 25 | 25 | 25 | 0 | 0 | 0 | `90A1B339B14A` | `90A1B339B14A` | **MATCH** |
| `tomador_especifico` | 6 | 6 | 6 | 0 | 0 | 0 | `B05DD728AF72` | `B05DD728AF72` | **MATCH** |
| `anexo` | 821 | 821 | 821 | 0 | 0 | 0 | `109D27911EDD` | `109D27911EDD` | **MATCH** |
| `ncm` | 15.162 | 15.162 | 15.162 | 0 | 0 | 0 | `C88318D78E0E` | `C88318D78E0E` | **MATCH** |
| `fundamentacao_legal` | 202 | 202 | 202 | 0 | 0 | 0 | `7257C24902F6` | `7257C24902F6` | **MATCH** |
| `tratamento_tributario` | 43 | 43 | 43 | 0 | 0 | 0 | `A5CC98F0F394` | `A5CC98F0F394` | **MATCH** |
| `grupo_dfe` | 5 | 5 | 5 | 0 | 0 | 0 | `C3F1CB8A096D` | `C3F1CB8A096D` | **MATCH** |
| `uf` | 28 | 28 | 28 | 0 | 0 | 0 | `7BA898F023A5` | `7BA898F023A5` | **MATCH** |
| `versao_base_dado` | 74 | 74 | 74 | 0 | 0 | 0 | `EDE4B491EE6A` | `EDE4B491EE6A` | **MATCH** |
| `tributo_situacao_tributaria` | 61 | 61 | 61 | 0 | 0 | 0 | `101AFD4F15EF` | `101AFD4F15EF` | **MATCH** |
| `classificacao_tributaria` | 202 | 202 | 202 | 0 | 0 | 0 | `B48B03AF0EB5` | `B48B03AF0EB5` | **MATCH** |
| `tipo_dfe` | 18 | 18 | 18 | 0 | 0 | 0 | `FCD68232EFFA` | `FCD68232EFFA` | **MATCH** |
| `aliquota_referencia` | 3 | 3 | 3 | 0 | 0 | 0 | `4AA2DAF62F06` | `4AA2DAF62F06` | **MATCH** |
| `municipio` | 5.573 | 5.573 | 5.573 | 0 | 0 | 0 | `C739D4A89CEA` | `C739D4A89CEA` | **MATCH** |
| `ncm_aplicavel` | 1.372 | 1.372 | 1.372 | 0 | 0 | 0 | `FE00ADD8CB1C` | `FE00ADD8CB1C` | **MATCH** |
| `fundamentacao_classificacao` | 202 | 202 | 202 | 0 | 0 | 0 | `DB5448876A24` | `DB5448876A24` | **MATCH** |
| `tratamento_classificacao` | 202 | 202 | 202 | 0 | 0 | 0 | `ED79D40D6B4B` | `ED79D40D6B4B` | **MATCH** |
| `percentual_reducao` | 519 | 519 | 519 | 0 | 0 | 0 | `8E408FF6A968` | `8E408FF6A968` | **MATCH** |
| `tipo_dfe_classificacao` | 419 | 419 | 419 | 0 | 0 | 0 | `0EFB838FE1A9` | `0EFB838FE1A9` | **MATCH** |
| `aliquota_ad_valorem` | 46 | 46 | 46 | 0 | 0 | 0 | `8840DB89FEB5` | `8840DB89FEB5` | **MATCH** |
| `excecao_ncm_aplicavel` | 75 | 75 | 75 | 0 | 0 | 0 | `69BDC88E954B` | `69BDC88E954B` | **MATCH** |
| **TOTAL (22 tabelas)** | **25.062** | **25.062** | **25.062** | **0** | **0** | **0** | **22/22 idênticos** | **22/22 idênticos** | **APROVADO** |

**Divergências encontradas:** **`0`** (nenhum registro ausente, nenhum registro adicional e nenhum campo divergente).

---

## 4. Auditoria da identificação da release no código e no banco

1. **Varredura integral do código Python (`app/`, `src/`, `data_engineering/`, `tests/`):**
   - **Zero** ocorrências de `release_id = 9` fixo.
   - **Zero** ocorrências de `MAX(release_id)`.
2. **Situação no PostgreSQL local (`rtc_reference.reference_releases`):**
   - Total de registros: `13` (`1` release oficial ativa + `12` releases sintéticas de teste com `status = 'staged'` e `is_active = FALSE`).
   - O maior `release_id` existente no banco é **`14`** (sintética de teste `1.7.3-perf`), enquanto a única release ativa (`is_active = TRUE`) é a oficial (`release_id = 9`), reforçando na prática que `MAX(release_id)` seria incorreto.
   - O índice único parcial `uq_reference_releases_single_active ON rtc_reference.reference_releases (is_active) WHERE is_active = TRUE` impede no próprio PostgreSQL a existência de mais de uma release ativa simultaneamente.
3. **Estratégia oficial de seleção da release (documentada para a Etapa 5+):**
   - Para consultas operacionais correntes: selecionar exatamente o registro onde `is_active = TRUE AND status = 'active' AND source_repo = 'https://github.com/ReceitaFederal/calculadora-rtc-regime-regular'`.
   - Para auditoria/reprodução histórica de uma análise já concluída: usar o `reference_release_id` gravado na análise ou resolver por `(source_repo, source_tag, source_commit_sha, sqlite_sha256)`.

---

## 5. Testes automatizados e conclusão técnica

- **Suíte criada:** [tests/integration/test_canonical_reconciliation.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/tests/integration/test_canonical_reconciliation.py) (`3` novos testes: serialização canônica de tipos/`NULL`/`Decimal`/strings, bloqueio de DSN remoto e reconciliação integral das 22 tabelas).
- **Execução completa (`pytest -v`):** **`37 passed in 8.51s`** (`0` falhas, `0` skips).
- **Conclusão final:** **APROVADO** — correspondência canônica integral de 100% dos `25.062` registros e de todos os campos nas `22` tabelas oficiais entre o SQLite `1.7.3` e o PostgreSQL local `rtc_reference`.
