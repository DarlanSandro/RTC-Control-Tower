# Auditoria de Aderência — Etapa 6: Modelo de Dados Operacional

**Projeto:** RTC Control Tower  
**Referência normativa do plano:** `PLANO_EXECUCAO_RTC_CONTROL_TOWER.md` (v2.0, Seções 3.4, 5.3, 8, 13 e 15 — Etapa 6) e `AGENTS.md`  
**Escopo:** Inspeção 100% *read-only* do PostgreSQL local (`127.0.0.1:54322`), migrations versionadas em `supabase/migrations/` e testes de segurança/isolamento existentes  
**Evidência estruturada:** [operational_model_audit.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/operational_model_audit.json)

---

## 1. Inventário das Tabelas Operacionais (`rtc_app`), `rtc_staging` e Relacionamento com `rtc_reference`

### 1.1 Migrations aplicadas no banco local
1. `20261202000100_create_rtc_reference.sql` — 24 tabelas (`22` oficiais da Receita + `reference_releases` + `reference_sync_logs`).
2. `20261202000200_create_rtc_app.sql` — 16 tabelas operacionais multi-tenant, 3 funções auxiliares de RLS e defesa em profundidade em `rtc_reference`.
3. `20261202000300_create_rtc_staging.sql` — 3 tabelas de staging temporário/ETL (`import_raw_rows`, `reference_load_batches`, `reference_validation_errors`).
4. `20261202000400_visitor_quota_and_controls.sql` — 4 tabelas de controle de visitantes públicos (`visitor_sessions`, `visitor_usage_daily`, `visitor_quota_events`, `anon_visitor_registry`) e 2 funções atômicas de cota de visitantes.

### 1.2 Tabelas em `rtc_app` (20 tabelas — 100% com `RLS` e `FORCE RLS`)

