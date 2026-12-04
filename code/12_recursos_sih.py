"""SUS admissions, deaths, patient-days and value paid per hospital and year, over all diagnoses: the SIH denominators
of the resource comparison (pre-analysis plan, Section 10). It reads outcome fields (MORTE, DIAS_PERM, VAL_TOT): on
real data it runs only at the Phase 2 plan's Task 9, after the author's go-ahead.

Reads data/raw/datasus/sih/RD{UF}{AA}{MM}.dbc (the list of code/01_sih.py, esperados: processing months 01/2015 to
06/2026, 27 states) through code/dbc.py, one file at a time and only the fields N_AIH, IDENT, CNES, DT_INTER, MORTE,
DIAS_PERM and VAL_TOT (CAMPOS), the competence being the file's (AAAAMM of its name), and writes
  data/derived/sih/recursos_sih_partes/<run>/RD{UF}{AA}{MM}.csv.gz  one part per RD file (the resume points): the
      file's sums by hospital and year of admission (columns of the output), with its counts beside it
      (RD{UF}{AA}{MM}.json, written first). Both go through temporary names and the .csv.gz is renamed last, so a
      part counts as done only when it exists and a cut call leaves no partial part (its temporary files are removed
      by the next call), as 01_sih's parts. <run> is the start of the SHA-256 of the code (CODIGO: every file of code/
      that importing this script loads), as code/06_amostra.py names its run folders: parts made by other code are
      never reused, and the folders of other runs are removed. The raw files are not part of it (16 GB; their
      checksums are in DATA_SHA256SUMS.txt).
  data/derived/sih/recursos_sih.csv.gz  cnes, ano, internacoes, obitos, obitos_1, dias, valor (SAIDA_COLS): the parts
      summed by hospital and year (ano: the year of admission for IDENT 1 records, the year billed, that of the
      competence, for IDENT 5 records; rules below), sorted by cnes and ano; one row per hospital and year with at
      least one SUS AIH of IDENT 1 or 5 (internacoes may be 0 where the year has long-stay records only); written
      only when every RD file of the list has its part, when its estimated time fits in the time left or as the
      first step of a call, and again when a part is newer than it.

Rules (pap/implementation_notes.md, entries of 03/12/2026; the long-stay rule is the final review's M6 ruling):
  * The records read are those of IDENT 1 (01_sih.IDENT_NORMAL, an admission) and IDENT 5 (IDENT_LONGA, a long-stay
    AIH, which continues an admission and carries its own days, value and closing outcome) whose N_AIH is all
    digits; as in 01_sih, a row with a blank or non-digit number is dropped and counted. All ages, all diagnoses,
    any admission type. IDENT 3 and 4 are not read.
  * Within a file, an N_AIH that repeats within one IDENT is kept once, from the later competence and, among rows of
    one competence, the last (01_sih.mantidos); every row of a file has the file's competence, so it is the last row
    of the id. The number removed is printed per part and in total. AIH numbers are not deduplicated across files
    (the notes say why), and an IDENT 1 and an IDENT 5 record of one number are both kept.
  * cnes: CNES, all digits, zero-padded to 7 characters; any other value (blank included) is dropped and counted.
  * ano: for an IDENT 1 record, the year of its DT_INTER read as a date AAAAMMDD, as code/06_amostra.py reads it for
    the analysis population (a value that is not a date is dropped and counted, data_invalida); for an IDENT 5
    record, the year of its competence (the file's AAAAMM), since its DT_INTER is the date of the original admission,
    which may be years earlier (ruling of 03/12/2026, after the first real call: in RDSP1506, 6,603 of 9,413 IDENT 5
    records had a DT_INTER outside 2015-2025). Years outside 2015-2025 (01_sih.ANOS) are left out and counted for
    each IDENT (fora_do_periodo_1, fora_do_periodo_5).
  * internacoes: the IDENT 1 records (the admissions); obitos_1: those of them with MORTE '1' (any other value is
    not a death), the deaths of the admissions, from which code/13_recursos.py takes the survivors (internacoes -
    obitos_1; ruling of 03/12/2026). Over every SUS AIH of the hospital, IDENT 1 and IDENT 5 records alike (PAP
    Section 10 asks for the patient-days and the value paid of every SUS admission, and a long-stay continuation
    carries its own days, value and closing outcome): obitos, the records with MORTE '1' (information: it adds the
    deaths closing long-stay records, which are not admissions of the year); dias, the sum of DIAS_PERM, rounded to
    whole days; valor, the sum of VAL_TOT in reais, summed in cents and written with two decimals. A DIAS_PERM or
    VAL_TOT that is not a finite number counts as 0; how many, per field, is printed per part and in total.
  The run prints, per part, the records read, the IDENT 1 and IDENT 5 records, the rows dropped by each rule (the
  invalid dates, IDENT 1 only, and the years outside the period for each IDENT), the admissions and long-stay records
  counted and the values that were not numbers; and, when the output is written, the same counts summed over the
  parts and the admissions by year of admission. It prints no sum of deaths, days or value.

Time and memory (the author's computer: 3 GB of memory, Python 3.10, pandas 2.3): only the seven fields are decoded
(code/dbc.py maps the records and decodes each distinct value once); measurements in the notes. The call stops
before a part that would not end within --segundos, judged from the longest part so far, as code/01_sih.py.

Usage (repository root): python code/12_recursos_sih.py [--raiz DIR] [--segundos 90] [--ufs GO DF ...]
  [--anos 2015 2016 ...]
  --ufs and --anos (processing years) choose the RD files read in this call; the output always covers every file.
  Exit status: 0 when the output is written (or already up to date); 2 when parts are left (time, or files not chosen
  by --ufs/--anos) or the output did not fit in the time left: run again. A missing RD file stops the run
  (FileNotFoundError, listing it) once the other parts are done.
"""
import argparse
import glob
import gzip
import hashlib
import importlib
import io
import json
import os
import shutil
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

