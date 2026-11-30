"""Hospital resources by year (June): beds, total and SUS, from the CNES bed files (LT), and the weekly hours of
physicians, nurses and nursing technicians and assistants from the CNES professional files (PF). The personal
identifiers of the PF files (CPF_PROF, CPFUNICO, CNS_PROF, NOMEPROF, REGISTRO) are never read.

Reads data/raw/datasus/cnes/PF/PF{UF}{AA}06.dbc and data/raw/datasus/cnes/LT/LT{UF}{AA}06.dbc (code/00_download.py,
groups cnes_pf and cnes_lt: June of 2015-2025, 27 states) through code/dbc.py, one part (state, year) at a time, and
writes
  data/derived/recursos_partes/recursos_{UF}_{ano}.csv.gz  one per part, as it is done (the resume points);
  data/derived/recursos.csv.gz  the parts joined, once every part is done: one row per hospital and year,
      cnes, ano, uf, leitos_exist, leitos_sus, fatia_sus, horas_hosp_medico, horas_hosp_enfermeiro, horas_hosp_tecnico,
      horas_amb_medico, horas_amb_enfermeiro, horas_amb_tecnico, horas_outr_medico, horas_outr_enfermeiro,
      horas_outr_tecnico (SAIDA_COLS; gzip CSV).

Rules (pap/implementation_notes.md, entry of 30/11/2026, power and resource inputs):
  * Hospitals: the CNES with at least one existing bed (leitos_exist > 0) in the LT file of that June; uf and ano
    from the file name.
  * Beds (LT): leitos_exist is the sum of QT_EXIST and leitos_sus the sum of QT_SUS over the CNES's rows (one row per
    bed type); fatia_sus = leitos_sus / leitos_exist (NaN without beds, which does not occur among the hospitals).
  * Hours (PF): each row is one bond of a professional with an establishment; the hours of a category in a hospital
    are the sum over its rows. Category by the first four characters of the CBO (six-character occupation code):
    physicians 2251, 2252, 2253 (medico); nurses 2235 (enfermeiro); nursing technicians and assistants 3222
    (tecnico); any other CBO is not counted. Three measures, each the PF field of the same name: HORAHOSP (hosp,
    hospital hours, the main measure), HORA_AMB (amb, outpatient hours) and HORAOUTR (outr, other hours). Unit: hours
    per week, whole numbers (the weekly workload, carga horaria semanal, of the CNES form; source and status in the
    notes). A hospital without a PF row of a category has 0 hours of it.
  * Values: blank counts and hours are 0; a value that is not a number counts as 0 and is reported; rows with a blank
    CNES are left out. A COMPETEN value (when the file has the field) other than the file's AAAA06 stops the run;
    blanks are ignored.
  * The run prints, per part, the bonds read, by category, the bonds of CBO family 2231 (not counted) and the values
    that were not numbers.

Time and memory (run on the author's computer: 3 GB of memory, Python 3.10, pandas 2.3). The run stops before a part
that would not finish within --segundos (judged from the longest part so far) and the next call resumes from the
parts already written; a part is written to a temporary name and renamed when complete, so one part must fit within
a call's time limit (about 10 s for 1.5 million PF records here, decompression not included). The decompressed DBF
goes to a temporary directory outside the repository and is removed after reading. dbc.le_dbf is called for one field
at a time and each field is stored compactly before the next is read (a text field of 1.5 million values takes about
150 MB as Python strings on pandas 2.3, the record array 360 MB).

Usage (repository root): python code/09_recursos.py [--raiz DIR] [--segundos 90] [--ufs AC AL ...]
  [--anos 2015 2016 ...] [--permitir-faltas]
  Exit status: 0 when every part is done and recursos.csv.gz is written; 2 when parts are left (time), with their
  number on the last line. A part whose PF or LT file is missing stops the join (FileNotFoundError) unless
  --permitir-faltas, which joins the parts present.
"""
import argparse
import importlib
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
sih = importlib.import_module('01_sih')
hosp = importlib.import_module('02_hospitais')

ANOS = list(dl.ANOS)
UFS = list(dl.UFS)
SAIDA = 'data/derived/recursos.csv.gz'
PARTES = 'data/derived/recursos_partes'

