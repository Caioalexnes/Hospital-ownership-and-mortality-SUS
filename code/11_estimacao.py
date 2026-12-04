"""Every estimate the pre-analysis plan registers on the outcomes (PAP Sections 5, 7-9): the two primary contrasts with
Holm's procedure and the wild bootstrap check, the per-condition families, transfer and length of stay, the OSS
contrast, path 1, Checks 1-11 and the re-estimate of Check 12 without the flagged conditions. The only script that
opens the sealed outcome files; it runs once on the real outcomes, after the author's go-ahead (Phase 2 plan, Task 9),
and is tested on synthetic files only (tests/test_estimacao.py).

Reads
  results/10_margem.csv                    the conditions flagged by Check 12 (any `sinalizado` True), which decide
                                           c12_sem_sinalizadas (especificacoes.estimativas). The run stops if the
                                           file is missing: Check 12 runs before any outcome is read;
  results/07_primeiro_estagio.csv          the registered first stage (07's long layout): the rows especificacao
                                           principal, amostra conjunta, termo f_sw (the Wald F of each type, and n),
                                           against which the guard below checks the main sample file;
  data/derived/<amostra_arquivo>.csv.gz    the sample file of each estimate (amostra.csv.gz, 06_amostra.py, and the
                                           variants amostra_<rotulo>.csv.gz of Checks 4, 6 and 9), each read once,
                                           in blocks, with only the columns its estimates use (amostra.csv.gz also
                                           once before, for the guard);
  data/derived/sih/desfechos_<ano>.csv.gz  processing years 2015-2026 (01_sih.py, text): id_aih, morte, cobranca,
                                           dias_perm. dt_saida, uti_dias and val_tot are not read.
A missing sample, first-stage or outcome file stops the run before anything is computed, and so does an existing
results/11_estimativas.csv unless --sobrescrever is given (a run on the outcomes never replaces another silently).

Outcomes (PAP Section 5; desfechos), binary ones in percentage points (indicator x 100):
  morte                   MORTE stripped: '1' or '1.0' -> 100, '0' or '0.0' -> 0, anything else missing;
  transferencia           COBRANCA stripped and, if all digits, zero-padded to two characters: '31' -> 100 (transfer
                          to another establishment, SAIDAPERM.CNV of TAB_SIH), any other two-digit code -> 0, blank,
                          non-digit or longer codes missing. A two-digit code outside the list of SAIDAPERM.CNV
                          (SAIDAPERM) is counted in 11_desfechos.csv, as information; the rule is unchanged;
  dias                    DIAS_PERM as a number, in days, kept if finite and >= 0 (not trimmed), else missing;
  morte_ou_transferencia  Check 5: 100 if either part is 100, 0 if both are 0, else missing (ruling of 03/12/2026).
An admission whose value is missing is left out of that outcome's estimates (and only that outcome's) and counted.

Join. The outcome files are joined to each sample by id_aih as int64 (13 digits; a value that is not 1-18 digits
stops the run). The join is one to one: an id_aih repeated in the outcome files (within a file or across years), or
in a sample file, stops the run. base_<ano> and desfechos_<ano> have the same rows (01_sih.py), so an admission of a
sample with no outcome row is a staging or pipeline error: right after the join of a sample file, if any admission
has no outcome row (sem_linha), the run writes that file's counts, prints them and stops (RuntimeError, naming the
file and the count) before any estimate of that file.

Guard (final review I2). Before any outcome file is read, the cell principal x conjunta (path 2, three types) is built
from amostra.csv.gz and its first stage computed (comum.prepara, 05_estimadores._f_sw, no outcome): the Wald F of
each type must equal the registered row of results/07_primeiro_estagio.csv to TOL_F relative, and its first-stage n
(comum.prepara's rows) must equal 07's n; otherwise the run stops (RuntimeError) before any estimate is written: the
staged sample file is not the one behind the registered first stage. The result is written to the part
guarda__07.csv, so a rerun of the same run folder does not repeat it. When that cell is estimated, its F and n are
checked again in the same way, before its outcome regressions run.

Estimates. For each entry of especificacoes.estimativas (with the flagged conditions) and each of its registered
cells (entrada['celulas'], exactly those), the rows of the cell are especificacoes.seleciona's (years, IV sample
flag, filter, excluded conditions, sample); then
  path 2 (iv, iv_2tipos)  05_estimadores.iv with the entry's endogenous types, instruments, controls and fixed
                          effects, clustered by residence municipality; the conditional F of each type (Wald form,
                          05_estimadores._f_sw on comum.prepara, as 05_estimadores.f_sw) once per entry and sample,
                          on the rows of the cell before the outcome's missing rows are dropped (the first-stage
                          sample), reused for every outcome;
  path 1 (ajuste)         05_estimadores.ajuste with the entry's types and fixed effects; no F.
Inference (05_estimadores, comum): clustered sandwich times G/(G-1)(N-1)/(N-K), t with G-1 degrees of freedom.
Holm (holm, familias_holm): within each family of especificacoes.familias at a family-wise 5%; a member whose p
is missing (a failed estimate) counts as p = 1, so the family keeps its size, and its row says so. Wild bootstrap:
wre.wre (B = --b-wre: 9,999 as PAP Section 8, another B only with --teste; seed wre.SEMENTE) on the two members of
the family primaria (principal, morte, pooled; nonprofit and for-profit), from one comum.prepara(...,
com_codigos=True), j the column of the type; its t must equal the registered row's coef/ep (to TOL_T, relative),
else the run stops (confere_wre: the bootstrap would have run on another sample than the estimate). A failure in one
cell (for instance a variant sample with no OSS hospital, or collinear instruments) is recorded in its rows (nota,
estimates empty) and the run goes on; MemoryError is not caught (it is the machine's, not the cell's, and a recorded
failure would not be retried by a rerun).

Writes
  results/11_estimativas.csv  one row per (caminho, especificacao, desfecho, amostra, contraste) (CHAVE; contraste:
      each endogenous type without 'tipo_': three in iv and ajuste, two in iv_2tipos), in the order of the
      specifications and their cells, columns SAIDA_COLS:
      coef, ep, ic_inf, ic_sup, p   the estimate (points for binary outcomes, days for dias), clustered standard
                                    error, 95% interval and p;
      familia, p_holm               the row's Holm family and Holm-adjusted p (empty outside the families);
      p_wre                         the wild bootstrap p (equal-tailed) of the two primary rows only (0 when t lies
                                    outside the range of the B bootstrap t*);
      b_wre                         the B of that bootstrap (9,999 unless --teste), on the same two rows;
      wre_discorda                  on the two primary rows, True when p_wre and the clustered p fall on different
                                    sides of the row's Holm threshold (PAP Section 8), False when on the same side,
                                    empty if either is missing; empty on every other row. The threshold comes from
                                    the two clustered p (limiares_holm): 2.5% for the smaller; 5% for the other if
                                    the smaller rejects (p < 2.5%), else 2.5% (Holm stops there). A p below the
                                    threshold rejects;
      f_sw                          path 2: the conditional F of the row's type in its specification and sample;
                                    path 1 empty;
      n, clusters                   admissions and residence municipalities of the estimate;
      media_publico                 mean outcome of the cell's admissions in the reference group of the design
                                    (referencia: public hospitals; public and OSS hospitals in the two-type design
                                    of c8, whose rows say so in nota) with a valid outcome (PAP Section 8: beside
                                    the mean outcome in public hospitals), before the estimator drops rows with a
                                    missing control, fixed effect or cluster and singletons;
      perdidos                      admissions of the cell whose outcome value is missing;
      nota                          joined by '; ': the error of a failed estimate; 'f_sw: <error>' if only the F
                                    failed; NOTA_F where the F of the row's type is below 10 (PAP Section 9: the
                                    check is reported as weak); the reference group of media_publico where it is
                                    not public alone; the Holm note of a failed member; 'WRE: <error>'; NOTA_C12 on
                                    the path 2 rows of a condition flagged by Check 12 (PAP Section 9: its IV
                                    estimates may include selection at admission).
  results/11_desfechos.csv    counts of the outcomes (DESFECHOS_COLS): fonte 'desfechos', per processing year and
      outcome, the rows of the outcome file (linhas) with a valid and an invalid value; fonte <amostra_arquivo>, per
      admission year and outcome, the admissions of that sample file (all its rows), with a valid outcome, with an
      outcome row whose value is invalid and with no outcome row (linhas = validos + invalidos + sem_linha; the run
      stops if sem_linha is not 0). On the morte rows, morte1_cobranca_fora_41_43 (MORTE 1 and COBRANCA not 41-43,
      the death codes) and cobranca_41_43_morte0 (COBRANCA 41-43 and MORTE 0); on the transferencia rows,
      cobranca_fora_saidaperm (a valid two-digit COBRANCA outside SAIDAPERM); all as information: MORTE and COBRANCA
      31 are the registered definitions.
  results/11_execucao.json    the run record (final review I1): impressao (the parts fingerprint) and pasta_partes,
      b_wre, teste, commit (git rev-parse HEAD of the code, 'unknown' outside git) and codigo_alterado (git status
      of code/, [] when clean, null outside git), the md5 of every input file read (entradas: 10_margem.csv,
      07_primeiro_estagio.csv, the sample files and the outcome files), desfechos_sinteticos (below), guarda_07
      (the F and n of the guard), inicio and fim (local time with offset), python, pandas and numpy versions and
      pico_memoria_mb. The same record is written, at the start (fim null) and at the end, to
      <run folder>/execucao_<inicio>.json, so every attempt leaves one even if it is cut.
The outcome run's output is logged with tee to results/logs/11_<AAAAMMDD>.txt and that log is committed with the
results (README, step 11).

Rehearsal. code/ensaio_desfechos.py writes synthetic outcome files keyed to the base files, and a marker
(MARCA_SINTETICOS) with their md5. When the marker exists the run prints a banner that its outcomes are synthetic and
records desfechos_sinteticos true; if an outcome file differs from the one the marker lists, it stops before reading
any (real outcome files must not be staged into a rehearsal root).

Memory (the real run is in the cloud, 7 GB; the estimators need about 350 bytes per row of the estimate on top of
what this script holds, so the script holds as little as it can): the outcome files are read one year at a time and
held as sorted int64 ids with the binary outcomes as float32 (0, 100 and NaN are exact) and days as float64, until
the last sample file is joined. The estimates are done in groups by sample file (estimativas' amostra_arquivo), the
main sample last; each file is read once, in blocks, only the columns of its group, and held as a dict of arrays
(le_colunas: fixed-effect, cluster and municipality columns as integer codes, int16 where they fit, nullable only if
a value is missing; munic_res and munic_mov share one code table, so equal codes are equal municipalities:
especificacoes.aplica_filtro compares them as text), freed before the next file is read. Within a group the
(entry, sample) tasks are done from the fewest rows to the most, and once a task's frame is built the columns no
later task uses are dropped. The rows of a cell are found by especificacoes.seleciona on a frame of the selection
columns only; the frame the estimators get (celula) shares the sample's arrays, not a copy of the cell's rows: its
cluster column is the residence municipality masked (missing) outside the cell, so comum.prepara, which drops rows
with a missing value, keeps exactly the cell's rows, in the same order and with the same codes as on a copy (the
same estimates; tests/test_estimacao.py). glibc's mmap threshold is lowered (07_primeiro_estagio.devolve_memoria).

Parts (it runs in the cloud with nohup and a log): each (entry, sample) is written, when done, to
data/derived/estimacao_partes/<run>/<caminho>__<especificacao>__<amostra>.csv, the bootstrap to wre__B<B>.csv, the
guard to guarda__07.csv and the outcome counts to desfechos__arquivos.csv and desfechos__<amostra_arquivo>.csv; a
rerun skips the parts written (and reads no sample file whose parts are all written, and no outcome file if every
part is written), and the results are assembled from the parts at the end. <run> is the start of the SHA-256 of the
code (CODIGO: every file of code/ the script imports), results/10_margem.csv, results/07_primeiro_estagio.csv, the
sample files and the outcome files (06_amostra.impressao): a part made from other code or inputs is never reused.
The folders of earlier runs are kept (pasta_partes; unlike 06_amostra.pasta_partes, nothing is removed): each
attempt on the outcomes keeps its parts.

Usage (repository root): python code/11_estimacao.py [--raiz DIR] [--sobrescrever] [--b-wre B --teste]
  --sobrescrever  replace an existing results/11_estimativas.csv (and 11_desfechos.csv, 11_execucao.json);
  --b-wre B       bootstrap samples of the WRE; anything but 9,999 (PAP Section 8) only with --teste (the tests).
"""
import argparse
import datetime
import gc
import hashlib
import importlib
import json
import os
import platform
import subprocess
import sys
import time

