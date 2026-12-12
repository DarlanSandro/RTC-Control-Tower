"""Persistência transacional e idempotente da Etapa 7 (rtc_staging -> rtc_app)."""

from __future__ import annotations

import json
import uuid

import psycopg

from rtc_control_tower.ingestion.models import ImportPersistenceResult, ImportPreviewResult


def stage_and_promote_import(
    conn: psycopg.Connection,
    *,
    tenant_id: str,
    uploaded_by: str,
    preview: ImportPreviewResult,
    establishment_id: str | None = None,
) -> ImportPersistenceResult:
    """Carrega linhas em rtc_staging.import_raw_rows e promove linhas aceitas para rtc_app.

    Idempotente por (tenant_id, file_sha256) quando já existir importação 'confirmed':
    retorna o import_id existente sem duplicar linhas em import_rows ou staging.
    """
    if not preview.can_confirm:
        raise ValueError("Não há linhas aceitas para confirmar a importação.")

    with conn.cursor() as cur:
        # 1. Verifica idempotência de importação já confirmada para o mesmo tenant e SHA-256
        cur.execute(
            """
            SELECT id, accepted_rows, rejected_rows
            FROM rtc_app.imports
            WHERE tenant_id = %s
              AND file_sha256 = %s
              AND status = 'confirmed'
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (tenant_id, preview.file_sha256),
        )
        existing = cur.fetchone()
        if existing is not None:
            return ImportPersistenceResult(
                import_id=str(existing[0]),
                tenant_id=tenant_id,
                file_sha256=preview.file_sha256,
                staged_rows=0,
                promoted_products=int(existing[1]),
                promoted_import_rows=int(existing[1]) + int(existing[2]),
                rejected_rows=int(existing[2]),
                idempotent_replay=True,
            )

        # 2. Cria registro em rtc_app.imports
        import_id = str(uuid.uuid4())
        cur.execute(
            """
            INSERT INTO rtc_app.imports (
                id, tenant_id, uploaded_by, file_name, file_ext,
                file_size_bytes, file_sha256, template_version,
                total_rows, accepted_rows, rejected_rows, status
            ) VALUES (
                %s, %s, %s, %s, %s,
                %s, %s, %s,
                %s, %s, %s, 'confirmed'
            )
            """,
            (
                import_id,
                tenant_id,
                uploaded_by,
                preview.file_name,
                preview.file_ext,
                preview.file_size_bytes,
                preview.file_sha256,
                preview.template_version,
                preview.total_rows,
                len(preview.accepted_rows),
                len(preview.rejected_rows),
            ),
        )

        # 3. Carga temporária em rtc_staging.import_raw_rows (expires_at = NOW() + 24h)
        staged_count = 0
        for row in preview.rows:
            cur.execute(
                """
                INSERT INTO rtc_staging.import_raw_rows (
                    tenant_id, import_id, row_number, raw_data
                ) VALUES (%s, %s, %s, %s::jsonb)
                """,
                (
                    tenant_id,
                    import_id,
                    row.row_number,
                    json.dumps(row.raw_payload, ensure_ascii=False),
                ),
            )
            staged_count += 1

        # 4. Promoção das linhas aceitas para rtc_app.products e registro completo em rtc_app.import_rows
        promoted_products = 0
        promoted_import_rows = 0

        for row in preview.rows:
            product_id: str | None = None
            if row.is_accepted:
                cur.execute(
                    """
                    INSERT INTO rtc_app.products (
                        tenant_id, establishment_id,
                        cod_produto_original, descricao_original, descricao_normalizada,
                        ncm_original, ncm_normalizado, cest_original, gtin_ean_original,
                        unidade_medida_original, unidade_medida_normalizada,
                        categoria, marca, origem_produto, finalidade_produto, is_active
                    ) VALUES (
                        %s, %s,
                        %s, %s, %s,
                        %s, %s, %s, %s,
                        %s, %s,
                        %s, %s, %s, %s, TRUE
                    )
                    ON CONFLICT (tenant_id, cod_produto_original)
                    DO UPDATE SET
                        establishment_id           = COALESCE(EXCLUDED.establishment_id, rtc_app.products.establishment_id),
                        descricao_original         = EXCLUDED.descricao_original,
                        descricao_normalizada      = EXCLUDED.descricao_normalizada,
                        ncm_original               = EXCLUDED.ncm_original,
                        ncm_normalizado            = EXCLUDED.ncm_normalizado,
                        cest_original              = EXCLUDED.cest_original,
                        gtin_ean_original          = EXCLUDED.gtin_ean_original,
                        unidade_medida_original    = EXCLUDED.unidade_medida_original,
                        unidade_medida_normalizada = EXCLUDED.unidade_medida_normalizada,
                        categoria                  = EXCLUDED.categoria,
                        marca                      = EXCLUDED.marca,
                        origem_produto             = EXCLUDED.origem_produto,
                        finalidade_produto         = EXCLUDED.finalidade_produto,
                        is_active                  = TRUE,
                        updated_at                 = NOW()
                    RETURNING id
                    """,
                    (
                        tenant_id,
                        establishment_id,
                        row.cod_produto_original,
                        row.descricao_original,
                        row.descricao_normalizada,
                        row.ncm_original,
                        row.ncm_normalizado,
                        row.cest_original,
                        row.gtin_ean_original,
                        row.unidade_medida_original,
                        row.unidade_medida_normalizada,
                        row.categoria,
                        row.marca,
                        row.origem_produto,
                        row.finalidade_normalizada,
                    ),
                )
                product_id = str(cur.fetchone()[0])
                promoted_products += 1

            cur.execute(
                """
                INSERT INTO rtc_app.import_rows (
                    tenant_id, import_id, row_number, product_id,
                    raw_payload, group_b_payload, validation_status, validation_messages
                ) VALUES (
                    %s, %s, %s, %s,
                    %s::jsonb, %s::jsonb, %s, %s::jsonb
                )
                """,
                (
                    tenant_id,
                    import_id,
                    row.row_number,
                    product_id,
                    json.dumps(row.raw_payload, ensure_ascii=False),
                    json.dumps(row.group_b_payload, ensure_ascii=False)
                    if row.group_b_payload
                    else None,
                    row.validation_status,
                    json.dumps([i.to_dict() for i in row.issues], ensure_ascii=False),
                ),
            )
            promoted_import_rows += 1

    return ImportPersistenceResult(
        import_id=import_id,
        tenant_id=tenant_id,
        file_sha256=preview.file_sha256,
        staged_rows=staged_count,
        promoted_products=promoted_products,
        promoted_import_rows=promoted_import_rows,
        rejected_rows=len(preview.rejected_rows),
        idempotent_replay=False,
    )


def cleanup_expired_staging_rows(conn: psycopg.Connection) -> int:
    """Remove somente registros já expirados (expires_at < NOW()) de rtc_staging.import_raw_rows."""
    with conn.cursor() as cur:
        cur.execute("DELETE FROM rtc_staging.import_raw_rows WHERE expires_at < NOW()")
        return cur.rowcount or 0