ANOS = list(sih.ANOS)                                             # years of admission, 2015-2025
SAIDA = os.path.join(sih.PASTA, 'recursos_sih.csv.gz')
PARTES = os.path.join(sih.PASTA, 'recursos_sih_partes')
# every file of code/ that importing this script loads (tests/test_recursos_sih.py checks the list in a fresh
# process): a change in any of them makes a new run folder, and every part is made again
CODIGO = [os.path.join(AQUI, f) for f in ('00_download.py', '01_sih.py', '12_recursos_sih.py', 'dbc.py')]
CAMPOS = ['N_AIH', 'IDENT', 'CNES', 'DT_INTER', 'MORTE', 'DIAS_PERM', 'VAL_TOT']
MORTE_SIM = '1'
IDENT_LONGA = '5'                 # long stay (01_sih: 1 normal; 3 continuation; 4 civil registry; 5 long stay)
IDENTS = (sih.IDENT_NORMAL, IDENT_LONGA)
SAIDA_COLS = ['cnes', 'ano', 'internacoes', 'obitos', 'obitos_1', 'dias', 'valor']
SOMAS = ['internacoes', 'obitos', 'obitos_1', 'dias', 'centavos']    # summed by hospital and year (valor in cents)
CONTAGENS = ('registros', 'ident1', 'ident5', 'sem_id', 'duplicadas', 'cnes_invalido', 'data_invalida',
             'fora_do_periodo_1', 'fora_do_periodo_5', 'internacoes', 'longa_permanencia', 'hospital_anos',
             'dias_nao_numericos', 'valor_nao_numericos')
# Estimated time of the assembly per part: 5 ms, the allowance of code/02_hospitais.py for reading a part file (the
# cloud took about 0.4 ms a part, 1.5 s for 3,726 synthetic parts with the writing; notes).
SEGUNDOS_POR_PARTE_JUNTA = 0.005


# ---- pure functions ---------------------------------------------------------------------------------------------
def _por_valor(s, f):
    """f (a function of a pandas Series of distinct values, returning an array) applied to each distinct value of
    the text column `s` and mapped back to its rows; NaN for a missing value."""
    cod, valores = pd.factorize(pd.Series(s, dtype=object))
    v = np.asarray(f(pd.Series(valores, dtype=object)), dtype=float)
    return np.append(v, np.nan)[cod]


