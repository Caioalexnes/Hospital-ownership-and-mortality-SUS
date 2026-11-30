# Article 3, Phase 1 (up to the pre-analysis plan) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Everything Article 3 needs before its pre-analysis plan is deposited: the repository, the DATASUS and IBGE data, the hospital classification (public, nonprofit, for-profit, OSS), the distances and instruments, the two estimators checked on simulated outcomes, the first stage on real data (which uses no outcome), the power table, the resource inputs and the plan itself. No death, transfer or length of stay is tabulated in this phase.

**Architecture:** A new repository with the layout of Article 2. Each script does one step and writes to `data/derived/` or `results/`. Downloads and the first reduction of DATASUS files run on the user's computer (the cloud cannot reach the DATASUS FTP), in calls of at most 150 seconds that resume where the last one stopped. Outcome columns are split into separate files at reduction time, and no Phase 1 script reads them.

**Tech Stack:** Python 3.10 with numpy, pandas, pyarrow, scipy, statsmodels, linearmodels, pyreaddbc (PyPI) and pytest. LaTeX for the plan.

**Spec:** `docs/superpowers/specs/2026-11-30-artigo3-hospitais-design.md` (approved design, in Portuguese).

**Scope:** Phase 1 of two. Phase 2 has its own plan, written after the deposit: estimation on real outcomes, the resource analysis, and the paper.

## Global Constraints

- Commits are authored by `Caio A. F. Cunha <22238300+Caioalexnes@users.noreply.github.com>`, with no `Co-Authored-By` line. Every edit and every commit is shown to the user and approved first.
- Code is committed before it runs on real data; results go in a separate commit.
- Death (`MORTE`), discharge reason (`COBRANCA`), length of stay (`DIAS_PERM`), dates of discharge and ICU days are never tabulated, plotted or merged with hospital type or distance before the plan is on Zenodo and tagged `pap-v1.0`.
- Data are public and official: SIH/SUS and CNES from `ftp.datasus.gov.br`, IBGE from its own servers. Raw files are not committed; each gets a SHA-256 line in `DATA_SHA256SUMS.txt`. A non-official mirror is used only with the user's approval and a cross-check of sample files against the official ones.
- Population: SUS admissions (`IDENT` 1), adults 18 or older, urgent admissions, principal diagnosis I21–I22 (AMI), I60–I64 (stroke), I50 (heart failure), J12–J18 (pneumonia). Years 2015–2019 and 2022–2025 in the main analysis; 2020–2021 flagged for a check.
- Hospital type, in the month of admission: public (natureza jurídica 1xxx, and state-owned companies 2011 empresa pública and 2038 sociedade de economia mista); nonprofit (3xxx); for-profit (other 2xxx); OSS (public hospital managed by an OSS, from `data/oss/`, overriding the code). Labels in code: `publico`, `filantropico`, `lucrativo`, `oss`.
- Distance: great-circle distance from the IBGE seat of the residence municipality to the hospital's CNES coordinates (hospital municipality seat when missing). The patient's CEP is not used.
- English with American spelling for code, notes, the plan and the paper.

## Review Focus

1. **A hospital whose legal nature or management changes in the period** (public to OSS, nonprofit to for-profit). Type is taken in the month of admission, never from one snapshot. *Test in Task 4.*
2. **Residence municipality missing, invalid or created after 2015** (codes like `000000`, foreign residents, 6- vs 7-digit codes). Codes are harmonized to 6 digits; admissions that cannot be placed stay in the risk-adjusted sample and leave the IV sample with a counted reason. *Test in Task 6.*
3. **A state and year with no capable hospital of some type** (no for-profit hospital treating AMI in a small state). The distance is to the nearest such hospital in the country, flagged, never NaN that silently drops patients. *Test in Task 6.*
4. **The same AIH in two competence files** (re-presented after rejection). Admissions are deduplicated by `N_AIH`, keeping the last competence, and the count is reported. *Test in Task 3.*
5. **Age in days or months** (`COD_IDADE` units) and ICD codes with four characters. Adults are computed from the unit, and the condition is matched on the first three characters. *Test in Task 3.*

---

### Task 1: Repository

