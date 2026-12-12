# Mapeamento das Regras Tributárias e Relacionamentos — Base Oficial Receita Federal 1.7.3 (Etapa 5A)

**Projeto:** RTC Control Tower  
**Etapa:** 5A — Mapeamento das Regras Tributárias e Relacionamentos (somente leitura; sem implementação do motor)  
**Fonte oficial analisada:** `https://github.com/ReceitaFederal/calculadora-rtc-regime-regular`  
**Release oficial fixada:** Tag `1.7.3`  
**Commit SHA completo:** `354241487cc78173aa4836084b4a29c4da29d353`  
**SHA-256 do SQLite (`calculadora-pro.db`):** `2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52`  
**Versão máxima Flyway:** `V0074`  
**Data de referência utilizada nas consultas empíricas:** `2026-06-01`  
**Evidência estruturada complementar:** [rule_mapping_1_7_3.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/rule_mapping_1_7_3.json)

> [!IMPORTANT]
> Este documento separa explicitamente **fatos comprovados** (verificados no código-fonte Java oficial da Receita Federal, nos scripts Flyway e em consultas somente leitura ao PostgreSQL local `rtc_reference`) de **inferências arquiteturais** e **questões pendentes**. Nenhuma regra tributária foi inventada ou extrapolada fora da fonte oficial.

---

## 1. Resumo executivo

A investigação conjunta do código-fonte oficial da Calculadora RTC da Receita Federal (`release 1.7.3`) e das 22 tabelas carregadas em `rtc_reference` (`25.062` registros reconciliados 100% com o SQLite oficial na Etapa 4.1) revelou **seis conclusões estruturais decisivas** para o futuro motor de classificação (Etapa 5B):

1. **A Calculadora oficial da Receita é um validador/calculador, não um classificador por NCM:** o sistema oficial recebe do contribuinte `(NCM, CST, cClassTrib, tipoDF-e, data)` e valida se aquela combinação é admitida. Ao inverter o problema no RTC Control Tower (partir do cadastro de produtos com NCM para sugerir classificações candidatas), um mesmo NCM de 8 dígitos casa frequentemente com múltiplos `cClassTrib` (`1.270` NCMs de 8 dígitos possuem mais de uma classificação candidata em `ncm_aplicavel`).
2. **A lógica oficial de `NCM_APLICAVEL` e `EXCECAO_NCM_APLICAVEL` NÃO é "maior prefixo vence":** no serviço oficial `NcmAplicavelService.criticar()`, a compatibilidade de `(NCM, cltr_id, data)` é avaliada por uma **tabela-verdade de três predicados `(A, E, S)`** (`temNcmAplicavel`, `temExcecaoNcmAplicavel`, `temNcmAplicavelSemExcecao`). A regra oficial rejeita apenas quando `!A` ou `(E && !S)`. Já o `AliquotaAdValoremProdutoRepository` (usado para alíquota *ad valorem* por produto) usa explicitamente **maior prefixo vence** (`ORDER BY LENGTH(a.ncm.codigo) DESC LIMIT 1`).
3. **`156` das `202` classificações tributárias não possuem restrição de NCM em `ncm_aplicavel`:** apenas `46` classificações possuem linhas em `ncm_aplicavel`. Segundo `NcmAplicavelService`, quando `!repository.tem(cltr_id, data)`, a classificação aceita qualquer NCM sem crítica — o que inclui a tributação integral padrão (`cClassTrib 000001`, CST `000`).
4. **`cltr_cd` (`cClassTrib`) NÃO é chave única:** há **15 colisões exatas** entre códigos de **Imposto Seletivo (IS, `tbto_id = 1`)** e códigos de **IBS/CBS (`tbto_id IN (2, 3, 4)`)** (por exemplo, `000001` e `200003`). Toda consulta, junção e cache deve usar `(release_id, cltr_id)` e resolver os tributos via `situacao_tributaria -> tributo_situacao_tributaria -> tributo`.
5. **NCM isolado não define tratamento definitivo:** a própria base oficial demonstra que o mesmo NCM pode se enquadrar em regimes opostos conforme a destinação/finalidade legal (como o caso obrigatório do arroz `10063021`: alimentação humana no Anexo I com redução de 100%, insumo agropecuário no Anexo IX item 19 — *"exceto de animais domésticos"* — com redução de 60% ou diferimento, e tributação integral `000001` para arroz pet) ou características físicas não discriminadas no NCM (como `07108000`: brócolis congelado no Anexo XV com redução de 100% × cogumelos/trufas congelados excluídos do Anexo XV pela LC 214/2025).
6. **Alíquotas na base 1.7.3 têm restrições explícitas:** `aliquota_referencia` possui valores apenas para **2026** (`CBS 0,90%`, `IBSUF 0,10%`, `IBSMun 0,00%`, `fim_vigencia = 2026-12-31`); `aliquota_ad_valorem` tem **`37/37` valores `NULL` para IS (`tbto_id = 1`)** por efeito intencional de `afterMigrate.sql` (nunca interpretar como isenção ou alíquota zero); `ALIQUOTA_PADRAO` foi esvaziada pela `V0015`; e `TRTR_ID = 43` (*"Alíquota fixa fictícia"*) foi introduzido pela `V0056` apenas para simulação.

---

## 2. Inventário funcional das 22 tabelas de `rtc_reference`

As 22 tabelas oficiais carregadas em `rtc_reference` (total de `25.062` registros na release `1.7.3`) dividem-se em **18 tabelas do núcleo de classificação e regras tributárias** e **4 tabelas auxiliares/complementares** (`uf`, `municipio`, `versao_base_dado`, `aliquota_ad_valorem`).

> **Nota sobre chave primária no PostgreSQL:** em `rtc_reference`, todas as tabelas oficiais possuem PK composta `(release_id, <pk_original>)` para suportar múltiplas releases imutáveis. Na tabela abaixo indica-se a PK lógica oficial (que em PostgreSQL é sempre precedida por `release_id`).

### 2.1 Núcleo tributário (18 tabelas)

