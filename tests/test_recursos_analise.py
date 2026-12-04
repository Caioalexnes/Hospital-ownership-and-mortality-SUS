"""Tests of code/13_recursos.py: the resource comparison by hospital type (PAP Section 10), on synthetic files."""
import importlib
import os

import numpy as np
import pandas as pd
import statsmodels.api as sm

R = importlib.import_module('13_recursos')
C = importlib.import_module('comum')

TIPOS = ['publico', 'filantropico', 'lucrativo', 'oss']
CONDS = ['iam', 'avc', 'ic', 'pneumonia']
ANOS = [2015, 2016, 2020, 2022]          # 2020 is a COVID year: not a main year


def _linha(**kw):
    base = {'cnes': '0000001', 'ano': 2015, 'horas_hosp_medico': 100.0, 'horas_hosp_enfermeiro': 200.0,
            'horas_hosp_tecnico': 400.0, 'leitos_sus': 10, 'fatia_sus': 0.6, 'internacoes': 1000, 'obitos': 300,
            'obitos_1': 100, 'dias': 3000, 'valor': 500000.0}       # obitos: IDENT 1 and 5; obitos_1: IDENT 1 only
    base.update(kw)
    return base


def test_hours_apportioned():
    m = R.medidas(pd.DataFrame([_linha()]))
    assert m['horas_medico_por_mil_internacoes'].iloc[0] == 60.0          # 100 h x 0.6 per 1,000 admissions
    assert m['horas_enfermeiro_por_mil_internacoes'].iloc[0] == 120.0
    assert m['horas_tecnico_por_mil_internacoes'].iloc[0] == 240.0
    assert m['leitos_sus_por_mil_internacoes'].iloc[0] == 10.0


def test_per_survivor():
    """Survivors are the admissions less their own deaths, internacoes - obitos_1 (1,000 - 100), not obitos."""
    m = R.medidas(pd.DataFrame([_linha()]))
    assert np.isclose(m['horas_medico_por_mil_sobreviventes'].iloc[0], 60.0 * 1000 / 900)
    assert np.isclose(m['leitos_sus_por_mil_sobreviventes'].iloc[0], 10.0 * 1000 / 900)


def test_survivors_positive_when_long_stay_deaths_exceed_admissions():
    """Ruling of 03/12/2026: a hospital-year whose deaths on long-stay records (IDENT 5) exceed its admissions keeps
    positive survivors, since they come from the deaths of the admissions only (100 admissions, 250 deaths over
    IDENT 1 and 5 records, 10 of them on admissions: 90 survivors)."""
    m = R.medidas(pd.DataFrame([_linha(internacoes=100, obitos=250, obitos_1=10)]))
    assert np.isclose(m['horas_medico_por_mil_sobreviventes'].iloc[0], 60.0 * 1000 / 90)
    assert np.isclose(m['leitos_sus_por_mil_sobreviventes'].iloc[0], 10.0 * 1000 / 90)
    assert (m[[c for c in R.MEDIDAS if c.endswith('_sobreviventes')]].iloc[0] > 0).all()


def test_occupancy_and_value():
    m = R.medidas(pd.DataFrame([_linha(ano=2015), _linha(ano=2016, cnes='0000002')]))
    assert np.isclose(m['ocupacao'].iloc[0], 3000 / (10 * 365))
    assert np.isclose(m['ocupacao'].iloc[1], 3000 / (10 * 366))           # 2016 is a leap year
    assert np.isclose(m['valor_medio'].iloc[0], 500.0)


def test_zero_denominators_are_nan_and_counted():
    d = pd.DataFrame([_linha(cnes='0000001', obitos=1000, obitos_1=1000), _linha(cnes='0000002', leitos_sus=0),
                      _linha(cnes='0000003', internacoes=0, obitos=0, obitos_1=0)])
    m = R.medidas(d)
    assert np.isnan(m['horas_medico_por_mil_sobreviventes'].iloc[0])
    assert np.isnan(m['leitos_sus_por_mil_sobreviventes'].iloc[0])
    assert np.isnan(m['ocupacao'].iloc[1]) and not np.isnan(m['ocupacao'].iloc[0])
    assert np.isnan(m['valor_medio'].iloc[2]) and np.isnan(m['horas_medico_por_mil_internacoes'].iloc[2])
    nan = R.conta_nan(m)
    assert nan['ocupacao'] == 1 and nan['horas_medico_por_mil_sobreviventes'] == 2 and nan['valor_medio'] == 1


