"""Analysis sample: the admissions of the design's population, with the hospital type in the month of admission, the
instruments, the controls and the fixed-effect groups. No outcome is read: of the files of code/01_sih.py only the
open base files are opened, never the sealed files written beside them.

Reads (gzip CSV; codes as text):
  data/derived/sih/base_<ano>.csv.gz  file (processing) years 2015-2026, code/01_sih.py; read in blocks of BLOCO rows
                                      (2026, January-June, holds admissions of late 2025 billed in 2026)
  data/derived/hospitais_mes.csv.gz   cnes, competencia, tipo (code/02_hospitais.py)
  data/derived/distancias.csv.gz      distances and instruments by municipality, year and condition
                                      (code/04_distancias.py)
  data/derived/municipios.csv.gz      state, health region, population, urbanization, IDHM, capital
                                      (code/03_municipios.py)
and writes
  data/derived/amostra.csv.gz  one row per admission of the population, columns AMOSTRA_COLS: the patient controls,
                               munic_mov (the hospital's municipality, harmonized as munic_res, for the check of
                               admissions in the own municipality), diag4 (four-character principal diagnosis),
                               the type and its dummies, distances and instruments, municipal covariates, the
                               fixed-effect groups uf_ano and regiao_ano (residence state or health region x year),
                               covid (2020-2021), amostra_iv and motivo_fora_iv (three types), amostra_iv2 and
                               motivo_fora_iv2 (two types: OSS joins public). id_aih is the key of the sealed
                               outcomes; mes_inter (AAAAMM of admission) is kept for the month effects of path 1.
  results/07_exclusoes.csv     etapa, motivo, n_removidas, n_restantes: the first row counts the rows read; then the
                               rows dropped by each filter of the population (etapa populacao, tipo), in order; then,
                               for etapa iv, the rows that stay in the sample but leave the IV sample, n_restantes
                               counting the IV sample; then etapa iv2, the same for the two-type IV sample, counted
                               again from the population. Numbered with the first-stage results of the same task.

Sample variants of the checks (at most one option per run; with none, the main outputs above): --variante V (PAP
Check 9, OSS definitions so_contratos, sem_duvida, continuo: the types of 02_hospitais.tipo_variante, read from the
OSS columns of hospitais_mes, and distancias_<V>.csv.gz), --minimo N (Check 4, capable-hospital minimum other than
12: distancias_minimo<N>.csv.gz, main types) and --com-eletivas (Check 6: elective admissions kept, CAR_INT 01 not a
filter, so 07_exclusoes has no eletiva row; main types and distances, since capable hospitals are counted on urgent
admissions). Each writes data/derived/amostra_<rotulo>.csv.gz and results/07_exclusoes_<rotulo>.csv (rotulo: V,
minimo<N> or com_eletivas), with its parts in data/derived/amostra_partes_<rotulo>/, never the main files or parts
(notes, entry of 03/12/2026, sample variants of the checks).

Rules (pap/implementation_notes.md, entry of 30/11/2026, analysis sample):
  1. The residence code is harmonized first (harmoniza_munic): text, stripped, '355030.0' -> '355030', a 7-digit
     code -> its first six digits.
  2. Population (populacao), filters in this order, each counted (MOTIVOS_POPULACAO): condition from the first three
     characters of the principal diagnosis (I20 and anything outside the four conditions out); age >= 18 (missing
     age out, own reason); urgent admission, CAR_INT zero-padded to 2 and not in 01_sih.CAR_INT_ELETIVO; year of
     admission (DT_INTER) in 2015-2025 (a date that does not parse out, own reason); sex valid (SEXO).
  3. Hospital type in the month of admission (tipo_no_mes): CNES and the month of DT_INTER in hospitais_mes; when
     that month is missing, the same hospital's nearest month within JANELA_MESES months (the earlier month on a
     tie); otherwise the admission is dropped (sem_cadastro). Type 'indefinido' is dropped (tipo_indefinido). Both
     leave the whole population.
  4. IV sample (amostra_iv). The rows stay in the sample; motivo_fora_iv is the first reason, in the order of
     MOTIVOS_IV: invalid residence (04_distancias.motivo_residencia: vazio, formato_invalido, codigo_zero,
     fora_de_municipios); no distance row for the municipality, year and condition (sem_distancia); municipality
     without coordinates (municipio_sem_coord); an instrument or d_qualquer missing, i.e. no capable hospital of a
     type (sem_instrumento); log population, urbanization or IDHM missing (sem_covariavel). The two-type IV sample
     (amostra_iv2, motivo_fora_iv2) has the same reasons with its own instruments, z2_filantropico and
     z2_lucrativo (04_distancias: distances from the nearest public or OSS hospital), so it does not need z_oss.
  5. Controls: age band (faixa_idade), sex, three-character principal diagnosis (diag3), Charlson index of the
     secondary diagnoses, in two versions, each with its category 0, 1, 2, 3+ (charlson_pre, charlson_pre_cat:
     only the DIAGSEC1-9 diagnoses typed pre-existing, TPDISEC in 01_sih.TPDISEC_PREEXISTENTE, since nothing that
     arises after admission is a control; charlson_todos, charlson_todos_cat: all, DIAGSEC1-9 and DIAG_SECUN), both
     without the component of the admission's own condition (CHARLSON_CONDICAO); only valid ICD-10 codes count
     (01_sih.CID_VALIDO); d_qualquer, log population of the year of admission, urbanization and IDHM of the
     residence municipality (capital is stored, not a control). The run prints, by year of admission, the share of
     the DIAGSEC1-9 diagnoses by TPDISEC code and the fill rate (typed pre-existing or acquired), the input of
     user decision 3 (charlson_pre in the main specification if the fill rate is at least 80% in every year).

Parts (it runs in the cloud with nohup and a log): each base file is written, as it is done, to
data/derived/amostra_partes/<run>/amostra_<ano>.csv.gz (its rows, no header) with its counts beside it
(amostra_<ano>.json); a rerun skips the years whose part exists, and amostra.csv.gz is assembled from the parts
(gzip members joined after a header member) once every year is done. <run> is the start of the SHA-256 of the inputs
and of the code (impressao): a part made from other inputs or code is never reused; folders of other runs are
removed. If the IV sample (amostra_iv) or the two-type IV sample (amostra_iv2) is empty, the run prints the
exclusions and stops (RuntimeError) without writing amostra.csv.gz or 07_exclusoes.csv: the usual cause is an empty
OSS list (no capable OSS hospital, so no z_oss) or missing distances.

Usage (repository root): python code/06_amostra.py [--raiz DIR] [--anos 2015 2016 ...]
  [--variante V | --minimo N | --com-eletivas]
(--anos chooses the base files read, 2015-2026 by default; the admission years kept are always 2015-2025.)
"""
import argparse
import gzip
import hashlib
import importlib
import io
import json
import os
import shutil
import sys
from collections import Counter

