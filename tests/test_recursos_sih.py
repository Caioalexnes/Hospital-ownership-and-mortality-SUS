"""Tests of code/12_recursos_sih.py on synthetic DBF files (no real SIH file is read)."""
import glob
import importlib
import json
import os
import shutil
import subprocess
import sys

import pandas as pd
import pytest

R = importlib.import_module('12_recursos_sih')

CAMPOS_DBF = [('N_AIH', 'C', 13), ('IDENT', 'C', 1), ('CNES', 'C', 7), ('DIAG_PRINC', 'C', 4), ('DT_INTER', 'C', 8),
              ('MORTE', 'N', 1), ('DIAS_PERM', 'N', 5), ('VAL_TOT', 'N', 14)]
NOMES_DBF = [n for n, _, _ in CAMPOS_DBF]


def _linha(aih, cnes='0000001', dt='20150110', morte='0', dias='1', valor='10.00', ident='1', cid='A09'):
    return [aih, ident, cnes, cid, dt, morte, dias, valor]


# Two hospitals of GO and one of DF; processing months 01/2015, 02/2015 and 01/2026.
ARQUIVOS = {
    'RDGO1501': [_linha('5215000000001', dias='3', valor='100.10'),
                 _linha('5215000000002', morte='1', dias='5', valor='200.20', cid='I219'),
                 _linha('5215000000003', ident='5', morte='1', dias='30', valor='999.99'),        # long stay
                 _linha('5215000000008', ident='3', morte='1', dias='3', valor='3.00'),           # IDENT 3: out
                 _linha('5215000000004', cnes='0000002', dt='20141228', morte='1', dias='9', valor='9.99'),  # 2014
                 _linha('5215000000005', cnes='0000002', dt='20150103', morte='', dias='x', valor='50.00')],
    'RDGO1502': [_linha('5215000000006', dt='20150201', dias='2', valor='10.01'),
                 _linha('5215000000007', cnes='0000002', dt='20150215', morte='1', dias='7', valor='')],
    'RDGO2601': [_linha('5225000000001', dt='20251230', morte='1', dias='4', valor='300.00'),           # 2025
                 _linha('5226000000001', dt='20260102', morte='1', dias='8', valor='80.00')],           # 2026: out
    'RDDF1501': [_linha('5315000000001', cnes='0000003', dt='20150120', morte='9', dias='1', valor='1.00'),
                 _linha('5315000000002', cnes='', dt='20150120'),                                     # no CNES
                 _linha('5315000000003', cnes='0000003', dt='2015x120'),                              # bad date
                 _linha('', cnes='0000003', dt='20150120'),                                           # no AIH number
                 _linha('5315000000005', cnes='3', dt='20150122', morte='1', dias='2', valor='2.50')]}
ESPERADO = [['0000001', '2015', '3', '2', '1', '40', '1310.30'],
            ['0000001', '2025', '1', '1', '1', '4', '300.00'],
            ['0000002', '2015', '2', '1', '1', '7', '50.00'],
            ['0000003', '2015', '2', '1', '1', '3', '3.50']]
ORDEM = ['RDGO1501', 'RDGO1502', 'RDDF1501', 'RDDF1502', 'RDGO2601', 'RDDF2601']    # the order of the download list


def _raiz(raiz, monkeypatch, arquivos=ARQUIVOS, ufs=('GO', 'DF'), meses=((2015, 1), (2015, 2), (2026, 1))):
    """A repository root with synthetic RD files (plain DBF standing in for the .dbc): `arquivos` maps a file name
    RD{UF}{AA}{MM} to its rows (_linha); the other files of the download list, cut to `ufs` and `meses`, have no
    rows. The decompression is a copy and gcc is not called."""
    from test_dbc import escreve_dbf
    monkeypatch.setattr(R.dl, 'UFS', list(ufs))
    monkeypatch.setattr(R.dl, 'MESES_RD', list(meses))
    monkeypatch.setattr(R.dbc, 'dbc_para_dbf', lambda o, d, b: shutil.copy(o, d))
    monkeypatch.setattr(R.dbc, 'compila_blast', lambda d: 'unused')
    pasta = raiz / 'data' / 'raw' / 'datasus' / 'sih'
    pasta.mkdir(parents=True)
    for uf in ufs:
        for a, m in meses:
            nome = 'RD%s%02d%02d' % (uf, a % 100, m)
            escreve_dbf(str(pasta / (nome + '.dbc')), CAMPOS_DBF, arquivos.get(nome, []))
    return raiz