| # | Tabela | Colunas | PK | Principais FKs | UNIQUE / CHECK relevantes | Índices secundários | Policies RLS | Grants `authenticated` |
|---:|---|---:|---|---|---|---:|---:|---|
| 1 | `organizations` | 9 | `id (uuid)` | — | `tax_regime IN ('regime_regular','simples_nacional','outro')` | 0 | 1 (`SELECT`) | `SELECT` |
| 2 | `organization_members` | 7 | `id (uuid)` | `tenant_id -> organizations` | `UNIQUE(tenant_id, user_id)`; `role IN ('admin','analyst','viewer')` | 0 | 1 (`SELECT`) | `SELECT` |
| 3 | `establishments` | 8 | `id (uuid)` | `tenant_id -> organizations` | `establishment_type IN ('comercio','industria','servicos','misto')` | 0 | 4 (`S/I/U/D`) | `S/I/U/D` |
| 4 | `products` | 17 | `id (uuid)` | `tenant_id -> organizations`, `establishment_id -> establishments` | `UNIQUE(tenant_id, cod_produto_original)`; `finalidade_produto` (minúsculas) | 0 | 4 (`S/I/U/D`) | `S/I/U/D` |
| 5 | `product_attributes` | 7 | `id (uuid)` | `tenant_id -> organizations`, `product_id -> products` | `UNIQUE(tenant_id, product_id, attribute_key)`; `source IN (...)` | 0 | 4 (`S/I/U/D`) | `S/I/U/D` |
| 6 | `imports` | 13 | `id (uuid)` | `tenant_id -> organizations` | **`file_ext IN ('xlsx')`** *(rejeita `csv`)*; `file_size_bytes <= 5242880`; `total_rows <= 100` | 0 | 4 (`S/I/U/D`) | `S/I/U/D` |
| 7 | `import_rows` | 10 | `id (uuid)` | `tenant_id -> organizations`, `import_id -> imports`, `product_id -> products` | `validation_status IN ('ok','warning','error')` *(sem `UNIQUE(import_id, row_number)`)* | 0 | 4 (`S/I/U/D`) | `S/I/U/D` |
| 8 | `analysis_runs` | 14 | `id (uuid)` | `tenant_id -> organizations`, `import_id -> imports`, **`reference_release_id -> rtc_reference.reference_releases`** | `UNIQUE(tenant_id, idempotency_key)`; `status IN ('queued','running','completed','failed')` | 0 | 4 (`S/I/U/D`) | `S/I/U/D` |
| 9 | `analysis_products` | 13 | `id (uuid)` | `tenant_id -> organizations`, `analysis_run_id -> analysis_runs`, `product_id -> products` | — *(sem CHECK em `status_analise`/`revisao_humana_status`)* | 0 | 4 (`S/I/U/D`) | `S/I/U/D` |
| 10 | `analysis_operations` | 8 | `id (uuid)` | `tenant_id -> organizations`, `analysis_run_id -> analysis_runs`, `analysis_product_id -> analysis_products` | — | 0 | 4 (`S/I/U/D`) | `S/I/U/D` |
| 11 | `evidences` | 9 | `id (uuid)` | `tenant_id -> organizations`, `analysis_product_id -> analysis_products` | — | 0 | 4 (`S/I/U/D`) | `S/I/U/D` |
| 12 | `pendencies` | 11 | `id (uuid)` | `tenant_id -> organizations`, `analysis_run_id -> analysis_runs`, `product_id -> products` | `status IN ('open','answered','dismissed')` | 0 | 4 (`S/I/U/D`) | `S/I/U/D` |
| 13 | `approvals` | 7 | `id (uuid)` | `tenant_id -> organizations`, `analysis_product_id -> analysis_products` | `decision IN ('approved','rejected','needs_info')` | 0 | 4 (`S/I/U/D`) | `S/I/U/D` |
| 14 | `exports` | 7 | `id (uuid)` | `tenant_id -> organizations`, `analysis_run_id -> analysis_runs` | — | 0 | 4 (`S/I/U/D`) | `S/I/U/D` |
| 15 | `analysis_usage_daily` | 7 | `id (bigint)` | `tenant_id -> organizations` | `UNIQUE(tenant_id, user_id, usage_date)`; `daily_limit DEFAULT 3` | 0 | 1 (`SELECT`) | `SELECT` |
| 16 | `audit_events` | 6 | `id (bigint)` | `tenant_id -> organizations (ON DELETE SET NULL)` | — | 0 | 1 (`SELECT`) | `SELECT` |
| 17 | `visitor_sessions` | 6 | `session_id (uuid)` | — | — | 1 (`expires_at`) | 0 *(deny-by-default)* | Nenhum |
| 18 | `visitor_usage_daily` | 7 | `id (bigint)` | — | `UNIQUE(visitor_key_hash, usage_date)`; `daily_limit DEFAULT 2` | 0 | 0 *(deny-by-default)* | Nenhum |
| 19 | `visitor_quota_events` | 6 | `id (bigint)` | — | `UNIQUE(visitor_key_hash, usage_date, idempotency_key)` | 0 | 0 *(deny-by-default)* | Nenhum |
| 20 | `anon_visitor_registry` | 5 | `user_id (uuid)` | — | — | 0 | 1 (`SELECT` próprio anônimo) | `SELECT` |

### 1.3 Tabelas em `rtc_staging` (3 tabelas — privadas, fora da Data API)
- `rtc_staging.import_raw_rows` (`id`, `tenant_id`, `import_id`, `row_number`, `raw_data`, `expires_at`, `created_at`) — 2 índices (`expires_at`; `tenant_id, import_id`), sem FK, `rls_enabled = FALSE`, zero grants para `anon`/`authenticated`.
- `rtc_staging.reference_load_batches` — controle de lotes de carga ETL.
- `rtc_staging.reference_validation_errors` — FK `batch_id -> reference_load_batches`.

### 1.4 Funções e Triggers Inventariados
- **Triggers:** `0` em todos os 3 schemas (`rtc_app`, `rtc_staging`, `rtc_reference`).
- **Funções em `rtc_app` (5):**
  1. `is_anonymous_jwt()` (`SQL`, `STABLE`, `INVOKER`) — `EXECUTE` para `authenticated`.
  2. `current_user_tenant_ids()` (`SQL`, `STABLE`, `SECURITY DEFINER`, `search_path = rtc_app, pg_temp`) — `EXECUTE` para `authenticated`.
  3. `is_active_rtc_user()` (`SQL`, `STABLE`, `SECURITY DEFINER`, `search_path = rtc_app, pg_temp`) — `EXECUTE` para `authenticated`.
  4. `consume_visitor_daily_quota(...)` (`PL/pgSQL`, `SECURITY DEFINER`) — sem `EXECUTE` para `PUBLIC`/`anon`/`authenticated` (uso interno/backend).
  5. `consume_own_anon_visitor_quota(...)` (`PL/pgSQL`, `SECURITY DEFINER`) — `EXECUTE` para `authenticated` (rejeita quem não tem JWT anônimo autorizado em `anon_visitor_registry`).

