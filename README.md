# Hospital ownership and in-hospital mortality of SUS patients

This repository holds the code, the data checksums, the implementation notes, the pre-analysis plan and the paper of a
study that compares in-hospital mortality of patients treated in the Sistema Único de Saúde (SUS) in public, nonprofit
and for-profit hospitals. It uses public administrative records from DATASUS.

Caio A. F. Cunha (ORCID 0009-0008-2153-901X)

**Status:** pre-analysis plan version 1.0 deposited on Zenodo; Phase 2 (estimates on the outcomes) in progress.

**Pre-analysis plan:** `pap/pap.tex` (compile with `latexmk -pdf pap.tex` inside `pap/`); deposited on Zenodo, [doi:10.5281/zenodo.24786877](https://doi.org/10.5281/zenodo.24786877), and frozen in the tag `pap-v1.0`.

## Layout

- `code/`: analysis scripts.
- `tests/`: automated tests.
- `data/raw/`: raw DATASUS downloads, not committed.
- `data/derived/`: intermediate files built from the raw data, not committed.
- `results/`: output tables and figures.
- `pap/`: pre-analysis plan and implementation notes.
- `docs/superpowers/`: design specification and implementation plan.

## Run order

Every command runs from the repository root. The scripts that run on the author's computer (a Linux virtual machine
with 3 GB of memory, where each call is a shell of at most about 150 s) work in calls of `--segundos 90` (the
default): a call stops before the budget, keeps what it has finished and exits with status 2 when work is left, so
the same command is repeated until it exits with 0. At the start of any new session on that computer, ask for
permission to delete files in the Downloads folder (where the repository is cloned) before the first run: the scripts
rename temporary files over finished ones and remove temporary files.

1. **Downloads** (`code/00_download.py`), one group at a time: `sih`, `cnes_st`, `cnes_lt`, `cnes_pf`, `cnes_base`,
   `ibge`. Either on Windows (PowerShell, standard library only) with `python code/00_download.py GROUP --sem-limite`,
   or in the virtual machine with `python code/00_download.py GROUP --segundos 90`, repeated. Checksums go to
   `DATA_SHA256SUMS.txt`; files the server does not have (for instance a month of 2026 not yet published) to
   `DATA_MISSING.txt`.
2. **SIH** (`code/01_sih.py`), repeated: one part per RD file, then the years (from 2026 down to 2015) once all their
   parts exist, then the volume files. A file listed in `DATA_MISSING.txt` stops the run until it is accepted with
   `--aceitar-nao-publicados`.
3. **Hospitals** (`code/02_hospitais.py`), repeated: the two coordinate dumps (one per call), one part per ST file and
   then `data/derived/oss_candidatos.csv.gz`. From the candidates and the official lists the OSS list
   `data/oss/oss_hospitais.csv` is built and **approved by the author**; then
   `python code/02_hospitais.py --classificar` writes `data/derived/hospitais_mes.csv.gz`.