def _saida(raiz):
    return pd.read_csv(raiz / R.SAIDA, dtype=str, keep_default_na=False)


def _pasta(raiz):
    """The run folder of the parts (exactly one)."""
    pastas = glob.glob(os.path.join(str(raiz), R.PARTES, '*'))
    assert len(pastas) == 1
    return pastas[0]


def _contagens(raiz, nome):
    with open(os.path.join(_pasta(raiz), nome + '.json'), encoding='utf-8') as f:
        return json.load(f)


def _linha_de(texto, nome):
    return next(l for l in texto.splitlines() if l.startswith(nome + ':'))


def _derivados(raiz):
    """{path: bytes} of every file under data/derived."""
    return {str(p): p.read_bytes() for p in sorted((raiz / 'data' / 'derived').rglob('*')) if p.is_file()}


def test_aggregates_per_hospital_year(tmp_path, monkeypatch, capsys):
    """Admissions (IDENT 1), and deaths, patient-days and value paid over IDENT 1 and long-stay (IDENT 5) records, by
    hospital and year, over every diagnosis, summed over the parts: an IDENT 3 record, an admission of 2014 and one of
    2026 are out; one of December 2025 billed in January 2026 counts in 2025; MORTE other than '1' is not a death; a
    DIAS_PERM or VAL_TOT that is not a number counts as 0 and is reported per part; rows without an AIH number, a CNES
    or a valid date are dropped and counted; a CNES is zero-padded to 7; a file without records gives an empty
    part."""
    raiz = _raiz(tmp_path, monkeypatch)
    assert R.main(['--raiz', str(raiz)]) == 0
    out = _saida(raiz)
    assert list(out.columns) == ['cnes', 'ano', 'internacoes', 'obitos', 'obitos_1', 'dias', 'valor']
    assert out.values.tolist() == ESPERADO
    texto = capsys.readouterr().out
    assert 'DIAS_PERM not a number 1, VAL_TOT not a number 0' in _linha_de(texto, 'RDGO1501')
    assert 'DIAS_PERM not a number 0, VAL_TOT not a number 1' in _linha_de(texto, 'RDGO1502')
    assert '6 records, 4 IDENT 1, 1 IDENT 5' in _linha_de(texto, 'RDGO1501')
    assert '3 admissions and 1 long-stay records counted' in _linha_de(texto, 'RDGO1501')
    c = _contagens(raiz, 'RDGO1501')
    assert (c['registros'], c['ident1'], c['ident5'], c['fora_do_periodo_1'], c['internacoes'],
            c['longa_permanencia']) == (6, 4, 1, 1, 3, 1)
    c = _contagens(raiz, 'RDDF1501')
    assert (c['registros'], c['sem_id'], c['cnes_invalido'], c['data_invalida'], c['internacoes']) == (5, 1, 1, 1, 2)
    assert _contagens(raiz, 'RDGO2601')['fora_do_periodo_1'] == 1
    vazia = pd.read_csv(os.path.join(_pasta(raiz), 'RDDF1502.csv.gz'))
    assert len(vazia) == 0 and list(vazia.columns) == R.SAIDA_COLS
    # the pure function on the rows of one file (RDGO1501)
    raw = pd.DataFrame(ARQUIVOS['RDGO1501'], columns=NOMES_DBF)
    s, c = R.agrega(raw, 201501)
    assert s.astype(str).values.tolist() == [['0000001', '2015', '2', '2', '1', '38', '1300.29'],
                                             ['0000002', '2015', '1', '0', '0', '0', '50.0']]
    assert c['dias_nao_numericos'] == 1 and c['valor_nao_numericos'] == 0
    v = R.numero(['10', ' 2.50', '', 'x', 'inf', 'nan', '-1'])            # NaN (counted as 0): not a finite number
    assert v[[0, 1, 6]].tolist() == [10.0, 2.5, -1.0] and pd.isna(v[2:6]).all()


