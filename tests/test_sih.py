"""Tests of code/01_sih.py on synthetic frames and synthetic DBF files (no real SIH file is read)."""
import importlib
import os
import re
import shutil

import numpy as np
import pandas as pd
import pytest

sih = importlib.import_module('01_sih')

SIGILOSAS = ['morte', 'cobranca', 'dias_perm', 'dt_saida', 'uti_dias', 'val_tot']


def crua(linhas):
    """Raw RD-like frame of strings; each line is a dict, missing fields are empty."""
    cols = ['N_AIH', 'IDENT', 'CNES', 'MUNIC_RES', 'MUNIC_MOV', 'IDADE', 'COD_IDADE', 'SEXO', 'DIAG_PRINC',
            'CAR_INT', 'DT_INTER', 'DT_SAIDA', 'MORTE', 'COBRANCA', 'DIAS_PERM', 'UTI_MES_TO', 'VAL_TOT',
            'DIAG_SECUN'] + ['DIAGSEC%d' % i for i in range(1, 10)]
    base = dict.fromkeys(cols, '')
    base.update(IDENT='1', CNES='2077485', MUNIC_RES='520870', MUNIC_MOV='520870', IDADE='60', COD_IDADE='4',
                SEXO='1', CAR_INT='02', DT_INTER='20180310', DT_SAIDA='20180320', MORTE='0', COBRANCA='11',
                DIAS_PERM='10', UTI_MES_TO='0', VAL_TOT='1000.00')
    return pd.DataFrame([{**base, **l} for l in linhas], columns=cols)


def test_condition_codes():
    assert sih.condicao('I219') == 'iam'
    assert sih.condicao('I64') == 'avc'
    assert sih.condicao('I500') == 'ic'
    assert sih.condicao('J189') == 'pneumonia'
    assert sih.condicao('I20') is None
    assert sih.condicao('I22') == 'iam' and sih.condicao('I60') == 'avc' and sih.condicao('I65') is None
    assert sih.condicao('J12') == 'pneumonia' and sih.condicao('J19') is None and sih.condicao('J11') is None
    assert sih.condicao(' i219 ') == 'iam' and sih.condicao('') is None and sih.condicao(None) is None


def test_age_units():
    assert sih.idade_anos(30, 2) < 1
    assert sih.idade_anos(45, 4) == 45
    assert sih.idade_anos(6, 3) == 0.5
    assert sih.idade_anos(5, 5) == 105
    assert pd.isna(sih.idade_anos(10, 0)) and pd.isna(sih.idade_anos(10, 9))


def test_dedup_by_aih():
    df = pd.DataFrame({'id_aih': ['A', 'B', 'A', 'C'], 'competencia': [201801, 201801, 201802, 201802],
                       'cnes': ['1', '2', '3', '4']})
    out, n = sih.deduplica(df)
    assert n == 1
    assert sorted(out['id_aih']) == ['A', 'B', 'C']
    assert out.loc[out['id_aih'] == 'A', 'cnes'].item() == '3'      # the later competence stays
    # the order of the rows does not decide: the later competence stays even if it comes first
    out2, _ = sih.deduplica(df.iloc[[2, 0, 1, 3]])
    assert out2.loc[out2['id_aih'] == 'A', 'cnes'].item() == '3'


def test_outcomes_split():
    raw = crua([{'N_AIH': '1', 'DIAG_PRINC': 'I219'}, {'N_AIH': '2', 'DIAG_PRINC': 'J189', 'MORTE': '1'}])
    r = sih.reduz_competencia(raw, 201803)
    base, desf = sih.separa(r['completo'])
    assert list(desf.columns) == ['id_aih'] + SIGILOSAS
    assert not set(SIGILOSAS) & set(base.columns)
    assert list(base.columns) == ['id_aih', 'competencia', 'cnes', 'munic_res', 'munic_mov', 'idade', 'sexo',
                                  'diag_princ', 'diag_sec', 'diag_sec_tipo', 'diag_secun', 'car_int', 'dt_inter',
                                  'condicao']
    assert base['id_aih'].is_unique and sorted(base['id_aih']) == sorted(desf['id_aih'])
    assert desf.set_index('id_aih').loc['2', 'morte'] == '1'