---

## 2. Diagrama Entidade-Relacionamento (ER)

```mermaid
erDiagram
    organizations ||--o{ organization_members : "possui"
    organizations ||--o{ establishments : "possui"
    organizations ||--o{ products : "cadastra"
    establishments ||--o{ products : "opcional"
    products ||--o{ product_attributes : "possui"
    organizations ||--o{ imports : "recebe"
    imports ||--o{ import_rows : "contem"
    products ||--o{ import_rows : "referencia"
    organizations ||--o{ analysis_runs : "executa"
    imports ||--o{ analysis_runs : "origina"
    reference_releases ||--o{ analysis_runs : "rtc_reference"
    analysis_runs ||--o{ analysis_products : "gera"
    products ||--o{ analysis_products : "analisado_em"
    analysis_products ||--o{ analysis_operations : "calcula"
    analysis_products ||--o{ evidences : "fundamenta"
    analysis_runs ||--o{ pendencies : "levanta"
    products ||--o{ pendencies : "aguarda"
    analysis_products ||--o{ approvals : "revisado_em"
    analysis_runs ||--o{ exports : "exporta"
    organizations ||--o{ analysis_usage_daily : "controla_cota"
    organizations ||--o{ audit_events : "registra"
```

*(Nota: todas as tabelas operacionais filhas também carregam `tenant_id` com FK direta para `organizations(id)`.)*

---

## 3. Matriz de Aderência à Etapa 6

Resumo consolidado: **2 `ATENDIDO`**, **11 `PARCIALMENTE_ATENDIDO`**, **2 `NAO_ATENDIDO`**, **0 `NAO_APLICAVEL`**.