| # | Tabela (`rtc_reference.*`) | Finalidade funcional | Principais colunas | PK oficial | FKs declaradas | Relacionamentos no Java sem FK física | Registros (`1.7.3`) | Vigências | Valores `NULL` e significado | Cuidados de interpretação |
|---:|---|---|---|---|---|---|---:|---|---|---|
| 1 | `tributo` | Catálogo dos 4 tributos do regime regular: IS (`1`), CBS (`2`), IBSUF (`3`), IBSMun (`4`). | `tbto_id`, `tbto_sigla`, `tbto_nome`, `tbto_ente`, `tbto_inicio_vigencia`, `tbto_fim_vigencia` | `tbto_id` | — | — | `4` | IS inicia `2027-01-01`; CBS/IBSUF/IBSMun iniciam `2026-01-01`; `fim_vigencia IS NULL` em todos. | `tbto_fim_vigencia = NULL` indica vigência em aberto (sem termo final definido). | **Não confundir com ICMS/PIS/COFINS.** IBS divide-se em `IBSUF` (estadual) e `IBSMun` (municipal). |
| 2 | `situacao_tributaria` | Catálogo dos códigos CST (ex.: `000`, `200`, `400`, `515`) e flags de grupos XML obrigatórios. | `sitr_id`, `sitr_cd`, `sitr_descricao`, 7 flags `sitr_ind_*`, `sitr_inicio_vigencia`, `sitr_fim_vigencia` | `sitr_id` | — | — | `25` | Vigentes a partir de `2026-01-01` / `2027-01-01` conforme tributo associado. | `sitr_fim_vigencia = NULL` indica vigência aberta. | Um mesmo `sitr_cd` pode existir para IBS/CBS e para IS com `sitr_id` distintos. Nunca filtrar só por `sitr_cd` sem `tributo`. |
| 3 | `tributo_situacao_tributaria` | Associa cada `situacao_tributaria` (`sitr_id`) aos tributos (`tbto_id`) aplicáveis. | `trst_id`, `trst_sitr_id`, `trst_tbto_id`, `trst_inicio_vigencia`, `trst_fim_vigencia` | `trst_id` | `trst_sitr_id -> situacao_tributaria`, `trst_tbto_id -> tributo` | — | `61` | Intervalo fechado `inicio..fim`. | `trst_fim_vigencia = NULL` = vigência aberta. | É a ponte obrigatória para distinguir se um `cClassTrib` pertence a **IBS/CBS** ou a **IS**. |
| 4 | `tomador_especifico` | Catálogo de tomadores específicos que condicionam determinadas classificações (ex.: Administração Pública, produtor rural não contribuinte). | `tmes_id`, `tmes_descricao`, `tmes_inicio_vigencia`, `tmes_fim_vigencia` | `tmes_id` | — | — | `6` | Intervalo fechado `inicio..fim`. | `tmes_fim_vigencia = NULL` = vigência aberta. | Quando `cltr_tmes_id` está preenchido, a classificação só se aplica se o destinatário/tomador atender à condição. |
| 5 | `classificacao_tributaria` | Entidade central de `cClassTrib` (26 colunas oficiais: créditos, monofasia, diferimento, transferência, tipo de alíquota, nomenclatura, link normativo). | `cltr_id`, `cltr_cd`, `cltr_descricao`, `cltr_sitr_id`, `cltr_tmes_id`, `cltr_tipo_aliquota`, `cltr_nomenclatura`, `cltr_anexo`, flags `cltr_ind_*`, vigências | `cltr_id` | `cltr_sitr_id -> situacao_tributaria`, `cltr_tmes_id -> tomador_especifico` | `cltr_nomenclatura` (`NCM`, `NBS`, `NBS ou NCM`, `NULL`) orienta qual tabela de nomenclatura se aplica. | `202` | Intervalo fechado `inicio..fim`; diversas linhas com `2026-01-01` ou `2027-01-01` (IS). | `cltr_tmes_id = NULL` (sem restrição de tomador); `cltr_anexo = NULL` (sem anexo); `cltr_fim_vigencia = NULL` (vigência aberta). | **`cltr_cd` NÃO é único** (15 colisões IBS/CBS × IS). `156` classificações não têm linha em `ncm_aplicavel` e aceitam qualquer NCM. |
| 6 | `anexo` | Itens textuais dos Anexos da LC 214/2025 que detalham as condições legais de cada benefício. | `anxo_id`, `anxo_numero`, `anxo_descricao`, `anxo_numero_item`, `anxo_texto_item`, vigências | `anxo_id` | — | — | `821` | Intervalo fechado `inicio..fim`. | `anxo_fim_vigencia = NULL` = vigência aberta. | **`anxo_texto_item` contém restrições jurídicas que NÃO existem como colunas estruturadas** (ex.: *"exceto de animais domésticos"*, *"exceto cogumelos e trufas"*). |
| 7 | `ncm` | Tabela oficial da Nomenclatura Comum do Mercosul (códigos de 2 a 8 dígitos). | `ncm_cd` (`TEXT`), `ncm_descricao`, `ncm_inicio_vigencia`, `ncm_fim_vigencia` | `ncm_cd` | — | `NcmAplicavelRepository` faz prefix match `ncma_ncm_cd = SUBSTRING(:ncm, 1, LENGTH(ncma_ncm_cd))` sem FK física para `ncm`. | `15.162` | Muitos códigos com `2022-04-01` a `9999-12-31` ou `fim_vigencia` histórico de NCMs extintos. | `ncm_fim_vigencia` pode ser `NULL` ou `9999-12-31`. | Contém códigos de 2 (`96`), 4 (`957`), 5 (`1.024`), 6 (`1.661`), 7 (`903`) e **8 dígitos (`10.521`)**. `NcmRepository` filtra `LENGTH(codigo) = 8` para itens operacionais. Preservar sempre como `TEXT` com zeros à esquerda. |
| 8 | `ncm_aplicavel` | Vincula prefixos/códigos NCM (2 a 8 dígitos) a uma `classificacao_tributaria` e a um item de `anexo`. | `ncma_id`, `ncma_cltr_id`, `ncma_anxo_id`, `ncma_ncm_cd`, `ncma_inicio_vigencia`, `ncma_fim_vigencia` | `ncma_id` | `ncma_cltr_id -> classificacao_tributaria`, `ncma_anxo_id -> anexo` | `ncma_ncm_cd` liga-se a `ncm.ncm_cd` apenas por prefixo no código Java (sem FK física). | `1.372` | Intervalo fechado `inicio..fim` (majoritariamente `2026-01-01..NULL`). | `ncma_fim_vigencia = NULL` = vigência aberta. | **Há duplicidade intencional de prefixos genéricos** (ex.: múltiplas linhas com `ncma_ncm_cd = '10'` ou `'07'` para o mesmo `cltr_id`, cada uma carregando uma exceção distinta). Ver Seções 6 e 7. |
| 9 | `excecao_ncm_aplicavel` | Lista prefixos/códigos NCM excluídos de uma linha específica de `ncm_aplicavel`. | `encm_id`, `encm_ncma_id`, `encm_ncm_cd`, `encm_inicio_vigencia`, `encm_fim_vigencia` | `encm_id` | `encm_ncma_id -> ncm_aplicavel` | `encm_ncm_cd` liga-se ao NCM consultado por prefixo `SUBSTRING(:ncm, 1, LENGTH(encm_ncm_cd))` no Java. | `75` | Intervalo fechado `inicio..fim`. | `encm_fim_vigencia = NULL` = vigência aberta. | **Não bloqueia isoladamente o `cltr_id`** se existir outro vínculo vigente em `ncm_aplicavel` sem exceção cobrindo o NCM (predicado `S` da tabela-verdade oficial). |
| 10 | `fundamentacao_legal` | Dispositivos legais da LC 214/2025 (artigo, referência normativa estruturada e texto completo). | `fdlg_id`, `fdlg_texto`, `fdlg_texto_curto`, `fdlg_referencia_normativa`, vigências | `fdlg_id` | — | — | `202` | Intervalo fechado `inicio..fim`. | `fdlg_fim_vigencia = NULL` = vigência aberta. | Fonte obrigatória para a aba `FUNDAMENTACAO` do relatório Excel do RTC Control Tower. |
| 11 | `fundamentacao_classificacao` | Relaciona `classificacao_tributaria` à sua `fundamentacao_legal` vigente. | `fdcl_id`, `fdcl_cltr_id`, `fdcl_fdlg_id`, `fdcl_inicio_vigencia`, `fdcl_fim_vigencia` | `fdcl_id` | `fdcl_cltr_id -> classificacao_tributaria`, `fdcl_fdlg_id -> fundamentacao_legal` | — | `202` | Intervalo fechado `inicio..fim`. | `fdcl_fim_vigencia = NULL` = vigência aberta. | Na 1.7.3 tem cardinalidade prática 1:1 (202 registros para 202 classificações), mas o modelo suporta N:N e histórico por vigência. |
| 12 | `tratamento_tributario` | Define o comportamento de cálculo (expressões, flags de redução, ajuste, redutor, monofasia, diferimento, crédito presumido). | `trtr_id`, `trtr_descricao`, expressões e flags booleanas/inteiras de cálculo, vigências | `trtr_id` | — | Referenciado indiretamente no motor de cálculo Java via `TratamentoClassificacaoRepository`. | `43` | Intervalo fechado `inicio..fim`. | `trtr_fim_vigencia = NULL` = vigência aberta; expressões vazias/nulas quando não aplicáveis ao regime. | **`trtr_id = 43` ("Alíquota fixa fictícia")** foi incluído pela `V0056` para o `cClassTrib 221001` apenas para simulação; nunca apresentar como alíquota definitiva de lei. |
| 13 | `tratamento_classificacao` | Associa `classificacao_tributaria` ao seu `tratamento_tributario`. | `trcl_id`, `trcl_cltr_id`, `trcl_trtr_id`, `trcl_inicio_vigencia`, `trcl_fim_vigencia` | `trcl_id` | `trcl_cltr_id -> classificacao_tributaria`, `trcl_trtr_id -> tratamento_tributario` | — | `202` | Intervalo fechado `inicio..fim`. | `trcl_fim_vigencia = NULL` = vigência aberta. | Na 1.7.3 há 1 vínculo por classificação (`202`), mas o filtro de vigência deve sempre ser aplicado. |
| 14 | `percentual_reducao` | Percentual de redução da alíquota (`0%` a `100%`) por classificação tributária **e por tributo**. | `pere_id`, `pere_cltr_id`, `pere_tbto_id`, `pere_valor` (`NUMERIC(10,4)`), `pere_inicio_vigencia`, `pere_fim_vigencia` | `pere_id` | `pere_cltr_id -> classificacao_tributaria`, `pere_tbto_id -> tributo` | — | `519` | Intervalo fechado `inicio..fim`. | `pere_fim_vigencia = NULL` = vigência aberta. | **`pere_valor` é percentual de redução sobre a alíquota padrão/referência, NÃO a alíquota efetiva.** Pode variar entre `CBS`, `IBSUF` e `IBSMun`. |
| 15 | `grupo_dfe` | Agrupamento macro de documentos fiscais eletrônicos. | `grdf_id`, `grdf_nome`, `grdf_sigla`, vigências | `grdf_id` | — | — | `5` | Intervalo fechado `inicio..fim`. | `grdf_fim_vigencia = NULL` = vigência aberta. | Organiza os tipos de DF-e em famílias operacionais. |
| 16 | `tipo_dfe` | Tipos de documentos fiscais eletrônicos (NF-e 55, NFC-e 65, NFS-e, CT-e etc.) e flags operacionais. | `tpdf_id`, `tpdf_grdf_id`, `tpdf_nome`, `tpdf_sigla`, `tpdf_permite_ncm_zero`, `tpdf_possui_tratamento_calculadora`, vigências | `tpdf_id` | `tpdf_grdf_id -> grupo_dfe` | — | `18` | Intervalo fechado `inicio..fim`. | `tpdf_fim_vigencia = NULL` = vigência aberta. | Permite filtrar classificações válidas apenas para documentos de mercadorias (ex.: NF-e / NFC-e) versus serviços (NFS-e) ou transporte (CT-e). |
| 17 | `tipo_dfe_classificacao` | Matriz de compatibilidade entre `tipo_dfe` e `classificacao_tributaria`. | `tdcl_id`, `tdcl_cltr_id`, `tdcl_tpdf_id`, `tdcl_inicio_vigencia`, `tdcl_fim_vigencia` | `tdcl_id` | `tdcl_cltr_id -> classificacao_tributaria`, `tdcl_tpdf_id -> tipo_dfe` | Usada em `TipoDfeClassificacaoRepository` para validar se o `cClassTrib` é aceito no DF-e informado. | `419` | Intervalo fechado `inicio..fim`. | `tdcl_fim_vigencia = NULL` = vigência aberta. | Essencial quando o usuário informar o tipo de operação/DF-e; evita sugerir classificações exclusivas de serviços/transporte em NF-e de mercadorias. |
| 18 | `aliquota_referencia` | Alíquotas de referência por tributo (fase de testes 2026). | `alre_id`, `alre_tbto_id`, `alre_valor` (`NUMERIC(10,4)`), `alre_inicio_vigencia`, `alre_fim_vigencia` | `alre_id` | `alre_tbto_id -> tributo` | — | `3` | **`2026-01-01` a `2026-12-31`** (ajustado pela `V0053`). | Sem `NULL` em `alre_valor` ou `alre_fim_vigencia`. | Contém exclusivamente os percentuais de 2026: `CBS 0,9000`, `IBSUF 0,1000`, `IBSMun 0,0000`. Consultas com data em 2027+ não retornam alíquota de referência na 1.7.3. |

