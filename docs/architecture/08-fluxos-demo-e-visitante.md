# Fluxos do MVP Público: Demonstração e Visitante — Etapa 3C

**Projeto:** RTC Control Tower  
**Objetivo do MVP:** Aplicação funcional para demonstração no portfólio (Netlify) e divulgação no LinkedIn, com precisão tributária determinística e entrega principal em planilha Excel.

---

## 1. Modalidade A — Demonstração Pública (sem cadastro, sem upload)

```text
Visitante (Portfólio Netlify)
   |  [Botão "Acessar RTC Control Tower" — abre nova aba *.streamlit.app]
   v
Tela "Modo Demonstração"
   |-- Base sintética fixa embutida (até 100 produtos, sem dados reais)
   |-- Inclui obrigatoriamente:
   |     • Arroz alimentação humana × Arroz alimentação animal (mesmo NCM, destinações distintas)
   |     • NCMs distintos, benefícios, tratamentos diferentes, exceções (ex.: hortícolas/cogumelos)
   |     • Itens que exigem informação complementar e itens com dados insuficientes
   |-- Executa leitura da referência oficial (rtc_reference) somente pelo backend
   |-- Exibe indicadores: Validados | Pendentes | Divergentes (nunca falsa certeza)
   |-- Gera e libera download do Excel sanitizado (Formula Injection Guard)
   `-- Zero cadastro, zero login, zero upload, zero persistência de dados do visitante
```

---

## 2. Modalidade B — Visitante (sem cadastro visível, com upload XLSX controlado)

```text
Visitante escolhe "Testar com minha planilha (.xlsx)"
   |
   v
1. Verificação Cloudflare Turnstile (validação obrigatória no backend via siteverify)
   |
   v
2. Emissão/verificação de Token de Sessão Assinado (HMAC-SHA256, TTL 24h)
   |  (Alternativa B — sem criar usuário em auth.users compartilhado)
   v
3. Download do Modelo Excel (.xlsx) e Upload de 1 arquivo (.xlsx exclusivamente)
   |-- Validação em memória (xlsx_guard.py):
   |     • Extensão .xlsx + assinatura PK\x03\x04
   |     • <= 5 MB comprimido e <= 25 MB descompactado (anti-ZIP bomb)
   |     • Sem macros VBA, sem links externos, sem fórmulas executadas
   |     • <= 100 produtos válidos
   |-- Falha de validação NÃO consome cota diária
   v
4. Confirmação e Consumo Atômico de Cota no PostgreSQL
   |-- Chama rtc_app.consume_visitor_daily_quota(visitor_key_hash, idempotency_key, 2, 'America/Bahia')
   |-- Lock FOR UPDATE: máximo 2 análises confirmadas por visitante/dia
   |-- Mudança de dia regida pelo fuso America/Bahia (00:00 BRT)
   |-- Tentativas acima do limite são bloqueadas e contabilizadas em blocked_attempts
   v
5. Processamento em Memória + Consulta Determinística a rtc_reference (release 1.7.3)
   |-- Grok / IA desabilitada no MVP
   |-- Separação estrita: Validado | Pendente | Divergente (com fundamentação e vigência)
   v
6. Geração e Download do Relatório Excel Sanitizado (Formula Injection Guard)
   |-- Arquivo original, produtos e relatório descartados da memória ao fim da sessão
   `-- Zero armazenamento permanente em banco ou Supabase Storage
```

---

## 3. Resumo comparativo das modalidades do MVP

| Característica | Modalidade A — Demonstração | Modalidade B — Visitante | Modalidade Empresarial *(fora do MVP)* |
|---|---|---|---|
| Cadastro / Login visível | Não | Não | Sim (evolução futura) |
| Upload de planilha própria | Não | Sim (`.xlsx` exclusivo, até `5 MB`) | Sim |
| Limite de produtos | Até `100` (base sintética) | Até `100` por análise | A definir em fase futura |
| Limite diário | Sem cota de upload | **2 análises / visitante / dia** (`America/Bahia`) | Por contrato |
| CAPTCHA (Turnstile) | Não bloqueia acesso | Obrigatório (validado no backend) | Não aplicável |
| Persistência de dados comerciais | Nenhuma | Nenhuma (processamento em memória) | Multi-tenant com RLS (`rtc_app`) |
| IA (Grok) | Desabilitada | Desabilitada | Opcional futura |
| Entrega principal | Excel demonstrativo | Excel da análise do visitante | Excel + histórico |