def numero(s):
    """Floats of a text column; NaN where the text is not a finite number (blank included)."""
    def converte(u):
        v = np.array(pd.to_numeric(u, errors='coerce'), dtype=float)
        v[~np.isfinite(v)] = np.nan
        return v
    return _por_valor(s, converte)


def ano_internacao(s):
    """The year of each DT_INTER (text AAAAMMDD, read as in code/06_amostra.py); NaN when it is not a date."""
    return _por_valor(s, lambda u: pd.to_datetime(u, format='%Y%m%d', errors='coerce').dt.year)


def agrega(raw, competencia, anos=ANOS):
    """Sums of one RD file by hospital and year (module docstring, rules). `raw` is a frame of stripped strings with
    the fields CAMPOS; `competencia` the processing competence AAAAMM of its rows (one number: the file's; or one per
    row). Returns (frame of SAIDA_COLS, sorted by cnes and ano, `valor` in reais; counts: dict of CONTAGENS)."""
    faltam = [c for c in CAMPOS if c not in raw.columns]
    if faltam:
        raise KeyError('RD fields missing: %s' % faltam)
    conta = dict.fromkeys(CONTAGENS, 0)
    conta['registros'] = len(raw)
    comp = np.broadcast_to(np.asarray(competencia, dtype='int64'), (len(raw),))
    m = raw['IDENT'].isin(IDENTS).to_numpy(dtype=bool)
    r, comp = raw[m], comp[m]
    conta['ident1'] = int((r['IDENT'] == sih.IDENT_NORMAL).sum())
    conta['ident5'] = int((r['IDENT'] == IDENT_LONGA).sum())
    m = r['N_AIH'].astype(str).str.fullmatch(r'\d+').to_numpy(dtype=bool)
    conta['sem_id'] = int((~m).sum())
    r, comp = r[m], comp[m]
    fica = np.ones(len(r), dtype=bool)
    ident = r['IDENT'].to_numpy(dtype=object)
    for i in IDENTS:                                              # duplicates within one IDENT
        s = ident == i
        fica[s] = sih.mantidos(pd.to_numeric(r['N_AIH'][s]).to_numpy(dtype='int64'), comp[s])
    conta['duplicadas'] = int((~fica).sum())
    r, comp = r[fica], comp[fica]
    cnes = r['CNES'].astype(str).str.strip()
    ok_cnes = cnes.str.fullmatch(r'\d+').to_numpy(dtype=bool)
    longa = (r['IDENT'] == IDENT_LONGA).to_numpy(dtype=bool)
    ano = ano_internacao(r['DT_INTER'])                           # IDENT 1: the year of admission
    ano[longa] = comp[longa] // 100                               # IDENT 5: the year of the competence
    fora = ~np.isin(ano, anos)
    sai = {'cnes_invalido': ~ok_cnes, 'data_invalida': np.isnan(ano), 'fora_do_periodo_1': fora & ~longa,
           'fora_do_periodo_5': fora & longa}
    fica = np.ones(len(r), dtype=bool)
    for motivo, s in sai.items():                                 # each row counted at its first reason
        conta[motivo] = int((fica & s).sum())
        fica &= ~s
    dias = numero(r['DIAS_PERM'])[fica]
    centavos = np.round(numero(r['VAL_TOT'])[fica] * 100)
    conta['dias_nao_numericos'] = int(np.isnan(dias).sum())
    conta['valor_nao_numericos'] = int(np.isnan(centavos).sum())
    normal = (r['IDENT'] == sih.IDENT_NORMAL).to_numpy(dtype=bool)[fica]
    morte = r['MORTE'].to_numpy(dtype=object)[fica] == MORTE_SIM
    g = pd.DataFrame({'cnes': cnes.to_numpy(dtype=object)[fica], 'ano': ano[fica].astype('int64'),
                      'internacoes': normal.astype('int64'),
                      'obitos': morte.astype('int64'), 'obitos_1': (morte & normal).astype('int64'),
                      'dias': np.nan_to_num(dias), 'centavos': np.nan_to_num(centavos).astype('int64')})
    g['cnes'] = g['cnes'].astype(str).str.zfill(7)
    out = g.groupby(['cnes', 'ano'], as_index=False, sort=True)[SOMAS].sum()
    conta['internacoes'] = int(normal.sum())
    conta['longa_permanencia'] = int((~normal).sum())
    conta['hospital_anos'] = len(out)
    return _de_centavos(out), conta


