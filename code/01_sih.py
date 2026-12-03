"""Reduces the SIH/SUS reduced-AIH files (RD) to the admissions of four conditions, with the outcomes sealed.

Reads data/raw/datasus/sih/RD{UF}{AA}{MM}.dbc (code/00_download.py, group sih: processing months 01/2015 to
06/2026) through code/dbc.py (standard library, numpy, pandas; gcc once), one file at a time, and writes in
data/derived/sih/ (gzip CSV, every column text):

  partes/                 one part per RD file, written when the file is done (the resume points), in four files
                          named after it: base_RD{UF}{AA}{MM}.csv.gz (its open rows, columns of base_<ano>, before
                          any deduplication), desfechos_RD....csv.gz (its sealed rows, the same rows in the same
                          order), admissoes_RD....csv.gz (id_aih, competencia, cnes, mes_inter of all its IDENT 1
                          admissions, as numbers) and contagens_RD....csv.gz (campo, valor, n: the code
                          distributions of the report; no outcome). The desfechos parts never leave the author's
                          computer and no Phase 1 script reads them.
  base_<ano>.csv.gz       id_aih, competencia, cnes, munic_res, munic_mov, idade (years), sexo, diag_princ,
                          diag_sec (the valid ICD-10 codes of DIAGSEC1-9, joined by ';'), diag_sec_tipo (the
                          TPDISEC code of each of them, joined by ';' in the same positions; '' where unknown),
                          diag_secun (the valid ICD-10 code of DIAG_SECUN, or ''), car_int, dt_inter, condicao.
                          One row per AIH (IDENT 1) whose principal diagnosis is in one of the four conditions,
                          any age and admission type, processed in year <ano> (2015-2026; 2026 is January-June).
                          NO outcome column.
  desfechos_<ano>.csv.gz  id_aih, morte, cobranca, dias_perm, dt_saida, uti_dias, val_tot. SEALED: read only in
                          Phase 2, after the analysis plan is deposited. Same rows as base, one to one.
  volume_mes_<ano>.csv.gz cnes, mes, n: all IDENT 1 admissions of the year's files by hospital and month of
                          admission (deduplicated within the year). Counts.
  ids_<ano>.csv.gz        id_aih: the ids of base_<ano> (they remove a later AIH from the earlier years).
and, over all years:
  volume_hospital.csv.gz      cnes, ano, condicao, n: admissions (IDENT 1) of age 18 or more and urgent admission
                              (CAR_INT not in CAR_INT_ELETIVO), by hospital, year of admission and condition, from
                              the base files read in blocks. Counts.
  volume_hospital_mes.csv.gz  cnes, mes, n: the sum of the volume_mes_<ano> files. Counts.

Steps of a call (executa), each skipped when its output exists:
  1. Parts: the RD files not yet reduced, the latest year first (the order of assembly), while the next would end
     within --segundos (judged from the longest part so far, as code/09_recursos.py). A part's files go to temporary
     names and are renamed when all four are written, its base file last: a part counts as done only when its base
     file exists, so a cut call leaves no partial part.
  2. Years: year <ano> is assembled (base, desfechos, volume_mes and ids, base renamed last) when every part of the
     year exists and every later year is assembled (the latest first: an AIH found in a later year is removed from
     the earlier one). A file that code/00_download.py reported missing on the server (DATA_MISSING.txt: not
     published) is listed by the run and left out of its year only with --aceitar-nao-publicados; any other missing
     RD file holds its year, and every earlier one, until it is downloaded. A year starts only if its estimated time
     (from the size of its parts) fits in the time left, unless it is the first step of the call.
  3. Volumes: once every year is assembled, when the volume files are missing or older than a base file, or with
     --so-volume (which does only this step, for instance after a change of CAR_INT_ELETIVO).

Sealing. The outcome columns are carried inside the reduction only as data: no function here summarizes, counts or
prints them (tests/test_sih.py checks that no print/count line names one). The printed report has, per year,
admissions by condition, rows dropped, duplicates removed within and across years and the distributions of IDENT
(every record), of COD_IDADE, CAR_INT and SEXO (the four-condition rows of the parts, before deduplication), of the
secondary-diagnosis types TPDISEC (valid DIAGSEC1-9 codes) with their fill rate, and the most frequent DIAGSEC1-9 and
DIAG_SECUN values as read (identifiers and codes, not outcomes), so that the code tables below can be checked.

Rules (details and sources in pap/implementation_notes.md, entries of 30/11/2026):
  * Only IDENT 1 (normal AIH) is kept; IDENT 3, 4 and 5 (continuation, civil registry, long stay) are dropped. An
    IDENT 1 row whose N_AIH is blank or not all digits is dropped and counted (sem_id).
  * An AIH (N_AIH) that appears in more than one processing competence is kept once, from the latest competence,
    within the year (mantidos, on int64 ids) and then across years (contidos: the int64 ids of the later years).
  * Age in years from IDADE and COD_IDADE (idade_anos).
  * Secondary diagnoses: the codes of DIAGSEC1-9, stripped and upper-cased, that are valid ICD-10 codes (a letter and
    two digits first: CID_VALIDO; placeholders such as 0000 are dropped and counted), each with its type (TPDISEC1-9;
    a file without TPDISEC fields gives type ''), kept once per (code, type) pair, in that order
    (_junta_secundarios). DIAG_SECUN, the single field of the files before 2015 (zeroed from 2015), has no type
    and is kept apart (diag_secun), so that the fill rate of TPDISEC is over DIAGSEC1-9 only. The type describes how
    the admission was coded, not an outcome; its codes are kept as read and given a meaning in code/06_amostra.py
    (TPDISEC_PREEXISTENTE below).

Time and memory (the author's computer: 3 GB of memory, Python 3.10, pandas 2.3; measurements in the notes): a part
is one RD file (a month of a state, up to about 250,000 records for Sao Paulo); the records are memory-mapped and
only the needed fields are decoded (code/dbc.py). A year is assembled part by part: ids and competences as int64 and
int32 arrays, rows streamed from the parts to the year's files; the volumes stream the base files in blocks.

Usage (repository root): python code/01_sih.py [--segundos 90] [--ufs GO DF ...] [--anos 2015 2016 ...]
  [--aceitar-nao-publicados] [--so-volume] [--raiz DIR]
  --ufs and --anos choose the RD files reduced in this call; years and volumes always cover the whole period.
  Exit status: 0 when every part, year and volume file is written; 2 when work is left (time): run again. A missing
  RD file stops the run (FileNotFoundError, listing it) once nothing else can be done; so does a file reported
  missing on the server, until it is accepted with --aceitar-nao-publicados.
"""
import argparse
import contextlib
import glob
import gzip
import importlib
import io
import os
import re
import sys
import tempfile
import time

