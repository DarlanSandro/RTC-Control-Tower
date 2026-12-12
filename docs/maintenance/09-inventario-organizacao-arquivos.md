# Inventário e Auditoria de Organização dos Arquivos — RTC Control Tower

**Data da auditoria:** 02/12/2026  
**Diretório auditado:** `C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Control-Tower`  
**Escopo:** Auditoria exclusivamente somente-leitura (nenhum arquivo foi movido, renomeado, editado ou excluído).

---

## 1. Estrutura atual identificada

Total encontrado na varredura (excluindo `.venv`, `.git`, `.pytest_cache`, `__pycache__`, `.mypy_cache`, `.ruff_cache`, `supabase/.temp` e `*.egg-info`): **`59` arquivos**.

### 1.1 Resumo por categoria
| Categoria | Quantidade | Exemplos / Localização |
|---|---:|---|
| Documentos de governança (raiz) | 4 | `AGENTS.md`, `PLANO_EXECUCAO_RTC_CONTROL_TOWER.md`, `PROMPT_INICIAL_ANTIGRAVITY.md`, `README.md` |
| Documentação técnica oficial (`docs/`) | 10 | `docs/architecture/00..08-*.md` (9 arquivos) + `docs/adr/0001-estrutura-inicial-e-repositorios.md` |
| **Duplicidades na raiz (`01` a `05`)** | **5** | `01-inventario-base-receita-federal.md` até `05-especificacao-etl.md` (duplicados de `docs/architecture/`) |
| Código-fonte Python (`app/`, `src/`, `data_engineering/`) | 16 | `app/streamlit_app.py`, `src/rtc_control_tower/config/`, `src/rtc_control_tower/security/`, `data_engineering/{extraction,transformation,loading}/` |
| Migrations SQL oficiais (`supabase/migrations/`) | 4 | `20261202000100` a `20261202000400` (fonte única — `database/` já foi removido na Etapa 3C) |
| Testes automatizados (`tests/`) | 9 | `tests/unit/` (2 + `__init__`), `tests/integration/` (2 + `__init__`), `tests/security/` (1 + `__init__`), `tests/__init__.py` |
| Configurações e empacotamento | 7 | `.env.example`, `.gitignore`, `pyproject.toml`, `requirements.txt`, `.streamlit/config.toml`, `supabase/config.jsonc`, `supabase/.gitignore` |
| Marcadores de diretório (`.gitkeep`) | 3 | `demo_data/.gitkeep`, `templates/.gitkeep`, `reports/.gitkeep` |
| Gerado automaticamente pelo Supabase CLI | 1 | `supabase/.branches/_current_branch` (ignorado por `supabase/.gitignore`) |

---

## 2. Problemas encontrados e duplicidades identificadas

### 2.1 Duplicidades de documentação na raiz (5 arquivos)
Comparação por tamanho e SHA-256 entre a raiz do projeto e `docs/architecture/`:

| Arquivo na raiz | Tamanho / SHA-256 (12 chars) | Equivalente em `docs/architecture/` | Tamanho / SHA-256 (12 chars) | Diagnóstico |
|---|---:|---|---:|---|
| `01-inventario-base-receita-federal.md` | `31.571 B` / `9492a7b0237c` | `docs/architecture/01-inventario-base-receita-federal.md` | `31.571 B` / `9492a7b0237c` | **Cópia idêntica** |
| `02-geracao-validacao-sqlite.md` | `12.277 B` / `e7fcd5fdb463` | `docs/architecture/02-geracao-validacao-sqlite.md` | `12.277 B` / `e7fcd5fdb463` | **Cópia idêntica** |
| **`03-arquitetura-supabase-postgresql.md`** | **`6.788 B` / `d5d53c441302`** | **`docs/architecture/03-arquitetura-supabase-postgresql.md`** | **`8.954 B` / `75051346dc96`** | **DIVERGENTE — raiz está DESATUALIZADA** (anterior à aprovação da Alternativa B e à validação Etapa 3B) |
| `04-modelagem-rtc-reference.md` | `11.094 B` / `8decc1f6b63c` | `docs/architecture/04-modelagem-rtc-reference.md` | `11.094 B` / `8decc1f6b63c` | **Cópia idêntica** |
| `05-especificacao-etl.md` | `5.330 B` / `1bb663d01339` | `docs/architecture/05-especificacao-etl.md` | `5.330 B` / `1bb663d01339` | **Cópia idêntica** |

