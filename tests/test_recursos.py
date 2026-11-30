"""Tests of code/09_recursos.py: beds from CNES LT and hours by professional category from CNES PF."""
import gzip
import importlib
import os
import re
import shutil

import numpy as np
import pandas as pd
import pytest

from test_dbc import escreve_dbf

R = importlib.import_module('09_recursos')
sih = importlib.import_module('01_sih')
CODIGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'code')

# The 40 PF fields and 28 LT fields in file order (pap/implementation_notes.md); the widths are assumed (the reader
# takes them from each file's header).
_COMUNS = [('CNES', 'C', 7), ('CODUFMUN', 'C', 6), ('REGSAUDE', 'C', 4), ('MICR_REG', 'C', 6), ('DISTRSAN', 'C', 4),
           ('DISTRADM', 'C', 4), ('TPGESTAO', 'C', 1), ('PF_PJ', 'C', 1), ('CPF_CNPJ', 'C', 14), ('NIV_DEP', 'C', 1),
           ('CNPJ_MAN', 'C', 14), ('ESFERA_A', 'C', 2), ('ATIVIDAD', 'C', 2), ('RETENCAO', 'C', 2),
           ('NATUREZA', 'C', 2), ('CLIENTEL', 'C', 2), ('TP_UNID', 'C', 2), ('TURNO_AT', 'C', 2),
           ('NIV_HIER', 'C', 2), ('TERCEIRO', 'C', 1)]
CAMPOS_PF = _COMUNS + [('CPF_PROF', 'C', 11), ('CPFUNICO', 'C', 11), ('CBO', 'C', 6), ('CBOUNICO', 'C', 6),
                       ('NOMEPROF', 'C', 60), ('CNS_PROF', 'C', 15), ('CONSELHO', 'C', 2), ('REGISTRO', 'C', 13),
                       ('VINCULAC', 'C', 6), ('VINCUL_C', 'C', 1), ('VINCUL_A', 'C', 1), ('VINCUL_N', 'C', 1),
                       ('PROF_SUS', 'C', 1), ('PROFNSUS', 'C', 1), ('HORAOUTR', 'N', 3), ('HORAHOSP', 'N', 3),
                       ('HORA_AMB', 'N', 3), ('COMPETEN', 'C', 6), ('UFMUNRES', 'C', 6), ('NAT_JUR', 'C', 4)]
CAMPOS_LT = _COMUNS + [('TP_LEITO', 'C', 1), ('CODLEITO', 'C', 2), ('QT_EXIST', 'N', 4), ('QT_CONTR', 'N', 4),
                       ('QT_SUS', 'N', 4), ('QT_NSUS', 'N', 4), ('COMPETEN', 'C', 6), ('NAT_JUR', 'C', 4)]


def test_hours_by_cbo():
    """Two bonds of one physician in one hospital add up; a nurse is not counted as a physician; the SUS share is SUS
    beds over existing beds."""
    pf = pd.DataFrame({'CNES': ['0000001', '0000001', '0000001', '0000001', '0000002', '0000002'],
                       'CBO': ['225125', '225125', '223505', '515105', '322205', '225250'],
                       'HORAOUTR': ['0', '0', '0', '40', '0', '2'],
                       'HORAHOSP': ['20', '12', '40', '40', '30', ''],
                       'HORA_AMB': ['4', '', '0', '0', '6', '10']})
    lt = pd.DataFrame({'CNES': ['0000001', '0000001', '0000002', '0000003', '0000004'],
                       'QT_EXIST': ['10', '5', '8', '0', '3'], 'QT_SUS': ['8', '2', '8', '0', '0']})
    r = R.recursos(R.leitos(lt), R.horas(pf), 'GO', 2018).set_index('cnes')
    assert list(r.reset_index().columns) == R.SAIDA_COLS
    assert sorted(r.index) == ['0000001', '0000002', '0000004']          # hospital 3 has no beds
    h1, h2, h4 = r.loc['0000001'], r.loc['0000002'], r.loc['0000004']
    assert h1['horas_hosp_medico'] == 32 and h1['horas_amb_medico'] == 4  # two bonds of one physician
    assert h1['horas_hosp_enfermeiro'] == 40 and h1['horas_hosp_tecnico'] == 0
    assert h1['horas_outr_medico'] == 0                                   # CBO 515105 is not counted
    assert h2['horas_hosp_tecnico'] == 30 and h2['horas_amb_tecnico'] == 6
    assert h2['horas_hosp_medico'] == 0 and h2['horas_amb_medico'] == 10 and h2['horas_outr_medico'] == 2
    assert h2['horas_hosp_enfermeiro'] == 0
    assert (h1['leitos_exist'], h1['leitos_sus']) == (15, 10)
    np.testing.assert_allclose([h1['fatia_sus'], h2['fatia_sus'], h4['fatia_sus']], [10 / 15, 1.0, 0.0])
    assert (h4[R.HORAS_COLS] == 0).all()                                  # no PF row: zero hours
    assert (r['ano'] == 2018).all() and (r['uf'] == 'GO').all()


