# Núcleo do Motor Determinístico — Arquitetura e Validação (Etapa 5C.1)

**Projeto:** RTC Control Tower  
**Etapa:** 5C.1 / Complementação 5C.1.1 — Núcleo do Motor Determinístico *(análise preliminar somente leitura; sem enquadramento automático definitivo e sem cálculo financeiro)*  
**Base oficial utilizada:** Release `1.7.3` | Commit `354241487cc78173aa4836084b4a29c4da29d353` | Flyway `V0074`  
**SHA-256 SQLite (`calculadora-pro.db`):** `2106EFF0E4FBAAC61BEE183A1F3A00914FE07BAACC2D361F091F8C794439CD52`  
**Complementação 5C.1.1:** [16-cobertura-classificacoes-sem-vinculo-ncm.md](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/architecture/16-cobertura-classificacoes-sem-vinculo-ncm.md)  
**Evidências de execução:** [engine_5c1.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c1.json) e [engine_5c11_no_ncm_link.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c11_no_ncm_link.json)

---

## 1. Arquitetura e Responsabilidades dos Módulos

O núcleo determinístico foi implementado em `src/rtc_control_tower/engine/` com 7 módulos independentes, tipagem estrita (`dataclasses`, `Enum`, `date`, `Decimal`) e tratamento explícito de erros:

| Módulo | Responsabilidade |
|---|---|
| [engine_result.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/src/rtc_control_tower/engine/engine_result.py) | Define todos os enums (`ValidacaoTecnicaReceita`, `ResultadoEnquadramento`, `OrigemInformacaoFinalidade`, `StatusVerificacaoFinalidade`, `CategoriaRelatorio`, `CoberturaReleaseOficial`, `CoberturaNormativa`, `FinalidadeProduto`, `DestinacaoAnimal`) e dataclasses imutáveis de entrada, evidência, rastreabilidade e resultado (`EngineAnalysisResult.to_dict()`). |
| [reference_resolver.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/src/rtc_control_tower/engine/reference_resolver.py) | Bloqueia qualquer DSN remoto (`assert_local_readonly_dsn`), abre conexão PostgreSQL local em modo `read_only = True` e resolve a release oficial **exclusivamente pela tripla `(source_tag, source_commit_sha, sqlite_sha256)`**. Nunca utiliza `release_id` fixo, `MAX(release_id)`, somente `is_active` ou somente `status`. Lança `ReferenceReleaseError` se não houver correspondência inequívoca. |
| [product_validator.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/src/rtc_control_tower/engine/product_validator.py) | Valida `COD_PRODUTO`, `DESCRICAO_PRODUTO`, NCM de 8 dígitos preservando zeros à esquerda, `FINALIDADE_PRODUTO`, `DESTINACAO_ANIMAL` (condicional apenas a `ALIMENTACAO_ANIMAL`), procedência (`DECLARACAO_USUARIO` / `NAO_VERIFICADA`), ausência de `TIPO_DFE` (sem presumir 55/65) e sinaliza `CARACTERISTICAS_COMPLEMENTARES` como texto livre auxiliar não comprobatório. |
| [official_critique.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/src/rtc_control_tower/engine/official_critique.py) | Reproduz fielmente a tabela-verdade `(A, E, S)` de `NcmAplicavelService.criticar()` (rejeita se `!A` ou `(E && !S)`; aceita nos demais casos; aceita sem crítica de NCM quando a classificação não possui linhas em `ncm_aplicavel`; retorna `NAO_EXECUTADA` sem NCM de 8 dígitos). |
| [ncm_exception_evaluator.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/src/rtc_control_tower/engine/ncm_exception_evaluator.py) | Calcula os predicados `(A, E, S)` a partir dos vínculos vigentes de `ncm_aplicavel` e `excecao_ncm_aplicavel`, sem descartar candidatos por especificidade de prefixo e sem inferir características físicas por aproximação textual. |
| [ncm_candidate_finder.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/src/rtc_control_tower/engine/ncm_candidate_finder.py) | Executa consultas SQL 100% parametrizadas e somente leitura em `rtc_reference` com vigência em intervalo fechado (`inicio <= :data AND (fim IS NULL OR fim >= :data)`), hidratando `ncm`, `ncm_aplicavel`, `excecao_ncm_aplicavel`, `anexo`, `classificacao_tributaria`, `situacao_tributaria`, `tributo_situacao_tributaria -> tributo`, `tratamento_*`, `fundamentacao_*`, `percentual_reducao`, `tipo_dfe_*` e `aliquota_referencia`. Identifica sempre cada classificação por `cltr_id` (nunca apenas `cltr_cd`). |
| [deterministic_engine.py](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/src/rtc_control_tower/engine/deterministic_engine.py) | Orquestra o pipeline preliminar da Etapa 5C.1, mantendo `VALIDACAO_TECNICA_RECEITA` separado de `RESULTADO_ENQUADRAMENTO` e garantindo que **nenhum candidato seja promovido automaticamente a `VALIDADO` definitivo** nesta etapa. |

