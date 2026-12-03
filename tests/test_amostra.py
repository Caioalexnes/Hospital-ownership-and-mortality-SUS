"""Tests of code/06_amostra.py (analysis sample) and code/07_primeiro_estagio.py (first stage), on synthetic frames
and files only. No real file and no outcome is read.

`mundo` builds a synthetic world (municipalities, hospitals by month, distances from code/04_distancias.py and
admissions whose hospital type follows distance); the end-to-end test writes it under a temporary directory and
runs both scripts there. The same generator, with national sizes, measured the memory of both scripts (task report).
"""
import importlib
import os
import re

import numpy as np
import pandas as pd
import pytest
from scipy import stats
from scipy.spatial import cKDTree

A = importlib.import_module('06_amostra')
PE = importlib.import_module('07_primeiro_estagio')
C = importlib.import_module('comum')
D = importlib.import_module('04_distancias')
E = importlib.import_module('05_estimadores')
M = importlib.import_module('03_municipios')
sih = importlib.import_module('01_sih')

CODIGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'code')


# ------------------------------------------------------------------ hand-built frames
BASE_COLS = sih.BASE_COLS


def base(linhas):
    """Base rows as 01_sih writes them (every column text). Each row is a dict; unspecified columns get the values
    of an adult urgent AMI admission of March 2018 at hospital 0000001, resident of 520010."""
    padrao = dict(competencia='201803', cnes='0000001', munic_res='520010', munic_mov='520010', idade='67.0',
                  sexo='1', diag_princ='I219', diag_sec='', diag_sec_tipo='', diag_secun='', car_int='02',
                  dt_inter='20180315', condicao='iam')
    return pd.DataFrame([{**padrao, **ln} for ln in linhas], columns=BASE_COLS)


def municipios():
    """Three municipalities: two in GO (one without IDHM), one in DF without coordinates."""
    m = pd.DataFrame({'munic': ['520010', '520020', '530010'], 'munic7': ['5200108', '5200207', '5300108'],
                      'uf': ['GO', 'GO', 'DF'], 'regiao_saude': ['52001', '52002', '53001'],
                      'lat': [-16.0, -16.5, np.nan], 'lon': [-49.0, -49.5, np.nan],
                      'urbanizacao': [0.9, 0.5, 1.0], 'idhm': [0.75, np.nan, 0.82],
                      'capital': [True, False, True]})
    for a in A.ANOS:
        m['populacao_%d' % a] = [1000000.0, 20000.0, 3000000.0]
    return m


def hospitais(meses=('201802', '201803', '201804')):
    """One hospital of each type (and one undefined) in the given months."""
    tipos = {'0000001': 'publico', '0000002': 'filantropico', '0000003': 'lucrativo', '0000004': 'oss',
             '0000005': 'indefinido'}
    return pd.DataFrame([dict(cnes=c, competencia=m, tipo=t) for c, t in tipos.items() for m in meses])


def distancias(anos=(2018,)):
    """Distances of every municipality, year and condition; 530010 has no coordinates (all empty)."""
    linhas = []
    for munic, sem in (('520010', False), ('520020', False), ('530010', True)):
        for a in anos:
            for c in sih.CONDICOES:
                d = dict(d_publico=10.0, d_filantropico=20.0, d_lucrativo=5.0, d_oss=40.0, d_qualquer=5.0)
                if sem:
                    d = {k: np.nan for k in d}
                linhas.append(dict(munic=munic, ano=a, condicao=c, **d, sem_coord_municipio=sem))
    d = pd.DataFrame(linhas)
    d['d_publico_oss'] = d[['d_publico', 'd_oss']].min(axis=1)
    for t in ('filantropico', 'lucrativo', 'oss'):
        d['z_' + t] = d['d_publico'] - d['d_' + t]
    for t in ('filantropico', 'lucrativo'):
        d['z2_' + t] = d['d_publico_oss'] - d['d_' + t]
    return d


def tabelas():
    return A.tabelas(hospitais(), distancias(), municipios())


# ------------------------------------------------------------------ population
def test_population_filters():
    b = base([dict(id_aih='1'),                                                  # kept
              dict(id_aih='2', idade='10.0'),                                    # child
              dict(id_aih='3', car_int='01'),                                    # elective
              dict(id_aih='4', car_int='1'),                                     # elective, not zero-padded
              dict(id_aih='5', diag_princ='I200', condicao='iam'),               # I20: not a condition
              dict(id_aih='6', diag_princ='I200', idade='5.0'),                  # I20 child: counted once, as I20
              dict(id_aih='7', idade=''),                                        # missing age
              dict(id_aih='8', dt_inter='20141230'),                             # admitted before 2015
              dict(id_aih='9', dt_inter='2018'),                                 # invalid date
              dict(id_aih='10', sexo='0'),                                       # sex not valid
              dict(id_aih='11', diag_princ='j18.9', car_int='', sexo='3', idade='18.0')])   # kept: pneumonia
    pop, conta = A.populacao(b)
    assert pop['id_aih'].tolist() == ['1', '11']
    assert conta == {'condicao': 2, 'idade_ausente': 1, 'menor_de_18': 1, 'eletiva': 2, 'data_invalida': 1,
                     'ano_fora_do_periodo': 1, 'sexo_invalido': 1}
    assert list(conta) == list(A.MOTIVOS_POPULACAO)
    r = pop.set_index('id_aih')
    assert r.loc['11', 'condicao'] == 'pneumonia' and r.loc['11', 'diag3'] == 'J18'
    assert r.loc['1', 'sexo'] == 'M' and r.loc['11', 'sexo'] == 'F'
    assert r.loc['1', 'ano'] == 2018 and r.loc['1', 'mes_inter'] == 201803


def test_no_outcome_columns():
    """The sample has none of the sealed outcome columns, even when the input carries one, and exactly the
    documented columns."""
    b = base([dict(id_aih='1'), dict(id_aih='2', cnes='0000002')])
    for c in sih.DESFECHO_COLS:
        b[c] = '1'
    amostra, _ = A.monta(b, tabelas())
    assert not set(sih.DESFECHO_COLS) & set(amostra.columns)
    assert list(amostra.columns) == A.AMOSTRA_COLS


# ------------------------------------------------------------------ residence, type, Charlson, IV sample
def test_munic_res_harmonized():
    s = pd.Series(['355030.0', '3550308', ' 520010 ', '', None, '000000', '12345', '355030.5', '5200108.0'])
    assert A.harmoniza_munic(s).tolist() == ['355030', '355030', '520010', '', '', '000000', '12345', '355030.5',
                                             '520010']