def test_categories_and_values():
    """Categories by the first four characters of the CBO (2251-2253 physicians, 2235 nurses, 3222 technicians and
    assistants; 2231 and everything else none); a blank number is 0, a value that is not a number NaN; leitos gives
    NaN as the share of a CNES without beds; CNES codes are padded to seven characters."""
    cbo = ['225105', '225203', '225305', '223505', '322205', '322230', '223115', '223605', '515105', '', None]
    assert list(R.categoria(cbo)) == [0, 0, 0, 1, 2, 2, -1, -1, -1, -1, -1]
    assert list(R.categoria(pd.Categorical(cbo))) == [0, 0, 0, 1, 2, 2, -1, -1, -1, -1, -1]
    assert list(R.familia(cbo[6:])) == ['2231', '2236', '5151', '', '']
    v = R.numero(pd.Series(['12', '', '***', '0']))
    assert v[0] == 12 and v[1] == 0 and np.isnan(v[2]) and v[3] == 0
    lei = R.leitos(pd.DataFrame({'CNES': ['123', '0000123', '5', ''], 'QT_EXIST': ['2', '3', '0', '9'],
                                 'QT_SUS': ['1', '1', '0', '9']}))             # a blank CNES is left out
    assert lei['cnes'].tolist() == ['0000123', '0000005'] and lei['leitos_exist'].tolist() == [5, 0]
    assert np.isnan(lei['fatia_sus'].iloc[1])
    h = R.horas(pd.DataFrame({'CNES': ['1', '1'], 'CBO': ['225125', '225125'], 'HORAOUTR': ['0', '0'],
                              'HORAHOSP': ['***', '10'], 'HORA_AMB': ['0', '0']}))
    assert h['horas_hosp_medico'].tolist() == [10]                       # a value that is not a number counts 0


# ------------------------------------------------------------------ files
def _registro(campos, **valores):
    return [valores.get(nome, '') for nome, _, _ in campos]


def _pf(cnes, cbo, hosp, amb='0', outr='0', competen='201806'):
    return _registro(CAMPOS_PF, CNES=cnes, CBO=cbo, HORAHOSP=hosp, HORA_AMB=amb, HORAOUTR=outr, COMPETEN=competen,
                     CPF_PROF='12345678901', CPFUNICO='12345678901', NOMEPROF='FULANA DE TAL', CNS_PROF='7' * 15,
                     REGISTRO='CRM123')


def _lt(cnes, exist, sus, competen='201806'):
    return _registro(CAMPOS_LT, CNES=cnes, QT_EXIST=exist, QT_SUS=sus, COMPETEN=competen)