import numpy as np
import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
RAIZ = os.path.normpath(os.path.join(AQUI, '..'))
import comum as C  # noqa: E402
import wre as WRE  # noqa: E402

A = importlib.import_module('06_amostra')
E = importlib.import_module('05_estimadores')
PE = importlib.import_module('07_primeiro_estagio')
S = importlib.import_module('especificacoes')
sih = A.sih

SAIDA = 'results/11_estimativas.csv'
SAIDA_DESFECHOS = 'results/11_desfechos.csv'
EXECUCAO = 'results/11_execucao.json'
MARGEM = 'results/10_margem.csv'
PRIMEIRO_ESTAGIO = PE.SAIDA                       # results/07_primeiro_estagio.csv
ESPECIFICACAO_07 = 'principal'                    # 07's name of the specification of the primary cell
MARCA_SINTETICOS = 'data/derived/sih/DESFECHOS_SINTETICOS.json'     # written by code/ensaio_desfechos.py
ARQ_DESFECHOS = 'data/derived/sih/desfechos_%d.csv.gz'
ARQ_AMOSTRA = 'data/derived/%s.csv.gz'
PARTES = 'data/derived/estimacao_partes'
# every file of code/ that importing this script loads (tests/test_estimacao.py checks the list in a fresh process):
# a change in any of them (for instance 04_distancias.TIPOS2, the types of the two-type design) makes a new run folder
CODIGO = [os.path.join(AQUI, f) for f in ('00_download.py', '01_sih.py', '02_hospitais.py', '04_distancias.py',
                                           '05_estimadores.py', '06_amostra.py', '07_primeiro_estagio.py',
                                           '08_poder.py', '11_estimacao.py', 'comum.py', 'dbc.py',
                                           'especificacoes.py', 'wre.py')]
TOL_T = 1e-6                     # WRE t against the registered estimate's coef/ep (relative; absolute below |t| = 1)
TOL_F = 1e-6                     # the guard's F against results/07_primeiro_estagio.csv (relative)
B_REGISTRADO = WRE.B_PADRAO      # 9,999 (PAP Section 8); another B only with --teste
ALFA = 0.05                      # family-wise level of Holm's procedure (PAP Section 8)
ANOS_DESFECHOS = list(sih.ANOS_ARQUIVOS)              # processing years of the outcome files, 2015-2026
CAMPOS_DESFECHO = ['id_aih', 'morte', 'cobranca', 'dias_perm']
DESFECHOS = ('morte', 'transferencia', 'dias', 'morte_ou_transferencia')
GUARDA = {'morte': np.float32, 'transferencia': np.float32, 'dias': np.float64, 'morte_ou_transferencia': np.float32}
TRANSFERENCIA = '31'
OBITO = ('41', '42', '43')
# the codes of SAIDAPERM.CNV (TAB_SIH, read on 3 December 2026): a valid two-digit COBRANCA outside them is counted
# (cobranca_fora_saidaperm), as information; the transfer rule does not use the list (PAP Section 5)
SAIDAPERM = frozenset(['%02d' % c for c in list(range(11, 20)) + list(range(21, 30)) + [31, 32, 41, 42, 43, 51]
                       + list(range(61, 68))])
# marks of each outcome row (discorda): the two lowest bits are the MORTE/COBRANCA discordance (1 or 2, exclusive),
# FORA_SAIDAPERM a valid COBRANCA outside SAIDAPERM
MORTE1_SEM_OBITO, OBITO_MORTE0, FORA_SAIDAPERM = 1, 2, 4
CLUSTER = PE.CLUSTER
CONDICOES = list(sih.CONDICOES)
CATEGORIAS_TIPO = list(A.TIPOS) + [A.INDEFINIDO]
MUNICIPIOS = ('munic_res', 'munic_mov')
LIMIAR_F = 10.0
NOTA_F = 'F below 10'
NOTA_C12 = 'Check 12: admission margin flagged'
CHAVE = ['caminho', 'especificacao', 'desfecho', 'amostra', 'contraste']
ESTIMATIVA_COLS = ['coef', 'ep', 'ic_inf', 'ic_sup', 'p']
PARTE_COLS = CHAVE + ESTIMATIVA_COLS + ['f_sw', 'n', 'clusters', 'media_publico', 'perdidos', 'nota']
SAIDA_COLS = CHAVE + ESTIMATIVA_COLS + ['familia', 'p_holm', 'p_wre', 'b_wre', 'wre_discorda', 'f_sw', 'n',
                                        'clusters', 'media_publico', 'perdidos', 'nota']