def test_type_by_admission_month():
    h = pd.DataFrame([dict(cnes='0000001', competencia=m, tipo='publico') for m in ('201802', '201803', '201804')]
                     + [dict(cnes='0000002', competencia='201801', tipo='filantropico'),
                        dict(cnes='0000002', competencia='201805', tipo='oss'),
                        dict(cnes='0000005', competencia='201803', tipo='indefinido')])
    tab = A.tabelas(h, distancias(), municipios())
    cnes = pd.Series(['0000001', '0000001', '0000001', '0000001', '0000002', '0000002', '9999999', '', '0000005'])
    mes = pd.Series([201803, 201806, 201808, 201711, 201803, 201806, 201803, 201803, 201803])
    tipo, vizinho = A.tipo_no_mes(cnes, mes, tab)
    # exact month; 2 months after the last; 4 months after (outside the window); 3 months before the first;
    # a tie (201801 and 201805 two months away): the earlier month; one month away; unknown and blank CNES
    assert list(tipo) == ['publico', 'publico', '', 'publico', 'filantropico', 'oss', '', '', 'indefinido']
    assert list(vizinho) == [False, True, False, True, True, True, False, False, False]

    b = base([dict(id_aih='1'), dict(id_aih='2', cnes='9999999'), dict(id_aih='3', cnes='0000005'),
              dict(id_aih='4', dt_inter='20180601'), dict(id_aih='5', dt_inter='20180801')])
    am, conta = A.monta(b, tab)
    assert am['id_aih'].tolist() == ['1', '4']
    assert (conta['sem_cadastro'], conta['tipo_indefinido'], conta['mes_vizinho']) == (2, 1, 1)
    assert am['tipo'].tolist() == ['publico', 'publico']


@pytest.mark.parametrize('diag_sec, pontos', [
    ('', 0), ('I252', 1), ('I25', 0), ('I259', 0), ('I50', 1), ('I099', 1), ('J449', 1), ('F051', 1), ('F05', 0),
    ('E119', 1), ('E112', 2), ('E112;E119', 2), ('e11.2', 2), (' I21 ;J44', 2), ('K703', 1), ('K721', 3),
    ('K703;K721', 3), ('Z944', 1), ('C349', 2), ('C780', 6), ('C349;C780', 6), ('C44', 0), ('C43', 2), ('B20', 6),
    ('B23', 0), ('N18', 2), ('G819', 2), ('G83', 0), ('I252;J449;N189', 4)])
def test_charlson_spot_codes(diag_sec, pontos):
    assert A.charlson(pd.Series([diag_sec]))[0] == pontos


def test_charlson_hierarchy_and_table():
    c = A.comorbidades(pd.Series(['E112;E119', 'K703;K721', 'C349;C780', 'E119;K703;C349']))
    assert c.loc[0, 'diabetes_complicado'] and not c.loc[0, 'diabetes']
    assert c.loc[1, 'figado_grave'] and not c.loc[1, 'figado_leve']
    assert c.loc[2, 'metastase'] and not c.loc[2, 'cancer']
    assert c.loc[3, ['diabetes', 'figado_leve', 'cancer']].all() and c.loc[3].sum() == 3
    assert list(A.categoria_charlson(np.array([0, 1, 2, 3, 7]))) == ['0', '1', '2', '3+', '3+']
    # number of codes and weight of each condition, as in the source (R package comorbidity, charlson_icd10_quan)
    assert {k: (p, len(cs)) for k, (p, cs) in A.CHARLSON.items()} == {
        'infarto': (1, 3), 'insuficiencia_cardiaca': (1, 14), 'vascular_periferica': (1, 13),
        'cerebrovascular': (1, 13), 'demencia': (1, 7), 'pulmonar_cronica': (1, 21), 'reumatica': (1, 9),
        'ulcera_peptica': (1, 4), 'figado_leve': (1, 19), 'diabetes': (1, 25), 'diabetes_complicado': (2, 25),
        'hemiplegia': (2, 12), 'renal': (2, 22), 'cancer': (2, 83), 'figado_grave': (3, 11), 'metastase': (6, 4),
        'aids': (6, 4)}


def test_charlson_pre_existing_only():
    """charlson_pre counts only the secondary diagnoses typed pre-existing; charlson_todos counts all. An acquired
    N19 (renal, 2 points) does not count in charlson_pre; unknown types (blank, 0) do not either."""
    diag, tipos = pd.Series(['N19;J449', 'N19;J449', 'N19', 'J449;E112']), pd.Series(['2;1', '1;1', '', '0;1'])
    assert list(A.charlson(diag, tipos)) == [1, 3, 0, 2]
    assert list(A.charlson(diag)) == [3, 3, 2, 3]
    b = base([dict(id_aih='1', diag_sec='N19;J449', diag_sec_tipo='2;1'),
              dict(id_aih='2', diag_sec='N19;J449;C780', diag_sec_tipo='1;1;2')])
    am, conta = A.monta(b, tabelas())
    r = am.set_index('id_aih')
    assert (r.loc['1', 'charlson_pre'], r.loc['1', 'charlson_todos']) == (1, 3)
    assert (r.loc['2', 'charlson_pre'], r.loc['2', 'charlson_todos']) == (3, 9)
    assert (r.loc['2', 'charlson_pre_cat'], r.loc['2', 'charlson_todos_cat']) == ('3+', '3+')
    assert {k: v for k, v in conta.items() if isinstance(k, tuple)} == {('tipo_secundario', 2018, '1'): 3,
                                                                        ('tipo_secundario', 2018, '2'): 2}


def test_charlson_secun_and_invalid_codes_and_fill_rate():
    """DIAG_SECUN (no type) counts in charlson_todos only; codes that are not valid ICD-10 codes count nowhere; the
    TPDISEC counts behind the fill rate are those of DIAGSEC1-9 only."""
    b = base([dict(id_aih='1', diag_sec='J449;0000', diag_sec_tipo='1;1', diag_secun='N19'),
              dict(id_aih='2', diag_sec='I10;E119', diag_sec_tipo='2;', diag_secun='0000')])
    am, conta = A.monta(b, tabelas())
    r = am.set_index('id_aih')
    assert (r.loc['1', 'charlson_pre'], r.loc['1', 'charlson_todos']) == (1, 3)     # N19 (renal) in todos only
    assert (r.loc['2', 'charlson_pre'], r.loc['2', 'charlson_todos']) == (0, 1)
    tipos = {k[2]: v for k, v in conta.items() if isinstance(k, tuple)}
    assert tipos == {'1': 1, '2': 1, '': 1}                       # J449, I10, E119; not 0000, not DIAG_SECUN
    assert sih.taxa_tipo(tipos) == pytest.approx(2 / 3)
    assert list(A.secundarios(pd.Series(['0000;i10; 9;E11.9']))['codigo']) == ['I10', 'E119']


def test_munic_mov_diag4_and_admission_years():
    """The sample carries munic_mov (harmonized like munic_res) and diag4; a base file of 2026 (processing year) is
    read and its admissions of 2025 kept, those of 2026 counted out (ano_fora_do_periodo)."""
    b = base([dict(id_aih='1', munic_mov='5200108', diag_princ='i21.9', dt_inter='20251220', competencia='202601'),
              dict(id_aih='2', dt_inter='20260105', competencia='202601')])
    tab = A.tabelas(hospitais(meses=('202512', '202601')), distancias(anos=(2025,)), municipios())
    am, conta = A.monta(b, tab)
    assert am['id_aih'].tolist() == ['1'] and conta['ano_fora_do_periodo'] == 1
    r = am.iloc[0]
    assert (r['munic_mov'], r['diag3'], r['diag4'], r['ano']) == ('520010', 'I21', 'I219', 2025)
    assert A.ANOS_ARQUIVOS == list(range(2015, 2027)) and A.ANOS == list(range(2015, 2026))