| ID | Requisito do Plano v2.0 | Estrutura existente | Migration | Teste existente | Resultado | Lacuna identificada | Recomendação |
|---|---|---|---|---|---|---|---|
| `REQ-ORG-01` | Empresas (CNPJ, regime, atividade, ativo) | `rtc_app.organizations` | `000200` | `test_supabase_local...` (básico) | `PARCIALMENTE_ATENDIDO` | Sem trigger `updated_at`, sem política controlada de `UPDATE` para `admin`, CNPJ sem validação de formato. | Trigger `updated_at` e política `UPDATE` restrita a `admin`. |
| `REQ-ORG-02` | Estabelecimentos por empresa | `rtc_app.establishments` | `000200` | Nenhum | `PARCIALMENTE_ATENDIDO` | Sem índice em `tenant_id`, sem nome/apelido nem `updated_at`, sem testes. | Índice `(tenant_id)`, coluna opcional `name` e testes RLS. |
| `REQ-ORG-03` | Associação usuários-empresas e papéis | `rtc_app.organization_members` | `000200` | `test_supabase_local...` (ativo/inativo) | `PARCIALMENTE_ATENDIDO` | **`role` (`admin`/`analyst`/`viewer`) não é verificado nas policies RLS**: `viewer` consegue inserir/alterar/deletar dados. | Restringir escrita em policies RLS a `role IN ('admin','analyst')`. |
| `REQ-PROD-01` | Produtos por empresa (Grupo A, texto/zeros) | `rtc_app.products` | `000200` | `test_supabase_local...` (`products`) | `PARCIALMENTE_ATENDIDO` | Falta `unidade_medida_normalizada` (Seção 8.2), índices em `(tenant_id, ncm_normalizado)` e trigger `updated_at`. | Adicionar coluna, índices e trigger; confirmar unicidade por empresa vs estabelecimento. |
| `REQ-PROD-02` | Finalidade, atributos e procedência | `products.finalidade_produto` + `product_attributes` | `000200` | Nenhum | `PARCIALMENTE_ATENDIDO` | `finalidade_produto` usa minúsculas (`'alimentacao_humana'`) vs maiúsculas no motor; faltam campos/convenção estruturada para `destinacao_animal`, `tipo_destinacao_animal`, `origem_informacao_finalidade` e `status_verificacao_finalidade`. | Alinhar domínio e persistência de procedência ao contrato do motor (`5B.2`/`5C.2.2`). |
| `REQ-PROD-03` | Histórico cadastral de produtos | Apenas `created_at`/`updated_at` | `000200` | Nenhum | **`NAO_ATENDIDO`** | Atualizações em `products` sobrescrevem o cadastro sem versionamento/histórico. | Criar `product_history` (ou política formal de snapshot por importação/análise). |
| `REQ-IMP-01` | Importações (`.xlsx` e `.csv`, 5 MB, 100 linhas, hash, versão template) | `rtc_app.imports` | `000200` | `test_security_controls.py` (memória `.xlsx`) | `PARCIALMENTE_ATENDIDO` | **BLOQUEADOR ETAPA 7:** `CHECK (file_ext IN ('xlsx'))` rejeita `.csv` exigido no plano (Seções 1.2, 3.4, 8.5, Etapa 7); faltam `idempotency_key` e índices. | Alterar `CHECK` para `('xlsx','csv')`, incluir `idempotency_key` e índice `(tenant_id, created_at)`. |
| `REQ-IMP-02` | Linhas importadas (Grupo A+B) e staging temporário | `rtc_app.import_rows` + `rtc_staging.import_raw_rows` | `000200`, `000300` | `test_supabase_local...` (bloqueio staging API) | `PARCIALMENTE_ATENDIDO` | `import_rows` sem `UNIQUE(import_id, row_number)` e sem índice em `import_id`; staging sem função de limpeza de expirados. | Adicionar `UNIQUE(import_id, row_number)`, índice `(tenant_id, import_id)` e rotina de expurgo. |
| `REQ-ANA-01` | Execuções de análise, release oficial, data de referência e idempotência | `rtc_app.analysis_runs` | `000200` | Parcial (`rtc_reference`) | **`ATENDIDO`** | Apenas otimização: faltam índices em `(tenant_id, started_at)` e `(import_id)` + teste de integração. | Criar índices e teste de persistência/idempotência. |
| `REQ-ANA-02` | Resultados por produto/operação, pendências, divergências e evidências | `analysis_products`, `analysis_operations`, `evidences`, `pendencies` | `000200` | Nenhum | `PARCIALMENTE_ATENDIDO` | `analysis_products` sem colunas estruturadas para `validacao_tecnica_receita`, `resultado_enquadramento`, `categoria_relatorio`, `status_diferimento` nem estrutura de divergências (aba `04_DIVERGENCIAS`). | Alinhar `analysis_products` ao motor `5C.2.3`, estruturar divergências e criar índices. |
| `REQ-GOV-01` | Revisões humanas, aprovações e trilha de auditoria | `approvals`, `audit_events` | `000200` | Nenhum | `PARCIALMENTE_ATENDIDO` | `approvals` e `evidences` permitem `UPDATE`/`DELETE` por qualquer membro (quebra de imutabilidade); `audit_events` sem rotina controlada de inserção. | Tornar `approvals`/`evidences` *append-only* e criar função `SECURITY DEFINER` para `audit_events`. |
| `REQ-GOV-02` | Controle atômico de cotas do piloto (3/usuário/dia, `America/Bahia`, idempotência e estorno) | `analysis_usage_daily` (tabela sem RPC) + `consume_visitor_daily_quota` (só visitante) | `000200`, `000400` | Só visitante (2/dia) | **`NAO_ATENDIDO`** | **Não há função atômica (`FOR UPDATE`), nem tabela de eventos/idempotência, nem estorno por falha técnica para o piloto empresarial (3/dia).** | Criar `analysis_quota_events` + `consume_pilot_daily_quota` + `refund_pilot_daily_quota` com teste concorrente. |
| `REQ-GOV-03` | Retenção e descarte controlado | `expires_at` (24h) apenas em staging e sessões visitante | `000300`, `000400` | Nenhum | `PARCIALMENTE_ATENDIDO` | Sem rotina de expurgo de `rtc_staging.import_raw_rows` nem metadados de retenção em `rtc_app`. | Criar rotina administrativa de expurgo de staging expirado e documentar prazo em `rtc_app`. |
| `REQ-SEC-01` | `tenant_id`, isolamento multiempresa e RLS em `rtc_app` | 20/20 tabelas com `RLS` + `FORCE RLS` | `000200`, `000400` | 7 perfis reais em `products` | `PARCIALMENTE_ATENDIDO` | Isolamento entre tenants funciona, mas falta controle por `role` (`viewer`), FKs compostas com `tenant_id` e testes RLS nas demais tabelas além de `products`. | Aplicar restrição por `role` nas policies e expandir testes negativos para todas as tabelas-chave. |
| `REQ-SEC-02` | Proteção de `rtc_reference` e privacidade de `rtc_staging` | 24/24 `rtc_reference` com `FORCE RLS` + `SELECT` para membro ativo; `rtc_staging` fora da Data API e sem grants | `000100`, `000200`, `000300` | `test_supabase_local...` | **`ATENDIDO`** | Menor: tabelas de `rtc_staging` com `rls_enabled = FALSE` (mitigado por zero grants e não exposição). | Manter fora de `api.schemas`; opcionalmente ativar `ENABLE RLS` em `rtc_staging`. |

