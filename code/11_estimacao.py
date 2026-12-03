"""Every estimate the pre-analysis plan registers on the outcomes (PAP Sections 5, 7-9): the two primary contrasts with
Holm's procedure and the wild bootstrap check, the per-condition families, transfer and length of stay, the OSS
contrast, path 1, Checks 1-11 and the re-estimate of Check 12 without the flagged conditions. The only script that
opens the sealed outcome files; it runs once on the real outcomes, after the author's go-ahead (Phase 2 plan, Task 9),
and is tested on synthetic files only (tests/test_estimacao.py).

Reads
  results/10_margem.csv                    the conditions flagged by Check 12 (any `sinalizado` True), which decide
                                           c12_sem_sinalizadas (especificacoes.estimativas). The run stops if the
                                           file is missing: Check 12 runs before any outcome is read;
  data/derived/<amostra_arquivo>.csv.gz    the sample file of each estimate (amostra.csv.gz, 06_amostra.py, and the
                                           variants amostra_<rotulo>.csv.gz of Checks 4, 6 and 9), each read once,
                                           in blocks, with only the columns its estimates use;
  data/derived/sih/desfechos_<ano>.csv.gz  processing years 2015-2026 (01_sih.py, text): id_aih, morte, cobranca,
                                           dias_perm. dt_saida, uti_dias and val_tot are not read.
A missing sample or outcome file stops the run before anything is computed.

Outcomes (PAP Section 5; desfechos), binary ones in percentage points (indicator x 100):
  morte                   MORTE stripped: '1' or '1.0' -> 100, '0' or '0.0' -> 0, anything else missing;
  transferencia           COBRANCA stripped and, if all digits, zero-padded to two characters: '31' -> 100 (transfer
                          to another establishment, SAIDAPERM.CNV of TAB_SIH), any other two-digit code -> 0, blank,
                          non-digit or longer codes missing;
  dias                    DIAS_PERM as a number, in days, kept if finite and >= 0 (not trimmed), else missing;
  morte_ou_transferencia  Check 5: 100 if either part is 100, 0 if both are 0, else missing (ruling of 03/12/2026).
An admission whose value is missing, or that has no outcome row, is left out of that outcome's estimates (and only
that outcome's) and counted.

Join. The outcome files are joined to each sample by id_aih as int64 (13 digits; a value that is not 1-18 digits
stops the run). The join is one to one: an id_aih repeated in the outcome files (within a file or across years), or
in a sample file, stops the run; an admission of the sample with no outcome row is counted (sem_linha) and its
outcomes are missing. base_<ano> and desfechos_<ano> have the same rows (01_sih.py), so such an admission means a
staging or pipeline error: the run prints a WARNING naming the sample file and the count (after its join and again at
the end) and goes on; the count is in 11_desfechos.csv (sem_linha).

Estimates. For each entry of especificacoes.estimativas (with the flagged conditions) and each of its registered
cells (entrada['celulas'], exactly those), the rows of the cell are especificacoes.seleciona's (years, IV sample
flag, filter, excluded conditions, sample); then
  path 2 (iv, iv_2tipos)  05_estimadores.iv with the entry's endogenous types, instruments, controls and fixed
                          effects, clustered by residence municipality; the conditional F of each type (Wald form,
                          05_estimadores.f_sw) once per entry and sample, on the rows of the cell before the
                          outcome's missing rows are dropped (the first-stage sample), reused for every outcome;
  path 1 (ajuste)         05_estimadores.ajuste with the entry's types and fixed effects; no F.
Inference (05_estimadores, comum): clustered sandwich times G/(G-1)(N-1)/(N-K), t with G-1 degrees of freedom.
Holm (holm, familias_holm): within each family of especificacoes.familias at a family-wise 5%; a member whose p
is missing (a failed estimate) counts as p = 1, so the family keeps its size, and its row says so. Wild bootstrap:
wre.wre (B = --b-wre, 9,999 by default as PAP Section 8; seed wre.SEMENTE) on the two members of the family
primaria (principal, morte, pooled; nonprofit and for-profit), from one comum.prepara(..., com_codigos=True), j the
column of the type; its t must equal the registered row's coef/ep (to TOL_T, relative), else the run stops
(confere_wre: the bootstrap would have run on another sample than the estimate). A failure in one cell (for
instance a variant sample with no OSS hospital, or collinear instruments) is recorded in its rows (nota, estimates empty) and the run goes on; MemoryError is not caught (it is
the machine's, not the cell's, and a recorded failure would not be retried by a rerun).

Writes
  results/11_estimativas.csv  one row per (caminho, especificacao, desfecho, amostra, contraste) (CHAVE; contraste:
      each endogenous type without 'tipo_': three in iv and ajuste, two in iv_2tipos), in the order of the
      specifications and their cells, columns SAIDA_COLS:
      coef, ep, ic_inf, ic_sup, p   the estimate (points for binary outcomes, days for dias), clustered standard
                                    error, 95% interval and p;
      familia, p_holm               the row's Holm family and Holm-adjusted p (empty outside the families);
      p_wre                         the wild bootstrap p (equal-tailed) of the two primary rows only (0 when t lies
                                    outside the range of the B bootstrap t*);
      f_sw                          path 2: the conditional F of the row's type in its specification and sample;
                                    path 1 empty;
      n, clusters                   admissions and residence municipalities of the estimate;
      media_publico                 mean outcome of the cell's admissions in public hospitals (tipo publico, also
                                    in the two-type design) with a valid outcome (PAP Section 8: beside the mean
                                    outcome in public hospitals), before the estimator drops rows with a missing
                                    control, fixed effect or cluster and singletons;
      perdidos                      admissions of the cell whose outcome is missing (no outcome row or a missing
                                    value);
      nota                          joined by '; ': the error of a failed estimate; 'f_sw: <error>' if only the F
                                    failed; NOTA_F where the F of the row's type is below 10 (PAP Section 9: the
                                    check is reported as weak); the Holm note of a failed member; 'WRE: <error>'.
  results/11_desfechos.csv    counts of the outcomes (DESFECHOS_COLS): fonte 'desfechos', per processing year and
      outcome, the rows of the outcome file (linhas) with a valid and an invalid value; fonte <amostra_arquivo>, per
      admission year and outcome, the admissions of that sample file (all its rows), with a valid outcome, with an
      outcome row whose value is invalid and with no outcome row (linhas = validos + invalidos + sem_linha). On the
      morte rows, morte1_cobranca_fora_41_43 (MORTE 1 and COBRANCA not 41-43, the death codes) and
      cobranca_41_43_morte0 (COBRANCA 41-43 and MORTE 0), as information: MORTE is the registered definition.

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
data/derived/estimacao_partes/<run>/<caminho>__<especificacao>__<amostra>.csv, the bootstrap to wre__B<B>.csv and
the outcome counts to desfechos__arquivos.csv and desfechos__<amostra_arquivo>.csv; a rerun skips the parts written
(and reads no sample file whose parts are all written, and no outcome file if every part is written), and the
results are assembled from the parts at the end. <run> is the start of the SHA-256 of the code (CODIGO: every file of
code/ the script imports), results/10_margem.csv, the sample files and the outcome files (06_amostra.pasta_partes): a
part made from other code or inputs is never reused.

Usage (repository root): python code/11_estimacao.py [--raiz DIR] [--b-wre 9999]
"""
import argparse
import gc
import importlib
import os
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
MARGEM = 'results/10_margem.csv'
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
ANOS_DESFECHOS = list(sih.ANOS_ARQUIVOS)              # processing years of the outcome files, 2015-2026
CAMPOS_DESFECHO = ['id_aih', 'morte', 'cobranca', 'dias_perm']
DESFECHOS = ('morte', 'transferencia', 'dias', 'morte_ou_transferencia')
GUARDA = {'morte': np.float32, 'transferencia': np.float32, 'dias': np.float64, 'morte_ou_transferencia': np.float32}
TRANSFERENCIA = '31'
OBITO = ('41', '42', '43')
CLUSTER = PE.CLUSTER
CONDICOES = list(sih.CONDICOES)
CATEGORIAS_TIPO = list(A.TIPOS) + [A.INDEFINIDO]
MUNICIPIOS = ('munic_res', 'munic_mov')
LIMIAR_F = 10.0
NOTA_F = 'F abaixo de 10'
CHAVE = ['caminho', 'especificacao', 'desfecho', 'amostra', 'contraste']
ESTIMATIVA_COLS = ['coef', 'ep', 'ic_inf', 'ic_sup', 'p']
PARTE_COLS = CHAVE + ESTIMATIVA_COLS + ['f_sw', 'n', 'clusters', 'media_publico', 'perdidos', 'nota']
SAIDA_COLS = CHAVE + ESTIMATIVA_COLS + ['familia', 'p_holm', 'p_wre', 'f_sw', 'n', 'clusters', 'media_publico',
                                        'perdidos', 'nota']
