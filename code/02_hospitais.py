"""Hospitals by month: ownership type (public, nonprofit, for-profit, OSS), legal nature and location.

Reads the CNES establishment files (ST, data/raw/datasus/cnes/ST/ST{UF}{AA}{MM}.dbc, code/00_download.py group
cnes_st) through code/dbc.py, one file at a time, and the coordinates of the CNES database dumps of 06/2017 and 06/2025
(data/raw/datasus/cnes_base/BASE_DE_DADOS_CNES_{AAAAMM}.ZIP, table tbEstabelecimento*.csv read from inside the ZIP).
Writes, in data/derived/ (gzip CSV):

  hospitais_partes/ST{UF}{AA}{MM}.csv.gz  one part per ST file, written when the file is done (the resume points):
      the rows of the hospitals of the file (see the filter below), PARTE_COLS: cnes, competencia, uf, munic, tp_unid,
      nat_jur, natureza, esfera_a, cnpj_man, cpf_cnpj (the fields the classification and candidatos_oss need, as read)
      and motivo_oss, the reason of candidatos_oss computed on the whole file ('' when not a candidate).
  oss_candidatos.csv.gz  the OSS candidates among the hospitals, one row per cnes, motivo, nat_jur and cnpj_man:
      cnes, uf, tp_unid, motivo, nat_jur, esfera_a, cnpj_man, primeiro, ultimo (AAAAMM), meses. Written once every
      part exists. With the official lists it is the input from which data/oss/oss_hospitais.csv is built with the
      author (data/oss/README.md); the classification waits for that list.
  coordenadas_cnes_{AAAAMM}.csv.gz  every row of tbEstabelecimento of a dump: cnes, lat, lon, motivo (one call each).
  hospitais_mes.csv.gz  (--classificar) cnes, competencia (AAAAMM), tipo, nat_jur, uf, munic (CODUFMUN, 6 digits),
      lat, lon, tp_unid, fonte_coord (cnes_2025, cnes_2017 or empty; the municipality-seat fallback is
      code/04_distancias.py's), nat_jur_origem, motivo_sem_coord. nat_jur is the NAT_JUR text as read (never
      replaced). nat_jur_origem says where the type came from: 'nat_jur' (valid CONCLA code), 'natureza' (NAT_JUR
      blank or invalid, old NATUREZA field mapped) or 'indefinido'. motivo_sem_coord is empty when the hospital has a
      coordinate, else 'ausente' (no usable value in the dumps) or 'zero_ou_fora' (a value was present but is 0 or
      outside Brazil's box).

One row per hospital and month. Kept: establishments whose TP_UNID is 05 (general hospital), 07 (specialized
hospital) or 15 (mixed unit), or whose CNES is in data/derived/sih/volume_hospital_mes.csv.gz (code/01_sih.py; needed
unless --sem-sih). The list of SIH hospitals used is saved with the parts (hospitais_partes/_filtro.txt); a later call
with another list stops, so parts made with different filters are never mixed.

Type (tipo_hospital): from the legal nature NAT_JUR (CONCLA/IBGE table 2018, first digit): 1xxx public; 2xxx
for-profit, except 2011 (empresa publica) and 2038 (sociedade de economia mista), which are public; 3xxx nonprofit
(filantropico); 4xxx, 5xxx, blank or invalid: 'indefinido'. 'oss' overrides when the hospital is listed in
data/oss/oss_hospitais.csv (OSS_COLS: strict windows AAAAMM and how each bound is documented) and
data/oss/oss_duvidosos.csv for
that month (oss_vetorial: the list merged with the hospital-months on CNES, then the months inside the interval).
Where a month has no valid NAT_JUR, the old NATUREZA field is mapped to a legal-nature code (NATUREZA_PARA_NATJUR).
Details and sources: pap/implementation_notes.md, entries of 30/11/2026.

Steps of a call (executa), each skipped when its output exists: (1) a coordinate dump not yet cached, only as the
first step of a call; (2) the ST parts, in the order of the download list, while the next would end within
--segundos (judged from the longest part so far, as code/09_recursos.py; a part is written to a temporary name and
renamed, so a cut call leaves no partial part); (3) the candidates file, once every part exists. A file that
code/00_download.py reported missing on the server (DATA_MISSING.txt) is listed, and left out only with
--aceitar-nao-publicados. --classificar does only the classification, from the parts and the cached coordinates,
once all of them exist (memory: the parts are read as categorical columns; national size in the notes).

Usage (repository root): python code/02_hospitais.py [--segundos 90] [--sem-sih] [--aceitar-nao-publicados]
  [--classificar] [--raiz DIR]
  Exit status: 0 when the step asked for is complete (parts, coordinates and candidates; or the classification);
  2 when work is left (time): run again. A missing ST file or dump stops the run (FileNotFoundError) once nothing else
  can be done.
"""
import argparse
import importlib
import os
import re
import sys
import tempfile
import time
import zipfile

import numpy as np
import pandas as pd

import dbc

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
RAIZ = os.path.normpath(os.path.join(AQUI, '..'))
dl = importlib.import_module('00_download')

# TP_UNID (CNES type of establishment): 05 hospital geral, 07 hospital especializado, 15 unidade mista.
# Source: CNES table "Tipo de Estabelecimento" as published in the RNDS value set BRTipoEstabelecimentoSaude
# (kyriosdata.github.io/rnds-ig/ValueSet-BRTipoEstabelecimentoSaude-1.0.html: 5 HOSPITAL GERAL, 7 HOSPITAL
# ESPECIALIZADO, 15 UNIDADE MISTA, 62 HOSPITAL/DIA - ISOLADO); 07 also in Portaria SAS/MS 299/2009 (SES-SP copy).
# 62 (day hospital) is not kept by TP_UNID: it has no inpatient beds; it enters only through the SIH list.
# CONFIRMED in CNV/TP_ESTAB.CNV of TAB_CNES.zip (ftp.datasus.gov.br/dissemin/publicos/CNES/200508_/Auxiliar/, read
# 03/12/2026): 05 HOSPITAL GERAL, 07 HOSPITAL ESPECIALIZADO, 15 UNIDADE MISTA.
TP_UNID_HOSPITAL = ('05', '07', '15')

# Natural-person and foreign groups of the CONCLA table are not hospital owners: label 'indefinido'.
ROTULOS = ('publico', 'filantropico', 'lucrativo', 'oss', 'indefinido')
# Inside group 2 (entidades empresariais), the two public companies are public: 201-1 empresa publica,
# 203-8 sociedade de economia mista (CONCLA, Tabela de Natureza Juridica 2018).
EMPRESAS_PUBLICAS = ('2011', '2038')

