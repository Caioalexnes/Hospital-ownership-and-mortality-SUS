"""Tests of code/especificacoes.py: the registered estimates of the pre-analysis plan (no data read)."""
import importlib
import io

import pandas as pd
import pytest

S = importlib.import_module('especificacoes')
A = importlib.import_module('06_amostra')
E = importlib.import_module('05_estimadores')
PE = importlib.import_module('07_primeiro_estagio')
PO = importlib.import_module('08_poder')

NOMES = {'principal', 'ajuste', 'c1_com_covid', 'c2_regiao_saude_ano', 'c3_sem_capitais', 'c4_minimo6',
         'c4_minimo24', 'c6_com_eletivas', 'c7_charlson_todos', 'c8_dois_tipos', 'c9a_so_contratos',
         'c9b_sem_duvida', 'c9c_continuo', 'c10_proprio_municipio', 'c11_diag4'}
CONDICOES = ('iam', 'avc', 'ic', 'pneumonia')


def _por_nome(lista, nome, caminho=None):
    r = [e for e in lista if e['especificacao'] == nome and (caminho is None or e['caminho'] == caminho)]
    assert len(r) == 1
    return r[0]


def test_c12_only_when_flagged():
    assert 'c12_sem_sinalizadas' not in {e['especificacao'] for e in S.estimativas()}
    assert 'c12_sem_sinalizadas' not in {e['especificacao'] for e in S.estimativas(())}
    c12 = _por_nome(S.estimativas(('ic',)), 'c12_sem_sinalizadas')
    assert c12['caminho'] == 'iv' and c12['celulas'] == (('morte', 'conjunta'),)
    assert c12['exclui_condicoes'] == ('ic',)
    assert all('ic' != a for _, a in c12['celulas'])
    with pytest.raises(ValueError):
        S.estimativas(CONDICOES)
    with pytest.raises(ValueError):
        S.estimativas(('nao_existe',))
    # three of four flagged is still estimable
    assert _por_nome(S.estimativas(CONDICOES[:3]), 'c12_sem_sinalizadas')['exclui_condicoes'] == CONDICOES[:3]


def test_primary_family():
    f = S.familias()['primaria']
    assert sorted(f) == [('iv', 'principal', 'morte', 'conjunta', 'filantropico'),
                         ('iv', 'principal', 'morte', 'conjunta', 'lucrativo')]


def test_condition_families_have_four():
    fam = S.familias()
    for tipo in ('filantropico', 'lucrativo'):
        m = fam['condicao_' + tipo]
        assert len(m) == 4
        assert {x[3] for x in m} == set(CONDICOES)
        assert all(x[:3] == ('iv', 'principal', 'morte') and x[4] == tipo for x in m)
    for nome in ('transferencia', 'dias'):
        m = fam[nome]
        assert sorted(m) == [('iv', 'principal', nome, 'conjunta', 'filantropico'),
                             ('iv', 'principal', nome, 'conjunta', 'lucrativo')]
    assert set(fam) == {'primaria', 'condicao_filantropico', 'condicao_lucrativo', 'transferencia', 'dias'}


def test_every_check_listed():
    nomes = {e['especificacao'] for e in S.estimativas()}
    assert nomes == NOMES
    assert 'c12_sem_sinalizadas' in {e['especificacao'] for e in S.estimativas(('avc',))}
    assert ('morte_ou_transferencia', 'conjunta') in _por_nome(S.estimativas(), 'principal')['celulas']
    c11 = [e for e in S.estimativas() if e['especificacao'] == 'c11_diag4']
    assert sorted(e['caminho'] for e in c11) == ['ajuste', 'iv']


def test_paths_use_phase1_specs():
    est = S.estimativas()
    p = _por_nome(est, 'principal')
    assert p['fes'] == PE.fes('principal') and p['controles'] == PE.CONTROLES
    assert p['endogenas'] == E.ENDOGENAS and p['instrumentos'] == E.INSTRUMENTOS and p['flag'] == 'amostra_iv'
    assert len(p['celulas']) == 8 and len(set(p['celulas'])) == 8
    assert set(p['celulas']) == ({('morte', a) for a in ('conjunta',) + CONDICOES}
                                 | {(d, 'conjunta') for d in ('transferencia', 'dias', 'morte_ou_transferencia')})
    assert p['amostra_arquivo'] == 'amostra' and p['filtro'] is None
    assert p['anos'] == [2015, 2016, 2017, 2018, 2019, 2022, 2023, 2024, 2025]
    a = _por_nome(est, 'ajuste')
    assert a['celulas'] == p['celulas'] and len(a['celulas']) == 8
    assert a['caminho'] == 'ajuste' and a['fes'] == PO.FES_AJUSTE
    assert a['instrumentos'] == [] and a['flag'] is None and a['endogenas'] == E.ENDOGENAS
    assert _por_nome(est, 'c8_dois_tipos')['flag'] == 'amostra_iv2'
    assert _por_nome(est, 'c8_dois_tipos')['endogenas'] == PE.DESENHOS['2tipos'][0]
    assert _por_nome(est, 'c8_dois_tipos')['fes'] == PE.fes('principal_2tipos')