def test_charlson_drops_own_condition():
    """The admission's own condition, recorded again as a secondary diagnosis, scores nothing: a secondary I21 is
    0 for myocardial infarction in an AMI admission and 1 in a pneumonia admission."""
    diag = pd.Series(['I21', 'I21', 'I50', 'I50', 'I63', 'I63', 'I21;I50;I63'])
    cond = ['iam', 'pneumonia', 'ic', 'iam', 'avc', 'ic', 'pneumonia']
    assert list(A.charlson(diag, condicao=cond)) == [0, 1, 0, 1, 0, 1, 3]
    b = base([dict(id_aih='1', diag_sec='I21;J449', diag_sec_tipo='1;1'),
              dict(id_aih='2', diag_princ='J189', diag_sec='I21;J449', diag_sec_tipo='1;1')])
    r = A.monta(b, tabelas())[0].set_index('id_aih')
    assert r.loc['1', 'charlson_pre'] == 1 and r.loc['1', 'charlson_todos'] == 1
    assert r.loc['2', 'charlson_pre'] == 2 and r.loc['2', 'charlson_todos'] == 2


def test_iv_sample_reasons():
    dist = distancias(anos=(2018,))
    sem_oss = (dist['munic'] == '520010') & (dist['condicao'] == 'ic')
    dist.loc[sem_oss, ['d_oss', 'z_oss']] = np.nan                         # no capable OSS hospital for ic
    tab = A.tabelas(hospitais(meses=('201803', '201903')), dist, municipios())
    b = base([dict(id_aih='1'),                                            # in the IV sample
              dict(id_aih='2', munic_res='5200108'),                       # 7-digit code: in
              dict(id_aih='3', munic_res='520010.0'),                      # float-looking: in
              dict(id_aih='4', munic_res=''),
              dict(id_aih='5', munic_res='12345'),
              dict(id_aih='6', munic_res='000000'),
              dict(id_aih='7', munic_res='999999'),
              dict(id_aih='8', dt_inter='20190310'),                       # no distance row for 2019
              dict(id_aih='9', munic_res='530010'),                        # municipality without coordinates
              dict(id_aih='10', diag_princ='I500'),                        # heart failure: no OSS instrument
              dict(id_aih='11', munic_res='520020')])                      # municipality without IDHM
    am, conta = A.monta(b, tab)
    assert len(am) == 11                                                   # all stay in the population
    r = am.set_index('id_aih')
    assert r['motivo_fora_iv'].to_dict() == {
        '1': '', '2': '', '3': '', '4': 'vazio', '5': 'formato_invalido', '6': 'codigo_zero',
        '7': 'fora_de_municipios', '8': 'sem_distancia', '9': 'municipio_sem_coord', '10': 'sem_instrumento',
        '11': 'sem_covariavel'}
    assert r['amostra_iv'].to_dict() == {i: i in ('1', '2', '3') for i in r.index}
    assert {k: conta[k] for k in A.MOTIVOS_IV} == {k: 1 for k in A.MOTIVOS_IV}
    # the two-type IV sample does not need z_oss: the heart-failure admission without an OSS instrument is in it
    assert r['motivo_fora_iv2'].to_dict() == dict(r['motivo_fora_iv'].to_dict(), **{'10': ''})
    assert r['amostra_iv2'].to_dict() == {i: i in ('1', '2', '3', '10') for i in r.index}
    assert conta['iv2_sem_instrumento'] == 0 and conta['iv2_sem_covariavel'] == 1
    assert r.loc['1', 'z2_lucrativo'] == 5.0 and r.loc['1', 'd_publico_oss'] == 10.0
    assert r.loc['2', 'munic_res'] == '520010' and r.loc['3', 'munic_res'] == '520010'
    assert r.loc['1', 'z_lucrativo'] == 5.0 and r.loc['1', 'd_qualquer'] == 5.0
    assert r.loc['1', 'log_populacao'] == pytest.approx(np.log(1e6))
    assert (r.loc['1', 'uf_ano'], r.loc['1', 'regiao_ano'], r.loc['8', 'uf_ano']) == ('GO_2018', '52001_2018',
                                                                                     'GO_2019')
    assert pd.isna(r.loc['6', 'uf_ano']) and pd.isna(r.loc['6', 'z_oss'])
    t = A.tabela_exclusoes(conta)
    assert list(t.columns) == ['etapa', 'motivo', 'n_removidas', 'n_restantes']
    um, dois = t[t['etapa'] != 'iv2'], t[t['etapa'].isin(['leitura', 'populacao', 'tipo', 'iv2'])]
    assert t['n_restantes'].iloc[0] == 11 and um['n_restantes'].iloc[-1] == 3 and dois['n_restantes'].iloc[-1] == 4
    for cadeia in (um, dois):
        assert (cadeia['n_restantes'].diff().iloc[1:] == -cadeia['n_removidas'].iloc[1:]).all()


# ------------------------------------------------------------------ first stage
def painel(semente=3):
    """A small first-stage panel: 05_estimadores' toy patients (60 municipalities, 3 states, 2 years, about 3,000
    patients, type following distance), with the sample's other controls: age band, two diagnoses per condition,
    Charlson category, and log population and IDHM by municipality."""
    rng = np.random.default_rng(semente)
    d = E.pacientes(E.geografia(rng, municipios=60, ufs=3, pacientes=3000), rng, {}, 0.0).drop(columns='y')
    n = len(d)
    d['faixa_idade'] = A.faixa_idade(d['idade'])
    d['diag3'] = d['condicao'].astype(str) + pd.Series(rng.choice(['1', '2'], n))
    d['charlson_pre_cat'] = A.categoria_charlson(rng.integers(0, 5, n))
    mun = d['munic_res'].unique()
    d['log_populacao'] = d['munic_res'].map(dict(zip(mun, rng.uniform(8, 13, len(mun)))))
    d['idhm'] = d['munic_res'].map(dict(zip(mun, rng.uniform(0.5, 0.85, len(mun)))))
    return com_dois_tipos(d)


def com_dois_tipos(d):
    """Adds the two-type instruments of 04_distancias: d_publico_oss (the nearer of the public and OSS hospitals)
    and z2_<type> = d_publico_oss - d_<type>."""
    d['d_publico_oss'] = np.fmin(d['d_publico'], d['d_oss'])
    for t in ('filantropico', 'lucrativo'):
        d['z2_' + t] = d['d_publico_oss'] - d['d_' + t]
    return d


def fator(N, G, K):
    """Small-sample factor of comum.py, G/(G-1) x (N-1)/(N-K)."""
    return G / (G - 1) * (N - 1) / (N - K)


