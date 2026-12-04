# Article 3, Phase 2 (estimation on outcomes) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every estimate the pre-analysis plan registers (doi:10.5281/zenodo.24786877, tag `pap-v1.0`): the two primary contrasts, the per-condition families, the secondary outcomes, the OSS contrast, path 1, the wild bootstrap check, Checks 1-12 and the descriptive resource comparison. The code is written and tested on simulated outcomes first; the outcome files are opened last, once, after the author's go-ahead.

**Architecture:** The Phase 1 layout is kept: one script per step, numbered after 09, reading `data/derived/` and writing `results/`. Sample variants for the checks are built by the Phase 1 scripts with new options, never by copies of them. The wild bootstrap is a module beside `comum.py`. Outcomes join the analysis sample by `id_aih` only inside `11_estimacao.py`. Scripts that read raw DATASUS files (09, 12) run on the author's computer in resumable calls; the rest runs in the cloud.

**Tech Stack:** Python 3.10 with numpy, pandas, scipy, statsmodels (as Phase 1); pytest.

**Spec:** `pap/pap.tex` (the registered plan; it wins over this plan) and `docs/superpowers/specs/2026-11-30-artigo3-hospitais-design.md`. Section numbers below are the plan's ("PAP §8").

## Global Constraints

- Commits are authored by `Caio A. F. Cunha <22238300+Caioalexnes@users.noreply.github.com>`, with no `Co-Authored-By` or other trailer. Every edit and commit is shown to the author and approved first.
- Code is committed before it runs on real data; results go in a separate commit.
- No script reads `data/derived/sih/desfechos_<ano>.csv.gz` or a raw outcome field (`MORTE`, `COBRANCA`, `DIAS_PERM`, `VAL_TOT`) on real data before Task 9's gate. Tests use synthetic files only.
- Every rule, value and check is the PAP's. A departure is written in `pap/implementation_notes.md` with its date and reason before the run that uses it, and the paper reports it.
- Outcomes (PAP §5): death `MORTE` = 1; transfer `COBRANCA` = `31`; length of stay `DIAS_PERM` (days, all admissions, no trimming); joint outcome death or transfer. Binary outcomes in percentage points (indicator × 100).
- Inference (PAP §8): clustered by `munic_res`, factor G/(G−1)·(N−1)/(N−K), t with G−1 df; Holm at family-wise 5%; WRE with B = 9,999, Rademacher weights by residence municipality, null imposed, restricted LIML, equal-tailed p-value.
- English with American spelling in code, notes and results.

## Review Focus

1. **An admission of the sample with no outcome row, or two** (a `desfechos` file missing a year, an `id_aih` repeated). The join is one to one; missing rows are counted per outcome and reported, never dropped silently; a duplicate stops the run. *Test in Task 6.*
2. **Outcome codes read as numbers** (`MORTE` `1.0`, `COBRANCA` `31` or ` 31`). Codes are read as text and stripped; `COBRANCA` is zero-padded to two characters; anything else is invalid and counted. *Test in Task 6.*
3. **A check whose sample or design cannot identify a contrast** (no OSS hospital left under one OSS definition in a state-year, collinear instruments). The estimate fails into a row with a note; the run continues. *Test in Task 6.*
4. **A Holm family with a failed member.** The failed member enters the family with p = 1 (the family keeps its size) and its row says so. *Test in Task 6.*
5. **Clusters with one admission or with no variation of a type** in the bootstrap. The WRE gives the same p-value as a brute-force bootstrap on the same draws. *Test in Task 5.*

---

### Task 1: Resource inputs from the CNES (no outcome)