import numpy as np
import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
RAIZ = os.path.normpath(os.path.join(AQUI, '..'))
sih = importlib.import_module('01_sih')
H = importlib.import_module('02_hospitais')
D = importlib.import_module('04_distancias')

ANOS = list(range(2015, 2026))
ANOS_COVID = (2020, 2021)
IDADE_MINIMA = 18
JANELA_MESES = 3
DESLOCAMENTOS = [0] + [s * k for k in range(1, JANELA_MESES + 1) for s in (-1, 1)]   # 0, -1, +1, -2, +2, ...
BLOCO = 400000
TIPOS = ('publico', 'filantropico', 'lucrativo', 'oss')
ENDOGENOS = TIPOS[1:]
ENDOGENOS2 = D.TIPOS2                 # the two-type design: OSS joins public (user decision 1)
INDEFINIDO = 'indefinido'

ARQ_HOSPITAIS = 'data/derived/hospitais_mes.csv.gz'
ARQ_DISTANCIAS = 'data/derived/distancias.csv.gz'
ARQ_MUNICIPIOS = 'data/derived/municipios.csv.gz'
SAIDA = 'data/derived/amostra.csv.gz'
SAIDA_EXCLUSOES = 'results/07_exclusoes.csv'
PARTES = 'data/derived/amostra_partes'
# the sample variants of the checks (rotulo): their outputs and parts never touch the main ones
SAIDA_VARIANTE = 'data/derived/amostra_%s.csv.gz'
SAIDA_EXCLUSOES_VARIANTE = 'results/07_exclusoes_%s.csv'
PARTES_VARIANTE = 'data/derived/amostra_partes_%s'
CODIGO = [os.path.join(AQUI, f) for f in ('06_amostra.py', '01_sih.py', '02_hospitais.py', '04_distancias.py')]

MOTIVOS_POPULACAO = ('condicao', 'idade_ausente', 'menor_de_18', 'eletiva', 'data_invalida', 'ano_fora_do_periodo',
                     'sexo_invalido')
MOTIVOS_TIPO = ('sem_cadastro', 'tipo_indefinido')
MOTIVOS_IV = D.MOTIVOS_RESIDENCIA + ('sem_distancia', 'municipio_sem_coord', 'sem_instrumento', 'sem_covariavel')

# SEXO (RD): 1 male; 2 and 3 female; 0-9 otherwise ignored. CONFIRMED in CNV/SEXO.CNV of TAB_SIH.zip
# (ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Auxiliar/, read 03/12/2026): Masculino 1; Feminino 2,3;
# Ignorado 0-9. Any other code is an invalid sex. The run prints the SEXO codes found.
SEXO = {'1': 'M', '2': 'F', '3': 'F'}

FAIXAS = (18, 30, 40, 50, 60, 70, 80, 90)
ROTULOS_FAIXA = ('18-29', '30-39', '40-49', '50-59', '60-69', '70-79', '80-89', '90+')
ROTULOS_CHARLSON = ('0', '1', '2', '3+')


def _faixa(letra, inicio, fim):
    """ICD-10 three-character codes from letra+inicio to letra+fim: ('C', 0, 2) -> C00, C01, C02."""
    return tuple('%s%02d' % (letra, i) for i in range(inicio, fim + 1))


# Charlson conditions: (weight, ICD-10 code prefixes without the dot). Codes: Quan et al. (2005), Medical Care
# 43(11):1130-1139, Table 1, as transcribed in the R package comorbidity (A. Gasparini), map charlson_icd10_quan,
# data-raw/make-mapping.R; weights: the original ones of Charlson et al. (1987), J Chronic Dis 40(5):373-383, as in
# the same package (data-raw/make-weights.R, 'charlson'); https://github.com/ellessenne/comorbidity, read 30/11/2026.
# The package's name of each condition is in the comment.
CHARLSON = {
    'infarto': (1, ('I21', 'I22', 'I252')),                                                                  # mi
    'insuficiencia_cardiaca': (1, ('I099', 'I110', 'I130', 'I132', 'I255', 'I420', 'I425', 'I426', 'I427', 'I428',
                                   'I429', 'I43', 'I50', 'P290')),                                           # chf
    'vascular_periferica': (1, ('I70', 'I71', 'I731', 'I738', 'I739', 'I771', 'I790', 'I792', 'K551', 'K558',
                                'K559', 'Z958', 'Z959')),                                                    # pvd
    'cerebrovascular': (1, ('G45', 'G46', 'H340') + _faixa('I', 60, 69)),                                    # cevd
    'demencia': (1, _faixa('F', 0, 3) + ('F051', 'G30', 'G311')),                                            # dementia
    'pulmonar_cronica': (1, ('I278', 'I279') + _faixa('J', 40, 47) + _faixa('J', 60, 67)
                         + ('J684', 'J701', 'J703')),                                                        # cpd
    'reumatica': (1, ('M05', 'M06', 'M315', 'M32', 'M33', 'M34', 'M351', 'M353', 'M360')),                   # rheumd
    'ulcera_peptica': (1, _faixa('K', 25, 28)),                                                              # pud
    'figado_leve': (1, ('B18', 'K700', 'K701', 'K702', 'K703', 'K709', 'K713', 'K714', 'K715', 'K717', 'K73',
                        'K74', 'K760', 'K762', 'K763', 'K764', 'K768', 'K769', 'Z944')),                     # mld
    'diabetes': (1, tuple('E1%d%d' % (t, q) for t in range(5) for q in (0, 1, 6, 8, 9))),                    # diab
    'diabetes_complicado': (2, tuple('E1%d%d' % (t, q) for t in range(5) for q in (2, 3, 4, 5, 7))),         # diabwc
    'hemiplegia': (2, ('G041', 'G114', 'G801', 'G802', 'G81', 'G82', 'G830', 'G831', 'G832', 'G833', 'G834',
                       'G839')),                                                                             # hp
    'renal': (2, ('I120', 'I131') + tuple('N03%d' % q for q in range(2, 8)) + tuple('N05%d' % q for q in range(2, 8))
              + ('N18', 'N19', 'N250', 'Z490', 'Z491', 'Z492', 'Z940', 'Z992')),                             # rend
    'cancer': (2, _faixa('C', 0, 26) + _faixa('C', 30, 34) + _faixa('C', 37, 41) + ('C43',) + _faixa('C', 45, 58)
               + _faixa('C', 60, 76) + _faixa('C', 81, 85) + ('C88',) + _faixa('C', 90, 97)),                # canc
    'figado_grave': (3, ('I850', 'I859', 'I864', 'I982', 'K704', 'K711', 'K721', 'K729', 'K765', 'K766',
                         'K767')),                                                                           # msld
    'metastase': (6, _faixa('C', 77, 80)),                                                                   # metacanc
    'aids': (6, ('B20', 'B21', 'B22', 'B24')),                                                               # aids
}
# Hierarchy (comorbidity, R/assign0.R): when the severer form is present the milder one counts zero.
HIERARQUIA = (('figado_leve', 'figado_grave'), ('diabetes', 'diabetes_complicado'), ('cancer', 'metastase'))
# The admission's own condition, recorded again as a secondary diagnosis, scores nothing: its component is dropped.
CHARLSON_CONDICAO = {'iam': 'infarto', 'ic': 'insuficiencia_cardiaca', 'avc': 'cerebrovascular'}
PESOS = np.array([p for p, _ in CHARLSON.values()])