def test_long_stay_records(capsys):
    """Long-stay records (IDENT 5) add their deaths, days and value, and no admission, to the hospital-year of their
    competence, whatever their DT_INTER: a hospital-year with long-stay records only has internacoes 0; in a file of
    2026 they are out (counted apart from the IDENT 1 records out); a repeated number within IDENT 5 counts once,
    while an IDENT 1 and an IDENT 5 record of one number both count."""
    raw = pd.DataFrame([_linha('5215000000001', cnes='0000001', dt='20150105', morte='0', dias='4', valor='40.00'),
                        _linha('5215000000001', cnes='0000001', dt='20150301', morte='1', dias='20', valor='200.00',
                               ident='5'),
                        _linha('5215000000002', cnes='0000009', dt='20160301', morte='0', dias='30', valor='300.00',
                               ident='5'),
                        _linha('5215000000002', cnes='0000009', dt='20160301', morte='0', dias='31', valor='310.00',
                               ident='5'),                                                   # repeated: the last
                        _linha('5215000000003', cnes='0000009', dt='20141201', morte='1', dias='30', valor='9.00',
                               ident='5')],                                       # admitted in 2014: in 2016
                       columns=NOMES_DBF)
    s, c = R.agrega(raw, 201603)
    assert s.astype(str).values.tolist() == [['0000001', '2015', '1', '0', '0', '4', '40.0'],
                                             ['0000001', '2016', '0', '1', '0', '20', '200.0'],
                                             ['0000009', '2016', '0', '1', '0', '61', '319.0']]
    assert (c['ident1'], c['ident5'], c['duplicadas'], c['fora_do_periodo_1'], c['fora_do_periodo_5'],
            c['internacoes'], c['longa_permanencia']) == (1, 4, 1, 0, 0, 1, 3)
    s, c = R.agrega(raw, 202601)                                       # the same records in a file of 2026
    assert s.astype(str).values.tolist() == [['0000001', '2015', '1', '0', '0', '4', '40.0']]
    assert (c['fora_do_periodo_1'], c['fora_do_periodo_5'], c['longa_permanencia']) == (0, 3, 0)


def test_deaths_of_admissions_apart():
    """obitos_1 counts the deaths of the admissions (IDENT 1 records) only, the input of the survivors of
    code/13_recursos.py (ruling of 03/12/2026); obitos (IDENT 1 and 5) stays as information. A hospital-year whose
    long-stay deaths exceed its admissions: obitos 4 for 2 admissions, obitos_1 1."""
    raw = pd.DataFrame([_linha('3516000000001', dt='20160105', morte='1'),
                        _linha('3516000000002', dt='20160110', morte='0'),
                        _linha('3510000000001', ident='5', dt='20100101', morte='1'),
                        _linha('3511000000001', ident='5', dt='20110101', morte='1'),
                        _linha('3512000000001', ident='5', dt='20120101', morte='1'),
                        _linha('3512000000002', ident='5', dt='20120101', morte='0')], columns=NOMES_DBF)
    s, c = R.agrega(raw, 201606)
    assert s[['cnes', 'ano', 'internacoes', 'obitos', 'obitos_1']].astype(str).values.tolist() == [
        ['0000001', '2016', '2', '4', '1']]
    assert (c['internacoes'], c['longa_permanencia']) == (2, 4)