### 2.2 Tabelas auxiliares e de outros fluxos (4 tabelas)

| # | Tabela (`rtc_reference.*`) | Finalidade funcional | Principais colunas | PK oficial | FKs declaradas | Relacionamentos no Java sem FK física | Registros (`1.7.3`) | Vigências | Valores `NULL` e significado | Cuidados de interpretação |
|---:|---|---|---|---|---|---|---:|---|---|---|
| 19 | `uf` | Unidades da Federação (código IBGE de 2 dígitos + `99` Exterior). | `uf_cd`, `uf_sigla`, `uf_nome` | `uf_cd` | — | Usada na resolução de local de operação/ente federativo. | `28` | Não possui colunas de vigência. | Sem nulos relevantes. | Necessária para validar UF da empresa/operação (ex.: BA = `29`) e futuro cálculo de IBSUF. |
| 20 | `municipio` | Municípios brasileiros (código IBGE de 7 dígitos + `9999999` Exterior). | `muni_cd`, `muni_uf_cd`, `muni_nome`, `muni_inicio_vigencia`, `muni_fim_vigencia` | `muni_cd` | `muni_uf_cd -> uf` | Usada na resolução do ente municipal do IBSMun. | `5.573` | Intervalo fechado `inicio..fim` (normalizado para `DATE` no ETL). | `muni_fim_vigencia = NULL` = município vigente. | Não participa da classificação do produto por NCM, mas participa da validação da operação (origem/destino). |
| 21 | `versao_base_dado` | Histórico interno das 74 migrações/versões aplicadas na base oficial da Receita. | `vrbd_id`, `vrbd_numero_versao`, `vrbd_data`, `vrbd_data_raw`, `vrbd_descricao` | `vrbd_id` | — | Auditoria interna da calculadora. | `74` | Registro pontual (`vrbd_data`), sem vigência. | Sem nulos críticos. | Serve para auditoria e prova de que a base atingiu `V0074` (complementa `reference_releases`). |
| 22 | `aliquota_ad_valorem` | Alíquotas *ad valorem* fixas/setoriais por tributo e opcionalmente por classificação tributária. | `aadv_id`, `aadv_tbto_id`, `aadv_cltr_id`, `aadv_valor` (`NUMERIC(10,4)`), `aadv_inicio_vigencia`, `aadv_fim_vigencia` | `aadv_id` | `aadv_tbto_id -> tributo`, `aadv_cltr_id -> classificacao_tributaria` | No SQLite oficial completo existem também tabelas `ALIQUOTA_AD_VALOREM_PRODUTO` e `EXCECAO_AD_VALOREM_PRODUTO` (fora das 22 tabelas desta fase). | `46` | Intervalo fechado `inicio..fim`. | **`37/37` linhas de IS (`tbto_id = 1`) têm `aadv_valor IS NULL`** (definido por `afterMigrate.sql`). `9` linhas de CBS/IBS têm valores numéricos (`0.0000`, `0.1000`, `0.3650`, `0.9000`, `3.2850`). | **NUNCA tratar `aadv_valor IS NULL` como alíquota zero ou isenção.** Significa alíquota pendente de definição legal/regulamentar na release 1.7.3. |

---

## 3. Relacionamentos e chaves

A tabela abaixo consolida os relacionamentos efetivos usados na resolução de regras tributárias, diferenciando **FK física declarada no banco** de **vínculo lógico implementado em JPQL/SQL no código Java oficial**.

| Origem | Destino | Colunas exatas de `JOIN` (em `rtc_reference`) | Cardinalidade | Tipo de vínculo | Exemplo real (`1.7.3`) |
|---|---|---|---|---|---|
| `ncm` | `ncm_aplicavel` | `ncma.release_id = n.release_id AND ncma.ncma_ncm_cd = SUBSTRING(n.ncm_cd, 1, LENGTH(ncma.ncma_ncm_cd))` | `N:N` (via prefixo 2–8 dígitos) | **Lógico no Java** (`NcmAplicavelRepository`, sem FK física) | `ncm_cd = '10063021'` casa com `ncma_id = 2` (`ncma_ncm_cd = '100630'`), `ncma_id = 391..393` (`'10'`), `ncma_id = 488, 506, 1311, 1329` (`'10'`). |
| `ncm_aplicavel` | `excecao_ncm_aplicavel` | `encm.release_id = ncma.release_id AND encm.encm_ncma_id = ncma.ncma_id` + filtro de prefixo `encm.encm_ncm_cd = SUBSTRING(:ncm, 1, LENGTH(encm.encm_ncm_cd))` | `1:N` | **FK física + filtro lógico de prefixo no Java** | `ncma_id = 392` (`prefixo '10'`, `cltr_id = 45`) → `encm_id = 61` (`encm_ncm_cd = '100630'`), cobrindo `10063021`. |
| `ncm_aplicavel` | `anexo` | `ncma.release_id = anxo.release_id AND ncma.ncma_anxo_id = anxo.anxo_id` | `N:1` | **FK física** | `ncma_id = 2` → `anxo_id = 1` (Anexo `I`, Item `1`: *"Arroz das subposições 1006.20 e 1006.30..."*). |
| `ncm_aplicavel` | `classificacao_tributaria` | `ncma.release_id = cltr.release_id AND ncma.ncma_cltr_id = cltr.cltr_id` | `N:1` | **FK física** | `ncma_id = 2` → `cltr_id = 14` (`cltr_cd = '200003'`). |
| `classificacao_tributaria` | `situacao_tributaria` | `cltr.release_id = sitr.release_id AND cltr.cltr_sitr_id = sitr.sitr_id` | `N:1` | **FK física** | `cltr_id = 14` → `sitr_id = 4` (`sitr_cd = '200'`, *"Alíquota reduzida"*). |
| `situacao_tributaria` | `tributo_situacao_tributaria` | `sitr.release_id = trst.release_id AND sitr.sitr_id = trst.trst_sitr_id` | `1:N` | **FK física** | `sitr_id = 4` → `trst_tbto_id IN (2, 3, 4)` (`CBS`, `IBSUF`, `IBSMun`). |
| `tributo_situacao_tributaria` | `tributo` | `trst.release_id = tbto.release_id AND trst.trst_tbto_id = tbto.tbto_id` | `N:1` | **FK física** | `tbto_id = 2` (`CBS`), `3` (`IBSUF`), `4` (`IBSMun`). |
| `classificacao_tributaria` | `tomador_especifico` | `cltr.release_id = tmes.release_id AND cltr.cltr_tmes_id = tmes.tmes_id` | `N:1` (opcional) | **FK física** (`LEFT JOIN`) | Classificações destinadas a órgãos públicos (ex.: `cltr_id = 22`, `200011`, Anexo VI). |
| `classificacao_tributaria` | `tratamento_classificacao` → `tratamento_tributario` | `cltr.cltr_id = trcl.trcl_cltr_id AND trcl.trcl_trtr_id = trtr.trtr_id` (mesmo `release_id`) | `N:N` (1:1 na 1.7.3) | **FK física** | `cltr_id = 14` → `trtr_id = 9` (*"Alíquota zero"*). |
| `classificacao_tributaria` | `fundamentacao_classificacao` → `fundamentacao_legal` | `cltr.cltr_id = fdcl.fdcl_cltr_id AND fdcl.fdcl_fdlg_id = fdlg.fdlg_id` (mesmo `release_id`) | `N:N` (1:1 na 1.7.3) | **FK física** | `cltr_id = 14` → `fdlg_id = 14` (`Art. 125`). |
| `classificacao_tributaria` | `percentual_reducao` → `tributo` | `cltr.cltr_id = pere.pere_cltr_id AND pere.pere_tbto_id = tbto.tbto_id` (mesmo `release_id`) | `1:N` (por tributo) | **FK física** | `cltr_id = 14` → `100.0000` para `CBS`, `IBSUF` e `IBSMun`. |
| `classificacao_tributaria` | `tipo_dfe_classificacao` → `tipo_dfe` → `grupo_dfe` | `cltr.cltr_id = tdcl.tdcl_cltr_id AND tdcl.tdcl_tpdf_id = tpdf.tpdf_id AND tpdf.tpdf_grdf_id = grdf.grdf_id` | `N:N` | **FK física** | `419` vínculos habilitando classificações por tipo de DF-e. |
| `tributo` | `aliquota_referencia` | `tbto.release_id = alre.release_id AND tbto.tbto_id = alre.alre_tbto_id` | `1:N` (por vigência) | **FK física** | `CBS = 0.9000`, `IBSUF = 0.1000`, `IBSMun = 0.0000` (`2026-01-01..2026-12-31`). |
| `tributo` / `classificacao_tributaria` | `aliquota_ad_valorem` | `aadv.aadv_tbto_id = tbto.tbto_id` e opcionalmente `aadv.aadv_cltr_id = cltr.cltr_id` | `1:N` | **FK física** | `46` linhas (`37` de IS com `aadv_valor = NULL`; `9` de CBS/IBS). |
| `uf` | `municipio` | `uf.release_id = muni.release_id AND uf.uf_cd = muni.muni_uf_cd` | `1:N` | **FK física** | `uf_cd = 29` (`BA`) → municípios da Bahia. |