def test_long_stay_excluded():
    raw = crua([{'N_AIH': '1', 'IDENT': '1'}, {'N_AIH': '1', 'IDENT': '5'}, {'N_AIH': '2', 'IDENT': '5'},
                {'N_AIH': '3', 'IDENT': '3'}, {'N_AIH': '4', 'IDENT': '4'}, {'N_AIH': '', 'IDENT': '1'},
                {'N_AIH': '12A4', 'IDENT': '1'}])
    raw['DIAG_PRINC'] = 'I219'
    r = sih.reduz_competencia(raw, 201803)
    assert r['completo']['id_aih'].tolist() == ['1']
    assert r['admissoes']['id_aih'].tolist() == ['1']
    assert r['n_sem_id'] == 2                              # blank and not all digits: dropped and counted
    assert r['contagens']['IDENT'] == {'1': 3, '5': 2, '3': 1, '4': 1}    # every record read


def test_secondary_diagnoses_joined():
    raw = crua([{'N_AIH': '1', 'DIAG_PRINC': 'I219', 'DIAGSEC1': 'E119', 'DIAGSEC2': 'I10', 'DIAGSEC3': 'E119',
                 'DIAG_SECUN': 'N189'},
                {'N_AIH': '2', 'DIAG_PRINC': 'I500'}])
    c = sih.reduz_competencia(raw, 201803)['completo'].set_index('id_aih')
    assert c.loc['1', 'diag_sec'] == 'E119;I10'
    assert c.loc['1', 'diag_sec_tipo'] == ';'            # no TPDISEC field in this layout: every type unknown
    assert c.loc['1', 'diag_secun'] == 'N189'            # DIAG_SECUN apart: it has no type
    assert c.loc['2', 'diag_sec'] == '' and c.loc['2', 'diag_sec_tipo'] == '' and c.loc['2', 'diag_secun'] == ''
    # a file of a layout without DIAGSEC (older periods) has only DIAG_SECUN
    raw2 = raw.drop(columns=['DIAGSEC%d' % i for i in range(1, 10)])
    c2 = sih.reduz_competencia(raw2, 201401)['completo'].set_index('id_aih')
    assert c2.loc['1', 'diag_sec'] == '' and c2.loc['1', 'diag_sec_tipo'] == '' and c2.loc['1', 'diag_secun'] == 'N189'


def test_secondary_types_paired_through_dedup():
    """Each secondary code keeps its own TPDISEC type, position by position; a repeated (code, type) pair is kept
    once, the same code with another type is kept again; DIAG_SECUN has no type; a type without a code is skipped."""
    raw = crua([{'N_AIH': '1', 'DIAG_PRINC': 'I219', 'DIAGSEC1': 'N19', 'DIAGSEC2': 'I10', 'DIAGSEC3': 'N19',
                 'DIAGSEC4': 'I10', 'DIAGSEC6': 'E119', 'DIAG_SECUN': 'J449'}])
    for i, t in ((1, '2'), (2, '1'), (3, '1'), (4, '1'), (5, '1'), (6, '0')):
        raw['TPDISEC%d' % i] = t
    c = sih.reduz_competencia(raw, 201803)['completo'].iloc[0]
    assert c['diag_sec'] == 'N19;I10;N19;E119'
    assert c['diag_sec_tipo'] == '2;1;1;0'
    assert c['diag_secun'] == 'J449'
    assert sih.conta_tipos_secundarios(pd.DataFrame([c])) == {'1': 2, '2': 1, '0': 1}