def test_long_stay_year_of_competence(tmp_path, monkeypatch, capsys):
    """Ruling of 03/12/2026: an IDENT 5 record carries the original admission date in DT_INTER, so it counts in the
    year of its file's competence: admitted in 2012 (or with no valid date) and billed in 06/2016, it counts in 2016;
    in a file of 2026 it is out. An IDENT 1 record keeps the year of its DT_INTER (2015 billed in 2016, 2025 billed in
    2026). The drops are printed per IDENT: invalid dates (IDENT 1 only) and years outside 2015-2025."""
    arquivos = {'RDSP1606': [_linha('3516000000001', ident='5', dt='20120315', morte='1', dias='30', valor='300.00'),
                             _linha('3516000000002', ident='5', dt='2012xx15', dias='2', valor='2.00'),
                             _linha('3515000000001', dt='20151220', dias='5', valor='50.00')],
                'RDSP2601': [_linha('3525000000001', ident='5', dt='20200101', morte='1', dias='9', valor='9.00'),
                             _linha('3525000000002', dt='20251215', dias='3', valor='30.00'),
                             _linha('3526000000001', dt='20260105', dias='4', valor='40.00')]}
    raiz = _raiz(tmp_path, monkeypatch, arquivos, ufs=('SP',), meses=((2016, 6), (2026, 1)))
    assert R.main(['--raiz', str(raiz)]) == 0
    assert _saida(raiz).values.tolist() == [['0000001', '2015', '1', '0', '0', '5', '50.00'],
                                            ['0000001', '2016', '0', '1', '0', '32', '302.00'],
                                            ['0000001', '2025', '1', '0', '0', '3', '30.00']]
    c = _contagens(raiz, 'RDSP1606')
    assert (c['data_invalida'], c['fora_do_periodo_1'], c['fora_do_periodo_5'], c['longa_permanencia']) == (0, 0, 0, 2)
    c = _contagens(raiz, 'RDSP2601')
    assert (c['data_invalida'], c['fora_do_periodo_1'], c['fora_do_periodo_5'], c['longa_permanencia']) == (0, 1, 1, 0)
    texto = capsys.readouterr().out
    assert ('date of admission invalid (IDENT 1) 0, outside 2015-2025: IDENT 1 by date of admission 1, IDENT 5 by '
            'competence 1') in _linha_de(texto, 'RDSP2601')
    assert 'IDENT 1 by date of admission 1, IDENT 5 by competence 1' in next(
        l for l in texto.splitlines() if 'summed over the parts' in l)


def test_within_file_duplicates(tmp_path, monkeypatch, capsys):
    """An N_AIH repeated within a file counts once, from the later competence (01_sih.mantidos; within a file every
    row has the file's competence, so the last row of the repeated id); the number removed is reported per part and
    in total. The same N_AIH in another file counts again: no deduplication across files."""
    arquivos = {'RDGO1501': [_linha('5215000000001', cnes='0000001', morte='0', dias='1', valor='10.00'),
                             _linha('5215000000002', cnes='0000001', dias='1', valor='1.00'),
                             _linha('5215000000001', cnes='0000002', morte='1', dias='2', valor='20.00')],
                'RDGO1502': [_linha('5215000000002', cnes='0000001', dias='1', valor='1.00')]}
    raiz = _raiz(tmp_path, monkeypatch, arquivos, ufs=('GO',))
    assert R.main(['--raiz', str(raiz)]) == 0
    assert _saida(raiz).values.tolist() == [['0000001', '2015', '2', '0', '0', '2', '2.00'],
                                            ['0000002', '2015', '1', '1', '1', '2', '20.00']]
    texto = capsys.readouterr().out
    assert 'duplicates removed 1' in _linha_de(texto, 'RDGO1501')
    assert 'duplicates removed 0' in _linha_de(texto, 'RDGO1502')
    assert 'duplicates removed 1' in next(l for l in texto.splitlines() if 'summed over the parts' in l)
    assert _contagens(raiz, 'RDGO1501')['duplicadas'] == 1
    # the later competence stays even when its row comes first
    raw = pd.DataFrame([_linha('5215000000001', cnes='0000002', morte='1', dias='2', valor='20.00'),
                        _linha('5215000000001', cnes='0000001', morte='0', dias='1', valor='10.00')],
                       columns=NOMES_DBF)
    s, c = R.agrega(raw, [201502, 201501])
    assert s.astype(str).values.tolist() == [['0000002', '2015', '1', '1', '1', '2', '20.0']] and c['duplicadas'] == 1
    s, c = R.agrega(raw, 201501)                                       # one competence: the last row
    assert s.astype(str).values.tolist() == [['0000001', '2015', '1', '0', '0', '1', '10.0']] and c['duplicadas'] == 1


