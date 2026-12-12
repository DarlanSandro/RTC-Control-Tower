# Geração e Validação Empírica do SQLite Oficial — Etapa 2B

**Projeto:** RTC Control Tower  
**Etapa:** 2B — Preparação de JDK 25 isolado, execução do Flyway oficial, validação e medições de `calculadora-pro.db`  
**Data da execução:** 30/11/2026  

> **Escopo e restrições respeitadas:** Nenhuma conexão ao Supabase foi realizada; nenhum schema ou tabela PostgreSQL foi criado; nenhum dado foi importado para o Supabase; nenhum script oficial foi modificado; `calculadora-pro.db` permanece fora do repositório `RTC-Control-Tower`; nenhum `git add`, `commit` ou `push` foi executado.

---

## 1. Versão oficial fixada e ambiente Java isolado

| Item | Valor verificado |
|---|---|
| **Repositório externo** | `C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\calculadora-rtc-regime-regular` |
| **Checkout exato utilizado** | Tag `1.7.3` (`git checkout 1.7.3` — detached HEAD) |
| **Commit completo da release `1.7.3`** | `354241487cc78173aa4836084b4a29c4da29d353` (`2026-11-26 22:58:06 +0000`) |
| **JDK 25 instalado (isolado)** | Eclipse Temurin `25.0.5.1+2` LTS (`2026-11-17`), extraído via ZIP oficial Adoptium em `C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\jdk-25\jdk-25.0.5.1+2` |
| **Java global do sistema (preservado)** | `OpenJDK 17.0.18` (Eclipse Adoptium) — `JAVA_HOME=C:\Program Files\Eclipse Adoptium\jdk-17.0.18.8-hotspot\` (inalterado) |
| **SQLite (driver Flyway / validação Python)** | Flyway SQLite `3.53` / Python 3.13 `sqlite3` (`3.45.3`, abertura somente leitura `?mode=ro`) |

---

## 2. Comandos executados

### 2.1 Fixação da release oficial
```powershell
git -C "C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\calculadora-rtc-regime-regular" checkout 1.7.3
git -C "C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\calculadora-rtc-regime-regular" rev-parse HEAD
git -C "C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\calculadora-rtc-regime-regular" describe --tags --exact-match
```

### 2.2 Instalação isolada do Eclipse Temurin JDK 25 (sem alterar `JAVA_HOME` global)
```powershell
$base = "C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\jdk-25"
New-Item -ItemType Directory -Force -Path $base | Out-Null
$zip = Join-Path $base "temurin-25.zip"
curl.exe -fL --progress-bar -o $zip "https://api.adoptium.net/v3/binary/latest/25/ga/windows/x64/jdk/hotspot/normal/eclipse"
tar.exe -xf $zip -C $base
Remove-Item $zip -Force
```

### 2.3 Execução oficial do Maven Wrapper e Flyway (somente na sessão com JDK 25)
```powershell
$env:JAVA_HOME = "C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\jdk-25\jdk-25.0.5.1+2"
$env:PATH = "$env:JAVA_HOME\bin;$env:PATH"
Set-Location "C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\calculadora-rtc-regime-regular"
New-Item -ItemType Directory -Force -Path ".\calculadora\db" | Out-Null
.\mvnw.cmd flyway:migrate "-Dflyway.configFiles=flyway\flyway-pro.conf" --batch-mode --errors
```

**Resultado do build Flyway:**
- `BUILD SUCCESS` (`FLYWAY_EXIT_CODE=0`, tempo total `04:02 min` incluindo download inicial das dependências Maven).
- Callbacks `beforeMigrate.sql` e `afterMigrate.sql` executados com sucesso (`Verificações pós-migração concluídas com sucesso!`).
- Todas as `74` migrações (`B0001` + `V0002` a `V0074`) registradas em `flyway_schema_history` com `success = 1` (`0` falhas).

---

## 3. Validações obrigatórias (`sqlite3` somente leitura)

### 3.1 Artefato gerado e integridade
| Verificação | Resultado |
|---|---|
| **Caminho do arquivo** | `C:\Meus Projetos\Python\Aplicativos\Serwer\Desktop\RTC-Fontes-Oficiais\calculadora-rtc-regime-regular\calculadora\db\calculadora-pro.db` |
| **Tamanho exato** | `5.656.576` bytes = **`5,39 MiB`** (binário, ÷ 1.048.576) / **`5,66 MB`** (decimal, ÷ 1.000.000) — `1.381` páginas × `4.096` bytes (`freelist_count = 0`) |
| **SHA-256** | `2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52` |
| **`PRAGMA integrity_check`** | `ok` |
| **`PRAGMA foreign_key_check`** | `0` violações |
| **Total de tabelas** | `56` tabelas de negócio (+ `flyway_schema_history` = `57` tabelas totais) |
| **Total de índices** | `121` índices (`117` índices explícitos + `4` autoíndices internos) |
| **Total de registros (56 tabelas)** | `30.718` registros |

### 3.2 `VERSAO_BASE_DADO` e `flyway_schema_history`
- `flyway_schema_history`: `74` entradas, `0` falhas; última entrada `installed_rank = 74`, `version = '0074'`, `script = 'manutencao/V0074__ajustes_vigencia_cindop.sql'`.
- `VERSAO_BASE_DADO`: `74` registros; últimos 3 registros:
  - `VRBD_ID = 74` | `2026-11-26` | `V0074` — Ajusta vigências de `CLASSIF_NBS_INDOP_LC` e `INDICADOR_OPERACAO_IBS_CBS`.
  - `VRBD_ID = 73` | `2026-11-09` | `V0073` — Nova tabela de Classificações Tributárias (IT 2025.002 v.1.71), publicada em 30/10/2026.
  - `VRBD_ID = 72` | `2026-11-04` | `V0072` — Atualiza `NBS` conforme `nbs2-0.csv` (MDIC).

### 3.3 Validação de `V0073`
- `CLASSIFICACAO_TRIBUTARIA`:
  - `CLTR_ID = 72` (`410003`): `"Doações e amostras grátis sem contraprestação em benefício do doador"`, `CLTR_DATA_ATUALIZACAO = '2026-10-08'`.
  - `CLTR_ID = 95` (`410026`): `"Doação e amostras grátis com anulação de crédito"`, `CLTR_DATA_ATUALIZACAO = '2026-10-08'`.
  - `CLTR_ID = 96` (`410999`): `CLTR_DATA_ATUALIZACAO = '2026-10-08'`.
- `TIPO_DFE_CLASSIFICACAO`: registros `TDCL_ID = 446` (`CLTR_ID = 72`, `TPDF_ID = 17`) e `TDCL_ID = 447` (`CLTR_ID = 96`, `TPDF_ID = 17`) presentes com início `2026-01-01`.
- `EXCECAO_NCM_APLICAVEL`: `ENCM_ID = 67` (`07108000` na `NCMA_ID = 984`) **removido** (`count = 0`); `ENCM_ID = 66` (`07095` na `NCMA_ID = 983`) **preservado**.

### 3.4 Validação de `V0074`
- `CLASSIF_NBS_INDOP_LC`:
  - `CNIL_FIM_VIGENCIA = '2026-11-30'`: **`0`** registros remanescentes; `'2026-12-06'`: **`1.677`** registros.
  - `CNIL_INICIO_VIGENCIA = '2026-12-01'`: **`0`** registros remanescentes; `'2026-12-07'`: **`1.603`** registros.
- `INDICADOR_OPERACAO_IBS_CBS`:
  - `IOIC_FIM_VIGENCIA = '2026-11-30'`: **`0`** registros remanescentes; `'2026-12-06'`: **`26`** registros.
  - `IOIC_INICIO_VIGENCIA = '2026-12-01'`: **`0`** registros remanescentes; `'2026-12-07'`: **`40`** registros.

### 3.5 Validação de `afterMigrate.sql`, `V0015` e `V0056`
- **`afterMigrate.sql` (estrutura e Imposto Seletivo):**
  - `ALIQUOTA_AD_REM.AARE_VALOR`: `notnull = 0` (aceita `NULL`). Dos `2` registros com `AARE_TBTO_ID = 1` (Imposto Seletivo), **`2` possuem `AARE_VALOR IS NULL`**.
  - `ALIQUOTA_AD_VALOREM.AADV_VALOR`: `notnull = 0` (aceita `NULL`). Dos `37` registros com `AADV_TBTO_ID = 1` (Imposto Seletivo), **`37` possuem `AADV_VALOR IS NULL`**.
  - *Nota técnica:* este registro documenta exclusivamente o estado encontrado na base oficial `1.7.3` (`NULL` nas colunas de valor para `TBTO_ID = 1`) e **não** deve ser interpretado como ausência de incidência ou tributação do Imposto Seletivo.
- **`V0015` (`ALIQUOTA_PADRAO`):** **`0` registros** confirmados (exclusão das alíquotas padrão fictícias validada).
- **`V0056` (`TRTR_ID = 43`):** confirmado presente em `TRATAMENTO_TRIBUTARIO` (`TRTR_DESCRICAO = 'Alíquota fixa fictícia'`, `TRTR_INICIO_VIGENCIA = '2026-01-01'`, `TRTR_FIM_VIGENCIA = NULL`), vinculado via `TRATAMENTO_CLASSIFICACAO` (`TRCL_ID = 67`) à classificação `CLTR_ID = 67` (`CLTR_CD = '221001'`).

---

## 4. Medições por tabela prioritária e espaço de índices

### 4.1 Contagem de registros, PKs e FKs — 18 tabelas selecionadas para `rtc_reference` (+ 4 auxiliares)

| Grupo | Tabela | Registros | PK | Qtd. FKs |
|---|---|---:|---|---:|
| Fase 1 (18) | `NCM` | 15.162 | `NCM_CD` | 0 |
| Fase 1 (18) | `NCM_APLICAVEL` | 1.372 | `NCMA_ID` | 2 (`CLASSIFICACAO_TRIBUTARIA`, `ANEXO`) |
| Fase 1 (18) | `ANEXO` | 821 | `ANXO_ID` | 0 |
| Fase 1 (18) | `PERCENTUAL_REDUCAO` | 519 | `PERE_ID` | 2 (`CLASSIFICACAO_TRIBUTARIA`, `TRIBUTO`) |
| Fase 1 (18) | `TIPO_DFE_CLASSIFICACAO` | 419 | `TDCL_ID` | 2 (`CLASSIFICACAO_TRIBUTARIA`, `TIPO_DFE`) |
| Fase 1 (18) | `CLASSIFICACAO_TRIBUTARIA` | 202 | `CLTR_ID` | 2 (`SITUACAO_TRIBUTARIA`, `TOMADOR_ESPECIFICO`) |
| Fase 1 (18) | `FUNDAMENTACAO_LEGAL` | 202 | `FDLG_ID` | 0 |
| Fase 1 (18) | `FUNDAMENTACAO_CLASSIFICACAO` | 202 | `FDCL_ID` | 2 (`CLASSIFICACAO_TRIBUTARIA`, `FUNDAMENTACAO_LEGAL`) |
| Fase 1 (18) | `TRATAMENTO_CLASSIFICACAO` | 202 | `TRCL_ID` | 2 (`CLASSIFICACAO_TRIBUTARIA`, `TRATAMENTO_TRIBUTARIO`) |
| Fase 1 (18) | `EXCECAO_NCM_APLICAVEL` | 75 | `ENCM_ID` | 1 (`NCM_APLICAVEL`) |
| Fase 1 (18) | `TRIBUTO_SITUACAO_TRIBUTARIA` | 61 | `TRST_ID` | 2 (`SITUACAO_TRIBUTARIA`, `TRIBUTO`) |
| Fase 1 (18) | `TRATAMENTO_TRIBUTARIO` | 43 | `TRTR_ID` | 0 |
| Fase 1 (18) | `SITUACAO_TRIBUTARIA` | 25 | `SITR_ID` | 0 |
| Fase 1 (18) | `TIPO_DFE` | 18 | `TPDF_ID` | 1 (`GRUPO_DFE`) |
| Fase 1 (18) | `TOMADOR_ESPECIFICO` | 6 | `TMES_ID` | 0 |
| Fase 1 (18) | `GRUPO_DFE` | 5 | `GRDF_ID` | 0 |
| Fase 1 (18) | `TRIBUTO` | 4 | `TBTO_ID` | 0 |
| Fase 1 (18) | `ALIQUOTA_REFERENCIA` | 3 | `ALRE_ID` | 1 (`TRIBUTO`) |
| **Subtotal Fase 1 (18 tabelas)** | | **19.341** | | |
| Auxiliar (+4) | `MUNICIPIO` | 5.573 | `MUNI_CD` | 1 (`UF`) |
| Auxiliar (+4) | `VERSAO_BASE_DADO` | 74 | `VRBD_ID` | 0 |
| Auxiliar (+4) | `ALIQUOTA_AD_VALOREM` | 46 | `AADV_ID` | 2 (`TRIBUTO`, `CLASSIFICACAO_TRIBUTARIA`) |
| Auxiliar (+4) | `UF` | 28 | `UF_CD` | 0 |
| **Total com 4 auxiliares (22 tabelas)** | | **25.062** | | |

### 4.2 Medição empírica de espaço (dados vs índices)

*(Medido em cópias temporárias descartáveis em diretório scratch via remoção dos índices explícitos — `WHERE sql IS NOT NULL` — seguida de `VACUUM`, sem alterar `calculadora-pro.db`. **Ressalva metodológica:** a medição após `DROP INDEX` remove apenas os índices explícitos e **preserva os 4 autoíndices internos** criados automaticamente pelo SQLite para chaves primárias `TEXT`/restrições `UNIQUE`, cujo espaço permanece contabilizado na coluna "Dados + autoíndices (SQLite)". Unidades apresentadas em **MiB binário** [$2^{20}$ bytes] e **MB decimal** [$10^6$ bytes]. As estimativas para PostgreSQL/Supabase são **preliminares**, sujeitas a medição empírica após carga em banco PostgreSQL.)*

| Escopo | Registros | Dados + autoíndices (SQLite) | Índices explícitos (SQLite) | Total SQLite | Estimativa preliminar PostgreSQL/Supabase (2×–3×) |
|---|---:|---:|---:|---:|---:|
| **Base completa (56 tabelas + Flyway)** | 30.718 | `2,77 MiB` / `2,91 MB` (`2.908.160 B`) | `2,62 MiB` / `2,75 MB` (`2.748.416 B` — `48,6%`, 117 índices explícitos) | **`5,39 MiB`** / **`5,66 MB`** | ~11 a 17 MB *(preliminar)* |
| **18 tabelas `rtc_reference` (Fase 1)** | **19.341** | `1,95 MiB` / `2,05 MB` (`2.048.000 B`) | `1,49 MiB` / `1,56 MB` (`1.564.672 B` — `43,3%`, 38 índices explícitos) | **`3,45 MiB`** / **`3,61 MB`** | **~7 a 11 MB** *(preliminar)* |
| **22 tabelas `rtc_reference` (+ 4 aux.)** | **25.062** | `2,22 MiB` / `2,33 MB` (`2.330.624 B`) | `1,70 MiB` / `1,78 MB` (`1.781.760 B` — `43,3%`, 45 índices explícitos) | **`3,92 MiB`** / **`4,11 MB`** | **~8 a 13 MB** *(preliminar)* |

---

## 5. Eventuais problemas / observações técnicas

1. **Download do JDK 25 via PowerShell 5.1:** `Invoke-WebRequest` ficou estagnado; substituído por `curl.exe` + `tar.exe` (nativos do Windows 11), concluído com sucesso (`134,75 MB`).
2. **Warnings de Java 25 no Maven 3.9.5:** o Maven Wrapper exibiu avisos não bloqueantes de `java.lang.System::load` (Jansi) e `sun.misc.Unsafe` (Guava) devido às restrições do JDK 25; a execução finalizou com `BUILD SUCCESS` (`exit code 0`).
3. **Módulo `dbstat` no SQLite do Python 3.13:** `dbstat` não estava habilitado no build padrão do `sqlite3` do Python Windows (`3.45.3`), razão pela qual a separação exata entre espaço de tabelas e espaço de índices foi medida empiricamente via cópias temporárias + `DROP INDEX` + `VACUUM` em pasta scratch.
4. **Java global preservado:** verificado após toda a execução que `java -version` global permanece `OpenJDK 17.0.18` e `JAVA_HOME` global permanece `C:\Program Files\Eclipse Adoptium\jdk-17.0.18.8-hotspot\`.
