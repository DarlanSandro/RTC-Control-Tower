# Validação da Infraestrutura Supabase Local — Etapa 3C

**Projeto:** RTC Control Tower  
**Data:** 02/12/2026  
**Escopo:** Validação 100% local com Supabase CLI `3.4.0` + Docker Desktop `29.10.1`. Nenhum comando remoto (`login`, `link`, `db push`) foi executado.

---

## 1. Ambiente, versões e endpoints locais

| Componente | Versão / Endpoint confirmado |
|---|---|
| **Docker Desktop** | `29.10.1` (`OS=linux`) |
| **Supabase CLI (fixada)** | `3.4.0` (`npx --yes supabase@3.4.0`) |
| **PostgreSQL local** | `supabase/postgres:17.12.0.002` — `postgresql://postgres:postgres@127.0.0.1:54322/postgres` |
| **GoTrue (Auth local)** | `supabase/gotrue:v2.198.0` — `http://127.0.0.1:54321/auth/v1` |
| **PostgREST (Data API local)** | `supabase/postgrest:v16.6` — `http://127.0.0.1:54321/rest/v1` |
| **Kong Gateway / Studio / Mailpit** | `http://127.0.0.1:54321` / `http://127.0.0.1:54323` / `http://127.0.0.1:54324` |
| **Python / pacotes de teste** | Python `3.13.0`, `pytest 9.2.0`, `psycopg 3.3.9`, `openpyxl 3.1.5`, `requests 2.34.2` |

Todos os endpoints apontam exclusivamente para `127.0.0.1`. Nenhuma credencial do projeto remoto foi usada.

---

## 2. Organização única de migrations (`supabase/migrations/`)

Os três scripts anteriores em `database/migrations/` tiveram seus hashes SHA-256 registrados antes da migração e a pasta antiga foi removida para manter **uma única fonte oficial** em `supabase/migrations/`:

| Arquivo original (`database/migrations/`) | SHA-256 original | Nova migration oficial (`supabase/migrations/`) | Evolução incorporada na Etapa 3C |
|---|---|---|---|
| `001_create_rtc_reference.sql` | `28441AE1DDF31CD127AE45339A4D7889493C2165BA1139BF7BF67EDA50DB9134` | `20261202000100_create_rtc_reference.sql` | Versionamento imutável por `release_id` com PKs e FKs compostas nas 22 tabelas oficiais. |
| `002_create_rtc_app.sql` | `344C770B7A0AF28B68112E31F739D85057DE8F7CE5D6BBB2972F5F619749B424` | `20261202000200_create_rtc_app.sql` | Rejeição explícita de `is_anonymous = true` e verificação de `organizations.is_active = TRUE` nas funções `SECURITY DEFINER`; revogação de `EXECUTE` de `PUBLIC`/`anon`; policies separadas (`SELECT`/`INSERT`/`UPDATE`/`DELETE`). |
| `003_create_rtc_staging.sql` | `69C9524B742EC89D90C9C270323B4BDFE407A8E0F4997C468C722958CFA6F654` | `20261202000300_create_rtc_staging.sql` | Mantido privado (`REVOKE ALL` de `PUBLIC`, `anon`, `authenticated`) e fora de `api.schemas`. |
| *(novo)* | — | `20261202000400_visitor_quota_and_controls.sql` | `visitor_sessions`, `visitor_usage_daily`, `visitor_quota_events`, função atômica `consume_visitor_daily_quota` (`FOR UPDATE`, `America/Bahia`) e `anon_visitor_registry` para testes comparativos. |

### Comandos executados
```powershell
npx --yes supabase@3.4.0 init --with-vscode-settings=false --with-intellij-settings=false
npx --yes supabase@3.4.0 start --exclude imgproxy,edge-runtime,logflare,vector,supavisor,storage-api,realtime
npx --yes supabase@3.4.0 db reset --local --no-seed
.\.venv\Scripts\python.exe -m pytest -v
```

---

## 3. Resultados dos testes reais (`30 passed in 4,09 s`, `0` skipped, `0` failed)