---

## 4. Diagrama de entidades e relacionamentos

```mermaid
erDiagram
    ncm ||..o{ ncm_aplicavel : "prefixo 2-8 digitos (logica Java sem FK)"
    anexo ||--o{ ncm_aplicavel : "ncma_anxo_id"
    ncm_aplicavel ||--o{ excecao_ncm_aplicavel : "encm_ncma_id"
    classificacao_tributaria ||--o{ ncm_aplicavel : "ncma_cltr_id"

    situacao_tributaria ||--o{ classificacao_tributaria : "cltr_sitr_id"
    tomador_especifico ||--o{ classificacao_tributaria : "cltr_tmes_id (opcional)"
    situacao_tributaria ||--o{ tributo_situacao_tributaria : "trst_sitr_id"
    tributo ||--o{ tributo_situacao_tributaria : "trst_tbto_id"

    classificacao_tributaria ||--o{ tratamento_classificacao : "trcl_cltr_id"
    tratamento_tributario ||--o{ tratamento_classificacao : "trcl_trtr_id"

    classificacao_tributaria ||--o{ fundamentacao_classificacao : "fdcl_cltr_id"
    fundamentacao_legal ||--o{ fundamentacao_classificacao : "fdcl_fdlg_id"

    classificacao_tributaria ||--o{ percentual_reducao : "pere_cltr_id"
    tributo ||--o{ percentual_reducao : "pere_tbto_id"

    classificacao_tributaria ||--o{ tipo_dfe_classificacao : "tdcl_cltr_id"
    tipo_dfe ||--o{ tipo_dfe_classificacao : "tdcl_tpdf_id"
    grupo_dfe ||--o{ tipo_dfe : "tpdf_grdf_id"

    tributo ||--o{ aliquota_referencia : "alre_tbto_id"
    tributo ||--o{ aliquota_ad_valorem : "aadv_tbto_id"
    classificacao_tributaria ||--o{ aliquota_ad_valorem : "aadv_cltr_id (opcional)"

    uf ||--o{ municipio : "muni_uf_cd"
```

---

## 5. Fluxo de classificação: modelo oficial da Receita vs. consulta reversa no RTC Control Tower

### 5.1 Como o código oficial da Receita Federal funciona (validador/calculador)

No repositório oficial (`NcmAplicavelService`, `ClassificacaoTributariaRepository`, `TratamentoClassificacaoRepository`, `PercentualReducaoRepository`, `TipoDfeClassificacaoRepository`), o fluxo parte de uma **classificação já escolhida pelo usuário/ERP**:

1. Recebe `(ncm_8d, cst, cClassTrib, tipoDfe, data_operacao)`.
2. Valida existência e vigência do `NCM` de 8 dígitos em `ncm` (`NcmRepository`).
3. Resolve `classificacao_tributaria` vigente associada ao `cst` (`situacao_tributaria`) e aos tributos vigentes (`tributo_situacao_tributaria -> tributo`).
4. Valida compatibilidade do `tipoDfe` em `tipo_dfe_classificacao`.
5. Executa `NcmAplicavelService.criticar(ncm_8d, cltr_id, data)`:
   - Se a classificação **não** possui linhas vigentes em `ncm_aplicavel` (`156` de `202`), **aceita qualquer NCM**.
   - Se possui linhas vigentes em `ncm_aplicavel` (`46` de `202`), avalia a tabela-verdade `(A, E, S)` (Seções 6 e 7).
6. Recupera `tratamento_tributario`, `percentual_reducao` (por tributo), `aliquota_referencia` / `aliquota_ad_valorem` e `fundamentacao_legal`.

### 5.2 Fluxo de consulta reversa necessário no RTC Control Tower

No RTC Control Tower, o cliente informa o cadastro de produtos (tipicamente **sem** `cClassTrib` definido ou querendo auditar o `cClassTrib` atual). Portanto, a cadeia conceitual precisa ser corrigida para um fluxo **em duas camadas**:

```mermaid
flowchart LR
    P["Produto (NCM + Finalidade + Descricao + Operacao)"] --> V1["1. Validar NCM 8 digitos vigente em ncm"]
    V1 --> C1["2. Buscar candidatos em ncm_aplicavel por prefixo + tabela-verdade (A, E, S)"]
    C1 --> C2["3. Incluir hipotese regular sem restricao de NCM (ex.: 000001 / CST 000)"]
    C2 --> F1["4. Filtrar por vigencias, tributo (IBS/CBS vs IS), tipo_dfe e tomador_especifico"]
    F1 --> E1["5. Enriquecer com anexo (texto_item), tratamento_tributario, percentual_reducao, aliquota_referencia e fundamentacao_legal"]
    E1 --> D1{"6. Condicoes legais do anexo/tomador verificaveis?"}
    D1 -->|"Sim, candidato unico aderente"| OK["Correspondencia encontrada / Validado para o cenario informado"]
    D1 -->|"Multiplos candidatos ou condicao textual pendente"| PEND["Hipotese / Pendencia / Aguardando revisao humana"]
```

> [!WARNING]
> **Erro conceitual a evitar na Etapa 5B:** uma consulta direta apenas em `ncm_aplicavel` jamais retornará a tributação integral padrão (`000001`, CST `000`), pois `000001` está entre as `156` classificações **sem** registros em `ncm_aplicavel`. Sem incluir explicitamente a hipótese geral, produtos excluídos de benefícios (como arroz pet) pareceriam "sem regra" ou seriam forçados a um benefício indevido.

---

## 6. Lógica de prefixos NCM

### 6.1 Distribuição real de comprimentos na base 1.7.3

| Comprimento (dígitos) | `ncm` | `ncm_aplicavel` | `excecao_ncm_aplicavel` |
|---:|---:|---:|---:|
| 2 (Capítulo) | `96` | `68` | `0` |
| 4 (Posição) | `957` | `372` | `19` |
| 5 (Subposição 1º nível) | `1.024` | `38` | `13` |
| 6 (Subposição) | `1.661` | `85` | `3` |
| 7 (Item) | `903` | `17` | `0` |
| 8 (Subitem completo) | `10.521` | `792` | `40` |
| **Total** | **`15.162`** | **`1.372`** | **`75`** |

### 6.2 Comparação das duas lógicas de prefixo no código Java oficial

O código-fonte oficial da Receita Federal emprega **duas estratégias distintas**, conforme a tabela consultada:

1. **Classificação por NCM (`NcmAplicavelRepository` + `NcmAplicavelService`) — NÃO usa "maior prefixo vence":**
   - Matching por prefixo: `n.ncm = SUBSTRING(:ncm, 1, LENGTH(n.ncm))` (equivalente no PostgreSQL a `ncma_ncm_cd = LEFT(:ncm, LENGTH(ncma_ncm_cd))`).
   - Em vez de ordenar por `LENGTH DESC`, o serviço calcula três predicados booleanos sobre **todos** os vínculos vigentes daquela classificação (`cltr_id`) na data de referência:
     - **`A` (`temNcmAplicavel`):** existe ao menos um registro vigente em `ncm_aplicavel` do `cltr_id` cujo `ncma_ncm_cd` é prefixo do NCM consultado.
     - **`E` (`temExcecaoNcmAplicavel`):** existe ao menos um registro vigente em `excecao_ncm_aplicavel` (vinculado a um `ncm_aplicavel` vigente daquele `cltr_id`) cujo `encm_ncm_cd` é prefixo do NCM consultado.
     - **`S` (`temNcmAplicavelSemExcecao`):** existe ao menos um registro vigente em `ncm_aplicavel` do `cltr_id` cujo `ncma_ncm_cd` é prefixo do NCM consultado **e** que **não** possui nenhuma exceção vigente associada a ele em `excecao_ncm_aplicavel`.
   - **Regra oficial de decisão:**
     - Se `!A` ou `(E && !S)` → **REJEITA** (incompatível).
     - Caso contrário → **ACEITA**.

2. **Alíquota *ad valorem* por produto (`AliquotaAdValoremProdutoRepository.buscarAliquotaAdValorem`) — USA "maior prefixo vence":**
   - Filtra `a.ncm.codigo = SUBSTRING(:ncm, 1, LENGTH(a.ncm.codigo))`, com duas cláusulas `NOT EXISTS` verificando exceções em `ExcecaoAdValoremProduto`, e ordena explicitamente por `ORDER BY LENGTH(a.ncm.codigo) DESC LIMIT 1`.
   - Observação: `ALIQUOTA_AD_VALOREM_PRODUTO` não faz parte das 22 tabelas desta fase (pertence ao fluxo futuro de IS/alíquotas específicas), mas a distinção fica documentada para evitar confusão de implementação.

---

## 7. Semântica das exceções (`EXCECAO_NCM_APLICAVEL`)

### 7.1 Por que a tabela-verdade `(A, E, S)` existe

Na base oficial da Receita Federal, quando um item de Anexo abrange um capítulo inteiro (ex.: prefixo `'07'` ou `'10'`) com várias exceções, o banco frequentemente **duplica o registro genérico em `ncm_aplicavel`** — um registro para cada exceção em `excecao_ncm_aplicavel` — e, quando uma exceção precisa ser "reaberta" para um código específico, insere um novo registro específico em `ncm_aplicavel` **sem exceções associadas**.

### 7.2 Tabela-verdade completa de `NcmAplicavelService.criticar()`

| `A` (`temNcmAplicavel`) | `E` (`temExcecao`) | `S` (`temSemExcecao`) | Resultado oficial | Interpretação prática | Exemplo real na `1.7.3` |
|:---:|:---:|:---:|---|---|---|
| `0` | `0` | `0` | **REJEITA** | Nenhum prefixo da classificação cobre o NCM. | Qualquer NCM fora do anexo da classificação. |
| `1` | `0` | `1` | **ACEITA** | Existe vínculo cobrindo o NCM e nenhuma exceção o alcança. | `10063021` em `cltr_id = 14` (`200003`, Anexo I, prefixo `100630`). |
| `1` | `1` | `0` | **REJEITA** | O NCM é coberto por prefixo genérico, mas **todas** as linhas que o cobrem possuem exceção (ou nenhuma linha sem exceção existe) e uma exceção alcança o NCM. | **`10063021` em `cltr_id = 45` (`200034`, Anexo VII):** linhas `ncma_id = 391, 392, 393` (prefixo `'10'`) têm exceções `100620`, `100630`, `10064000`; `encm_id = 61` (`100630`) captura `10063021` e não há vínculo sem exceção → `A=1, E=1, S=0` → **REJEITADO**. |
| `1` | `1` | `1` | **ACEITA** | Embora haja uma exceção em um vínculo genérico, **existe outro vínculo vigente na mesma classificação sem exceção** cobrindo o NCM. | **`07108000` em `cltr_id = 45` (`200034`, Anexo VII):** o vínculo genérico `ncma_id = 376` (prefixo `'07'`) possui `encm_id = 47` (`0710`), mas existe o vínculo explícito `ncma_id = 378` (`07108000`) **sem exceção** → `A=1, E=1, S=1` → **ACEITO**. |

### 7.3 Caso emblemático da `V0073` (`07108000`)

Na migração `V0073__nova_tabela_cclasstrib_30_10_2026.sql`, a Receita Federal **excluiu `ENCM_ID = 67` (`07108000`)** da classificação `200014` (Anexo XV, `cltr_id = 25`), mantendo `ENCM_ID = 66` (`07095`). O motivo técnico-jurídico está no próprio texto do Anexo XV, item 2 (`anxo_id = 725`):
> *"Produtos hortícolas das posições 07.01, ..., 07.09 e 07.10, exceto os cogumelos e trufas classificados na subposição 0709.5 e no código 0710.80.00 da NCM/SH"*.

Como o código `07108000` abriga tanto outros hortícolas congelados (como brócolis, beneficiados pelo Anexo XV) quanto cogumelos/trufas congelados (excluídos do Anexo XV), manter `07108000` em `excecao_ncm_aplicavel` bloqueava indevidamente os hortícolas elegíveis. Removendo `ENCM_ID = 67`, a base oficial passou a aceitar `07108000` tanto em `200014` (Anexo XV, 100% redução) quanto em `200034` (Anexo VII, 60% redução), transferindo a distinção final para a **característica física/descrição do produto**.

---

## 8. Relacionamentos CST e tributos

### 8.1 Tributos existentes na base oficial (`tributo`)

| `tbto_id` | `tbto_sigla` | `tbto_nome` | `tbto_ente` | `inicio_vigencia` | `fim_vigencia` |
|---:|---|---|---|---|---|
| `1` | `IS` | Imposto Seletivo | `UNIÃO` | `2027-01-01` | `NULL` |
| `2` | `CBS` | Contribuição Social sobre Bens e Serviços | `UNIÃO` | `2026-01-01` | `NULL` |
| `3` | `IBSUF` | Imposto sobre Bens e Serviços | `ESTADO` | `2026-01-01` | `NULL` |
| `4` | `IBSMun` | Imposto sobre Bens e Serviços | `MUNICÍPIO` | `2026-01-01` | `NULL` |

### 8.2 Colisões de `cltr_cd` entre IBS/CBS e IS (fato comprovado)

Na release `1.7.3`, existem **15 códigos `cltr_cd` duplicados**, sempre opondo uma classificação de **IBS/CBS (`CBS`, `IBSUF`, `IBSMun`)** a uma classificação de **Imposto Seletivo (`IS`)**, inclusive compartilhando o mesmo código textual de CST (`000`, `200` ou `400`):

| `cltr_cd` | CST | `cltr_id` (IBS/CBS) | Descrição IBS/CBS | `cltr_id` (IS) | Descrição IS |
|---|---:|---:|---|---:|---|
| `000001` | `000` | `1` | Situações tributadas integralmente pelo IBS e CBS. | `139` | Primeiro fornecimento a qualquer título de bem |
| `000002` | `000` | `2` | Exploração de via | `140` | Arrematação em leilão público |
| `000003` | `000` | `3` | Regime automotivo - projetos incentivados (art. 311) | `141` | Transferência não onerosa de bem produzido |
| `000004` | `000` | `4` | Regime automotivo - projetos incentivados (art. 312) | `142` | Incorporação do bem ao ativo imobilizado pelo fabricante |
| `000005` | `000` | `185` | Operação com EAC destinado à mistura com gasolina A... | `143` | Consumo do bem pelo fabricante |
| `000006` | `000` | `195` | Situações tributadas integralmente pelo IBS e CBS realizadas por autônomo | `144` | Venda direta pelo fabricante ao consumidor final |
| `200001` | `200` | `12` | Serviços de transporte de bens até ZPE... | `151` | Remessa para filial/depósito fechado |
| `200002` | `200` | `13` | Fornecimento ou importação para produtor rural não contribuinte ou TAC | `152` | Remessa para terceiro para processamento e industrialização |
| `200003` | `200` | `14` | Vendas de produtos destinados à alimentação humana (Anexo I) | `153` | Remessa para adquirente por conta e ordem do fabricante |
| `200004` | `200` | `15` | Fornecimento de dispositivos médicos (Anexo XII) | `154` | Remessa para venda fora do estabelecimento |
| `200005` | `200` | `16` | Fornecimento de dispositivos médicos para órgãos públicos... (Anexo IV) | `155` | Retorno de mercadoria enviada para processamento/industrialização |
| `200006` | `200` | `17` | Situação de emergência de saúde pública... | `156` | Retorno de remessa enviada para venda fora do estabelecimento |
| `200007` | `200` | `18` | Fornecimento dos dispositivos de acessibilidade... (Anexo XIII) | `157` | Venda de bem ou serviço tributado pelo IS em operação anterior |
| `200008` | `200` | `19` | Fornecimento dos dispositivos de acessibilidade para órgãos públicos (Anexo V) | `158` | Venda em embalagem não primária de bebidas e fumo |
| `400001` | `400` | `69` | Transporte público coletivo de passageiros rodoviário e metroviário | `161` | Fornecimento de bens com o fim específico de exportação |