def test_invalid_secondary_codes_dropped():
    """Only valid ICD-10 codes (a letter and two digits first, after stripping and upper-casing) are secondary
    diagnoses: the placeholder 0000, other digits and short codes are dropped and counted, in DIAGSEC1-9 and in
    DIAG_SECUN; their types go with them. The report counts keep the values as read."""
    raw = crua([{'N_AIH': '1', 'DIAG_PRINC': 'I219', 'DIAGSEC1': '0000', 'DIAGSEC2': 'i10', 'DIAGSEC3': '9999',
                 'DIAGSEC4': 'R5', 'DIAGSEC5': 'E119', 'DIAG_SECUN': '0000'},
                {'N_AIH': '2', 'DIAG_PRINC': 'I219', 'DIAG_SECUN': 'N18'}])
    for i, t in ((1, '1'), (2, '2'), (3, '1'), (4, '1'), (5, '1')):
        raw['TPDISEC%d' % i] = t
    r = sih.reduz_competencia(raw, 201803)
    c = r['completo'].set_index('id_aih')
    assert (c.loc['1', 'diag_sec'], c.loc['1', 'diag_sec_tipo'], c.loc['1', 'diag_secun']) == ('I10;E119', '2;1', '')
    assert c.loc['2', 'diag_secun'] == 'N18'
    t = r['contagens']['_total']
    assert t['secundarios_invalidos'] == 3 and t['secun_validos'] == 1
    assert r['contagens']['DIAGSEC'] == {'0000': 1, 'i10': 1, '9999': 1, 'R5': 1, 'E119': 1}
    assert r['contagens']['DIAG_SECUN'] == {'0000': 1, 'N18': 1}
    assert r['contagens']['TPDISEC'] == {'2': 1, '1': 1}
    assert list(sih.cid_valido(['I10', ' j189 ', '0000', 'R5', '', 'A00X'])) == [True, True, False, False, False,
                                                                               True]


def test_fill_rate_over_diagsec_only():
    """The TPDISEC fill rate is the share of DIAGSEC1-9 diagnoses typed pre-existing or acquired; DIAG_SECUN, which
    has no type, does not enter it. The report counts of a file: COD_IDADE, CAR_INT and SEXO of the four-condition
    rows."""
    assert sih.taxa_tipo({'1': 8, '2': 1, '': 1}) == 0.9 and np.isnan(sih.taxa_tipo({}))
    raw = crua([{'N_AIH': '1', 'DIAG_PRINC': 'I219', 'DIAGSEC1': 'E119', 'DIAG_SECUN': 'N189', 'COD_IDADE': '5'},
                {'N_AIH': '2', 'DIAG_PRINC': 'I219', 'DIAGSEC1': 'I10', 'SEXO': '3', 'CAR_INT': '01'},
                {'N_AIH': '3', 'DIAG_PRINC': 'A09', 'DIAGSEC1': 'I10', 'SEXO': '0'}])
    raw['TPDISEC1'] = ['1', '', '1']
    r = sih.reduz_competencia(raw, 201803)
    assert r['contagens']['TPDISEC'] == {'1': 1, '': 1} and sih.taxa_tipo(r['contagens']['TPDISEC']) == 0.5
    assert r['contagens']['SEXO'] == {'1': 1, '3': 1} and r['contagens']['CAR_INT'] == {'02': 1, '01': 1}
    assert r['contagens']['COD_IDADE'] == {'5': 1, '4': 1}


def test_only_four_conditions_in_base_but_all_admissions_counted():
    raw = crua([{'N_AIH': '1', 'DIAG_PRINC': 'I219'}, {'N_AIH': '2', 'DIAG_PRINC': 'O800', 'DT_INTER': '20180415'},
                {'N_AIH': '3', 'DIAG_PRINC': 'A09', 'DT_INTER': '20180415', 'CNES': '9'}])
    r = sih.reduz_competencia(raw, 201803)
    assert r['completo']['id_aih'].tolist() == ['1']
    assert sorted(r['admissoes']['id_aih']) == ['1', '2', '3']
    assert set(r['admissoes'].columns) == {'id_aih', 'competencia', 'cnes', 'mes_inter'}
    assert sorted(r['admissoes']['mes_inter']) == ['201803', '201804', '201804']


def test_age_in_base_is_in_years():
    raw = crua([{'N_AIH': '1', 'DIAG_PRINC': 'J189', 'IDADE': '30', 'COD_IDADE': '2'},
                {'N_AIH': '2', 'DIAG_PRINC': 'J189', 'IDADE': '45', 'COD_IDADE': '4'}])
    c = sih.reduz_competencia(raw, 201803)['completo'].set_index('id_aih')
    assert c.loc['1', 'idade'] < 1 and c.loc['2', 'idade'] == 45