WRE_COLS = ['contraste', 't', 'p_wre', 'B', 'nota']
GUARDA_COLS = ['endogena', 'f_sw', 'f_sw_07', 'n', 'n_07']
DESFECHOS_COLS = ['fonte', 'ano', 'desfecho', 'linhas', 'validos', 'invalidos', 'sem_linha',
                  'morte1_cobranca_fora_41_43', 'cobranca_41_43_morte0', 'cobranca_fora_saidaperm']


# ------------------------------------------------------------------ outcomes
def _texto(s):
    """Stripped text of each value; missing values as ''."""
    return pd.Series(s, copy=False).astype(object).where(pd.notna(s), '').astype(str).str.strip()


def _cobranca(s):
    """COBRANCA as a two-character code: stripped, all digits, zero-padded to two characters; '' where invalid
    (blank, not all ASCII digits, or longer than two characters)."""
    t = _texto(s)
    digitos = t.str.fullmatch(r'[0-9]+').to_numpy(dtype=bool)
    cod = t.str.zfill(2)
    valido = digitos & (cod.str.len() == 2).to_numpy(dtype=bool)
    return pd.Series(np.where(valido, cod.to_numpy(dtype=object), ''), index=t.index, dtype=object)


def _desfechos(d):
    """The four outcomes of desfechos, and the marks of each row (int8): MORTE1_SEM_OBITO (1) where MORTE is 1 and
    COBRANCA is not a death code (41-43), OBITO_MORTE0 (2) where COBRANCA is a death code and MORTE is 0 (the two
    exclude each other), plus FORA_SAIDAPERM (4) where COBRANCA is a valid two-digit code outside SAIDAPERM."""
    m = _texto(d['morte'])
    morte = np.where(m.isin(['1', '1.0']).to_numpy(dtype=bool), 100.0,
                     np.where(m.isin(['0', '0.0']).to_numpy(dtype=bool), 0.0, np.nan))
    cod = _cobranca(d['cobranca'])
    invalida = (cod == '').to_numpy(dtype=bool)
    transf = np.where(invalida, np.nan, np.where((cod == TRANSFERENCIA).to_numpy(dtype=bool), 100.0, 0.0))
    dias = pd.to_numeric(_texto(d['dias_perm']), errors='coerce').to_numpy(dtype=float, na_value=np.nan)
    with np.errstate(invalid='ignore'):
        dias = np.where(np.isfinite(dias) & (dias >= 0), dias, np.nan)
    junta_ = np.where((morte == 100) | (transf == 100), 100.0, np.where((morte == 0) & (transf == 0), 0.0, np.nan))
    obito = cod.isin(OBITO).to_numpy(dtype=bool)
    disc = np.zeros(len(morte), dtype=np.int8)
    disc[(morte == 100) & ~obito] = MORTE1_SEM_OBITO
    disc[(morte == 0) & obito] = OBITO_MORTE0
    disc[~invalida & ~cod.isin(SAIDAPERM).to_numpy(dtype=bool)] |= FORA_SAIDAPERM
    out =pd.DataFrame({'morte': morte, 'transferencia': transf, 'dias': dias, 'morte_ou_transferencia': junta_},
                       index=d.index)
    return out, disc


def desfechos(d):
    """The outcomes of the rows of `d` (columns morte, cobranca, dias_perm: the text of the outcome files, or numbers):
    a frame with the index of d and the columns DESFECHOS, float, NaN where invalid (module docstring)."""
    return _desfechos(d)[0]


def holm(p):
    """Holm-adjusted p-values of one family, in the order (and with the index) of `p`: with the m p-values sorted,
    p_(i) adjusted = max over j <= i of min(1, (m - j + 1) p_(j)). A missing p counts as 1 (a failed member keeps
    the family's size)."""
    p = pd.Series(p, dtype=float)
    q = np.minimum(p.fillna(1.0).to_numpy(), 1.0)
    m = len(q)
    ordem = np.argsort(q, kind='stable')
    ajustado = np.maximum.accumulate(np.minimum(1.0, (m - np.arange(m)) * q[ordem]))
    out = np.empty(m)
    out[ordem] = ajustado
    return pd.Series(out, index=p.index)


# ------------------------------------------------------------------ outcome files and the join
def _ids(s, origem):
    """id_aih as int64; ValueError if a value is not 1-18 ASCII digits."""
    t = _texto(s)
    ok = t.str.fullmatch(r'[0-9]{1,18}').to_numpy(dtype=bool)
    if not ok.all():
        raise ValueError('%s: id_aih %r is not a number of 1-18 digits' % (origem, t[~ok].iloc[0]))
    return t.astype(np.int64).to_numpy()


def caminhos_desfechos(raiz, anos=None):
    return [os.path.join(raiz, ARQ_DESFECHOS % a) for a in (ANOS_DESFECHOS if anos is None else anos)]


def _contas(fonte, ano, valores, linhas, tem=None, disc=None):
    """Rows of 11_desfechos.csv of one source and year: `valores` the outcome arrays of its rows (`linhas` rows;
    `tem`, for a sample, the admissions with an outcome row; `disc` the marks of _desfechos)."""
    com = linhas if tem is None else int(tem.sum())
    out = []
    for k in DESFECHOS:
        v = int((~np.isnan(valores[k])).sum())
        r = {'fonte': fonte, 'ano': int(ano), 'desfecho': k, 'linhas': int(linhas), 'validos': v,
             'invalidos': com - v, 'sem_linha': np.nan if tem is None else int(linhas - com)}
        if k == 'morte' and disc is not None:
            r['morte1_cobranca_fora_41_43'] = int(((disc & 3) == MORTE1_SEM_OBITO).sum())
            r['cobranca_41_43_morte0'] = int(((disc & 3) == OBITO_MORTE0).sum())
        if k == 'transferencia' and disc is not None:
            r['cobranca_fora_saidaperm'] = int(((disc & FORA_SAIDAPERM) != 0).sum())
        out.append(r)
    return out


def le_desfechos(raiz, anos=None):
    """The outcome files of the processing years `anos` (default 2015-2026), one at a time (CAMPOS_DESFECHO only):
    (D, counts). D holds `ids` (int64, sorted), each outcome of DESFECHOS in the same order (GUARDA dtypes) and
    `discorda` (the marks of _desfechos); counts are the rows of 11_desfechos.csv of fonte 'desfechos'.
    FileNotFoundError if a file is missing; ValueError if an id_aih is repeated (within or across files)."""
    anos = ANOS_DESFECHOS if anos is None else list(anos)
    caminhos = caminhos_desfechos(raiz, anos)
    faltam = [os.path.relpath(c, raiz) for c in caminhos if not os.path.exists(c)]
    if faltam:
        raise FileNotFoundError('outcome files missing (the join needs every processing year): %s'
                                % ', '.join(faltam))
    ids, de, disc, contas = [], [], [], []
    valores = {k: [] for k in DESFECHOS}
    for a, c in zip(anos, caminhos):
        t = pd.read_csv(c, usecols=CAMPOS_DESFECHO, dtype=str, keep_default_na=False)
        i = _ids(t['id_aih'], os.path.basename(c))
        o, dc = _desfechos(t)
        del t
        v = {k: o[k].to_numpy() for k in DESFECHOS}
        contas += _contas('desfechos', a, v, len(i), disc=dc)
        ids.append(i)
        de.append(np.full(len(i), a, dtype=np.int16))
        disc.append(dc)
        for k in DESFECHOS:
            valores[k].append(v[k].astype(GUARDA[k]))
        del o, v
    ids = np.concatenate(ids)
    ordem = np.argsort(ids, kind='stable')
    ids = ids[ordem]
    rep = np.flatnonzero(ids[1:] == ids[:-1])
    if len(rep):
        de = np.concatenate(de)[ordem]
        exemplos = ', '.join('%d (files of %d and %d)' % (ids[r], de[r], de[r + 1]) for r in rep[:5])
        raise ValueError('id_aih repeated in the outcome files (the join must be one to one): %d repetitions, '
                         'for instance %s' % (len(rep), exemplos))
    D = {'ids': ids, 'discorda': np.concatenate(disc)[ordem]}
    del disc, de
    for k in DESFECHOS:
        D[k] = np.concatenate(valores.pop(k))[ordem]
    return D, pd.DataFrame(contas).reindex(columns=DESFECHOS_COLS)