def _de_centavos(g):
    """Frame of SAIDA_COLS from sums with `centavos`: dias rounded to whole days, valor = centavos / 100."""
    out = pd.DataFrame({'cnes': g['cnes'].astype(str).to_numpy(dtype=object),
                        'ano': g['ano'].to_numpy(dtype='int64'),
                        'internacoes': g['internacoes'].to_numpy(dtype='int64'),
                        'obitos': g['obitos'].to_numpy(dtype='int64'),
                        'obitos_1': g['obitos_1'].to_numpy(dtype='int64'),
                        'dias': np.round(g['dias'].to_numpy(dtype=float)).astype('int64'),
                        'valor': g['centavos'].to_numpy(dtype='int64') / 100})
    return out[SAIDA_COLS]


def _texto(df):
    """The frame as written: valor with two decimals (exact: it comes from whole cents)."""
    return df.assign(valor=['%.2f' % v for v in df['valor'].to_numpy(dtype=float)])


# ---- files ------------------------------------------------------------------------------------------------------
def impressao(caminhos):
    """The first 16 hex digits of the SHA-256 of the files `caminhos` (names and contents, in order), as
    code/06_amostra.py's: the identity of the code, which names the run folder of the parts."""
    h = hashlib.sha256()
    for c in caminhos:
        h.update(os.path.basename(c).encode('utf-8') + b'\0')
        with open(c, 'rb') as f:
            for bloco in iter(lambda: f.read(1 << 20), b''):
                h.update(bloco)
    return h.hexdigest()[:16]


def pasta_partes(raiz):
    """<raiz>/PARTES/<impressao(CODIGO)>, created if needed; the folders of other runs under PARTES are removed (as
    code/06_amostra.py's pasta_partes)."""
    base = os.path.join(raiz, PARTES)
    nome = impressao(CODIGO)
    if os.path.isdir(base):
        for d in os.listdir(base):
            if d != nome and os.path.isdir(os.path.join(base, d)):
                shutil.rmtree(os.path.join(base, d))
    os.makedirs(os.path.join(base, nome), exist_ok=True)
    return os.path.join(base, nome)


def parte(pasta, nome, extensao='.csv.gz'):
    """Path of a part file: the sums (.csv.gz) or the counts (.json) of RD file `nome`."""
    return os.path.join(pasta, nome + extensao)


def feita(pasta, nome):
    """A part is done when its .csv.gz exists (it is renamed last)."""
    return os.path.exists(parte(pasta, nome))


def processa_parte(caminho, nome, competencia, blast, tmpdir):
    """One RD file: (sums, counts) of agrega, from the fields CAMPOS of its DBF (decompressed into `tmpdir` and
    removed after reading; a field missing stops the run naming the file)."""
    dbf = os.path.join(tmpdir, nome + '.dbf')
    dbc.dbc_para_dbf(caminho, dbf, blast)
    try:
        presentes = dbc.nomes_dbf(dbf)
        faltam = [c for c in CAMPOS if c not in presentes]
        if faltam:
            raise KeyError('%s: RD fields missing: %s' % (os.path.basename(caminho), faltam))
        raw = dbc.le_dbf(dbf, CAMPOS)
    finally:
        if os.path.exists(dbf):
            os.remove(dbf)
    return agrega(raw, competencia)


def grava_parte(pasta, nome, soma, conta):
    """Writes the counts (.json), then the sums (.csv.gz), each to a temporary name renamed when complete: the part
    counts as done only when its .csv.gz is renamed (feita)."""
    destino = parte(pasta, nome, '.json')
    with open(sih._tmp(destino), 'w', encoding='utf-8') as f:
        json.dump(conta, f, sort_keys=True)
    os.replace(sih._tmp(destino), destino)
    sih.grava_csv(_texto(soma), parte(pasta, nome))