---

## 2. Decisões Técnicas e Regras Estruturais Preservadas

1. **Não mistura de regras de prefixo:** `NcmCandidateFinder` e `ncm_exception_evaluator` reproduzem exatamente `NcmAplicavelService.criticar()` (tabela-verdade `A/E/S`), sem aplicar `ORDER BY LENGTH DESC LIMIT 1` (que pertence exclusivamente a `AliquotaAdValoremProdutoRepository`).
2. **Separação dos 5 conceitos de alíquota (`RateStructureMetadata`):** o resultado preserva explicitamente `aliquota_referencia_base`, `aliquota_padrao_fixada`, `reducao_legal_aliquota` (Art. 347 da LC 214/2025: `-0,1 p.p.` na CBS 2027–2028, ressalvados combustíveis arts. 172–180), `percentual_reducao_tratamento` e `aliquota_efetivamente_aplicavel = "NAO_CALCULADA_NA_ETAPA_5C1"`. Os `37/37` valores `NULL` de IS nunca são convertidos em zero, e as alíquotas da MP 1.399/2026 não foram misturadas à release `1.7.3`.
3. **Proteção contra simulação fictícia (`TRTR_ID = 43`):** qualquer classificação vinculada a `trtr_id = 43` (`221001`) recebe `RESULTADO_ENQUADRAMENTO = SIMULACAO` e é excluída de qualquer resultado real.
4. **Limitação explícita — Escopo empresarial e recolhimento em 2026 (Art. 348 da LC 214/2025):**
   - Este núcleo realiza análise cadastral preliminar por produto/NCM e **não** determina o valor tributário efetivamente devido pela empresa.
   - Em 2026 (ano de teste), o sistema **não conclui** que uma empresa está dispensada de recolhimento nem presume compensação automática: a dispensa prevista no **art. 348 da LC 214/2025** depende do cumprimento das obrigações acessórias aplicáveis, e operações de optantes pelo **Simples Nacional** possuem tratamento próprio.

---

## 3. Cobertura dos Cenários Executados e Divergências Empíricas Descobertas

Foram executados **22 cenários reais** contra o PostgreSQL local (`rtc_reference`, `release 1.7.3`), gravados em [engine_5c1.json](file:///c:/Meus%20Projetos/Python/Aplicativos/Serwer/Desktop/RTC-Control-Tower/docs/test_evidence/engine_5c1.json), priorizando **TC-A01 a TC-E03** e incluindo validações de vigência (`TC-F04`), simulação (`TC-G06`), incompatibilidade de DF-e (`TC-H02`) e cobertura de 2027 (`TC-I04`).

### Divergências empíricas encontradas frente ao catálogo 5B (não alteradas silenciosamente)

Seguindo a regra obrigatória da Seção 11 (*não modificar o catálogo apenas para fazer testes passarem; apresentar evidência e causa*):

1. **`TC-E01` (NCM `85171300` — Smartphone):** na execução real contra `rtc_reference` (`1.7.3`), o NCM `85171300` **possui 2 candidatos vigentes em `ncm_aplicavel`**:
   - `cltr_id = 19` (`200008`, Anexo V — dispositivos de acessibilidade adquiridos por órgãos da administração pública);
   - `cltr_id = 42` (`200031`, Anexo V — dispositivos de acessibilidade para pessoas com deficiência, redução de 60%).
   - Como prova complementar de NCM sem nenhum vínculo em `ncm_aplicavel` na base `1.7.3`, foi validado também `01012100` (*Reprodutores de raça pura*), que retorna `0` candidatos e mantém `PENDENTE` sem atribuir `000001` automaticamente.
2. **`TC-D01` (Colisão `000001` em `2026-06-01`):** na base oficial `1.7.3`, `cltr_id = 139` (`000001` de IS) possui `cltr_inicio_vigencia = 2027-01-01`. Logo, em `2026-06-01` apenas `cltr_id = 1` (IBS/CBS) está vigente; a colisão simultânea vigente (`{1, 139}`, `{14, 153}`, `{69, 161}`) ocorre a partir de `2027-01-01` (comprovada nos testes de integração em `2027-06-01`).

---

## 4. Segurança e Somente Leitura

- Todas as conexões utilizam `open_readonly_connection()` com `assert_local_readonly_dsn()` (bloqueando qualquer host remoto) e `conn.read_only = True`.
- Todas as queries SQL são 100% parametrizadas (`%s`), sem SQL dinâmico com interpolação de entrada do usuário, sem `service_role`, sem migrations e sem qualquer escrita em `rtc_reference`.