import numpy as np
import pandas as pd

import dbc

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
RAIZ = os.path.normpath(os.path.join(AQUI, '..'))
dl = importlib.import_module('00_download')

ANOS = list(range(2015, 2026))                                   # admission years of the analysis
ANOS_ARQUIVOS = sorted({a for a, _ in dl.MESES_RD})              # processing years of the RD files (2015-2026)
PASTA = os.path.join('data', 'derived', 'sih')

# ---- code tables (sources and confirmation status: pap/implementation_notes.md) -------------------------------
# Principal diagnosis, ICD-10 three-character blocks (design, section "Population"; Machado et al. 2016).
CONDICOES = {'iam': ['I21', 'I22'], 'avc': ['I60', 'I61', 'I62', 'I63', 'I64'], 'ic': ['I50'],
             'pneumonia': ['J12', 'J13', 'J14', 'J15', 'J16', 'J17', 'J18']}
CODIGO3 = {c3: nome for nome, c3s in CONDICOES.items() for c3 in c3s}

# IDENT (type of AIH): 1 normal; 3 continuation; 4 civil registry; 5 long stay. Only 1 is an admission.
# Source: Manual Tecnico do SIH (MS, 2007), item 7.4.4, field 010 (p. 28); Cerqueira et al. (Ipea, 2019), quadro A.15
# (p. 113). CONFIRMED in both documents.
IDENT_NORMAL = '1'

# COD_IDADE (unit of IDADE): 0 ignored; 2 days; 3 months; 4 years; 5 more than 100 years.
# Source: Cerqueira et al. (Ipea, 2019), quadros A.12-A.15, field COD_IDADE (p. 115 for 2015-2018). Divisor to years
# per unit. Code 1 (hours) is not in that table: not used (age NaN). CONFIRMED in the official conversion table
# CNV/IDADEDET.CNV of TAB_SIH.zip (ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Auxiliar/, read 03/12/2026): 2xx days, 3xx months, 4xx years, 500-530 = 100-130 years
# (so years = 100 + IDADE for code 5). The run prints the COD_IDADE codes.
UNIDADE_IDADE = {2: 365.25, 3: 12.0, 4: 1.0}
COD_IDADE_CENTENAS = 5
SOMA_CENTENAS = 100

# CAR_INT (admission type): elective admissions are code 01; urgent = any other code (ruling of 30/11/2026). Codes in
# the two tables (RD dictionary 2015-2018, Ipea quadro A.15, p. 114; SISAIH01 table, Manual 2007 pp. 26-27, Ipea quadro
# C.10, p. 147) that are elective: 1 / 01. Day-hospital elective 11 (C.10) is not in the rule, so it counts as urgent
# here, as do blank and ignored codes. CONFIRMED in CNV/CARATEND.CNV of TAB_SIH.zip (ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Auxiliar/, read 03/12/2026):
# 01 eletivo, 02 urgencia, 03-06 accidents and injuries. The run prints the CAR_INT distribution.
CAR_INT_ELETIVO = ('01',)

# TPDISEC1-9 (type of the secondary diagnosis in DIAGSEC1-9): 1 pre-existing (present on admission); 2 acquired
# during the stay. CONFIRMED in CNV/TP_DIAGSEC.CNV of TAB_SIH.zip (ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Auxiliar/, read 03/12/2026): 1 preexistente,
# 2 adquirido. Any other value (0, 9, blank) is unknown. The base keeps the codes as read; the run prints their
# distribution and fill rate.
TPDISEC_PREEXISTENTE = ('1',)
TPDISEC_ADQUIRIDO = ('2',)

# A secondary diagnosis is kept when its code (stripped, upper case) starts with a letter and two digits (ICD-10).
CID_VALIDO = re.compile(r'[A-Z]\d{2}')

# ---- columns ----------------------------------------------------------------------------------------------------
BASE_COLS = ['id_aih', 'competencia', 'cnes', 'munic_res', 'munic_mov', 'idade', 'sexo', 'diag_princ', 'diag_sec',
             'diag_sec_tipo', 'diag_secun', 'car_int', 'dt_inter', 'condicao']
DESFECHO_COLS = ['morte', 'cobranca', 'dias_perm', 'dt_saida', 'uti_dias', 'val_tot']
ADMISSAO_COLS = ['id_aih', 'competencia', 'cnes', 'mes_inter']
ADMISSAO_TIPOS = {'id_aih': 'int64', 'competencia': 'int32', 'cnes': 'int32', 'mes_inter': 'int32'}
CONTAGEM_COLS = ['campo', 'valor', 'n']
VOLUME_COLS = ['cnes', 'idade', 'car_int', 'dt_inter', 'condicao']
# RD field (Task 2 layout, 113 fields 2015-2023 plus FONTE_ORC) -> our name.
CAMPOS_BASE = {'N_AIH': 'id_aih', 'IDENT': 'ident', 'CNES': 'cnes', 'MUNIC_RES': 'munic_res',
               'MUNIC_MOV': 'munic_mov', 'IDADE': 'idade_raw', 'COD_IDADE': 'cod_idade', 'SEXO': 'sexo',
               'DIAG_PRINC': 'diag_princ', 'CAR_INT': 'car_int', 'DT_INTER': 'dt_inter'}