DIST_COLS = (['d_' + t for t in TIPOS] + ['d_qualquer', 'd_publico_oss'] + ['z_' + t for t in ENDOGENOS]
             + ['z2_' + t for t in ENDOGENOS2])
COLS_BASE = ['id_aih', 'cnes', 'munic_res', 'munic_mov', 'idade', 'sexo', 'diag_princ', 'diag_sec', 'diag_sec_tipo',
             'diag_secun', 'car_int', 'dt_inter']
ANOS_ARQUIVOS = list(sih.ANOS_ARQUIVOS)          # base files read (processing years 2015-2026)
AMOSTRA_COLS = (['id_aih', 'cnes', 'munic_res', 'munic_mov', 'uf', 'regiao_saude', 'ano', 'mes_inter', 'condicao',
                 'diag3', 'diag4', 'idade', 'faixa_idade', 'sexo', 'charlson_pre', 'charlson_pre_cat', 'charlson_todos',
                 'charlson_todos_cat', 'tipo']
                + ['tipo_' + t for t in ENDOGENOS] + DIST_COLS
                + ['log_populacao', 'urbanizacao', 'idhm', 'capital', 'uf_ano', 'regiao_ano', 'covid', 'amostra_iv',
                   'motivo_fora_iv', 'amostra_iv2', 'motivo_fora_iv2'])
# types of the columns when the sample is read back (le_amostra): codes and labels as categories
TIPOS_COLUNAS = {**{c: 'category' for c in ('munic_res', 'munic_mov', 'uf', 'regiao_saude', 'condicao', 'diag3',
                                            'diag4', 'faixa_idade',
                                            'sexo', 'charlson_pre_cat', 'charlson_todos_cat', 'tipo', 'uf_ano',
                                            'regiao_ano', 'motivo_fora_iv', 'motivo_fora_iv2')},
                 **{c: 'float64' for c in DIST_COLS + ['idade', 'log_populacao', 'urbanizacao', 'idhm']},
                 **{'tipo_' + t: 'int8' for t in ENDOGENOS},
                 'id_aih': str, 'cnes': str, 'ano': 'int16', 'mes_inter': 'int32', 'charlson_pre': 'int8',
                 'charlson_todos': 'int8',
                 'capital': 'boolean', 'covid': bool, 'amostra_iv': bool, 'amostra_iv2': bool}

CHAVE_MES = 100000          # lookup key of hospitais_mes: cnes x CHAVE_MES + month count
CHAVE_DIST = 100000         # lookup key of distancias: munic x CHAVE_DIST + ano x 10 + condition index
IDX_CONDICAO = {c: i for i, c in enumerate(sih.CONDICOES)}


# ------------------------------------------------------------------ pure functions
def _texto(s):
    """Stripped text, missing as ''."""
    return pd.Series(s, dtype='string').fillna('').str.strip()


def harmoniza_munic(s):
    """Residence codes as 6-digit text where possible: stripped; a float-looking '355030.0' -> '355030'; a 7-digit
    IBGE code (with its check digit) -> its first six digits. Missing values become ''; anything else is kept as it
    is (04_distancias.motivo_residencia classifies it)."""
    s = _texto(s).str.replace(r'^(\d+)\.0*$', r'\1', regex=True)
    return s.where(~s.str.fullmatch(r'\d{7}'), s.str[:6])


def motivos_populacao(car_int_eletivo=sih.CAR_INT_ELETIVO):
    """MOTIVOS_POPULACAO, without 'eletiva' when no CAR_INT code is elective (car_int_eletivo empty: Check 6)."""
    return tuple(m for m in MOTIVOS_POPULACAO if m != 'eletiva' or len(car_int_eletivo))