IDENTIFICADORES = ('CPF_PROF', 'CPFUNICO', 'CNS_PROF', 'NOMEPROF', 'REGISTRO')   # never read
MEDIDAS = {'hosp': 'HORAHOSP', 'amb': 'HORA_AMB', 'outr': 'HORAOUTR'}
PF_CAMPOS = ['CNES', 'CBO'] + list(MEDIDAS.values())
LT_CAMPOS = ['CNES', 'QT_EXIST', 'QT_SUS']
NUMERICOS = list(MEDIDAS.values()) + ['QT_EXIST', 'QT_SUS']
COMPETENCIA = 'COMPETEN'
# CBO families (first four characters of the code), CBO 2002 as used by CNES.
CATEGORIAS = {'medico': ('2251', '2252', '2253'), 'enfermeiro': ('2235',), 'tecnico': ('3222',)}
CBO_ANTIGO = '2231'          # reported only (see the notes)
HORAS_COLS = ['horas_%s_%s' % (m, c) for m in MEDIDAS for c in CATEGORIAS]
SAIDA_COLS = ['cnes', 'ano', 'uf', 'leitos_exist', 'leitos_sus', 'fatia_sus'] + HORAS_COLS


# ------------------------------------------------------------------ pure functions
def numero(s):
    """Floats of a field of counts or hours: numeric values as they are; text blank -> 0, text that is not a number
    -> NaN."""
    s = pd.Series(s)
    if pd.api.types.is_numeric_dtype(s):
        return s.to_numpy(dtype=float)
    s = s.astype(object)
    v = np.array(pd.to_numeric(s, errors='coerce'), dtype=float)
    v[(s == '').to_numpy()] = 0.0
    return v


def familia(cbo):
    """The CBO family of each code: its first four characters ('' when missing), computed once per distinct value."""
    cod, valores = pd.factorize(pd.Series(cbo))
    return np.array([str(v).strip()[:4] for v in valores] + [''], dtype=object)[cod]


def categoria(cbo):
    """Index in CATEGORIAS of each CBO code (by its family, the first four characters), -1 for any other code or a
    missing one."""
    cod, valores = pd.factorize(familia(cbo))
    nomes = list(CATEGORIAS)
    idx = [next((i for i, c in enumerate(nomes) if v in CATEGORIAS[c]), -1) for v in valores]
    return np.array(idx + [-1], dtype=np.int8)[cod]


def _por_cnes(cnes, colunas):
    """Sums of the float arrays `colunas` (name -> array; NaN counts as 0) by CNES (7 characters), one row per CNES;
    rows with a blank or missing CNES are left out."""
    cod, valores = pd.factorize(pd.Series(cnes))
    ok = cod >= 0
    out = {'cnes': [hosp.cnes7(v) for v in valores]}
    for nome, v in colunas.items():
        out[nome] = np.bincount(cod[ok], weights=np.nan_to_num(v[ok]), minlength=len(valores))
    out = pd.DataFrame(out)
    return out[out['cnes'] != ''].groupby('cnes', sort=False, as_index=False).sum()


def horas(pf):
    """Weekly hours by CNES, measure and category (HORAS_COLS) from PF rows (columns CNES, CBO, HORAHOSP, HORA_AMB,
    HORAOUTR; text or numbers): the sum over the bonds of each category; CBOs of no category are left out."""
    cat = categoria(pf['CBO'])
    m = cat >= 0
    cnes = pd.Series(pf['CNES'])[m]
    colunas = {}
    for medida, campo in MEDIDAS.items():
        v = numero(pf[campo])[m]
        for j, c in enumerate(CATEGORIAS):
            colunas['horas_%s_%s' % (medida, c)] = np.where(cat[m] == j, v, 0.0)
    return _por_cnes(cnes, colunas)[['cnes'] + HORAS_COLS]


def leitos(lt):
    """Beds by CNES from LT rows (columns CNES, QT_EXIST, QT_SUS): leitos_exist and leitos_sus summed over the bed
    rows, and fatia_sus = leitos_sus / leitos_exist (NaN without beds)."""
    r = _por_cnes(lt['CNES'], {'leitos_exist': numero(lt['QT_EXIST']), 'leitos_sus': numero(lt['QT_SUS'])})
    r['fatia_sus'] = r['leitos_sus'] / r['leitos_exist'].where(r['leitos_exist'] > 0)
    return r