def test_missing_required_column_names_the_file():
    raw = crua([{'N_AIH': '1', 'DIAG_PRINC': 'I219'}]).drop(columns=['MORTE'])
    with pytest.raises(KeyError, match='MORTE'):
        sih.reduz_competencia(raw, 201803)


def test_volume_hospital_counts_adult_urgent_ident1():
    base = pd.DataFrame({'id_aih': list('abcdef'), 'cnes': ['1', '1', '1', '1', '2', '1'],
                         'idade': [50, 17.9, 18, 70, 80, 60], 'car_int': ['02', '02', '2', '01', '', '05'],
                         'dt_inter': ['20180101', '20180102', '20180103', '20180104', '20190105', '20190106'],
                         'condicao': ['iam', 'iam', 'iam', 'iam', 'avc', 'iam']})
    v = sih.volume_hospital(base).set_index(['cnes', 'ano', 'condicao'])['n']
    assert v.loc[('1', 2018, 'iam')] == 2        # a (50) and c (18, code '2'); b is under 18, d is elective
    assert v.loc[('2', 2019, 'avc')] == 1 and v.loc[('1', 2019, 'iam')] == 1
    assert list(sih.volume_hospital(base).columns) == ['cnes', 'ano', 'condicao', 'n']


def test_volume_mes_counts_dedup_admissions():
    adm = pd.DataFrame({'id_aih': list('abcd'), 'cnes': ['1', '1', '1', '2'],
                        'mes_inter': ['201801', '201801', '201802', '201801']})
    v = sih.volume_hospital_mes(adm).set_index(['cnes', 'mes'])['n']
    assert v.loc[('1', '201801')] == 2 and v.loc[('1', '201802')] == 1 and v.loc[('2', '201801')] == 1


def _bytes(caminho):
    with open(caminho, 'rb') as f:
        return f.read()


def _grava_parte_de(pasta, nome, linhas):
    """A part written from raw RD-like rows (crua), as processa_parte would write it."""
    competencia = (2000 + int(nome[4:6])) * 100 + int(nome[6:8])
    r = sih.reduz_competencia(crua(linhas), competencia)
    base, desf = sih.separa(r['completo'])
    adm = sih._compacta(r['admissoes'])
    r['contagens']['_total'].update(compacta=len(r['admissoes']) - len(adm), admissoes=len(adm))
    sih.grava_parte(pasta, nome, {'base': base, 'desfechos': desf, 'admissoes': adm,
                                  'contagens': sih._contagens_frame(r['contagens'])})


def test_id_unique_across_years(tmp_path):
    """An AIH found again in a later year leaves the earlier year's base and sealed files (the later competence
    stays); within a year the latest competence stays. Ids beyond 32 bits (13 digits) are compared as int64."""
    d = str(tmp_path)
    grande = '5218100000017'                                  # > 2**31
    _grava_parte_de(d, 'RDGO1806', [{'N_AIH': '1', 'DIAG_PRINC': 'I219'}, {'N_AIH': grande, 'DIAG_PRINC': 'I219'},
                                    {'N_AIH': '7', 'DIAG_PRINC': 'I219', 'CNES': '1'}])
    _grava_parte_de(d, 'RDGO1807', [{'N_AIH': '7', 'DIAG_PRINC': 'I219', 'CNES': '2'}])
    _grava_parte_de(d, 'RDGO1901', [{'N_AIH': grande, 'DIAG_PRINC': 'I219'}, {'N_AIH': '3', 'DIAG_PRINC': 'I219'}])
    r19 = sih.monta_ano(d, 2019, ['RDGO1901'], [2018, 2019])
    r18 = sih.monta_ano(d, 2018, ['RDGO1806', 'RDGO1807'], [2018, 2019])
    assert (r18['duplicadas_base'], r18['em_ano_posterior'], r19['em_ano_posterior']) == (1, 1, 0)
    b18 = sih.le_derivado(os.path.join(d, 'base_2018.csv.gz'))
    b19 = sih.le_derivado(os.path.join(d, 'base_2019.csv.gz'))
    d18 = sih.le_derivado(os.path.join(d, 'desfechos_2018.csv.gz'))
    assert sorted(b18['id_aih']) == ['1', '7'] and sorted(b19['id_aih']) == ['3', grande]
    assert sorted(d18['id_aih']) == ['1', '7']
    assert b18.set_index('id_aih').loc['7', 'cnes'] == '2'                    # the later competence of 2018
    ids18 = pd.read_csv(os.path.join(d, 'ids_2018.csv.gz'), dtype={'id_aih': 'int64'})['id_aih'].tolist()
    assert ids18 == [1, 7]
    # assembling again gives the same files
    antes = _bytes(os.path.join(d, 'base_2018.csv.gz'))
    sih.monta_ano(d, 2018, ['RDGO1806', 'RDGO1807'], [2018, 2019])
    assert _bytes(os.path.join(d, 'base_2018.csv.gz')) == antes