4. **Municipalities** (`code/03_municipios.py`).
5. **Distances** (`code/04_distancias.py`).
6. **To the cloud** go only `data/derived/sih/base_*.csv.gz`, `data/derived/hospitais_mes.csv.gz`,
   `data/derived/distancias.csv.gz` and `data/derived/municipios.csv.gz`. Never `desfechos_*` or
   `data/derived/sih/partes/` (the sealed outcomes stay on the author's computer until the plan is deposited).
7. **Sample, first stage and power** (`code/06_amostra.py`, `code/07_primeiro_estagio.py`, `code/08_poder.py`), in the
   cloud, each with `nohup` and a log (`nohup python code/06_amostra.py > 06.log 2>&1 &`); each writes parts as it goes
   and a rerun resumes from them. `06_amostra.py` stops if an IV sample is empty (an empty OSS list empties the
   three-type one).
8. **Sample variants of the checks** (pre-analysis plan, Checks 4, 6 and 9), in the cloud, with
   `data/derived/sih/volume_hospital.csv.gz` staged as well: `python code/04_distancias.py` with `--variante V` for V
   in `so_contratos`, `sem_duvida`, `continuo`, and with `--minimo 6` and `--minimo 24`; then
   `python code/06_amostra.py` with each of `--variante V`, `--minimo 6`, `--minimo 24` and `--com-eletivas` (one option
   per run). Each run writes its own files (`distancias_<V>.csv.gz`, `distancias_minimo<N>.csv.gz`,
   `amostra_<rotulo>.csv.gz`, `results/07_exclusoes_<rotulo>.csv`), never the main ones.
9. **Admission margin** (`code/10_margem.py`, PAP Check 12; reads no outcome), in the cloud after step 7: `python code/10_margem.py`
   writes `results/10_margem.csv`.
10. **Resources** (`code/09_recursos.py`), on the author's computer, repeated as the scripts of steps 2-3.
11. **Estimates on the outcomes** (`code/11_estimacao.py`), in the cloud, once, only after the author's go-ahead
   (Phase 2 plan, Task 9): it needs `results/10_margem.csv` (step 9), `results/07_primeiro_estagio.csv` (step 7),
   every sample file of steps 7-8 and the outcome files `data/derived/sih/desfechos_2015.csv.gz` to
   `desfechos_2026.csv.gz`, staged from the author's computer only at that gate.
   - **Rehearsal first** (no outcome read): in a separate root `R` (never the run copy that will receive the
     outcomes), at the final commit, with links to the seven sample files, `results/10_margem.csv`,
     `results/07_primeiro_estagio.csv` and `data/derived/sih/base_2015.csv.gz` to `base_2026.csv.gz`,
     `python code/ensaio_desfechos.py --raiz R` writes SYNTHETIC outcome files keyed to the base ids (it refuses
     where any `desfechos_*` file exists), then `python code/11_estimacao.py --raiz R` runs on them, says so and
     records it. Peak memory, time and every row with a note go to the notes; the root is deleted afterwards.
   - **The run**, logged to a file that is committed with the results (append, so a restart keeps the earlier
     lines): `mkdir -p results/logs` and then
     `nohup sh -c 'python -u code/11_estimacao.py 2>&1 | tee -a results/logs/11_<AAAAMMDD>.txt' > /dev/null 2>&1 &`.
     It writes `results/11_estimativas.csv`, `results/11_desfechos.csv` and the run record
     `results/11_execucao.json` (fingerprint, B, commit, md5 of every input, start and end, versions); commit them
     with `results/logs/11_<AAAAMMDD>.txt`. B = 9,999 bootstrap samples (`--b-wre` with `--teste` is for tests).
   - It stops before any estimate if the first stage of the main sample file differs from
     `results/07_primeiro_estagio.csv` (F of each type to 1e-6, and n) or if an admission of a sample has no
     outcome row; it never removes the parts of an earlier run, and it does not replace an existing
     `results/11_estimativas.csv` without `--sobrescrever`.
12. **SUS admissions, deaths, patient-days and value paid per hospital** (`code/12_recursos_sih.py`; it reads
   `MORTE`, `DIAS_PERM` and `VAL_TOT`), on the author's computer, only after the author's go-ahead (Phase 2 plan,
   Task 9), repeated as the scripts of steps 2-3: one part per RD file, then `data/derived/sih/recursos_sih.csv.gz`
   (admissions are `IDENT` 1 records; deaths, patient-days and value are summed over `IDENT` 1 and 5 records).
13. **Resource comparison by hospital type** (`code/13_recursos.py`; PAP Section 10, descriptive, no test), after steps 10
   and 12, in the cloud, with `data/derived/recursos.csv.gz` (step 10) and `data/derived/sih/recursos_sih.csv.gz`
   (step 12) staged from the author's computer: reads them, `hospitais_mes.csv.gz` and `amostra.csv.gz` (never raw
   files) and writes `results/13_recursos.csv` and `results/13_recursos_amostra.csv` (the losses of each step of
   the sample).

`code/05_estimadores.py` (the estimators on simulated outcomes) reads no data and can run anywhere.
`code/ensaio_desfechos.py` writes synthetic outcome files for the rehearsal of step 11 only.
