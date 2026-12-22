# RTC Control Tower — Tax.Tech

> **Auditoria cadastral e inteligência tributária para a Reforma Tributária do Consumo (IBS / CBS / IS — LC 214/2025)**  
> Desenvolvido por **Darlan Sandro** • Artigo completo: **[darlansandro.com.br/projeto_rtc_control_tower-pt.html](https://darlansandro.com.br/projeto_rtc_control_tower-pt.html)** • App ao vivo: **[rtc-control-tower.streamlit.app](https://rtc-control-tower.streamlit.app)**

---

## Visão Geral

O **RTC Control Tower** é uma aplicação web de auditoria cadastral voltada à preparação de empresas brasileiras para a **Reforma Tributária do Consumo (LC 214/2025)**.

Diferente de conversores simplistas de NCM para `cClassTrib`, o sistema cruza os dados cadastrais dos produtos com a **base oficial versionada da Receita Federal (`calculadora-rtc-regime-regular`, release `1.7.3`)**, avalia condições legais (como finalidade do produto, exceções de NCM, anexos e precedência do art. 7º-A) e entrega ao analista fiscal um **relatório Excel executivo e auditável de 7 abas**.

### Por que o NCM isolado não basta?
Um mesmo código NCM pode abranger produtos com tratamentos tributários completamente distintos conforme sua finalidade:
- **Arroz para alimentação humana (`10063021`):** enquadrável na Cesta Básica Nacional (`200003`, Anexo I — redução de 100%).
- **Arroz para cães e gatos (`10063021`):** excluído da Cesta Básica (Anexo I é restrito à alimentação humana) e excluído do Anexo IX (item 19 exclui animais domésticos), exigindo revisão para tributação integral (`000001`).

---

## Principais Funcionalidades

- **Base Oficial Receita Federal `1.7.3` Reconciliada:**
  - Pipeline ETL determinístico com carga versionada e reconciliação canônica integral (`22/22` tabelas, `25.062` registros) em PostgreSQL/Supabase (`rtc_reference`).
- **Motor Determinístico de Auditoria (IBS/CBS/IS):**
  - Reproduz a crítica técnica oficial `A/E/S` (`NcmAplicavelService.criticar()`), resolve `CST IBS/CBS`, `cClassTrib conferido`, `% redução`, `Enquadramento` e `Anexo/item`.
  - Classifica automaticamente cada divergência por **Impacto Tributário** (*Oportunidade de Redução*, *Ampliação de Benefício* ou *Risco Fiscal — Benefício Indevido*).
- **Relatório Excel Executivo de 7 Abas:**
  1. `Produtos` — espelho integral dos itens enviados + `Finalidade` + `cClassTrib_IVA_Sugerido` e `Observacao_Conferencia` com codificação por cores.
  2. `Resumo` — quadro geral, distribuição por `cClassTrib conferido`, de-para `arquivo → conferido` e rastreabilidade normativa (commit e SHA-256 da fonte oficial).
  3. `Conferência` — visão completa (`cClassTrib no arquivo`, `CST IBS/CBS`, `cClassTrib conferido`, `% redução`, `Enquadramento`, `Anexo/item`, `Resultado`, `Status`, `Observação`).
  4. `Alterados` — itens divergentes com classificação de `Impacto Tributário`.
  5. `Revisar` — fila de validação humana com `cClassTrib proposto` e `O que conferir`.
  6. `Inconsistências do arquivo` — detecção automática de **EAN repetido**, **NCM inválido/ausente** e linhas rejeitadas.
  7. `Fundamentação` — lastro jurídico oficial da LC 214/2025 e base Receita Federal `1.7.3`.
- **Segurança & Arquitetura SaaS (PostgreSQL / Supabase):**
  - Isolamento por `tenant_id` e Row Level Security (RLS) por papel (`viewer`, `analyst`, `admin`) no schema `rtc_app`.
  - Proteção de upload contra macros VBA, links externos, *zip bomb* e assinatura binária falsificada (`xlsx_guard.py`).
  - Proteção contra *formula injection* (`=`, `+`, `-`, `@`) na exportação Excel (`formula_guard.py`).
  - Cota atômica diária no banco (no fuso horário configurado no banco) e modo **Demonstração Pública** com 24 produtos sintéticos/anonimizados.

---

## Stack Tecnológica

- **Linguagem & UI:** Python 3.11+, Streamlit (identidade visual *Tax.Tech*), Pandas, OpenPyXL
- **Banco de Dados & Auth:** PostgreSQL / Supabase (schemas isolados `rtc_reference`, `rtc_app`, `rtc_staging`, RLS, Auth por convite)
- **Qualidade & Testes:** Pytest (`100` testes automatizados — unitários, integração, segurança, RLS e Streamlit `AppTest`)

---

## Como Executar Localmente

```bash
# 1. Criar e ativar ambiente virtual
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependências
pip install -e ".[dev]"

# 3. Configurar variáveis de ambiente (.env baseado em .env.example)
cp .env.example .env

# 4. Executar a aplicação Streamlit
streamlit run app/streamlit_app.py

# 5. Executar a suíte completa de testes
pytest -v
```

---

## Estrutura do Projeto

```text
RTC-Control-Tower/
├── .streamlit/              # Tema visual Tax.Tech (config.toml)
├── app/                     # Entrada da interface Streamlit (streamlit_app.py)
├── data_engineering/        # ETL, carga versionada e reconciliador canônico RFB 1.7.3
├── demo_data/               # Dataset sintético/anonimizado da Demonstração Pública (24 itens)
├── docs/                    # Documentação de arquitetura, regras tributárias e QA
├── src/rtc_control_tower/   # Pacote principal (engine, tax_audit, ingestion, reporting, security, auth, ui)
├── supabase/migrations/     # Migrations SQL versionadas (rtc_reference, rtc_app, rtc_staging)
├── templates/               # Modelo oficial de importação Excel (.xlsx)
└── tests/                   # Suíte automatizada (unit, integration, security)
```

---

## Escopo Público × Local Studio (Privado)

- **Neste repositório (aberto):** núcleo web completo em Streamlit, pipeline ETL e reconciliador canônico da base oficial RFB `1.7.3`, migrations PostgreSQL/Supabase com RLS multi-tenant, motor determinístico de auditoria, exportador Excel de 7 abas e suíte de testes automatizados.
- **Local Studio Desktop (privado / consultoria, 100% offline):** aplicação desktop voltada a catálogos extensos (até `100.000` itens) sem envio de dados comerciais à nuvem, incorporando leitura acelerada (`Calamine`/`XlsxWriter`), atualização automatizada da base RFB, conectores somente leitura para ERPs em SQL Server e camada de Machine Learning offline em GPU (**Laya Multilingual + TF-IDF + Regressão Logística Multinomial**, subordinada à trava fiscal determinística da RFB `1.7.3`) com ciclo incremental *Human-in-the-Loop*. Por envolver conectores de ERP e modelos calibrados sob privacidade LGPD, essa camada permanece em ambiente local privado.

---

## Contato & Portfólio

- **Artigo completo do projeto:** [darlansandro.com.br/projeto_rtc_control_tower-pt.html](https://darlansandro.com.br/projeto_rtc_control_tower-pt.html)
- **Demonstração Web gratuita (Streamlit):** [rtc-control-tower.streamlit.app](https://rtc-control-tower.streamlit.app)
- **E-mail:** `darlansandro@hotmail.com` | `gestcontabil@hotmail.com`