def test_membership_equals_isin():
    """contidos (binary search in the sorted later ids) is np.isin on int64 ids beyond 32 bits."""
    rng = np.random.default_rng(6)
    posteriores = np.unique(rng.integers(5200000000000, 5200000100000, 5000))
    ids = rng.integers(5200000000000 - 10, 5200000100010, 20000)
    assert (sih.contidos(ids, posteriores) == np.isin(ids, posteriores)).all()
    assert not sih.contidos(ids, np.empty(0, dtype='int64')).any() and len(sih.contidos([], posteriores)) == 0


def test_kept_rows_equal_deduplica():
    """mantidos (numpy, int64 ids) keeps the rows of deduplica: the latest competence, ties to the last row."""
    rng = np.random.default_rng(4)
    ids = rng.integers(5200000000000, 5200000000400, 3000)
    comp = rng.choice([201801, 201802, 201803], 3000)
    df = pd.DataFrame({'id_aih': ids, 'competencia': comp, 'linha': np.arange(3000)})
    ref, _ = sih.deduplica(df)
    m = sih.mantidos(ids, comp)
    assert sorted(df.loc[m, 'linha']) == sorted(ref['linha'])


def test_streaming_volumes_equal_whole_frame_volumes(tmp_path):
    """The volume file built from the base files read in small blocks equals volume_hospital on all base rows at
    once (the counts of the first version)."""
    rng = np.random.default_rng(2)
    d = str(tmp_path)
    bases = []
    for ano in (2018, 2019):
        n = 700
        b = pd.DataFrame({'id_aih': ['%d%07d' % (ano, i) for i in range(n)], 'competencia': '%d06' % ano,
                          'cnes': rng.choice(['0000001', '0000002', '0000003'], n), 'munic_res': '520870',
                          'munic_mov': '520870', 'idade': rng.choice(['10.0', '17.9', '18.0', '65.0', ''], n),
                          'sexo': '1', 'diag_princ': 'I219', 'diag_sec': '', 'diag_sec_tipo': '', 'diag_secun': '',
                          'car_int': rng.choice(['01', '1', '02', '', '05'], n),
                          'dt_inter': rng.choice(['%d1231' % (ano - 1), '%d0315' % ano, 'x'], n),
                          'condicao': rng.choice(['iam', 'avc', 'ic', 'pneumonia'], n)})[sih.BASE_COLS]
        sih.grava_csv(b, os.path.join(d, 'base_%d.csv.gz' % ano))
        sih.grava_csv(pd.DataFrame({'cnes': ['0000001'], 'mes': ['%d03' % ano], 'n': [5]}),
                      os.path.join(d, 'volume_mes_%d.csv.gz' % ano))
        bases.append(sih.le_derivado(os.path.join(d, 'base_%d.csv.gz' % ano)))
    sih.refaz_volumes(d, [2018, 2019], bloco=97)
    novo = sih.le_derivado(os.path.join(d, 'volume_hospital.csv.gz'))
    velho = sih.volume_hospital(pd.concat(bases, ignore_index=True)).astype(str)
    pd.testing.assert_frame_equal(novo, velho)
    mes = sih.le_derivado(os.path.join(d, 'volume_hospital_mes.csv.gz'))
    assert mes.to_dict('records') == [{'cnes': '0000001', 'mes': '201803', 'n': '5'},
                                      {'cnes': '0000001', 'mes': '201903', 'n': '5'}]