> **Alerta crítico:** **Nunca** mover ou sobrescrever `docs/architecture/03-arquitetura-supabase-postgresql.md` com o arquivo da raiz. A versão oficial e atualizada já reside em `docs/architecture/`.

### 2.2 Outras pequenas inconsistências identificadas
1. **`README.md` desatualizado:** descreve apenas a conclusão das Etapas 0 e 1 (não reflete as Etapas 2A, 2B, 3, 3B e 3C nem o `supabase/`).
2. **`requirements.txt` e `pyproject.toml`:** ainda não declaram `psycopg[binary]>=3.2.0` e `openpyxl>=3.1.0` instalados no `.venv` na Etapa 3C.
3. **Caminho de gravação de `perf_results_3c.json`:** o teste `tests/integration/test_supabase_local_security_and_perf.py` grava o JSON em caminho absoluto externo (`scratch/perf_results_3c.json`) em vez de um diretório versionável de evidências dentro do projeto (`docs/test_evidence/`).
4. **Diretório `database/`:** não existe mais (removido na Etapa 3C para evitar duplicidade com `supabase/migrations/`), o que está correto e em conformidade com a regra de fonte única de migrations.

---

## 3. Classificação de arquivos temporários e evidências de teste

### 3.1 Diretórios gerados automaticamente dentro do projeto (todos ignorados pelo Git)
- `.venv/`, `.pytest_cache/`, `**/__pycache__/`, `src/rtc_control_tower.egg-info/`, `supabase/.temp/`, `supabase/.branches/` → **Temporários/regeneráveis (já bloqueados no `.gitignore`)**.

### 3.2 Artefatos no diretório externo `scratch/` da sessão (`C:\Users\Sandro\.gemini\antigravity\brain\8061ac05-5c1d-4ac8-8806-eced5e62af58\scratch\`)

| Arquivo | Tamanho | Classificação | Destino recomendado |
|---|---:|---|---|
| `perf_results_3c.json` | `2.428 B` | **3. Evidência de teste que deve ser preservada** | Copiar para `docs/test_evidence/perf_results_3c.json` (contém medições reais de 10/50/100 produtos, 2/5 concorrentes e pico `3,33 MB`, sem dados sensíveis). |
| `sqlite_validation.json` | `22.450 B` | **3. Evidência de teste que deve ser preservada** | Opcionalmente arquivar em `docs/test_evidence/sqlite_validation_1_7_3.json` (comprova validação empírica da Etapa 2B). |
| `schema_22_tables.json` | `54.646 B` | **3. Evidência técnica / dicionário bruto** | Manter em `scratch/` ou arquivar em `docs/test_evidence/` se desejado. |
| `flyway_analysis.json` | `124.159 B` | **4. Arquivo temporário regenerável** | Manter fora do repositório (resultados já consolidados em `01-inventario-base-receita-federal.md`). |
| `detailed_report.txt` | `50.850 B` | **4. Arquivo temporário regenerável** | Manter fora do repositório. |
| `inspect_flyway_sql.py`, `extract_details.py`, `validate_sqlite.py`, `measure_sqlite_space.py`, `inspect_22_tables.py`, `check_vals.py`, `print_22.py` | `645`–`12.611 B` | **4. Scripts auxiliares temporários regeneráveis** | Manter fora do repositório (não poluem `RTC-Control-Tower`). |
| `00_setup_supabase_stub.sql`, `99_test_rls_and_grants.sql` | `995` / `6.085 B` | **4. Scripts temporários de validação Etapa 3B** | Superados pelos testes reais em `tests/integration/test_supabase_local_security_and_perf.py`. |