def junta(ids, D):
    """The outcomes of the admissions `ids` (int64, those of a sample file) from D (le_desfechos): a dict of arrays
    in the order of ids (NaN where the admission has no outcome row), the mask of the admissions with an outcome row,
    and their marks (_desfechos; 0 where none). ValueError if an id is repeated in `ids`."""
    s = np.sort(ids)
    rep = np.flatnonzero(s[1:] == s[:-1])
    if len(rep):
        raise ValueError('id_aih repeated in the sample (the join must be one to one): %d repetitions, for instance '
                         '%s' % (len(rep), ', '.join(str(x) for x in s[rep[:5]])))
    del s
    chaves = D['ids']
    if len(chaves):
        pos = np.searchsorted(chaves, ids)
        pos[pos == len(chaves)] = len(chaves) - 1
        tem = chaves[pos] == ids
    else:
        pos, tem = np.zeros(len(ids), dtype=np.int64), np.zeros(len(ids), dtype=bool)
    out = {}
    for k in DESFECHOS:
        v = D[k][pos] if len(chaves) else np.full(len(ids), np.nan, dtype=GUARDA[k])
        v[~tem] = np.nan
        out[k] = v
    disc = np.where(tem, D['discorda'][pos], 0).astype(np.int8) if len(chaves) else np.zeros(len(ids), np.int8)
    return out, tem, disc


def conta_juncao(fonte, ano, J, tem, disc):
    """Rows of 11_desfechos.csv of a sample file `fonte`, per admission year (`ano` of each admission): admissions,
    valid, invalid (an outcome row with a missing value) and without an outcome row, per outcome."""
    out = []
    for a in np.unique(ano):
        m = ano == a
        out += _contas(fonte, a, {k: J[k][m] for k in DESFECHOS}, int(m.sum()), tem[m], disc[m])
    return pd.DataFrame(out).reindex(columns=DESFECHOS_COLS)


# ------------------------------------------------------------------ flagged conditions
def sinalizadas(raiz):
    """The conditions flagged by Check 12 (results/10_margem.csv: any `sinalizado` True), in the order of the
    conditions. FileNotFoundError if the file is missing: Check 12 must run before the outcomes are read."""
    caminho = os.path.join(raiz, MARGEM)
    if not os.path.exists(caminho):
        raise FileNotFoundError('%s is missing: Check 12 (code/10_margem.py) must run before the outcomes are read'
                                % MARGEM)
    m = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    sim = m['sinalizado'].str.strip().str.lower()
    if not sim.isin(['true', 'false']).all():
        raise ValueError('%s: sinalizado must be True or False' % MARGEM)
    flag = set(m.loc[(sim == 'true').to_numpy(), 'condicao'])
    return tuple(c for c in CONDICOES if c in flag)


# ------------------------------------------------------------------ sample files
def _selecao(entrada):
    """Columns especificacoes.seleciona reads for an entry."""
    cols = ['ano', 'condicao'] + ([entrada['flag']] if entrada['flag'] else [])
    if entrada['filtro'] == 'sem_capitais':
        cols.append('capital')
    elif entrada['filtro'] == 'proprio_municipio':
        cols += list(MUNICIPIOS)
    return cols


def _modelo(entrada):
    """Columns the estimators read for an entry (types, instruments, controls, cluster, fixed effects)."""
    return list(dict.fromkeys(entrada['endogenas'] + entrada['instrumentos'] + entrada['controles'] + [CLUSTER]
                              + [c for f in entrada['fes'] for c in f]))


def colunas_grupo(entradas):
    """Columns of a sample file that its group of entries uses: id_aih, tipo, the selection and the model columns."""
    cols = ['id_aih', 'tipo']
    for e in entradas:
        cols += _selecao(e) + _modelo(e)
    return list(dict.fromkeys(cols))


def grupos_codigos(entradas):
    """Columns read as integer codes: the fixed effects, the cluster and the municipalities of the filter."""
    cols = [CLUSTER]
    for e in entradas:
        cols += [c for f in e['fes'] for c in f]
        if e['filtro'] == 'proprio_municipio':
            cols += list(MUNICIPIOS)
    return list(dict.fromkeys(cols))


def _compacta(x):
    """Integer codes (-1 where missing) as int16 if they fit, else int32; a nullable IntegerArray only if a code is
    missing, else a plain array (the same groups either way)."""
    if len(x) and x.max() < np.iinfo(np.int16).max:
        x = x.astype(np.int16)
    falta = x < 0
    return pd.arrays.IntegerArray(x, falta) if falta.any() else x


def le_colunas(caminho, colunas, grupos, bloco=A.BLOCO):
    """The columns `colunas` of a sample file, read once, in blocks of `bloco` rows, as a dict of arrays of equal
    length (column -> numpy array or pandas extension array; quadro makes a frame of some of them without copying):
    `grupos` as integer codes (07_primeiro_estagio._codigos, then _compacta; munic_res and munic_mov share one
    table), condicao and tipo as categoricals (a value outside the conditions or types stops the run), id_aih as
    int64, capital as a nullable boolean and the others with the dtypes of 06_amostra.TIPOS_COLUNAS. Each block is
    reduced to these arrays at once, and each column is joined from its blocks one at a time."""
    colunas = list(dict.fromkeys(colunas))
    dtype = {c: (str if c == 'id_aih' else A.TIPOS_COLUNAS[c]) for c in colunas}
    mapas, municipios = {}, {}
    for c in grupos:
        mapas[c] = municipios if c in MUNICIPIOS else {}
    cats = {'condicao': CONDICOES, 'tipo': CATEGORIAS_TIPO}
    partes = {c: [] for c in colunas}
    mascara = []
    nome = os.path.basename(caminho)
    with pd.read_csv(caminho, usecols=colunas, dtype=dtype, chunksize=bloco) as leitor:
        for b in leitor:
            for c in colunas:
                s = b[c]
                if c in mapas:
                    partes[c].append(PE._codigos(s, mapas[c]))
                elif c in cats:
                    cod = pd.Categorical(s, categories=cats[c]).codes
                    fora = (cod < 0) & s.notna().to_numpy()
                    if fora.any():
                        raise ValueError('%s: %s %r is not one of %s' % (nome, c, s[fora].iloc[0], cats[c]))
                    partes[c].append(cod.astype(np.int8))
                elif c == 'id_aih':
                    partes[c].append(_ids(s, nome))
                elif c == 'capital':
                    partes[c].append(s.to_numpy(dtype=bool, na_value=False))
                    mascara.append(s.isna().to_numpy())
                else:
                    partes[c].append(s.to_numpy())
    dados = {}
    for c in colunas:
        x = np.concatenate(partes.pop(c)) if partes[c] else np.empty(0, dtype=np.int32)
        if c in mapas:
            dados[c] = _compacta(x)
        elif c in cats:
            dados[c] = pd.Categorical.from_codes(x, cats[c])
        elif c == 'capital':
            dados[c] = pd.arrays.BooleanArray(x, np.concatenate(mascara) if mascara else np.empty(0, bool))
        else:
            dados[c] = x
    return dados


def acrescenta_desfechos(f, D, fonte='amostra'):
    """Joins the outcomes to the sample `f` (the dict of le_colunas, in place: the columns DESFECHOS; id_aih is
    dropped) and returns the rows of 11_desfechos.csv of the sample file `fonte`."""
    J, tem, disc = junta(np.asarray(f.pop('id_aih')), D)
    contas = conta_juncao(fonte, np.asarray(f['ano']), J, tem, disc)
    for k in DESFECHOS:
        f[k] = J.pop(k)
    return contas


def quadro(f, colunas):
    """A frame of the columns `colunas` of the sample dict `f` that shares its arrays (no copy: pandas keeps one block
    per array given with copy=False), with a RangeIndex: row labels are positions in the sample file."""
    return pd.DataFrame({c: f[c] for c in dict.fromkeys(colunas)}, copy=False)


CELULA = '_celula'


def _restrita(codigos, dentro):
    """The integer codes of a column (numpy or IntegerArray) as a nullable array missing outside `dentro` (and where
    it was missing); the codes themselves are shared, not copied, when they are a numpy array."""
    if isinstance(codigos, pd.arrays.IntegerArray):
        valores, falta = codigos.to_numpy(dtype=codigos.dtype.numpy_dtype, na_value=0), codigos.isna()
    else:
        valores, falta = np.asarray(codigos), np.zeros(len(codigos), dtype=bool)
    return pd.arrays.IntegerArray(valores, falta | ~dentro)


