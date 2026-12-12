# Arquitetura de Segurança do MVP Público — Etapa 3C

**Projeto:** RTC Control Tower  
**Data:** 02/12/2026  
**Infraestrutura aprovada:** Alternativa B (projeto Supabase existente compartilhado, schemas `rtc_reference`, `rtc_app`, `rtc_staging`).

---

## 1. Comparação e decisão: Identificação de Visitantes (Modalidade B)

| Critério | Alternativa A — Supabase Auth Anônimo (`is_anonymous`) | Alternativa B — Sessão de Visitante Controlada pelo Backend *(Recomendada)* |
|---|---|---|
| **Impacto no projeto Supabase compartilhado** | **Alto risco.** Exige ativar `enable_anonymous_sign_ins` globalmente no projeto remoto; usuários anônimos recebem a role `authenticated` e podem acessar tabelas de **outras aplicações** do mesmo Supabase cujas policies RLS não filtrem `is_anonymous = false`. | **Zero impacto** nas configurações globais de Auth, SMTP, provedores ou nas demais aplicações existentes. |
| **Poluição de `auth.users` e retenção** | Cria linhas permanentes em `auth.users` compartilhado; limpeza exige rastreamento rigoroso em `anon_visitor_registry` para nunca apagar usuários de outros apps. | Não cria nenhum registro em `auth.users`. Sessões expiradas em `rtc_app.visitor_sessions` são removidas isoladamente por `expires_at < NOW()`. |
| **Segurança contra falsificação** | JWT assinado pelo GoTrue. | Token HMAC-SHA256 assinado no backend (`visitor_session.py`) + verificação backend de Cloudflare Turnstile + cota atômica no PostgreSQL (`visitor_usage_daily`). |
| **Compatibilidade com Streamlit Community Cloud** | Requer persistir/renovar JWT no navegador ou estado de sessão. | Nativa no backend Python do Streamlit, com cookie/token assinado e verificação em servidor. |
| **Resistência a abuso** | Depende de CAPTCHA + rate limit do Auth. | Turnstile validado no backend + cota atômica de 2 análises/dia (`America/Bahia`) + limite de 5 MB e 100 produtos + descarte imediato em memória. |

### Decisão recomendada
Adotar a **Alternativa B (Sessão temporária de visitante controlada pelo backend com HMAC-SHA256 + Cloudflare Turnstile + `rtc_app.visitor_usage_daily`)** para o MVP público no projeto Supabase compartilhado.  
*(A Alternativa A foi validada tecnicamente no Supabase local apenas para comprovar que nossas funções RLS rejeitam `is_anonymous = true`, mas **não** é recomendada no projeto remoto compartilhado devido ao risco de impacto sobre outros apps.)*

---

## 2. Arquitetura de acesso aos dados pela aplicação Streamlit

| Critério | Opção A — Supabase Data API (PostgREST) + JWT | Opção B — Conexão PostgreSQL pelo Backend com Role Restrita *(Recomendada para o MVP)* |
|---|---|---|
| **Exposição de schemas** | Exige expor `rtc_app` e/ou `rtc_reference` na Data API pública. | **Zero exposição adicional na Data API** (`rtc_staging`, `rtc_reference` e `rtc_app` permanecem fora do PostgREST público no MVP). |
| **Menor privilégio** | Depende de roles `anon`/`authenticated` compartilhadas com outros apps. | Role PostgreSQL dedicada exclusiva do backend RTC (ex.: `rtc_backend_mvp`) com `SELECT` apenas em `rtc_reference` e `EXECUTE` apenas na função atômica `rtc_app.consume_visitor_daily_quota` — **sem acesso a schemas de outros clientes** e **sem usar `service_role` para consultas comuns**. |
| **Segurança de credenciais** | `ANON_KEY` no app; risco de abuso direto à API REST por terceiros. | Credencial restrita mantida exclusivamente em Streamlit Secrets no servidor; nunca enviada ao navegador. |

**Recomendação:** adotar **Opção B (conexão PostgreSQL pelo backend Streamlit com role dedicada de menor privilégio)** para o MVP público (Demonstração + Visitante), mantendo `rtc_staging`, `rtc_reference` e `rtc_app` fora da Data API pública. Na futura fase empresarial com login de clientes, o modelo RLS já validado em `rtc_app` poderá ser ativado com JWTs individuais.

---

## 3. Cloudflare Turnstile (CAPTCHA backend)

Implementado em [turnstile.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/src/rtc_control_tower/security/turnstile.py) e validado em [test_security_controls.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/tests/security/test_security_controls.py) com as **chaves oficiais de teste da Cloudflare** contra `https://challenges.cloudflare.com/turnstile/v0/siteverify`:
- Chave `1x0000000000000000000000000000000AA` → `verified` (`success = True`)
- Chave `2x0000000000000000000000000000000AA` → `rejected` (`success = False`)
- Chave `3x0000000000000000000000000000000AA` → `expired_or_reused` (`timeout-or-duplicate`)
- Token ausente → `missing_token`
- Falha de rede/timeout → `communication_error` (fail-closed)
- **Escopo:** aplicado somente ao fluxo visitante do RTC Control Tower (nunca bloqueia o portfólio principal na Netlify).

---

## 4. Segurança de arquivos XLSX (entrada) e Formula Injection (saída)

### 4.1 Entrada XLSX ([xlsx_guard.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/src/rtc_control_tower/security/xlsx_guard.py))
- Aceita **exclusivamente `.xlsx`** em memória (sem gravação em disco ou Supabase Storage).
- Testes automatizados aprovados rejeitando: `.xls`, `.xlsm`, `.csv`, `.exe`, assinatura binária falsa (`MZ...`), arquivo > `5 MB`, macro VBA embarcada (`xl/vbaProject.bin`), links externos (`xl/externalLinks/` e `TargetMode="External"`), ZIP bomb (> `25 MB` descompactado) e > `100` produtos.
- Fórmulas importadas nunca são executadas; descrições nunca são renderizadas como HTML/JS nem enviadas como instruções para IA.

### 4.2 Saída Excel ([formula_guard.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/src/rtc_control_tower/security/formula_guard.py))
- Neutraliza todos os valores textuais iniciados por `=`, `+`, `-`, `@`, **inclusive precedidos por espaços ou caracteres de controle** (`\t`, `\r`, `\n`, `0x00`–`0x20`), prefixando com apóstrofo `'` e formatando códigos como texto (`@`).
- Validado com 7 payloads maliciosos sintéticos em `pytest`.

---

## 5. Política de limpeza, retenção e riscos remanescentes

- **Dados comerciais de visitantes:** mantidos exclusivamente em memória durante a requisição; descartados ao encerrar o processamento (zero persistência de planilhas, produtos ou relatórios).
- **Sessões e cotas (`visitor_sessions`, `visitor_usage_daily`, `visitor_quota_events`):** sem armazenamento de IP bruto; limpeza periódica de registros expirados (`expires_at < NOW()` ou `usage_date < CURRENT_DATE - INTERVAL '30 days'`).
- **Pendências antes da publicação remota:**
  1. Criar a role dedicada `rtc_backend_mvp` com menor privilégio antes da carga remota.
  2. Configurar chaves definitivas do Cloudflare Turnstile em Streamlit Secrets (fora do Git).
  3. Validar carga completa da release `1.7.3` (`25.062` registros) no `rtc_reference` com medição real de espaço no PostgreSQL.
  4. Revisar e aprovar as migrations em `supabase/migrations/` antes de qualquer aplicação remota.