def cnes_sintetico(raiz, ufs=('GO', 'DF'), anos=(2018, 2019)):
    """PF and LT files (plain DBF standing in for the .dbc) for the states and years; hospital CNES '<i><uf><ano>'
    padded, unique within a year. Returns the expected output."""
    esperado = []
    for i, uf in enumerate(ufs):
        for ano in anos:
            c = ['%d%d01' % (i + 1, ano % 100), '%d%d02' % (i + 1, ano % 100), '%d%d03' % (i + 1, ano % 100)]
            comp = '%d06' % ano
            lt = [_lt(c[0], '10', '6', comp), _lt(c[0], '5', '4', comp), _lt(c[1], '0', '0', comp),
                  _lt(c[2], '4', '0', comp)]
            pf = [_pf(c[0], '225125', '20', '4', competen=comp), _pf(c[0], '225125', '12', competen=comp),
                  _pf(c[0], '223505', '40', competen=comp), _pf(c[0], '322205', '30', outr='6', competen=comp),
                  _pf(c[1], '225125', '40', competen=comp), _pf('9999999', '225125', '40', competen=comp)]
            for g, regs, campos in (('PF', pf, CAMPOS_PF), ('LT', lt, CAMPOS_LT)):
                pasta = os.path.join(raiz, 'data', 'raw', 'datasus', 'cnes', g)
                os.makedirs(pasta, exist_ok=True)
                escreve_dbf(os.path.join(pasta, '%s%s%02d06.dbc' % (g, uf, ano % 100)), campos, regs)
            zero = {k: 0 for k in R.HORAS_COLS}
            esperado += [dict(zero, cnes=c[0].zfill(7), ano=ano, uf=uf, leitos_exist=15, leitos_sus=10,
                              fatia_sus=10 / 15, horas_hosp_medico=32, horas_amb_medico=4, horas_hosp_enfermeiro=40,
                              horas_hosp_tecnico=30, horas_outr_tecnico=6),
                         dict(zero, cnes=c[2].zfill(7), ano=ano, uf=uf, leitos_exist=4, leitos_sus=0, fatia_sus=0.0)]
    e = pd.DataFrame(esperado)[R.SAIDA_COLS]
    return e.sort_values(['ano', 'uf', 'cnes']).reset_index(drop=True)


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    """A repository root with synthetic PF and LT files; the decompression is a copy and gcc is not called."""
    monkeypatch.setattr(R.dbc, 'dbc_para_dbf', lambda o, d, b: shutil.copy(o, d))
    monkeypatch.setattr(R.dbc, 'compila_blast', lambda d: 'unused')
    return str(tmp_path)


def _bytes(caminho):
    with open(caminho, 'rb') as f:
        return f.read()


def _le_saida(raiz):
    return pd.read_csv(os.path.join(raiz, R.SAIDA), dtype={'cnes': str, 'uf': str})


def test_end_to_end_and_identifiers_never_requested(raiz, monkeypatch):
    """The whole run on synthetic files with the real field layouts: the expected rows (a CNES of PF without beds is
    left out, a hospital without PF rows has zero hours), and the reader is never asked for a personal identifier,
    nor for every field (colunas=None), nor for a field beyond those of the rules."""
    esperado = cnes_sintetico(raiz)
    pedidos = []
    ler = R.dbc.le_dbf

    def espia(caminho, colunas=None):
        pedidos.append((os.path.basename(caminho), None if colunas is None else list(colunas)))
        return ler(caminho, colunas)
    monkeypatch.setattr(R.dbc, 'le_dbf', espia)
    assert R.main(['--raiz', raiz, '--ufs', 'GO', 'DF', '--anos', '2018', '2019']) == 0
    out = _le_saida(raiz)
    pd.testing.assert_frame_equal(out, esperado, check_dtype=False)
    assert pedidos and all(c is not None for _, c in pedidos)
    pedidos_pf = {x for nome, c in pedidos if nome.startswith('PF') for x in c}
    pedidos_lt = {x for nome, c in pedidos if nome.startswith('LT') for x in c}
    assert not (pedidos_pf | pedidos_lt) & set(R.IDENTIFICADORES)
    assert pedidos_pf == set(R.PF_CAMPOS) | {R.COMPETENCIA} and pedidos_lt == set(R.LT_CAMPOS) | {R.COMPETENCIA}
    assert set(R.IDENTIFICADORES) <= {n for n, _, _ in CAMPOS_PF}          # they are in the files
    assert len(os.listdir(os.path.join(raiz, R.PARTES))) == 4
    with gzip.open(os.path.join(raiz, R.SAIDA), 'rb') as f:
        texto = f.read()
    assert b'FULANA' not in texto and b'12345678901' not in texto
    assert R.main(['--raiz', raiz, '--ufs', 'GO', '--anos', '2019']) == 0             # joins the parts asked for
    pd.testing.assert_frame_equal(_le_saida(raiz), esperado[(esperado['uf'] == 'GO') & (esperado['ano'] == 2019)]
                                  .reset_index(drop=True), check_dtype=False)