---

## 4. Avaliação de Tenant e Isolamento

- **Pontos fortes:**
  - Todas as 15 tabelas operacionais filhas carregam `tenant_id UUID NOT NULL REFERENCES rtc_app.organizations(id) ON DELETE CASCADE` (em `audit_events`, `ON DELETE SET NULL`).
  - `current_user_tenant_ids()` e `is_active_rtc_user()` são `SECURITY DEFINER` com `SET search_path = rtc_app, pg_temp`, exigem `auth.uid() IS NOT NULL`, rejeitam `is_anonymous = true` e verificam `organization_members.is_active = TRUE` **e** `organizations.is_active = TRUE`.
  - Testes reais contra GoTrue/PostgREST locais confirmam que Org A não lê nem grava em Org B, usuários de outro app no mesmo Supabase recebem `[]` e `403`, e usuários desativados ou anônimos não acessam dados empresariais.
- **Fragilidades identificadas:**
  1. **Escrita não segregada por `role`:** um membro `viewer` compartilha as mesmas policies de `INSERT`/`UPDATE`/`DELETE` de `analyst` e `admin`.
  2. **FKs internas sem `tenant_id` composto:** `products.establishment_id`, `import_rows.product_id`, `analysis_runs.import_id`, etc. referenciam apenas `id`. Para papéis com bypass de RLS (ex.: job backend), um bug poderia vincular registros de tenants distintos.

---

## 5. Avaliação de Histórico e Rastreabilidade

- **Pontos fortes:**
  - `analysis_runs` referencia explicitamente `rtc_reference.reference_releases(release_id)` e guarda `reference_date`, `idempotency_key`, `ai_enabled`, `ai_model`, `calculator_enabled`, `started_at` e `finished_at` — permitindo reprodução histórica com a versão oficial exata.
  - `import_rows` preserva `raw_payload` e `group_b_payload` em JSONB.
- **Lacunas identificadas:**
  - **Sem histórico cadastral de produtos (`REQ-PROD-03`):** atualizações sobrescrevem `rtc_app.products`.
  - **Trilha de auditoria mutável em `approvals` e `evidences`:** `authenticated` possui `UPDATE` e `DELETE` nessas tabelas.
  - **`audit_events` sem emissor:** `authenticated` tem apenas `SELECT` (correto), mas não existe função controlada nem trigger para gravar eventos de auditoria.
  - **`analysis_products` defasada frente ao motor `5C.2.3`:** faltam campos de `validacao_tecnica_receita`, `resultado_enquadramento`, `categoria_relatorio`, `status_diferimento` e registro estruturado de divergências.

---

## 6. Avaliação de RLS e Grants

- **`rtc_app`:** 20/20 tabelas com `ENABLE` + `FORCE ROW LEVEL SECURITY`. Zero privilégios para `anon` e `PUBLIC`. `authenticated` tem `USAGE` no schema, `SELECT` em `organizations`, `organization_members`, `analysis_usage_daily`, `audit_events` e `anon_visitor_registry`, e `S/I/U/D` nas 12 tabelas de trabalho. Tabelas internas de visitante (`visitor_sessions`, `visitor_usage_daily`, `visitor_quota_events`) têm zero grants diretos.
- **`rtc_reference`:** 24/24 tabelas com `ENABLE` + `FORCE ROW LEVEL SECURITY` e policy `rtc_reference_active_member_read` (`USING (rtc_app.is_active_rtc_user())`). Somente `SELECT` para `authenticated`; zero grants para `anon`.
- **`rtc_staging`:** ausente de `supabase/config.jsonc` (`api.schemas`), zero grants para `anon` e `authenticated`. Teste HTTP real confirmou bloqueio (`400/403/404/406`).
- **Pendência crítica de grants/policies:** revogar `UPDATE`/`DELETE` em `approvals` e `evidences` para `authenticated` e incorporar verificação de `role` nas policies de escrita.

---

## 7. Pendências Consolidadas