@pytest.mark.parametrize('esp', ['principal', 'principal_2tipos'])
def test_absorbed_equals_dummies(esp):
    """Patient controls absorbed as fixed effects or entered as dummies: the same first-stage coefficients and the
    same F, up to the small-sample factor (absorbed groups are not counted in K, dummies are); in both designs."""
    d = painel()
    fes = PE.fes(esp)
    endogenas, instrumentos, _ = PE.desenho(esp)
    pacientes = [f[0] for f in fes[1:]]
    a = PE.primeiro_estagio(d, fes, endogenas=endogenas, instrumentos=instrumentos)
    b = PE.primeiro_estagio(d, [['uf_ano']], PE.CONTROLES + pacientes, endogenas=endogenas, instrumentos=instrumentos)
    assert (a['singletons'] == 0).all() and (a['n'] == b['n']).all() and (a['clusters'] == b['clusters']).all()
    N, G = a['n'].iloc[0], a['clusters'].iloc[0]
    k, p = len(instrumentos), len(endogenas)
    m_abs, m_dum = len(PE.CONTROLES), C.controles_matriz(d, PE.CONTROLES + pacientes).shape[1]
    assert m_dum == 4 + 7 + 1 + 7 + 3
    coef = a['termo'].isin(instrumentos)
    np.testing.assert_allclose(a.loc[coef, 'valor'], b.loc[coef, 'valor'], rtol=1e-8, atol=1e-12)
    np.testing.assert_allclose(a.loc[coef, 'ep'] / np.sqrt(fator(N, G, k + m_abs)),
                               b.loc[coef, 'ep'] / np.sqrt(fator(N, G, k + m_dum)), rtol=1e-8)
    # F = g'S^-1 g with the factor inside the weight S, so F times the factor is what does not change
    for termo, K_abs, K_dum in (('f_sw', k + m_abs, k + m_dum), ('f_sw_score', p - 1 + m_abs, p - 1 + m_dum)):
        f = a['termo'] == termo
        np.testing.assert_allclose(a.loc[f, 'valor'] * fator(N, G, K_abs), b.loc[f, 'valor'] * fator(N, G, K_dum),
                                   rtol=1e-8)


@pytest.mark.parametrize('esp', ['principal', 'principal_2tipos'])
def test_first_stage_matches_linearmodels(esp):
    """Coefficients and clustered standard errors of the first stage against linearmodels (OLS with every fixed
    effect as a dummy, clustered by municipality, debiased=False, i.e. without the factor); the F rows are
    05_estimadores' f_sw and f_sw_score on the same specification. In both designs: three types (z_<type>) and two
    types (OSS admissions coded public, z2_<type>)."""
    from linearmodels.iv import IV2SLS
    d = painel()
    fes = PE.fes(esp)
    endogenas, instrumentos, _ = PE.desenho(esp)
    assert len(endogenas) == (3 if esp == 'principal' else 2)
    r = PE.primeiro_estagio(d, fes, endogenas=endogenas, instrumentos=instrumentos)
    assert list(r.columns) == PE.ESTIMATIVA_COLS
    assert len(r) == len(endogenas) * (len(instrumentos) + 2)
    N, G = r['n'].iloc[0], r['clusters'].iloc[0]
    assert N == len(d) and G == d['munic_res'].nunique()
    pacientes = pd.get_dummies(d[[f[0] for f in fes[1:]]], drop_first=True, dtype=float)
    exog = pd.concat([d[instrumentos + PE.CONTROLES].astype(float), pacientes,
                      pd.get_dummies(d['uf_ano'], prefix='fe', dtype=float)], axis=1)
    grupos = pd.Series(pd.factorize(d['munic_res'])[0], index=d.index)
    c = fator(N, G, len(instrumentos) + len(PE.CONTROLES))
    for x in endogenas:
        lm = IV2SLS(d[x].astype(float), exog, None, None).fit(cov_type='clustered', clusters=grupos, debiased=False)
        t = r[(r['endogena'] == x) & r['termo'].isin(instrumentos)].set_index('termo').loc[instrumentos]
        np.testing.assert_allclose(t['valor'], lm.params[instrumentos], rtol=1e-8, atol=1e-12)
        np.testing.assert_allclose(t['ep'], lm.std_errors[instrumentos] * np.sqrt(c), rtol=1e-6)
        np.testing.assert_allclose(t['p'], 2 * stats.t.sf(np.abs(t['valor'] / t['ep']), G - 1), rtol=1e-10)
    di = d.assign(**{f[0]: PE.inteiros(d[f[0]]) for f in fes})
    for termo, funcao in (('f_sw', E.f_sw), ('f_sw_score', E.f_sw_score)):
        ref = funcao(di, endogenas, instrumentos, PE.CONTROLES, fes, PE.CLUSTER)
        f = r[r['termo'] == termo].set_index('endogena')['valor']
        np.testing.assert_allclose(f[endogenas], [ref[x] for x in endogenas], rtol=1e-10)
        assert f.notna().all() and r.loc[r['termo'] == termo, ['ep', 'p']].isna().all().all()