def _raiz(raiz, n=40, semente=3, fatia_baixa=()):
    """Writes the four input files of a synthetic repository under `raiz`; returns the truth table."""
    rng = np.random.default_rng(semente)
    os.makedirs(raiz / 'data' / 'derived' / 'sih')
    os.makedirs(raiz / 'results')
    cnes = ['%07d' % (1000 + i) for i in range(n)]
    tipo = {c: TIPOS[i % 4] for i, c in enumerate(cnes)}
    uf = {c: ('GO' if (i // 4) % 2 else 'MG') for i, c in enumerate(cnes)}
    mes, rec, sihl, am = [], [], [], []
    for c in cnes:
        for a in ANOS:
            for m in range(1, 13):
                mes.append({'cnes': c, 'competencia': '%d%02d' % (a, m), 'tipo': tipo[c], 'uf': uf[c], 'munic': '520000',
                            'lat': -16.0, 'lon': -49.0})
            fatia = 0.5 if c in fatia_baixa else rng.uniform(.9, 1) if tipo[c] != 'lucrativo' else rng.uniform(.3, 1)
            leitos = int(rng.integers(10, 100))
            interna = int(rng.integers(500, 3000))
            efeito = {'publico': 0, 'filantropico': 5, 'lucrativo': 10, 'oss': -5}[tipo[c]]
            rec.append({'cnes': c, 'ano': a, 'uf': uf[c], 'leitos_exist': leitos + 5, 'leitos_sus': leitos,
                        'fatia_sus': fatia, 'horas_hosp_medico': 1000 + efeito * 50 + rng.normal(0, 30),
                        'horas_hosp_enfermeiro': 2000.0, 'horas_hosp_tecnico': 4000.0})
            sihl.append({'cnes': c, 'ano': a, 'internacoes': interna, 'obitos': interna // 10 + interna // 20,
                         'obitos_1': interna // 10, 'dias': interna * 4,
                         'valor': interna * (800.0 + 100 * TIPOS.index(tipo[c]) + rng.normal(0, 5))})
            for _ in range(int(rng.integers(2, 8))):
                am.append({'cnes': c, 'ano': a, 'condicao': CONDS[int(rng.integers(0, 4))],
                           'idade': float(rng.integers(40, 90)), 'sexo': 'F' if rng.random() < .5 else 'M',
                           'charlson_pre': int(rng.integers(0, 4))})
    pd.DataFrame(mes).to_csv(raiz / 'data' / 'derived' / 'hospitais_mes.csv.gz', index=False)
    pd.DataFrame(rec).to_csv(raiz / 'data' / 'derived' / 'recursos.csv.gz', index=False)
    pd.DataFrame(sihl).to_csv(raiz / 'data' / 'derived' / 'sih' / 'recursos_sih.csv.gz', index=False)
    am = pd.DataFrame(am)
    for c in R.A.AMOSTRA_COLS:                  # the other columns exist in the real file; le_amostra reads only some
        if c not in am:
            am[c] = ''
    am.to_csv(raiz / 'data' / 'derived' / 'amostra.csv.gz', index=False)
    return tipo


def test_base_sample_and_covariates(tmp_path):
    tipo = _raiz(tmp_path)
    b, _ = R.base(str(tmp_path))
    assert set(b['ano']) == {2015, 2016, 2022}                            # COVID year out
    assert set(b['tipo']) == set(TIPOS)
    assert set(b['uf_ano']) == {'GO_2015', 'GO_2016', 'GO_2022', 'MG_2015', 'MG_2016', 'MG_2022'}
    assert np.allclose(b[['p_iam', 'p_avc', 'p_ic', 'p_pneumonia']].sum(axis=1), 1)
    assert b['cnes'].map(len).eq(7).all()
    assert (b['internacoes'] > 0).all()


def test_sample_drops_without_admissions_type_or_beds(tmp_path):
    _raiz(tmp_path)
    p = tmp_path / 'data' / 'derived'
    rs = pd.read_csv(p / 'sih' / 'recursos_sih.csv.gz', dtype={'cnes': str})
    rs.loc[(rs.cnes == '0001000') & (rs.ano == 2015), 'internacoes'] = 0
    rs.to_csv(p / 'sih' / 'recursos_sih.csv.gz', index=False)
    am = pd.read_csv(p / 'amostra.csv.gz', dtype={'cnes': str})
    am = am[~((am.cnes == '0001001') & (am.ano == 2016))]                 # no four-condition admission
    am.to_csv(p / 'amostra.csv.gz', index=False)
    b, _ = R.base(str(tmp_path))
    ch = set(zip(b.cnes, b.ano))
    assert ('0001000', 2015) not in ch and ('0001001', 2016) not in ch and ('0001000', 2016) in ch


def test_regression_weights_and_clusters(tmp_path):
    _raiz(tmp_path)
    b, _ = R.base(str(tmp_path))
    out = R.regride(b, 'horas_medico_por_mil_internacoes', 'todos')
    t = out[out['termo'].isin(['filantropico', 'lucrativo', 'oss'])].set_index('termo')
    assert len(t) == 3
    # the coefficients are those of WLS (weights = SUS admissions) with state x year dummies and the case mix
    d = R.medidas(b).dropna(subset=['horas_medico_por_mil_internacoes']).reset_index(drop=True)
    X = pd.concat([d[['tipo']].pipe(lambda z: pd.get_dummies(z['tipo'], dtype=float)[['filantropico', 'lucrativo', 'oss']]),
                   d[R.CASO_MIX], pd.get_dummies(d['uf_ano'], dtype=float)], axis=1)
    w = sm.WLS(d['horas_medico_por_mil_internacoes'], X, weights=d['internacoes']).fit()
    for k in t.index:
        assert np.isclose(t.loc[k, 'coef'], w.params[k], rtol=1e-6)
    # unweighted would differ
    u = sm.OLS(d['horas_medico_por_mil_internacoes'], X).fit()
    assert not np.isclose(u.params['lucrativo'], w.params['lucrativo'], rtol=1e-3)
    # clusters are the hospitals
    r, ok = C.regressao(d, ['tipo_filantropico', 'tipo_lucrativo', 'tipo_oss'], [['uf_ano']], 'cnes', d[R.CASO_MIX],
                        'horas_medico_por_mil_internacoes', 'internacoes')
    assert (t['hospitais'] == d['cnes'].nunique()).all() and (t['n_hospital_anos'] == len(d)).all()
    assert np.isclose(t.loc['lucrativo', 'ep'], r.bse['tipo_lucrativo'])
    G = d['cnes'].nunique()
    from scipy import stats
    assert np.isclose(t.loc['lucrativo', 'p'], 2 * stats.t.sf(abs(r.params['tipo_lucrativo'] / r.bse['tipo_lucrativo']), G - 1))


def test_means_by_type_weighted(tmp_path):
    _raiz(tmp_path)
    b, _ = R.base(str(tmp_path))
    out = R.regride(b, 'valor_medio', 'todos')
    mu = out[out['termo'].str.startswith('media_')].set_index('termo')
    assert set(mu.index) == {'media_' + t for t in TIPOS}
    assert mu[['ep', 'p']].isna().all().all()
    for tp in TIPOS:                                                      # weighted by admissions, by hand
        f = R.medidas(b)
        f = f[f['tipo'] == tp]
        assert np.isclose(mu.loc['media_' + tp, 'coef'], (f['valor_medio'] * f['internacoes']).sum() / f['internacoes'].sum())
        assert abs(mu.loc['media_' + tp, 'coef'] - (800 + 100 * TIPOS.index(tp))) < 10


def test_check_sus90(tmp_path):
    _raiz(tmp_path, fatia_baixa=['0001000', '0001001'])
    b, _ = R.base(str(tmp_path))
    res = R.analise(b)
    assert set(res['amostra']) == {'todos', 'sus90'}
    n_todos = res[(res['amostra'] == 'todos') & (res['termo'] == 'lucrativo')
                  & (res['medida'] == 'ocupacao')]['n_hospital_anos'].iloc[0]
    n_90 = res[(res['amostra'] == 'sus90') & (res['termo'] == 'lucrativo')
               & (res['medida'] == 'ocupacao')]['n_hospital_anos'].iloc[0]
    assert n_90 < n_todos
    assert n_90 == (b['fatia_sus'] >= 0.9).sum() - R_singletons(b)
    assert list(res.columns) == R.SAIDA_COLS


def R_singletons(b):
    d = b[b['fatia_sus'] >= 0.9]
    return len(d) - len(C.sem_singletons(d, [['uf_ano']]))


def test_main_writes_output(tmp_path):
    _raiz(tmp_path)
    assert R.main(['--raiz', str(tmp_path)]) == 0
    passos = pd.read_csv(tmp_path / 'results' / '13_recursos_amostra.csv')
    assert list(passos.columns) == R.PASSOS_COLS
    assert passos['passo'].iloc[0] == 'amostra_sem_recursos' and passos['perdidos'].iloc[0] == 0
    out = pd.read_csv(tmp_path / 'results' / '13_recursos.csv')
    assert list(out.columns) == R.SAIDA_COLS
    assert set(out['medida']) == set(R.MEDIDAS)
    assert len(out) == len(R.MEDIDAS) * 2 * (3 + 4)


def test_losses_of_each_step_counted(tmp_path):
    _raiz(tmp_path)
    p = tmp_path / 'data' / 'derived'
    rec = pd.read_csv(p / 'recursos.csv.gz', dtype={'cnes': str})
    sihr = pd.read_csv(p / 'sih' / 'recursos_sih.csv.gz', dtype={'cnes': str})
    hm = pd.read_csv(p / 'hospitais_mes.csv.gz', dtype={'cnes': str})
    am = pd.read_csv(p / 'amostra.csv.gz', dtype={'cnes': str})
    k = lambda c, a: (rec.cnes == c) & (rec.ano == a)
    rec.loc[k('0001000', 2015), 'leitos_exist'] = 0                      # out before the steps (no beds)
    rec.loc[k('0001001', 2015), 'leitos_sus'] = 0                        # stays: SUS beds are not the filter
    rec.loc[k('0001001', 2015), 'fatia_sus'] = 0
    rec.loc[k('0001002', 2015), 'uf'] = np.nan                           # sem_uf
    rec = rec[~(k('0001009', 2016) | k('0001010', 2022) | k('0001011', 2020))]   # amostra_sem_recursos (2020: not
                                                                                  # a main year, not counted)
    sihr = sihr[~((sihr.cnes == '0001003') & (sihr.ano == 2015))]        # sem_linha_sih
    sihr = sihr[~((sihr.cnes == '0001004') & (sihr.ano == 2015))]
    sihr.loc[(sihr.cnes == '0001005') & (sihr.ano == 2015), 'internacoes'] = 0     # internacoes_zero
    hm.loc[(hm.cnes == '0001006') & (hm.competencia // 100 == 2015), 'tipo'] = 'indefinido'   # tipo_indefinido
    hm = hm[~((hm.cnes == '0001007') & (hm.competencia // 100 == 2015))]                       # sem_tipo
    am = am[~((am.cnes == '0001008') & (am.ano == 2015))]                                      # sem_amostra
    rec.to_csv(p / 'recursos.csv.gz', index=False)
    sihr.to_csv(p / 'sih' / 'recursos_sih.csv.gz', index=False)
    hm.to_csv(p / 'hospitais_mes.csv.gz', index=False)
    am.to_csv(p / 'amostra.csv.gz', index=False)
    b, passos = R.base(str(tmp_path))
    q = passos.set_index('passo')
    assert passos['passo'].tolist()[:2] == ['amostra_sem_recursos', 'inicio']
    # the first step: sample hospital-years of the main years (40 x 3, less the one removed from the sample) with
    # no row in recursos.csv.gz (a row with no beds still counts as a row)
    assert q.loc['amostra_sem_recursos', ['perdidos', 'restantes']].tolist() == [2, 40 * 3 - 1 - 2]
    assert q.loc['inicio', 'restantes'] == 40 * 3 - 2 - 1
    assert q['perdidos'].to_dict() == {'amostra_sem_recursos': 2, 'inicio': 0, 'sem_linha_sih': 2,
                                       'internacoes_zero': 1, 'sem_tipo': 1, 'tipo_indefinido': 1, 'sem_amostra': 1,
                                       'sem_uf': 1}
    assert q.loc['sem_uf', 'restantes'] == len(b) == 40 * 3 - 2 - 1 - 7
    assert q['restantes'].iloc[2:].is_monotonic_decreasing
    r = b[(b.cnes == '0001001') & (b.ano == 2015)].iloc[0]               # kept, with its denominators undefined
    assert np.isnan(r['ocupacao']) and r['leitos_sus_por_mil_internacoes'] == 0   # beds / admissions is 0, not undefined
    assert r['horas_medico_por_mil_internacoes'] == 0
    assert R.conta_nan(b)['ocupacao'] == 1