1. **`rtc_app.imports.file_ext`** bloqueia `.csv` (bloqueador direto da Etapa 7).
2. **Controle atômico de cotas do piloto (`analysis_usage_daily`)** sem função `FOR UPDATE`, sem idempotência e sem estorno por falha técnica.
3. **Policies RLS sem segregação de `role` (`viewer` vs `analyst`/`admin`)** e permissão de `UPDATE`/`DELETE` em `approvals`/`evidences`.
4. **Ausência de índices secundários** em todas as 16 tabelas operacionais de `rtc_app` e de `UNIQUE(import_id, row_number)` em `import_rows`.
5. **Ausência de `unidade_medida_normalizada`** em `products`, desalinhamento de caixa/campos de finalidade e ausência de histórico cadastral (`product_history`).
6. **`analysis_products`** ainda não reflete os novos campos determinísticos das Etapas `5C.1–5C.2.3` nem divergências estruturadas.
7. **Ausência de triggers** (`updated_at`) e de rotina de expurgo para `rtc_staging.import_raw_rows`.
8. **Cobertura de testes de Etapa 6 incompleta:** apenas `products` tem teste RLS; faltam testes de constraints, `viewer`, demais tabelas operacionais e cota concorrente do piloto.

---

## 8. Recomendações (Priorizadas para Destravar a Etapa 7)

### Prioridade 1 — Ajustes cirúrgicos recomendados em uma **Etapa 6.1** (antes da Etapa 7)
1. **Migration incremental `rtc_app` (não destrutiva):**
   - Alterar `rtc_app.imports.file_ext` para `IN ('xlsx', 'csv')` e adicionar `idempotency_key` (opcional/único por tenant).
   - Adicionar `UNIQUE(import_id, row_number)` em `rtc_app.import_rows`.
   - Adicionar `unidade_medida_normalizada` em `rtc_app.products` e alinhar o domínio de `finalidade_produto` + atributos estruturados de procedência/destinação.
   - Criar índices secundários essenciais em `rtc_app` (`tenant_id`, `import_id`, `analysis_run_id`, `product_id`, `ncm_normalizado`).
   - Criar `rtc_app.analysis_quota_events` e funções atômicas `consume_pilot_daily_quota` (3/dia, `America/Bahia`, `FOR UPDATE`, idempotente) e `refund_pilot_daily_quota` (estorno por falha técnica).
   - Restringir escrita em policies RLS a `role IN ('admin', 'analyst')` e tornar `approvals` e `evidences` *append-only* para `authenticated`.
   - Criar trigger genérico de `updated_at` em `organizations`, `products` e `analysis_usage_daily`.
2. **Expandir testes locais da Etapa 6:** cobrir constraints (`file_ext`, `5 MB`, `100` linhas, unicidade), RLS para `viewer` e demais tabelas operacionais, e concorrência da cota de 3 análises/dia do piloto.

### Prioridade 2 — Pode ser endereçado na Etapa 8/9 ou em evolução controlada
- Alinhar colunas de `analysis_products` e estrutura de divergências ao contrato final da Etapa 9 (Excel de 7 abas).
- Implementar tabela `product_history` (ou formalizar snapshot via `import_rows`) e rotina agendada de expurgo de `rtc_staging`.

---

## 9. Conclusão sobre o Aceite da Etapa 6

**Parecer técnico:** **`APROVADO COM RESSALVAS — REQUER AJUSTES PONTUAIS (ETAPA 6.1) ANTES DE INICIAR A ETAPA 7`**.

A fundação multi-tenant de `rtc_app`, `rtc_reference` e `rtc_staging` criada nas migrations `20261202000100`–`20261202000400` já entrega isolamento real por `tenant_id`, `FORCE RLS` em 100% das tabelas de `rtc_app` e `rtc_reference`, proteção contra JWT anônimo/usuário inativo e privacidade de `rtc_staging`, com os **24 testes existentes aprovados** (`24 passed in 3.26s`).

Contudo, **não é recomendável iniciar a Etapa 7 (Template Excel/CSV e Importador) sem antes aplicar uma migration incremental de fechamento da Etapa 6**, pois há **1 bloqueador direto** (`imports.file_ext` rejeitando `.csv`) e **2 lacunas estruturais importantes do plano mestre** (ausência de RPC atômica para a cota de 3 análises/dia do piloto e ausência de restrição de escrita para `role = 'viewer'` nas policies RLS, além dos índices operacionais e `UNIQUE(import_id, row_number)`).
