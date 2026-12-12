# Diagnóstico do Ambiente — Etapa 0

**Data do diagnóstico:** 30/11/2026  
**Diretório do projeto:** `C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Control-Tower`

## 1. Ferramentas e versões verificadas

| Componente | Versão / Estado verificado | Observação |
|---|---|---|
| Sistema operacional | Microsoft Windows NT `10.0.26300.0` | Windows 11 |
| PowerShell | `5.1.26100.10068` | Disponível |
| Python (sistema) | `Python 3.13.0` (64-bit) | Compatível com Streamlit atual |
| Ambiente virtual local | `.venv/` (`Python 3.13.0`, `pip 26.3`) | Pré-existente; reutilizado sem recriação |
| Git | `git version 2.45.1.windows.1` | Repositório isolado inicializado localmente via `git init` |
| Java | `OpenJDK 17.0.18` (Eclipse Adoptium) + path Java 8 | **Pendência para Etapa 2:** Calculadora RTC exige **Java 25** |
| VS Code | `1.148.0` | CLI `code` disponível |

## 2. Isolamento de repositórios

- Verificado com `git rev-parse --show-toplevel` antes do `git init` que o diretório do RTC Control Tower não pertence a nenhum repositório Git pai.
- Confirmado isolamento em relação ao repositório do site/portfólio publicado na Netlify.
- Nenhuma modificação foi feita no site/portfólio.

## 3. Registro de infraestrutura Supabase (somente documentação)

Conforme diagnóstico prévio registrado em `PLANO_EXECUCAO_RTC_CONTROL_TOWER.md` (sem acesso remoto nesta etapa):
- Plano informado: Supabase Free (500 MB por projeto na data de referência).
- Uso atual informado no banco existente: `19 MB` (`postgres`).
- Decisão de projeto dedicado ou uso controlado de schemas (`rtc_reference`, `rtc_app`, `rtc_staging`) permanece para a **Etapa 3**, após medição real do SQLite oficial na **Etapa 2**.

## 4. Pendências registradas para etapas futuras

1. Instalar **Java 25** antes da Etapa 2 para gerar `calculadora-pro.db` via Maven Wrapper / Flyway da Receita Federal.
2. Definir diretório externo ao repositório RTC para clonar o repositório oficial da Receita Federal na Etapa 2.
3. Confirmar no painel Supabase, na Etapa 3, a disponibilidade de vaga para projeto dedicado ao RTC.