**Files:**
- Modify: `pap/implementation_notes.md`
- Run (author's computer): `code/09_recursos.py` (unchanged)

- [ ] **Step 1:** Find the unit of `HORAHOSP` in an official CNES document (registration manual or form instructions, Ministério da Saúde/DATASUS). Record the document, its URL or file, the page and the quoted definition in the notes. If no official document states it, write that and keep "as recorded".
- [ ] **Step 2:** Run `python code/09_recursos.py` on the author's computer in calls of at most 140 s until it exits 0 (`data/derived/recursos.csv.gz`). Expected: one part per state and year, 297 parts.
- [ ] **Step 3:** Record in the notes the counts the script prints (hospitals with beds per year, files missing, the share of SUS beds), with the code commit used. Commit the notes only: `Resource inputs from the CNES: hours unit and run notes`.

### Task 2: Sample variants for Checks 4, 6 and 9

**Files:**
- Modify: `code/02_hospitais.py`, `code/04_distancias.py`, `code/06_amostra.py`, `pap/implementation_notes.md`, `README.md`
- Test: `tests/test_hospitais.py`, `tests/test_distancias.py`, `tests/test_amostra.py`

**Interfaces:**
- Produces:
  - `02_hospitais.VARIANTES = ('principal', 'so_contratos', 'sem_duvida', 'continuo')` and `tipo_variante(hm: DataFrame, variante: str) -> Series` (the `tipo` of each hospital-month under the variant, from the columns `tipo`, `nat_jur`, `oss_instrumento`, `oss_continuo`, `oss_duvida` of `hospitais_mes`);
  - `04_distancias.py --variante V` (default `principal`) writes `data/derived/distancias_<V>.csv.gz` for V ≠ principal; `--minimo` keeps writing `distancias_minimo<N>.csv.gz`;
  - `06_amostra.py --variante V`, `--minimo N`, `--com-eletivas` (at most one of them) read the matching distances file (and, for a variante, the matching types) and write `data/derived/amostra_<rotulo>.csv.gz` and `results/07_exclusoes_<rotulo>.csv`, with `rotulo` in `so_contratos, sem_duvida, continuo, minimo6, minimo24, com_eletivas`; with no option the outputs are the Phase 1 ones, byte for byte.

- [ ] **Step 1: Write the failing tests**
  - `test_tipo_variante` (test_hospitais): on a toy `hospitais_mes` with one hospital under a termo de colaboração, one doubtful month and one month inside a continuous zone: `principal` returns `tipo` unchanged; `so_contratos` gives the termo months the CNES type (`tipo_hospital(nat_jur, oss=False)`); `sem_duvida` gives every month with `oss_duvida == 'S'` the type `indefinido`; `continuo` gives every month with `oss_continuo == 'S'` the type `oss`; an unknown variant raises `ValueError`.
  - `test_distancias_variante_file` (test_distancias): `principal(raiz, variante='sem_duvida')` writes `distancias_sem_duvida.csv.gz`, leaves `distancias.csv.gz` untouched, and a hospital whose year is mostly `indefinido` is not a candidate.
  - `test_amostra_variants` (test_amostra, on the synthetic files of the existing end-to-end test): with no option the outputs equal the existing ones; `com_eletivas` keeps the rows with `CAR_INT` 01 and has no `eletiva` row in its exclusions; `minimo6` reads `distancias_minimo6.csv.gz`; two options together raise.
- [ ] **Step 2:** Run `pytest tests/test_hospitais.py tests/test_distancias.py tests/test_amostra.py -q`. Expected: the new tests FAIL.
- [ ] **Step 3:** Implement. In 06, `com_eletivas` passes `car_int_eletivo=()` to `populacao`; distances stay the main ones (capable hospitals are counted on urgent admissions). Each run's parts folder is distinct per `rotulo`.
- [ ] **Step 4:** Run the full suite. Expected: all pass, Phase 1 tests unchanged.
- [ ] **Step 5: Commit** code and tests: `Sample variants for the checks (OSS definitions, capable-hospital minimum, elective admissions)`.
- [ ] **Step 6:** In the cloud run copy (code at the commit of Step 5; stage `data/derived/sih/volume_hospital.csv.gz` from the author's computer), run 04 with `--variante so_contratos|sem_duvida|continuo` and `--minimo 6|24`, then 06 with each option. Record the exclusion counts and sample sizes in the notes; commit notes and the six `results/07_exclusoes_<rotulo>.csv`: `Sample variants built (no outcome read)`.

### Task 3: Admission margin (Check 12; no outcome)

**Files:**
- Create: `code/10_margem.py`, `tests/test_margem.py`
- Modify: `pap/implementation_notes.md`

**Interfaces:**
- Consumes: `amostra.csv.gz` (population rows: `munic_res`, `condicao`, `ano`), `distancias.csv.gz`, `municipios.csv.gz` (`populacao_<ano>`), `comum.regressao` (with `pesos`).
- Produces: `results/10_margem.csv` with columns `condicao, instrumento, coef, ep, p, n_celulas, clusters, sinalizado`; `celulas(amostra, distancias, municipios) -> DataFrame` (one row per municipality, condition and main year of the distance table: `n`, `populacao`, `por_mil`, the three instruments, the municipal controls, `uf_ano`).

- [ ] **Step 1: Write the failing tests:** `test_cells_zero_filled` (a municipality-condition-year with no admission has `n == 0` and stays; years 2020-2021 are out); `test_margin_recovers_slope` (synthetic cells where `por_mil = 2 + 0.5·z_filantropico + noise`: the coefficient of `z_filantropico` is within 0.05 of 0.5, the others are near 0, `sinalizado` is True only for it); `test_weights_are_population`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement `celulas` and `margem(celulas) -> DataFrame`: per condition, WLS of `por_mil` on `z_filantropico, z_lucrativo, z_oss` with `d_qualquer, log_populacao, urbanizacao, idhm`, absorbed `uf_ano`, weights `populacao`, clustered by municipality; `sinalizado = p < 0.05` (PAP Check 12).
- [ ] **Step 4:** Run the tests. Expected: PASS. Run the full suite.
- [ ] **Step 5: Commit** code and tests: `Admission margin (Check 12): admissions per resident on the instruments`.
- [ ] **Step 6:** Run in the cloud on the real files. Commit `results/10_margem.csv` and a notes entry (cells, flags): `Admission margin on real data (no outcome read)`.

### Task 4: Specifications of every registered estimate

**Files:**
- Create: `code/especificacoes.py`, `tests/test_especificacoes.py`

**Interfaces:**
- Produces: `estimativas(sinalizadas: tuple = ()) -> list[dict]` (the flagged conditions come from `results/10_margem.csv`); below, `ESTIMATIVAS` is its value: a list, one dict per registered estimate group, with keys `caminho` (`iv`, `iv_2tipos`, `ajuste`), `especificacao` (name), `amostra_arquivo` (`amostra` or `amostra_<rotulo>`), `filtro` (None, `sem_capitais`, `proprio_municipio`), `fes` (list of lists), `controles`, `endogenas`, `instrumentos`, `flag` (`amostra_iv`, `amostra_iv2` or None for path 1), `anos` (main years or with covid), `desfechos` (tuple), `amostras` (`conjunta` and/or conditions), `familia` (None or a family name). And `familias() -> dict[str, list[tuple]]` naming the members of each Holm family.
- The table, from PAP §§7-9 (path 2 uses `07_primeiro_estagio` CONTROLES and fes; path 1 uses `08_poder.FES_AJUSTE`):

| especificacao | caminho | what changes from `principal` | desfechos | amostras |
|---|---|---|---|---|
| principal | iv | — | morte, transferencia, dias, morte_ou_transferencia | conjunta + 4 conditions |
| ajuste | ajuste | path 1 | same four | conjunta + 4 conditions |
| c1_com_covid | iv | years 2015-2025 | morte | conjunta |
| c2_regiao_saude_ano | iv | `regiao_ano` for `uf_ano` | morte | conjunta |
| c3_sem_capitais | iv | `capital` False | morte | conjunta |
| c4_minimo6, c4_minimo24 | iv | `amostra_minimo6/24` | morte | conjunta |
| c6_com_eletivas | iv | `amostra_com_eletivas` | morte | conjunta |
| c7_charlson_todos | iv | `charlson_todos_cat` | morte | conjunta |
| c8_dois_tipos | iv_2tipos | two-type design | morte | conjunta |
| c9a_so_contratos, c9b_sem_duvida, c9c_continuo | iv | `amostra_<rotulo>` | morte | conjunta |
| c10_proprio_municipio | ajuste | `munic_mov == munic_res` | morte | conjunta |
| c11_diag4 (iv and ajuste) | both | `diag4` for `diag3` | morte | conjunta |
| c12_sem_sinalizadas | iv | only if `results/10_margem.csv` flags a condition: the pooled sample without the flagged conditions | morte | conjunta |

Check 5 is the `morte_ou_transferencia` outcome of `principal`. Families: `primaria` (principal, morte, conjunta, filantropico and lucrativo); `condicao_filantropico` and `condicao_lucrativo` (principal, morte, the four conditions); `transferencia` and `dias` (principal, conjunta, the two private types). OSS rows and all other rows have no family.

- [ ] **Step 1: Write the failing tests:** `test_c12_only_when_flagged` (`ESTIMATIVAS` built with no flagged condition has no `c12_sem_sinalizadas`; with `ic` flagged it has one, whose `amostras` exclude `ic`); `test_primary_family` (exactly two members, both principal/morte/conjunta); `test_condition_families_have_four`; `test_every_check_listed` (the specification names above, no others); `test_paths_use_phase1_specs` (principal's fes equal `07_primeiro_estagio.fes('principal')`; ajuste's equal `08_poder.FES_AJUSTE`).
- [ ] **Step 2-4:** Run (FAIL), implement, run (PASS).
- [ ] **Step 5: Commit:** `Specifications of the registered estimates and checks`.

### Task 5: Wild cluster bootstrap (WRE)

**Files:**
- Create: `code/wre.py`, `tests/test_wre.py`

**Interfaces:**
- Consumes: the prepared arrays of `comum.prepara` (`y`, `X`, `W`, `Z`, `g`, already net of the absorbed fixed effects).
- Produces: `wre(P: dict, j: int, B: int = 9999, semente: int = 20261203) -> dict` with `t` (the 2SLS clustered t of endogenous column j), `p` (equal-tailed), `B`.

- [ ] **Step 1: Write the failing tests:** `test_matches_brute_force` (on a 2,000-row panel with 60 clusters, three endogenous types and three instruments, B = 199: the p-value equals that of a loop that builds y* and X* row by row with the same Rademacher draws and reruns `comum.mqo2e`, to 1e-10); `test_size_on_toy_maps` (on `05_estimadores.mapa` with zero effects, 200 replications, B = 199: rejection at 5% between 2% and 9%); `test_single_admission_cluster` (a cluster with one row does not raise); `test_deterministic` (same seed, same p).
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement. The algorithm (Davidson and MacKinnon 2010; Roodman et al. 2019, several endogenous regressors), with W partialled out of y, X and Z first:
  1. Restricted structural fit under βj = 0 by LIML of y on X₋ⱼ with instruments Z: κ = smallest eigenvalue of (Y'M_Z Y)⁻¹(Y'Y) with Y = [y, X₋ⱼ]; β̃ from the k-class formula; ũ = y − X₋ⱼβ̃.
  2. Efficient first stage: Π̃ = coefficients of X on [Z, ũ], keeping the Z rows; ṽ = X − ZΠ̃.
  3. For b = 1..B, Rademacher v_g by cluster: y* = X₋ⱼβ̃ + ũ·v_g, X* = ZΠ̃ + ṽ·v_g; t*_b = 2SLS t of column j with the clustered variance of `comum.mqo2e` (same small-sample factor).
  4. Compute t*_b from cluster sums, not rows: with Z_g'Z_g, Z_g'ũ_g, Z_g'ṽ_g, Z_g'(ZΠ̃)_g and the same for X₋ⱼβ̃ stored per cluster, every bootstrap cross-product is a sum over G clusters of v_g-weighted terms, so one replication costs O(G·k²), not O(N).
  5. p = 2·min(share of t* ≤ t, share of t* ≥ t), capped at 1.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5: Commit:** `Restricted efficient wild cluster bootstrap (WRE) of the 2SLS t`.

### Task 6: Outcomes and estimation

**Files:**
- Create: `code/11_estimacao.py`, `tests/test_estimacao.py`

**Interfaces:**
- Consumes: Task 4's `estimativas(sinalizadas)` and `familias()`; Task 5's `wre`; `05_estimadores.iv`, `ajuste`, `f_sw`; `06_amostra.le_amostra`; the `desfechos_<ano>` files (`id_aih, morte, cobranca, dias_perm, dt_saida, uti_dias, val_tot`, text).
- Produces: `results/11_estimativas.csv` with columns `caminho, especificacao, desfecho, amostra, contraste, coef, ep, ic_inf, ic_sup, p, familia, p_holm, p_wre, f_sw, n, clusters, media_publico, perdidos, nota`; `results/11_desfechos.csv` (per outcome and year: rows, valid, invalid, missing join); functions `desfechos(d: DataFrame) -> DataFrame` (adds `morte`, `transferencia`, `dias`, `morte_ou_transferencia` per Global Constraints, NaN when invalid) and `holm(p: Series) -> Series`.

- [ ] **Step 1: Write the failing tests**
  - `test_outcome_codes`: `MORTE` `'1'`, `'1.0'` → 100; `'0'` → 0; `'2'`, `''` → NaN; `COBRANCA` `'31'`, `' 31'`, `31` → 100; `'41'` → 0; `''` → NaN; `DIAS_PERM` `'-1'` → NaN; the joint outcome is NaN if either part is.
  - `test_join_one_to_one`: a duplicated `id_aih` in a desfechos file raises; an admission with no outcome row is counted in `11_desfechos.csv` and left out of that outcome only.
  - `test_holm`: (0.01, 0.04) → (0.02, 0.04); a NaN member counts as p = 1.
  - `test_failed_check_is_a_row`: a variant sample with no OSS hospital gives rows with `nota` and NaN estimates, and the run finishes.
  - `test_end_to_end_synthetic`: on synthetic files (the toy world of `05_estimadores` written as `amostra.csv.gz` plus synthetic `desfechos` with a known 2-point nonprofit effect), the script writes both files, the primary nonprofit estimate is within its 95% interval of 2, `p_wre` is filled for the two primary rows only, and `media_publico` equals the mean death rate of public admissions.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement `principal(raiz)`: read each sample file once, join outcomes, loop over `ESTIMATIVAS`, compute F (Wald form, `f_sw`) for every path 2 row and write `nota = 'F abaixo de 10'` where it is below 10 (PAP §9), Holm by family, WRE for the two primary rows. Resumable by estimate (a part per specification, as 07), with the code-and-input fingerprint of `06_amostra.pasta_partes`.
- [ ] **Step 4:** Run the tests, then the full suite. Expected: PASS.
- [ ] **Step 5: Commit:** `Estimation of the registered contrasts, checks and bootstrap (code; tested on synthetic outcomes)`.

### Task 7: SUS admissions, survivors, patient-days and value paid by hospital (resource denominators)

**Files:**
- Create: `code/12_recursos_sih.py`, `tests/test_recursos_sih.py`

**Interfaces:**
- Consumes: the raw RD files through `dbc.py` and the file list and part helpers of `01_sih.py`; fields `IDENT`, `N_AIH`, `CNES`, `DT_INTER`, `MORTE`, `DIAS_PERM`, `VAL_TOT`.
- Produces: `data/derived/sih/recursos_sih.csv.gz` (`cnes, ano, internacoes, obitos, dias, valor`), years of admission 2015-2025, all diagnoses, `IDENT` 1 (final review M6, 03/12/2026: admissions stay `IDENT` 1; deaths, days and value are summed over `IDENT` 1 and 5 records); parts per RD file, resumable within `--segundos` (default 90), as `01_sih.py`.

- [ ] **Step 1: Write the failing tests:** `test_aggregates_per_hospital_year` (synthetic DBF: two hospitals, deaths, days and values sum correctly; an `IDENT` 5 row is out; an admission of 2014 is out); `test_within_file_duplicates` (a repeated `N_AIH` counts once, the later competence kept, and the count of duplicates is reported); `test_resume` (a second call skips done parts).
- [ ] **Step 2-4:** Run (FAIL), implement, run (PASS).
- [ ] **Step 5: Commit:** `SUS admissions, deaths, patient-days and value paid per hospital and year (code)`.

Note for the notes: AIH numbers are not deduplicated across files; Phase 1 found no repeated number across years in the four conditions.

### Task 8: Resource comparison (PAP §10)

**Files:**
- Create: `code/13_recursos.py`, `tests/test_recursos_analise.py`

**Interfaces:**
- Consumes: `data/derived/recursos.csv.gz` (Task 1), `data/derived/sih/recursos_sih.csv.gz` (Task 7), `hospitais_mes.csv.gz` (`04_distancias.tipo_no_ano`), `amostra.csv.gz` (case mix).
- Produces: `results/13_recursos.csv` (`medida, amostra, termo, coef, ep, p, n_hospital_anos, hospitais`, plus the unadjusted mean of each measure by type) and `medidas(df) -> DataFrame`.

- [ ] **Step 1: Write the failing tests:** `test_hours_apportioned` (a hospital with 60% SUS beds and 100 hours, 1,000 admissions: `horas_medico_por_mil_internacoes` = 60); `test_per_survivor` (survivors = admissions − deaths); `test_occupancy` (patient-days over SUS beds × days of the year, 366 in leap years); `test_regression_weights_and_clusters` (weights are SUS admissions; clusters are hospitals); `test_check_sus90` (the check keeps hospitals with `fatia_sus ≥ 0.9`).
- [ ] **Step 2-4:** Run (FAIL), implement, run (PASS). The regression of each measure on the type dummies (public reference) has `uf_ano` effects and the case mix of the hospital-year's four-condition admissions in the main years (share of each condition, mean age, share female, mean `charlson_pre`), weighted by SUS admissions, clustered by hospital.
- [ ] **Step 5: Commit:** `Resource comparison by hospital type (code)`.

### Task 9: Outcomes, once (gate)

**Files:**
- Modify: `pap/implementation_notes.md`, `README.md`
- Results: `results/11_estimativas.csv`, `results/11_desfechos.csv`, `results/11_execucao.json`, `results/logs/11_<AAAAMMDD>.txt`, `results/13_recursos.csv`, `results/13_recursos_amostra.csv`

- [ ] **Step 0 (rehearsal, before the gate; no outcome read):** In a separate cloud root `R` at the final commit (never the run copy that will receive the outcomes), with links to the seven sample files, `results/10_margem.csv`, `results/07_primeiro_estagio.csv` and `data/derived/sih/base_2015..2026.csv.gz`: `python code/ensaio_desfechos.py --raiz R` (synthetic outcomes keyed to the base ids; it refuses where any `desfechos_*` file exists), then `python code/11_estimacao.py --raiz R` with B = 9,999. Record in the notes: exit status, peak memory, time, every row with a `nota`, the guard (`guarda_07` of `11_execucao.json`: F and n of principal x conjunta equal to `07_primeiro_estagio.csv`) and `sem_linha` = 0. Delete `R` afterwards. A row that cannot be estimated is fixed, committed and reviewed before the gate.
- [ ] **Step 1 (gate):** Show the author that Tasks 1-8 and the final review fixes are committed and pushed, the full suite passes, Check 12 is in `results/` and the rehearsal ran clean. Get his explicit go-ahead in chat. Nothing below runs without it. Guards that hold during the run (no action needed, but a stop is reported to the author, not worked around):
  - the run stops before any outcome is read if the F of each type of principal x conjunta differs from `results/07_primeiro_estagio.csv` by more than 1e-6 (relative) or its first-stage n differs from 07's n, and again at that cell's estimate;
  - it stops right after the join of a sample file, before any of its estimates, if an admission has no outcome row (`sem_linha` > 0);
  - it keeps the parts of every earlier run and does not replace `results/11_estimativas.csv` without `--sobrescrever`.
- [ ] **Step 2:** Stage `data/derived/sih/desfechos_2015..2026.csv.gz` to the cloud run copy (at the current commit; first move aside any untracked copies of files the commit tracks). Run `11_estimacao.py` with its output appended to `results/logs/11_<AAAAMMDD>.txt` (`tee -a`, README step 11). Commit `results/11_estimativas.csv`, `results/11_desfechos.csv`, `results/11_execucao.json`, the log and a notes entry (run, commit, counts): `Registered estimates on real outcomes`.
- [ ] **Step 3:** Run `12_recursos_sih.py` on the author's computer until it exits 0; stage `recursos.csv.gz` and `recursos_sih.csv.gz`; run `13_recursos.py` in the cloud. Commit `results/13_recursos.csv`, `results/13_recursos_amostra.csv` and notes: `Resource comparison on real data`.
- [ ] **Step 4:** Report to the author, in Portuguese and plain words: the two primary contrasts with Holm and the WRE, what the interpretation rules of PAP §12 say about them, the checks that disagree, and the resource comparison. The paper is the next plan.