WRE_COLS = ['contraste', 't', 'p_wre', 'B', 'nota']
DESFECHOS_COLS = ['fonte', 'ano', 'desfecho', 'linhas', 'validos', 'invalidos', 'sem_linha',
                  'morte1_cobranca_fora_41_43', 'cobranca_41_43_morte0']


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
    """The four outcomes of desfechos, and the discordance code of each row: 1 where MORTE is 1 and COBRANCA is
    not a death code (41-43), 2 where COBRANCA is a death code and MORTE is 0, 0 otherwise."""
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
    disc[(morte == 100) & ~obito] = 1
    disc[(morte == 0) & obito] = 2
    out = pd.DataFrame({'morte': morte, 'transferencia': transf, 'dias': dias, 'morte_ou_transferencia': junta_},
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
    `tem`, for a sample, the admissions with an outcome row; `disc` the discordance codes)."""
    com = linhas if tem is None else int(tem.sum())
    out = []
    for k in DESFECHOS:
        v = int((~np.isnan(valores[k])).sum())
        r = {'fonte': fonte, 'ano': int(ano), 'desfecho': k, 'linhas': int(linhas), 'validos': v,
             'invalidos': com - v, 'sem_linha': np.nan if tem is None else int(linhas - com)}
        if k == 'morte' and disc is not None:
            r['morte1_cobranca_fora_41_43'] = int((disc == 1).sum())
            r['cobranca_41_43_morte0'] = int((disc == 2).sum())
        out.append(r)
    return out


def le_desfechos(raiz, anos=None):
    """The outcome files of the processing years `anos` (default 2015-2026), one at a time (CAMPOS_DESFECHO only):
    (D, counts). D holds `ids` (int64, sorted), each outcome of DESFECHOS in the same order (GUARDA dtypes) and
    `discorda` (the discordance codes of _desfechos); counts are the rows of 11_desfechos.csv of fonte 'desfechos'.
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
    and their discordance codes (0 where none). ValueError if an id is repeated in `ids`."""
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


def estima(d, entrada, amostra, desfechos_, erro=None):
    """The rows of the part of one (entry, sample): for each outcome of `desfechos_` (the entry's cells with this
    sample, in order) and each type, the estimate, F (path 2), n, clusters, media_publico, perdidos and nota (module
    docstring). `d` is the cell's frame (celula), or None with `erro`, the error that kept it from being built."""
    caminho, tipos = entrada['caminho'], _contrastes(entrada)
    F, nota_f = {}, None
    if d is not None and caminho != 'ajuste':
        try:
            F = E.f_sw(d, entrada['endogenas'], entrada['instrumentos'], entrada['controles'], entrada['fes'],
                       CLUSTER)
        except MemoryError:
            raise
        except Exception as e:  # noqa: BLE001 (any failure of a cell is recorded and the run goes on)
            nota_f = _mensagem(e)
    linhas = []
    if d is not None:
        dentro = d[CELULA].to_numpy(dtype=bool)
        publico = (d['tipo'] == 'publico').to_numpy(dtype=bool)[dentro]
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