def recursos(lei, hor, uf, ano):
    """Rows of the output (SAIDA_COLS) for one state and year: the CNES with leitos_exist > 0 in `lei` (leitos), their
    hours from `hor` (horas; 0 when absent), sorted by CNES."""
    r = lei[lei['leitos_exist'] > 0].merge(hor, on='cnes', how='left')
    r[HORAS_COLS] = r[HORAS_COLS].fillna(0)
    for c in HORAS_COLS + ['leitos_exist', 'leitos_sus']:
        r[c] = r[c].round().astype('int64')
    r['ano'] = int(ano)
    r['uf'] = uf
    return r[SAIDA_COLS].sort_values('cnes').reset_index(drop=True)


# ------------------------------------------------------------------ files
def le_campos(dbf, campos):
    """The fields `campos` of a DBF, read one at a time (dbc.le_dbf) and stored compactly before the next is read:
    counts and hours (NUMERICOS) as floats (numero), codes as categoricals."""
    saida = {}
    for c in campos:
        s = dbc.le_dbf(dbf, [c])[c]
        saida[c] = numero(s) if c in NUMERICOS else pd.Categorical(s)
        del s
    return pd.DataFrame(saida)


def le_arquivo(caminho, campos, competencia, blast, tmpdir):
    """The fields `campos` of a .dbc file (le_campos), after checking that they exist (KeyError naming the file) and
    that COMPETEN, when the file has it, is `competencia` (ValueError otherwise; blanks ignored)."""
    nome = os.path.basename(caminho)
    dbf = os.path.join(tmpdir, nome[:-4] + '.dbf')
    dbc.dbc_para_dbf(caminho, dbf, blast)
    try:
        presentes = dbc.nomes_dbf(dbf)
        faltam = [c for c in campos if c not in presentes]
        if faltam:
            raise KeyError('%s: fields missing: %s' % (nome, faltam))
        if COMPETENCIA in presentes:
            outras = set(dbc.le_dbf(dbf, [COMPETENCIA])[COMPETENCIA].unique()) - {'', competencia}
            if outras:
                raise ValueError('%s: COMPETEN %s, expected %s' % (nome, sorted(outras)[:5], competencia))
        return le_campos(dbf, campos)
    finally:
        if os.path.exists(dbf):
            os.remove(dbf)


def partes(raiz, ufs=UFS, anos=ANOS):
    """(uf, ano, PF path, LT path, part path) of every part, in the order of code/00_download.py's lists."""
    pf = {(m.group(1), 2000 + int(m.group(2))): os.path.join(raiz, rel) for _, rel in dl.arquivos('cnes_pf')
          for m in [re.search(r'PF([A-Z]{2})(\d{2})06\.dbc$', rel)]}
    lt = {(m.group(1), 2000 + int(m.group(2))): os.path.join(raiz, rel) for _, rel in dl.arquivos('cnes_lt')
          for m in [re.search(r'LT([A-Z]{2})(\d{2})06\.dbc$', rel)]}
    return [(uf, ano, pf[(uf, ano)], lt[(uf, ano)], os.path.join(raiz, PARTES, 'recursos_%s_%d.csv.gz' % (uf, ano)))
            for (uf, ano) in pf if uf in ufs and ano in anos]


def processa_parte(uf, ano, pf, lt, blast, tmpdir):
    """One part: (rows of the output, report dict) from the PF and LT files of a state and year."""
    competencia = '%d06' % ano
    lei = leitos(le_arquivo(lt, LT_CAMPOS, competencia, blast, tmpdir))
    p = le_arquivo(pf, PF_CAMPOS, competencia, blast, tmpdir)
    cat = categoria(p['CBO'])
    rel = {'vinculos': len(p), 'cbo_%s' % CBO_ANTIGO: int((familia(p['CBO']) == CBO_ANTIGO).sum()),
           'nao_numericos': int(sum(np.isnan(p[c].to_numpy()).sum() for c in MEDIDAS.values()))}
    for j, c in enumerate(CATEGORIAS):
        rel[c] = int((cat == j).sum())
    hor = horas(p)
    del p, cat
    r = recursos(lei, hor, uf, ano)
    rel['hospitais'] = len(r)
    return r, rel