# ------------------------------------------------------------------ synthetic world, end to end
def mundo(semente=1, municipios=60, ufs=3, anos=(2018, 2019, 2020), por_ano=3000, hospitais=(10, 8, 6, 4, 2)):
    """Synthetic derived files. Municipalities uniform on a square (states = vertical strips, two health regions
    each); hospitals of each type and some 'indefinido' (counts in `hospitais`, in the order of A.TIPOS then
    indefinido), present in hospitais_mes in 97% of their months; distances from 04_distancias.distancias;
    admissions whose hospital type follows distance (logit), with every case the filters count: children,
    elective, I20, missing age, invalid and out-of-period dates, invalid sex, unknown and undefined hospitals, odd
    residence codes, one municipality without coordinates and one without IDHM, one municipality-year without a
    distance row, no capable OSS hospital for heart failure in the last year. Returns a dict of frames:
    municipios, hospitais_mes, distancias and bases {ano: base frame}."""
    rng = np.random.default_rng(semente)
    cods = sorted(M.UF_SIGLA)[:ufs]
    xy = rng.uniform(0, 1, (municipios, 2))
    uf_cod = np.array(cods)[np.minimum((xy[:, 0] * ufs).astype(int), ufs - 1)]
    munic = np.array(['%s%04d' % (u, i) for i, u in enumerate(uf_cod)])
    mun = pd.DataFrame({'munic': munic, 'munic7': [m + '0' for m in munic], 'uf': [M.UF_SIGLA[u] for u in uf_cod],
                        'regiao_saude': [u + ('001' if y < 0.5 else '002') for u, y in zip(uf_cod, xy[:, 1])],
                        'lat': -30 + 20 * xy[:, 1], 'lon': -60 + 20 * xy[:, 0],
                        'urbanizacao': rng.uniform(0.2, 1, municipios), 'idhm': rng.uniform(0.5, 0.85, municipios),
                        'capital': np.arange(municipios) < ufs})
    tam = rng.lognormal(10, 1, municipios)
    for a in A.ANOS:
        mun['populacao_%d' % a] = np.round(tam * (1 + 0.01 * (a - 2015)))
    mun.loc[municipios - 1, ['lat', 'lon']] = np.nan
    mun.loc[municipios - 2, 'idhm'] = np.nan

    tipos = np.repeat(np.array(A.TIPOS + ('indefinido',)), hospitais)
    nh = len(tipos)
    hxy = rng.uniform(0, 1, (nh, 2))
    cnes = np.array(['%07d' % (i + 1) for i in range(nh)])
    h_uf = np.array([M.UF_SIGLA[cods[i]] for i in np.minimum((hxy[:, 0] * ufs).astype(int), ufs - 1)])
    h_mun = munic[cKDTree(xy).query(hxy)[1]]
    meses = np.array([a * 100 + m for a in anos for m in range(1, 13)])
    hm = pd.DataFrame({'cnes': np.repeat(cnes, len(meses)), 'competencia': np.tile(meses, nh).astype(str),
                       'tipo': np.repeat(tipos, len(meses)), 'uf': np.repeat(h_uf, len(meses)),
                       'munic': np.repeat(h_mun, len(meses))})
    hm = hm[rng.uniform(size=len(hm)) > 0.03].reset_index(drop=True)

    ok = tipos != 'indefinido'
    cap1 = pd.DataFrame({'cnes': cnes[ok], 'n': 100, 'tipo': tipos[ok], 'uf': h_uf[ok], 'munic': h_mun[ok],
                         'lat': -30 + 20 * hxy[ok, 1], 'lon': -60 + 20 * hxy[ok, 0], 'coord_do_municipio': False})
    cap = pd.concat([cap1.assign(ano=a, condicao=c) for a in anos for c in sih.CONDICOES], ignore_index=True)
    cap = cap[~((cap['tipo'] == 'oss') & (cap['condicao'] == 'ic') & (cap['ano'] == anos[-1]))]
    dist = D.distancias(cap, mun, anos, sih.CONDICOES)
    dist = dist[~((dist['munic'] == munic[0]) & (dist['ano'] == anos[0]))].reset_index(drop=True)

    arvores = [cKDTree(hxy[tipos == t]) for t in A.TIPOS]
    dmin = np.column_stack([a.query(xy)[0] for a in arvores])
    hosp_de = np.column_stack([np.flatnonzero(tipos == t)[a.query(xy)[1]] for t, a in zip(A.TIPOS, arvores)])
    indef = np.flatnonzero(tipos == 'indefinido')
    vocab = np.array(['I10', 'E119', 'E112', 'J449', 'N189', 'I252', 'C349', 'C780', 'K703', 'K721', 'B20', 'F03',
                      'G819', 'Z944', 'I48', 'E785'])
    bases = {}
    for a in anos:
        n = por_ano
        mi = rng.choice(municipios, n, p=tam / tam.sum())
        h = hosp_de[mi, (-dmin[mi] / 0.05 + rng.gumbel(size=(n, 4))).argmax(axis=1)]
        u = rng.uniform(size=n)
        h[u < 0.01] = rng.choice(indef, int((u < 0.01).sum()))
        cn = cnes[h].astype(object)
        cn[(u >= 0.01) & (u < 0.015)] = '9999999'
        cond = rng.choice(4, n, p=[0.15, 0.25, 0.2, 0.4])
        diag = np.empty(n, dtype=object)
        for j, c in enumerate(sih.CONDICOES):
            sel = cond == j
            diag[sel] = rng.choice(sih.CONDICOES[c], int(sel.sum()))
        diag = pd.Series(diag) + pd.Series(rng.integers(0, 10, n)).astype(str)
        diag[rng.uniform(size=n) < 0.01] = 'I200'
        idade = pd.Series(rng.integers(10, 100, n)).astype(str) + '.0'
        idade[rng.uniform(size=n) < 0.005] = ''
        mes = rng.integers(1, 13, n)
        dt = pd.Series(a * 10000 + mes * 100 + rng.integers(1, 29, n)).astype(str)
        v = rng.uniform(size=n)
        dt[v < 0.003] = str(a)
        if a == anos[0]:
            dt[(v >= 0.003) & (v < 0.01)] = '20141215'
        k = rng.integers(0, 4, n)
        partes = [np.where(k > i, vocab[rng.integers(0, len(vocab), n)], '') for i in range(3)]
        tipos = [np.where(k > i, rng.choice(['1', '2', '0'], n, p=[0.8, 0.15, 0.05]), '') for i in range(3)]
        res = munic[mi].astype(object)
        r = rng.uniform(size=n)
        for lo, hi, valor in ((0, 0.005, '000000'), (0.005, 0.01, ''), (0.01, 0.012, '12345'),
                              (0.012, 0.015, '999999')):
            res[(r >= lo) & (r < hi)] = valor
        sete = (r >= 0.015) & (r < 0.03)
        res[sete] = [x + '0' for x in munic[mi[sete]]]
        flut = (r >= 0.03) & (r < 0.04)
        res[flut] = [x + '.0' for x in munic[mi[flut]]]
        bases[a] = pd.DataFrame({
            'id_aih': ['%d%09d' % (a, i) for i in range(n)], 'competencia': (a * 100 + mes).astype(str), 'cnes': cn,
            'munic_res': res, 'munic_mov': h_mun[h], 'idade': idade,
            'sexo': rng.choice(['1', '3', '0'], n, p=[0.49, 0.49, 0.02]), 'diag_princ': diag,
            'diag_sec': [';'.join(x for x in t if x) for t in zip(*partes)],
            'diag_sec_tipo': [';'.join(tp for x, tp in zip(t, u) if x) for t, u in zip(zip(*partes), zip(*tipos))],
            'diag_secun': np.where(rng.uniform(size=n) < 0.05, rng.choice(vocab, n), ''),
            'car_int': rng.choice(['02', '01', '03', '1', ''], n, p=[0.75, 0.05, 0.14, 0.02, 0.04]),
            'dt_inter': dt, 'condicao': np.array(list(sih.CONDICOES))[cond]})
    return {'municipios': mun, 'hospitais_mes': hm, 'distancias': dist, 'bases': bases}


def escreve(raiz, w):
    """Writes the synthetic world as the derived files, under `raiz`, and, beside each base file, a sealed outcome
    file that is not a gzip file (reading it would fail)."""
    der = os.path.join(raiz, 'data', 'derived')
    for a, b in w['bases'].items():
        sih.grava_csv(b, os.path.join(der, 'sih', 'base_%d.csv.gz' % a))
        with open(os.path.join(der, 'sih', 'desfechos_%d.csv.gz' % a), 'wb') as f:
            f.write(b'sealed')
    w['hospitais_mes'].to_csv(os.path.join(der, 'hospitais_mes.csv.gz'), index=False, compression='gzip')
    w['distancias'].to_csv(os.path.join(der, 'distancias.csv.gz'), index=False, compression='gzip',
                           float_format='%.6g')
    w['municipios'].to_csv(os.path.join(der, 'municipios.csv.gz'), index=False, compression='gzip',
                           float_format='%.10g')


