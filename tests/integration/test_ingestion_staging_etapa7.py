"""Testes de integração da Etapa 7 — staging em rtc_staging e promoção idempotente em rtc_app."""

from __future__ import annotations

import uuid

import psycopg
import pytest

from rtc_control_tower.ingestion import (
    cleanup_expired_staging_rows,
    generate_import_template_bytes,
    parse_and_validate_upload,
    stage_and_promote_import,
)

LOCAL_DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"


def _local_pg_available() -> bool:
    try:
        with psycopg.connect(LOCAL_DB_URL, connect_timeout=2) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                return True
    except psycopg.Error:
        return False


pytestmark = pytest.mark.skipif(
    not _local_pg_available(),
    reason="PostgreSQL local (127.0.0.1:54322) não está acessível.",
)


def test_stage_and_promote_xlsx_and_csv_with_idempotency() -> None:
    """Carrega template XLSX e arquivo CSV em rtc_staging e promove atomicamente para rtc_app."""
    org_id = str(uuid.uuid4())
    user_id = str(uuid.uuid4())

    with psycopg.connect(LOCAL_DB_URL, autocommit=False) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO rtc_app.organizations (id, legal_name, tax_regime) VALUES (%s, 'Org Etapa 7', 'regime_regular')",
                (org_id,),
            )

        # 1. Importação XLSX (template oficial)
        xlsx_bytes = generate_import_template_bytes()
        preview_xlsx = parse_and_validate_upload("RTC_Control_Tower_Modelo_Importacao.xlsx", xlsx_bytes)
        res1 = stage_and_promote_import(
            conn, tenant_id=org_id, uploaded_by=user_id, preview=preview_xlsx
        )
        assert res1.idempotent_replay is False
        assert res1.staged_rows == 2
        assert res1.promoted_products == 2
        assert res1.promoted_import_rows == 2
        assert res1.rejected_rows == 0

        # 2. Reenvio idêntico do mesmo arquivo XLSX -> idempotent_replay sem duplicar linhas
        res1_replay = stage_and_promote_import(
            conn, tenant_id=org_id, uploaded_by=user_id, preview=preview_xlsx
        )
        assert res1_replay.idempotent_replay is True
        assert res1_replay.import_id == res1.import_id

        # 3. Importação CSV atualizando produto 0001 e inserindo novo 0003 (com linha duplicada rejeitada)
        csv_bytes = (
            "COD_PRODUTO;DESCRICAO_PRODUTO;NCM;UNIDADE_MEDIDA;FINALIDADE_PRODUTO;CST_ICMS;ALIQUOTA_ICMS\n"
            "0001;ARROZ TIPO 1 ATUALIZADO;10063021;pct;ALIMENTACAO_HUMANA;00;18,00\n"
            "0003;CAFE TORRADO 500G;;un;ALIMENTACAO_HUMANA;;\n"
            "0003;CAFE DUPLICADO;;un;ALIMENTACAO_HUMANA;;\n"
        ).encode("utf-8-sig")
        preview_csv = parse_and_validate_upload("lote_csv.csv", csv_bytes)
        res2 = stage_and_promote_import(
            conn, tenant_id=org_id, uploaded_by=user_id, preview=preview_csv
        )
        assert res2.idempotent_replay is False
        assert res2.staged_rows == 3
        assert res2.promoted_products == 2
        assert res2.promoted_import_rows == 3
        assert res2.rejected_rows == 1

        with conn.cursor() as cur:
            # Confere produtos promovidos com zeros à esquerda e unidade normalizada
            cur.execute(
                """
                SELECT cod_produto_original, descricao_original, unidade_medida_normalizada, finalidade_produto
                FROM rtc_app.products
                WHERE tenant_id = %s
                ORDER BY cod_produto_original
                """,
                (org_id,),
            )
            prods = cur.fetchall()
            assert [p[0] for p in prods] == ["0001", "0002", "0003"]
            assert prods[0][1] == "ARROZ TIPO 1 ATUALIZADO"
            assert prods[0][2] == "PCT"
            assert prods[2][2] == "UN"

            # Confere group_b_payload preservado em import_rows
            cur.execute(
                """
                SELECT row_number, group_b_payload, validation_status
                FROM rtc_app.import_rows
                WHERE import_id = %s
                ORDER BY row_number
                """,
                (res2.import_id,),
            )
            irows = cur.fetchall()
            assert len(irows) == 3
            assert irows[0][1] == {"CST_ICMS": "00", "ALIQUOTA_ICMS": "18,00"}
            assert irows[2][2] == "error"

            # Simula expiração de staging apenas desta importação e valida cleanup_expired_staging_rows
            cur.execute(
                "UPDATE rtc_staging.import_raw_rows SET expires_at = NOW() - INTERVAL '1 hour' WHERE import_id = %s",
                (res1.import_id,),
            )
            deleted = cleanup_expired_staging_rows(conn)
            assert deleted >= 2

        conn.rollback()  # Limpa tudo sem poluir o banco local
