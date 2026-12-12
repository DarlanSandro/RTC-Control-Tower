# ADR 0001 — Estrutura Inicial, Empacotamento e Isolamento de Repositórios

**Status:** Aprovado  
**Data:** 30/11/2026  
**Etapas relacionadas:** Etapa 0 e Etapa 1

## Contexto

O RTC Control Tower precisa evoluir em etapas controladas, mantendo separação clara entre interface Streamlit, configuração, futuras regras tributárias, ETL e testes, sem misturar histórico Git com o site institucional publicado na Netlify nem expor dados confidenciais ou bancos oficiais.

## Decisões

1. **Repositório independente:** o projeto reside em `C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Control-Tower`, com repositório Git próprio inicializado localmente, completamente separado do repositório do site Netlify.
2. **Layout `src/` com `pyproject.toml`:** o código Python do pacote reside em `src/rtc_control_tower/`, empacotado via `pyproject.toml` (`setuptools`) e instalado em modo editável (`pip install -e .`) no `.venv` existente (Python 3.13.0). Isso garante importações consistentes entre Streamlit (`app/streamlit_app.py`) e `pytest`.
3. **Dependências mínimas:** na Etapa 1 foram instaladas apenas `streamlit`, `python-dotenv` e `pytest`, evitando dependências prematuras antes das etapas correspondentes.
4. **Política restritiva de `.gitignore`:** bloqueio global para `.env`, `.streamlit/secrets.toml`, bancos SQLite (`*.db`, `*.sqlite*`), planilhas (`*.xlsx`, `*.xls`, `*.xlsm`, `*.csv`), relatórios em `reports/` e diretórios temporários, sem exceções genéricas para pastas de dados (`demo_data/` ou `templates/`). Qualquer arquivo sintético ou modelo público futuro só poderá ser liberado nominalmente após revisão.
5. **Repositório da Receita externo:** o código-fonte e o SQLite oficial da Calculadora RTC permanecerão fora deste repositório.

## Consequências

- Facilita manutenção modular e testes reproduzíveis desde o início.
- Reduz risco de vazamento acidental de dados de clientes, credenciais ou artefatos binários pesados no Git.
- Mantém compatibilidade com futura publicação no Streamlit Community Cloud (`requirements.txt` + `app/streamlit_app.py`).