def test_end_to_end_on_synthetic_files(tmp_path, monkeypatch):
    raiz = str(tmp_path)
    escreve(raiz, mundo(semente=5))
    lidos = []
    ler = pd.read_csv

    def espia(caminho, *args, **kw):
        lidos.append(str(caminho))
        return ler(caminho, *args, **kw)
    monkeypatch.setattr(pd, 'read_csv', espia)
    A.main(['--raiz', raiz, '--anos', '2018', '2019', '2020'])
    PE.main(['--raiz', raiz])
    assert lidos and not [p for p in lidos if 'desfecho' in os.path.basename(p)]

    am = ler(os.path.join(raiz, 'data', 'derived', 'amostra.csv.gz'), dtype=str, keep_default_na=False)
    assert list(am.columns) == A.AMOSTRA_COLS and not set(sih.DESFECHO_COLS) & set(am.columns)
    pre, todos = am['charlson_pre'].astype(int), am['charlson_todos'].astype(int)
    assert (pre <= todos).all() and (pre < todos).any() and (pre > 0).any()
    for c in ('charlson_pre_cat', 'charlson_todos_cat'):
        assert set(am[c]) <= set(A.ROTULOS_CHARLSON)
    tudo = ler(os.path.join(raiz, 'results', '07_exclusoes.csv'))
    assert list(tudo.columns) == ['etapa', 'motivo', 'n_removidas', 'n_restantes']
    ex, ex2 = tudo[tudo['etapa'] != 'iv2'], tudo[tudo['etapa'] == 'iv2']
    assert ex['n_restantes'].iloc[0] == 3 * 3000
    assert (ex['n_restantes'].diff().iloc[1:] == -ex['n_removidas'].iloc[1:]).all()
    assert (ex['n_removidas'].iloc[1:] > 0).all()                     # the synthetic world has every case
    assert ex.loc[ex['etapa'] == 'tipo', 'n_restantes'].iloc[-1] == len(am)
    assert ex['n_restantes'].iloc[-1] == (am['amostra_iv'] == 'True').sum()
    assert ex2['n_restantes'].iloc[-1] == (am['amostra_iv2'] == 'True').sum() > ex['n_restantes'].iloc[-1]
    assert (ex2['n_restantes'].iloc[0] + ex2['n_removidas'].iloc[0]) == len(am)
    assert ((am['amostra_iv'] == 'True') <= (am['amostra_iv2'] == 'True')).all()
    assert am['id_aih'].is_unique

    # the first stage reads in blocks: with blocks of 500 rows (many blocks, codes shared across them) it keeps the
    # same rows, values and groups as a plain reading of the whole file
    for esp, (_, com_covid, _, _) in PE.ESPECIFICACOES.items():
        flag = PE.desenho(esp)[2]
        f = PE.le(raiz, esp, bloco=500)
        todo = A.le_amostra(os.path.join(raiz, A.SAIDA))
        todo = todo[todo[flag] & (com_covid | ~todo['covid'])].reset_index(drop=True)
        assert list(f.columns) == PE.colunas(esp)
        assert len(f) == len(todo) == PE.conta(raiz, bloco=700)[flag][com_covid]
        for c in PE.colunas(esp):
            if c in [PE.CLUSTER] + [g[0] for g in PE.fes(esp)]:
                assert (pd.factorize(f[c])[0] == pd.factorize(todo[c])[0]).all(), c       # the same partition
            else:
                assert (f[c].astype(object).to_numpy() == todo[c].astype(object).to_numpy()).all(), c

    pe = ler(os.path.join(raiz, 'results', '07_primeiro_estagio.csv'))
    assert list(pe.columns) == PE.SAIDA_COLS
    assert list(pe['especificacao'].unique()) == list(PE.ESPECIFICACOES)
    assert 'sem_charlson' in PE.ESPECIFICACOES and PE.fes('sem_charlson') == PE.fes('principal')[:-1]
    assert PE.fes('principal')[-1] == ['charlson_pre_cat']
    assert list(pe['amostra'].unique()) == list(PE.AMOSTRAS)
    assert len(pe) == len(PE.AMOSTRAS) * sum(len(PE.desenho(e)[0]) * (len(PE.desenho(e)[1]) + 2)
                                             for e in PE.ESPECIFICACOES)
    assert pe['nota'].isna().all() and pe['valor'].notna().all()
    dois = pe[pe['especificacao'] == 'principal_2tipos']
    assert set(dois['endogena']) == {'tipo_filantropico', 'tipo_lucrativo'}
    assert set(dois['termo']) == {'z2_filantropico', 'z2_lucrativo', 'f_sw', 'f_sw_score'}
    p2 = dois[dois['amostra'] == 'conjunta'].iloc[0]
    iv2 = (am['amostra_iv2'] == 'True') & (am['covid'] == 'False')
    assert p2['n'] + p2['sem_dado'] + p2['singletons'] == iv2.sum()
    # the first-stage sample is the IV sample of the specification's years: n + dropped = IV rows
    pc = pe[(pe['especificacao'] == 'principal') & (pe['amostra'] == 'conjunta')].iloc[0]
    iv = (am['amostra_iv'] == 'True') & (am['covid'] == 'False')
    assert pc['n'] + pc['sem_dado'] + pc['singletons'] == iv.sum()
    cv = pe[(pe['especificacao'] == 'com_covid') & (pe['amostra'] == 'ic')].iloc[0]
    ic = (am['amostra_iv'] == 'True') & (am['condicao'] == 'ic')
    assert cv['n'] + cv['sem_dado'] + cv['singletons'] == ic.sum()