def junta(pasta, nomes):
    """The parts `nomes` summed by hospital and year of admission: (frame of SAIDA_COLS sorted by cnes and ano,
    counts summed over the parts). The parts' rows are read as bytes, joined and parsed once."""
    linhas = []
    total = dict.fromkeys(CONTAGENS, 0)
    for n in nomes:
        with gzip.open(parte(pasta, n), 'rb') as f:
            if f.readline().rstrip(b'\r\n') != ','.join(SAIDA_COLS).encode('ascii'):
                raise ValueError('part %s: columns are not %s' % (n, SAIDA_COLS))
            linhas.append(f.read())
        with open(parte(pasta, n, '.json'), encoding='utf-8') as f:
            for k, v in json.load(f).items():
                total[k] += v
    dados = b''.join(linhas)
    del linhas
    if dados.strip():
        p = pd.read_csv(io.BytesIO(dados), names=SAIDA_COLS, header=None, keep_default_na=False,
                        dtype={'cnes': str, 'ano': 'int64', 'internacoes': 'int64', 'obitos': 'int64',
                               'obitos_1': 'int64', 'dias': 'int64', 'valor': float})
    else:
        p = pd.DataFrame({c: pd.Series(dtype=object if c == 'cnes' else 'int64') for c in SAIDA_COLS})
    p['centavos'] = np.round(p['valor'].to_numpy(dtype=float) * 100).astype('int64')
    g = p.groupby(['cnes', 'ano'], as_index=False, sort=True)[SOMAS].sum()
    total['hospital_anos'] = len(g)
    return _de_centavos(g), total


def em_dia(caminho, pasta, nomes):
    """True when the output `caminho` exists and is not older than any part of `nomes`."""
    return os.path.exists(caminho) and \
        os.path.getmtime(caminho) >= max((os.path.getmtime(parte(pasta, n)) for n in nomes), default=0.0)


# ---- report -------------------------------------------------------------------------------------------------------
def _descartes(c):
    return ('%d without a valid AIH number, duplicates removed %d, CNES not a number %d, date of admission invalid '
            '(IDENT 1) %d, outside %d-%d: IDENT 1 by date of admission %d, IDENT 5 by competence %d'
            % (c['sem_id'], c['duplicadas'], c['cnes_invalido'], c['data_invalida'], ANOS[0], ANOS[-1],
               c['fora_do_periodo_1'], c['fora_do_periodo_5']))


def _nao_numericos(c):
    return 'DIAS_PERM not a number %d, VAL_TOT not a number %d (counted as 0)' % (c['dias_nao_numericos'],
                                                                              c['valor_nao_numericos'])


