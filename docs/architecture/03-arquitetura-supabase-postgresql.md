# Arquitetura Supabase e PostgreSQL — Etapa 3 (Decisão Aprovada: Alternativa B)

**Projeto:** RTC Control Tower  
**Data da decisão:** 30/11/2026  
**Referência oficial:** Calculadora RTC Regime Regular `1.7.3` (`354241487cc78173aa4836084b4a29c4da29d353`)  

> **Decisão arquitetural aprovada:** Adotar definitivamente a **Alternativa B** — utilizar o projeto Supabase existente (organizado por schemas no mesmo banco PostgreSQL), mantendo o segundo projeto disponível no plano Free reservado para outra aplicação internacional planejada para janeiro de 2027. Nenhuma operação remota foi executada nesta etapa.

---

## 1. Infraestrutura aprovada (Alternativa B — projeto Supabase existente)

### 1.1 Premissas de capacidade e recursos compartilhados
- Os três schemas do RTC Control Tower (`rtc_reference`, `rtc_app` e `rtc_staging`) **compartilharão armazenamento, processamento, conexões, Auth e demais limites do projeto Supabase existente** no plano Free (`500 MB` de banco de dados por projeto, pausa após 7 dias sem atividade e ausência de backups diários automáticos incluídos).
- **Orçamento de armazenamento (preliminar):**
  - Consumo atual informado no projeto existente: **`19 MB`** (schemas preexistentes de outros projetos e schemas internos do Supabase preservados sem alterações: `public`, `auth`, `storage` etc.).
  - Estimativa preliminar para `rtc_reference` (22 tabelas, `25.062` registros, release `1.7.3`): **`8 a 13 MB`** com índices.
  - Consumo total estimado após carga inicial de referência: **`~27 a 32 MB`** (~`6%` dos `500 MB` do plano Free, com folga nominal de `~468 MB` e muito abaixo do marco interno de revisão de `350 MB`).
- **Política de convivência com projetos existentes:** nenhuma migration, função, grant ou rotina do RTC Control Tower pode criar, alterar, renomear, consultar ou remover objetos fora dos schemas `rtc_reference`, `rtc_app` e `rtc_staging`.

### 1.2 Governança do Supabase Auth compartilhado
Como o Supabase Auth (`auth.users`) é compartilhado entre todas as aplicações hospedadas no mesmo projeto:
1. **Não alterar configurações globais de autenticação** do projeto existente (SMTP, provedores de login, templates globais ou chave global de cadastro público), para não impactar as demais aplicações em uso.
2. **Autenticação não concede acesso automático ao RTC:** possuir uma conta válida em `auth.users` (inclusive de outro aplicativo do mesmo projeto Supabase) **não** autoriza visualizar ou operar dados do RTC Control Tower.
3. **Autorização explícita por associação:** o acesso operacional em `rtc_app` depende obrigatoriamente de registro ativo na tabela `rtc_app.organization_members` (`user_id = auth.uid()` e `is_active = TRUE`), vinculando o usuário a um `tenant_id` específico.
4. **Provisionamento do piloto RTC:** o administrador do RTC autoriza usuários exclusivamente inserindo/ativando o vínculo em `rtc_app.organization_members` (sem liberar cadastro automático de organização pela interface pública).

---

## 2. Arquitetura dos três schemas do RTC Control Tower

```text
PostgreSQL (Projeto Supabase Existente)
|-- [schemas preexistentes: preservados integralmente sem alterações]
|
|-- rtc_reference     # Referências oficiais versionadas da Receita Federal
|    |-- Controle: reference_releases, reference_sync_logs
|    `-- 22 tabelas oficiais (release 1.7.3 — 25.062 registros)
|
|-- rtc_app           # Dados operacionais multi-tenant do RTC (RLS + FORCE RLS)
|    |-- Identidade/Tenant: organizations, organization_members, establishments
|    |-- Cadastro/Import: products, product_attributes, imports, import_rows
|    |-- Auditoria: analysis_runs, analysis_products, analysis_operations,
|    |              evidences, pendencies, approvals, exports
|    `-- Governança/Cotas: analysis_usage_daily, audit_events
|
`-- rtc_staging       # Área temporária privada (NUNCA exposta na Data API)
     |-- import_raw_rows
     |-- reference_load_batches
     `-- reference_validation_errors
```

---

## 3. Segurança, Grants, RLS e Exposição na Data API

No PostgreSQL/Supabase, **grants** controlam o acesso ao schema/tabela e **RLS** restringe as linhas visíveis. Em um projeto compartilhado, ambos os controles são obrigatórios.

### 3.1 Avaliação criteriosa de exposição na Data API (PostgREST)