def test_amostra_variants(tmp_path, monkeypatch, capsys):
    """Sample variants of PAP Checks 4, 6 and 9 on the synthetic files of the end-to-end test. With no option the
    outputs are those of the files of the end-to-end test (the OSS columns of hospitais_mes are not read), and the
    variant runs neither change them nor remove their parts (each variant has its own parts folder). com_eletivas
    keeps the elective admissions (CAR_INT 01) with the main types and distances, and its exclusions have no eletiva
    row; minimo6 reads distancias_minimo6.csv.gz with the main types; a variante reads its types
    (02_hospitais.tipo_variante) and distancias_<variante>.csv.gz. Two options together raise; a missing distances
    file stops the run."""
    import gzip
    argv = ['--anos', '2018', '2019', '2020']
    w = mundo(semente=5)
    ref = str(tmp_path / 'ref')
    escreve(ref, w)
    A.main(['--raiz', ref] + argv)

    raiz = str(tmp_path / 'r')
    escreve(raiz, w)
    der = os.path.join(raiz, 'data', 'derived')
    hm = w['hospitais_mes'].copy()
    hm['nat_jur'] = hm['tipo'].map({'publico': '1023', 'filantropico': '3999', 'lucrativo': '2062', 'oss': '1023',
                                    'indefinido': '4014'})
    hm['oss_instrumento'] = np.where(hm['tipo'] == 'oss', 'contrato_gestao', '')
    hm['oss_continuo'] = np.where((hm['tipo'] == 'oss') | (hm['cnes'] == '0000002'), 'S', 'N')
    hm['oss_duvida'] = np.where(hm['cnes'] == '0000001', 'S', 'N')        # public hospital 1: every month doubtful
    hm.to_csv(os.path.join(der, 'hospitais_mes.csv.gz'), index=False, compression='gzip')
    dist = pd.read_csv(os.path.join(der, 'distancias.csv.gz'), dtype={'munic': str})     # the main file, as written
    for nome, marca in (('minimo6', 2000.0), ('sem_duvida', 1000.0), ('continuo', 3000.0)):
        dist.assign(d_qualquer=dist['d_qualquer'] + marca).to_csv(
            os.path.join(der, 'distancias_%s.csv.gz' % nome), index=False, compression='gzip', float_format='%.10g')

    lidos = []
    ler = pd.read_csv

    def espia(caminho, *args, **kw):
        lidos.append(os.path.basename(str(caminho)))
        return ler(caminho, *args, **kw)
    monkeypatch.setattr(pd, 'read_csv', espia)

    def le(nome):
        return ler(os.path.join(raiz, 'data', 'derived', nome), dtype=str, keep_default_na=False)

    def km(s):
        return pd.to_numeric(s, errors='coerce').to_numpy(dtype=float)

    def exclusoes(r, rotulo=''):
        return ler(os.path.join(r, 'results', '07_exclusoes%s.csv' % ('_' + rotulo if rotulo else '')))

    # no option: the outputs of the end-to-end files
    A.main(['--raiz', raiz] + argv)
    with open(os.path.join(raiz, A.SAIDA), 'rb') as f:
        principal = f.read()
    with open(os.path.join(ref, A.SAIDA), 'rb') as f:
        assert gzip.decompress(principal) == gzip.decompress(f.read())
    with open(os.path.join(raiz, A.SAIDA_EXCLUSOES), 'rb') as f, open(os.path.join(ref, A.SAIDA_EXCLUSOES), 'rb') as g:
        exclusoes_bytes = f.read()
        assert exclusoes_bytes == g.read()
    am = le('amostra.csv.gz').set_index('id_aih')
    ex = exclusoes(raiz)

    # Check 6: elective admissions kept, main types and distances
    lidos.clear()
    A.main(['--raiz', raiz, '--com-eletivas'] + argv)
    assert 'distancias.csv.gz' in lidos and not [p for p in lidos if 'desfecho' in p]
    el = le('amostra_com_eletivas.csv.gz').set_index('id_aih')
    ex_el = exclusoes(raiz, 'com_eletivas')
    assert 'eletiva' not in set(ex_el['motivo']) and 'eletiva' in set(ex['motivo'])
    assert list(ex_el.columns) == list(ex.columns) and ex_el['n_restantes'].iloc[0] == ex['n_restantes'].iloc[0]
    um = ex_el[ex_el['etapa'] != 'iv2']
    assert (um['n_restantes'].diff().iloc[1:] == -um['n_removidas'].iloc[1:]).all()
    car = pd.concat(w['bases'].values()).set_index('id_aih')['car_int'].str.zfill(2)
    extra = el.index.difference(am.index)
    assert len(extra) and (car[extra] == '01').all() and set(am.index) <= set(el.index)
    pd.testing.assert_frame_equal(el.loc[am.index], am)                   # the same rows, values and order of columns
    assert ex_el.loc[ex_el['motivo'] == 'linhas_lidas', 'n_restantes'].iloc[0] == 9000
    assert ex_el.loc[ex_el['etapa'] == 'tipo', 'n_restantes'].iloc[-1] == len(el)

    # Check 4: capable-hospital minimum of 6, main types
    lidos.clear()
    A.main(['--raiz', raiz, '--minimo', '6'] + argv)
    assert 'distancias_minimo6.csv.gz' in lidos and 'distancias.csv.gz' not in lidos
    m6 = le('amostra_minimo6.csv.gz').set_index('id_aih')
    assert list(m6.index) == list(am.index)
    np.testing.assert_allclose(km(m6['d_qualquer']), km(am['d_qualquer']) + 2000)
    assert (m6['tipo'] == am['tipo']).all()
    pd.testing.assert_frame_equal(exclusoes(raiz, 'minimo6'), ex)

    # Check 9: the variant's types and distances
    lidos.clear()
    capsys.readouterr()
    A.main(['--raiz', raiz, '--variante', 'sem_duvida'] + argv)
    assert 'distancias_sem_duvida.csv.gz' in lidos and 'distancias.csv.gz' not in lidos
    assert ('OSS variant sem_duvida: %d hospital-months (1 hospitals) change type' % (hm['cnes'] == '0000001').sum()
            in capsys.readouterr().out)
    sd = le('amostra_sem_duvida.csv.gz').set_index('id_aih')
    ex_sd = exclusoes(raiz, 'sem_duvida')
    no_1 = am['cnes'] == '0000001'
    assert no_1.any() and not (sd['cnes'] == '0000001').any() and list(sd.index) == list(am.index[~no_1])
    linha = lambda e, m: e.set_index('motivo').loc[m, 'n_removidas']     # noqa: E731
    assert linha(ex_sd[ex_sd['etapa'] == 'tipo'], 'tipo_indefinido') == (
        linha(ex[ex['etapa'] == 'tipo'], 'tipo_indefinido') + no_1.sum())
    np.testing.assert_allclose(km(sd['d_qualquer']), km(am.loc[~no_1, 'd_qualquer']) + 1000)
    A.main(['--raiz', raiz, '--variante', 'continuo'] + argv)
    co = le('amostra_continuo.csv.gz').set_index('id_aih')
    no_2 = am['cnes'] == '0000002'
    assert no_2.any() and list(co.index) == list(am.index)
    assert (co.loc[no_2, 'tipo'] == 'oss').all() and (co.loc[no_2, 'tipo_oss'] == '1').all()
    assert (co.loc[~no_2, 'tipo'] == am.loc[~no_2, 'tipo']).all()

    # the main outputs and parts are untouched: a rerun does no part again and writes the same bytes
    feitos = []
    parte = A.parte_ano
    monkeypatch.setattr(A, 'parte_ano', lambda c, *a, **k: feitos.append(os.path.basename(c)) or parte(c, *a, **k))
    A.main(['--raiz', raiz] + argv)
    assert feitos == []
    with open(os.path.join(raiz, A.SAIDA), 'rb') as f:
        assert f.read() == principal
    with open(os.path.join(raiz, A.SAIDA_EXCLUSOES), 'rb') as f:
        assert f.read() == exclusoes_bytes
    pastas = sorted(p for p in os.listdir(der) if p.startswith('amostra_partes'))
    assert pastas == ['amostra_partes', 'amostra_partes_com_eletivas', 'amostra_partes_continuo',
                      'amostra_partes_minimo6', 'amostra_partes_sem_duvida']
    assert sorted(os.listdir(os.path.join(raiz, 'results'))) == [
        '07_exclusoes.csv', '07_exclusoes_com_eletivas.csv', '07_exclusoes_continuo.csv', '07_exclusoes_minimo6.csv',
        '07_exclusoes_sem_duvida.csv']
    assert [A.rotulo(**k) for k in ({}, {'variante': 'so_contratos'}, {'minimo': 24}, {'com_eletivas': True},
                                    {'minimo': D.MINIMO})] == ['', 'so_contratos', 'minimo24', 'com_eletivas', '']

    # at most one option; a missing distances file stops the run
    for extra in (['--minimo', '6', '--com-eletivas'], ['--variante', 'continuo', '--minimo', '24'],
                  ['--variante', 'sem_duvida', '--com-eletivas']):
        with pytest.raises(ValueError, match='one'):
            A.main(['--raiz', raiz] + extra + argv)
    with pytest.raises(ValueError):
        A.main(['--raiz', raiz, '--variante', 'so_termos'] + argv)
    with pytest.raises(FileNotFoundError, match='distancias_minimo24'):
        A.main(['--raiz', raiz, '--minimo', '24'] + argv)
    assert not os.path.exists(os.path.join(der, 'amostra_minimo24.csv.gz'))