def test_variants():
    est = S.estimativas()
    assert _por_nome(est, 'c1_com_covid')['anos'] == list(range(2015, 2026))
    assert [e['especificacao'] for e in est if e['anos'] == list(range(2015, 2026))] == ['c1_com_covid']
    assert _por_nome(est, 'c2_regiao_saude_ano')['fes'] == [['regiao_ano']] + PE.FES_PACIENTE + [[PE.CHARLSON]]
    assert _por_nome(est, 'c7_charlson_todos')['fes'][-1] == ['charlson_todos_cat']
    assert ['diag3'] not in _por_nome(est, 'c11_diag4', 'iv')['fes']
    assert ['diag4'] in _por_nome(est, 'c11_diag4', 'iv')['fes']
    assert PO.FES_AJUSTE.count(['diag3']) == 1 and ['diag4'] in _por_nome(est, 'c11_diag4', 'ajuste')['fes']
    assert _por_nome(est, 'c3_sem_capitais')['filtro'] == 'sem_capitais'
    c10 = _por_nome(est, 'c10_proprio_municipio')
    assert c10['caminho'] == 'ajuste' and c10['filtro'] == 'proprio_municipio'
    for nome, arq in (('c4_minimo6', 'amostra_minimo6'), ('c4_minimo24', 'amostra_minimo24'),
                      ('c6_com_eletivas', 'amostra_com_eletivas'), ('c9a_so_contratos', 'amostra_so_contratos'),
                      ('c9b_sem_duvida', 'amostra_sem_duvida'), ('c9c_continuo', 'amostra_continuo')):
        e = _por_nome(est, nome)
        assert e['amostra_arquivo'] == arq and e['celulas'] == (('morte', 'conjunta'),)
    for e in est:
        assert set(e) >= {'caminho', 'especificacao', 'amostra_arquivo', 'filtro', 'fes', 'controles', 'endogenas',
                          'instrumentos', 'flag', 'anos', 'celulas', 'exclui_condicoes'}
        assert 'familia' not in e and 'desfechos' not in e
        assert e['exclui_condicoes'] == () or e['especificacao'] == 'c12_sem_sinalizadas'
        assert all(f is not g for f in e['fes'] for g in PE.FES_PACIENTE)
        if e['caminho'] == 'ajuste':
            assert e['controles'] == [] and e['instrumentos'] == []
        else:
            assert e['controles'] == PE.CONTROLES


def test_filters():
    d = pd.DataFrame({'capital': [True, False, False, None], 'munic_mov': [1, 2, 3, 4], 'munic_res': [1, 5, 3, 4]})
    d['capital'] = d['capital'].astype('boolean')
    assert S.aplica_filtro(d, None).equals(d)
    assert S.aplica_filtro(d, 'sem_capitais').index.tolist() == [1, 2, 3]   # missing capital: kept
    assert S.aplica_filtro(d, 'proprio_municipio').index.tolist() == [0, 2, 3]
    with pytest.raises(ValueError):
        S.aplica_filtro(d, 'outro')


def _amostra():
    """A toy sample read back with the project's types (categories with different sets, a missing munic_mov)."""
    csv = io.StringIO(
        'munic_res,munic_mov,ano,condicao,capital,amostra_iv,amostra_iv2\n'
        '100,100,2015,iam,False,True,True\n'      # 0
        '100,200,2016,avc,True,True,True\n'       # 1
        '300,,2017,ic,False,True,False\n'         # 2: missing munic_mov
        '300,300,2020,iam,False,True,True\n'      # 3: covid year
        '400,400,2022,ic,False,False,True\n'      # 4: outside the IV sample
        '400,400,2025,pneumonia,False,True,True\n')  # 5
    tipos = {c: A.TIPOS_COLUNAS[c] for c in ('munic_res', 'munic_mov', 'condicao')}
    return pd.read_csv(csv, dtype={**tipos, 'capital': 'boolean', 'ano': 'int16'},
                       true_values=['True'], false_values=['False'])


def test_filters_categorical_sample():
    d = _amostra()
    assert set(d['munic_res'].cat.categories) != set(d['munic_mov'].cat.categories)
    assert S.aplica_filtro(d, 'proprio_municipio').index.tolist() == [0, 3, 4, 5]
    assert S.aplica_filtro(d, 'sem_capitais').index.tolist() == [0, 2, 3, 4, 5]


def test_seleciona():
    d = _amostra()
    est = S.estimativas(('ic',))
    p = _por_nome(est, 'principal')
    assert S.seleciona(d, p, 'conjunta').index.tolist() == [0, 1, 2, 5]      # years, flag amostra_iv
    assert S.seleciona(d, p, 'ic').index.tolist() == [2]
    assert S.seleciona(d, p, 'iam').index.tolist() == [0]
    c12 = _por_nome(est, 'c12_sem_sinalizadas')
    assert S.seleciona(d, c12, 'conjunta').index.tolist() == [0, 1, 5]       # ic left out
    with pytest.raises(ValueError):
        S.seleciona(d, c12, 'ic')
    assert S.seleciona(d, _por_nome(est, 'c1_com_covid'), 'conjunta').index.tolist() == [0, 1, 2, 3, 5]
    assert S.seleciona(d, _por_nome(est, 'c3_sem_capitais'), 'conjunta').index.tolist() == [0, 2, 5]
    aj = _por_nome(est, 'ajuste')                                              # no flag
    assert S.seleciona(d, aj, 'conjunta').index.tolist() == [0, 1, 2, 4, 5]
    assert S.seleciona(d, _por_nome(est, 'c10_proprio_municipio'), 'conjunta').index.tolist() == [0, 4, 5]
    assert S.seleciona(d, _por_nome(est, 'c8_dois_tipos'), 'conjunta').index.tolist() == [0, 1, 4, 5]