def celula(f, pos, entrada, desfechos_):
    """The frame the estimators get for a cell: every row of the sample dict `f` (shared, not copied), the columns of
    the entry, the outcomes `desfechos_` and tipo, with the cluster column (the residence municipality) missing
    outside the rows `pos` (especificacoes.seleciona's) and the boolean column CELULA marking them. comum.prepara
    and 05_estimadores.ajuste drop rows with a missing value in a column they use, so they estimate on exactly the
    cell's rows, in order, with the group codes and the cluster codes a copy of those rows would give (their count of
    rows dropped for a missing value, not written here, then includes the rows outside the cell)."""
    n = len(f[CLUSTER])
    dentro = np.zeros(n, dtype=bool)
    dentro[pos] = True
    dados = {c: f[c] for c in dict.fromkeys(_modelo(entrada) + list(desfechos_) + ['tipo'])}
    dados[CLUSTER] = _restrita(f[CLUSTER], dentro)
    dados[CELULA] = dentro
    return pd.DataFrame(dados, copy=False)


# ------------------------------------------------------------------ estimates
def _mensagem(e):
    return str(e) or type(e).__name__


def _junta_notas(*notas):
    notas = [n for n in notas if n]
    return '; '.join(notas) if notas else np.nan


def _contrastes(entrada):
    return [x[len('tipo_'):] for x in entrada['endogenas']]


def _estimador(d, y, entrada):
    """The rows of 05_estimadores.iv (path 2) or ajuste (path 1) for outcome y on the cell's frame d."""
    if entrada['caminho'] == 'ajuste':
        usadas = list(dict.fromkeys([y] + entrada['endogenas'] + entrada['controles'] + [CLUSTER]
                                    + [c for f in entrada['fes'] for c in f]))
        return E.ajuste(d[usadas], y, entrada['endogenas'], entrada['controles'], entrada['fes'], CLUSTER)
    return E.iv(d, y, entrada['endogenas'], entrada['instrumentos'], entrada['controles'], entrada['fes'], CLUSTER)


def primeiro_estagio(d, entrada):
    """The first stage of a path 2 cell on its frame d (no outcome): ({endogenous type: Wald-form conditional F},
    n), n the rows comum.prepara keeps (07_primeiro_estagio's n). The same F as 05_estimadores.f_sw, which is
    _f_sw on this comum.prepara."""
    P = C.prepara(d, None, entrada['endogenas'], entrada['instrumentos'], entrada['controles'], entrada['fes'],
                  CLUSTER)
    n = int(P['n'])
    return E._f_sw(P), n


def referencia(entrada):
    """The types of the reference group of an entry's design: those whose dummy is not among its endogenous types
    (public in the three-type design and in path 1; public and OSS in the two-type design of c8)."""
    return [t for t in A.TIPOS if 'tipo_' + t not in entrada['endogenas']]


def estima(d, entrada, amostra, desfechos_, erro=None, confere=None):
    """The rows of the part of one (entry, sample): for each outcome of `desfechos_` (the entry's cells with this
    sample, in order) and each type, the estimate, F (path 2), n, clusters, media_publico, perdidos and nota (module
    docstring). `d` is the cell's frame (celula), or None with `erro`, the error that kept it from being built.
    `confere`, if given, is called with (F, first-stage n) of a path 2 cell once its first stage is computed (({},
    None) if it failed), before any outcome regression: the guard of the primary cell (confere_primeiro_estagio)."""
    caminho, tipos = entrada['caminho'], _contrastes(entrada)
    F, n_pe, nota_f = {}, None, None
    if d is not None and caminho != 'ajuste':
        try:
            F, n_pe = primeiro_estagio(d, entrada)
        except MemoryError:
            raise
        except Exception as e:  # noqa: BLE001 (any failure of a cell is recorded and the run goes on)
            nota_f = _mensagem(e)
    if confere is not None:
        confere(F, n_pe)
    ref = referencia(entrada)
    nota_ref = None if ref == ['publico'] else 'media_publico: mean over the reference group (%s)' % ' and '.join(ref)
    linhas = []
    if d is not None:
        dentro = d[CELULA].to_numpy(dtype=bool)
        publico = d['tipo'].isin(ref).to_numpy(dtype=bool)[dentro]
    for y in desfechos_:
        r, nota_est, perdidos, media = None, erro, np.nan, np.nan
        if d is not None:
            v = d[y].to_numpy()[dentro]
            valido = ~np.isnan(v)
            perdidos = int((~valido).sum())
            media = float(v[valido & publico].astype(float).mean()) if (valido & publico).any() else np.nan
            del v
            try:
                r = _estimador(d, y, entrada).set_index('termo')
            except MemoryError:
                raise
            except Exception as e:  # noqa: BLE001
                nota_est = _mensagem(e)
        for x, t in zip(entrada['endogenas'], tipos):
            linha = {'caminho': caminho, 'especificacao': entrada['especificacao'], 'desfecho': y,
                     'amostra': amostra, 'contraste': t, 'media_publico': media, 'perdidos': perdidos}
            for c in ESTIMATIVA_COLS + ['n', 'clusters']:
                linha[c] = r.at[x, c] if r is not None else np.nan
            f = np.nan
            notas = [nota_est]
            if caminho != 'ajuste':
                f = F.get(x, np.nan)
                if nota_f and nota_f != nota_est:
                    notas.append('f_sw: ' + nota_f)
                if np.isfinite(f) and f < LIMIAR_F:
                    notas.append(NOTA_F)
            notas.append(nota_ref)
            linha['f_sw'] = f
            linha['nota'] = _junta_notas(*notas)
            linhas.append(linha)
    return pd.DataFrame(linhas).reindex(columns=PARTE_COLS)


def primaria():
    """(caminho, especificacao, desfecho, amostra) of the primary family and its contrasts (especificacoes)."""
    membros = S.familias()['primaria']
    celulas = {m[:4] for m in membros}
    if len(celulas) != 1:
        raise ValueError('the primary family must be one cell: %s' % sorted(celulas))
    return celulas.pop(), [m[4] for m in membros]


def confere_wre(w, linhas):
    """Stops the run (RuntimeError) unless the t of each bootstrap row of `w` (WRE_COLS) equals coef/ep of the row of
    its contrast among `linhas` (rows of the estimates, with CHAVE) in the primary cell, to TOL_T relative (absolute
    when |coef/ep| < 1). Both are the clustered 2SLS t of the same sample, computed by different routes (wre's cluster
    sums with the fixed-effect correction; comum.mqo2e): a difference means the bootstrap ran on another sample than
    the registered estimate. A bootstrap row that failed (t missing; its error is in its nota) is not compared."""
    (cam, esp, y, am), _ = primaria()
    for _, r in w.iterrows():
        if not np.isfinite(r['t']):
            continue
        o = linhas[(linhas['caminho'] == cam) & (linhas['especificacao'] == esp) & (linhas['desfecho'] == y)
                   & (linhas['amostra'] == am) & (linhas['contraste'] == r['contraste'])]
        t = float(o['coef'].iloc[0] / o['ep'].iloc[0]) if len(o) == 1 else np.nan
        if not (np.isfinite(t) and abs(r['t'] - t) <= TOL_T * max(1.0, abs(t))):
            raise RuntimeError('the WRE t of %s %s %s %s, %s, is %r, but the estimate has coef/ep %r: the bootstrap '
                               'did not run on the sample of the registered estimate' % (cam, esp, y, am,
                                                                                        r['contraste'], r['t'], t))


def registrado(raiz, entrada):
    """The registered first stage of the primary cell, from results/07_primeiro_estagio.csv (07's long layout: one
    row per especificacao, amostra, endogena and termo; valor the statistic, n the first-stage rows): the rows of
    especificacao ESPECIFICACAO_07, the primary sample and termo f_sw. Returns ({endogenous type: Wald F}, n).
    FileNotFoundError if the file is missing; ValueError unless those rows are exactly one per endogenous type of
    `entrada` with a finite F and one n."""
    caminho = os.path.join(raiz, PRIMEIRO_ESTAGIO)
    if not os.path.exists(caminho):
        raise FileNotFoundError('%s is missing: the guard checks the sample file against the registered first stage'
                                % PRIMEIRO_ESTAGIO)
    (_, _, _, am), _ = primaria()
    t = pd.read_csv(caminho, dtype={'especificacao': str, 'amostra': str, 'endogena': str, 'termo': str,
                                    'nota': object})
    r = t[(t['especificacao'] == ESPECIFICACAO_07) & (t['amostra'] == am) & (t['termo'] == 'f_sw')]
    tipos = list(entrada['endogenas'])
    if sorted(r['endogena']) != sorted(tipos) or not np.isfinite(r['valor'].to_numpy(dtype=float)).all() \
            or r['n'].nunique() != 1:
        raise ValueError('%s: the rows %s, %s, f_sw must be one per type of %s, with a finite F and one n'
                         % (PRIMEIRO_ESTAGIO, ESPECIFICACAO_07, am, tipos))
    F = dict(zip(r['endogena'], r['valor'].astype(float)))
    return {x: F[x] for x in tipos}, int(r['n'].iloc[0])


