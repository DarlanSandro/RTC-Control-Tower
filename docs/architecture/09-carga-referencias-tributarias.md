# Carga Efetiva das Referências Tributárias Oficiais — Etapa 4

**Projeto:** RTC Control Tower  
**Data da execução:** 02/12/2026  
**Ambiente de destino:** PostgreSQL local do Supabase (`127.0.0.1:54322`, PostgreSQL `17.12`, schema `rtc_reference`)  
**Evidência JSON:** [docs/test_evidence/etl_reference_load_1_7_3.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/etl_reference_load_1_7_3.json)

> **Restrições respeitadas:** Nenhum acesso ao Supabase remoto; nenhum `supabase login`/`link`/`db push`; nenhum `db reset` ou `TRUNCATE`; nenhuma alteração no SQLite oficial nem nos scripts da Receita Federal; nenhum `git add`/`commit`/`push`.

---

## 1. Identificação da fonte e do ambiente

| Item | Valor verificado |
|---|---|
| **Fonte SQLite (somente leitura `?mode=ro`)** | `C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\calculadora-rtc-regime-regular\calculadora\db\calculadora-pro.db` |
| **Release / Commit oficial** | `1.7.3` / `354241487cc78173aa4836084b4a29c4da29d353` |
| **SHA-256 do SQLite** | `2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52` (`5.656.576` bytes) |
| **Última migração Flyway verificada** | `V0074` (`2026-11-26`), `PRAGMA integrity_check = ok`, `PRAGMA foreign_key_check = 0` |
| **Endpoints locais confirmados** | PostgreSQL `127.0.0.1:54322`, API `127.0.0.1:54321` (HTTP 200), Studio `127.0.0.1:54323` (HTTP 200) |
| **Migrations aplicadas no destino** | `20261202000100`, `20261202000200`, `20261202000300`, `20261202000400` |
| **Estado pré-carga preservado** | `8` releases sintéticas (`status = 'staged'`, `is_active = FALSE`) de testes da Etapa 3C preservadas sem remoção |
| **`release_id` da carga oficial `1.7.3`** | **`9`** (`status = 'active'`, `is_active = TRUE`) |

---

## 2. Arquitetura do carregador PostgreSQL (`postgres_loader.py`)

Implementado em [data_engineering/loading/postgres_loader.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/data_engineering/loading/postgres_loader.py):
1. **Guarda local obrigatória:** rejeita qualquer DSN cujo host não seja `127.0.0.1` ou `localhost` (por padrão `allow_remote=False`).
2. **Idempotência e proteção contra conflito:** verifica `sqlite_sha256` em `rtc_reference.reference_releases` (retorna `noop_idempotent` se já `active` e com contagens íntegras) e levanta `ReleaseConflictError` se houver mesmo `(source_repo, source_tag)` com SHA-256 distinto.
3. **Transação atômica (`with conn.transaction():`):** insere `reference_releases`, carrega as **22 tabelas em ordem topológica** com `psycopg.sql.SQL` + placeholders `%s` (zero concatenação de valores), reconcilia contagens dentro da transação, promove `is_active = TRUE` e grava `reference_sync_logs`.
4. **Rollback em falha:** em caso de erro no meio da carga, executa rollback total (zero registros parciais), preserva a release ativa anterior e registra `outcome = 'failed'` em `reference_sync_logs`.

---

## 3. Reconciliação das 22 tabelas (`release_id = 9`)