**Regra obrigatória de modelagem e consulta:**
- Jamais usar `cltr_cd` isoladamente como chave de busca, dicionário ou `JOIN`.
- Usar sempre `(release_id, cltr_id)` e filtrar/exibir explicitamente os tributos vinculados via `situacao_tributaria -> tributo_situacao_tributaria -> tributo`.
- Nunca transpor regras de ICMS estadual (inclusive ICMS/BA) para IBS/CBS ou IS.

---

## 9. Tratamentos, reduções e alíquotas

1. **`tratamento_tributario` (`43` registros) e `tratamento_classificacao` (`202` registros):**
   - Definem a mecânica aplicável à classificação (ex.: `trtr_id = 9` *"Alíquota zero"*, `trtr_id = 13` *"Alíquota reduzida em 60%"*, `trtr_id = 21` *"Diferimento com redução de alíquota"*).
   - **Atenção crítica (`V0056`):** `trtr_id = 43` (*"Alíquota fixa fictícia"*, associado ao `cClassTrib 221001`) existe apenas para simulação na calculadora oficial e deve ser sinalizado como fictício/simulação caso apareça em consultas.
2. **`percentual_reducao` (`519` registros):**
   - Armazena `pere_valor` por `(pere_cltr_id, pere_tbto_id)`.
   - **Representa o percentual de redução** aplicado sobre a alíquota de referência/padrão (`aliquota_efetiva = aliquota_base * (1 - pere_valor / 100)`), e **NÃO** a alíquota efetiva.
   - Exemplo: no Anexo I (`cltr_id = 14`, `200003`), `pere_valor = 100.0000` para `CBS`, `IBSUF` e `IBSMun` (redução de 100% → alíquota efetiva zero). No Anexo VII (`cltr_id = 45`, `200034`) e Anexo IX (`cltr_id = 49`, `200038`), `pere_valor = 60.0000` (redução de 60% → incide 40% da alíquota base).
3. **`aliquota_referencia` (`3` registros na 1.7.3):**
   - Contém apenas as alíquotas de teste de **2026** (`2026-01-01` a `2026-12-31`, após `V0053`): `CBS = 0,9000%`, `IBSUF = 0,1000%`, `IBSMun = 0,0000%`.
   - A tabela `ALIQUOTA_PADRAO` do SQLite oficial foi esvaziada pela migração `V0015__exclusao_aliquotas_padrao_ficticias.sql`.
4. **`aliquota_ad_valorem` (`46` registros na 1.7.3):**
   - `37/37` linhas de **IS (`tbto_id = 1`)** possuem **`aadv_valor IS NULL`**, propositalmente mantidas nulas por `afterMigrate.sql`.
   - `9` linhas de CBS/IBS contêm valores numéricos (`0.0000`, `0.1000`, `0.3650`, `0.9000`, `3.2850`).
   - **Proibição absoluta:** nunca converter `aadv_valor IS NULL` em `0` nem interpretar como isenção/alíquota zero; exibir explicitamente como *"alíquota não definida na base oficial 1.7.3"*.

---

## 10. Vigências e versões

### 10.1 Semântica de vigência comprovada no código Java

Em **todos** os repositórios oficiais inspecionados (`NcmAplicavelRepository`, `NcmRepository`, `ClassificacaoTributariaRepository`, `TratamentoClassificacaoRepository`, `PercentualReducaoRepository`, `AliquotaReferenciaRepository`, `FundamentacaoClassificacaoRepository`, `TipoDfeClassificacaoRepository`), a regra temporal é invariavelmente o **intervalo fechado**:

```sql
:data_referencia BETWEEN inicio_vigencia AND COALESCE(fim_vigencia, :data_referencia)
```

Equivalentemente em SQL/PostgreSQL:

```sql
inicio_vigencia <= :data_referencia
AND (fim_vigencia IS NULL OR fim_vigencia >= :data_referencia)
```

O filtro de vigência **deve ser aplicado em todas as tabelas participantes do `JOIN`** (`ncm`, `ncm_aplicavel`, `excecao_ncm_aplicavel`, `anexo`, `classificacao_tributaria`, `situacao_tributaria`, `tributo_situacao_tributaria`, `tributo`, `tratamento_classificacao`, `tratamento_tributario`, `percentual_reducao`, `fundamentacao_classificacao`, `fundamentacao_legal`, `tipo_dfe_classificacao`, `aliquota_referencia`).

### 10.2 Separação rigorosa de três conceitos temporais/versionais

| Conceito | Onde vive | Regra obrigatória no RTC Control Tower |
|---|---|---|
| **1. Metadados da release oficial** | `rtc_reference.reference_releases` (`source_tag`, `source_commit_sha`, `sqlite_sha256`, `flyway_max_version`, `status = 'active'`, `is_active = TRUE`) | Resolver a release ativa dinamicamente pelo índice parcial `is_active = TRUE` ou por `(source_tag, source_commit_sha, sqlite_sha256)`. **Nunca fixar `release_id` (ex.: `9`) no código e nunca usar `MAX(release_id)`.** |
| **2. Vigência normativa da regra** | Colunas `*_inicio_vigencia` e `*_fim_vigencia` de cada tabela em `rtc_reference` | Avaliar sempre por intervalo fechado em todas as tabelas unidas. Observar que `IS` inicia em `2027-01-01` e `aliquota_referencia` encerra em `2026-12-31`. |
| **3. Data de referência da operação** | Parâmetro informado pelo usuário/análise (ex.: `2026-06-01`) | Toda análise deve persistir a `data_referencia` usada junto com `source_tag`, `source_commit_sha` e `sqlite_sha256`, garantindo reprodutibilidade auditável. |

---

## 11. Estudos dos três casos obrigatórios

Todas as evidências abaixo foram executadas em modo somente leitura contra `rtc_reference` (release `1.7.3`, data de referência `2026-06-01`) e gravadas integralmente em [rule_mapping_1_7_3.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/rule_mapping_1_7_3.json).

### 11.1 Caso A — Arroz (`10063021`): alimentação humana × arroz pet (caso de regressão obrigatório)

- **NCM:** `10063021` — *"Polido ou brunido"* (`inicio_vigencia = 2022-04-01`, `fim_vigencia = 9999-12-31`).
- **Vínculos encontrados em `ncm_aplicavel`:** `8` registros, agrupados em **`4` classificações distintas**:

| `cltr_id` | `cltr_cd` | CST | Prefixo | Anexo / Item | Redução (CBS/IBSUF/IBSMun) | Fundamento | `(A, E, S)` | Crítica oficial | Condição legal no texto do Anexo (`anxo_texto_item`) |
|---:|---|---|---|---:|---:|---|:---:|---|---|
| `14` | `200003` | `200` | `100630` | Anexo `I`, item `1` | `100%` (Alíquota zero) | `Art. 125` | `(1, 0, 1)` | **ACEITO** | *"Vendas de produtos destinados à alimentação humana (Anexo I)"* — Arroz das subposições 1006.20 e 1006.30 e 1006.40.00. |
| `45` | `200034` | `200` | `10` | Anexo `VII`, item `15` | `60%` | `Art. 135` | `(1, 1, 0)` | **REJEITADO** | Cereais do cap. 10, ressalvados os do Anexo I. Exceção `encm_id = 61` (`100630`) exclui `10063021` e não há vínculo sem exceção. |
| `49` | `200038` | `200` | `10` | Anexo `IX`, itens `10` e `19` | `60%` | `Art. 138` | `(1, 0, 1)` | **ACEITO** | Item 10: sementes certificadas/legislação específica. **Item 19:** *"Sementes e cereais ... destinados diretamente à fabricação de ração para animais ou diretamente à alimentação animal, **exceto de animais domésticos**"*. |
| `98` | `515001` | `515` | `10` | Anexo `IX`, itens `10` e `19` | `60%` (Diferimento) | `Art. 138, § 2º` | `(1, 0, 1)` | **ACEITO** | Mesmas condições do Anexo IX, sujeitas às regras de diferimento da operação. |
| `1` *(sem `ncm_aplicavel`)* | `000001` | `000` | *(nenhum)* | — | `0%` (Integral) | Regra geral | *(sem restrição)* | **ACEITO** | Tributação integral pelo IBS e CBS quando nenhuma hipótese de benefício é atendida. |

