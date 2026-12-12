# Etapa 14 — Relatório de QA Final Pré-Publicação (RTC Control Tower)

Data de execução: `2026-12-12`  
Escopo auditado: **Versão Web MVP (Reforma Tributária — IBS/CBS/IS • Base Oficial Receita Federal 1.7.3)**

---

## 1. Checklist de Qualidade, Segurança e Prontidão

| Área | Verificação | Status | Evidência |
|---|---|---|---|
| **Base Oficial RFB 1.7.3** | Carga idempotente + reconciliação canônica integral (22/22 tabelas, 25.062 linhas) | **APROVADO** | `test_canonical_reconciliation_official_1_7_3_matches_100_percent` |
| **Motor Determinístico** | Crítica A/E/S, condições por escopo, precedência art. 7º-A, Arroz humano × Arroz pet | **APROVADO** | Suítes 5C.1, 5C.2, 5C.2.1, 5C.2.2 e 5C.2.3 |
| **Segurança & RLS (6.1)** | `viewer` read-only, `analyst` operacional sem delete, `admin` isolado por tenant, cota global 3/dia (`America/Bahia`) | **APROVADO** | `test_operational_hardening_6_1.py` + `test_supabase_local_security_and_perf.py` |
| **Upload & Formula Guard** | Bloqueio de macros VBA, links externos, zip bomb, spoofed signature, >100 itens, formula injection (`=`, `+`, `-`, `@`) | **APROVADO** | `test_security_controls.py` + `test_excel_report_etapa9.py` |
| **Relatório Excel 7 Abas** | `dProd_Serv` (com `Finalidade`), `Resumo`, `Conferência`, `Alterados` (com `Impacto Tributário`), `Revisar`, `Inconsistências do arquivo` (EAN repetido + NCM inválido), `Fundamentação` | **APROVADO** | `20.253 bytes` gerados sobre os 24 itens da Demo |
| **Interface Streamlit (`Tax.Tech`)** | Tema `#07111F` / `#5EF2C2`, Demo 24 itens (sem `cClassTrib Atual` na prévia), Piloto 10 itens + ciência LGPD + e-mails de contato, sem upload anônimo | **APROVADO** | `test_streamlit_app.py` (`AppTest`) |
| **Higiene Git & Segredos** | 0 arquivos `.db`/`.sqlite`/`.pem`/`.key`/`secrets.toml` no repositório; 0 tokens/chaves hardcoded em `src/`, `app/`, `.streamlit/` | **APROVADO** | Varredura automatizada (0 ocorrências) |
| **Dependências Streamlit Cloud** | `requirements.txt` e `pyproject.toml` sincronizados (incluindo `pandas>=2.0.0`) + fallback `sys.path` para `src/` em `app/streamlit_app.py` | **APROVADO** | Validado em execução limpa |

---

## 2. Achados do QA e Correções Aplicadas nesta Etapa

1. **Dependência e importação no Streamlit Cloud:**
   - Adicionado `pandas>=2.0.0` em `pyproject.toml` e `requirements.txt`.
   - Adicionado fallback de `sys.path` para `src/` no topo de `app/streamlit_app.py` para evitar `ModuleNotFoundError` em deploys sem `pip install -e .`.
2. **Falsos positivos de Anexo IX (`200038`) e Absorventes (`200013`) detectados na inspeção dos 24 itens:**
   - `200038`/`515001` (Anexo IX — Insumos Agropecuários, art. 138) agora são excluídos para `FINALIDADE_PRODUTO = ALIMENTACAO_HUMANA` (ex.: Azeite de oliva `15092000` mantém `000001`) e não são atribuídos automaticamente a `OUTRA` (ex.: Inseticida doméstico `38089119` mantém `000001`).
   - `200013` (Absorventes higiênicos, art. 147 — 100%, sem vínculo em `NCM_APLICAVEL`) preservado com precedência sobre `200035` (60%) no NCM `96190000`.

---

## 3. Resultado Consolidado da Demo Pública (24 itens)

- **Conferem:** `18`
- **Alterados:** `5` (2 Oportunidades de Redução, 1 Ampliação de Benefício, 2 Riscos Fiscais)
- **Preenchidos (estavam em branco):** `1`
- **Marcados "Revisar":** `4`
- **Inconsistências do arquivo:** `1` (`0024` — NCM `00000000` inválido)

---

## 4. Suíte Automatizada Final

- Comando: `.\.venv\Scripts\python.exe -m pytest -v`
- Resultado: **100 passed, 0 failed, 0 errors**.

---

## 5. Pré-requisitos para a Etapa 15 (Publicação)

1. Criar/conectar repositório GitHub público (ex.: `darlansandro/RTC-Control-Tower`) e fazer push dos arquivos versionados (nenhum segredo ou banco `.db` será enviado).
2. Aplicar as 5 migrations (`supabase/migrations/*.sql`) no projeto Supabase remoto e carregar a release `1.7.3` em `rtc_reference`.
3. Configurar Secrets no **Streamlit Community Cloud** (`APP_DB_URL` ou `SUPABASE_DB_URL`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`) e apontar o app para `app/streamlit_app.py`.
4. Atualizar o botão CTA no site `darlansandro.com.br` (somente quando autorizado) para abrir a URL do Streamlit em nova aba.