# Old CNES field NATUREZA (natureza da organizacao) -> legal-nature code, used only when NAT_JUR is blank/invalid.
# 7-13 from the CNES form instructions (Ficha 02, item 5.2; Manaus SEMSA copy); 1-6 (public administration:
# 1 direta da saude, 2 direta outros orgaos, 3 autarquia, 4 fundacao publica, 5 empresa publica, 6 organizacao
# social publica) CONFIRMED in CNV/NATUREZA.CNV of TAB_CNES.zip (read 03/12/2026), which lists 01-13 as above.
# The code on the right is a representative CONCLA code of the same type ('1000' is a group-level placeholder,
# not a CONCLA code): 7 empresa -> 2062, 8 fundacao privada -> 3069, 9 cooperativa -> 2143 (214-3), 10 servico
# social autonomo -> 3077 (307-7), 11 entidade beneficente sem fins lucrativos -> 3999 (399-9 associacao
# privada), 12 economia mista -> 2038 (203-8), 13 sindicato -> 3131 (313-1 entidade sindical).
NATUREZA_PARA_NATJUR = {1: '1000', 2: '1000', 3: '1000', 4: '1000', 5: '1000', 6: '1000', 7: '2062', 8: '3069',
                        9: '2143', 10: '3077', 11: '3999', 12: '2038', 13: '3131'}

# ESFERA_A (administrative sphere): 1 federal, 2 state, 3 municipal are public; 4 private (CNES form, Ficha 02 item
# 5.1 says "cod. 04 - privada"; 1-3 per the CNES table, not confirmed online).
ESFERA_PUBLICA = ('1', '2', '3')

# The OSS list (data/oss/README.md): one row per hospital and documented interval of private nonprofit management
# by contract (contrato de gestao with an OS, or termo de colaboracao with an OSC, user decision of 03/12/2026).
# inicio/fim are the strict window (AAAAMM; fim blank = to the end of the study window); inicio_documentado and
# fim_documentado say how the bound is known: S (month of the start/end of management), A (year only; the bound is
# then December of the start year / January of the end year), N (no start/end found: the bound is the earliest /
# latest official document showing OSS management), blank (fim only: open).
OSS_COLS = ['cnes', 'inicio', 'fim', 'inicio_documentado', 'fim_documentado', 'oss', 'oss_cnpj', 'instrumento',
            'fonte']
INSTRUMENTOS = ('contrato_gestao', 'termo_colaboracao')
DUVIDOSOS_COLS = ['cnes', 'motivo', 'fonte']
SAIDA_COLS = ['cnes', 'competencia', 'tipo', 'nat_jur', 'uf', 'munic', 'lat', 'lon', 'tp_unid', 'fonte_coord',
              'nat_jur_origem', 'motivo_sem_coord', 'oss_instrumento', 'oss_continuo', 'oss_duvida']
PARTE_COLS = ['cnes', 'competencia', 'uf', 'munic', 'tp_unid', 'nat_jur', 'natureza', 'esfera_a', 'cnpj_man',
              'cpf_cnpj', 'motivo_oss']
CANDIDATOS_COLS = ['cnes', 'uf', 'tp_unid', 'motivo', 'nat_jur', 'esfera_a', 'cnpj_man', 'primeiro', 'ultimo', 'meses']
PARTES = os.path.join('data', 'derived', 'hospitais_partes')
FILTRO = '_filtro.txt'
CANDIDATOS = os.path.join('data', 'derived', 'oss_candidatos.csv.gz')
SAIDA = os.path.join('data', 'derived', 'hospitais_mes.csv.gz')
VOLUME_MES = os.path.join('data', 'derived', 'sih', 'volume_hospital_mes.csv.gz')
OSS_LISTA = os.path.join('data', 'oss', 'oss_hospitais.csv')
OSS_DUVIDOSOS = os.path.join('data', 'oss', 'oss_duvidosos.csv')
DUMPS = ('202506', '201706')                       # the 2025 coordinate first, the 2017 one where 2025 has none
COORDENADAS = os.path.join('data', 'derived', 'coordenadas_cnes_%s.csv.gz')
# Estimated time to read a part file (twice the time measured in the cloud, Python 3.10; notes).
SEGUNDOS_POR_PARTE_LIDA = 0.005
BRASIL = (-35.0, 6.0, -75.0, -30.0)  # lat min, lat max, lon min, lon max (continental and island Brazil, with margin)


def _s(x):
    return '' if x is None or (isinstance(x, float) and np.isnan(x)) else str(x).strip()


def cnes7(x):
    """CNES code as 7 characters (zero-padded)."""
    x = _s(x)
    return x.zfill(7) if x.isdigit() else x


def tp_unid2(x):
    x = _s(x)
    return x.zfill(2) if x.isdigit() else x


def natjur_valido(c):
    return bool(re.fullmatch(r'[1-5]\d{3}', _s(c)))


def natjur_origem(nat_jur, natureza):
    """(code used for the type, origin). Origin 'nat_jur': NAT_JUR is a valid CONCLA code (first digit 1-5);
    'natureza': NAT_JUR is blank or invalid and the old NATUREZA field has a mapped code (the code returned is the
    representative code of NATUREZA_PARA_NATJUR, used only to classify, never written as nat_jur); 'indefinido':
    neither (the stripped NAT_JUR is returned, which tipo_hospital labels 'indefinido')."""
    c = _s(nat_jur)
    if natjur_valido(c):
        return c, 'nat_jur'
    n = _s(natureza)
    if n.isdigit() and int(n) in NATUREZA_PARA_NATJUR:
        return NATUREZA_PARA_NATJUR[int(n)], 'natureza'
    return c, 'indefinido'


def natjur_efetivo(nat_jur, natureza):
    """The code used for the type (first element of natjur_origem)."""
    return natjur_origem(nat_jur, natureza)[0]


def tipo_hospital(nat_jur, oss):
    """Label of a hospital-month: 'oss' when listed as OSS, else from the legal nature (see module docstring)."""
    if oss:
        return 'oss'
    c = _s(nat_jur)
    if not natjur_valido(c):
        return 'indefinido'
    g = c[0]
    if g == '1' or c in EMPRESAS_PUBLICAS:
        return 'publico'
    if g == '2':
        return 'lucrativo'
    if g == '3':
        return 'filantropico'
    return 'indefinido'


def oss_em(cnes, competencia, tab):
    """True when `cnes` is listed in `tab` (columns of oss_hospitais.csv) as OSS-managed in month `competencia`. One
    hospital-month at a time: the reference for oss_vetorial (tests/test_hospitais.py)."""
    if tab is None or len(tab) == 0:
        return False
    c = cnes7(cnes)
    sub = tab[tab['cnes'].map(cnes7) == c]
    for ini, fim in zip(sub['inicio'], sub['fim']):
        ini, fim = _s(ini), _s(fim)
        if (ini == '' or competencia >= ini) and (fim == '' or competencia <= fim):
            return True
    return False