def populacao(base, anos=ANOS, car_int_eletivo=sih.CAR_INT_ELETIVO):
    """Population filters (module docstring, rule 2), in the order of MOTIVOS_POPULACAO. `base` has the columns of
    base_<ano> as text. Returns the kept rows (id_aih, cnes, munic_res and munic_mov harmonized, condicao, diag3,
    diag4, idade, sexo M or F, ano and mes_inter of admission, diag_sec, diag_sec_tipo, diag_secun) and the rows
    dropped by each filter (dict, in that order). With car_int_eletivo empty (Check 6) no admission is elective and
    the filter is left out (motivos_populacao)."""
    munic = harmoniza_munic(base['munic_res'])
    diag = _texto(base['diag_princ']).str.upper().str.replace('.', '', regex=False)
    diag3 = diag.str[:3]
    condicao = diag3.map(sih.CODIGO3)
    idade = pd.to_numeric(base['idade'], errors='coerce')
    car = _texto(base['car_int']).str.zfill(2)
    data = pd.to_datetime(_texto(base['dt_inter']), format='%Y%m%d', errors='coerce')
    sexo = _texto(base['sexo']).map(SEXO)
    sai = {'condicao': condicao.isna(), 'idade_ausente': idade.isna(), 'menor_de_18': idade < IDADE_MINIMA,
           'eletiva': car.isin(list(car_int_eletivo)), 'data_invalida': data.isna(),
           'ano_fora_do_periodo': ~data.dt.year.isin(list(anos)), 'sexo_invalido': sexo.isna()}
    fica = np.ones(len(base), dtype=bool)
    conta = {}
    for motivo in motivos_populacao(car_int_eletivo):
        s = fica & np.asarray(sai[motivo], dtype=bool)
        conta[motivo] = int(s.sum())
        fica &= ~s
    ano = data.dt.year.to_numpy()[fica].astype('int16')
    out = pd.DataFrame({'id_aih': base['id_aih'].to_numpy(dtype=object)[fica],
                        'cnes': base['cnes'].to_numpy(dtype=object)[fica],
                        'munic_res': munic.to_numpy(dtype=object)[fica],
                        'munic_mov': harmoniza_munic(base['munic_mov']).to_numpy(dtype=object)[fica],
                        'condicao': condicao.to_numpy(dtype=object)[fica],
                        'diag3': diag3.to_numpy(dtype=object)[fica],
                        'diag4': diag.str[:4].to_numpy(dtype=object)[fica],
                        'idade': idade.to_numpy(dtype=float)[fica],
                        'sexo': sexo.to_numpy(dtype=object)[fica],
                        'ano': ano,
                        'mes_inter': ano.astype('int32') * 100 + data.dt.month.to_numpy()[fica].astype('int32'),
                        'diag_sec': base['diag_sec'].to_numpy(dtype=object)[fica],
                        'diag_sec_tipo': base['diag_sec_tipo'].to_numpy(dtype=object)[fica],
                        'diag_secun': base['diag_secun'].to_numpy(dtype=object)[fica]})
    return out, conta


def secundarios(diag_sec, tipos=None):
    """One row per secondary diagnosis, indexed by the position of its admission: codigo (stripped, upper case,
    without the dot) and tipo (the TPDISEC code as read, aligned with the code; '' when `tipos` is not given). Codes
    that are not valid ICD-10 codes (01_sih.CID_VALIDO: a letter and two digits first) are left out."""
    d = pd.DataFrame({'codigo': pd.Series(np.asarray(diag_sec, dtype=object)).fillna('').str.split(';')})
    if tipos is None:
        d = d.explode('codigo').assign(tipo='')
    else:
        d['tipo'] = pd.Series(np.asarray(tipos, dtype=object)).fillna('').str.split(';')
        d = d.explode(['codigo', 'tipo'])
    d['codigo'] = d['codigo'].str.strip().str.upper().str.replace('.', '', regex=False)
    d['tipo'] = d['tipo'].str.strip()
    d = d[d['codigo'].notna() & (d['codigo'] != '')]
    return d[d['codigo'].str.match(sih.CID_VALIDO.pattern).to_numpy(dtype=bool)]


def _indicadores(sec, n, condicao=None):
    """Charlson conditions (n x CHARLSON) of the diagnoses in `sec` (secundarios), matched by prefix, with the
    hierarchy applied and, where `condicao` (one per row) is given, the component of the row's own condition
    dropped."""
    unicos = pd.Index(sec['codigo'].unique(), dtype=object)
    pos = unicos.get_indexer(sec['codigo'])
    linhas = sec.index.to_numpy()
    M = np.zeros((n, len(CHARLSON)), dtype=bool)
    for j, (_, prefixos) in enumerate(CHARLSON.values()):
        tem = np.array([u.startswith(prefixos) for u in unicos], dtype=bool)
        M[linhas[tem[pos]], j] = True
    nomes = list(CHARLSON)
    for leve, grave in HIERARQUIA:
        M[:, nomes.index(leve)] &= ~M[:, nomes.index(grave)]
    if condicao is not None:
        condicao = np.asarray(condicao, dtype=object)
        for c, comp in CHARLSON_CONDICAO.items():
            M[condicao == c, nomes.index(comp)] = False
    return M


def comorbidades(diag_sec, tipos=None, condicao=None):
    """Charlson conditions (columns in the order of CHARLSON) among the ';'-joined secondary diagnoses of each row,
    each code stripped, upper-cased and without its dot, matched by prefix; the hierarchy applied (HIERARQUIA).
    With `tipos` (the TPDISEC codes aligned with the codes), only the diagnoses typed pre-existing count; with
    `condicao` (one per row), the component of the row's own condition is dropped (CHARLSON_CONDICAO)."""
    sec = secundarios(diag_sec, tipos)
    if tipos is not None:
        sec = sec[sec['tipo'].isin(sih.TPDISEC_PREEXISTENTE)]
    return pd.DataFrame(_indicadores(sec, len(diag_sec), condicao), columns=list(CHARLSON))


def charlson(diag_sec, tipos=None, condicao=None):
    """Charlson index (original weights) of each row's secondary diagnoses (see comorbidades)."""
    return comorbidades(diag_sec, tipos, condicao).to_numpy() @ PESOS


def categoria_charlson(pontos):
    """Charlson category: '0', '1', '2', '3+'."""
    return pd.Categorical.from_codes(np.minimum(np.asarray(pontos, dtype=int), 3), list(ROTULOS_CHARLSON))


def faixa_idade(idade):
    """Age band: 18-29, 30-39, ..., 80-89, 90+."""
    return pd.cut(np.asarray(idade, dtype=float), list(FAIXAS) + [np.inf], right=False, labels=list(ROTULOS_FAIXA))


def _mes(aaaamm):
    """Month count (year x 12 + month - 1) of AAAAMM integers."""
    aaaamm = np.asarray(aaaamm, dtype='int64')
    return aaaamm // 100 * 12 + aaaamm % 100 - 1


def _com_sentinela(valores, sentinela):
    """The values with one more element at the end, read by a failed lookup (position -1)."""
    return np.append(np.asarray(valores), [sentinela])