CAMPOS_DESFECHO = {'MORTE': 'morte', 'COBRANCA': 'cobranca', 'DIAS_PERM': 'dias_perm', 'DT_SAIDA': 'dt_saida',
                   'UTI_MES_TO': 'uti_dias', 'VAL_TOT': 'val_tot'}
OBRIGATORIOS = list(CAMPOS_BASE) + list(CAMPOS_DESFECHO)
DIAGSEC = ['DIAGSEC%d' % i for i in range(1, 10)]                            # from 2015
TIPOS_SECUNDARIOS = {'DIAGSEC%d' % i: 'TPDISEC%d' % i for i in range(1, 10)}
SECUN = 'DIAG_SECUN'                                                          # the field before 2015; no type
SECUNDARIOS = DIAGSEC + [SECUN]
NIVEL_GZIP = 6                   # gzip level of the parts and the year files (faster than pandas' default 9)
# Estimated time of a step per MB of its input files (twice the times measured in the cloud on national-size synthetic
# files, Python 3.10: 0.33 s per MB of a year's parts, 0.11 s per MB of base files for the volumes; notes).
SEGUNDOS_POR_MB_ANO = 0.7
SEGUNDOS_POR_MB_VOLUME = 0.25
MAIS_FREQUENTES = 10


# ---- pure functions ---------------------------------------------------------------------------------------------
def condicao(cid):
    """'iam', 'avc', 'ic' or 'pneumonia' for the principal diagnosis `cid` (any length >= 3), else None."""
    if cid is None or (isinstance(cid, float) and np.isnan(cid)):
        return None
    return CODIGO3.get(str(cid).strip().upper().replace('.', '')[:3])


def _idade_vec(idade, cod):
    idade = np.asarray(idade, dtype='float64')
    cod = np.asarray(cod, dtype='float64')
    anos = np.full(idade.shape, np.nan)
    for c, div in UNIDADE_IDADE.items():
        m = cod == c
        anos[m] = idade[m] / div
    m = cod == COD_IDADE_CENTENAS
    anos[m] = SOMA_CENTENAS + idade[m]
    return anos


def idade_anos(idade, cod_idade):
    """Age in years from IDADE and COD_IDADE (NaN when the unit is ignored or unknown)."""
    return float(_idade_vec([idade], [cod_idade])[0])


def deduplica(df):
    """One row per id_aih, from the latest competencia (ties: the last row). Returns (frame, rows removed)."""
    ordenado = df.sort_values('competencia', kind='stable')
    out = ordenado.drop_duplicates('id_aih', keep='last').reset_index(drop=True)
    return out, len(df) - len(out)


def mantidos(ids, competencias):
    """Boolean mask of the rows kept by the deduplication of `deduplica`, on arrays: for each id (int64) the row of
    the latest competence, and among rows of the same id and competence the last one. Only the rows of repeated ids
    are sorted (a few in a thousand), which keeps the memory of a national year low."""
    ids = np.asarray(ids, dtype='int64')
    competencias = np.asarray(competencias)
    fica = np.ones(len(ids), dtype=bool)
    if len(ids) < 2:
        return fica
    s = np.sort(ids)
    repetidos = np.unique(s[1:][s[1:] == s[:-1]])
    del s
    if not len(repetidos):
        return fica
    linhas = np.flatnonzero(contidos(ids, repetidos))
    ordem = linhas[np.lexsort((competencias[linhas], ids[linhas]))]   # id, competence, position (stable)
    s = ids[ordem]
    fica[linhas] = False
    fica[ordem[np.append(s[1:] != s[:-1], True)]] = True
    return fica


def separa(completo):
    """Splits the reduced frame into the open base and the sealed outcomes (same id_aih, one to one)."""
    return completo[BASE_COLS].reset_index(drop=True), completo[['id_aih'] + DESFECHO_COLS].reset_index(drop=True)


def _codigos(s):
    """Codes stripped and upper-cased; '' where missing."""
    return pd.Series(s, dtype=object).fillna('').astype(str).str.strip().str.upper().to_numpy(dtype=object)


def cid_valido(codigos):
    """Boolean array: the code (stripped, upper case) starts with a letter and two digits (CID_VALIDO)."""
    return np.array([bool(CID_VALIDO.match(c)) for c in _codigos(codigos)], dtype=bool)


def _junta_secundarios(sub):
    """(diag_sec, diag_sec_tipo, invalid codes dropped) of each row: the valid ICD-10 codes of DIAGSEC1-9 (stripped,
    upper case; cid_valido), in that order, and their types (TPDISEC1-9; '' when the file lacks the field), both
    joined by ';' in the same positions; a (code, type) pair that repeats is kept once, at its first position. The
    third element counts the non-blank codes that were not valid."""
    cols = [c for c in DIAGSEC if c in sub.columns]
    if not cols:
        return [''] * len(sub), [''] * len(sub), 0
    vazio = np.full(len(sub), '', dtype=object)
    cods = np.column_stack([_codigos(sub[c]) for c in cols])
    tipos = np.column_stack([_codigos(sub[TIPOS_SECUNDARIOS[c]]) if TIPOS_SECUNDARIOS[c] in sub.columns else vazio
                             for c in cols])
    validos = {u: bool(CID_VALIDO.match(u)) for u in np.unique(cods.astype(str))}
    diag, tipo, invalidos = [], [], 0
    for cs, ts in zip(cods, tipos):
        pares = dict.fromkeys((c, t) for c, t in zip(cs, ts) if validos[c])
        invalidos += sum(1 for c in cs if c and not validos[c])
        diag.append(';'.join(c for c, _ in pares))
        tipo.append(';'.join(t for _, t in pares))
    return diag, tipo, invalidos


def _conta(s, sem_branco=False):
    """{value: count} of a column of codes as read (stripped); blanks left out with `sem_branco`."""
    s = pd.Series(s, dtype=object).fillna('').astype(str).str.strip()
    return (s[s != ''] if sem_branco else s).value_counts().to_dict()