def oss_vetorial(cnes, competencia, tab):
    """oss_em for every row of the arrays `cnes`, `competencia` (AAAAMM text) at once: the list `tab` is merged with
    the rows of the CNES it names (cnes7 on both sides) and a row is OSS when its month lies in one of the hospital's
    intervals (inicio blank or not after the month, fim blank or not before it). Returns a boolean array."""
    n = len(cnes)
    if tab is None or len(tab) == 0:
        return np.zeros(n, dtype=bool)
    t = pd.DataFrame({'cnes': tab['cnes'].map(cnes7).to_numpy(dtype=object),
                      'ini': tab['inicio'].map(_s).to_numpy(dtype=object),
                      'fim': tab['fim'].map(_s).to_numpy(dtype=object)})
    cod, valores = pd.factorize(pd.Series(np.asarray(cnes, dtype=object)))
    valores7 = np.array([cnes7(v) for v in valores], dtype=object)
    listados = np.isin(valores7, t['cnes'].unique())
    linhas = np.flatnonzero((cod >= 0) & listados[np.maximum(cod, 0)])
    oss = np.zeros(n, dtype=bool)
    if not len(linhas):
        return oss
    comp = pd.Series(np.asarray(competencia, dtype=object)).map(_s).to_numpy(dtype=object)
    m = pd.DataFrame({'linha': linhas, 'cnes': valores7[cod[linhas]], 'comp': comp[linhas]}).merge(t, on='cnes')
    dentro = ((m['ini'] == '') | (m['comp'] >= m['ini'])) & ((m['fim'] == '') | (m['comp'] <= m['fim']))
    oss[m.loc[dentro, 'linha'].to_numpy(dtype=int)] = True
    return oss


def valida_oss(tab):
    """Checks the OSS table (oss_hospitais.csv) and raises ValueError listing the bad rows: the columns OSS_COLS are
    present (other columns, such as hospital, uf, confianca or fonte_descricao, are kept and not checked); cnes of 7
    digits; inicio AAAAMM (month 01-12, never blank); fim blank or AAAAMM not before inicio; inicio_documentado in S,
    A, N; fim_documentado in S, A, N or blank (blank exactly when fim is blank); instrumento in INSTRUMENTOS; oss or
    oss_cnpj not blank; fonte not blank. A header-only table is valid. Returns the table."""
    faltam = [c for c in OSS_COLS if c not in tab.columns]
    if faltam:
        raise ValueError('oss_hospitais.csv: columns %s missing; expected at least %s' % (faltam, OSS_COLS))
    mes = re.compile(r'(19|20)\d{2}(0[1-9]|1[0-2])')
    erros = []
    for i, r in enumerate(tab[OSS_COLS].itertuples(index=False), start=2):  # line 1 is the header
        cnes, ini, fim, di, df, oss, cnpj, instr, fonte = [_s(x) for x in r]
        if not re.fullmatch(r'\d{7}', cnes):
            erros.append('line %d: cnes %r is not 7 digits' % (i, cnes))
        if not mes.fullmatch(ini):
            erros.append('line %d: inicio %r is not AAAAMM' % (i, ini))
        if fim and not mes.fullmatch(fim):
            erros.append('line %d: fim %r is not blank or AAAAMM' % (i, fim))
        if mes.fullmatch(ini) and mes.fullmatch(fim) and fim < ini:
            erros.append('line %d: fim %s is before inicio %s' % (i, fim, ini))
        if di not in ('S', 'A', 'N'):
            erros.append('line %d: inicio_documentado %r is not S, A or N' % (i, di))
        if df not in ('S', 'A', 'N', '') or (df == '') != (fim == ''):
            erros.append('line %d: fim_documentado %r does not match fim %r' % (i, df, fim))
        if instr not in INSTRUMENTOS:
            erros.append('line %d: instrumento %r is not one of %s' % (i, instr, INSTRUMENTOS))
        if not oss and not cnpj:
            erros.append('line %d: oss and oss_cnpj are both blank' % i)
        if not fonte:
            erros.append('line %d: fonte is blank' % i)
    if erros:
        raise ValueError('oss_hospitais.csv is malformed:\n' + '\n'.join(erros))
    return tab


def valida_duvidosos(tab):
    """Checks oss_duvidosos.csv (hospitals with some official or unofficial sign of OSS management but no dated
    window: every month of theirs is doubtful): columns DUVIDOSOS_COLS present, cnes of 7 digits, motivo and fonte not
    blank. Returns the table."""
    faltam = [c for c in DUVIDOSOS_COLS if c not in tab.columns]
    if faltam:
        raise ValueError('oss_duvidosos.csv: columns %s missing' % faltam)
    erros = ['line %d: %r' % (i, tuple(r)) for i, r in enumerate(tab[DUVIDOSOS_COLS].itertuples(index=False), start=2)
             if not re.fullmatch(r'\d{7}', _s(r[0])) or not _s(r[1]) or not _s(r[2])]
    if erros:
        raise ValueError('oss_duvidosos.csv is malformed:\n' + '\n'.join(erros))
    return tab