| # | Tabela (`rtc_reference.*`) | SQLite | PostgreSQL | Diferença | PKs Nulas | PKs Dup. | Violações FK | Status |
|---:|---|---:|---:|---:|---:|---:|---:|---|
| 1 | `tributo` | 4 | 4 | 0 | 0 | 0 | 0 | OK |
| 2 | `situacao_tributaria` | 25 | 25 | 0 | 0 | 0 | 0 | OK |
| 3 | `tomador_especifico` | 6 | 6 | 0 | 0 | 0 | 0 | OK |
| 4 | `anexo` | 821 | 821 | 0 | 0 | 0 | 0 | OK |
| 5 | `ncm` | 15.162 | 15.162 | 0 | 0 | 0 | 0 | OK |
| 6 | `fundamentacao_legal` | 202 | 202 | 0 | 0 | 0 | 0 | OK |
| 7 | `tratamento_tributario` | 43 | 43 | 0 | 0 | 0 | 0 | OK |
| 8 | `grupo_dfe` | 5 | 5 | 0 | 0 | 0 | 0 | OK |
| 9 | `uf` | 28 | 28 | 0 | 0 | 0 | 0 | OK |
| 10 | `versao_base_dado` | 74 | 74 | 0 | 0 | 0 | 0 | OK |
| 11 | `tributo_situacao_tributaria` | 61 | 61 | 0 | 0 | 0 | 0 | OK |
| 12 | `classificacao_tributaria` | 202 | 202 | 0 | 0 | 0 | 0 | OK |
| 13 | `tipo_dfe` | 18 | 18 | 0 | 0 | 0 | 0 | OK |
| 14 | `aliquota_referencia` | 3 | 3 | 0 | 0 | 0 | 0 | OK |
| 15 | `municipio` | 5.573 | 5.573 | 0 | 0 | 0 | 0 | OK |
| 16 | `ncm_aplicavel` | 1.372 | 1.372 | 0 | 0 | 0 | 0 | OK |
| 17 | `fundamentacao_classificacao` | 202 | 202 | 0 | 0 | 0 | 0 | OK |
| 18 | `tratamento_classificacao` | 202 | 202 | 0 | 0 | 0 | 0 | OK |
| 19 | `percentual_reducao` | 519 | 519 | 0 | 0 | 0 | 0 | OK |
| 20 | `tipo_dfe_classificacao` | 419 | 419 | 0 | 0 | 0 | 0 | OK |
| 21 | `aliquota_ad_valorem` | 46 | 46 | 0 | 0 | 0 | 0 | OK |
| 22 | `excecao_ncm_aplicavel` | 75 | 75 | 0 | 0 | 0 | 0 | OK |
| | **TOTAL** | **25.062** | **25.062** | **0** | **0** | **0** | **0** | **OK** |

---

## 4. Precisão, espaço medido no PostgreSQL e idempotência

- **Tempo de carga inicial (`25.062` registros):** `2.353,53 ms` (`~2,35 s`).
- **Segunda execução (idempotência):** `outcome = 'noop_idempotent'` em `123,85 ms`, mesmo `release_id = 9`, `inserted_rows = 0`.
- **Espaço real ocupado por `rtc_reference` no PostgreSQL 17:** **`4.866.048` bytes (`4,64 MiB` binário / `4,87 MB` decimal)** — sendo `2,89 MiB` de tabelas e `1,75 MiB` de índices (< `1%` da cota de `500 MB` do Supabase Free).
- **Precisão numérica (`NUMERIC(10,4)`):** `aadv_valor` preservou valores exatos `['0.0000', '0.1000', '0.3650', '0.9000', '3.2850']` sem erro de ponto flutuante.
- **Preservação de `NULL` (Imposto Seletivo `tbto_id = 1`):** `37/37` registros preservados com `aadv_valor IS NULL` *(estado efetivo da base oficial `1.7.3`, sem interpretar como ausência de incidência tributária)*.
- **Colisões de `cltr_cd` preservadas:** confirmados `15` códigos `cltr_cd` repetidos entre tributos distintos, validando o uso exclusivo de `(release_id, cltr_id)` como PK.

---

## 5. Consultas tributárias demonstrativas (prova de que NCM isolado não basta)

### 5.1 NCM `10063021` — Arroz polido ou brunido (`8` correspondências por prefixo `100630` e `10`)
- **`cClassTrib 200003` (CST `200`, prefixo `100630`, redução `100%` / Alíquota zero — Anexo I):** exige expressamente *"Vendas de produtos destinados à alimentação humana"*.
- **`cClassTrib 200034` (CST `200`, prefixo `10`, redução `60%` — Anexo VII):** exige *"Fornecimento dos alimentos destinados ao consumo humano"*, possuindo ainda entrada com **`possui_excecao = True`**.
- **Conclusão normativa:** o mesmo NCM `10063021` pode abranger **arroz para alimentação humana** e **arroz para alimentação animal (arroz pet)**. Sem verificar a destinação (`FINALIDADE_PRODUTO`) e as condições da LC 214/2025, não se pode atribuir automaticamente o benefício ao NCM isolado.

### 5.2 NCM `07108000` — Outros produtos hortícolas congelados (`19` correspondências por prefixos `07108000`, `0710`, `07`)
- Casa simultaneamente com `cClassTrib 200014` (Anexo XV — Alíquota zero para hortícolas, exceto cogumelos/trufas) e `cClassTrib 200034` (Anexo VII — redução 60%), comprovando novamente a necessidade de características adicionais além do NCM.

---

## 6. Testes automatizados (`pytest -v`)

Criada suíte [tests/integration/test_postgres_reference_loader.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/tests/integration/test_postgres_reference_loader.py) cobrindo bloqueio de DSN remoto, idempotência, precisão `Decimal`/`NUMERIC`, preservação dos `37` `NULL`s de IS, **rollback transacional completo** em falha intermediária e bloqueio de conflito de release (`ReleaseConflictError`).
- Resultado da suíte completa: **`34 passed`** (`0` falhas, `0` skips).