def reduz_competencia(raw, competencia):
    """Reduces one RD file (frame of stripped strings, RD field names) to
    {'completo': admissions of the four conditions, base + outcome columns (to be split by `separa`),
     'admissoes': id_aih, competencia, cnes, mes_inter of ALL IDENT 1 admissions (for the monthly volume),
     'n_sem_id': IDENT 1 rows without a valid AIH number (blank or not all digits; dropped),
     'contagens': {campo: {value: count}} of the codes of the report (IDENT of every record; COD_IDADE, CAR_INT,
                  SEXO, TPDISEC of the kept secondary codes, DIAGSEC1-9 and DIAG_SECUN as read, of the
                  four-condition rows) and '_total': linhas, sem_id, base, secundarios_invalidos, secun_validos}."""
    faltam = [c for c in OBRIGATORIOS if c not in raw.columns]
    if faltam:
        raise KeyError('RD fields missing: %s' % faltam)
    r = raw[raw['IDENT'] == IDENT_NORMAL]
    sem_id = ~r['N_AIH'].astype(str).str.fullmatch(r'\d+').to_numpy(dtype=bool)
    r = r[~sem_id]
    adm = pd.DataFrame({'id_aih': r['N_AIH'].to_numpy(), 'competencia': competencia, 'cnes': r['CNES'].to_numpy(),
                        'mes_inter': r['DT_INTER'].str[:6].to_numpy()})
    cond = r['DIAG_PRINC'].str[:3].str.upper().map(CODIGO3)
    sub = r[cond.notna().to_numpy()]
    out = pd.DataFrame({'id_aih': sub['N_AIH'].to_numpy(), 'competencia': competencia})
    for rd, nome in CAMPOS_BASE.items():
        if nome not in ('id_aih', 'ident', 'idade_raw', 'cod_idade'):
            out[nome] = sub[rd].to_numpy()
    out['idade'] = _idade_vec(pd.to_numeric(sub['IDADE'], errors='coerce'),
                              pd.to_numeric(sub['COD_IDADE'], errors='coerce'))
    out['diag_sec'], out['diag_sec_tipo'], invalidos = _junta_secundarios(sub)
    if SECUN in sub.columns:
        secun = _codigos(sub[SECUN])
        out['diag_secun'] = np.where(cid_valido(secun), secun, '')
    else:
        out['diag_secun'] = ''
    out['condicao'] = cond[cond.notna()].to_numpy()
    for rd, nome in CAMPOS_DESFECHO.items():
        out[nome] = sub[rd].to_numpy()
    contagens = {'IDENT': _conta(raw['IDENT']), 'COD_IDADE': _conta(sub['COD_IDADE']),
                 'CAR_INT': _conta(sub['CAR_INT']), 'SEXO': _conta(sub['SEXO']),
                 'TPDISEC': conta_tipos_secundarios(out),
                 'DIAGSEC': _conta(np.concatenate([sub[c].to_numpy(dtype=object) for c in DIAGSEC if c in sub.columns]
                                                  or [np.empty(0, dtype=object)]), sem_branco=True),
                 'DIAG_SECUN': _conta(sub[SECUN]) if SECUN in sub.columns else {},
                 '_total': {'linhas': len(raw), 'sem_id': int(sem_id.sum()), 'base': len(out),
                            'secundarios_invalidos': int(invalidos),
                            'secun_validos': int((out['diag_secun'] != '').sum())}}
    return {'completo': out[BASE_COLS + DESFECHO_COLS], 'admissoes': adm.reset_index(drop=True),
            'n_sem_id': int(sem_id.sum()), 'contagens': contagens}


def conta_tipos_secundarios(base):
    """Number of secondary diagnoses (diag_sec: DIAGSEC1-9) by their TPDISEC code as read ('' unknown): codes only."""
    if not len(base):
        return {}
    d = pd.DataFrame({'c': base['diag_sec'].str.split(';'), 't': base['diag_sec_tipo'].str.split(';')})
    d = d.explode(['c', 't'])
    return d.loc[d['c'].notna() & (d['c'] != ''), 't'].value_counts().to_dict()


def taxa_tipo(tipos):
    """Fill rate of TPDISEC: the share of the secondary diagnoses counted in `tipos` ({code: count}, as
    conta_tipos_secundarios) whose type is pre-existing or acquired; NaN without diagnoses."""
    n = sum(tipos.values())
    validos = sum(v for t, v in tipos.items() if t in TPDISEC_PREEXISTENTE + TPDISEC_ADQUIRIDO)
    return validos / n if n else float('nan')


def volume_hospital(base, car_int_eletivo=CAR_INT_ELETIVO):
    """Counts of adult (18+) urgent admissions by cnes, year of admission and condition. `base` has the columns of
    base_<ano> (it may come from several years). Counts only."""
    idade = pd.to_numeric(base['idade'], errors='coerce')
    car = base['car_int'].astype(str).str.strip().str.zfill(2)
    ok = (idade >= 18) & ~car.isin(list(car_int_eletivo)) & base['condicao'].notna()
    b = base[ok.to_numpy()]
    ano = pd.to_numeric(b['dt_inter'].astype(str).str[:4], errors='coerce')
    g = pd.DataFrame({'cnes': b['cnes'].to_numpy(), 'ano': ano.to_numpy(), 'condicao': b['condicao'].to_numpy()})
    g = g[g['ano'].notna()]
    g['ano'] = g['ano'].astype(int)
    return g.groupby(['cnes', 'ano', 'condicao']).size().reset_index(name='n')


def volume_hospital_mes(adm):
    """Counts of all admissions (rows of `adm`, already unique per AIH) by cnes and month of admission."""
    return adm.groupby(['cnes', 'mes_inter']).size().reset_index(name='n').rename(columns={'mes_inter': 'mes'})


def _compacta(adm):
    """Numeric copy of the admissions frame (ADMISSAO_TIPOS); rows whose id, CNES or month of admission is not a
    number are dropped (their number is len(adm) - len(result), printed by the run)."""
    out = pd.DataFrame({'id_aih': pd.to_numeric(adm['id_aih'], errors='coerce'),
                        'competencia': adm['competencia'].astype('int32'),
                        'cnes': pd.to_numeric(adm['cnes'], errors='coerce'),
                        'mes_inter': pd.to_numeric(adm['mes_inter'], errors='coerce')})
    return out.dropna().astype(ADMISSAO_TIPOS)