def tabelas(hospitais, distancias, municipios):
    """Lookup tables of monta, built once from the frames of the three derived files (codes as text). Each value
    array has a sentinel at the end (empty type, NaN distances and covariates), which a failed lookup reads."""
    estranhos = set(hospitais['tipo'].unique()) - set(TIPOS + (INDEFINIDO,))
    if estranhos:
        raise ValueError('hospitais_mes: unknown types %s' % sorted(estranhos))
    cnes = pd.to_numeric(hospitais['cnes'], errors='coerce')
    comp = pd.to_numeric(hospitais['competencia'], errors='coerce')
    ruins = int((cnes.isna() | comp.isna()).sum())
    if ruins:
        raise ValueError('hospitais_mes: %d rows whose cnes or competencia is not a number' % ruins)
    t = {'hosp': pd.Index(cnes.to_numpy(dtype='int64') * CHAVE_MES + _mes(comp.to_numpy(dtype='int64'))),
         'hosp_tipo': _com_sentinela(hospitais['tipo'].to_numpy(dtype=object), '')}

    dmun = pd.to_numeric(distancias['munic'], errors='coerce')
    dcond = distancias['condicao'].map(IDX_CONDICAO)
    ruins = int((dmun.isna() | dcond.isna()).sum())
    if ruins:
        raise ValueError('distancias: %d rows whose munic is not a number or whose condition is unknown' % ruins)
    t['dist'] = pd.Index(dmun.to_numpy(dtype='int64') * CHAVE_DIST
                         + distancias['ano'].to_numpy(dtype='int64') * 10 + dcond.to_numpy(dtype='int64'))
    for c in DIST_COLS:
        t[c] = _com_sentinela(distancias[c].to_numpy(dtype=float), np.nan)
    t['sem_coord'] = _com_sentinela(distancias['sem_coord_municipio'].astype(bool).to_numpy(), False)

    m = municipios
    t['municipios'] = m[['munic']]
    t['mun'] = pd.Index(m['munic'].to_numpy(dtype=object))
    vazio = lambda s: s.where(s.notna() & (s.astype(str).str.strip() != ''))   # noqa: E731
    t['uf'] = _com_sentinela(vazio(m['uf']).to_numpy(dtype=object), None)
    t['regiao'] = _com_sentinela(vazio(m['regiao_saude']).to_numpy(dtype=object), None)
    t['populacao'] = np.vstack([m[['populacao_%d' % a for a in ANOS]].to_numpy(dtype=float),
                                np.full(len(ANOS), np.nan)])
    for c in ('urbanizacao', 'idhm'):
        t[c] = _com_sentinela(pd.to_numeric(m[c], errors='coerce').to_numpy(dtype=float), np.nan)
    t['capital'] = _com_sentinela(m['capital'].to_numpy(dtype=object), None)
    for chave, nome in (('hosp', 'hospitais_mes (cnes, competencia)'), ('dist', 'distancias (munic, ano, condicao)'),
                        ('mun', 'municipios (munic)')):
        if not t[chave].is_unique:
            raise ValueError('%s is not unique' % nome)
    return t


def tipo_no_mes(cnes, mes_inter, tab):
    """Type of each admission's hospital in the month of admission (rule 3): the exact month, else the nearest
    month of the same CNES within JANELA_MESES (earlier first on a tie). Returns (types, '' where none was found;
    True where the type came from a neighboring month)."""
    c = pd.to_numeric(pd.Series(np.asarray(cnes, dtype=object)), errors='coerce').to_numpy(dtype=float)
    ok = ~np.isnan(c)
    chave = np.where(ok, c, 0).astype('int64') * CHAVE_MES + _mes(mes_inter)
    pos = np.full(len(c), -1)
    vizinho = np.zeros(len(c), dtype=bool)
    for d in DESLOCAMENTOS:
        falta = np.flatnonzero((pos < 0) & ok)
        if not len(falta):
            break
        p = tab['hosp'].get_indexer(chave[falta] + d)
        pos[falta] = p
        vizinho[falta[p >= 0]] = d != 0
    return tab['hosp_tipo'][pos], vizinho


def _junta(a, ano):
    """a + '_' + year, elementwise; missing where a is missing."""
    a = pd.Series(a, dtype='string')
    return (a + '_' + pd.Series(ano).astype(str)).astype(object).where(a.notna().to_numpy(), None)