def confere_primeiro_estagio(F, n, ref, quando):
    """Stops the run (RuntimeError) unless the Wald F of each type of `ref` (registrado) equals F's to TOL_F,
    relative, and the first-stage n equals ref's: the sample file would not be the one behind the registered first
    stage. `quando` says where the check ran."""
    Fr, nr = ref
    erros = []
    for x, f0 in Fr.items():
        f = float(F.get(x, np.nan))
        if not (np.isfinite(f) and abs(f - f0) <= TOL_F * abs(f0)):
            erros.append('%s: F %r, registered %r' % (x, f, f0))
    if n is None or int(n) != nr:
        erros.append('first-stage n %r, registered %d' % (n, nr))
    if erros:
        (cam, esp, _, am), _ = primaria()
        raise RuntimeError('guard (%s): the first stage of %s %s, %s differs from %s (%s). The staged %s is not the '
                           'sample file behind the registered first stage; the run stops before any estimate of it '
                           'is written' % (quando, cam, esp, am, PRIMEIRO_ESTAGIO, '; '.join(erros),
                                           ARQ_AMOSTRA % 'amostra'))


def parte_guarda(pasta):
    return os.path.join(pasta, 'guarda__07.csv')


def guarda_07(arquivo, entrada, ref, pasta):
    """The guard before any outcome is read (module docstring): the primary cell of `entrada` (the primary entry)
    built from the sample file `arquivo` with only the columns it needs, its first stage (primeiro_estagio) checked
    against `ref` (registrado), then written to the part guarda__07.csv (GUARDA_COLS) and returned. A run folder
    whose guard part exists is not checked again."""
    destino = parte_guarda(pasta)
    if os.path.exists(destino):
        return pd.read_csv(destino)
    t0 = time.time()
    (_, _, _, am), _ = primaria()
    cols = list(dict.fromkeys(_selecao(entrada) + _modelo(entrada) + ['tipo']))
    f = le_colunas(arquivo, cols, grupos_codigos([entrada]))
    d = celula(f, _linhas(f, entrada, am), entrada, [])
    f = None
    F, n = primeiro_estagio(d, entrada)
    d = None
    gc.collect()
    confere_primeiro_estagio(F, n, ref, 'before any outcome is read')
    Fr, nr = ref
    g = pd.DataFrame({'endogena': list(Fr), 'f_sw': [F[x] for x in Fr], 'f_sw_07': list(Fr.values()), 'n': n,
                      'n_07': nr})[GUARDA_COLS]
    _grava(g, destino)
    print('guard: the first stage of %s, %s equals %s (n %d; F %s) (%.0f s)'
          % (entrada['especificacao'], am, PRIMEIRO_ESTAGIO, n,
             ', '.join('%s %.4f' % (x, F[x]) for x in Fr), time.time() - t0), flush=True)
    return g


def confere_sem_linha(contas):
    """Stops the run (RuntimeError) if a sample file of the counts `contas` (rows of 11_desfechos.csv) has admissions
    without an outcome row: base_<ano> and desfechos_<ano> have the same rows (01_sih.py), so it is a staging or
    pipeline error, and no estimate may run on fewer admissions than the registered sample."""
    m = contas[(contas['fonte'] != 'desfechos') & (contas['desfecho'] == 'morte')]
    soma = m.groupby('fonte', sort=False)['sem_linha'].sum()
    soma = {f: int(n) for f, n in soma.items() if n > 0}
    if soma:
        raise RuntimeError('admissions without an outcome row (%s): base and desfechos files have the same rows, so '
                           'the staged outcome files are not those of the base files; no estimate of this sample '
                           'file was computed (counts in the part desfechos__<file>.csv)'
                           % ', '.join('%s: %d' % (f, n) for f, n in soma.items()))


def estima_wre(d, entrada, B, erro=None):
    """The wild bootstrap rows (WRE_COLS) of the primary contrasts, on the cell's frame d: one comum.prepara with the
    fixed-effect codes, then wre.wre for the column of each primary type (seed wre.SEMENTE)."""
    (_, _, y, _), tipos = primaria()
    P, nota = None, erro
    if d is not None:
        try:
            P = C.prepara(d, y, entrada['endogenas'], entrada['instrumentos'], entrada['controles'], entrada['fes'],
                          CLUSTER, com_codigos=True)
        except MemoryError:
            raise
        except Exception as e:  # noqa: BLE001
            nota = _mensagem(e)
    linhas = []
    for t in tipos:
        r = {'contraste': t, 't': np.nan, 'p_wre': np.nan, 'B': B, 'nota': nota}
        if P is not None:
            try:
                w = WRE.wre(P, P['x'].index('tipo_' + t), B=B, semente=WRE.SEMENTE)
                r.update(t=w['t'], p_wre=w['p'], B=w['B'], nota=np.nan)
            except MemoryError:
                raise
            except Exception as e:  # noqa: BLE001
                r['nota'] = _mensagem(e)
        linhas.append(r)
    return pd.DataFrame(linhas).reindex(columns=WRE_COLS)


# ------------------------------------------------------------------ parts and assembly
def _amostras(entrada):
    """The samples of an entry's cells, in order, each with its outcomes in order."""
    por = {}
    for y, a in entrada['celulas']:
        por.setdefault(a, []).append(y)
    return list(por.items())


def parte(pasta, entrada, amostra):
    return os.path.join(pasta, '%s__%s__%s.csv' % (entrada['caminho'], entrada['especificacao'], amostra))


def parte_wre(pasta, B):
    return os.path.join(pasta, 'wre__B%d.csv' % B)


def parte_desfechos(pasta, fonte):
    return os.path.join(pasta, 'desfechos__%s.csv' % fonte)


def familias_holm(tab, familias=None):
    """`tab` with familia and p_holm: Holm within each family of especificacoes.familias (or `familias`), a member
    with a missing p counted as p = 1 and its nota saying so. ValueError if a member is not exactly one row."""
    familias = S.familias() if familias is None else familias
    tab = tab.copy()
    tab['familia'] = pd.Series([None] * len(tab), index=tab.index, dtype=object)
    tab['p_holm'] = np.nan
    tab['nota'] = tab['nota'].astype(object)
    chaves = pd.Series(range(len(tab)), index=pd.MultiIndex.from_frame(tab[CHAVE]))
    for nome, membros in familias.items():
        linhas = []
        for m in membros:
            i = chaves.get(m) if m in chaves.index else None
            if i is None or np.ndim(i) != 0:
                raise ValueError('Holm family %s: member %s must be exactly one row of the estimates' % (nome, m))
            linhas.append(int(i))
        p = tab['p'].iloc[linhas]
        tab.iloc[linhas, tab.columns.get_loc('familia')] = nome
        tab.iloc[linhas, tab.columns.get_loc('p_holm')] = holm(p).to_numpy()
        for i, pi in zip(linhas, p.to_numpy()):
            if np.isnan(pi):
                antes = tab['nota'].iat[i]
                tab.iat[i, tab.columns.get_loc('nota')] = _junta_notas(
                    antes if isinstance(antes, str) else None, 'counted as p = 1 in the Holm family %s' % nome)
    return tab


def limiares_holm(p, alfa=ALFA):
    """The Holm threshold of each member of a family, in the order of `p` (its clustered p-values; a missing p counts
    as 1, as in holm): the i-th smallest (i = 0, 1, ...; stable among ties) is compared with alfa / (m - i) as long
    as every smaller one rejects (p < its threshold); once one does not reject Holm stops, and the members after it
    keep that step's threshold. For the primary family (m = 2): 2.5% for the smaller p; 5% for the other if the
    smaller rejects, else 2.5%."""
    q = np.minimum(pd.Series(p, dtype=float).fillna(1.0).to_numpy(), 1.0)
    m = len(q)
    lim = np.empty(m)
    atual, rejeita = np.nan, True
    for i, j in enumerate(np.argsort(q, kind='stable')):
        if rejeita:
            atual = alfa / (m - i)
            rejeita = bool(q[j] < atual)
        lim[j] = atual
    return lim


def wre_discorda(tab):
    """The column wre_discorda of `tab` (with familia, p and p_wre): on the rows of the primary family, True when
    p_wre and p fall on different sides of the row's Holm threshold (limiares_holm of the family's clustered p; a p
    below it rejects), False when on the same side, missing when either is missing; missing on every other row."""
    out = pd.Series([np.nan] * len(tab), index=tab.index, dtype=object)
    prim = np.flatnonzero((tab['familia'] == 'primaria').to_numpy(dtype=bool))
    lim = limiares_holm(tab['p'].iloc[prim])
    for i, li in zip(prim, lim):
        p, w = float(tab['p'].iat[i]), float(tab['p_wre'].iat[i])
        if np.isfinite(p) and np.isfinite(w):
            out.iat[i] = bool((p < li) != (w < li))
    return out