def _mes_mais(m, k):
    """The month AAAAMM `k` months after (or before, k < 0) AAAAMM `m`."""
    n = int(m[:4]) * 12 + int(m[4:]) - 1 + k
    return '%04d%02d' % (n // 12, n % 12 + 1)


def zonas_oss(tab):
    """From the OSS list, three interval tables (columns cnes, inicio, fim, as oss_vetorial reads them):
      * continuo: from inicio until a documented end (fim when fim_documentado is S or A), else open: the check that
        keeps OSS management going until a document shows it ended;
      * duvida: the months whose status the documents leave open: before inicio when the start is not documented
        (N: the whole time before; A: the start year's months before December) and after fim when the end is not
        documented (N: the whole time after; A: the end year's months after January);
      * termo: the strict intervals of termos de colaboracao (for the check that keeps contratos de gestao only)."""
    cols = ['cnes', 'inicio', 'fim']
    if tab is None or len(tab) == 0:
        vazio = pd.DataFrame(columns=cols)
        return vazio, vazio, vazio
    cont, duv = [], []
    for r in tab.itertuples(index=False):
        c, ini, fim = _s(r.cnes), _s(r.inicio), _s(r.fim)
        di, df = _s(r.inicio_documentado), _s(r.fim_documentado)
        cont.append((c, ini, fim if df in ('S', 'A') else ''))
        if di == 'N':
            duv.append((c, '', _mes_mais(ini, -1)))
        elif di == 'A' and ini[4:] != '01':
            duv.append((c, ini[:4] + '01', _mes_mais(ini, -1)))
        if fim and df == 'N':
            duv.append((c, _mes_mais(fim, 1), ''))
        elif fim and df == 'A' and fim[4:] != '12':
            duv.append((c, _mes_mais(fim, 1), fim[:4] + '12'))
    termo = tab[tab['instrumento'].map(_s) == 'termo_colaboracao'][cols]
    return pd.DataFrame(cont, columns=cols), pd.DataFrame(duv, columns=cols), termo.reset_index(drop=True)


def confere_unicidade(hm):
    """Raises ValueError listing the (cnes, competencia) pairs that occur more than once."""
    d = hm[hm.duplicated(['cnes', 'competencia'], keep=False)]
    if len(d):
        pares = d[['cnes', 'competencia']].astype(object).groupby(['cnes', 'competencia']).size()
        raise ValueError('%d (cnes, competencia) pairs are not unique (first 20): %s'
                         % (len(pares), ', '.join('%s/%s x%d' % (c, m, n) for (c, m), n in pares.head(20).items())))


def classifica(hm, oss_tab, duvidosos=None):
    """Adds `tipo` and `nat_jur_origem` to a frame with cnes, competencia, nat_jur, natureza (text or categorical
    columns). `nat_jur` keeps the text as read; the type is taken from the code returned by natjur_origem, computed
    once per distinct (nat_jur, natureza) pair; OSS membership from oss_vetorial (strict windows). Also adds the
    columns of the OSS checks: oss_continuo, oss_instrumento and oss_duvida (zonas_oss; `duvidosos` is the table of
    oss_duvidosos.csv)."""
    hm = hm.copy()
    natureza = hm['natureza'] if 'natureza' in hm else pd.Series('', index=hm.index)
    cn, un = pd.factorize(pd.Series(hm['nat_jur'].to_numpy(dtype=object)), use_na_sentinel=False)
    cz, uz = pd.factorize(pd.Series(natureza.to_numpy(dtype=object)), use_na_sentinel=False)
    par, pares = pd.factorize(cn.astype('int64') * max(len(uz), 1) + cz)
    res = [natjur_origem(un[p // max(len(uz), 1)], uz[p % max(len(uz), 1)]) for p in pares]
    efetivo = np.array([r[0] for r in res], dtype=object)[par]
    hm['nat_jur_origem'] = np.array([r[1] for r in res], dtype=object)[par]
    oss = oss_vetorial(hm['cnes'].to_numpy(dtype=object), hm['competencia'].to_numpy(dtype=object), oss_tab)
    ce, ue = pd.factorize(pd.Series(efetivo))
    chave = ce.astype('int64') * 2 + oss
    k, ks = pd.factorize(chave)
    hm['tipo'] = np.array([tipo_hospital(ue[c // 2], bool(c % 2)) for c in ks], dtype=object)[k]
    # OSS checks (user decision of 03/12/2026): continuous management until a documented end; doubtful months; the
    # instrument of the strict OSS months. A hospital in the doubtful list is doubtful in every month.
    cn, comp = hm['cnes'].to_numpy(dtype=object), hm['competencia'].to_numpy(dtype=object)
    cont, duv, termo = zonas_oss(oss_tab)
    hm['oss_continuo'] = oss_vetorial(cn, comp, cont)
    so_termo = oss & oss_vetorial(cn, comp, termo) & ~oss_vetorial(cn, comp, _sem_termo(oss_tab))
    hm['oss_instrumento'] = np.where(oss, np.where(so_termo, 'termo_colaboracao', 'contrato_gestao'), '')
    duvida = ~oss & oss_vetorial(cn, comp, duv)
    if duvidosos is not None and len(duvidosos):
        duvida |= pd.Series(cn).map(cnes7).isin(set(duvidosos['cnes'].map(cnes7))).to_numpy()
    hm['oss_duvida'] = duvida
    return hm


def _sem_termo(tab):
    if tab is None or len(tab) == 0:
        return tab
    return tab[tab['instrumento'].map(_s) != 'termo_colaboracao']


# The OSS definitions of PAP Check 9 (the author's decisions of 03/12/2026): the main one (strict windows) and the
# three checks, (a) contratos de gestao only, (b) doubtful months out, (c) continuous management.
VARIANTES = ('principal', 'so_contratos', 'sem_duvida', 'continuo')
# the column of hospitais_mes.csv.gz each check reads, and the values it may hold (classificacao writes them)
COLUNA_VARIANTE = {'so_contratos': ('oss_instrumento', ('',) + INSTRUMENTOS), 'sem_duvida': ('oss_duvida', ('S', 'N')),
                   'continuo': ('oss_continuo', ('S', 'N'))}


def tipo_variante(hm, variante):
    """The type of each hospital-month under an OSS definition of PAP Check 9, from the columns of
    hospitais_mes.csv.gz (tipo, nat_jur, oss_instrumento, oss_continuo, oss_duvida; blank text may come as missing).
    Returns a Series of text aligned with `hm`, which is not changed:
      principal     tipo as it is (the strict windows);
      so_contratos  (a) a month under a termo de colaboracao (oss_instrumento termo_colaboracao) takes the CNES type,
                    tipo_hospital(nat_jur, oss=False), as a month outside a window does; contrato months stay oss;
      sem_duvida    (b) a doubtful month (oss_duvida S; under the strict rule it is not OSS) is 'indefinido': its
                    admissions leave the sample, and a hospital doubtful in most months of a year is not a candidate
                    for that year's distances (04_distancias.tipo_no_ano);
      continuo      (c) a month of continuous management (oss_continuo S) is 'oss', whatever its strict type.
    The CNES type of (a) comes from nat_jur alone (hospitais_mes does not keep NATUREZA): a termo month with a blank
    or invalid NAT_JUR is 'indefinido' (NATUREZA is blank from 2016, before the termos). ValueError for an unknown
    variant, or when the column the variant reads holds a value classificacao does not write."""
    if variante not in VARIANTES:
        raise ValueError('unknown OSS variant %r: expected one of %s' % (variante, ', '.join(VARIANTES)))
    tipo = pd.Series(hm['tipo'].to_numpy(dtype=object, copy=True), index=hm.index, dtype=object)   # never a view
    if variante == 'principal':
        return tipo
    coluna, valores = COLUNA_VARIANTE[variante]
    if coluna not in hm:
        raise ValueError('hospitais_mes has no column %s (variant %s): rebuild it with code/02_hospitais.py '
                         '--classificar' % (coluna, variante))
    v = pd.Series(hm[coluna].to_numpy(dtype=object)).map(_s).to_numpy(dtype=object)
    estranhos = sorted(set(v) - set(valores))
    if estranhos:
        raise ValueError('hospitais_mes: %s holds %s; expected %s' % (coluna, estranhos, valores))
    if variante == 'so_contratos':
        termo = v == 'termo_colaboracao'
        nat_jur = hm['nat_jur'].to_numpy(dtype=object)[termo]
        tipo[termo] = np.array([tipo_hospital(n, False) for n in nat_jur], dtype=object)
    elif variante == 'sem_duvida':
        tipo[v == 'S'] = 'indefinido'
    else:
        tipo[v == 'S'] = 'oss'
    return tipo


def filtra_hospitais(st, cnes_sih=None):
    """Rows of `st` (cnes, tp_unid, ...) with TP_UNID a hospital unit or CNES in the SIH hospital set."""
    st = st.copy()
    st['cnes'] = st['cnes'].map(cnes7)
    st['tp_unid'] = st['tp_unid'].map(tp_unid2)
    sih = {cnes7(c) for c in (cnes_sih or ())}
    manter = st['tp_unid'].isin(TP_UNID_HOSPITAL) | st['cnes'].isin(sih)
    return st[manter].reset_index(drop=True)


def motivos_oss(st):
    """The reason of candidatos_oss for each row of `st` ('' when the row is not a candidate), as an array."""
    esfera = st['esfera_a'].map(lambda x: _s(x).lstrip('0'))
    publica = esfera.isin(ESFERA_PUBLICA).to_numpy(dtype=bool)
    natjur = st['nat_jur'].map(_s)
    sem_fins = natjur.str.startswith('3').to_numpy(dtype=bool)
    raiz = lambda s: s.map(lambda x: re.sub(r'\D', '', _s(x))[:8])   # noqa: E731
    raizes_sem_fins = set(raiz(st.loc[sem_fins, 'cpf_cnpj'])) - {''}
    man = raiz(st['cnpj_man']).isin(raizes_sem_fins).to_numpy(dtype=bool)
    por_natjur = publica & sem_fins
    por_man = publica & man & ~por_natjur
    return np.where(por_natjur, 'natjur_sem_fins', np.where(por_man, 'mantenedora_sem_fins', '')).astype(object)


def candidatos_oss(st):
    """Screen for OSS candidates in CNES rows (columns cnes, competencia, esfera_a, nat_jur, cnpj_man, cpf_cnpj).
    A row is a candidate when the administrative sphere is public (ESFERA_A 1-3) and either
      * its legal nature is nonprofit (3xxx, e.g. 3301 organizacao social): motivo 'natjur_sem_fins'; or
      * its maintainer CNPJ (CNPJ_MAN, 8-digit root) is the CNPJ root of an establishment of the same file whose
        legal nature is 3xxx: motivo 'mantenedora_sem_fins'.
    Run on each whole ST file during the pass that writes the parts (motivos_oss); it only suggests hospitals to
    check against the official lists."""
    st = st.copy()
    st['motivo'] = motivos_oss(st)
    out = st[st['motivo'] != ''][['cnes', 'competencia', 'esfera_a', 'nat_jur', 'cnpj_man', 'motivo']]
    return out.reset_index(drop=True)


# ---- coordinates --------------------------------------------------------------------------------------------------
def _membro_estabelecimento(z):
    nomes = [n for n in z.namelist() if re.fullmatch(r'tbEstabelecimento\d*\.csv', os.path.basename(n), re.I)]
    if len(nomes) != 1:
        raise ValueError('expected one tbEstabelecimento*.csv in the ZIP, found %s' % nomes)
    return nomes[0]


def _sniff(z, nome):
    with z.open(nome) as f:
        amostra = f.read(1 << 20)
    try:
        amostra[:-4].decode('utf-8')
        enc = 'utf-8-sig'
    except UnicodeDecodeError:
        enc = 'latin-1'
    cab = amostra.split(b'\n', 1)[0].decode(enc, errors='replace')
    sep = max([';', ',', '|', '\t'], key=cab.count)
    return enc, sep


def le_coordenadas_zip_completo(caminho):
    """Every row of tbEstabelecimento*.csv inside a CNES database ZIP: cnes, lat, lon (floats or NaN) and motivo:
    '' (usable), 'ausente' (blank or not a number in lat or lon) or 'zero_ou_fora' (0, or outside the Brazil box).
    Separator and encoding are detected from the file. A decimal comma is accepted."""
    with zipfile.ZipFile(caminho) as z:
        nome = _membro_estabelecimento(z)
        enc, sep = _sniff(z, nome)
        partes = []
        with z.open(nome) as f:
            for ch in pd.read_csv(f, sep=sep, encoding=enc, dtype=str, usecols=['CO_CNES', 'NU_LATITUDE', 'NU_LONGITUDE'],
                                  chunksize=500000, keep_default_na=False, on_bad_lines='error'):
                d = pd.DataFrame({'cnes': ch['CO_CNES'].map(cnes7)})
                for dest, orig in (('lat', 'NU_LATITUDE'), ('lon', 'NU_LONGITUDE')):
                    v = ch[orig].str.strip()
                    if sep != ',':
                        v = v.str.replace(',', '.', regex=False)
                    d[dest] = pd.to_numeric(v, errors='coerce')
                ok = d['lat'].between(BRASIL[0], BRASIL[1]) & d['lon'].between(BRASIL[2], BRASIL[3]) & \
                    (d['lat'] != 0) & (d['lon'] != 0)
                falta = d['lat'].isna() | d['lon'].isna()
                d['motivo'] = np.where(ok, '', np.where(falta, 'ausente', 'zero_ou_fora'))
                partes.append(d)
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame(columns=['cnes', 'lat', 'lon', 'motivo'])


def le_coordenadas_zip(caminho):
    """cnes, lat, lon (floats) of the usable coordinates of le_coordenadas_zip_completo, one row per CNES."""
    c = le_coordenadas_zip_completo(caminho)
    return c[c['motivo'] == ''][['cnes', 'lat', 'lon']].drop_duplicates('cnes').reset_index(drop=True)


def resumo_coordenadas(c):
    """(rows read, missing, zero or out of range, usable) of a le_coordenadas_zip_completo frame."""
    return (len(c), int((c['motivo'] == 'ausente').sum()), int((c['motivo'] == 'zero_ou_fora').sum()),
            int((c['motivo'] == '').sum()))


def junta_coordenadas(hm, c2025, c2017, invalidos=None):
    """Adds lat, lon, fonte_coord and motivo_sem_coord: the 2025 dump first, the 2017 dump where 2025 has none, else
    empty. `invalidos` maps cnes -> 'zero_ou_fora' for hospitals whose dump rows are present but unusable; any other
    hospital without a coordinate is 'ausente'. Computed once per distinct CNES."""
    hm = hm.copy()
    hm['cnes'] = hm['cnes'].map(cnes7)
    cod, valores = pd.factorize(pd.Series(hm['cnes'].to_numpy(dtype=object)))
    u = pd.Index(valores, dtype=object)
    a = c2025.drop_duplicates('cnes').set_index('cnes')
    b = c2017.drop_duplicates('cnes').set_index('cnes')
    invalidos = invalidos or {}
    em_a, em_b = u.isin(a.index), u.isin(b.index)
    lat = np.where(em_a, u.map(a['lat']).to_numpy(dtype=float), u.map(b['lat']).to_numpy(dtype=float))
    lon = np.where(em_a, u.map(a['lon']).to_numpy(dtype=float), u.map(b['lon']).to_numpy(dtype=float))
    fonte = np.where(em_a, 'cnes_2025', np.where(em_b, 'cnes_2017', '')).astype(object)
    motivo = np.array(['' if x or y else invalidos.get(c, 'ausente') for c, x, y in zip(u, em_a, em_b)], dtype=object)
    lat[~(em_a | em_b)] = np.nan
    lon[~(em_a | em_b)] = np.nan
    hm['lat'], hm['lon'] = lat[cod], lon[cod]
    hm['fonte_coord'], hm['motivo_sem_coord'] = fonte[cod], motivo[cod]
    return hm


# ---- reading the ST files ---------------------------------------------------------------------------------------
ST_CAMPOS = ['CNES', 'CODUFMUN', 'TP_UNID', 'NAT_JUR', 'NATUREZA', 'ESFERA_A', 'CNPJ_MAN', 'CPF_CNPJ']


def le_st(dbc_path, blast, tmpdir):
    """One ST file reduced to the needed columns; fields absent from the file's header (for instance NAT_JUR in an
    older period) come back empty. Competence and UF come from the file name STUUAAMM."""
    base = os.path.basename(dbc_path)
    m = re.fullmatch(r'ST([A-Z]{2})(\d{2})(\d{2})\.dbc', base, re.I)
    if not m:
        raise ValueError('unexpected ST file name: %s' % base)
    uf, aa, mm = m.group(1).upper(), m.group(2), m.group(3)
    dbf = os.path.join(tmpdir, base[:-4] + '.dbf')
    dbc.dbc_para_dbf(dbc_path, dbf, blast)
    try:
        presentes = set(dbc.nomes_dbf(dbf))
        df = dbc.le_dbf(dbf, [c for c in ST_CAMPOS if c in presentes])
    finally:
        os.remove(dbf)
    for c in ST_CAMPOS:
        if c not in df:
            df[c] = ''
    out = pd.DataFrame({'cnes': df['CNES'], 'competencia': '20' + aa + mm, 'uf': uf, 'munic': df['CODUFMUN'],
                        'tp_unid': df['TP_UNID'], 'nat_jur': df['NAT_JUR'], 'natureza': df['NATUREZA'],
                        'esfera_a': df['ESFERA_A'], 'cnpj_man': df['CNPJ_MAN'], 'cpf_cnpj': df['CPF_CNPJ']})
    return out


def le_oss(caminho):
    if not os.path.isfile(caminho):
        return pd.DataFrame(columns=OSS_COLS)
    return valida_oss(pd.read_csv(caminho, dtype=str, keep_default_na=False))


def le_duvidosos(caminho):
    if not os.path.isfile(caminho):
        return pd.DataFrame(columns=DUVIDOSOS_COLS)
    return valida_duvidosos(pd.read_csv(caminho, dtype=str, keep_default_na=False))


# ---- parts, candidates, coordinates -------------------------------------------------------------------------
def reduz_st(st, cnes_sih=None):
    """The part of one ST file (frame of le_st): motivo_oss of every row (motivos_oss, on the whole file, so that a
    maintainer anywhere in the file counts), then the hospital rows (filtra_hospitais), columns PARTE_COLS."""
    st = st.copy()
    st['motivo_oss'] = motivos_oss(st)
    return filtra_hospitais(st, cnes_sih)[PARTE_COLS]


def arquivos_st():
    """(file name STUUAAMM, path relative to the root) of the ST files of the download list, in its order."""
    return [(os.path.basename(rel)[:-4], rel) for _, rel in dl.arquivos('cnes_st')]


def caminho_parte(raiz, nome):
    return os.path.join(raiz, PARTES, nome + '.csv.gz')


def le_parte(caminho, colunas=None):
    return pd.read_csv(caminho, usecols=colunas, dtype=str, keep_default_na=False)


def filtro_sih(raiz, sem_sih=False):
    """The CNES of the SIH hospitals (volume_hospital_mes.csv.gz) as a sorted list, or None with --sem-sih. Without
    the file and without --sem-sih: FileNotFoundError."""
    if sem_sih:
        return None
    vol = os.path.join(raiz, VOLUME_MES)
    if not os.path.isfile(vol):
        raise FileNotFoundError('%s not found: run code/01_sih.py first, or --sem-sih to keep the hospitals by '
                                'TP_UNID only' % VOLUME_MES)
    return sorted(set(pd.read_csv(vol, usecols=['cnes'], dtype=str, keep_default_na=False)['cnes'].map(cnes7)))


def confere_filtro(raiz, cnes_sih):
    """Saves the filter of the parts (hospitais_partes/_filtro.txt: 'sih' and the CNES, or 'sem_sih') with the first
    part, and stops (ValueError) when a later call uses another one."""
    caminho = os.path.join(raiz, PARTES, FILTRO)
    texto = 'sem_sih\n' if cnes_sih is None else 'sih\n' + ''.join(c + '\n' for c in cnes_sih)
    if os.path.exists(caminho):
        with open(caminho, encoding='utf-8') as f:
            antes = f.read()
        if antes != texto:
            raise ValueError('the hospital filter differs from the one the ST parts were made with (%s): remove %s to '
                             'make them again' % (antes.split('\n', 1)[0] + ', %d CNES' % (antes.count('\n') - 1),
                                                  PARTES))
        return
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho + '.tmp', 'w', encoding='utf-8', newline='\n') as f:
        f.write(texto)
    os.replace(caminho + '.tmp', caminho)


def resumo_candidatos(c):
    """oss_candidatos rows (CANDIDATOS_COLS) from part rows with a motivo_oss: one per cnes, motivo, nat_jur and
    cnpj_man, with the state, TP_UNID and sphere of its last month, the first and last month and the months."""
    c = c.sort_values(['cnes', 'competencia']).rename(columns={'motivo_oss': 'motivo'})
    g = c.groupby(['cnes', 'motivo', 'nat_jur', 'cnpj_man'], sort=False)
    out = g.agg(uf=('uf', 'last'), tp_unid=('tp_unid', 'last'), esfera_a=('esfera_a', 'last'),
                primeiro=('competencia', 'min'), ultimo=('competencia', 'max'), meses=('competencia', 'size'))
    return out.reset_index()[CANDIDATOS_COLS].sort_values(['cnes', 'primeiro']).reset_index(drop=True)


def escreve_candidatos(raiz, nomes):
    """oss_candidatos.csv.gz from the parts `nomes`. Returns the frame."""
    colunas = ['cnes', 'competencia', 'uf', 'tp_unid', 'nat_jur', 'esfera_a', 'cnpj_man', 'motivo_oss']
    blocos = []
    for n in nomes:
        p = le_parte(caminho_parte(raiz, n), colunas)
        blocos.append(p[p['motivo_oss'] != ''])
    c = pd.concat(blocos, ignore_index=True) if blocos else pd.DataFrame(columns=colunas)
    out = resumo_candidatos(c)
    grava_csv(out, os.path.join(raiz, CANDIDATOS))
    return out


def grava_csv(df, caminho):
    """gzip CSV through a temporary file (as code/01_sih.py), so a cut call leaves no partial file."""
    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    tmp = caminho + '.tmp%d' % os.getpid()
    df.to_csv(tmp, index=False, compression={'method': 'gzip', 'mtime': 0})
    os.replace(tmp, caminho)


def cache_coordenadas(raiz, ano):
    """coordenadas_cnes_<ano>.csv.gz from the dump of `ano` (le_coordenadas_zip_completo), with its summary printed.
    Returns the frame."""
    full = le_coordenadas_zip_completo(os.path.join(raiz, 'data', 'raw', 'datasus', 'cnes_base',
                                                    'BASE_DE_DADOS_CNES_%s.ZIP' % ano))
    grava_csv(full, os.path.join(raiz, COORDENADAS % ano))
    n, ausentes, fora, ok = resumo_coordenadas(full)
    print('dump %s: %d rows read, %d with missing coordinate, %d dropped as zero or out of range, %d usable'
          % (ano, n, ausentes, fora, ok), flush=True)
    return full


def le_coordenadas(raiz, ano):
    return pd.read_csv(os.path.join(raiz, COORDENADAS % ano), dtype={'cnes': str, 'motivo': str},
                       keep_default_na=False, na_values={'lat': [''], 'lon': ['']})


def le_partes(raiz, nomes):
    """The parts `nomes` as one frame of categorical columns (PARTE_COLS; categories sorted), so that a national
    period (about a million hospital-months) is held compactly."""
    from pandas.api.types import union_categoricals
    pedacos = {c: [] for c in PARTE_COLS}
    for n in nomes:
        p = le_parte(caminho_parte(raiz, n))
        for c in PARTE_COLS:
            pedacos[c].append(pd.Categorical(p[c].to_numpy(dtype=object)))
    dados = {}
    for c in PARTE_COLS:
        dados[c] = (union_categoricals(pedacos[c], sort_categories=True) if pedacos[c]
                    else pd.Categorical(np.array([], dtype=object)))
        pedacos[c] = None
    return pd.DataFrame(dados)


def situacao(raiz):
    """(names of the parts written, names whose ST file is reported missing on the server, names whose ST file is
    not downloaded, the ST files present without a part)."""
    ausentes = dl.ausentes_registrados(raiz)
    feitas, nao_pub, faltam, a_fazer = [], [], [], []
    for nome, rel in arquivos_st():
        if os.path.exists(caminho_parte(raiz, nome)):
            feitas.append(nome)
        elif not os.path.exists(os.path.join(raiz, rel)):
            (nao_pub if rel in ausentes else faltam).append(nome)
        else:
            a_fazer.append((nome, os.path.join(raiz, rel)))
    return feitas, nao_pub, faltam, a_fazer


def executa(raiz=RAIZ, segundos=dl.SEGUNDOS, sem_sih=False, aceitar=False, relogio=time.monotonic):
    """One call without --classificar (module docstring, steps 1-3). Returns a dict: coordenadas (dumps cached now),
    dumps_faltam (ZIP not downloaded), feitas, ja_feitas, pendentes (parts left for time), nao_publicados,
    nao_baixados, candidatos ('escritos', 'em_dia', 'pendentes' or ''), tempo_esgotado."""
    inicio = relogio()
    r = {'coordenadas': [], 'dumps_faltam': [], 'feitas': [], 'ja_feitas': [], 'pendentes': [], 'nao_publicados': [],
         'nao_baixados': [], 'candidatos': '', 'tempo_esgotado': False}
    for f in os.listdir(os.path.join(raiz, PARTES)) if os.path.isdir(os.path.join(raiz, PARTES)) else []:
        if '.tmp' in f:
            try:
                os.remove(os.path.join(raiz, PARTES, f))
            except OSError:
                pass
    # 1. one coordinate dump, as the first step of a call
    for ano in DUMPS:
        if os.path.exists(os.path.join(raiz, COORDENADAS % ano)):
            continue
        if not os.path.exists(os.path.join(raiz, 'data', 'raw', 'datasus', 'cnes_base',
                                           'BASE_DE_DADOS_CNES_%s.ZIP' % ano)):
            r['dumps_faltam'].append(ano)
        elif r['coordenadas']:
            r['tempo_esgotado'] = True
        else:
            t0 = relogio()
            cache_coordenadas(raiz, ano)
            print('    (%.0f s)' % (relogio() - t0), flush=True)
            r['coordenadas'].append(ano)
    # 2. ST parts
    feitas, r['nao_publicados'], r['nao_baixados'], a_fazer = situacao(raiz)
    r['ja_feitas'] = feitas
    if a_fazer or feitas:
        cnes_sih = filtro_sih(raiz, sem_sih)
        confere_filtro(raiz, cnes_sih)
    if a_fazer:
        blast = dbc.compila_blast(os.path.join(raiz, 'build', 'blast'))
        maior = 0.0
        with tempfile.TemporaryDirectory(prefix='st_') as tmp:
            for i, (nome, caminho) in enumerate(a_fazer):
                if relogio() - inicio + maior >= segundos:
                    r['pendentes'] = [n for n, _ in a_fazer[i:]]
                    r['tempo_esgotado'] = True
                    break
                t0 = relogio()
                st = le_st(caminho, blast, tmp)
                st['cnes'] = st['cnes'].map(cnes7)
                parte = reduz_st(st, cnes_sih)
                grava_csv(parte, caminho_parte(raiz, nome))
                maior = max(maior, relogio() - t0)
                r['feitas'].append(nome)
                print('%s: %d establishments, %d hospital rows kept, %d OSS candidates (%.1f s)'
                      % (nome, len(st), len(parte), int((parte['motivo_oss'] != '').sum()), relogio() - t0),
                      flush=True)
                del st, parte
    # 3. candidates, once every part exists
    if not r['pendentes'] and not r['nao_baixados'] and (aceitar or not r['nao_publicados']):
        nomes = r['ja_feitas'] + r['feitas']
        destino = os.path.join(raiz, CANDIDATOS)
        recentes = max(os.path.getmtime(caminho_parte(raiz, n)) for n in nomes) if nomes else 0
        if os.path.exists(destino) and os.path.getmtime(destino) >= recentes:
            r['candidatos'] = 'em_dia'
        elif (r['feitas'] or r['coordenadas']) and \
                relogio() - inicio + SEGUNDOS_POR_PARTE_LIDA * len(nomes) >= segundos:
            r['candidatos'] = 'pendentes'
            r['tempo_esgotado'] = True
        else:
            c = escreve_candidatos(raiz, nomes)
            r['candidatos'] = 'escritos'
            print('OSS candidates: %d rows, %d hospitals (%s): %s' % (len(c), c['cnes'].nunique(),
                                                                     c['motivo'].value_counts().to_dict(),
                                                                     CANDIDATOS), flush=True)
    return r


def classificacao(raiz=RAIZ, aceitar=False):
    """hospitais_mes.csv.gz from the parts, the cached coordinates and the OSS list (--classificar). Stops
    (FileNotFoundError) when a part (but those of files reported missing on the server, with --aceitar-nao-publicados)
    or a coordinate file is missing. Prints the report."""
    feitas, nao_pub, faltam, a_fazer = situacao(raiz)
    pendentes = faltam + [n for n, _ in a_fazer] + ([] if aceitar else nao_pub)
    sem_coord = [a for a in DUMPS if not os.path.exists(os.path.join(raiz, COORDENADAS % a))]
    if pendentes or sem_coord:
        raise FileNotFoundError('the classification needs every ST part and both coordinate files; missing: %d parts '
                                '(first: %s)%s, coordinates %s; run without --classificar first'
                                % (len(pendentes), pendentes[:5], ' (some reported missing on the server: '
                                   '--aceitar-nao-publicados)' if nao_pub and not aceitar else '', sem_coord))
    with open(os.path.join(raiz, PARTES, FILTRO), encoding='utf-8') as f:
        com_sih = f.readline().strip() == 'sih'
    if com_sih:
        confere_filtro(raiz, filtro_sih(raiz))
    else:
        print('the ST parts were made with --sem-sih: hospitals by TP_UNID only')
    if nao_pub:
        print('ST files reported missing on the server, left out: %s' % ', '.join(nao_pub))
    oss = le_oss(os.path.join(raiz, OSS_LISTA))
    if not len(oss):
        print('WARNING: %s has no rows: no hospital-month is labelled oss' % OSS_LISTA)
    hm = le_partes(raiz, feitas)
    confere_unicidade(hm)
    duvidosos = le_duvidosos(os.path.join(raiz, OSS_DUVIDOSOS))
    hm = classifica(hm, oss, duvidosos)
    coords, invalidos = {}, {}
    for a in DUMPS:
        full = le_coordenadas(raiz, a)
        n, ausentes, fora, ok = resumo_coordenadas(full)
        print('dump %s: %d rows read, %d with missing coordinate, %d dropped as zero or out of range, %d usable'
              % (a, n, ausentes, fora, ok))
        coords[a] = full[full['motivo'] == ''][['cnes', 'lat', 'lon']].drop_duplicates('cnes')
        invalidos.update(dict.fromkeys(full.loc[full['motivo'] == 'zero_ou_fora', 'cnes'], 'zero_ou_fora'))
        del full
    hm = junta_coordenadas(hm, coords['202506'], coords['201706'], invalidos)
    saida = hm[SAIDA_COLS].sort_values(['cnes', 'competencia']).reset_index(drop=True)
    for c in SAIDA_COLS:
        if isinstance(saida[c].dtype, pd.CategoricalDtype):
            saida[c] = saida[c].astype(object)
    for c in ('oss_continuo', 'oss_duvida'):
        saida[c] = saida[c].map({True: 'S', False: 'N'})
    grava_csv(saida, os.path.join(raiz, SAIDA))
    del saida
    # ---- report -------------------------------------------------------------------------------------------------
    rel = pd.DataFrame({c: hm[c].to_numpy(dtype=object) for c in ['cnes', 'competencia', 'tipo', 'nat_jur',
                                                                    'natureza', 'nat_jur_origem', 'fonte_coord',
                                                                    'motivo_sem_coord', 'tp_unid']})
    rel['ano'] = rel['competencia'].str[:4]
    print('hospital-months by year and type:')
    print(pd.crosstab(rel['ano'], rel['tipo']).to_string())
    print('OSS checks, hospital-months by year: strict OSS (by instrument), continuous until a documented end, '
          'doubtful:')
    print(pd.DataFrame({'contrato_gestao': (hm['oss_instrumento'] == 'contrato_gestao').to_numpy(),
                        'termo_colaboracao': (hm['oss_instrumento'] == 'termo_colaboracao').to_numpy(),
                        'continuo': hm['oss_continuo'].to_numpy(dtype=bool),
                        'duvida': hm['oss_duvida'].to_numpy(dtype=bool)}).groupby(rel['ano'].to_numpy()).sum()
          .to_string())
    indef = rel['tipo'] == 'indefinido'
    print('indefinido (natural persons, international, blank/invalid legal nature): %d hospital-months, %d hospitals'
          % (indef.sum(), rel.loc[indef, 'cnes'].nunique()))
    u = rel.drop_duplicates('cnes')
    print('hospitals without coordinates: %d of %d' % ((u['fonte_coord'] == '').sum(), len(u)))
    print(u['fonte_coord'].replace('', 'sem').value_counts().to_string())
    print('hospitals without coordinates, by reason:')
    print(u.loc[u['fonte_coord'] == '', 'motivo_sem_coord'].value_counts().to_string())
    print('legal-nature origin of the type (hospital-months):')
    print(rel['nat_jur_origem'].value_counts().to_string())
    fb = rel[rel['nat_jur_origem'] != 'nat_jur']
    print('months where NAT_JUR was blank or invalid (NATUREZA fallback or indefinido), by NAT_JUR and NATUREZA:')
    print(fb.groupby(['nat_jur_origem', 'nat_jur', 'natureza']).size().to_string())
    print('OSS list: %d rows, %d hospital-months labelled oss, %d listed CNES not among the hospitals'
          % (len(oss), int((rel['tipo'] == 'oss').sum()), len(set(oss['cnes'].map(cnes7)) - set(rel['cnes']))))
    vol = os.path.join(raiz, VOLUME_MES)
    if os.path.isfile(vol):
        cnes_sih = set(pd.read_csv(vol, usecols=['cnes'], dtype=str, keep_default_na=False)['cnes'].map(cnes7))
        vistos_hosp = set(rel.loc[rel['tp_unid'].isin(TP_UNID_HOSPITAL), 'cnes'])
        faltam_sih = cnes_sih - vistos_hosp
        print('SIH hospitals without hospital TP_UNID in any ST month: %d of %d (of these, absent from ST: %d)'
              % (len(faltam_sih), len(cnes_sih), len(faltam_sih - set(rel['cnes']))))
    else:
        print('%s not found: filter by TP_UNID only' % VOLUME_MES)
    print('written: %s (%d rows)' % (os.path.join(raiz, SAIDA), len(rel)))
    return hm


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', default=RAIZ)
    ap.add_argument('--segundos', type=float, default=dl.SEGUNDOS, help='time budget of the call (default 90 s)')
    ap.add_argument('--sem-sih', action='store_true', help='keep hospitals by TP_UNID only (no SIH volume file)')
    ap.add_argument('--aceitar-nao-publicados', action='store_true',
                    help='leave out the ST files that 00_download reported missing on the server')
    ap.add_argument('--classificar', action='store_true',
                    help='only the classification (after the OSS list is built from the candidates)')
    a = ap.parse_args(argv)
    if a.classificar:
        classificacao(a.raiz, a.aceitar_nao_publicados)
        return 0
    r = executa(a.raiz, a.segundos, a.sem_sih, a.aceitar_nao_publicados)
    print('coordinates cached now: %s; dumps not downloaded: %s' % (r['coordenadas'], r['dumps_faltam']))
    print('ST parts: %d done now, %d already done, %d left (time), %d files missing (not downloaded), %d reported '
          'missing on the server; OSS candidates: %s' % (len(r['feitas']), len(r['ja_feitas']), len(r['pendentes']),
                                                         len(r['nao_baixados']), len(r['nao_publicados']),
                                                         r['candidatos'] or 'waiting for the parts'))
    if r['tempo_esgotado']:
        print('%d parts left; coordinates or candidates left: run again' % len(r['pendentes']))
        return 2
    if r['nao_baixados'] or r['dumps_faltam']:
        raise FileNotFoundError('%d ST files missing (first: %s), dumps missing: %s: download them '
                                '(code/00_download.py cnes_st, cnes_base)'
                                % (len(r['nao_baixados']), r['nao_baixados'][:5], r['dumps_faltam']))
    if r['nao_publicados'] and not a.aceitar_nao_publicados:
        raise FileNotFoundError('ST files reported missing on the server (%s): use --aceitar-nao-publicados to go on '
                                'without them' % ', '.join(r['nao_publicados']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