### 3.1 Autenticação real (GoTrue local) e 7 perfis RLS (PostgREST real, sem mocks)
Validado em [test_supabase_local_security_and_perf.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/tests/integration/test_supabase_local_security_and_perf.py):
1. **Organização A (JWT real ativo):** lê somente produtos da Org A (`1` linha), lê `rtc_reference`, bloqueado (`403`) ao tentar inserir produto na Org B.
2. **Organização B (JWT real ativo):** lê somente produtos da Org B (`1` linha, `0` da Org A).
3. **Usuário autenticado sem vínculo RTC (outro app no mesmo Supabase):** `0` linhas em `rtc_app.products`, `0` linhas em `rtc_reference.tributo`, bloqueado (`403`) em `INSERT`.
4. **Usuário anônimo de visitante (JWT real `is_anonymous = true`):** `0` linhas em `rtc_app.products` e `0` linhas em `rtc_reference.tributo`.
5. **Usuário desativado (`organization_members.is_active = FALSE`):** `0` linhas em `rtc_app.products` e `0` linhas em `rtc_reference.tributo`.
6. **Usuário anônimo sem autorização específica:** bloqueado (`400`/`403` `42501`) ao invocar `consume_own_anon_visitor_quota`.
7. **Usuário anônimo autorizado somente a consumir sua própria cota:** continua com `0` acesso a `rtc_app.products` e `rtc_reference`, tem exatamente `2` chamadas permitidas (`allowed = True`) e a 3ª bloqueada (`allowed = False`).
- **`rtc_staging` na Data API:** tentativa de acesso via `Accept-Profile: rtc_staging` rejeitada (schema não exposto).

### 3.2 Concorrência atômica de cota visitante (`visitor_usage_daily`)
- **Cenário:** `10` threads simultâneas com conexões `psycopg` independentes chamando `rtc_app.consume_visitor_daily_quota` para a mesma identidade no mesmo dia (`America/Bahia`, limite = `2`).
- **Resultado real:** exatamente **`2` autorizadas** (`decision = 'allowed'`) e **`8` bloqueadas** (`decision = 'blocked_limit'`), com `confirmed_count = 2` e `blocked_attempts = 8` persistidos. Reenvio da mesma `idempotency_key` retornou `idempotent_replay` sem alterar contadores.

### 3.3 Versionamento imutável da Receita Federal (`release_id`)
- Inserida amostra da release `1.7.3` (`release_id = R1`) e atualização simulada `1.7.4` (`release_id = R2`) alterando a descrição do NCM `10063021`.
- Consulta histórica por `release_id = R1` reproduziu integralmente o registro original da `1.7.3`, provando imutabilidade sem destruição de versões anteriores.

### 3.4 Testes reais de desempenho (10, 50, 100 produtos e concorrência 2 / 5 visitantes)

| Cenário | Leitura + Validação XLSX | Consulta PostgreSQL (`1` query) | Geração Excel + Formula Guard | Total | Erros / Timeouts |
|---|---:|---:|---:|---:|---:|
| **10 produtos (1 visitante)** | `13,52 ms` | `14,81 ms` | `15,05 ms` | **`43,38 ms`** | `0` |
| **50 produtos (1 visitante)** | `23,40 ms` | `13,54 ms` | `32,76 ms` | **`69,70 ms`** | `0` |
| **100 produtos (1 visitante)** | `33,95 ms` | `14,42 ms` | `60,25 ms` | **`108,62 ms`** | `0` |
| **2 visitantes simultâneos (100 prod. cada)** | `35,95–57,57 ms` | `19,26–35,13 ms` | `63,33–63,36 ms` | **`217,53 ms` (wall)** | `0` |
| **5 visitantes simultâneos (100 prod. cada)** | `43,76–140,54 ms` | `58,41–132,38 ms` | `86,32–170,72 ms` | **`528,44 ms` (wall)** | `0` |

- **Pico de memória Python (`tracemalloc`):** **`3,33 MB`** durante toda a bateria.
- **Conclusão:** o limite de **100 produtos** opera com ampla margem de segurança (`~0,11 s` por análise individual; `~0,53 s` para 5 visitantes simultâneos).

---

## 4. Problemas encontrados e resolvidos durante a validação

1. **Ambiguidade de coluna em PL/pgSQL (`usage_date`):** detectada imediatamente pelo teste concorrente real em `consume_visitor_daily_quota` (`AmbiguousColumn` entre parâmetro de retorno `RETURNS TABLE` e coluna da tabela em `ON CONFLICT`). Corrigida com `#variable_conflict use_column` e `ON CONFLICT ON CONSTRAINT uq_visitor_usage_daily_key_date`.
2. **Proxy HTTP local do ambiente:** `http_proxy` no shell interceptava `127.0.0.1:54321`. Resolvido no cliente de testes com `requests.Session()` (`trust_env = False`) exclusivamente para o endpoint local.