def monta(pasta, entradas, B, sinal=()):
    """11_estimativas from the parts: the rows in the order of the entries, their cells and types (every registered
    row exactly once), Holm by family, the bootstrap p and B on the primary rows, wre_discorda, and NOTA_C12 on the
    path 2 rows of the conditions `sinal` flagged by Check 12."""
    tab = pd.concat([pd.read_csv(parte(pasta, e, a), dtype={'nota': object}) for e in entradas
                     for a, _ in _amostras(e)], ignore_index=True)
    chaves = [(e['caminho'], e['especificacao'], y, a, t) for e in entradas for y, a in e['celulas']
              for t in _contrastes(e)]
    indice = pd.MultiIndex.from_frame(tab[CHAVE])
    if not indice.is_unique or len(tab) != len(chaves) or set(indice) != set(chaves):
        raise RuntimeError('the parts do not hold every registered estimate exactly once')
    tab = tab.set_index(CHAVE).loc[chaves].reset_index()
    tab = familias_holm(tab)
    tab['p_wre'] = np.nan
    tab['b_wre'] = np.nan
    (cam, esp, y, am), _ = primaria()
    w = pd.read_csv(parte_wre(pasta, B), dtype={'nota': object})
    confere_wre(w, tab)
    nota = tab.columns.get_loc('nota')
    for _, r in w.iterrows():
        i = np.flatnonzero((tab['caminho'] == cam) & (tab['especificacao'] == esp) & (tab['desfecho'] == y)
                           & (tab['amostra'] == am) & (tab['contraste'] == r['contraste']))[0]
        tab.iat[i, tab.columns.get_loc('p_wre')] = r['p_wre']
        tab.iat[i, tab.columns.get_loc('b_wre')] = r['B']
        if isinstance(r['nota'], str) and r['nota']:
            antes = tab['nota'].iat[i]
            tab.iat[i, nota] = _junta_notas(antes if isinstance(antes, str) else None, 'WRE: ' + r['nota'])
    tab['wre_discorda'] = wre_discorda(tab)
    for i in np.flatnonzero(((tab['caminho'] != 'ajuste') & tab['amostra'].isin(list(sinal))).to_numpy(dtype=bool)):
        antes = tab['nota'].iat[i]
        tab.iat[i, nota] = _junta_notas(antes if isinstance(antes, str) else None, NOTA_C12)
    return tab[SAIDA_COLS]


def _linhas(f, entrada, amostra):
    """Positions in the sample dict `f` of the rows of a cell (especificacoes.seleciona on its selection columns)."""
    return S.seleciona(quadro(f, _selecao(entrada)), entrada, amostra).index.to_numpy()


def _colunas_tarefa(entrada, desfechos_):
    return _selecao(entrada) + _modelo(entrada) + list(desfechos_) + ['tipo']


def _ordena(f, tarefas):
    """The tasks of a group from the fewest rows to the most (stable: the registered order among equals), so that the
    largest estimates run when the fewest columns are held. A task whose rows cannot be selected goes first (it fails
    again, into its rows, when it runs)."""
    def tamanho(t):
        try:
            return len(_linhas(f, t[0], t[1]))
        except MemoryError:
            raise
        except Exception:  # noqa: BLE001
            return -1
    n = [tamanho(t) for t in tarefas]
    return [tarefas[i] for i in sorted(range(len(tarefas)), key=lambda i: n[i])]


def _grava(df, destino):
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    A.grava_atomico(lambda t: df.to_csv(t, index=False, float_format='%.10g'), destino)


def pasta_partes(raiz, entradas):
    """The folder of the parts of a run whose code and inputs are the files `entradas`: <raiz>/PARTES/<impressao>
    (06_amostra.impressao), created if needed. Unlike 06_amostra.pasta_partes, the folders of other runs are kept:
    every attempt on the outcomes keeps its parts (final review I1)."""
    pasta = os.path.join(raiz, PARTES, A.impressao(entradas))
    os.makedirs(pasta, exist_ok=True)
    return pasta


def md5(caminho):
    """The md5 (hex) of a file, read in blocks."""
    h = hashlib.md5()
    with open(caminho, 'rb') as f:
        for bloco in iter(lambda: f.read(1 << 20), b''):
            h.update(bloco)
    return h.hexdigest()