def monta(base, tab, anos=ANOS, car_int_eletivo=sih.CAR_INT_ELETIVO):
    """One block of base rows (text columns of base_<ano>) -> (sample rows, columns AMOSTRA_COLS; counts: lidas,
    every reason of motivos_populacao(car_int_eletivo), MOTIVOS_TIPO and MOTIVOS_IV; mes_vizinho, the rows of the
    sample whose type came from a neighboring month; and ('tipo_secundario', year, TPDISEC code), the secondary
    diagnoses of the sample by year of admission and type)."""
    pop, conta = populacao(base, anos, car_int_eletivo)
    conta = {'lidas': len(base), **conta}
    tipo, vizinho = tipo_no_mes(pop['cnes'], pop['mes_inter'], tab)
    sai = {'sem_cadastro': tipo == '', 'tipo_indefinido': tipo == INDEFINIDO}
    for m in MOTIVOS_TIPO:
        conta[m] = int(sai[m].sum())
    fica = ~(sai['sem_cadastro'] | sai['tipo_indefinido'])
    conta['mes_vizinho'] = int(vizinho[fica].sum())
    pop = pop[fica].reset_index(drop=True)
    tipo = tipo[fica]
    ano = pop['ano'].to_numpy(dtype='int64')

    # residence: reason and position in municipios, once per distinct code
    cod = pd.Categorical(pop['munic_res'])
    cats = pd.Series(np.asarray(cod.categories, dtype=object), dtype=object)
    motivo_cat = np.asarray(D.motivo_residencia(cats, tab['municipios']), dtype=object)
    pos_cat = np.where(motivo_cat == '', tab['mun'].get_indexer(cats), -1)
    num_cat = pd.to_numeric(cats, errors='coerce').to_numpy(dtype=float)
    motivo = motivo_cat[cod.codes].copy()
    pos_m = pos_cat[cod.codes]

    chave = (np.where(pos_m >= 0, num_cat[cod.codes], 0).astype('int64') * CHAVE_DIST + ano * 10
             + pop['condicao'].map(IDX_CONDICAO).to_numpy(dtype='int64'))
    pos_d = np.where(pos_m >= 0, tab['dist'].get_indexer(chave), -1)
    dist = {c: tab[c][pos_d] for c in DIST_COLS}
    populacao_ano = tab['populacao'][pos_m, ano - ANOS[0]]
    cov = {'log_populacao': np.log(np.where(populacao_ano > 0, populacao_ano, np.nan)),
           'urbanizacao': tab['urbanizacao'][pos_m], 'idhm': tab['idhm'][pos_m]}
    motivo2 = motivo.copy()
    sem_cov = np.isnan(np.column_stack(list(cov.values()))).any(axis=1)
    for mot, endogenos, z in ((motivo, ENDOGENOS, 'z_'), (motivo2, ENDOGENOS2, 'z2_')):
        instrumentos = np.column_stack([dist[z + t] for t in endogenos] + [dist['d_qualquer']])
        for nome, cond in (('sem_distancia', pos_d < 0), ('municipio_sem_coord', tab['sem_coord'][pos_d]),
                           ('sem_instrumento', np.isnan(instrumentos).any(axis=1)), ('sem_covariavel', sem_cov)):
            mot[(mot == '') & cond] = nome
    for m in MOTIVOS_IV:
        conta[m] = int((motivo == m).sum())
        conta['iv2_' + m] = int((motivo2 == m).sum())

    uf, regiao = tab['uf'][pos_m], tab['regiao'][pos_m]
    sec = secundarios(pop['diag_sec'], pop['diag_sec_tipo'])                 # DIAGSEC1-9, with their types
    pre = sec['tipo'].isin(sih.TPDISEC_PREEXISTENTE).to_numpy()
    todos = pd.concat([sec, secundarios(pop['diag_secun'])])                  # and DIAG_SECUN (no type)
    pontos_todos = _indicadores(todos, len(pop), pop['condicao']) @ PESOS
    pontos_pre = _indicadores(sec[pre], len(pop), pop['condicao']) @ PESOS
    tipos_ano = pd.DataFrame({'ano': ano[sec.index.to_numpy()], 'tipo': sec['tipo'].to_numpy()}).value_counts()
    for (a, t), k in tipos_ano.items():
        conta[('tipo_secundario', int(a), t)] = int(k)
    out = pd.DataFrame({'id_aih': pop['id_aih'], 'cnes': pop['cnes'], 'munic_res': pop['munic_res'],
                        'munic_mov': pop['munic_mov'], 'uf': uf, 'regiao_saude': regiao, 'ano': pop['ano'],
                        'mes_inter': pop['mes_inter'], 'condicao': pop['condicao'], 'diag3': pop['diag3'],
                        'diag4': pop['diag4'], 'idade': pop['idade'],
                        'faixa_idade': faixa_idade(pop['idade']), 'sexo': pop['sexo'], 'charlson_pre': pontos_pre,
                        'charlson_pre_cat': categoria_charlson(pontos_pre), 'charlson_todos': pontos_todos,
                        'charlson_todos_cat': categoria_charlson(pontos_todos), 'tipo': tipo})
    for t in ENDOGENOS:
        out['tipo_' + t] = (tipo == t).astype('int8')
    for c in DIST_COLS:
        out[c] = dist[c]
    for c, v in cov.items():
        out[c] = v
    out['capital'] = tab['capital'][pos_m]
    out['uf_ano'] = _junta(uf, ano)
    out['regiao_ano'] = _junta(regiao, ano)
    out['covid'] = np.isin(ano, ANOS_COVID)
    out['amostra_iv'] = motivo == ''
    out['motivo_fora_iv'] = motivo
    out['amostra_iv2'] = motivo2 == ''
    out['motivo_fora_iv2'] = motivo2
    return out[AMOSTRA_COLS], conta


def tabela_exclusoes(conta, car_int_eletivo=sih.CAR_INT_ELETIVO):
    """Rows of 07_exclusoes.csv from the (summed) counts of monta: rows read, then each reason in order (no eletiva
    row when car_int_eletivo is empty, Check 6). For etapa iv the count continues from the population, so n_restantes
    is the IV sample; etapa iv2 starts again from the population and ends at the IV sample of the two-type design
    (amostra_iv2)."""
    linhas = [('leitura', 'linhas_lidas', 0, conta['lidas'])]
    resta = conta['lidas']
    for etapa, motivos in (('populacao', motivos_populacao(car_int_eletivo)), ('tipo', MOTIVOS_TIPO)):
        for m in motivos:
            resta -= conta[m]
            linhas.append((etapa, m, conta[m], resta))
    for etapa, prefixo in (('iv', ''), ('iv2', 'iv2_')):
        resta_iv = resta
        for m in MOTIVOS_IV:
            resta_iv -= conta[prefixo + m]
            linhas.append((etapa, m, conta[prefixo + m], resta_iv))
    return pd.DataFrame(linhas, columns=['etapa', 'motivo', 'n_removidas', 'n_restantes'])


def le_amostra(caminho, colunas=None):
    """Reads amostra.csv.gz (all columns, or `colunas`) with compact types: codes and labels as categories (missing
    stays missing), dummies and counts as small integers, flags as booleans."""
    colunas = list(colunas or AMOSTRA_COLS)
    return pd.read_csv(caminho, usecols=colunas, dtype={c: TIPOS_COLUNAS[c] for c in colunas})


def pico_memoria_mb():
    """Peak resident memory of this process in MB (None where the resource module does not exist, as on Windows)."""
    try:
        import resource
    except ImportError:
        return None
    pico = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return pico / 1024 ** 2 if sys.platform == 'darwin' else pico / 1024


# ------------------------------------------------------------------ files
def rotulo(variante='principal', minimo=None, com_eletivas=False):
    """The label of a sample variant of the checks: '' for the main sample (no option, or the main minimum
    04_distancias.MINIMO), the OSS variant (PAP Check 9: so_contratos, sem_duvida, continuo), minimo<N> (Check 4) or
    com_eletivas (Check 6). ValueError for an unknown variant, or for more than one option."""
    if variante not in H.VARIANTES:
        raise ValueError('unknown OSS variant %r: expected one of %s' % (variante, ', '.join(H.VARIANTES)))
    opcoes = ([variante] if variante != 'principal' else []) + \
        (['minimo%d' % minimo] if minimo is not None and minimo != D.MINIMO else []) + \
        (['com_eletivas'] if com_eletivas else [])
    if len(opcoes) > 1:
        raise ValueError('at most one of --variante, --minimo and --com-eletivas per run: %s' % ', '.join(opcoes))
    return opcoes[0] if opcoes else ''


def arquivos(rot):
    """(sample, exclusions, parts folder) of the run of label `rot` (rotulo), relative to the root."""
    if not rot:
        return SAIDA, SAIDA_EXCLUSOES, PARTES
    return SAIDA_VARIANTE % rot, SAIDA_EXCLUSOES_VARIANTE % rot, PARTES_VARIANTE % rot


