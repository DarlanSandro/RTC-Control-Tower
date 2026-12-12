"""Testes da interface Streamlit (Etapa 13) via streamlit.testing.v1.AppTest."""

from __future__ import annotations

from pathlib import Path

import psycopg
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[2] / "app" / "streamlit_app.py"
LOCAL_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"


def _local_pg_available() -> bool:
    try:
        with psycopg.connect(LOCAL_DB_URL, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                return True
    except psycopg.Error:
        return False


def test_streamlit_app_renders_demo_and_pilot_without_anonymous_upload() -> None:
    """App carrega sem erros, exibe aviso sintético na demo e não expõe upload anônimo."""
    at = AppTest.from_file(str(APP_PATH), default_timeout=15)
    at.run()

    assert not at.exception
    assert len(at.title) == 1
    assert "RTC Control Tower" in at.title[0].value
    assert any("24 produtos conferidos" in info.value for info in at.info)
    assert any("darlansandro@hotmail.com" in info.value and "gestcontabil@hotmail.com" in info.value for info in at.info)
    # Sem autenticação piloto, nenhum file_uploader deve estar acessível anonimamente
    assert len(at.get("file_uploader")) == 0


def test_streamlit_public_demo_executes_real_audit_and_renders_results() -> None:
    """Clicar no botão da demonstração pública executa auditoria real 1.7.3 e exibe resultados."""
    if not _local_pg_available():
        return

    at = AppTest.from_file(str(APP_PATH), default_timeout=25)
    at.run()
    assert not at.exception

    btn = at.button(key="btn_run_demo")
    btn.click().run(timeout=25)

    assert not at.exception
    assert any("sintéticos/anonimizados" in w.value for w in at.warning)
    # Métricas exibem 24 produtos analisados
    metric_values = {m.label: m.value for m in at.metric}
    assert metric_values.get("Produtos Analisados") == "24"