def test_resume(tmp_path, monkeypatch):
    """With a clock (each part takes 10 s, budget 25 s) a call stops before a part that would not end within the
    budget, and the next calls skip the parts done and resume from them. The output is assembled once every part
    exists, when its estimate fits in the time left or as the first step of a call; it is the same bytes as that of one
    long call. A call after it reads no RD file and changes nothing (exit 0)."""
    raiz = _raiz(tmp_path / 'r', monkeypatch)
    longo = tmp_path / 'longo'
    shutil.copytree(str(raiz), str(longo))
    assert R.main(['--raiz', str(longo)]) == 0
    referencia = (longo / R.SAIDA).read_bytes()
    assert R.main(['--raiz', str(raiz), '--segundos', '0']) == 2 and not (raiz / R.SAIDA).exists()
    agora = [0.0]
    feitas = []
    processa = R.processa_parte

    def lenta(*a):
        agora[0] += 10.0
        feitas.append(a[1])
        return processa(*a)
    monkeypatch.setattr(R, 'processa_parte', lenta)
    monkeypatch.setattr(R, 'SEGUNDOS_POR_PARTE_JUNTA', 1.0)            # 6 s to assemble the 6 parts
    chamadas = []
    for _ in range(10):
        r = R.executa(str(raiz), 25, relogio=lambda: agora[0])
        chamadas.append((len(r['feitas']), len(r['ja_feitas']), r['saida']))
        agora[0] += 1000.0
        if not r['tempo_esgotado']:
            break
    assert chamadas == [(2, 0, ''), (2, 2, ''), (2, 4, 'pendente'), (0, 6, 'escrita')]
    assert feitas == ORDEM and (raiz / R.SAIDA).read_bytes() == referencia
    antes = _derivados(raiz)
    assert R.main(['--raiz', str(raiz)]) == 0 and feitas == ORDEM and _derivados(raiz) == antes


def test_cut_call_leaves_no_partial_part(tmp_path, monkeypatch):
    """A call cut while a part is written (here: the rename of its .csv.gz fails, after its counts are written)
    leaves no part that counts as done; the next call removes the temporary files and writes the part again."""
    raiz = _raiz(tmp_path, monkeypatch)
    real = os.replace

    def falha(origem, destino):
        if os.path.basename(str(destino)) == 'RDGO1502.csv.gz':
            raise KeyboardInterrupt('cut')
        return real(origem, destino)
    monkeypatch.setattr(R.os, 'replace', falha)
    with pytest.raises(KeyboardInterrupt):
        R.executa(str(raiz), 1000)
    monkeypatch.setattr(R.os, 'replace', real)
    pasta = _pasta(raiz)
    assert os.path.exists(os.path.join(pasta, 'RDGO1502.json'))
    assert not R.feita(pasta, 'RDGO1502') and R.feita(pasta, 'RDGO1501')
    assert glob.glob(os.path.join(pasta, '*.tmp*'))                    # left behind by the cut
    feitas = []
    processa = R.processa_parte
    monkeypatch.setattr(R, 'processa_parte', lambda *a: feitas.append(a[1]) or processa(*a))
    assert R.main(['--raiz', str(raiz)]) == 0
    assert feitas == ORDEM[1:] and not glob.glob(os.path.join(pasta, '*.tmp*'))
    assert _saida(raiz).values.tolist() == ESPERADO