def _le_tabelas(raiz, arq_distancias=ARQ_DISTANCIAS, variante='principal'):
    """The lookup tables (tabelas) from the derived files: hospital types of the OSS definition `variante`
    (02_hospitais.tipo_variante; the main one reads tipo only) and the distances of `arq_distancias`."""
    oss = [] if variante == 'principal' else ['nat_jur', 'oss_instrumento', 'oss_continuo', 'oss_duvida']
    hosp = pd.read_csv(os.path.join(raiz, ARQ_HOSPITAIS), usecols=['cnes', 'competencia', 'tipo'] + oss, dtype=str,
                       keep_default_na=False)
    if oss:
        tipo = H.tipo_variante(hosp, variante)
        mudou = (tipo != hosp['tipo']).to_numpy()
        print('OSS variant %s: %d hospital-months (%d hospitals) change type; by type before and after:'
              % (variante, mudou.sum(), hosp.loc[mudou, 'cnes'].nunique()))
        print(pd.DataFrame({'antes': hosp['tipo'].to_numpy()[mudou], 'depois': tipo.to_numpy()[mudou]})
              .value_counts().to_string(), flush=True)
        hosp = pd.DataFrame({'cnes': hosp['cnes'], 'competencia': hosp['competencia'], 'tipo': tipo})
    dist = pd.read_csv(os.path.join(raiz, arq_distancias),
                       usecols=['munic', 'ano', 'condicao', 'sem_coord_municipio'] + DIST_COLS,
                       dtype={'munic': str, 'condicao': str})
    mun = pd.read_csv(os.path.join(raiz, ARQ_MUNICIPIOS),
                      usecols=['munic', 'uf', 'regiao_saude', 'urbanizacao', 'idhm', 'capital']
                      + ['populacao_%d' % a for a in ANOS],
                      dtype={'munic': str, 'uf': str, 'regiao_saude': str}, keep_default_na=False, na_values=[''])
    return tabelas(hosp, dist, mun)


# ------------------------------------------------------------------ parts
def impressao(caminhos):
    """The first 16 hex digits of the SHA-256 of the files `caminhos` (names and contents, in order): the identity of
    a run's inputs and code, which names the folder of its parts."""
    h = hashlib.sha256()
    for c in caminhos:
        h.update(os.path.basename(c).encode('utf-8') + b'\0')
        with open(c, 'rb') as f:
            for bloco in iter(lambda: f.read(1 << 20), b''):
                h.update(bloco)
    return h.hexdigest()[:16]


def pasta_partes(raiz, partes, entradas):
    """The folder of the parts of a run whose inputs and code are the files `entradas`: <raiz>/<partes>/<impressao>,
    created if needed; the folders of other runs under <raiz>/<partes> are removed."""
    base = os.path.join(raiz, partes)
    nome = impressao(entradas)
    if os.path.isdir(base):
        for d in os.listdir(base):
            if d != nome and os.path.isdir(os.path.join(base, d)):
                shutil.rmtree(os.path.join(base, d))
    os.makedirs(os.path.join(base, nome), exist_ok=True)
    return os.path.join(base, nome)


def grava_atomico(escreve, destino):
    """Calls escreve(temporary path), then renames the file to `destino`: a cut run leaves no partial file there."""
    tmp = destino + '.tmp%d' % os.getpid()
    try:
        escreve(tmp)
        os.replace(tmp, destino)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _json_contas(conta, sexo, por_ano, lidas, fica):
    return {'conta': [[list(k) if isinstance(k, tuple) else k, int(v)] for k, v in conta.items()],
            'sexo': {k: int(v) for k, v in sexo.items()},
            'por_ano': [[[int(k[0]), bool(k[1]), bool(k[2])], int(v)] for k, v in por_ano.items()],
            'lidas': int(lidas), 'fica': int(fica)}


def _contas_json(d):
    conta = Counter({tuple(k) if isinstance(k, list) else k: v for k, v in d['conta']})
    return conta, Counter(d['sexo']), Counter({tuple(k): v for k, v in d['por_ano']}), d['lidas'], d['fica']


def parte_ano(caminho, tab, destino, bloco=BLOCO, car_int_eletivo=sih.CAR_INT_ELETIVO):
    """The sample rows of one base file (`caminho`, read in blocks) written to `destino` as a gzip CSV without
    header (AMOSTRA_COLS), and its counts to destino's .json, written first; both through temporary files, the
    part renamed last. `car_int_eletivo` as in populacao. Returns the counts (conta, sexo, por_ano, lidas, fica)."""
    conta, sexo, por_ano = Counter(), Counter(), Counter()
    lidas = fica = 0

    def escreve(tmp):
        nonlocal lidas, fica
        with open(tmp, 'wb') as bruto, gzip.GzipFile(fileobj=bruto, mode='wb', mtime=0) as gz, \
                io.TextIOWrapper(gz, encoding='utf-8', newline='') as txt:
            with pd.read_csv(caminho, usecols=COLS_BASE, dtype=str, keep_default_na=False,
                             chunksize=bloco) as leitor:
                for b in leitor:
                    sexo.update(b['sexo'].value_counts().to_dict())
                    am, c = monta(b, tab, car_int_eletivo=car_int_eletivo)
                    conta.update(c)
                    lidas, fica = lidas + len(b), fica + len(am)
                    por_ano.update(am.groupby(['ano', 'amostra_iv', 'amostra_iv2']).size().to_dict())
                    am.to_csv(txt, header=False, index=False, lineterminator='\n', float_format='%.10g')
    tmp = destino + '.tmp%d' % os.getpid()
    try:
        escreve(tmp)
        contas = _json_contas(conta, sexo, por_ano, lidas, fica)

        def escreve_json(t):
            with open(t, 'w', encoding='utf-8') as f:
                json.dump(contas, f)
        grava_atomico(escreve_json, destino[:-len('.csv.gz')] + '.json')
        os.replace(tmp, destino)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return conta, sexo, por_ano, lidas, fica


def junta_partes(partes, destino):
    """amostra.csv.gz from the parts (gzip members without header, in order) after a member with the header: the
    bytes of the parts are copied, not decompressed (a gzip file may hold several members)."""
    def escreve(tmp):
        with open(tmp, 'wb') as out:
            out.write(gzip.compress((','.join(AMOSTRA_COLS) + '\n').encode('utf-8'), mtime=0))
            for p in partes:
                with open(p, 'rb') as f:
                    shutil.copyfileobj(f, out, 1 << 20)
    grava_atomico(escreve, destino)