# ---- run ----------------------------------------------------------------------------------------------------------
def executa(raiz=RAIZ, segundos=dl.SEGUNDOS, ufs=None, anos=None, relogio=time.monotonic):
    """One call: the parts not done of the RD files chosen (`ufs`, `anos`: processing years; None: all), in the order
    of the download list, while the next would end within `segundos` (judged from the longest part so far); then the
    output, once every file of the list has its part. Returns a dict: feitas (now), ja_feitas, pendentes (left for
    time), faltam (RD file missing), fora (not chosen and not done), saida ('escrita', 'em_dia', 'pendente' or ''),
    tempo_esgotado (bool)."""
    inicio = relogio()
    pasta = pasta_partes(raiz)
    saida = os.path.join(raiz, SAIDA)
    sih._limpa_temporarios(pasta)
    for p in glob.glob(saida + '.tmp*'):
        try:
            os.remove(p)
        except OSError:
            pass
    r = {'feitas': [], 'ja_feitas': [], 'pendentes': [], 'faltam': [], 'fora': [], 'saida': '',
         'tempo_esgotado': False}
    todos, a_fazer = [], []
    for ano, lista in sih.esperados().items():
        for uf, mes, nome, rel in lista:
            todos.append(nome)
            escolhido = (ufs is None or uf in ufs) and (anos is None or ano in anos)
            if feita(pasta, nome):
                if escolhido:
                    r['ja_feitas'].append(nome)
            elif not escolhido:
                r['fora'].append(nome)
            elif not os.path.exists(os.path.join(raiz, rel)):
                r['faltam'].append(nome)
            else:
                a_fazer.append((nome, ano * 100 + mes, os.path.join(raiz, rel)))

    # 1. parts
    if a_fazer:
        blast = dbc.compila_blast(os.path.join(raiz, 'build', 'blast'))
        maior = 0.0
        with tempfile.TemporaryDirectory(prefix='recursos_sih_') as tmp:
            for i, (nome, competencia, caminho) in enumerate(a_fazer):
                if relogio() - inicio + maior >= segundos:
                    r['pendentes'] += [n for n, _, _ in a_fazer[i:]]
                    r['tempo_esgotado'] = True
                    break
                t0 = relogio()
                soma, conta = processa_parte(caminho, nome, competencia, blast, tmp)
                grava_parte(pasta, nome, soma, conta)
                maior = max(maior, relogio() - t0)
                r['feitas'].append(nome)
                print('%s: %d records, %d IDENT 1, %d IDENT 5 (%s); %d admissions and %d long-stay records counted '
                      'in %d hospital-years; %s (%.1f s)'
                      % (nome, conta['registros'], conta['ident1'], conta['ident5'], _descartes(conta),
                         conta['internacoes'], conta['longa_permanencia'], conta['hospital_anos'],
                         _nao_numericos(conta), relogio() - t0), flush=True)

    # 2. the output, once every part exists; a step starts if it is the first of the call or its estimate fits
    if all(feita(pasta, n) for n in todos):
        if em_dia(saida, pasta, todos):
            r['saida'] = 'em_dia'
        elif r['feitas'] and relogio() - inicio + SEGUNDOS_POR_PARTE_JUNTA * len(todos) >= segundos:
            r['saida'] = 'pendente'
            r['tempo_esgotado'] = True
        else:
            t0 = relogio()
            out, total = junta(pasta, todos)
            sih.grava_csv(_texto(out), saida)
            r['saida'] = 'escrita'
            print('%s written: %d hospital-years, %d hospitals, %d admissions of %d-%d, from %d parts (%.0f s)'
                  % (SAIDA, len(out), out['cnes'].nunique(), total['internacoes'], ANOS[0], ANOS[-1], len(todos),
                     relogio() - t0), flush=True)
            print('    summed over the parts: %d records, %d IDENT 1, %d IDENT 5 (%s); %d long-stay records '
                  'counted; %s' % (total['registros'], total['ident1'], total['ident5'], _descartes(total),
                                   total['longa_permanencia'], _nao_numericos(total)))
            print('    admissions by year of admission: %s'
                  % {int(a): int(n) for a, n in out.groupby('ano')['internacoes'].sum().items()}, flush=True)
    return r


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', default=RAIZ)
    ap.add_argument('--segundos', type=float, default=dl.SEGUNDOS, help='time budget of the call (default 90 s)')
    ap.add_argument('--ufs', nargs='*', default=None, help='states whose RD files are read in this call')
    ap.add_argument('--anos', type=int, nargs='*', default=None, help='processing years read in this call')
    a = ap.parse_args(argv)
    r = executa(a.raiz, a.segundos, a.ufs, a.anos)
    print('parts: %d done now, %d already done, %d left (time), %d RD files missing, %d not done of files not chosen '
          'in this call' % (len(r['feitas']), len(r['ja_feitas']), len(r['pendentes']), len(r['faltam']),
                            len(r['fora'])))
    print('output %s: %s' % (SAIDA, {'escrita': 'written', 'em_dia': 'up to date', 'pendente': 'left (time)'}.get(
        r['saida'], 'waiting for the parts')))
    if r['tempo_esgotado']:
        print('%d parts left; run again' % len(r['pendentes']))
        return 2
    if r['faltam']:
        raise FileNotFoundError('%d RD files missing (first: %s): download them (code/00_download.py sih)'
                                % (len(r['faltam']), r['faltam'][:5]))
    if r['saida'] in ('escrita', 'em_dia'):
        return 0
    print('%d parts of files not chosen by --ufs/--anos are not done (first: %s): the output is written once every '
          'part is done' % (len(r['fora']), r['fora'][:5]))
    return 2


if __name__ == '__main__':
    sys.exit(main())