def executa(raiz=RAIZ, segundos=dl.SEGUNDOS, ufs=UFS, anos=ANOS, relogio=time.monotonic):
    """Processes the parts not yet written, in order, until the next one would not end within `segundos` (judged from
    the longest part so far). Returns a dict of lists of (uf, ano): feitas (now), ja_feitas, pendentes (time) and
    faltam (PF or LT file missing)."""
    inicio = relogio()
    r = {'feitas': [], 'ja_feitas': [], 'pendentes': [], 'faltam': []}
    a_fazer = []
    for uf, ano, pf, lt, destino in partes(raiz, ufs, anos):
        if os.path.exists(destino):
            r['ja_feitas'].append((uf, ano))
        elif not (os.path.exists(pf) and os.path.exists(lt)):
            r['faltam'].append((uf, ano))
        else:
            a_fazer.append((uf, ano, pf, lt, destino))
    if not a_fazer:
        return r
    blast = dbc.compila_blast(os.path.join(raiz, 'build', 'blast'))
    maior = 0.0
    with tempfile.TemporaryDirectory(prefix='recursos_') as tmp:
        for i, (uf, ano, pf, lt, destino) in enumerate(a_fazer):
            if relogio() - inicio + maior >= segundos:
                r['pendentes'] += [(u, a) for u, a, _, _, _ in a_fazer[i:]]
                break
            t0 = relogio()
            parte, rel = processa_parte(uf, ano, pf, lt, blast, tmp)
            sih.grava_csv(parte, destino)
            maior = max(maior, relogio() - t0)
            r['feitas'].append((uf, ano))
            print('%s %d: %d bonds (%s), CBO family %s (not counted) %d, hour values not numbers %d; %d hospitals '
                  '(%.0f s)' % (uf, ano, rel['vinculos'], ', '.join('%s %d' % (c, rel[c]) for c in CATEGORIAS),
                                CBO_ANTIGO, rel['cbo_%s' % CBO_ANTIGO], rel['nao_numericos'], rel['hospitais'],
                                relogio() - t0), flush=True)
    return r


def junta(raiz=RAIZ, ufs=UFS, anos=ANOS):
    """Joins the parts of the states and years written into SAIDA (one row per hospital and year, sorted by year,
    state and CNES); a (cnes, ano) pair in more than one row stops the join (ValueError). Returns the frame."""
    lidas = [pd.read_csv(p, dtype={'cnes': str, 'uf': str}) for _, _, _, _, p in partes(raiz, ufs, anos)
             if os.path.exists(p)]
    out = (pd.concat(lidas, ignore_index=True) if lidas else pd.DataFrame(columns=SAIDA_COLS))[SAIDA_COLS]
    dup = out[out.duplicated(['cnes', 'ano'], keep=False)]
    if len(dup):
        pares = dup[['cnes', 'ano', 'uf']].head(20).itertuples(index=False)
        raise ValueError('%d (cnes, ano) pairs in more than one state file (first 20): %s'
                         % (dup[['cnes', 'ano']].drop_duplicates().shape[0], ', '.join('%s/%d %s' % t for t in pares)))
    out = out.sort_values(['ano', 'uf', 'cnes']).reset_index(drop=True)
    sih.grava_csv(out, os.path.join(raiz, SAIDA))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', default=RAIZ)
    ap.add_argument('--segundos', type=float, default=dl.SEGUNDOS, help='time budget of the call (default 90 s)')
    ap.add_argument('--ufs', nargs='*', default=UFS)
    ap.add_argument('--anos', type=int, nargs='*', default=ANOS)
    ap.add_argument('--permitir-faltas', action='store_true', help='join the parts present when files are missing')
    a = ap.parse_args(argv)
    r = executa(a.raiz, a.segundos, a.ufs, a.anos)
    print('parts: %d done now, %d already done, %d missing files, %d left'
          % (len(r['feitas']), len(r['ja_feitas']), len(r['faltam']), len(r['pendentes'])))
    if r['pendentes']:
        print('%d parts left: run again' % len(r['pendentes']))
        return 2
    if r['faltam'] and not a.permitir_faltas:
        raise FileNotFoundError('PF or LT file missing for %d parts (first: %s); download them or use '
                                '--permitir-faltas' % (len(r['faltam']), r['faltam'][:5]))
    out = junta(a.raiz, a.ufs, a.anos)
    print('hospitals by year (beds > 0), beds, SUS beds, and hospitals without hospital hours of physicians:')
    t = out.groupby('ano').agg(hospitais=('cnes', 'size'), leitos=('leitos_exist', 'sum'),
                               leitos_sus=('leitos_sus', 'sum'),
                               sem_medico=('horas_hosp_medico', lambda h: int((h == 0).sum())))
    print(t.to_string())
    print('written: %s (%d rows)' % (os.path.join(a.raiz, SAIDA), len(out)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