def test_csv_round_trip_keeps_strings(tmp_path):
    df = pd.DataFrame({'id_aih': ['0123456789012'], 'diag_sec': [''], 'cnes': ['0012345']})
    p = str(tmp_path / 'x.csv.gz')
    sih.grava_csv(df, p)
    out = sih.le_derivado(p)
    assert out['id_aih'].tolist() == ['0123456789012'] and out['diag_sec'].tolist() == [''] \
        and out['cnes'].tolist() == ['0012345']


def test_no_print_mentions_an_outcome_column():
    """Sealing: the script must not print or count an outcome column."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'code', '01_sih.py'),
              encoding='utf-8') as f:
        fonte = f.read()
    for i, linha in enumerate(fonte.splitlines(), 1):
        if re.search(r'\bprint\(|\.value_counts\(|\.describe\(|\.sum\(|\.mean\(', linha):
            assert not re.search(r"morte|cobranca|dias_perm|dt_saida|uti_dias|val_tot|MORTE|COBRANCA|DIAS_PERM|"
                                 r"DT_SAIDA|UTI_MES_TO|VAL_TOT", linha), 'line %d: %s' % (i, linha)


CAMPOS_DBF = [('N_AIH', 'C', 13), ('IDENT', 'C', 1), ('CNES', 'C', 7), ('MUNIC_RES', 'C', 6), ('MUNIC_MOV', 'C', 6),
              ('IDADE', 'N', 2), ('COD_IDADE', 'C', 1), ('SEXO', 'C', 1), ('DIAG_PRINC', 'C', 4),
              ('CAR_INT', 'C', 2), ('DT_INTER', 'C', 8), ('DT_SAIDA', 'C', 8), ('MORTE', 'N', 1),
              ('COBRANCA', 'C', 2), ('DIAS_PERM', 'N', 5), ('UTI_MES_TO', 'N', 3), ('VAL_TOT', 'N', 14),
              ('DIAGSEC1', 'C', 4), ('TPDISEC1', 'C', 1), ('DIAG_SECUN', 'C', 4)]


def _linha(aih, ident='1', cid='I219', car='02', idade='60', dt='20180310', morte='0', sec='', tp=''):
    return [aih, ident, '2077485', '520870', '520870', idade, '4', '1', cid, car, dt, '20180320', morte, '11',
            '10', '0', '1000.00', sec, tp, '0000']


@pytest.fixture
def rd(tmp_path, monkeypatch):
    """A repository root with synthetic RD files (plain DBF standing in for the .dbc) of one state, GO: processing
    months 01-12/2018 and 01-02/2019 (the download list is cut to them). AIH ...01 is processed in 03/2018, again in
    04/2018 (its record wins within 2018) and again in 01/2019 (2019 wins); ...02 is not a condition; ...03 is a long
    stay; ...04 is elective. The decompression is a copy and gcc is not called."""
    from test_dbc import escreve_dbf
    monkeypatch.setattr(sih.dl, 'UFS', ['GO'])
    monkeypatch.setattr(sih.dl, 'MESES_RD', [(2018, m) for m in range(1, 13)] + [(2019, 1), (2019, 2)])
    monkeypatch.setattr(sih.dbc, 'dbc_para_dbf', lambda o, d, b: shutil.copy(o, d))
    monkeypatch.setattr(sih.dbc, 'compila_blast', lambda d: 'unused')
    raiz = tmp_path
    raw_dir = raiz / 'data' / 'raw' / 'datasus' / 'sih'
    raw_dir.mkdir(parents=True)
    for a, m in sih.dl.MESES_RD:
        regs = []
        if (a, m) == (2018, 3):
            regs = [_linha('5200000000001'), _linha('5200000000002', cid='A09'), _linha('5200000000003', ident='5')]
        if (a, m) == (2018, 4):
            regs = [_linha('5200000000001', morte='1', sec='E119', tp='1'),
                    _linha('5200000000004', cid='J189', car='01')]
        if (a, m) == (2019, 1):
            regs = [_linha('5200000000001', dt='20181230', sec='I10', tp='1'), _linha('5200000000005', dt='20190105')]
        escreve_dbf(str(raw_dir / ('RDGO%02d%02d.dbc' % (a % 100, m))), CAMPOS_DBF, regs)
    return raiz


def _arquivos(raiz):
    s = raiz / 'data' / 'derived' / 'sih'
    return {p.name: p.read_bytes() for p in sorted(s.iterdir()) if p.is_file()}


def test_end_to_end_on_synthetic_dbf_files(rd, monkeypatch):
    """The whole path (files -> parts -> years -> volumes) with DBF files standing in for the decompressed .dbc; a
    second call redoes nothing."""
    raiz = rd
    assert sih.main(['--raiz', str(raiz)]) == 0
    s = raiz / 'data' / 'derived' / 'sih'
    base = sih.le_derivado(str(s / 'base_2018.csv.gz'))
    desf = sih.le_derivado(str(s / 'desfechos_2018.csv.gz'))
    assert sorted(base['id_aih']) == ['5200000000004']                   # ...01 went to 2019
    b19 = sih.le_derivado(str(s / 'base_2019.csv.gz')).set_index('id_aih')
    assert sorted(b19.index) == ['5200000000001', '5200000000005']
    assert (b19.loc['5200000000001', 'diag_sec'], b19.loc['5200000000001', 'diag_sec_tipo']) == ('I10', '1')
    assert b19.loc['5200000000001', 'diag_secun'] == '' and b19.loc['5200000000001', 'competencia'] == '201901'
    assert not set(SIGILOSAS) & set(base.columns) and list(desf.columns) == ['id_aih'] + SIGILOSAS
    assert sorted(desf['id_aih']) == ['5200000000004']
    d19 = sih.le_derivado(str(s / 'desfechos_2019.csv.gz')).set_index('id_aih')
    assert sorted(d19.index) == ['5200000000001', '5200000000005']
    vol = sih.le_derivado(str(s / 'volume_hospital.csv.gz'))
    assert vol.to_dict('records') == [{'cnes': '2077485', 'ano': '2018', 'condicao': 'iam', 'n': '1'},
                                      {'cnes': '2077485', 'ano': '2019', 'condicao': 'iam', 'n': '1'}]
    mes = sih.le_derivado(str(s / 'volume_hospital_mes.csv.gz'))
    # 2018: AIH 1 once (its months 201803 and 201803), 2 and 4; 2019: AIH 1 again (month 201812) and 5
    assert sorted(mes.itertuples(index=False)) == [('2077485', '201803', '3'), ('2077485', '201812', '1'),
                                                   ('2077485', '201901', '1')]
    assert 'morte' not in (s / 'volume_hospital.csv.gz').read_bytes().decode('latin-1')
    assert len(list((s / 'partes').iterdir())) == 4 * 14
    # a second call redoes no part, no year and no volume file
    antes = _arquivos(raiz)
    feitas = []
    processa = sih.processa_parte
    monkeypatch.setattr(sih, 'processa_parte', lambda *a: feitas.append(a[1]) or processa(*a))
    assert sih.main(['--raiz', str(raiz)]) == 0
    assert feitas == [] and _arquivos(raiz) == antes


def test_resume_within_budget_gives_the_same_files(rd, tmp_path, monkeypatch):
    """With a clock (each part and each year takes 10 s, budget 45 s), a call stops before a part that would not end
    within the budget (the time used plus the longest part so far) and the next calls resume from the parts written;
    2019 (its parts are reduced first) is assembled as soon as its parts exist, 2018 when its last part is written,
    then the volume files; the final files are the same bytes as those of one long call."""
    longo = tmp_path / 'longo'
    shutil.copytree(str(rd), str(longo))
    assert sih.main(['--raiz', str(longo)]) == 0
    referencia = _arquivos(longo)
    agora = [0.0]
    processa = sih.processa_parte
    monta = sih.monta_ano

    def lenta(*a):
        agora[0] += 10.0
        return processa(*a)

    def montagem(*a):
        agora[0] += 10.0
        return monta(*a)
    monkeypatch.setattr(sih, 'processa_parte', lenta)
    monkeypatch.setattr(sih, 'monta_ano', montagem)
    chamadas = []
    for _ in range(10):
        r = sih.executa(str(rd), 45, relogio=lambda: agora[0])
        chamadas.append((len(r['feitas']), sorted(r['anos_montados']), r['volumes']))
        agora[0] += 1000.0
        if not r['tempo_esgotado']:
            break
    assert chamadas == [(4, [2019], ''), (4, [], ''), (4, [], ''), (2, [2018], 'escritos')]
    assert _arquivos(rd) == referencia


def test_cut_call_leaves_no_partial_part(rd, monkeypatch):
    """A call cut while a part is being written (here: the rename of its base file fails) leaves no part that
    counts as done; its temporary files are removed by the next call, which writes the part again."""
    s = rd / 'data' / 'derived' / 'sih' / 'partes'
    real = os.replace

    def falha(origem, destino):
        if os.path.basename(str(destino)) == 'base_RDGO1903.csv.gz':
            raise KeyboardInterrupt('cut')
        if os.path.basename(str(destino)).startswith('base_RDGO1902'):
            raise KeyboardInterrupt('cut')
        return real(origem, destino)
    monkeypatch.setattr(sih.os, 'replace', falha)
    with pytest.raises(KeyboardInterrupt):
        sih.executa(str(rd), 1000)
    monkeypatch.setattr(sih.os, 'replace', real)
    assert not (s / 'base_RDGO1902.csv.gz').exists() and (s / 'desfechos_RDGO1902.csv.gz').exists()
    assert not sih.feita(str(rd / 'data' / 'derived' / 'sih'), 'RDGO1902')
    assert [p.name for p in s.iterdir() if '.tmp' in p.name]                 # left behind by the cut
    feitas = []
    processa = sih.processa_parte
    monkeypatch.setattr(sih, 'processa_parte', lambda *a: feitas.append(a[1]) or processa(*a))
    assert sih.main(['--raiz', str(rd)]) == 0
    assert feitas[0] == 'RDGO1902' and not [p.name for p in s.iterdir() if '.tmp' in p.name]


def test_year_waits_for_every_part_and_unpublished_files_need_the_flag(rd):
    """A year is assembled only when every part exists. A missing RD file holds its year and every earlier year and
    stops the run (FileNotFoundError); a file the downloader reported missing on the server (DATA_MISSING.txt) is
    listed and stops the run until --aceitar-nao-publicados, which assembles the year without it. --ufs and --anos
    choose the files reduced; the years cover the whole period."""
    raiz = str(rd)
    s = rd / 'data' / 'derived' / 'sih'
    os.remove(str(rd / 'data' / 'raw' / 'datasus' / 'sih' / 'RDGO1902.dbc'))
    with pytest.raises(FileNotFoundError, match='RDGO1902'):
        sih.main(['--raiz', raiz])
    assert len(list((s / 'partes').glob('base_*'))) == 13 and not list(s.glob('base_*'))
    sih.dl.grava_ausentes({'data/raw/datasus/sih/RDGO1902.dbc': '2026-11-30'}, raiz)
    with pytest.raises(FileNotFoundError, match='aceitar-nao-publicados'):
        sih.main(['--raiz', raiz])
    assert not list(s.glob('base_*'))
    assert sih.main(['--raiz', raiz, '--aceitar-nao-publicados']) == 0
    assert sorted(p.name for p in s.glob('base_*')) == ['base_2018.csv.gz', 'base_2019.csv.gz']
    # a subset of the files: only those are reduced
    for p in (s / 'partes').iterdir():
        os.remove(str(p))
    r = sih.executa(raiz, 1000, ufs=['GO'], anos=[2018])
    assert len(r['feitas']) == 12 and r['anos_montados'] == []


def test_so_volume_rebuilds_from_base_files(rd):
    raiz = str(rd)
    assert sih.main(['--raiz', raiz]) == 0
    vol = rd / 'data' / 'derived' / 'sih' / 'volume_hospital.csv.gz'
    antes = vol.read_bytes()
    os.remove(str(vol))
    assert sih.main(['--raiz', raiz, '--so-volume']) == 0 and vol.read_bytes() == antes
