# Etapa 6.1 — Endurecimento Enxuto do Modelo de Dados Operacional (Aprovado e Aplicado Localmente)

**Projeto:** RTC Control Tower  
**Decisão de alinhamento:** após auditoria geral do projeto, foi aprovado o fechamento enxuto e pragmático da Etapa 6.1, eliminando excessos de engenharia (role `NOLOGIN`, máquina de estados PL/pgSQL, `product_versions` com trigger e 10 índices prematuros) para destravar imediatamente o caminho crítico do MVP (**Etapa 7 → Etapa 8 integração → Etapa 9 Excel 7 abas → Etapas 12/13**).  
**Migration aplicada localmente:** [20261207000100_operational_model_hardening_6_1.sql](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/supabase/migrations/20261207000100_operational_model_hardening_6_1.sql)

---

## 1. Alterações Aplicadas Exclusivamente em `rtc_app`
1. **Suporte a `.xlsx` e `.csv` + integridade de importação:** `imports_file_ext_check` ampliada para `('xlsx', 'csv')` e adicionada `uq_import_rows_import_row_number` em `rtc_app.import_rows (import_id, row_number)`.
2. **Produtos:** adicionadas `unidade_medida_normalizada` e `is_active` (exclusão lógica); `products_finalidade_produto_check` ampliada para aceitar canônicos do motor (`ALIMENTACAO_HUMANA`, `ALIMENTACAO_ANIMAL`, `USO_INDUSTRIAL`, `OUTRA`, `NAO_INFORMADO`) + retrocompatibilidade com minúsculas, sem `UPDATE` em massa.
3. **Reprodutibilidade histórica:** adicionada `rtc_app.analysis_products.product_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb`, que preserva junto a `analysis_runs.reference_release_id` o retrato exato do produto analisado sem necessidade de trigger.
4. **Cota empresarial global (`3/usuário/dia`, `America/Bahia`, UTC):** `rtc_app.analysis_usage_daily` ajustada para `UNIQUE (user_id, usage_date)` (`tenant_id` nullable), `CHECK (daily_limit = 3)`, `CHECK (confirmed_count >= 0 AND confirmed_count <= daily_limit)`; criada `rtc_app.analysis_quota_events` e a RPC atômica `rtc_app.consume_pilot_daily_quota(p_tenant_id, p_idempotency_key, p_analysis_run_id)` com `FOR UPDATE` e idempotência estrita. Controle de visitantes (`visitor_*`) preservado intocado.
5. **RLS e Grants mínimos (`TO authenticated`):** removidas todas as 52 policies operacionais antigas (`roles = public`) e recriadas `TO authenticated`:
   - `viewer`: somente `SELECT` no próprio tenant (bloqueado em qualquer escrita e na RPC de cota).
   - `analyst`: `SELECT`/`INSERT`/`UPDATE` nas tabelas operacionais de trabalho e `SELECT`/`INSERT` (*append-only*) em `approvals`/`evidences`; zero `DELETE` e sem gestão administrativa.
   - `admin`: gestão de `organizations` (`UPDATE`), `organization_members` (`INSERT`/`UPDATE`, sem `DELETE`), `establishments` (`INSERT`/`UPDATE`, sem `DELETE`) e `DELETE` apenas em `product_attributes`, sempre no próprio `tenant_id`.
   - `approvals` e `evidences`: *append-only* (`UPDATE` e `DELETE` revogados).
   - `analysis_usage_daily`, `analysis_quota_events` e `audit_events`: somente leitura filtrada para `authenticated`.
6. **6 índices essenciais:** `idx_products_tenant_ncm`, `idx_imports_tenant_created`, `idx_import_rows_tenant_import`, `idx_analysis_runs_tenant_started`, `idx_analysis_products_run`, `idx_pendencies_run_status`.

## 2. Estratégia de Evolução / Rollback
- Aplicação transacional única (falha aborta atomicamente).
- Nunca restaurar policies permissivas da migration `20261202000200`. Qualquer ajuste futuro ocorre via nova migration corretiva (*forward-only*).

## 3. Testes Automatizados
Implementados em [test_operational_hardening_6_1.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/tests/integration/test_operational_hardening_6_1.py) com identidades reais no Supabase local, validados em conjunto com toda a suíte `pytest -v`.