# ---- files ------------------------------------------------------------------------------------------------------
def grava_csv(df, caminho):
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    tmp = caminho + '.tmp%d' % os.getpid()
    df.to_csv(tmp, index=False, compression={'method': 'gzip', 'mtime': 0})
    os.replace(tmp, caminho)


def le_derivado(caminho):
    """Reads a derived .csv.gz with every column as text (ids and codes keep their leading zeros)."""
    return pd.read_csv(caminho, dtype=str, keep_default_na=False)


def _tmp(caminho):
    return caminho + '.tmp%d' % os.getpid()


@contextlib.contextmanager
def _escritor(caminho, colunas):
    """Writes a gzip CSV (columns `colunas`, header first) to _tmp(caminho), block by block: yields a function that
    appends a frame. The caller renames the file."""
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    with open(_tmp(caminho), 'wb') as bruto, \
            gzip.GzipFile(fileobj=bruto, mode='wb', mtime=0, compresslevel=NIVEL_GZIP) as gz, \
            io.TextIOWrapper(gz, encoding='utf-8', newline='') as txt:
        pd.DataFrame(columns=colunas).to_csv(txt, index=False, lineterminator='\n')
        yield lambda df: df[colunas].to_csv(txt, header=False, index=False, lineterminator='\n')


def _limpa_temporarios(pasta):
    """Removes the temporary files a cut call left behind (best effort)."""
    for p in glob.glob(os.path.join(pasta, '*.tmp*')) + glob.glob(os.path.join(pasta, 'partes', '*.tmp*')):
        try:
            os.remove(p)
        except OSError:
            pass


def esperados():
    """{processing year: [(uf, month, file name RD{UF}{AA}{MM}, path relative to the root)]} of the download list
    (code/00_download.py, group sih), years in order, files in the list's order (state, then month)."""
    out = {}
    for _, rel in dl.arquivos('sih'):
        m = re.search(r'RD([A-Z]{2})(\d{2})(\d{2})\.dbc$', rel)
        out.setdefault(2000 + int(m.group(2)), []).append((m.group(1), int(m.group(3)), 'RD' + ''.join(m.groups()),
                                                            rel))
    return dict(sorted(out.items()))


def parte(pasta, tipo, nome):
    """Path of a part file: tipo base, desfechos, admissoes or contagens; nome RD{UF}{AA}{MM}."""
    return os.path.join(pasta, 'partes', '%s_%s.csv.gz' % (tipo, nome))


def feita(pasta, nome):
    """A part is done when its base file exists (it is renamed last)."""
    return os.path.exists(parte(pasta, 'base', nome))


def _contagens_frame(contagens):
    linhas = [(campo, str(v), int(n)) for campo, d in contagens.items() for v, n in d.items()]
    return pd.DataFrame(linhas, columns=CONTAGEM_COLS)


def processa_parte(caminho, nome, blast, tmpdir):
    """One RD file reduced: {'base', 'desfechos', 'admissoes' (compact), 'contagens' (frame)} and the report dict
    (the '_total' counts plus compacta, the admissions dropped by _compacta, and admissoes, the rows kept)."""
    competencia = (2000 + int(nome[4:6])) * 100 + int(nome[6:8])
    dbf = os.path.join(tmpdir, nome + '.dbf')
    dbc.dbc_para_dbf(caminho, dbf, blast)
    try:
        presentes = dbc.nomes_dbf(dbf)
        faltam = [c for c in OBRIGATORIOS if c not in presentes]
        if faltam:
            raise KeyError('%s: RD fields missing: %s' % (os.path.basename(caminho), faltam))
        cols = OBRIGATORIOS + [c for c in SECUNDARIOS + list(TIPOS_SECUNDARIOS.values()) if c in presentes]
        raw = dbc.le_dbf(dbf, cols)
    finally:
        if os.path.exists(dbf):
            os.remove(dbf)
    r = reduz_competencia(raw, competencia)
    del raw
    adm = _compacta(r['admissoes'])
    rel = dict(r['contagens']['_total'], compacta=len(r['admissoes']) - len(adm), admissoes=len(adm))
    r['contagens']['_total'] = rel
    base, desf = separa(r['completo'])
    return {'base': base, 'desfechos': desf, 'admissoes': adm, 'contagens': _contagens_frame(r['contagens'])}, rel


def grava_parte(pasta, nome, partes):
    """Writes the four files of a part to temporary names, then renames them, the base file last (feita)."""
    tmps = []
    for tipo in ('desfechos', 'admissoes', 'contagens', 'base'):
        destino = parte(pasta, tipo, nome)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        partes[tipo].to_csv(_tmp(destino), index=False,
                            compression={'method': 'gzip', 'mtime': 0, 'compresslevel': NIVEL_GZIP})
        tmps.append((_tmp(destino), destino))
    for tmp, destino in tmps:
        os.replace(tmp, destino)


def _le_admissoes(pasta, nomes, tamanhos):
    """id_aih, competencia, cnes, mes_inter of the admissions parts `nomes`, whose row counts are `tamanhos`: each
    column allocated once and filled part by part (a national year has about 12 million admissions)."""
    total = int(sum(tamanhos))
    out = {c: np.empty(total, dtype=ADMISSAO_TIPOS[c]) for c in ADMISSAO_COLS}
    i = 0
    for n, k in zip(nomes, tamanhos):
        b = pd.read_csv(parte(pasta, 'admissoes', n), dtype=ADMISSAO_TIPOS)
        if len(b) != k:
            raise ValueError('part %s: %d admissions, its counts say %d' % (n, len(b), k))
        for c in ADMISSAO_COLS:
            out[c][i:i + k] = b[c].to_numpy()
        i += k
        del b
    return out