def principal(raiz=RAIZ, anos=ANOS_ARQUIVOS, bloco=BLOCO, variante='principal', minimo=None, com_eletivas=False):
    """The main sample, or with one option the sample variant of a check (module docstring): `variante` an OSS
    definition of 02_hospitais.VARIANTES, `minimo` a capable-hospital minimum (04_distancias), `com_eletivas`."""
    rot = rotulo(variante, minimo, com_eletivas)
    car_int_eletivo = () if com_eletivas else sih.CAR_INT_ELETIVO
    arq_distancias = D.arquivo_saida(D.MINIMO if minimo is None else minimo, variante)
    saida, saida_exclusoes, partes_run = arquivos(rot)
    bases = {a: os.path.join(raiz, 'data', 'derived', 'sih', 'base_%d.csv.gz' % a) for a in anos}
    faltam = [os.path.relpath(p, raiz) for p in bases.values() if not os.path.exists(p)]
    if faltam:
        raise FileNotFoundError('base files missing: %s' % faltam)
    if not os.path.exists(os.path.join(raiz, arq_distancias)):
        raise FileNotFoundError('%s missing: run code/04_distancias.py with the same option first' % arq_distancias)
    if rot:
        print('sample variant %s: types %s, distances %s, elective admissions %s'
              % (rot, variante, arq_distancias, 'kept' if com_eletivas else 'out'), flush=True)
    entradas = CODIGO + [os.path.join(raiz, f) for f in (ARQ_HOSPITAIS, arq_distancias, ARQ_MUNICIPIOS)] + \
        list(bases.values())
    pasta = pasta_partes(raiz, partes_run, entradas)
    print('parts: %s' % os.path.relpath(pasta, raiz), flush=True)
    tab = None
    conta, sexo, por_ano = Counter(), Counter(), Counter()
    partes = []
    for a, caminho in bases.items():
        destino = os.path.join(pasta, 'amostra_%d.csv.gz' % a)
        if os.path.exists(destino):
            with open(destino[:-len('.csv.gz')] + '.json', encoding='utf-8') as f:
                c, sx, pa, lidas, fica = _contas_json(json.load(f))
            print('base_%d: part already written (%d rows read, %d in the population)' % (a, lidas, fica))
        else:
            tab = _le_tabelas(raiz, arq_distancias, variante) if tab is None else tab
            c, sx, pa, lidas, fica = parte_ano(caminho, tab, destino, bloco, car_int_eletivo)
            print('base_%d: %d rows read, %d in the population' % (a, lidas, fica), flush=True)
        conta.update(c)
        sexo.update(sx)
        por_ano.update(pa)
        partes.append(destino)

    ex = tabela_exclusoes(conta, car_int_eletivo)
    # ---- report (identifiers and counts only) ----------------------------------------------------------------
    print('SEXO codes read (map %s): %s' % (SEXO, dict(sorted(sexo.items()))))
    print('type taken from a neighboring month (within %d months): %d admissions' % (JANELA_MESES,
                                                                                    conta['mes_vizinho']))
    print('exclusions:')
    print(ex.to_string(index=False))
    print('DIAGSEC1-9 secondary diagnoses of the population by type (TPDISEC as read; map: %s '
          'pre-existing, %s acquired), share by year of admission, and the fill rate (typed pre-existing or acquired; '
          'user decision 3: charlson_pre in the main specification if at least 80%% in every year):'
          % (sih.TPDISEC_PREEXISTENTE, sih.TPDISEC_ADQUIRIDO))
    tipos = {k[1:]: v for k, v in conta.items() if isinstance(k, tuple) and k[0] == 'tipo_secundario'}
    for a in sorted({k[0] for k in tipos}):
        do_ano = {t: v for (b, t), v in tipos.items() if b == a}
        n = sum(do_ano.values())
        print('  %d: %d diagnoses; %s; fill rate %.1f%%' % (a, n, ', '.join("'%s' %.1f%%" % (t, 100 * v / n)
                                                                         for t, v in sorted(do_ano.items())),
                                                          100 * sih.taxa_tipo(do_ano)))
    print('population and IV samples by year of admission:')
    for a in sorted({k[0] for k in por_ano}):
        print('  %d: population %d, IV sample %d, two-type IV sample %d'
              % (a, sum(v for k, v in por_ano.items() if k[0] == a),
                 sum(v for k, v in por_ano.items() if k[0] == a and k[1]),
                 sum(v for k, v in por_ano.items() if k[0] == a and k[2])))
    n_iv = {f: sum(v for k, v in por_ano.items() if k[i]) for i, f in ((1, 'amostra_iv'), (2, 'amostra_iv2'))}
    vazias = [f for f, n in n_iv.items() if n == 0]
    if vazias:
        raise RuntimeError('the IV sample is empty (%s: 0 rows; the exclusions above give the reasons, usually no '
                           'capable OSS hospital, i.e. an empty OSS list, or missing distances): %s and %s not written'
                           % (', '.join(vazias), saida, saida_exclusoes))
    destino = os.path.join(raiz, saida)
    junta_partes(partes, destino)
    saida_ex = os.path.join(raiz, saida_exclusoes)
    os.makedirs(os.path.dirname(saida_ex), exist_ok=True)
    ex.to_csv(saida_ex, index=False)
    pico = pico_memoria_mb()
    if pico is not None:
        print('peak memory: %.0f MB' % pico)
    print('written: %s, %s' % (destino, saida_ex))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', default=RAIZ)
    ap.add_argument('--anos', type=int, nargs='*', default=ANOS_ARQUIVOS,
                    help='base files to read (processing years; 2015-2026 by default)')
    ap.add_argument('--variante', default='principal',
                    help='OSS definition of Check 9 (%s): its types and distancias_<variante>' % ', '.join(H.VARIANTES))
    ap.add_argument('--minimo', type=int, default=None,
                    help='capable-hospital minimum of Check 4 (distancias_minimo<N>)')
    ap.add_argument('--com-eletivas', action='store_true', help='Check 6: elective admissions (CAR_INT 01) kept')
    a = ap.parse_args(argv)
    principal(a.raiz, a.anos, variante=a.variante, minimo=a.minimo, com_eletivas=a.com_eletivas)
    return 0


if __name__ == '__main__':
    sys.exit(main())
