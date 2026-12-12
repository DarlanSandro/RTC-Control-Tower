# Inventário e Análise da Fonte Oficial da Receita Federal — Etapa 2A

**Projeto:** RTC Control Tower  
**Etapa:** 2A — Inventário estático da fonte oficial (sem execução de Flyway e sem geração de SQLite)  
**Data da análise:** 30/11/2026  

> **Nota metodológica:** Esta análise foi realizada exclusivamente por inspeção estática do código-fonte e dos scripts SQL oficiais clonados em diretório externo ao repositório do RTC Control Tower. Nenhum arquivo oficial foi modificado, o Java 25 não foi instalado e o banco SQLite ainda não foi gerado (atividade reservada à Etapa 2B).

---

## 1. Identificação da fonte oficial

| Atributo | Valor verificado |
|---|---|
| **Repositório oficial** | `https://github.com/ReceitaFederal/calculadora-rtc-regime-regular` |
| **Diretório local externo** | `C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\calculadora-rtc-regime-regular` |
| **Branch principal observada** | `main` (`0d4b073da96db8d015e50736d1552bbc7623224e` — Merge PR #25 em `2026-11-26 20:01:47 -0300`) |
| **Tag de release oficial fixada** | `1.7.3` |
| **Commit completo da release `1.7.3`** | `354241487cc78173aa4836084b4a29c4da29d353` (`2026-11-26 22:58:06 +0000` — `release: calculadora-rtc-regime-regular 1.7.3`) |
| **Diferença de árvore (`main` vs `1.7.3`)** | Nenhuma (`git diff main 1.7.3 --stat` vazio); geração da base fixada exclusivamente na tag `1.7.3` |
| **Script baseline principal** | `flyway/sql/criacao/B0001__sistema_tributario_completo.sql` |
| **SHA-256 do B0001** | `E2C17A2AC4D73BD114368F431DD8649DDC4FCC9D6A75587758B4616FFE452E35` |
| **Tamanho do B0001** | `2.299.664` bytes (~`2,19 MB`), `42.788` linhas |
| **Total de arquivos SQL em `flyway/sql/`** | `76` arquivos (`B0001`, `beforeMigrate`, `afterMigrate` e `V0002` a `V0074`), totalizando `5.109.430` bytes (`4,87 MB`) |
| **Stack oficial da Calculadora** | Java 25, Spring Boot `4.1.2`, SQLite embarcado, Flyway, Springdoc OpenAPI `3.2.0` |

---

## 2. Configurações de geração do banco (`flyway-pro.conf` e callbacks)

### 2.1 `flyway/flyway-pro.conf`
```properties
flyway.user=
flyway.password=
flyway.baselineOnMigrate = true
flyway.url=jdbc:sqlite:file:./calculadora/db/calculadora-pro.db?date_class=TEXT&foreign_keys=ON
flyway.locations=filesystem:./flyway/sql
flyway.mixed=true
```
- O banco gerado é `./calculadora/db/calculadora-pro.db`, com datas armazenadas como `TEXT` (`yyyy-MM-dd`) e `foreign_keys=ON`.
- Em `src/main/resources/application-offline.yml`, a API offline abre o banco em modo somente leitura (`mode=ro&date_class=TEXT&date_string_format=yyyy-MM-dd`).

### 2.2 `flyway/sql/criacao/beforeMigrate.sql`
Executado uma única vez no início do `flyway:migrate`, fora de transação:
- Define `PRAGMA encoding = 'UTF-8'`, `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = DELETE` (sem `-wal`/`-shm`, adequado para distribuição `mode=ro`), `PRAGMA page_size = 4096`, `PRAGMA recursive_triggers = ON` e `PRAGMA case_sensitive_like = OFF`.
- Documenta que o `B0001` desliga `foreign_keys` no início e religa ao final, vigorando para `V0002` em diante.

### 2.3 `flyway/sql/criacao/afterMigrate.sql`
Executado ao final de todas as migrações. **Impacto crítico no schema e nos dados:**
1. **Recria `ALIQUOTA_AD_REM` e `ALIQUOTA_AD_VALOREM`** removendo `NOT NULL` de `AARE_VALOR` e `AADV_VALOR`.
2. **Zera para `NULL` todas as alíquotas de Imposto Seletivo (`TBTO_ID = 1`)** em `ALIQUOTA_AD_REM` e `ALIQUOTA_AD_VALOREM`.
3. Cria **35 índices compostos de vigência** (`INICIO_VIGENCIA, FIM_VIGENCIA`) nas principais tabelas.
4. Executa `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, `ANALYZE` e `PRAGMA optimize`.

---

## 3. Histórico completo das migrações Flyway (`B0001` e `V0002`–`V0074`)

O `B0001__sistema_tributario_completo.sql` cria **36 tabelas** iniciais. As **73 migrações posteriores** (`V0002` a `V0074`) criam mais **20 tabelas** (total de **56 tabelas** no schema final), adicionam colunas críticas em `CLASSIFICACAO_TRIBUTARIA`, `SITUACAO_TRIBUTARIA`, `TRATAMENTO_TRIBUTARIO`, `TIPO_DFE`, `MUNICIPIO` e `ALIQUOTA_AD_VALOREM`, e realizam inclusões, atualizações e **exclusões massivas** (como 787 linhas em `NCM_APLICAVEL` na `V0038`).

| Versão | Arquivo | Finalidade principal |
|---|---|---|
| `B0001` | `B0001__sistema_tributario_completo.sql` | Baseline inicial: cria 36 tabelas e carrega NCM (15.141), MUNICIPIO (5.570), NCM_APLICAVEL (1.761), NBS (1.237), ANEXO (821), CLASSIFICACAO_TRIBUTARIA (168) e demais tabelas base. |
| `V0002` | `V0002__update_tratamento_tributario_campo_ajuste.sql` | Atualiza `TRTR_IN_POSSUI_AJUSTE` em `TRATAMENTO_TRIBUTARIO`. |
| `V0003` | `V0003__municipio_exterior.sql` | Insere município especial `9999999` (`EXTERIOR`, UF `99`) em `MUNICIPIO`. |
| `V0004` | `V0004__ncm_aplicavel_imposto_seletivo.sql` | Carga de NCMs aplicáveis ao Imposto Seletivo em `NCM_APLICAVEL`. |
| `V0005` | `V0005__nbs_aplicavel_imposto_seletivo.sql` | Carga de NBSs aplicáveis ao Imposto Seletivo em `NBS_APLICAVEL`. |
| `V0006` | `V0006__vigencia_retroativa.sql` | **Sem efeito em produção:** todos os `UPDATE` de vigência para `2025-01-01` foram comentados (movidos para `afterMigrate-nonpro.sql`, fora do repo público). |
| `V0007` | `V0007__manutencao.sql` | Manutenção de registros em `NCM_APLICAVEL`, `EXCECAO_NCM_APLICAVEL` e `NBS_APLICAVEL`. |
| `V0008` | `V0008__correcao_fk_nbs_aplicavel.sql` | Correção de FKs em `NBS_APLICAVEL`. |
| `V0009` | `V0009__aliquota_uniforme_setorial.sql` | Adiciona `AADV_CLTR_ID` em `ALIQUOTA_AD_VALOREM` e `TRTR_IN_POSSUI_MONOFASIA` em `TRATAMENTO_TRIBUTARIO`; carrega alíquotas setoriais. |
| `V0010` | `V0010__estrutura_carga_tabelas_dfe.sql` | Cria e carrega `TIPO_DFE` e `TIPO_DFE_CLASSIFICACAO`. |
| `V0011` | `V0011__nova_tabela_cclasstrib_portal_03_10_2025.sql` | Grande atualização de `cClassTrib` (03/10/2025): adiciona 7 colunas indicadoras em `CLASSIFICACAO_TRIBUTARIA` e 7 em `SITUACAO_TRIBUTARIA`; recria `TRATAMENTO_TRIBUTARIO`; atualiza reduções e vínculos. |
| `V0012` | `V0012__tratamento_tributario_monofasia.sql` | Novos tratamentos tributários para monofasia e fundamentações. |
| `V0013` | `V0013__nova_tabela_cclasstrib_portal_19_ou_24_11_2025.sql` | Atualização de `cClassTrib` (nov/2025), fundamentações, reduções e vínculos DF-e. |
| `V0014` | `V0014__desativacao_monofasia_correcao_nomenclatura_200020.sql` | Desativa monofasia e corrige nomenclatura da classificação `200020`. |
| `V0015` | `V0015__exclusao_aliquotas_padrao_ficticias.sql` | Remove os 2 registros fictícios de `ALIQUOTA_PADRAO` (`ALPA_ID IN (1, 2)`). |
| `V0016` | `V0016__ajuste_colunas_sem_tipo_definido_na_criacao.sql` | Tipifica corretamente (`INTEGER NOT NULL DEFAULT 0 CHECK (IN (0, 1))` / `TEXT`) as colunas criadas sem tipo explícito na `V0011`. |
| `V0017` | `V0017__nova_tabela_cclasstrib_portal_12_ou_15_12_2025.sql` | Atualização da tabela `cClassTrib` (dez/2025). |
| `V0018` | `V0018__aliquotas_fixas_ligadas_a_cclasstrib.sql` | Alíquotas fixas ligadas a `CLASSIFICACAO_TRIBUTARIA` em `ALIQUOTA_AD_VALOREM`. |
| `V0019` | `V0019__estrutura_carga_tabelas_redutor_transferencia.sql` | Cria e carrega `REDUTOR_COMPRA_GOVERNAMENTAL` e `TRANSFERENCIA_CBS_ENTE_GOV`. |
| `V0020` | `V0020__estrutura_carga_tabelas_IndOP_IBSCBS_LC116_CLASSIF_NBS_INDOP_LC.sql` | Cria e carrega `INDICADOR_OPERACAO_IBS_CBS`, `LISTA_SERVICOS_LC_116` e `CLASSIF_NBS_INDOP_LC`. |
| `V0021` | `V0021__criacao_indices.sql` | Criação de índices adicionais de consulta. |
| `V0022` | `V0022__ajustes_campos_booleanos.sql` | Recria colunas booleanas `CNIL_IN_PS_ONEROSA` e `CNIL_IN_ADQ_EXTERIOR` em `CLASSIF_NBS_INDOP_LC`. |
| `V0023` | `V0023__inclusao_redutor_compra_gov_2026.sql` | Inclui redutor de compra governamental com valor zero para 2026. |
| `V0024` | `V0024__atualizacao_cindop.sql` | Adiciona `IOIC_TIPO_OPERACAO` e `IOIC_CD_LOCAL_FORNECIMENTO_DFE` em `INDICADOR_OPERACAO_IBS_CBS`. |
| `V0025` | `V0025__ajustes_classif_nbs_indop_lc.sql` | Ajustes em `CLASSIF_NBS_INDOP_LC`. |
| `V0026` | `V0026__inclusao_cltr_data_atualizacao.sql` | Adiciona `CLTR_DATA_ATUALIZACAO` em `CLASSIFICACAO_TRIBUTARIA`. |
| `V0027`–`V0029` | `V0027` / `V0028` / `V0029__nova_tabela_cclasstrib_parte_1..3.sql` | Inclusão e atualização de `cClassTrib` (jan/2026), fundamentações, reduções e vínculos DF-e. |
| `V0030` | `V0030__atualizacao_cindop_para_pk_fk_ck.sql` | Recria `INDICADOR_OPERACAO_IBS_CBS` e `CLASSIF_NBS_INDOP_LC` com ajustes de PK, FK e CHECK. |
| `V0031` | `V0031__atualizacoes_tratamento_tributario.sql` | Atualizações em `TRATAMENTO_TRIBUTARIO` e `CLASSIFICACAO_TRIBUTARIA`. |
| `V0032`–`V0033` | `V0032` / `V0033__nova_tabela_cclasstrib_15_04_2026.sql` | Atualização de `cClassTrib` (15/04/2026) e ajustes de vínculos/município. |
| `V0034` | `V0034__correcao_duplicata_classif_nbs_indop_lc_125041100.sql` | Remove duplicata na `CLASSIF_NBS_INDOP_LC` para NBS `1.2504.11.00`. |
| `V0035`–`V0036` | `V0035` / `V0036__...cclasstrib_23_06_2026.sql` | Inclusões (`V0035`) e alterações (`V0036`) da tabela `cClassTrib` publicada em 23/06/2026. |
| `V0037` | `V0037__inclusao_aliquotas_fixas_mais_ajustes_excecao_ncm_aplicavel.sql` | Novas alíquotas fixas e tentativa de fechar vigência de `EXCECAO_NCM_APLICAVEL` (posteriormente corrigida na `V0073`). |
| `V0038` | `V0038__deleta_registros_ncm_nbs_aplicavel.sql` | **Deleta 787 registros** em `NCM_APLICAVEL` (`200006`, `200009` e `200012` deixam de ter NCM aplicável). |
| `V0039` | `V0039__inserir_extinguir_ncm.sql` | Inclui 20 novos NCMs e extingue 5 NCMs em `NCM`. |
| `V0040` | `V0040__atualizacao_lista_servicos_lc116.sql` | Atualiza `LISTA_SERVICOS_LC_116`. |
| `V0041` | `V0041__adiciona_local_ocorrencia_anexo_vii.sql` | Adiciona `IOIC_CD_LOCAL_INCIDENCIA` em `INDICADOR_OPERACAO_IBS_CBS`. |
| `V0042` | `V0042__atualizacao_anexo_viii_nfse.sql` | Grande atualização (828 KB) da `CLASSIF_NBS_INDOP_LC` com vigências do Anexo VIII NFS-e. |
| `V0043` | `V0043__ajustes_vigencia_cindop.sql` | Postergação #1 de vigências em `CLASSIF_NBS_INDOP_LC` e `INDICADOR_OPERACAO_IBS_CBS`. |
| `V0044` | `V0044__grupo_dfe.sql` | Cria e carrega `GRUPO_DFE` e adiciona FK `TPDF_GRDF_ID` em `TIPO_DFE`. |
| `V0045`–`V0046` | `V0045` / `V0046__...atores.sql` | Cria e carrega `GRUPO_ATOR`, `ATOR`, `ATOR_CLASSIFICACAO` e `ATOR_CLASSIFICACAO_FUNDAMENTACAO`. |
| `V0047` | `V0047__tipo_receita_bruta_sn.sql` | Adiciona `CLTR_TPRBSN` em `CLASSIFICACAO_TRIBUTARIA` (Simples Nacional). |
| `V0048` | `V0048__tipo_dfe_classificacao_dir_duimp.sql` | Vínculos de `DIR` e `Duimp` em `TIPO_DFE_CLASSIFICACAO` e correção de `NFAg`/`NFGas`. |
| `V0049`–`V0051` | `V0049` / `V0050` / `V0051__...simples_nacional.sql` | Cria e carrega 6 tabelas exclusivas do cálculo do Simples Nacional (NT 2026.005 / NTs 2026.003). |
| `V0052` | `V0052__exclusao_cclasstrib.sql` | Exclui `cClassTrib` `000011` e suas dependências. |
| `V0053` | `V0053__ajustes_aliquotas.sql` | Remove vigências > `2026-12-31` de CBS/IBS em `ALIQUOTA_REFERENCIA` e `ALIQUOTA_AD_VALOREM`; fixa `FIM_VIGENCIA = '2026-12-31'`. |
| `V0054` | `V0054__ajustes_vigencia_cindop.sql` | Postergação #2 de vigências `cIndOp`. |
| `V0055` | `V0055__desabilitacao_8xx.sql` | Desabilita classificações `8xx` para implementação futura. |
| `V0056` | `V0056__novas_aliquotas.sql` | Cria `TRTR_ID = 43` (**"Alíquota fixa fictícia"**) para `221001` e ajusta alíquotas de serviços financeiros (`010001`/`010002`) para 2026. |
| `V0057` | `V0057__remocao_aliquotas_monofasia.sql` | Remove alíquotas de monofasia. |
| `V0058` | `V0058__ajustes_vigencia_cindop.sql` | Postergação #3 de vigências `cIndOp` (out → nov/2026). |
| `V0059` | `V0059__habilitacao_820.sql` | Habilita operação `820` para NFS-e (`TRTR_ID = 32`). |
| `V0060` | `V0060__inclusao_local_imovel_bice.sql` | Amplia domínio de `IOIC_CD_LOCAL_FORNECIMENTO_DFE` (`1..29`) e inclui local imóvel BICE. |
| `V0061` | `V0061__atualizacao_classif_nbs_indop_lc_vigencia_novembro.sql` | Grande atualização (411 KB) de `CLASSIF_NBS_INDOP_LC` e inclusão do serviço `99.05.01` em `LISTA_SERVICOS_LC_116`. |
| `V0062` | `V0062__nova_tabela_cclasstrib_01_10_2026.sql` | Atualização `cClassTrib` conforme IT 2025.002 v.1.70 (01/10/2026). |
| `V0063` | `V0063__novas_colunas_cclasstrib_gpbiodiferenca_tpdoacao.sql` | Adiciona `CLTR_IND_GPBIODIFERENCA` e `CLTR_TPDOACAO` em `CLASSIFICACAO_TRIBUTARIA`. |
| `V0064` | `V0064__correcao_cindop_100301.sql` | Inclui classificação omitida para `cIndOp = 100301` em `CLASSIF_NBS_INDOP_LC`. |
| `V0065` | `V0065__ajustes_vigencia_cindop.sql` | Postergação #4 de vigências `cIndOp` (nov → dez/2026). |
| `V0066` | `V0066__exclusao_classif_nbs_indop_lc_3087.sql` | Exclui classificação indevida `CNIL_ID = 3087`. |
| `V0067` | `V0067__novas_colunas_tipo_dfe.sql` | Torna `TPDF_TIPO NOT NULL` e adiciona `TPDF_B_PERMITE_NCM_ZERO` e `TPDF_B_POSSUI_TRATAMENTO_CALCULADORA` em `TIPO_DFE`. |
| `V0068` | `V0068__corrige_fator_r_atividade_09.sql` | Corrige anexos Fator R da atividade 09 em `ATIVIDADE_SIMPLES_NACIONAL`. |
| `V0069` | `V0069__atualizacao_municipios.sql` | Adiciona `MUNI_INICIO_VIGENCIA` e `MUNI_FIM_VIGENCIA` em `MUNICIPIO` e atualiza vigências IBGE (525 KB). |
| `V0070` | `V0070__atualizacao_vigencia_ncm.sql` | Atualiza descrições e vigências de `NCM` conforme Classif (inclui `85181020`). |
| `V0071` | `V0071__calculo_simples_nacional_nfe_nfse.sql` | Cria/recria tabelas de parametrização do Simples Nacional (NF-e e NFS-e). |
| `V0072` | `V0072__atualizacao_nbs.sql` | Atualiza `NBS` conforme `nbs2-0.csv` (MDIC). |
| `V0073` | `V0073__nova_tabela_cclasstrib_30_10_2026.sql` | Atualiza `410003`, `410026`, `410999` (IT 2025.002 v.1.71) e **remove `ENCM_ID = 67` (`07108000` na `200014`)**. |
| `V0074` | `V0074__ajustes_vigencia_cindop.sql` | Postergação #5 de vigências `cIndOp` (`2026-11-30` → `2026-12-06`; `2026-12-01` → `2026-12-07`). |

---

## 4. Inventário completo das 56 tabelas

*(Total geral confirmado programaticamente: `17 + 18 + 10 + 3 + 8 = 56` tabelas.)*

### 4.1 Classificação tributária, NCM, NBS e fundamentação (17 tabelas)
| Tabela | Origem | Inserts B0001 | Inserts V* | Comandos DELETE V* | Relevância para `rtc_reference` |
|---|---|---:|---:|---:|---|
| `NCM` | B0001 | 15.141 | 21 | 0 | **Essencial (Fase 1)** |
| `NCM_APLICAVEL` | B0001 | 1.761 | 398 | 787 | **Essencial (Fase 1)** |
| `EXCECAO_NCM_APLICAVEL` | B0001 | 70 | 6 | 1 | **Essencial (Fase 1)** |
| `CLASSIFICACAO_TRIBUTARIA` | B0001 | 168 | 35 | 1 | **Essencial (Fase 1)** |
| `SITUACAO_TRIBUTARIA` | B0001 | 33 | 0 | 8 | **Essencial (Fase 1)** |
| `TRIBUTO` | B0001 | 4 | 0 | 0 | **Essencial (Fase 1)** |
| `TRIBUTO_SITUACAO_TRIBUTARIA` | B0001 | 85 | 0 | 24 | **Essencial (Fase 1)** |
| `ANEXO` | B0001 | 821 | 0 | 0 | **Essencial (Fase 1)** |
| `FUNDAMENTACAO_LEGAL` | B0001 | 168 | 35 | 1 | **Essencial (Fase 1)** |
| `FUNDAMENTACAO_CLASSIFICACAO` | B0001 | 168 | 35 | 1 | **Essencial (Fase 1)** |
| `TRATAMENTO_TRIBUTARIO` | B0001 | 32 | 43 | 0 | **Essencial (Fase 1)** |
| `TRATAMENTO_CLASSIFICACAO` | B0001 | 168 | 35 | 1 | **Essencial (Fase 1)** |
| `PERCENTUAL_REDUCAO` | B0001 | 102 | 417 | 0 | **Essencial (Fase 1)** |
| `TOMADOR_ESPECIFICO` | B0001 | 6 | 0 | 0 | **Essencial (Fase 1)** (FK de `CLASSIFICACAO_TRIBUTARIA`) |
| `NBS` | B0001 | 1.237 | 0 | 0 | Fase 2 (serviços) |
| `NBS_APLICAVEL` | B0001 | 112 | 7 | 1 | Fase 2 (serviços) |
| `EXCECAO_NBS_APLICAVEL` | B0001 | 0 | 0 | 0 | Fase 2 (serviços) |

### 4.2 Alíquotas, redutores e unidades (18 tabelas)
`ALIQUOTA_REFERENCIA` (24 ins / 1 del), `ALIQUOTA_AD_VALOREM` (38+33 ins / 20 del), `ALIQUOTA_AD_VALOREM_PRODUTO` (331 ins / 1 del), `ALIQUOTA_AD_VALOREM_SERVICO` (1 ins / 2 del), `EXCECAO_AD_VALOREM_PRODUTO` (1 ins / 1 del), `EXCECAO_AD_VALOREM_SERVICO` (0), `ALIQUOTA_AD_REM` (11 ins / 2 del), `ALIQUOTA_AD_REM_PRODUTO` (21 ins / 2 del), `ALIQUOTA_AD_REM_SERVICO` (0), `EXCECAO_AD_REM_PRODUTO` (0), `EXCECAO_AD_REM_SERVICO` (0), `ALIQUOTA_PADRAO` (2 ins / 1 del → 0 linhas), `UNIDADE_MEDIDA` (5), `REDUTOR` (0), `AJUSTE` (0), `APROPRIACAO_CREDITO_ADQUIRENTE` (0), `REDUTOR_COMPRA_GOVERNAMENTAL` (V0019, 2), `TRANSFERENCIA_CBS_ENTE_GOV` (V0019, 6).

### 4.3 Documentos fiscais, NFS-e / cIndOp e atores (10 tabelas)
`TIPO_DFE` (V0010, 18), `TIPO_DFE_CLASSIFICACAO` (V0010, 379 ins / 15 del), `GRUPO_DFE` (V0044, 5), `LISTA_SERVICOS_LC_116` (V0020, 255), `INDICADOR_OPERACAO_IBS_CBS` (V0020, 110), `CLASSIF_NBS_INDOP_LC` (V0020, 6.539 ins / 3 del), `GRUPO_ATOR` (V0045, 17), `ATOR` (V0045, 90), `ATOR_CLASSIFICACAO` (V0045, 146), `ATOR_CLASSIFICACAO_FUNDAMENTACAO` (V0045, 0).

### 4.4 Geografia e controle de versão (3 tabelas)
`UF` (28), `MUNICIPIO` (5.570+3), `VERSAO_BASE_DADO` (7+67).

### 4.5 Simples Nacional (8 tabelas — fora do escopo Regime Regular MVP)
`ATIVIDADE_SIMPLES_NACIONAL` (V0049, 15), `REGIME_APURACAO_SIMPLES_NACIONAL` (V0050/V0071, 5), `TIPO_DFE_ATIVIDADE_SIMPLES_NACIONAL` (V0050, 29), `TIPO_DFE_CALCULO_SIMPLES_NACIONAL` (V0050, 8), `TIPO_RECEITA_BRUTA_SIMPLES_NACIONAL` (V0050, 14), `TRANSICAO_ALIQUOTA_COMPRA_GOV_SIMPLES_NACIONAL` (V0050, 6), `ENQUADRAMENTO_REGIME_SIMPLES_NACIONAL` (V0071, 11), `SITUACAO_ISS_PAR_ALIQUOTA_SIMPLES_NACIONAL` (V0071, 10).

---

## 5. Dicionário de dados — tabelas prioritárias e dependências (estado final pós-V0074)

### 5.1 `NCM`
- **PK:** `NCM_CD` (`TEXT NOT NULL`)
- **FKs:** nenhuma
- **Colunas:** `NCM_CD`, `NCM_DESCRICAO` (`TEXT NOT NULL`), `NCM_INICIO_VIGENCIA` (`TEXT NOT NULL`), `NCM_FIM_VIGENCIA` (`TEXT NULL`).

### 5.2 `NCM_APLICAVEL`
- **PK:** `NCMA_ID` (`INTEGER NOT NULL`)
- **FKs:** `NCMA_CLTR_ID -> CLASSIFICACAO_TRIBUTARIA(CLTR_ID)`, `NCMA_ANXO_ID -> ANEXO(ANXO_ID)`
- **Colunas:** `NCMA_ID`, `NCMA_NCM_CD` (`TEXT NOT NULL` — **sem FK para `NCM`**, pois aceita prefixos de 2 a 8 dígitos), `NCMA_CLTR_ID`, `NCMA_ANXO_ID` (`INTEGER NULL`), `NCMA_INICIO_VIGENCIA`, `NCMA_FIM_VIGENCIA`.

### 5.3 `EXCECAO_NCM_APLICAVEL`
- **PK:** `ENCM_ID` (`INTEGER NOT NULL`)
- **FKs:** `ENCM_NCMA_ID -> NCM_APLICAVEL(NCMA_ID)`
- **Colunas:** `ENCM_ID`, `ENCM_NCM_CD` (`TEXT NOT NULL` — também aceita prefixos, ex.: `07095`), `ENCM_NCMA_ID`, `ENCM_INICIO_VIGENCIA`, `ENCM_FIM_VIGENCIA`.

### 5.4 `CLASSIFICACAO_TRIBUTARIA`
- **PK:** `CLTR_ID` (`INTEGER NOT NULL`) — **chave obrigatória**, pois `CLTR_CD` não é único entre IS e IBS/CBS.
- **FKs:** `CLTR_SITR_ID -> SITUACAO_TRIBUTARIA(SITR_ID)`, `CLTR_TMES_ID -> TOMADOR_ESPECIFICO(TMES_ID)`
- **Colunas base (`B0001`):** `CLTR_ID`, `CLTR_CD` (`TEXT NOT NULL`), `CLTR_DESCRICAO`, `CLTR_MEMORIA_CALCULO`, `CLTR_IN_APROPRIACAO_CREDITOS_ADQUIRENTES_CBS`, `CLTR_IN_APROPRIACAO_CREDITOS_ADQUIRENTES_IBS`, `CLTR_IN_CREDITO_PRESUMIDO_FORNECEDOR`, `CLTR_IN_CREDITO_PRESUMIDO_ADQUIRENTE`, `CLTR_SITR_ID`, `CLTR_TMES_ID`, `CLTR_TIPO_ALIQUOTA`, `CLTR_CREDITO_OPERACAO_ANTECEDENTE`, `CLTR_NOMENCLATURA`, `CLTR_INICIO_VIGENCIA`, `CLTR_FIM_VIGENCIA`.
- **Colunas adicionadas em migrações posteriores:**
  - `V0011`/`V0016`: `CLTR_IND_GCREDPRESOPER`, `CLTR_IND_GMONOPADRAO`, `CLTR_IND_GMONORETEN`, `CLTR_IND_GMONORET`, `CLTR_IND_GMONODIF`, `CLTR_IND_GESTORNOCRED` (`INTEGER NOT NULL DEFAULT 0`), `CLTR_ANEXO` (`TEXT`).
  - `V0026`: `CLTR_DATA_ATUALIZACAO` (`TEXT`).
  - `V0047`: `CLTR_TPRBSN` (`INTEGER NOT NULL DEFAULT 0 CHECK (IN (0,1,2,3,4,5,9))`).
  - `V0063`: `CLTR_IND_GPBIODIFERENCA` (`INTEGER NOT NULL DEFAULT 0`), `CLTR_TPDOACAO` (`INTEGER NOT NULL DEFAULT 0 CHECK (IN (0,1,2))`).

### 5.5 `SITUACAO_TRIBUTARIA`
- **PK:** `SITR_ID` (`INTEGER NOT NULL`)
- **FKs:** nenhuma (relaciona-se com `TRIBUTO` via `TRIBUTO_SITUACAO_TRIBUTARIA`)
- **Colunas base (`B0001`):** `SITR_ID`, `SITR_CD` (`TEXT NOT NULL`), `SITR_DESCRICAO`, `SITR_INICIO_VIGENCIA`, `SITR_FIM_VIGENCIA`.
- **Colunas adicionadas (`V0011`/`V0016`):** `SITR_IND_GIBSCBS`, `SITR_IND_GIBSCBSMONO`, `SITR_IND_GRED`, `SITR_IND_GDIF`, `SITR_IND_GTRANSFCRED`, `SITR_IND_GCREDPRESIBSZFM`, `SITR_IND_GAJUSTECOMPET` (`INTEGER NOT NULL DEFAULT 0`).

### 5.6 `ANEXO`
- **PK:** `ANXO_ID` (`INTEGER NOT NULL`)
- **Colunas:** `ANXO_ID`, `ANXO_NUMERO`, `ANXO_DESCRICAO`, `ANXO_NUMERO_ITEM`, `ANXO_TEXTO_ITEM`, `ANXO_INICIO_VIGENCIA`, `ANXO_FIM_VIGENCIA`.

### 5.7 `FUNDAMENTACAO_LEGAL` e `FUNDAMENTACAO_CLASSIFICACAO`
- **`FUNDAMENTACAO_LEGAL`:** PK `FDLG_ID`; colunas `FDLG_TEXTO`, `FDLG_TEXTO_CURTO`, `FDLG_REFERENCIA_NORMATIVA`, `FDLG_INICIO_VIGENCIA`, `FDLG_FIM_VIGENCIA`.
- **`FUNDAMENTACAO_CLASSIFICACAO` (associativa N:N):** PK `FDCL_ID`; FKs `FDCL_CLTR_ID -> CLASSIFICACAO_TRIBUTARIA(CLTR_ID)`, `FDCL_FDLG_ID -> FUNDAMENTACAO_LEGAL(FDLG_ID)`; vigências `FDCL_INICIO_VIGENCIA`, `FDCL_FIM_VIGENCIA`.

### 5.8 `TRATAMENTO_TRIBUTARIO` e `TRATAMENTO_CLASSIFICACAO`
- **`TRATAMENTO_TRIBUTARIO`:** PK `TRTR_ID`; colunas `TRTR_DESCRICAO`, expressões de cálculo (`TRTR_EXPRESSAO_ALIQUOTA`, `TRTR_EXPRESSAO_ALIQUOTA_EFETIVA`, `TRTR_EXPRESSAO_BASE_CALCULO`, `TRTR_EXPRESSAO_TRIBUTO_CALCULADO`, `TRTR_EXPRESSAO_TRIBUTO_DEVIDO`, `TRTR_EXPRESSAO_PERCENTUAL_DIFERIMENTO`, `TRTR_EXPRESSAO_VALOR_DIFERIMENTO`), flags booleanas (`TRTR_IN_INCOMPATIVEL_COM_SUSPENSAO`, `TRTR_IN_EXIGE_GRUPO_DESONERACAO`, `TRTR_IN_POSSUI_PERCENTUAL_REDUCAO`, `TRTR_IN_POSSUI_AJUSTE`, `TRTR_IN_POSSUI_REDUTOR`, `TRTR_IN_POSSUI_MONOFASIA` adicionada em `V0009`/`V0011`), vigências.
- **`TRATAMENTO_CLASSIFICACAO` (associativa N:N):** PK `TRCL_ID`; FKs `TRCL_CLTR_ID -> CLASSIFICACAO_TRIBUTARIA(CLTR_ID)`, `TRCL_TRTR_ID -> TRATAMENTO_TRIBUTARIO(TRTR_ID)`; vigências.

### 5.9 `PERCENTUAL_REDUCAO`
- **PK:** `PERE_ID` (`INTEGER NOT NULL`)
- **FKs:** `PERE_CLTR_ID -> CLASSIFICACAO_TRIBUTARIA(CLTR_ID)`, `PERE_TBTO_ID -> TRIBUTO(TBTO_ID)`
- **Colunas:** `PERE_ID`, `PERE_CLTR_ID`, `PERE_TBTO_ID`, `PERE_VALOR` (`REAL NOT NULL` — armazenar como `NUMERIC` no PostgreSQL para evitar erro de ponto flutuante), `PERE_INICIO_VIGENCIA`, `PERE_FIM_VIGENCIA`.

### 5.10 Dependências diretas indispensáveis
- **`TRIBUTO`** (`TBTO_ID`, `TBTO_NOME`, `TBTO_SIGLA`, `TBTO_ENTE_FEDERATIVO`, vigências): diferencia IS (`1`), CBS (`2`), IBS UF (`3`) e IBS Mun (`4`).
- **`TRIBUTO_SITUACAO_TRIBUTARIA`** (`TRST_ID`, `TRST_SITR_ID`, `TRST_TBTO_ID`, vigências): vincula cada `SITR_ID` ao tributo correspondente (essencial para resolver colisões de `CLTR_CD`).
- **`TOMADOR_ESPECIFICO`** (`TMES_ID`, descrição, vigências): FK opcional de `CLASSIFICACAO_TRIBUTARIA`.
- **`GRUPO_DFE`**, **`TIPO_DFE`** (com `TPDF_GRDF_ID`, `TPDF_B_PERMITE_NCM_ZERO` e `TPDF_B_POSSUI_TRATAMENTO_CALCULADORA` da `V0067`) e **`TIPO_DFE_CLASSIFICACAO`**: determinam quais `cClassTrib` são válidas em NF-e (55), NFC-e (65), NFS-e etc.
- **`UF`** e **`MUNICIPIO`** (com `MUNI_INICIO_VIGENCIA` e `MUNI_FIM_VIGENCIA` da `V0069`).
- **`ALIQUOTA_REFERENCIA`**, **`ALIQUOTA_AD_VALOREM`** (com `AADV_CLTR_ID` da `V0009` e `AADV_VALOR NULL` pós-`afterMigrate`), **`VERSAO_BASE_DADO`**.

---

## 6. Diagrama dos relacionamentos relevantes

```mermaid
erDiagram
    TRIBUTO ||--o{ TRIBUTO_SITUACAO_TRIBUTARIA : "possui"
    SITUACAO_TRIBUTARIA ||--o{ TRIBUTO_SITUACAO_TRIBUTARIA : "aplica-se a"
    SITUACAO_TRIBUTARIA ||--o{ CLASSIFICACAO_TRIBUTARIA : "agrupa"
    TOMADOR_ESPECIFICO ||--o{ CLASSIFICACAO_TRIBUTARIA : "restringe"

    CLASSIFICACAO_TRIBUTARIA ||--o{ NCM_APLICAVEL : "habilita"
    ANEXO ||--o{ NCM_APLICAVEL : "fundamenta item"
    NCM_APLICAVEL ||--o{ EXCECAO_NCM_APLICAVEL : "exclui"
    NCM ||..o{ NCM_APLICAVEL : "match por prefixo (sem FK)"

    CLASSIFICACAO_TRIBUTARIA ||--o{ FUNDAMENTACAO_CLASSIFICACAO : "vincula"
    FUNDAMENTACAO_LEGAL ||--o{ FUNDAMENTACAO_CLASSIFICACAO : "ampara"

    CLASSIFICACAO_TRIBUTARIA ||--o{ TRATAMENTO_CLASSIFICACAO : "vincula"
    TRATAMENTO_TRIBUTARIO ||--o{ TRATAMENTO_CLASSIFICACAO : "define calculo"

    CLASSIFICACAO_TRIBUTARIA ||--o{ PERCENTUAL_REDUCAO : "reduz"
    TRIBUTO ||--o{ PERCENTUAL_REDUCAO : "por tributo"

    GRUPO_DFE ||--o{ TIPO_DFE : "agrupa"
    TIPO_DFE ||--o{ TIPO_DFE_CLASSIFICACAO : "permite"
    CLASSIFICACAO_TRIBUTARIA ||--o{ TIPO_DFE_CLASSIFICACAO : "usa em DFe"

    TRIBUTO ||--o{ ALIQUOTA_REFERENCIA : "aliquota ref"
    TRIBUTO ||--o{ ALIQUOTA_AD_VALOREM : "aliquota fixa/setorial"
    CLASSIFICACAO_TRIBUTARIA ||--o{ ALIQUOTA_AD_VALOREM : "vincula opcionalmente"
    UF ||--o{ MUNICIPIO : "contem"
```

---

## 7. Identificação de dados de teste, fictícios e ajustes de ambiente

| Origem | O que foi encontrado | Ação obrigatória no RTC Control Tower |
|---|---|---|
| `afterMigrate.sql` | Recria `ALIQUOTA_AD_REM` e `ALIQUOTA_AD_VALOREM` removendo `NOT NULL` e **zera para `NULL` todas as alíquotas do Imposto Seletivo (`TBTO_ID = 1`)**. | Tratar alíquota de IS como `NULL` (não definida em lei) — nunca importar valores intermediários pré-`afterMigrate`. |
| `V0006__vigencia_retroativa.sql` | Todos os `UPDATE` de vigência para `2025-01-01` estão **comentados** (usados apenas em `afterMigrate-nonpro.sql` para testes internos da Receita). | Nunca retroagir vigências para 2025 na carga `rtc_reference`. |
| `V0015__exclusao_aliquotas_padrao_ficticias.sql` | Exclui os 2 registros fictícios de `ALIQUOTA_PADRAO` vindos do `B0001`. | Confirmar que `ALIQUOTA_PADRAO` fica vazia após cadeia completa. |
| `V0053__ajustes_aliquotas.sql` | Remove vigências > `2026-12-31` de CBS/IBS em `ALIQUOTA_REFERENCIA` e `ALIQUOTA_AD_VALOREM`, restringindo os valores atuais ao ano-teste `2026`. | Preservar `FIM_VIGENCIA = '2026-12-31'` e não extrapolar alíquotas de 2026 para 2027+. |
| `V0056__novas_aliquotas.sql` | Insere `TRTR_ID = 43` com descrição explícita **`'Alíquota fixa fictícia'`** para `221001` (alíquota não definida em lei). | Sinalizar explicitamente como **tratamento/alíquota fictícia (simulação)** na auditoria e nunca como alíquota legal definitiva. |
| `V0057__remocao_aliquotas_monofasia.sql` | Remove alíquotas de monofasia. | Respeitar a ausência de alíquota de monofasia até publicação legal. |

---

## 8. Riscos técnicos e normativos encontrados (incluindo V0073 e V0074)

1. **Usar `B0001` isoladamente produz base obsoleta e incorreta:** faltam 20 tabelas, 17+ colunas adicionadas via `ALTER TABLE`, novas tabelas `cClassTrib` até IT 2025.002 v.1.71, além de 787 exclusões em `NCM_APLICAVEL` (`V0038`) e limpeza de alíquotas fictícias (`V0015`, `V0053`, `afterMigrate.sql`).
2. **`CLTR_CD` não é único (confirmado em `V0073`):** códigos do Imposto Seletivo colidem com códigos de IBS/CBS. Toda chave/junção em `rtc_reference` deve usar **`CLTR_ID`** (e vincular `TRIBUTO` via `SITUACAO_TRIBUTARIA -> TRIBUTO_SITUACAO_TRIBUTARIA`).
3. **Semântica de vigência em intervalo fechado (`BETWEEN`, confirmado em `V0073`):** quando `INICIO_VIGENCIA = FIM_VIGENCIA`, o registro permanece vigente naquele dia. O motor deve respeitar estritamente `data_ref >= inicio AND (fim IS NULL OR data_ref <= fim)`.
4. **NCM isolado não determina tratamento (confirmado oficialmente em `V0073`):** a própria Receita removeu a exceção do NCM `0710.80.00` na `200014` porque o mesmo código abrange tanto cogumelos/trufas (excluídos) quanto outros hortícolas congelados (incluídos). O mesmo princípio vale para nosso caso obrigatório **arroz humano × arroz pet**.
5. **Prefixos de NCM sem FK rígida:** `NCMA_NCM_CD` e `ENCM_NCM_CD` aceitam prefixos (2, 4, 5, 6 ou 8 dígitos). O motor de consulta no PostgreSQL precisará casar NCM de 8 dígitos por prefixo (ex.: `LEFT(ncm_8, LENGTH(ncma_ncm_cd)) = ncma_ncm_cd`) e aplicar precedência de `EXCECAO_NCM_APLICAVEL`.
6. **Alta volatilidade de vigências `cIndOp` (`V0074`):** `V0074` foi a 5ª postergação consecutiva de vigências em `CLASSIF_NBS_INDOP_LC` e `INDICADOR_OPERACAO_IBS_CBS` (`V0043`, `V0054`, `V0058`, `V0065`, `V0074`). Nosso ETL precisa suportar re-sincronizações frequentes e versionadas.
7. **Anomalia de DDL SQLite em `V0069`:** linha 23 declara `ADD COLUMN MUNI_INICIO_VIGENCIA status TEXT NOT NULL DEFAULT 'date'` (válido no SQLite, inválido no PostgreSQL). O ETL não deve reexecutar DDL bruto do SQLite no PostgreSQL; deve extrair os dados do SQLite já gerado pelo Flyway oficial.
8. **Precisão numérica (`REAL` vs `NUMERIC`):** SQLite armazena `PERE_VALOR`, `ALRE_VALOR` e `AADV_VALOR` como `REAL` (ponto flutuante — vide correção de `0.36500000953674316` no `CHANGELOG.md` 1.7.2). No PostgreSQL (`rtc_reference`), usar `NUMERIC` convertendo via texto (`Decimal(str(val))`).
9. **Requisito de Java 25:** a partir da versão `1.7.0`, o projeto exige **Java 25** (atualmente há Java 17 na máquina). Será necessário para a Etapa 2B.

---

## 9. Proposta de estrutura para `rtc_reference` no Supabase

### 9.1 Tabelas de controle de versão e auditoria (próprias do RTC Control Tower)
- `rtc_reference.reference_releases`: `release_id`, `source_repo`, `source_version` (`1.7.3`), `commit_sha`, `b0001_sha256`, `sqlite_sha256`, `flyway_max_version` (`V0074`), `extracted_at`, `is_active`, `row_counts_json`.
- `rtc_reference.reference_sync_logs`: log de execução, validações de integridade e contagens por tabela.

### 9.2 Projeção Fase 1 — Varejo / Mercadorias (Regime Regular IBS/CBS) — **18 tabelas**
1. `tributo`
2. `situacao_tributaria`
3. `tributo_situacao_tributaria`
4. `tomador_especifico`
5. `classificacao_tributaria`
6. `anexo`
7. `ncm`
8. `ncm_aplicavel`
9. `excecao_ncm_aplicavel`
10. `fundamentacao_legal`
11. `fundamentacao_classificacao`
12. `tratamento_tributario`
13. `tratamento_classificacao`
14. `percentual_reducao`
15. `grupo_dfe`
16. `tipo_dfe`
17. `tipo_dfe_classificacao`
18. `aliquota_referencia` (opcionalmente acompanhada de `uf`, `municipio`, `aliquota_ad_valorem` e `versao_base_dado`, elevando para até 22 tabelas).

### 9.3 Tabelas adiadas para fases futuras (não importar inicialmente)
- **Fase 2 (Serviços / NFS-e):** `nbs`, `nbs_aplicavel`, `excecao_nbs_aplicavel`, `lista_servicos_lc_116`, `indicador_operacao_ibs_cbs`, `classif_nbs_indop_lc`, `ator`, `grupo_ator`, `ator_classificacao`.
- **Fora do escopo Regime Regular MVP:** todas as 8 tabelas `*_SIMPLES_NACIONAL` e tabelas vazias (`ajuste`, `redutor`, `apropriacao_credito_adquirente`, etc.).

---

## 10. Estimativa de armazenamento (SQLite e Supabase PostgreSQL)

> **Ressalva:** Valores estimados a partir da análise estática dos `76` arquivos SQL (`4,87 MB` brutos). A medição definitiva ocorrerá na **Etapa 2B** após geração real do `calculadora-pro.db`.

| Escopo | Volume estimado de linhas | Tamanho estimado em disco |
|---|---:|---:|
| **Scripts SQL brutos (`flyway/sql/`)** | ~33.500 inserts brutos (líquido ~25.000–28.000 linhas após deletes) | `4,87 MB` (medido) |
| **SQLite completo (`calculadora-pro.db`, 56 tabelas + índices)** | ~25.000–28.000 linhas totais | **~8 a 14 MB** |
| **`rtc_reference` Fase 1 (18 tabelas varejo + `uf`/`municipio` + índices B-Tree)** | ~24.500 linhas (`ncm` ~15.162 + `municipio` ~5.573 + demais ~3.800) | **~15 a 30 MB** no PostgreSQL |
| **`rtc_reference` Completo (sem Simples Nacional, incluindo NFS-e `CLASSIF_NBS_INDOP_LC`)** | ~32.500 linhas | **~22 a 40 MB** no PostgreSQL |

**Conclusão de capacidade (Supabase Free — 500 MB):**
- Uso atual informado no banco existente: `19 MB` (folga nominal de `~481 MB`; marco interno de revisão: `350 MB`).
- A projeção `rtc_reference` Fase 1 (~15 a 30 MB com índices) representa **menos de 6% da cota de 500 MB**, sendo totalmente viável em termos de armazenamento — sujeita à confirmação empírica na Etapa 2B e à decisão de projeto dedicado na Etapa 3.