def _git(*args):
    """The output of git in the folder of the code (stripped), or None outside git or if git fails."""
    try:
        r = subprocess.run(['git', '-C', AQUI] + list(args), capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _agora():
    return datetime.datetime.now().astimezone()


def sinteticos(raiz, md5s):
    """Whether the outcome files are the synthetic ones of code/ensaio_desfechos.py: False without its marker
    (MARCA_SINTETICOS); True when the marker lists, for every outcome file, the md5 in `md5s` (relative path ->
    md5). RuntimeError when the marker exists and an outcome file is not listed with that md5: synthetic and real
    outcome files must never meet in one root."""
    caminho = os.path.join(raiz, MARCA_SINTETICOS)
    if not os.path.exists(caminho):
        return False
    with open(caminho, encoding='utf-8') as f:
        listados = json.load(f).get('md5') or {}
    outros = [k for k in md5s if k.startswith(os.path.dirname(ARQ_DESFECHOS) + '/desfechos_')
              and listados.get(k) != md5s[k]]
    if outros:
        raise RuntimeError('%s marks this root as a rehearsal with synthetic outcomes, but %s is not the file it '
                           'wrote: real outcome files must not be staged into a rehearsal root' % (MARCA_SINTETICOS,
                                                                                                  outros[0]))
    return True


def _faixa(texto):
    linha = '#' * 100
    return '\n'.join([linha, '# ' + texto, linha])


def _grava_registro(registro, destinos):
    for destino in destinos:
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        A.grava_atomico(lambda t: _json(registro, t), destino)


def _json(registro, caminho):
    with open(caminho, 'w', encoding='utf-8') as f:
        json.dump(registro, f, indent=2, ensure_ascii=False)
        f.write('\n')


def principal(raiz=RAIZ, b_wre=B_REGISTRADO, sobrescrever=False, teste=False):
    """The run (module docstring): the results not overwritten without `sobrescrever`, flagged conditions, inputs
    checked, the run record started, the guard, parts by sample file, assembly, the run record finished."""
    inicio = _agora()
    destino = os.path.join(raiz, SAIDA)
    if os.path.exists(destino) and not sobrescrever:
        raise FileExistsError('%s exists: a run on the outcomes does not replace another; rerun with --sobrescrever '
                              'only if replacing it is intended (the parts and records of earlier runs are kept)'
                              % SAIDA)
    sinal = sinalizadas(raiz)
    print('conditions flagged by Check 12: %s' % (', '.join(sinal) or 'none'), flush=True)
    entradas = S.estimativas(sinal)
    grupos = {}
    for e in entradas:
        grupos.setdefault(e['amostra_arquivo'], []).append(e)
    arquivos = {g: os.path.join(raiz, ARQ_AMOSTRA % g) for g in grupos}
    desf = caminhos_desfechos(raiz)
    insumos = [os.path.join(raiz, MARGEM), os.path.join(raiz, PRIMEIRO_ESTAGIO)] + list(arquivos.values()) + desf
    faltam = [os.path.relpath(c, raiz) for c in insumos if not os.path.exists(c)]
    if faltam:
        raise FileNotFoundError('input files missing: %s (sample variants: code/06_amostra.py with its option; '
                                'first stage: code/07_primeiro_estagio.py; outcome files: staged from the author\'s '
                                'computer)' % ', '.join(faltam))
    (cam_p, esp_p, _, am_p), _ = primaria()
    e_p = next(e for e in entradas if (e['caminho'], e['especificacao']) == (cam_p, esp_p))
    ref = registrado(raiz, e_p)
    pasta = pasta_partes(raiz, CODIGO + insumos)
    print('parts: %s' % os.path.relpath(pasta, raiz), flush=True)
    md5s = {os.path.relpath(c, raiz).replace(os.sep, '/'): md5(c) for c in insumos}
    sint = sinteticos(raiz, md5s)
    if sint:
        print(_faixa('REHEARSAL: the outcome files of this root are SYNTHETIC (code/ensaio_desfechos.py); nothing '
                     'below is a result'), flush=True)
    alterado = _git('status', '--porcelain', '--', '.')
    registro = {'script': 'code/11_estimacao.py', 'impressao': os.path.basename(pasta),
                'pasta_partes': os.path.relpath(pasta, raiz).replace(os.sep, '/'), 'b_wre': int(b_wre),
                'teste': bool(teste), 'commit': _git('rev-parse', 'HEAD') or 'unknown',
                'codigo_alterado': None if alterado is None else [x for x in alterado.splitlines() if x],
                'desfechos_sinteticos': sint, 'entradas': md5s, 'guarda_07': None,
                'inicio': inicio.isoformat(timespec='seconds'), 'fim': None, 'python': platform.python_version(),
                'pandas': pd.__version__, 'numpy': np.__version__, 'pico_memoria_mb': None}
    proprio = os.path.join(pasta, 'execucao_%s.json' % inicio.strftime('%Y%m%dT%H%M%S%f'))
    _grava_registro(registro, [proprio])

    g = guarda_07(arquivos[e_p['amostra_arquivo']], e_p, ref, pasta)
    registro['guarda_07'] = {'n': int(g['n'].iloc[0]), 'n_07': int(g['n_07'].iloc[0]),
                             'f_sw': dict(zip(g['endogena'], g['f_sw'].astype(float))),
                             'f_sw_07': dict(zip(g['endogena'], g['f_sw_07'].astype(float)))}
    _grava_registro(registro, [proprio])

    def falta(g):
        """The parts of group g still to do: [(entry, sample, outcomes, estimate part missing, bootstrap due)]."""
        out = []
        for e in grupos[g]:
            for a, ys in _amostras(e):
                faz_wre = (e['caminho'], e['especificacao'], a) == (cam_p, esp_p, am_p) and \
                    not os.path.exists(parte_wre(pasta, b_wre))
                faz = not os.path.exists(parte(pasta, e, a))
                if faz or faz_wre:
                    out.append((e, a, ys, faz, faz_wre))
        return out
    pendentes = {g: falta(g) for g in grupos}
    pendentes = {g: p for g, p in pendentes.items() if p or not os.path.exists(parte_desfechos(pasta, g))}
    D = None
    if pendentes or not os.path.exists(parte_desfechos(pasta, 'arquivos')):
        t0 = time.time()
        D, contas = le_desfechos(raiz)
        _grava(contas, parte_desfechos(pasta, 'arquivos'))
        print('outcome files: %d rows, %d ids (%.0f s)' % (contas.groupby('ano')['linhas'].first().sum(),
                                                         len(D['ids']), time.time() - t0), flush=True)
    # the main sample (the group of the primary estimate) last: the outcomes are released after its join
    ordem = sorted(grupos, key=lambda g: g == e_p['amostra_arquivo'])
    ultimo = [g for g in ordem if g in pendentes][-1:]
    for g in ordem:
        if g not in pendentes:
            print('%s: every part already written' % g)
            continue
        t0 = time.time()
        f = le_colunas(arquivos[g], colunas_grupo(grupos[g]), grupos_codigos(grupos[g]))
        contas = acrescenta_desfechos(f, D, g)
        if [g] == ultimo:
            D = None
        _grava(contas, parte_desfechos(pasta, g))
        sem = contas.loc[contas['desfecho'] == 'morte', ['linhas', 'invalidos', 'sem_linha']].sum()
        print('%s: %d admissions, death invalid %d, without an outcome row %d (%.0f s)'
              % (g, sem['linhas'], sem['invalidos'], sem['sem_linha'], time.time() - t0), flush=True)
        confere_sem_linha(contas)
        tarefas = _ordena(f, pendentes[g])
        for i, (e, a, ys, faz, faz_wre) in enumerate(tarefas):
            t0 = time.time()
            nome = '%s %s, %s' % (e['caminho'], e['especificacao'], a)
            d, erro = None, None
            try:
                d = celula(f, _linhas(f, e, a), e, ys)
            except MemoryError:
                raise
            except Exception as x:  # noqa: BLE001
                erro = _mensagem(x)
            fica = {c for t in tarefas[i + 1:] for c in _colunas_tarefa(t[0], t[2])}
            for c in [c for c in f if c not in fica]:
                del f[c]                                   # d still holds what this task uses
            if faz:
                primario = (e['caminho'], e['especificacao'], a) == (cam_p, esp_p, am_p)
                r = estima(d, e, a, ys, erro, confere=(lambda F, n: confere_primeiro_estagio(
                    F, n, ref, 'at the estimate')) if primario else None)
                _grava(r, parte(pasta, e, a))
                print('%s: %s (%.0f s)' % (nome, _resumo(r), time.time() - t0), flush=True)
            if faz_wre:
                t1 = time.time()
                w = estima_wre(d, e, b_wre, erro)
                confere_wre(w, r if faz else pd.read_csv(parte(pasta, e, a), dtype={'nota': object}))
                _grava(w, parte_wre(pasta, b_wre))
                print('%s: WRE, B %d: %s (%.0f s)' % (nome, b_wre, ', '.join(
                    '%s t %.3f p %.4f' % (r_['contraste'], r_['t'], r_['p_wre']) for _, r_ in w.iterrows()),
                    time.time() - t1), flush=True)
            d = None
            gc.collect()
        f = None
        gc.collect()
    D = None
    tab = monta(pasta, entradas, b_wre, sinal)
    contas = pd.concat([pd.read_csv(parte_desfechos(pasta, g)) for g in ['arquivos'] + list(grupos)],
                       ignore_index=True)
    confere_sem_linha(contas)
    _grava(tab, destino)
    _grava(contas.reindex(columns=DESFECHOS_COLS), os.path.join(raiz, SAIDA_DESFECHOS))
    prim = tab[tab['familia'] == 'primaria']
    with pd.option_context('display.width', 200, 'display.max_columns', 20):
        print('primary contrasts:\n    ' + prim[['contraste', 'coef', 'ep', 'p', 'p_holm', 'p_wre', 'wre_discorda',
                                                 'f_sw', 'n', 'media_publico', 'perdidos']].to_string(index=False)
              .replace('\n', '\n    '))
    print('rows with a note: %d of %d' % (tab['nota'].notna().sum(), len(tab)))
    pico = A.pico_memoria_mb()
    if pico is not None:
        print('peak memory: %.0f MB' % pico)
    registro.update(fim=_agora().isoformat(timespec='seconds'),
                    pico_memoria_mb=None if pico is None else round(float(pico)))
    _grava_registro(registro, [proprio, os.path.join(raiz, EXECUCAO)])
    print('written: %s (%d rows), %s, %s' % (destino, len(tab), os.path.join(raiz, SAIDA_DESFECHOS),
                                             os.path.join(raiz, EXECUCAO)), flush=True)
    if sint:
        print(_faixa('REHEARSAL: these estimates come from SYNTHETIC outcomes (code/ensaio_desfechos.py)'),
              flush=True)
    return tab


def _resumo(r):
    """One line about a part's rows: n, the coefficients of the first outcome and the notes."""
    feitas = r[r['coef'].notna()]
    if len(feitas):
        p = feitas[feitas['desfecho'] == feitas['desfecho'].iloc[0]]
        txt = 'n %d, %s: %s' % (p['n'].iloc[0], p['desfecho'].iloc[0], ', '.join(
            '%s %.3f (%.3f)' % (c, b, s) for c, b, s in zip(p['contraste'], p['coef'], p['ep'])))
    else:
        txt = 'no estimate'
    notas = sorted(set(r['nota'].dropna()))
    return txt + ('; notes: ' + ' | '.join(notas) if notas else '')


def argumentos(argv=None):
    """The command line (module docstring, Usage): --b-wre other than 9,999 only with --teste."""
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', default=RAIZ)
    ap.add_argument('--b-wre', type=int, default=B_REGISTRADO,
                    help='bootstrap samples of the WRE (PAP: 9999; another value only with --teste)')
    ap.add_argument('--teste', action='store_true', help='allow --b-wre other than 9999 (tests)')
    ap.add_argument('--sobrescrever', action='store_true',
                    help='replace an existing %s (and %s, %s)' % (SAIDA, SAIDA_DESFECHOS, EXECUCAO))
    args = ap.parse_args(argv)
    if args.b_wre < 1:
        ap.error('--b-wre must be a positive integer')
    if args.b_wre != B_REGISTRADO and not args.teste:
        ap.error('--b-wre %d: the plan registers B = %d (PAP Section 8); another B only with --teste'
                 % (args.b_wre, B_REGISTRADO))
    return args


def main(argv=None):
    args = argumentos(argv)
    PE.devolve_memoria()
    principal(args.raiz, args.b_wre, args.sobrescrever, args.teste)
    return 0


if __name__ == '__main__':
    sys.exit(main())
