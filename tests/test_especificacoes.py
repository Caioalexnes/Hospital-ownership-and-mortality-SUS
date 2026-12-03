"""Tests of code/especificacoes.py: the registered estimates of the pre-analysis plan (no data read)."""
import importlib

import pandas as pd
import pytest

S = importlib.import_module('especificacoes')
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
    assert c12['caminho'] == 'iv' and c12['desfechos'] == ('morte',)
    assert c12['exclui_condicoes'] == ('ic',)
    assert 'ic' not in c12['amostras'] and c12['amostras'] == ('conjunta',)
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
    assert 'morte_ou_transferencia' in _por_nome(S.estimativas(), 'principal')['desfechos']
    c11 = [e for e in S.estimativas() if e['especificacao'] == 'c11_diag4']
    assert sorted(e['caminho'] for e in c11) == ['ajuste', 'iv']


def test_paths_use_phase1_specs():
    est = S.estimativas()
    p = _por_nome(est, 'principal')
    assert p['fes'] == PE.fes('principal') and p['controles'] == PE.CONTROLES
    assert p['endogenas'] == E.ENDOGENAS and p['instrumentos'] == E.INSTRUMENTOS and p['flag'] == 'amostra_iv'
    assert p['desfechos'] == ('morte', 'transferencia', 'dias', 'morte_ou_transferencia')
    assert p['amostras'] == ('conjunta',) + CONDICOES and p['amostra_arquivo'] == 'amostra' and p['filtro'] is None
    assert p['anos'] == [2015, 2016, 2017, 2018, 2019, 2022, 2023, 2024, 2025]
    a = _por_nome(est, 'ajuste')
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
        assert e['amostra_arquivo'] == arq and e['desfechos'] == ('morte',) and e['amostras'] == ('conjunta',)
    for e in est:
        assert set(e) >= {'caminho', 'especificacao', 'amostra_arquivo', 'filtro', 'fes', 'controles', 'endogenas',
                          'instrumentos', 'flag', 'anos', 'desfechos', 'amostras', 'familia'}
        assert e['familia'] in (None, 'holm')
        if e['caminho'] == 'ajuste':
            assert e['controles'] == [] and e['instrumentos'] == []
        else:
            assert e['controles'] == PE.CONTROLES


def test_filters():
    d = pd.DataFrame({'capital': [True, False, False], 'munic_mov': [1, 2, 3], 'munic_res': [1, 5, 3]})
    assert S.aplica_filtro(d, None) is d or S.aplica_filtro(d, None).equals(d)
    assert S.aplica_filtro(d, 'sem_capitais').index.tolist() == [1, 2]
    assert S.aplica_filtro(d, 'proprio_municipio').index.tolist() == [0, 2]
    with pytest.raises(ValueError):
        S.aplica_filtro(d, 'outro')