---

## 4. Auditoria do `.gitignore` (`git check-ignore -v`)

Todos os caminhos sensíveis e temporários testados estão **corretamente bloqueados**:

| Caminho testado | Regra aplicada | Status |
|---|---|---|
| `.venv/` | `.gitignore:8:.venv/` | Bloqueado |
| `.env` / `.env.local` | `.gitignore:25:.env` / `:26:.env.*` | Bloqueado |
| `.streamlit/secrets.toml` | `.gitignore:28:.streamlit/secrets.toml` | Bloqueado |
| `calculadora-pro.db` | `.gitignore:37:*.db` | Bloqueado |
| `demo_data/cliente.csv` | `.gitignore:55:*.csv` | Bloqueado |
| `templates/cliente.xlsx` | `.gitignore:50:*.xlsx` | Bloqueado |
| `reports/relatorio_privado.xlsx` | `.gitignore:61:reports/*` | Bloqueado |
| `reports/perf_results_3c.json` | `.gitignore:61:reports/*` | Bloqueado |
| `supabase/.temp/` | `supabase/.gitignore:3:.temp` | Bloqueado |
| `supabase/.branches/_current_branch` | `supabase/.gitignore:2:.branches` | Bloqueado |
| `src/rtc_control_tower.egg-info/` | `.gitignore:14:*.egg-info/` | Bloqueado |

**Melhoria recomendada (quando autorizada):** adicionar `supabase/signing_keys.json` ao `.gitignore` raiz (arquivo de chaves JWT locais alertado em `supabase/config.jsonc`).

---

## 5. Auditoria do repositório Git

- **Repositório único:** `C:/Meus Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower` (branch `master`, `0` arquivos rastreados — nenhum commit realizado).
- **Isolamento do site Netlify:** confirmado (sem `.git` pai ou aninhado).
- **Fonte oficial da Receita e SQLite:** confirmados fora do repositório em `C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\calculadora-rtc-regime-regular\calculadora\db\calculadora-pro.db`.
- **Arquivos sensíveis rastreados:** `0`.

---

## 6. Estrutura final recomendada (apenas arquivos permanentes)

```text
RTC-Control-Tower/
|-- AGENTS.md                                      # governança permanente (preservar)
|-- PLANO_EXECUCAO_RTC_CONTROL_TOWER.md            # especificação mestre (preservar)
|-- PROMPT_INICIAL_ANTIGRAVITY.md                  # prompt inicial (preservar)
|-- README.md                                      # atualizar após autorização
|-- pyproject.toml                                 # atualizar deps após autorização
|-- requirements.txt                               # atualizar deps após autorização
|-- .gitignore                                     # adicionar supabase/signing_keys.json
|-- .env.example
|
|-- .streamlit/
|   `-- config.toml
|
|-- app/
|   `-- streamlit_app.py
|
|-- src/
|   `-- rtc_control_tower/
|       |-- __init__.py
|       |-- config/
|       |   |-- __init__.py
|       |   `-- settings.py
|       `-- security/
|           |-- __init__.py
|           |-- formula_guard.py
|           |-- turnstile.py
|           |-- visitor_session.py
|           `-- xlsx_guard.py
|
|-- data_engineering/
|   |-- __init__.py
|   |-- extraction/
|   |   |-- __init__.py
|   |   `-- sqlite_extractor.py
|   |-- transformation/
|   |   |-- __init__.py
|   |   `-- reference_transformer.py
|   `-- loading/
|       |-- __init__.py
|       `-- dry_run_loader.py
|
|-- supabase/
|   |-- .gitignore
|   |-- config.jsonc
|   `-- migrations/
|       |-- 20261202000100_create_rtc_reference.sql
|       |-- 20261202000200_create_rtc_app.sql
|       |-- 20261202000300_create_rtc_staging.sql
|       `-- 20261202000400_visitor_quota_and_controls.sql
|
|-- tests/
|   |-- __init__.py
|   |-- unit/
|   |   |-- __init__.py
|   |   |-- test_settings.py
|   |   `-- test_streamlit_app.py
|   |-- integration/
|   |   |-- __init__.py
|   |   |-- test_etl_dry_run.py
|   |   `-- test_supabase_local_security_and_perf.py
|   `-- security/
|       |-- __init__.py
|       `-- test_security_controls.py
|
|-- docs/
|   |-- adr/
|   |   `-- 0001-estrutura-inicial-e-repositorios.md
|   |-- architecture/
|   |   |-- 00-diagnostico-ambiente.md
|   |   |-- 01-inventario-base-receita-federal.md
|   |   |-- 02-geracao-validacao-sqlite.md
|   |   |-- 03-arquitetura-supabase-postgresql.md
|   |   |-- 04-modelagem-rtc-reference.md
|   |   |-- 05-especificacao-etl.md
|   |   |-- 06-validacao-supabase-local.md
|   |   |-- 07-seguranca-mvp-publico.md
|   |   `-- 08-fluxos-demo-e-visitante.md
|   |-- maintenance/
|   |   `-- 09-inventario-organizacao-arquivos.md
|   `-- test_evidence/                             # [NOVO — após autorização]
|       |-- perf_results_3c.json                   # evidência preservada da Etapa 3C
|       `-- sqlite_validation_1_7_3.json           # evidência preservada da Etapa 2B
|
|-- templates/
|   `-- .gitkeep
|-- demo_data/
|   `-- .gitkeep
`-- reports/
    `-- .gitkeep