**Conclusão comprovada para o caso de regressão obrigatório:**
- **Arroz `10063021` para alimentação humana:** enquadra-se em `cltr_id = 14` (`cClassTrib 200003`, CST `200`, Anexo I, redução 100%, Art. 125), **desde que** `FINALIDADE_PRODUTO = alimentação humana`.
- **Arroz `10063021` para alimentação animal de produção (agropecuária/aquicultura, não pet):** pode ser hipótese de `cltr_id = 49` (`200038`, 60%) ou `cltr_id = 98` (`515001`, diferimento 60%), exigindo confirmação de que atende ao Anexo IX, item 19.
- **Arroz `10063021` pet (animais domésticos):** é **excluído do Anexo I** (não é alimentação humana) e **excluído expressamente do Anexo IX, item 19** (*"exceto de animais domésticos"*). Logo, não tem benefício por NCM e recai na hipótese de tributação integral (`cltr_id = 1`, `cClassTrib 000001`, CST `000`), sujeita a validação humana.
- **Implicação direta:** sem `FINALIDADE_PRODUTO` (e sem distinguir animal de produção × animal doméstico), o sistema **nunca** pode afirmar tratamento definitivo para `10063021`; deve marcar como **hipótese / pendência / aguardando revisão**.

### 11.2 Caso B — Produtos hortícolas congelados (`07108000`) e impacto da `V0073`

- **NCM:** `07108000` — *"- Outros produtos hortícolas"* (`inicio_vigencia = 2022-04-01`, `fim_vigencia = 9999-12-31`).
- **Vínculos encontrados em `ncm_aplicavel`:** `19` registros, agrupados em **`4` classificações distintas** — **todas as 4 aceitas** pela tabela-verdade oficial `(A, E, S)`:

| `cltr_id` | `cltr_cd` | CST | Prefixos | Anexo / Item | Redução | `(A, E, S)` | Crítica oficial | Observação crítica |
|---:|---|---|---|---|---:|:---:|---|---|
| `25` | `200014` | `200` | `0710` | Anexo `XV`, item `2` | `100%` | `(1, 0, 1)` | **ACEITO** | `V0073` removeu `ENCM_ID = 67` (`07108000`). O texto do Anexo XV exclui *"cogumelos e trufas classificados na subposição 0709.5 e no código 0710.80.00"*, mantendo os demais hortícolas (ex.: brócolis congelado). |
| `45` | `200034` | `200` | `07` e `07108000` | Anexo `VII`, item `14` | `60%` | **`(1, 1, 1)`** | **ACEITO** | **Prova empírica da linha `1 1 1` da tabela-verdade:** `ncma_id = 376` (`07`) tem exceção `encm_id = 47` (`0710`), mas `ncma_id = 378` (`07108000`) não tem exceção. Cobre cogumelos/trufas congelados sem açúcar/edulcorantes excluídos do Anexo XV. |
| `49` | `200038` | `200` | `07` | Anexo `IX`, item `10` | `60%` | `(1, 0, 1)` | **ACEITO** | Sementes certificadas (dependendo da natureza física/finalidade). |
| `98` | `515001` | `515` | `07` | Anexo `IX`, item `10` | `60%` (Dif.) | `(1, 0, 1)` | **ACEITO** | Mesma hipótese com diferimento. |

**Conclusão comprovada:** o Caso B comprova simultaneamente que (a) uma implementação ingênua que rejeitasse `cltr_id` ao encontrar qualquer exceção quebraria o caso real `07108000` em `200034`, e (b) mesmo com `FINALIDADE_PRODUTO = alimentação humana`, o NCM `07108000` ainda exige **característica física/composição** (ser ou não cogumelo/trufa; conter ou não adição de açúcar/edulcorantes) para decidir entre `200014` (100%), `200034` (60%) ou `000001` (integral).

### 11.3 Caso C — NCMs com múltiplas classificações candidatas (`1.270` NCMs de 8 dígitos)

A consulta na base `1.7.3` comprovou que **`1.270` códigos NCM de 8 dígitos** possuem **mais de uma classificação tributária distinta** em `ncm_aplicavel`. Exemplos reais verificados:

| NCM | Descrição oficial | Qtd. `cltr_id` distintos | Classificações candidatas (`cClassTrib` / CST / Anexo) | Fator decisivo ausente no NCM |
|---|---|---:|---|---|
| `15131900` | `-- Outros` (óleos de coco/palmiste) | `5` | `200011` (Anexo VI — órgão público), `200033` (Anexo VI — nutrição enteral/parenteral), `200034` (Anexo VII — alimento humano), `200038` (Anexo IX — insumo agropecuário), `515001` (Anexo IX — diferimento) | **Finalidade**, **composição clínica** (nutrição enteral/parenteral) e **tipo de tomador** (órgão público). |
| `15132911` | `De coco mbocaya (Acrocomia totai)` | `5` | Mesmos 5 candidatos (`200011`, `200033`, `200034`, `200038`, `515001`) | Idem. |
| `25010090` | `Outros` (sal / cloreto de sódio) | `5` | `200003` (Anexo I — Cesta Básica), `200011` (Anexo VI — órgão público), `200033` (Anexo VI — enteral/parenteral), `200038` (Anexo IX — insumo), `515001` (Anexo IX — diferimento) | **Finalidade** (consumo humano × nutrição clínica × pecuária × uso industrial) e **tomador**. |
| `07011000` | `- Batata-semente` | `4` | `200014` (Anexo XV), `200034` (Anexo VII), `200038` (Anexo IX), `515001` (Anexo IX) | **Destinação** (semente agropecuária × consumo humano) e **diferimento**. |
| `07020000` | `Tomates, frescos ou refrigerados.` | `4` | `200014` (Anexo XV), `200034` (Anexo VII), `200038` (Anexo IX), `515001` (Anexo IX) | **Finalidade** e **exceções do Anexo VII** (avaliadas pela tabela-verdade `(A, E, S)`). |

---

## 12. Informações adicionais necessárias no cadastro de produtos

Com base nas colunas reais de `rtc_reference` e nas condições textuais dos anexos da LC 214/2025, classifica-se a necessidade de cada atributo do cadastro de produtos no RTC Control Tower:

| Informação no cadastro | Classificação | Por que é necessária (ou dispensável) | Cobertura na planilha Excel do projeto (`AGENTS.md`) |
|---|---|---|---|
| **NCM (8 dígitos, texto)** | **Obrigatória para determinadas regras** *(e recomendação central)* | Chave de entrada para `ncm` e para o prefix match em `ncm_aplicavel` e `excecao_ncm_aplicavel`. Sem NCM válido de 8 dígitos, o motor não consegue filtrar os 46 `cClassTrib` vinculados a NCM. | Grupo A — Recomendado (obrigatório para classificação por NCM). |
| **Descrição do produto** | **Obrigatória para determinadas regras** | Necessária para identificar restrições textuais de `anxo_texto_item` que o NCM não discrimina (ex.: cogumelo × brócolis no `07108000`; sem açúcar/edulcorantes; composição enteral/parenteral; semente certificada). | Grupo A — Obrigatório (`DESCRICAO_PRODUTO`). |
| **Finalidade / destinação** | **Obrigatória para determinadas regras** | Define a diferença entre Anexo I (alimentação humana), Anexo VII (consumo humano), Anexo IX (insumo agropecuário/alimentação animal **não doméstica**), uso industrial e consumo pet (tributação integral). | Grupo A — Opcional (`FINALIDADE_PRODUTO`), **crítica** para desempatar múltiplos candidatos. |
| **Características físicas / composição** | **Obrigatória para determinadas regras** | Exigida por anexos que restringem forma de apresentação, adição de açúcar, grau de processamento, formulação clínica ou certificação (Anexos I, VI, VII, IX, XII, XIII, XV). | Não existe coluna própria no MVP; parcialmente extraível da descrição ou tratada como **pendência de validação humana**. |
| **Dados da operação / DF-e / Tomador** | **Obrigatória para determinadas regras** | `tipo_dfe_classificacao` restringe classificações por DF-e (NF-e, NFC-e, NFS-e, CT-e); `tomador_especifico` restringe benefícios a órgãos públicos, entidades imunes ou produtor rural não contribuinte; diferimento (`CST 515`) depende da operação. | Aba `EMPRESA` / cenário de operação; ausente em análises puramente cadastrais (deve gerar status *"validado apenas para o cenário informado"* ou *"pendência"*). |
| **Unidade de medida** | **Opcional** | Não participa da classificação por `ncm_aplicavel` na 1.7.3; pode ser relevante futuramente para alíquotas *ad rem* (específicas por unidade). | Grupo A — Opcional. |
| **Categoria** | **Recomendada** | Não existe na base da Receita, mas ajuda a desambiguar descrição comercial e finalidade (ex.: departamento "Pet Shop" × "Mercearia") como sinal auxiliar de alerta/pendência. | Grupo A — Opcional. |
| **Origem da mercadoria** | **Opcional** | Relevante para ICMS/importação e contexto comparativo; não é chave em `ncm_aplicavel` na 1.7.3 (importações possuem classificações específicas de operação). | Grupo A — Opcional. |
| **CEST** | **Não necessária para IBS/CBS** *(apenas comparativo ICMS)* | Pertence exclusivamente ao regime de Substituição Tributária do ICMS estadual; não possui relação com `rtc_reference`. | Grupo A — Opcional (uso comparativo). |
| **GTIN / EAN** | **Não necessária para regras oficiais** *(opcional para identificação)* | Não existe na base oficial da Receita Federal; útil apenas para rastreabilidade do item no ERP do cliente. | Grupo A — Opcional. |
| **Marca** | **Não necessária para regras oficiais** | Irrelevante para o enquadramento legal da LC 214/2025, salvo como pista comercial secundária de linha pet/hospitalar. | Grupo A — Opcional. |