def contidos(ids, ordenados, bloco=1 << 20):
    """Boolean array: each of `ids` is in `ordenados` (sorted unique int64), as np.isin, by binary search in blocks of
    `bloco` ids (no copy of either array)."""
    ids = np.asarray(ids, dtype='int64')
    out = np.zeros(len(ids), dtype=bool)
    if not len(ordenados):
        return out
    for i in range(0, len(ids), bloco):
        x = ids[i:i + bloco]
        pos = np.searchsorted(ordenados, x)
        np.minimum(pos, len(ordenados) - 1, out=pos)
        out[i:i + bloco] = ordenados[pos] == x
    return out


def _ids_posteriores(pasta, ano, anos):
    """Sorted unique int64 ids of base files of the years of `anos` after `ano` (their ids_<ano> files)."""
    lidos = [pd.read_csv(os.path.join(pasta, 'ids_%d.csv.gz' % a), dtype={'id_aih': 'int64'})['id_aih'].to_numpy()
             for a in anos if a > ano]
    return np.unique(np.concatenate(lidos)) if lidos else np.empty(0, dtype='int64')


def monta_ano(pasta, ano, nomes, janela=()):
    """Assembles base_<ano>, desfechos_<ano>, volume_mes_<ano> and ids_<ano> from the parts `nomes` (in order):
    within the year one row per AIH (mantidos), then the AIHs whose id is in a later year of `janela` (the int64 ids of
    their ids_<ano> files, contidos) removed. The files go to temporary names and are renamed at the end, base last.
    Returns the report dict:
    duplicates removed within the year (base and admissions), removed for a later year, rows by condition and the
    summed counts of the parts (contagens)."""
    contagens = [pd.read_csv(parte(pasta, 'contagens', n), dtype={'campo': str, 'valor': str}, keep_default_na=False)
                 for n in nomes]
    n_adm = [int(c.loc[(c['campo'] == '_total') & (c['valor'] == 'admissoes'), 'n'].sum()) for c in contagens]
    cont = pd.concat(contagens or [pd.DataFrame(columns=CONTAGEM_COLS)]).groupby(['campo', 'valor'])['n'].sum()
    del contagens
    ids, comps, tamanhos = [], [], []
    for n in nomes:
        b = pd.read_csv(parte(pasta, 'base', n), usecols=['id_aih', 'competencia'],
                        dtype={'id_aih': 'int64', 'competencia': 'int32'})
        ids.append(b['id_aih'].to_numpy())
        comps.append(b['competencia'].to_numpy())
        tamanhos.append(len(b))
    ids = np.concatenate(ids) if ids else np.empty(0, dtype='int64')
    comps = np.concatenate(comps) if comps else np.empty(0, dtype='int32')
    fica = mantidos(ids, comps)
    dup_base = int(len(ids) - fica.sum())
    posteriores = _ids_posteriores(pasta, ano, janela)
    tarde = fica & contidos(ids, posteriores)
    del posteriores
    depois = int(tarde.sum())
    fica &= ~tarde
    destinos = {t: os.path.join(pasta, '%s_%d.csv.gz' % (t, ano)) for t in ('base', 'desfechos', 'volume_mes', 'ids')}
    por_condicao = {}
    with _escritor(destinos['base'], BASE_COLS) as escreve_base, \
            _escritor(destinos['desfechos'], ['id_aih'] + DESFECHO_COLS) as escreve_desf:
        i = 0
        for n, k in zip(nomes, tamanhos):
            m = fica[i:i + k]
            i += k
            b = le_derivado(parte(pasta, 'base', n))
            d = le_derivado(parte(pasta, 'desfechos', n))
            if len(b) != k or len(d) != k or not (b['id_aih'].to_numpy() == d['id_aih'].to_numpy()).all():
                raise ValueError('part %s: its base and sealed files do not have the same rows' % n)
            escreve_base(b[m])
            escreve_desf(d[m])
            for c, v in b.loc[m, 'condicao'].value_counts().items():
                por_condicao[c] = por_condicao.get(c, 0) + int(v)
            del b, d
    a = _le_admissoes(pasta, nomes, n_adm)
    fica_adm = mantidos(a['id_aih'], a['competencia'])
    chave = a['cnes'][fica_adm].astype('int64') * 1000000 + a['mes_inter'][fica_adm]
    dup_adm = int(len(fica_adm) - fica_adm.sum())
    del a, fica_adm
    u, n = np.unique(chave, return_counts=True)
    vm = pd.DataFrame({'cnes': pd.Series(u // 1000000).astype(str).str.zfill(7),
                       'mes': pd.Series(u % 1000000).astype(str), 'n': n})
    vm.to_csv(_tmp(destinos['volume_mes']), index=False, compression={'method': 'gzip', 'mtime': 0})
    pd.DataFrame({'id_aih': np.sort(ids[fica])}).to_csv(_tmp(destinos['ids']), index=False,
                                                        compression={'method': 'gzip', 'mtime': 0})
    for t in ('desfechos', 'volume_mes', 'ids', 'base'):
        os.replace(_tmp(destinos[t]), destinos[t])
    return {'ano': ano, 'partes': len(nomes), 'linhas_base': int(len(ids)), 'duplicadas_base': dup_base,
            'duplicadas_todas': dup_adm, 'em_ano_posterior': depois, 'por_condicao': por_condicao,
            'contagens': {c: cont.loc[c].to_dict() for c in cont.index.get_level_values(0).unique()}}


def refaz_volumes(pasta, anos, car_int_eletivo=CAR_INT_ELETIVO, bloco=500000):
    """volume_hospital.csv.gz from the base files of `anos`, read in blocks of `bloco` rows (only VOLUME_COLS), the
    counts of each block summed; volume_hospital_mes.csv.gz from the per-year monthly counts."""
    contas = []
    for a in anos:
        p = os.path.join(pasta, 'base_%d.csv.gz' % a)
        if os.path.exists(p):
            with pd.read_csv(p, usecols=VOLUME_COLS, dtype=str, keep_default_na=False, chunksize=bloco) as leitor:
                for b in leitor:
                    contas.append(volume_hospital(b, car_int_eletivo))
    if contas:
        v = pd.concat(contas, ignore_index=True).groupby(['cnes', 'ano', 'condicao'], as_index=False)['n'].sum()
        grava_csv(v, os.path.join(pasta, 'volume_hospital.csv.gz'))
    meses = [le_derivado(os.path.join(pasta, 'volume_mes_%d.csv.gz' % a)) for a in anos
             if os.path.exists(os.path.join(pasta, 'volume_mes_%d.csv.gz' % a))]
    if meses:
        m = pd.concat(meses, ignore_index=True)
        m['n'] = m['n'].astype(int)
        grava_csv(m.groupby(['cnes', 'mes'], as_index=False)['n'].sum(),
                  os.path.join(pasta, 'volume_hospital_mes.csv.gz'))


def volumes_em_dia(pasta, anos):
    """True when both volume files exist and are not older than any base or volume_mes file of `anos`."""
    vols = [os.path.join(pasta, f) for f in ('volume_hospital.csv.gz', 'volume_hospital_mes.csv.gz')]
    if not all(os.path.exists(v) for v in vols):
        return False
    fontes = [os.path.join(pasta, '%s_%d.csv.gz' % (t, a)) for a in anos for t in ('base', 'volume_mes')]
    return min(os.path.getmtime(v) for v in vols) >= max(os.path.getmtime(f) for f in fontes if os.path.exists(f))


# ---- report -------------------------------------------------------------------------------------------------------
def _mais(d, k=MAIS_FREQUENTES):
    return ', '.join("'%s' %d" % (v, n) for v, n in sorted(d.items(), key=lambda x: (-x[1], x[0]))[:k])


def imprime_ano(r, nao_publicados=()):
    c = r['contagens']
    t = c.get('_total', {})
    print('%d: %d parts%s; %d records, IDENT 1 without a valid AIH number %d, IDENT 1 admissions %d, admissions '
          'dropped (CNES or month of admission not a number) %d'
          % (r['ano'], r['partes'], ' (not published, left out: %s)' % ', '.join(nao_publicados) if nao_publicados
             else '', t.get('linhas', 0), t.get('sem_id', 0), t.get('admissoes', 0), t.get('compacta', 0)),
          flush=True)
    print('    duplicates removed: %d within the year (four conditions), %d (all admissions); %d found again in a '
          'later year; base rows %d' % (r['duplicadas_base'], r['duplicadas_todas'], r['em_ano_posterior'],
                                        r['linhas_base'] - r['duplicadas_base'] - r['em_ano_posterior']))
    print('    admissions by condition: %s' % dict(sorted(r['por_condicao'].items())))
    print('    IDENT codes (every record): %s' % dict(sorted(c.get('IDENT', {}).items())))
    print('    COD_IDADE codes (four-condition rows; UNIDADE_IDADE %s, code %d = 100 + IDADE): %s'
          % (UNIDADE_IDADE, COD_IDADE_CENTENAS, dict(sorted(c.get('COD_IDADE', {}).items()))))
    print('    CAR_INT codes (four-condition rows; elective CAR_INT_ELETIVO %s): %s'
          % (CAR_INT_ELETIVO, dict(sorted(c.get('CAR_INT', {}).items()))))
    print('    SEXO codes (four-condition rows; map in code/06_amostra.py): %s'
          % dict(sorted(c.get('SEXO', {}).items())))
    tipos = c.get('TPDISEC', {})
    print('    TPDISEC codes of the valid DIAGSEC1-9 diagnoses (map: %s pre-existing, %s acquired): %s; '
          'fill rate (type pre-existing or acquired) %.1f%%' % (TPDISEC_PREEXISTENTE, TPDISEC_ADQUIRIDO,
                                                                 dict(sorted(tipos.items())), 100 * taxa_tipo(tipos)))
    print('    DIAGSEC1-9 values as read, most frequent: %s; invalid codes dropped: %d'
          % (_mais(c.get('DIAGSEC', {})), t.get('secundarios_invalidos', 0)))
    print('    DIAG_SECUN values as read, most frequent: %s; valid codes kept in diag_secun: %d'
          % (_mais(c.get('DIAG_SECUN', {})), t.get('secun_validos', 0)))


# ---- run ----------------------------------------------------------------------------------------------------------
def executa(raiz=RAIZ, segundos=dl.SEGUNDOS, ufs=None, anos=None, aceitar=False, so_volume=False,
            relogio=time.monotonic):
    """One call (module docstring, steps 1-3). `ufs` and `anos` choose the RD files reduced (None: all). Returns a
    dict: feitas, ja_feitas, pendentes (parts left for time), nao_baixados (RD files missing, not reported by the
    downloader), nao_publicados (reported missing on the server); anos_montados (now), anos_prontos, anos_pendentes
    ((year, reason)); volumes ('escritos', 'em_dia', 'pendentes' or ''); tempo_esgotado (bool)."""
    inicio = relogio()
    pasta = os.path.join(raiz, PASTA)
    esp = esperados()
    janela = list(esp)
    ausentes = dl.ausentes_registrados(raiz)
    _limpa_temporarios(pasta)
    r = {'feitas': [], 'ja_feitas': [], 'pendentes': [], 'nao_baixados': [], 'nao_publicados': [],
         'anos_montados': [], 'anos_prontos': [], 'anos_pendentes': [], 'volumes': '', 'tempo_esgotado': False}

    def falta_tempo(estimativa):
        """A step starts if it is the first of the call or its estimate fits in the time left."""
        primeiro = not (r['feitas'] or r['anos_montados'])
        return not primeiro and relogio() - inicio + estimativa >= segundos

    # 1. parts
    if not so_volume:
        a_fazer = []
        for ano, lista in sorted(esp.items(), reverse=True):        # the latest year first, as the years are assembled
            for uf, mes, nome, rel in lista:
                if (ufs is not None and uf not in ufs) or (anos is not None and ano not in anos):
                    continue
                if feita(pasta, nome):
                    r['ja_feitas'].append(nome)
                elif not os.path.exists(os.path.join(raiz, rel)):
                    r['nao_publicados' if rel in ausentes else 'nao_baixados'].append(nome)
                else:
                    a_fazer.append((nome, os.path.join(raiz, rel)))
        if a_fazer:
            blast = dbc.compila_blast(os.path.join(raiz, 'build', 'blast'))
            maior = 0.0
            with tempfile.TemporaryDirectory(prefix='sih_') as tmp:
                for i, (nome, caminho) in enumerate(a_fazer):
                    if relogio() - inicio + maior >= segundos:
                        r['pendentes'] += [n for n, _ in a_fazer[i:]]
                        r['tempo_esgotado'] = True
                        break
                    t0 = relogio()
                    partes, rel = processa_parte(caminho, nome, blast, tmp)
                    grava_parte(pasta, nome, partes)
                    del partes
                    maior = max(maior, relogio() - t0)
                    r['feitas'].append(nome)
                    print('%s: %d records, %d IDENT 1 without a valid AIH number, %d admissions of the four '
                          'conditions, %d admissions dropped (CNES or month not a number) (%.1f s)'
                          % (nome, rel['linhas'], rel['sem_id'], rel['base'], rel['compacta'], relogio() - t0),
                          flush=True)

    # 2. years, the latest first
    if not so_volume:
        for ano in sorted(janela, reverse=True):
            if os.path.exists(os.path.join(pasta, 'base_%d.csv.gz' % ano)):
                r['anos_prontos'].append(ano)
                continue
            if any(not os.path.exists(os.path.join(pasta, 'base_%d.csv.gz' % b)) for b in janela if b > ano):
                r['anos_pendentes'] += [(a, 'a later year is not assembled') for a in sorted(janela, reverse=True)
                                        if a <= ano]
                break
            nomes, nao_pub, faltam = [], [], []
            for uf, mes, nome, rel in esp[ano]:
                if feita(pasta, nome):
                    nomes.append(nome)
                elif not os.path.exists(os.path.join(raiz, rel)) and rel in ausentes:
                    nao_pub.append(nome)
                else:
                    faltam.append(nome)
            if faltam or (nao_pub and not aceitar):
                motivo = ('%d parts not done (first: %s)' % (len(faltam), ', '.join(faltam[:5])) if faltam else
                          '%d files reported missing on the server (%s): use --aceitar-nao-publicados to assemble '
                          'the year without them' % (len(nao_pub), ', '.join(nao_pub)))
                r['anos_pendentes'] += [(ano, motivo)] + [(a, 'a later year is not assembled')
                                                          for a in sorted(janela, reverse=True) if a < ano]
                break
            tamanho = sum(os.path.getsize(parte(pasta, t, n)) for n in nomes
                          for t in ('base', 'desfechos', 'admissoes')) / 2 ** 20
            if falta_tempo(SEGUNDOS_POR_MB_ANO * tamanho):
                r['tempo_esgotado'] = True
                r['anos_pendentes'] += [(a, 'time') for a in sorted(janela, reverse=True) if a <= ano]
                break
            t0 = relogio()
            m = monta_ano(pasta, ano, nomes, janela)
            imprime_ano(m, nao_pub)
            print('    (%.0f s)' % (relogio() - t0), flush=True)
            r['anos_montados'].append(ano)

    # 3. volumes
    todos = all(os.path.exists(os.path.join(pasta, 'base_%d.csv.gz' % a)) for a in janela)
    if todos and (so_volume or not volumes_em_dia(pasta, janela)):
        tamanho = sum(os.path.getsize(os.path.join(pasta, 'base_%d.csv.gz' % a)) for a in janela) / 2 ** 20
        if falta_tempo(SEGUNDOS_POR_MB_VOLUME * tamanho):
            r['tempo_esgotado'] = True
            r['volumes'] = 'pendentes'
        else:
            t0 = relogio()
            refaz_volumes(pasta, janela)
            r['volumes'] = 'escritos'
            print('volume files written from the base files of %d-%d (%.0f s)' % (janela[0], janela[-1],
                                                                                 relogio() - t0), flush=True)
    elif todos:
        r['volumes'] = 'em_dia'
    elif so_volume:
        raise FileNotFoundError('--so-volume: base files missing for years %s'
                                % [a for a in janela if not os.path.exists(os.path.join(pasta, 'base_%d.csv.gz' % a))])
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', default=RAIZ)
    ap.add_argument('--segundos', type=float, default=dl.SEGUNDOS, help='time budget of the call (default 90 s)')
    ap.add_argument('--ufs', nargs='*', default=None, help='states whose RD files are reduced in this call')
    ap.add_argument('--anos', type=int, nargs='*', default=None, help='processing years reduced in this call')
    ap.add_argument('--aceitar-nao-publicados', action='store_true',
                    help='assemble a year without the RD files that 00_download reported missing on the server')
    ap.add_argument('--so-volume', action='store_true', help='only rebuild the volume files from the base files')
    a = ap.parse_args(argv)
    r = executa(a.raiz, a.segundos, a.ufs, a.anos, a.aceitar_nao_publicados, a.so_volume)
    print('parts: %d done now, %d already done, %d left (time), %d RD files missing (not downloaded), %d reported '
          'missing on the server' % (len(r['feitas']), len(r['ja_feitas']), len(r['pendentes']),
                                     len(r['nao_baixados']), len(r['nao_publicados'])))
    if not a.so_volume:
        print('years: assembled now %s, already %s' % (sorted(r['anos_montados']), sorted(r['anos_prontos'])))
        for ano, motivo in r['anos_pendentes']:
            print('    %d not assembled: %s' % (ano, motivo))
    print('volume files: %s' % (r['volumes'] or 'waiting for the years'))
    if r['tempo_esgotado']:
        print('%d parts left; years or volumes left: run again' % len(r['pendentes']))
        return 2
    if r['nao_baixados']:
        raise FileNotFoundError('%d RD files missing (first: %s): download them (code/00_download.py sih)'
                                % (len(r['nao_baixados']), r['nao_baixados'][:5]))
    bloqueados = [(a, m) for a, m in r['anos_pendentes'] if 'reported missing' in m]
    if bloqueados:
        raise FileNotFoundError('year %d: %s' % bloqueados[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
