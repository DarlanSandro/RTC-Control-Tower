# Especificação do Processo ETL (`rtc_reference`) — Etapa 3

**Projeto:** RTC Control Tower  
**Módulos Python:** `data_engineering/extraction/`, `data_engineering/transformation/`, `data_engineering/loading/`  
**Modo implementado nesta etapa:** **Dry-run local** (sem conexão ao Supabase e sem alterações remotas).

---

## 1. Fluxo do pipeline ETL

```text
calculadora-pro.db (somente leitura ?mode=ro)
        |
        v
[1. Extraction]  data_engineering/extraction/sqlite_extractor.py
  - Valida existência, SHA-256, tamanho em bytes
  - Executa PRAGMA integrity_check e PRAGMA foreign_key_check
  - Confirma presença das 22 tabelas selecionadas
  - Extrai registros respeitando ordem topológica de FKs
        |
        v
[2. Transformation]  data_engineering/transformation/reference_transformer.py
  - Mapeia colunas SQLite (UPPER_CASE) -> PostgreSQL (snake_case)
  - Converte REAL -> Decimal(str(valor)) (zero erro de float)
  - Normaliza datas ('YYYY-MM-DD' e 'YYYY-MM-DDTHH:MM:SS') -> datetime.date
  - Normaliza VRBD_DATA -> timestamp ISO + preserva vrbd_data_raw
  - Converte flags booleanas (0/1) preservando NULLs originais
  - Valida PKs únicas (CLTR_ID, nunca CLTR_CD) e FKs internas entre as 22 tabelas
        |
        v
[3. Loading (Dry-Run)]  data_engineering/loading/dry_run_loader.py
  - Verifica idempotência por sqlite_sha256 (se já carregada e ativa -> noop_idempotent)
  - Monta plano de carga transacional (UPSERT por PK + registro em reference_releases)
  - Valida contagens esperadas vs transformadas e gera registro de reference_sync_logs
  - Não abre conexão de rede nem altera bancos remotos
```

---

## 2. Ordem topológica obrigatória de carga (respeitando FKs)

1. `tributo`, `situacao_tributaria`, `tomador_especifico`, `anexo`, `ncm`, `fundamentacao_legal`, `tratamento_tributario`, `grupo_dfe`, `uf`, `versao_base_dado` *(tabelas raiz sem FK)*
2. `tributo_situacao_tributaria`, `classificacao_tributaria`, `tipo_dfe`, `aliquota_referencia`, `municipio` *(dependem do nível 1)*
3. `ncm_aplicavel`, `fundamentacao_classificacao`, `tratamento_classificacao`, `percentual_reducao`, `tipo_dfe_classificacao`, `aliquota_ad_valorem` *(dependem do nível 2)*
4. `excecao_ncm_aplicavel` *(depende de `ncm_aplicavel`)*

---

## 3. Estratégia de idempotência e versionamento

- **Chave natural de versão:** `sqlite_sha256` (hash SHA-256 do arquivo `calculadora-pro.db`), associada a `source_tag` (`1.7.3`) e `source_commit_sha` (`354241487cc78173aa4836084b4a29c4da29d353`).
- **Re-execução da mesma versão:** antes de gravar dados, o loader consulta `rtc_reference.reference_releases` por `sqlite_sha256`. Se a versão já existir com `status = 'active'`, o ETL retorna **`noop_idempotent`** sem duplicar linhas e registra o evento em `rtc_reference.reference_sync_logs`.
- **Atualização para nova release (ex.: `1.7.4`):**
  1. Insere registro em `rtc_staging.reference_load_batches` e valida contagens/FKs.
  2. Executa carga transacional em `rtc_reference` com `INSERT ... ON CONFLICT (<pk>) DO UPDATE` e remoção controlada de registros excluídos na nova release (respeitando ordem inversa de FKs).
  3. Marca a release anterior como `superseded` (`is_active = FALSE`) e ativa a nova release (`status = 'active'`, `is_active = TRUE`) na mesma transação.
  4. Grava o resultado completo em `rtc_reference.reference_sync_logs`.

---

## 4. Testes planejados e implementados

Em [tests/integration/test_etl_dry_run.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/tests/integration/test_etl_dry_run.py):
1. **Extração e integridade do SQLite oficial (`1.7.3`):** confirma 22 tabelas, `25.062` registros totais, `integrity_check = ok` e `foreign_key_check = 0`.
2. **Transformação de precisão decimal:** valida que `0.365` e `3.285` em `aliquota_ad_valorem` e `30.0`/`60.0` em `percentual_reducao` resultam em `Decimal` exato sem ruído binário.
3. **Preservação de `NULL` e datas especiais:** confirma `37` valores `NULL` para Imposto Seletivo em `aliquota_ad_valorem`, normalização de `1986-12-31T00:00:00` em `municipio`, e preservação de `cltr_id` (sem exigir unicidade de `cltr_cd`).
4. **Validação referencial em memória:** comprova que todas as FKs entre as 22 tabelas transformadas fecham com 0 órfãos.
5. **Idempotência no dry-run:** primeira execução produz `status = 'dry_run_ready'` (`25.062` registros planejados); segunda execução com o mesmo `sqlite_sha256` retorna `outcome = 'noop_idempotent'` com `0` registros duplicados.
6. **Teste com SQLite sintético (`tmp_path`):** garante que a suíte roda mesmo em ambientes CI sem o arquivo oficial clonado.

---

## 5. Riscos identificados no ETL

- **Mudança de schema em futuras releases da Receita:** o extrator valida a lista exata de colunas esperadas e interrompe a carga com erro explícito se houver coluna nova ou removida, evitando truncamento silencioso.
- **Exclusões em releases futuras (como `V0038` e `V0073`):** um simples `UPSERT` não remove registros deletados pela Receita; por isso a promoção real (Etapa 5) deverá reconciliar exclusões dentro da mesma transação.
- **Conexão remota prematura:** bloqueada por design nesta etapa; o módulo `dry_run_loader.py` não importa driver PostgreSQL nem lê credenciais Supabase.