### Lacunas não verificáveis automaticamente na base oficial da Receita Federal
Mesmo com todos os 22 campos/tabelas oficiais carregados, **a base SQLite/PostgreSQL da Receita Federal não possui estrutura relacional para verificar automaticamente**:
1. Restrições textuais em linguagem natural dentro de `anxo_texto_item` (ex.: *"exceto de animais domésticos"*, *"exceto cogumelos e trufas"*, *"sem adição de açúcar"*, *"em embalagem de apresentação"*).
2. Qualificação jurídica do adquirente/tomador fora do código de `tomador_especifico` quando não informado na operação.
3. Enquadramento em regimes de diferimento (`515001`) ou suspensão que dependem do papel do remetente e do destinatário na cadeia produtiva.

---

## 13. Limitações encontradas

### Fatos comprovados na base `1.7.3` e no código oficial
1. **Apenas `46` de `202` classificações possuem vínculo em `ncm_aplicavel`:** as outras `156` aceitam qualquer NCM no validador oficial, dependendo de natureza da operação, serviço (`NBS`), tomador ou regime específico.
2. **Ambiguidade estrutural por NCM:** `1.270` NCMs de 8 dígitos possuem 2 a 5 classificações candidatas em `ncm_aplicavel`, além da hipótese regular (`000001`).
3. **Alíquotas de referência restritas a 2026:** `aliquota_referencia` só cobre `2026-01-01` a `2026-12-31` (`CBS 0,90%`, `IBSUF 0,10%`, `IBSMun 0,00%`). Não existem alíquotas de referência para 2027+ na release `1.7.3`.
4. **Imposto Seletivo sem alíquotas definidas:** `37/37` registros de IS em `aliquota_ad_valorem` têm `aadv_valor IS NULL` (vigência a partir de `2027-01-01`).
5. **Tabelas de serviços (`NBS`) e alíquotas *ad valorem* por produto não integram as 22 tabelas desta fase:** `NBS`, `NBS_APLICAVEL`, `ALIQUOTA_AD_VALOREM_PRODUTO` e `EXCECAO_AD_VALOREM_PRODUTO` permanecem fora de `rtc_reference` no escopo atual (focado em mercadorias/NCM).
6. **Presença de marcação de simulação na base oficial:** `TRTR_ID = 43` (*"Alíquota fixa fictícia"*) existe na base oficial `1.7.3` para simulação.

### Inferências arquiteturais derivadas desses fatos
- **Inferência 1:** O motor da Etapa 5B deve ser desenhado como um **motor de elegibilidade, desempate explícito e sinalização de pendências**, jamais como um "classificador automático cego de NCM → 1 único `cClassTrib`".
- **Inferência 2:** A distinção entre **alimentação animal de produção** e **alimentação animal doméstica (pet)** exige granulação clara em `FINALIDADE_PRODUTO` (ou regra explícita de pendência quando `FINALIDADE_PRODUTO = alimentação animal` genérica não especifica se é pet ou agropecuária).

---

## 14. Questões ainda não resolvidas

1. **Granularidade de `FINALIDADE_PRODUTO` na planilha de entrada:** o valor `"alimentação animal"` deve ser desdobrado em `"alimentação animal (pet/domésticos)"` versus `"alimentação animal (agropecuária/produção)"`, ou um valor genérico `"alimentação animal"` deve obrigatoriamente gerar estado `PENDENCIA` para revisão humana?
2. **Escopo de tributos no MVP (Etapa 5B):** na análise de mercadorias com `data_referencia` em 2026, o motor deve filtrar apenas tributos vigentes na data (excluindo `IS`, que inicia em `2027-01-01`) e sinalizar `IS` apenas como aviso informativo para 2027+?
3. **Filtro padrão de `tipo_dfe` quando o cliente não informa a operação:** para cadastros puramente de mercadorias (planilha `PRODUTOS` sem operação especificada), devemos assumir como cenário padrão `NF-e (55)` / `NFC-e (65)` com aviso explícito *"validado apenas para cenário NF-e/NFC-e"* ou retornar todas as classificações de mercadoria sem filtrar por DF-e?
4. **Inclusão futura de `ALIQUOTA_AD_VALOREM_PRODUTO` / `NBS`:** para o MVP de mercadorias em 2026, manteremos estritamente as 22 tabelas atuais de `rtc_reference` (sem `IS` por produto e sem serviços `NBS`)?
5. **Tratamento de `TRTR_ID = 43` (`221001`):** caso um produto ou cenário toque essa classificação, devemos bloqueá-la com alerta de *"alíquota fixa fictícia (simulação na base 1.7.3)"*?

---

## 15. Recomendações para a futura Etapa 5B

Antes de iniciar a codificação do motor de classificação tributária na **Etapa 5B**, recomenda-se adotar os seguintes requisitos de arquitetura e testes:

1. **Implementar exatamente a tabela-verdade oficial `(A, E, S)`** de `NcmAplicavelService.criticar()` em função pura, testável e isolada em `src/rtc_control_tower/rules/`, nunca na camada Streamlit.
2. **Resolver sempre a release ativa dinamicamente** (`is_active = TRUE` ou tupla `(source_tag, source_commit_sha, sqlite_sha256)`) e propagar `(release_id, source_tag, source_commit_sha, sqlite_sha256, data_referencia)` em todo objeto de resultado.
3. **Usar `(release_id, cltr_id)` como chave única de classificação** e sempre anexar a lista de tributos (`CBS`, `IBSUF`, `IBSMun`, `IS`) resolvida via `situacao_tributaria -> tributo_situacao_tributaria -> tributo`.
4. **Aplicar vigência em intervalo fechado (`inicio <= data AND (fim IS NULL OR fim >= data)`) em todas as tabelas do `JOIN`.**
5. **Sempre incluir a hipótese regular (`000001` / CST `000`)** no conjunto de avaliação quando um produto não satisfizer as condições de finalidade/características dos anexos ou quando houver ambiguidade não resolvida.
6. **Modelar estados explícitos conforme `AGENTS.md`:** `CORRESPONDENCIA_ENCONTRADA`, `HIPOTESE`, `PENDENCIA`, `DIVERGENCIA`, `AGUARDANDO_REVISAO` e `VALIDADO_CENARIO_INFORMADO` — preservando no resultado o texto integral de `anxo_texto_item` e `fdlg_referencia_normativa` para fundamentação auditável.
7. **Proteger contra interpretação indevida de `NULL` e valores fictícios:** manter `aadv_valor IS NULL` como *"não definido na base oficial"* e sinalizar `trtr_id = 43` como *"fictício/simulação"*.
8. **Criar suíte obrigatória de testes unitários e de integração na Etapa 5B** cobrindo, no mínimo:
   - Caso A: `10063021` arroz alimentação humana (`200003`, 100%) × arroz pet (`000001` / pendência, nunca Anexo I nem Anexo IX) × arroz sem finalidade informada (`PENDENCIA`).
   - Caso B: `07108000` comprovando a linha `(1, 1, 1)` da tabela-verdade oficial (`200034` aceito junto com `200014`) e a exigência de validação de característica física (hortícola × cogumelo/trufa).
   - Caso C: NCMs com 4–5 candidatos (`15131900`, `25010090`) retornando hipóteses ordenadas e `PENDENCIA` quando faltam atributos.
   - Colisões de `cltr_cd` (`000001`, `200003`, `400001`) garantindo separação absoluta entre IBS/CBS e IS.
   - Vigências de fronteira (`2026-01-01`, `2026-12-31`, `2027-01-01`).