def avisa_sem_linha(contas):
    """Prints a WARNING for each sample file of the counts `contas` (rows of 11_desfechos.csv) with admissions that
    have no outcome row; returns {sample file: count}."""
    m = contas[(contas['fonte'] != 'desfechos') & (contas['desfecho'] == 'morte')]
    soma = m.groupby('fonte', sort=False)['sem_linha'].sum()
    soma = {f: int(n) for f, n in soma.items() if n > 0}
    for f, n in soma.items():
        print('WARNING: %s: %d admissions have no outcome row; base and desfechos files have the same rows, so '
              'check the staged outcome files (these admissions are left out of every estimate; sem_linha in %s)'
              % (f, n, SAIDA_DESFECHOS), flush=True)
    return soma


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


def monta(pasta, entradas, B):
    """11_estimativas from the parts: the rows in the order of the entries, their cells and types (every registered
    row exactly once), Holm by family, the bootstrap p on the primary rows."""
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
    (cam, esp, y, am), _ = primaria()
    w = pd.read_csv(parte_wre(pasta, B), dtype={'nota': object})
    confere_wre(w, tab)
    for _, r in w.iterrows():
        i = np.flatnonzero((tab['caminho'] == cam) & (tab['especificacao'] == esp) & (tab['desfecho'] == y)
                           & (tab['amostra'] == am) & (tab['contraste'] == r['contraste']))[0]
        tab.iat[i, tab.columns.get_loc('p_wre')] = r['p_wre']
        if isinstance(r['nota'], str) and r['nota']:
            antes = tab['nota'].iat[i]
            tab.iat[i, tab.columns.get_loc('nota')] = _junta_notas(antes if isinstance(antes, str) else None,
                                                                   'WRE: ' + r['nota'])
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