def test_missing_file_or_parts_left_hold_the_output(tmp_path, monkeypatch):
    """The output is written only when every RD file of the list has its part. A missing RD file stops the run
    (FileNotFoundError naming it) once the other parts are done. --ufs and --anos (processing years) choose the files
    read in a call; while other parts are not done the call exits with 2 and writes no output."""
    raiz = _raiz(tmp_path / 'a', monkeypatch)
    os.remove(str(raiz / 'data' / 'raw' / 'datasus' / 'sih' / 'RDDF1502.dbc'))
    with pytest.raises(FileNotFoundError, match='RDDF1502'):
        R.main(['--raiz', str(raiz)])
    assert not (raiz / R.SAIDA).exists() and len(glob.glob(os.path.join(_pasta(raiz), '*.csv.gz'))) == 5
    raiz = _raiz(tmp_path / 'b', monkeypatch)
    feitas = []
    processa = R.processa_parte
    monkeypatch.setattr(R, 'processa_parte', lambda *a: feitas.append(a[1]) or processa(*a))
    assert R.main(['--raiz', str(raiz), '--ufs', 'GO']) == 2 and not (raiz / R.SAIDA).exists()
    assert feitas == ['RDGO1501', 'RDGO1502', 'RDGO2601']
    assert R.main(['--raiz', str(raiz), '--anos', '2015']) == 2 and not (raiz / R.SAIDA).exists()
    assert feitas[3:] == ['RDDF1501', 'RDDF1502']
    assert R.main(['--raiz', str(raiz)]) == 0 and feitas[5:] == ['RDDF2601']
    assert _saida(raiz).values.tolist() == ESPERADO


def test_code_fingerprint(tmp_path, monkeypatch):
    """The parts' run folder is named by the fingerprint of every file of code/ that importing the script loads
    (checked in a fresh process); the same files give the same folder, a change in one of them (01_sih.py) a new
    folder, the old one removed and every part made again."""
    codigo = os.path.dirname(os.path.abspath(R.__file__))
    prog = ('import importlib, os, sys; sys.path.insert(0, %r); importlib.import_module("12_recursos_sih"); '
            'print("\\n".join(sorted(os.path.basename(m.__file__) for m in list(sys.modules.values()) '
            'if getattr(m, "__file__", None) and os.path.dirname(os.path.abspath(m.__file__)) == %r)))'
            % (codigo, codigo))
    carregados = subprocess.run([sys.executable, '-c', prog], capture_output=True, text=True, check=True)
    assert carregados.stdout.split() == sorted(os.path.basename(c) for c in R.CODIGO)
    copia = tmp_path / 'code'
    copia.mkdir()
    for c in R.CODIGO:
        shutil.copyfile(c, str(copia / os.path.basename(c)))
    monkeypatch.setattr(R, 'CODIGO', [str(copia / os.path.basename(c)) for c in R.CODIGO])
    raiz = _raiz(tmp_path / 'r', monkeypatch)
    assert R.main(['--raiz', str(raiz)]) == 0
    antes = _pasta(raiz)
    assert os.path.basename(antes) == R.impressao(R.CODIGO)
    feitas = []
    processa = R.processa_parte
    monkeypatch.setattr(R, 'processa_parte', lambda *a: feitas.append(a[1]) or processa(*a))
    assert R.main(['--raiz', str(raiz)]) == 0 and feitas == [] and _pasta(raiz) == antes
    with open(str(copia / '01_sih.py'), 'a', encoding='utf-8') as f:
        f.write('\n# changed\n')
    assert R.main(['--raiz', str(raiz)]) == 0
    assert _pasta(raiz) != antes and not os.path.exists(antes) and feitas == ORDEM
    assert _saida(raiz).values.tolist() == ESPERADO