def test_scripts_never_reference_outcomes():
    """Sealing: neither script names the sealed files or an outcome column."""
    for nome in ('06_amostra.py', '07_primeiro_estagio.py'):
        with open(os.path.join(CODIGO, nome), encoding='utf-8') as f:
            fonte = f.read()
        assert 'desfecho' not in fonte.lower(), nome
        assert not re.findall(r'\b(?:%s)\b' % '|'.join(sih.DESFECHO_COLS), fonte, flags=re.I), nome


def test_sample_parts_resume_and_empty_iv_sample(tmp_path, monkeypatch, capsys):
    """06 writes one part per base file: a rerun reads no base file and gives the same file; a removed part is the
    only year done again; other inputs make a new run folder (the old one removed) and every year is done again.
    The assembled file (gzip members) reads as the rows of the parts, in order. An empty IV sample stops the run
    without writing the sample."""
    import gzip
    raiz = str(tmp_path)
    w = mundo(semente=5)
    escreve(raiz, w)
    argv = ['--raiz', raiz, '--anos', '2018', '2019', '2020']
    A.main(argv)
    saida = os.path.join(raiz, A.SAIDA)
    with open(saida, 'rb') as f:
        primeira = f.read()
    feitos = []
    parte = A.parte_ano
    monkeypatch.setattr(A, 'parte_ano', lambda c, *a, **k: feitos.append(os.path.basename(c)) or parte(c, *a, **k))
    A.main(argv)
    with open(saida, 'rb') as f:
        assert f.read() == primeira
    assert feitos == []
    bases = [os.path.join(raiz, 'data', 'derived', 'sih', 'base_%d.csv.gz' % a) for a in (2018, 2019, 2020)]
    tabelas_ = [os.path.join(raiz, f) for f in (A.ARQ_HOSPITAIS, A.ARQ_DISTANCIAS, A.ARQ_MUNICIPIOS)]
    pasta = A.pasta_partes(raiz, A.PARTES, A.CODIGO + tabelas_ + bases)
    assert sorted(os.listdir(pasta)) == ['amostra_%d.%s' % (a, e) for a in (2018, 2019, 2020)
                                         for e in ('csv.gz', 'json')]
    os.remove(os.path.join(pasta, 'amostra_2019.csv.gz'))
    A.main(argv)
    assert feitos == ['base_2019.csv.gz']
    with open(saida, 'rb') as f:
        assert f.read() == primeira
    with gzip.open(saida, 'rt', encoding='utf-8') as f:
        linhas = f.read().splitlines()
    tab = A.tabelas(w['hospitais_mes'].astype(str), w['distancias'], w['municipios'])
    ids = [i for a in (2018, 2019, 2020) for i in A.monta(w['bases'][a], tab)[0]['id_aih']]
    assert linhas[0] == ','.join(A.AMOSTRA_COLS) and [x.split(',', 1)[0] for x in linhas[1:]] == ids
    # other inputs: a new run
    hm = w['hospitais_mes'].copy()
    hm.loc[0, 'tipo'] = 'lucrativo' if hm.loc[0, 'tipo'] != 'lucrativo' else 'publico'
    hm.to_csv(os.path.join(raiz, A.ARQ_HOSPITAIS), index=False, compression='gzip')
    feitos.clear()
    A.main(argv)
    assert sorted(feitos) == ['base_2018.csv.gz', 'base_2019.csv.gz', 'base_2020.csv.gz']
    assert not os.path.exists(pasta) and len(os.listdir(os.path.join(raiz, A.PARTES))) == 1
    # an empty IV sample: no capable OSS hospital anywhere
    vazia = str(tmp_path / 'vazia')
    w['distancias'][['d_oss', 'z_oss']] = np.nan
    escreve(vazia, w)
    with pytest.raises(RuntimeError, match='IV sample is empty.*amostra_iv[^2]'):
        A.main(['--raiz', vazia, '--anos', '2018', '2019', '2020'])
    assert not os.path.exists(os.path.join(vazia, A.SAIDA))
    assert not os.path.exists(os.path.join(vazia, A.SAIDA_EXCLUSOES))
    assert 'sem_instrumento' in capsys.readouterr().out


def test_first_stage_parts_and_runtime_errors(tmp_path, monkeypatch):
    """07 writes each (specification, sample) block to its part: a rerun computes nothing, reads no sample and gives
    the same file; a removed part is the only block computed again; a RuntimeError of one block (the fixed effects
    not absorbed) is recorded in its row and the run goes on."""
    raiz = str(tmp_path)
    escreve(raiz, mundo(semente=5))
    A.main(['--raiz', raiz, '--anos', '2018', '2019', '2020'])
    PE.main(['--raiz', raiz])
    saida = os.path.join(raiz, PE.SAIDA)
    with open(saida, 'rb') as f:
        primeira = f.read()
    chamadas, lidas = [], []
    prepara, le = PE.C.prepara, PE.le
    monkeypatch.setattr(PE.C, 'prepara', lambda d, *a: chamadas.append(a[1]) or prepara(d, *a))
    monkeypatch.setattr(PE, 'le', lambda raiz, esp, *a, **k: lidas.append(esp) or le(raiz, esp, *a, **k))
    PE.main(['--raiz', raiz])
    assert chamadas == [] and lidas == []
    with open(saida, 'rb') as f:
        assert f.read() == primeira
    pasta = A.pasta_partes(raiz, PE.PARTES, PE.CODIGO + [os.path.join(raiz, A.SAIDA)])
    os.remove(PE.caminho_bloco(pasta, 'com_covid', 'ic'))
    PE.main(['--raiz', raiz])
    assert len(chamadas) == 1 and lidas == ['com_covid']
    with open(saida, 'rb') as f:
        assert f.read() == primeira
    for p in os.listdir(pasta):
        os.remove(os.path.join(pasta, p))
    chamadas.clear()

    def falha(d, *a):
        chamadas.append(a[1])
        if len(chamadas) == 3:
            raise RuntimeError('absorve did not converge')
        return prepara(d, *a)
    monkeypatch.setattr(PE.C, 'prepara', falha)
    PE.main(['--raiz', raiz])
    r = pd.read_csv(saida)
    notas = r[r['nota'].notna()]
    assert len(notas) == 1 and notas.iloc[0]['nota'] == 'absorve did not converge'
    assert (notas.iloc[0]['especificacao'], notas.iloc[0]['amostra']) == ('principal', 'ic')
    assert r['valor'].notna().sum() == len(r) - 1