def principal(raiz=RAIZ, b_wre=WRE.B_PADRAO):
    """The run (module docstring): flagged conditions, inputs checked, parts by sample file, assembly."""
    sinal = sinalizadas(raiz)
    print('conditions flagged by Check 12: %s' % (', '.join(sinal) or 'none'), flush=True)
    entradas = S.estimativas(sinal)
    grupos = {}
    for e in entradas:
        grupos.setdefault(e['amostra_arquivo'], []).append(e)
    arquivos = {g: os.path.join(raiz, ARQ_AMOSTRA % g) for g in grupos}
    desf = caminhos_desfechos(raiz)
    faltam = [os.path.relpath(c, raiz) for c in list(arquivos.values()) + desf if not os.path.exists(c)]
    if faltam:
        raise FileNotFoundError('input files missing: %s (sample variants: code/06_amostra.py with its option; '
                                'outcome files: staged from the author\'s computer)' % ', '.join(faltam))
    pasta = A.pasta_partes(raiz, PARTES, CODIGO + [os.path.join(raiz, MARGEM)] + list(arquivos.values()) + desf)
    print('parts: %s' % os.path.relpath(pasta, raiz), flush=True)
    (cam_p, esp_p, _, am_p), _ = primaria()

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
    ordem = sorted(grupos, key=lambda g: g == next(e['amostra_arquivo'] for e in entradas
                                                  if (e['caminho'], e['especificacao']) == (cam_p, esp_p)))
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
        avisa_sem_linha(contas)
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
                r = estima(d, e, a, ys, erro)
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
    tab = monta(pasta, entradas, b_wre)
    destino = os.path.join(raiz, SAIDA)
    _grava(tab, destino)
    contas = pd.concat([pd.read_csv(parte_desfechos(pasta, g)) for g in ['arquivos'] + list(grupos)],
                       ignore_index=True)
    _grava(contas.reindex(columns=DESFECHOS_COLS), os.path.join(raiz, SAIDA_DESFECHOS))
    avisa_sem_linha(contas)
    prim = tab[tab['familia'] == 'primaria']
    with pd.option_context('display.width', 200, 'display.max_columns', 20):
        print('primary contrasts:\n    ' + prim[['contraste', 'coef', 'ep', 'p', 'p_holm', 'p_wre', 'f_sw', 'n',
                                                 'media_publico', 'perdidos']].to_string(index=False)
              .replace('\n', '\n    '))
    print('rows with a note: %d of %d' % (tab['nota'].notna().sum(), len(tab)))
    pico = A.pico_memoria_mb()
    if pico is not None:
        print('peak memory: %.0f MB' % pico)
    print('written: %s (%d rows), %s' % (destino, len(tab), os.path.join(raiz, SAIDA_DESFECHOS)), flush=True)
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', default=RAIZ)
    ap.add_argument('--b-wre', type=int, default=WRE.B_PADRAO, help='bootstrap samples of the WRE (PAP: 9999)')
    args = ap.parse_args(argv)
    if args.b_wre < 1:
        ap.error('--b-wre must be a positive integer')
    PE.devolve_memoria()
    principal(args.raiz, args.b_wre)
    return 0


if __name__ == '__main__':
    sys.exit(main())