def test_resume_skips_finished_parts(raiz, monkeypatch):
    """A second call redoes no part; a part removed is the only one redone; the joined file is the same each time.
    With no time left no part is started (exit status 2, nothing joined); with a clock, a part is not started when
    the time used plus the longest part so far reaches the budget."""
    esperado = cnes_sintetico(raiz)
    feitas = []
    processa = R.processa_parte

    def espia(uf, ano, *args):
        feitas.append((uf, ano))
        return processa(uf, ano, *args)
    monkeypatch.setattr(R, 'processa_parte', espia)
    argv = ['--raiz', raiz, '--ufs', 'GO', 'DF', '--anos', '2018', '2019']
    assert R.main(argv + ['--segundos', '0']) == 2
    assert feitas == [] and not os.path.exists(os.path.join(raiz, R.SAIDA))
    assert R.main(argv) == 0
    assert sorted(feitas) == sorted([('GO', 2018), ('GO', 2019), ('DF', 2018), ('DF', 2019)])
    primeira = _bytes(os.path.join(raiz, R.SAIDA))
    feitas.clear()
    assert R.main(argv) == 0 and feitas == []
    os.remove(os.path.join(raiz, R.PARTES, 'recursos_DF_2019.csv.gz'))
    assert R.main(argv) == 0 and feitas == [('DF', 2019)]
    assert _bytes(os.path.join(raiz, R.SAIDA)) == primeira
    pd.testing.assert_frame_equal(_le_saida(raiz), esperado, check_dtype=False)

    for p in os.listdir(os.path.join(raiz, R.PARTES)):
        os.remove(os.path.join(raiz, R.PARTES, p))
    feitas.clear()
    agora = [0.0]

    def relogio():
        return agora[0]

    def demorada(uf, ano, *args):
        agora[0] += 30.0
        return espia(uf, ano, *args)
    monkeypatch.setattr(R, 'processa_parte', demorada)
    r = R.executa(raiz, 100, ['GO', 'DF'], [2018, 2019], relogio=relogio)
    assert len(r['feitas']) == 3 and len(r['pendentes']) == 1 and len(feitas) == 3        # 90 + 30 >= 100


def test_missing_and_inconsistent_files(raiz, monkeypatch):
    """A missing LT file stops the join unless --permitir-faltas; a COMPETEN of another month and a missing field stop
    the run naming the file; a CNES in two states' files in one year stops the join."""
    cnes_sintetico(raiz)
    pasta = os.path.join(raiz, 'data', 'raw', 'datasus', 'cnes')
    argv = ['--raiz', raiz, '--ufs', 'GO', 'DF', '--anos', '2018', '2019']
    os.remove(os.path.join(pasta, 'LT', 'LTDF1906.dbc'))
    with pytest.raises(FileNotFoundError):
        R.main(argv)
    assert R.main(argv + ['--permitir-faltas']) == 0
    assert set(zip(_le_saida(raiz)['uf'], _le_saida(raiz)['ano'])) == {('GO', 2018), ('GO', 2019), ('DF', 2018)}

    escreve_dbf(os.path.join(pasta, 'LT', 'LTDF1906.dbc'), CAMPOS_LT, [_lt('1234567', '3', '1', '201807')])
    with pytest.raises(ValueError, match='LTDF1906.*201807'):
        R.main(argv)
    sem_sus = [c for c in CAMPOS_LT if c[0] != 'QT_SUS']
    escreve_dbf(os.path.join(pasta, 'LT', 'LTDF1906.dbc'), sem_sus, [_registro(sem_sus, CNES='1234567')])
    with pytest.raises(KeyError, match='LTDF1906.*QT_SUS'):
        R.main(argv)
    escreve_dbf(os.path.join(pasta, 'LT', 'LTDF1906.dbc'), CAMPOS_LT, [_lt('11901', '3', '1', '201906')])
    with pytest.raises(ValueError, match='more than one state.*0011901/2019'):
        R.main(argv)


def test_scripts_never_reference_outcomes():
    """Sealing: neither 08_poder.py nor 09_recursos.py names the sealed files or an outcome column."""
    for nome in ('08_poder.py', '09_recursos.py'):
        with open(os.path.join(CODIGO, nome), encoding='utf-8') as f:
            fonte = f.read()
        assert 'desfecho' not in fonte.lower(), nome
        assert not re.findall(r'\b(?:%s)\b' % '|'.join(sih.DESFECHO_COLS), fonte, flags=re.I), nome


def test_default_budget_is_90_seconds(monkeypatch):
    """A call's default time budget is 90 s (the device's shell allows about 150 s)."""
    pedidos = []
    monkeypatch.setattr(R, 'executa', lambda raiz, segundos, ufs, anos: pedidos.append(segundos) or
                        {'feitas': [], 'ja_feitas': [], 'pendentes': [(1, 1)], 'faltam': []})
    assert R.main([]) == 2 and pedidos == [90]