```

---

## 7. Relação de movimentações e limpezas propostas *(aguardando autorização)*

1. **Remover 5 cópias duplicadas da raiz** (preservando integralmente as versões oficiais já existentes em `docs/architecture/`):
   - `01-inventario-base-receita-federal.md` *(idêntico)*
   - `02-geracao-validacao-sqlite.md` *(idêntico)*
   - `03-arquitetura-supabase-postgresql.md` *(desatualizado na raiz; preservar `docs/architecture/03-arquitetura-supabase-postgresql.md`)*
   - `04-modelagem-rtc-reference.md` *(idêntico)*
   - `05-especificacao-etl.md` *(idêntico)*
2. **Preservar evidências de teste no projeto:** criar `docs/test_evidence/` e copiar `perf_results_3c.json` (e opcionalmente `sqlite_validation.json` como `sqlite_validation_1_7_3.json`) do diretório `scratch/`.
3. **Atualizar referências técnicas:**
   - Ajustar `tests/integration/test_supabase_local_security_and_perf.py` para gravar `perf_results_3c.json` em `docs/test_evidence/perf_results_3c.json`.
   - Adicionar `supabase/signing_keys.json` ao `.gitignore`.
   - Sincronizar `requirements.txt`, `pyproject.toml` (`psycopg[binary]`, `openpyxl`) e `README.md` com o estado real pós-Etapa 3C.

---

## 8. Arquivos que devem ser preservados sem alteração

- `AGENTS.md`, `PLANO_EXECUCAO_RTC_CONTROL_TOWER.md`, `PROMPT_INICIAL_ANTIGRAVITY.md`.
- Todos os 9 documentos em `docs/architecture/00..08-*.md` e `docs/adr/0001-estrutura-inicial-e-repositorios.md`.
- Todas as 4 migrations oficiais em `supabase/migrations/`.
- Todos os módulos em `app/`, `src/rtc_control_tower/`, `data_engineering/` e `tests/`.
- Evidências de validação (`perf_results_3c.json` e `sqlite_validation.json`).

---

## 9. Registro de execução da reorganização (concluída em 02/12/2026)

### 9.1 Ações efetivamente realizadas
1. **Exclusão das 4 cópias idênticas na raiz** (após conferência SHA-256 1:1 com `docs/architecture/`):
   - `01-inventario-base-receita-federal.md` (`9492A7B0237CC10A8C71FB99C7655B8B14DC43F359D47BBE71715E062DA48489`)
   - `02-geracao-validacao-sqlite.md` (`E7FCD5FDB463AB9CCD1FC76A42E43776AD5F31232E22CD6A623EB5EF4BB1438B`)
   - `04-modelagem-rtc-reference.md` (`8DECC1F6B63CAECE18C762E5F4292A57329FECDD43E5695C24A851A0A6B63E97`)
   - `05-especificacao-etl.md` (`1BB663D0133996A40C12486F5131B226F0608C7917F5915C9983DFA9AA0DFCC8`)
2. **Arquivamento seguro da versão obsoleta do documento 03:**
   - Movido `03-arquitetura-supabase-postgresql.md` (raiz) → `docs/maintenance/archive/03-arquitetura-supabase-postgresql-obsoleta.md` (SHA-256 preservado: `D5D53C441302C38BEA0CAE953F74D5B6DAF1BE38A3DB07BCF37E739230154452`).
   - Preservado sem alteração `docs/architecture/03-arquitetura-supabase-postgresql.md` (SHA-256: `75051346DC9689A8116B088FA8AC1F3A3D6EFDD869305B069CFAF8DE43EC5291`).
3. **Preservação das evidências sanitizadas (zero credenciais/tokens detectados; originais mantidos no scratch):**
   - `docs/test_evidence/perf_results_3c.json` (`2.428 B`, SHA-256 inicial `85C765F76F7F8E17E2BBD1C65959CC992F58067DB23577A8A42B0CFE6B5BC4D8`, posteriormente regravado pelo `pytest`)
   - `docs/test_evidence/sqlite_validation_1_7_3.json` (`22.450 B`, SHA-256 `EE6DCAE47CE243636738B208CDE7DB9C6980CB18495B2326CED37B5E3302B3F7`)
4. **Atualizações de código, configuração e documentação:**
   - `tests/integration/test_supabase_local_security_and_perf.py`: destino de `perf_results_3c.json` alterado para caminho relativo (`Path(__file__).resolve().parents[2] / "docs" / "test_evidence" / "perf_results_3c.json"`) com `mkdir(parents=True, exist_ok=True)`.
   - `.gitignore`: adicionada proteção para `supabase/signing_keys.json`; confirmado que `docs/test_evidence/*.json` não são bloqueados.
   - `pyproject.toml` e `requirements.txt`: sincronizados com `streamlit`, `python-dotenv`, `psycopg[binary]`, `openpyxl` (execução) e `pytest` (dev/testes).
   - `README.md`: atualizado com arquitetura atual, separação de ambientes, comandos locais e localização dos documentos/evidências/SQLite externo.

### 9.2 Ações deliberadamente NÃO executadas (conforme restrições)
- Nenhum `git add`, `git commit`, `git push` ou `git pull`.
- Nenhuma operação no Supabase remoto ou reset do Supabase local.
- Nenhuma alteração nos 3 documentos originais de governança (`AGENTS.md`, `PLANO_EXECUCAO_RTC_CONTROL_TOWER.md`, `PROMPT_INICIAL_ANTIGRAVITY.md`), nos 9 documentos de `docs/architecture/`, no site Netlify ou no repositório/SQLite externo da Receita (`calculadora-pro.db` verificado intacto com SHA-256 `2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52`).

### 9.3 Resultados dos testes finais pós-reorganização
- `pip check`: **`No broken requirements found.`**
- Verificação de importação de todos os módulos (`rtc_control_tower.*`, `data_engineering.*`): **`IMPORTS_OK`**
- `pytest -v`: **`30 passed in 5.42s`** (`0` falhas, `0` skips; regravação de `docs/test_evidence/perf_results_3c.json` validada)
- `git check-ignore -v`: todos os 12 caminhos sensíveis bloqueados (incluindo `supabase/signing_keys.json`); `docs/test_evidence/*.json` liberados (`exit code 1`)
- Streamlit local (`app/streamlit_app.py`, porta `8503`): **`HEALTH_OK=True` (`'ok'`)**