**Files:**
- Create: `README.md`, `LICENSE` (MIT), `.gitignore` (Article 2's, plus `data/raw/` and `data/derived/`), `requirements.txt`, `docs/superpowers/specs/2026-11-30-artigo3-hospitais-design.md`, `docs/superpowers/plans/2026-11-30-artigo3-fase1-plan.md`, `pap/implementation_notes.md` (header only), `tests/conftest.py` (puts `code/` on the path, as in Article 2)

- [ ] **Step 1:** The user clones `Caioalexnes/Hospital-ownership-and-mortality-SUS` into Downloads.
- [ ] **Step 2:** Add the files above. `requirements.txt` pins the versions installed on the user's computer.
- [ ] **Step 3:** Run `pytest -q`. Expected: `no tests ran`, exit code 5.
- [ ] **Step 4:** Commit: `Repository: layout, design and plan of Phase 1`.

### Task 2: Downloads with retries and checksums

**Files:**
- Create: `code/00_download.py`, `tests/test_download.py`
- Create: `DATA_SHA256SUMS.txt`

**Interfaces:**
- Produces:
  - `download(url: str, dest: str, buscar=None, tentativas: int = 5) -> str`: returns the SHA-256; skips a file already present with the recorded checksum; retries with backoff when the server refuses (the DATASUS FTP refused connections on 30/11/2026 after accepting them earlier);
  - `arquivos(grupo: str) -> list[tuple[str, str]]`: (url, local path) for `sih` (RD, every state and month, 2015–2025), `cnes_st` (every state and month), `cnes_lt` and `cnes_pf` (June of each year), and `ibge` (municipal seats, population estimates, Census 2022 urbanization, health regions, IDHM);
  - CLI: `python code/00_download.py GRUPO --segundos 150`, which stops before the budget and resumes on the next call.

- [ ] **Step 1:** Write the tests with a stub fetcher:
  - `test_skips_existing_with_same_checksum`: the stub would fail if called;
  - `test_retries_then_succeeds`: the stub raises `ConnectionRefusedError` twice, then returns bytes; the result is the SHA-256 of those bytes;
  - `test_stops_within_budget`: with a budget of 0 seconds, no file is fetched and the exit status says what is left.
- [ ] **Step 2:** Run them. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement. Check one URL of each group by hand first and record in the notes the dictionaries (layouts) of SIH and CNES for each period.
- [ ] **Step 4:** Run the tests (PASS), then the downloads on the user's computer, group by group. Expected: every file present and one checksum line per file.
- [ ] **Step 5:** Commit the code and checksums, not the data: `DATASUS and IBGE files 2015-2025: download and checksums`.

### Task 3: SIH reduction, with outcomes sealed

**Files:**
- Create: `code/01_sih.py`, `tests/test_sih.py`

**Interfaces:**
- Consumes: the RD files of Task 2.
- Produces, per year:
  - `data/derived/sih/base_<ano>.parquet`: admissions with principal diagnosis in the four conditions (any age and admission type, filtered later), with `id_aih, competencia, cnes, munic_res, munic_mov, idade, sexo, diag_princ, diag_sec (list), car_int, dt_inter, condicao`;
  - `data/derived/sih/desfechos_<ano>.parquet`: `id_aih, morte, cobranca, dias_perm, dt_saida, uti_dias, val_tot`, read only in Phase 2;
  - `data/derived/sih/volume_hospital.parquet`: admissions per `cnes`, year and condition, and all SUS admissions per `cnes` and month (counts only).
- `condicao(cid: str) -> str | None` returns `iam`, `avc`, `ic`, `pneumonia` or None; `idade_anos(idade: int, cod_idade: int) -> float`.

- [ ] **Step 1:** Write the tests on synthetic frames:
  - `test_condition_codes`: `I219` gives `iam`, `I64` gives `avc`, `I500` gives `ic`, `J189` gives `pneumonia`, `I20` gives None;
  - `test_age_units`: age 30 in days is under one year; age 45 in years is 45;
  - `test_dedup_by_aih`: the same `N_AIH` in two competences is kept once, from the later one;
  - `test_outcomes_split`: no column of `desfechos` appears in `base`, and the two files share `id_aih` one to one;
  - `test_long_stay_excluded`: `IDENT` 5 rows are dropped.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement with pyreaddbc, file by file, on the user's computer. Map each period's field names to the names above (secondary diagnoses changed layout over the years; record each mapping in the notes).
- [ ] **Step 4:** Run the tests (PASS), then the reduction. Print admissions per year and condition, and the deduplication count. No outcome column is summarized.
- [ ] **Step 5:** Commit: `SIH 2015-2025: admissions of the four conditions, outcomes in sealed files`.

### Task 4: Hospital classification

**Files:**
- Create: `code/02_hospitais.py`, `tests/test_hospitais.py`, `data/oss/oss_hospitais.csv`, `data/oss/README.md`

**Interfaces:**
- Consumes: CNES ST files; `data/oss/oss_hospitais.csv` (`cnes, inicio, fim, oss_cnpj, fonte`).
- Produces:
  - `tipo_hospital(nat_jur: str, oss: bool) -> str`: one of the four labels in Global Constraints;
  - `data/derived/hospitais_mes.parquet`: `cnes, competencia, tipo, nat_jur, uf, munic, lat, lon, tp_unid`.

- [ ] **Step 1:** Write the tests:
  - `test_codes`: `1023` is `publico`, `2011` is `publico`, `2038` is `publico`, `2062` is `lucrativo`, `3069` is `filantropico`;
  - `test_oss_overrides`: a hospital with `3999` listed as OSS from 2018 is `filantropico` in 2017 and `oss` from 2018;
  - `test_type_by_month`: a hospital whose code changes in March 2020 has its old type in February and its new type in March.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. Map the older CNES legal-nature field, if a period lacks `NAT_JUR`, to the codes above and record the map in the notes. Build `oss_hospitais.csv` from the CNES maintainer, the state lists of OSS contracts and the Ministry of Health's 2026 publicização study, one source per row. Show the list to the user before using it.
- [ ] **Step 4:** Run the tests (PASS), then the script. Print hospitals by type and year, and how many have no coordinates.
- [ ] **Step 5:** Commit: `Hospitals by month: type (public, nonprofit, for-profit, OSS) and location`.

### Task 5: Municipalities

**Files:**
- Create: `code/03_municipios.py`, `tests/test_municipios.py`

**Interfaces:**
- Produces `data/derived/municipios.csv`: `munic` (6 digits), `uf, regiao_saude, lat, lon, populacao_<ano>, urbanizacao, idhm, capital`.

- [ ] **Step 1:** Write `test_six_digit_codes` (a 7-digit IBGE code becomes its first six digits) and `test_every_municipality_once` (5,570 rows, no duplicate).
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement from the IBGE files of Task 2.
- [ ] **Step 4:** Run the tests (PASS), then the script.
- [ ] **Step 5:** Commit: `Municipalities: seats, population, urbanization, IDHM, health regions`.

### Task 6: Capable hospitals, distances and instruments

**Files:**
- Create: `code/04_distancias.py`, `tests/test_distancias.py`

**Interfaces:**
- Consumes: `volume_hospital.parquet`, `hospitais_mes.parquet`, `municipios.csv`.
- Produces:
  - `haversine_km(lat1, lon1, lat2, lon2) -> float`;
  - `capazes(volume, hospitais, minimo: int) -> pd.DataFrame`: hospitals with at least `minimo` urgent adult admissions of the condition in the year (`minimo` from the plan, default 12);
  - `data/derived/distancias.parquet`: one row per residence municipality, year and condition, with `d_publico, d_filantropico, d_lucrativo, d_oss, d_qualquer`, the instruments `z_filantropico = d_publico - d_filantropico`, `z_lucrativo`, `z_oss`, and `fora_da_uf_<tipo>` flags.

- [ ] **Step 1:** Write the tests:
  - `test_haversine`: São Paulo seat to Rio de Janeiro seat is 357 km ± 5;
  - `test_nearest_by_type`: on a toy map, each type's nearest hospital is found;
  - `test_no_type_in_state`: with no for-profit hospital in the state, `d_lucrativo` is the national nearest and `fora_da_uf_lucrativo` is True;
  - `test_invalid_residence`: a code `000000` yields no row, and the count of such admissions is returned.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement with a vectorized nearest search (scipy `cKDTree` on 3D unit vectors).
- [ ] **Step 4:** Run the tests (PASS), then the script.
- [ ] **Step 5:** Commit: `Distances to the nearest capable hospital of each type, and instruments`.

### Task 7: Estimators, checked on simulated outcomes

**Files:**
- Create: `code/comum.py`, `code/05_estimadores.py`, `tests/test_estimadores.py`

**Interfaces:**
- Consumes: the structure of the analysis sample (Task 8): patients, residence municipalities, hospital types, instruments and controls. No outcome column.
- Produces:
  - `comum.py`: `absorve` and `regressao` from Article 2 (credited), extended to several endogenous regressors;
  - `ajuste(df, y, tipos, controles, fes, cluster) -> pd.DataFrame` (path 1): one row per type, with coefficient, SE, interval and p-value;
  - `iv(df, y, endogenas, instrumentos, controles, fes, cluster) -> pd.DataFrame` (path 2): 2SLS, linear probability, errors clustered by residence municipality;
  - `f_sw(df, endogenas, instrumentos, controles, fes, cluster) -> dict[str, float]`: the Sanderson–Windmeijer conditional F of each endogenous regressor;
  - `simulacao(reps: int, efeitos: dict, gravidade_oculta: float) -> pd.DataFrame`.

- [ ] **Step 1:** Write the tests on simulated outcomes built on toy geography:
  - `test_iv_recovers_effects`: with true effects of −2 and +1 points and a hidden severity that sends sicker patients to public hospitals, 2SLS is within 0.3 points of each, and `ajuste` is biased in the predicted direction;
  - `test_iv_size`: under null effects, rejection at 5% is between 3% and 8% (200 replications);
  - `test_f_sw_flags_weak_one`: when one instrument is unrelated to its type, that type's F is below 10 and the others' are above 50.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. `f_sw` follows Sanderson and Windmeijer (2016), with the cluster-robust variance; check it against `linearmodels` first-stage diagnostics in the single-endogenous case.
- [ ] **Step 4:** Run the tests. Expected: PASS. Write `results/05_simulacao.csv`.
- [ ] **Step 5:** Commit: `Estimators (risk adjustment, 2SLS with three types) checked on simulated outcomes`.

### Task 8: Analysis sample and first stage on real data

**Files:**
- Create: `code/06_amostra.py`, `code/07_primeiro_estagio.py`, `tests/test_amostra.py`

**Interfaces:**
- Consumes: `base_<ano>.parquet` (never `desfechos`), `hospitais_mes.parquet`, `distancias.parquet`, `municipios.csv`.
- Produces:
  - `data/derived/amostra.parquet`: the population of Global Constraints, with `tipo`, the instruments, the controls (age bands, sex, three-character diagnosis, Charlson index from secondary diagnoses, `d_qualquer`, municipal covariates), `uf_ano` and `regiao_saude` for the fixed effects (state × year in the main specification, health region × year as a check; no residence-municipality effects in path 2, as the spec decides), and `covid` (2020–2021);
  - `results/07_primeiro_estagio.csv`: per endogenous type, pooled and per condition, the first-stage coefficients and the Sanderson–Windmeijer F; and `results/07_exclusoes.csv`, the count dropped at each filter.

- [ ] **Step 1:** Write `test_population_filters` (a child, an elective admission and an `I20` admission are dropped; each drop is counted) and `test_no_outcome_columns` (the sample has none of the `desfechos` columns).
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. Charlson weights from the ICD-10 coding of Quan et al. (2005), on the secondary diagnoses the SIH carries.
- [ ] **Step 4:** Run the tests (PASS), then both scripts. Commit the code first: `Analysis sample and first stage (no outcome)`.
- [ ] **Step 5:** Commit the results separately: `First stage on real data: Sanderson-Windmeijer F by type`.

### Task 9: Power and resource inputs

**Files:**
- Create: `code/08_poder.py`, `code/09_recursos.py`, `tests/test_poder.py`, `tests/test_recursos.py`

**Interfaces:**
- Produces:
  - `results/08_poder.csv`: the minimum detectable effect in percentage points at 80% power and 5%, for each contrast (pooled and by condition), from `simulacao` with the real sample sizes and first stage, over baseline death rates of 8, 12, 16 and 20%. No death in the data is read;
  - `data/derived/recursos.parquet`: per hospital and year (June snapshot), hospital hours of physicians (CBO 2251–2253), nurses (2235) and nursing technicians and assistants (3222), beds total and SUS, and the SUS share of beds.

- [ ] **Step 1:** Write `test_mde_falls_with_n` (the MDE with twice the patients is smaller) and `test_hours_by_cbo` (two bonds of one physician in one hospital add up; a nurse is not counted as a physician; the SUS share is SUS beds over existing beds).
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement both.
- [ ] **Step 4:** Run the tests (PASS), then the scripts.
- [ ] **Step 5:** Commit code, then results: `Power from the real first stage; resource inputs from CNES`.

### Task 10: Pre-analysis plan

**Files:**
- Create: `pap/pap.tex`, `pap/refs.bib`, `pap/refs_verificacao.csv`
- Modify: `pap/implementation_notes.md`, `README.md`

- [ ] **Step 1:** Write the plan in English, following Article 2's. It covers:
  - the question and why the payer is held fixed;
  - the population, the four types and the OSS rule;
  - the outcomes: death in hospital (main), transfer out and length of stay (secondary);
  - the two primary hypotheses (nonprofit and for-profit against public, pooled, Holm between them), the per-condition families of four with Holm, and the OSS contrast as exploratory;
  - path 2 as main and path 1 as comparison, with the weak-instrument rule (both F at least 10, pooled; otherwise path 1 is main for both contrasts) and the first-stage result of Task 8, already known;
  - the checks of the spec, the resource analysis (descriptive), the power table, and what was seen before writing (volumes, first stage, resources; no outcome);
  - the references, each checked in OpenAlex or Crossref.
- [ ] **Step 2:** Compile with `latexmk -pdf pap.tex`. Expected: no undefined references.
- [ ] **Step 3:** The user reads and approves it and deposits it on Zenodo. Add the DOI to the plan and the README.
- [ ] **Step 4:** Commit and tag: `Pre-analysis plan version 1.0, deposited on Zenodo (doi:...)`, then `git tag pap-v1.0`. The user pushes.

---

Phase 2 (after `pap-v1.0`): estimation on real outcomes, the checks, the resource analysis and the paper. Its own plan is written then.