| Schema | Expor na Data API? | Justificativa de menor privilégio |
|---|---|---|
| `rtc_staging` | **NÃO EXPOR (obrigatório)** | Contém dados brutos temporários de importação e lotes intermediários de ETL. `REVOKE ALL` para `PUBLIC`, `anon` e `authenticated`. |
| `rtc_reference` | **Preferencialmente NÃO expor inicialmente** *(acesso via backend/conexão controlada; se exposto futuramente, somente `SELECT` com RLS verificando associação ativa no RTC)* | Embora contenha tabelas públicas da Receita Federal, em um projeto Supabase com Auth compartilhado manter `rtc_reference` fora da Data API pública evita acoplamento com usuários de outros apps. Caso seja exposto para leitura autenticada, conceder apenas `SELECT` e aplicar policy condicionada a `rtc_app.is_active_rtc_user()`. |
| `rtc_app` | **Expor somente quando o piloto autenticado exigir PostgREST** *(ou acessar exclusivamente via backend Python autenticado)* | `REVOKE ALL` de `PUBLIC` e `anon`. Para `authenticated`, conceder `USAGE` no schema e privilégios mínimos por tabela (`SELECT` nas tabelas de governança/auditoria; CRUD apenas nas tabelas operacionais), sempre filtrados por `ENABLE` + `FORCE ROW LEVEL SECURITY` via `rtc_app.current_user_tenant_ids()`. Um usuário autenticado de outro app (sem registro ativo em `rtc_app.organization_members`) recebe **0 linhas** em `SELECT` e **erro de permissão RLS** em `INSERT/UPDATE/DELETE`. |

### 3.2 Matriz de privilégios por role

| Schema / Objeto | `PUBLIC` / `anon` | `authenticated` (outro app, sem vínculo RTC) | `authenticated` (usuário ativo em `organization_members`) | Role de servidor / ETL |
|---|---|---|---|---|
| `rtc_reference.*` | Sem acesso | Sem acesso (via RLS `is_active_rtc_user()` ou não exposição) | Somente `SELECT` | Leitura e carga/promoção controlada |
| `rtc_app.*` (operacional) | Sem acesso | `0` linhas (`SELECT`) / bloqueado (`INSERT/UPDATE/DELETE`) | CRUD restrito ao próprio `tenant_id` | Administração/convite em servidor |
| `rtc_app.organizations`, `organization_members`, `analysis_usage_daily`, `audit_events` | Sem acesso | `0` linhas | Somente `SELECT` do próprio `tenant_id` | Escrita controlada por função/servidor |
| `rtc_staging.*` | Sem acesso | Sem acesso | Sem acesso | Leitura/escrita/limpeza temporária |

### 3.3 Diretrizes de credenciais e evolução
- Nenhuma credencial armazenada no código, front-end ou Git.
- `SUPABASE_SERVICE_ROLE_KEY` nunca no navegador; uso restrito a rotinas de servidor/ETL autorizadas.
- Antes de armazenar dados reais confidenciais de clientes empresariais, avaliar migração para plano pago/instância dedicada com backups diários automáticos e revisão formal de LGPD.

---

## 4. Evidência de validação local — Etapa 3B (Docker + PostgreSQL 16 + Supabase CLI)

**Data:** 30/11/2026  
**Ambiente verificado:** Docker `29.10.1` (daemon ativo), Supabase CLI `3.4.0` (via `npx`), container descartável `postgres:16-alpine` (removido após validação; zero acesso remoto).

### 4.1 Aplicação sequencial das migrations (`ON_ERROR_STOP=1`)
| Script | Tabelas criadas | RLS habilitada + forçada | Status |
|---|---:|---:|---|
| `database/migrations/001_create_rtc_reference.sql` | 24 (`22` oficiais + `2` controle) | 24/24 *(aplicada em 002 via `is_active_rtc_user()`)* | **OK (`0` erros)** |
| `database/migrations/002_create_rtc_app.sql` | 16 (operacionais multi-tenant) | 16/16 | **OK (`0` erros)** |
| `database/migrations/003_create_rtc_staging.sql` | 3 (privadas; `REVOKE ALL`) | N/A (bloqueado via grants) | **OK (`0` erros)** |

### 4.2 Bateria de testes de grants e isolamento RLS (`ALL_SECURITY_AND_RLS_TESTS_PASSED`)
Executada simulando um projeto Supabase compartilhado (`auth.uid()`, roles `anon` e `authenticated`, e schema legado `cliente_existente_mock`):
1. **`ROLE anon`:** bloqueada (`insufficient_privilege`) em `rtc_reference`, `rtc_app` e `rtc_staging`.
2. **`ROLE authenticated` sem vínculo em `rtc_app.organization_members` (usuário de outro app):** `0` linhas em `rtc_app.products`, `0` linhas em `rtc_reference.tributo`, `INSERT` bloqueado por RLS em `rtc_app.products` e `insufficient_privilege` em `rtc_staging`.
3. **`ROLE authenticated` membro ativo do Tenant A:** vê apenas registros do Tenant A (`0` do Tenant B), lê `rtc_reference` em modo somente leitura (`INSERT` bloqueado), bloqueado ao tentar `INSERT` com `tenant_id` do Tenant B, permitido ao inserir no próprio Tenant A e bloqueado em `rtc_staging`.
4. **Schema legado (`cliente_existente_mock`):** verificado `100%` intacto após todas as migrations e testes.
