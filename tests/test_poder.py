"""Tests of code/08_poder.py: the minimum detectable effect from the exact variance of the linear estimators."""
import functools
import importlib
import os

import numpy as np
import pandas as pd
from scipy import stats

A = importlib.import_module('06_amostra')
C = importlib.import_module('comum')
E = importlib.import_module('05_estimadores')
PE = importlib.import_module('07_primeiro_estagio')
PO = importlib.import_module('08_poder')


@functools.lru_cache(maxsize=None)
def _painel(pacientes, semente, municipios):
    geo = E.mapa(semente, municipios=municipios, ufs=3, pacientes=pacientes)
    rng = np.random.default_rng(semente + 1)
    d = E.pacientes(geo, rng, {}, 0.0).drop(columns='y')
    n = len(d)
    d['faixa_idade'] = A.faixa_idade(d['idade'])
    d['diag3'] = d['condicao'].astype(str) + pd.Series(rng.choice(['1', '2'], n))
    d['charlson_pre_cat'] = A.categoria_charlson(rng.integers(0, 5, n))
    d['mes_inter'] = d['ano'] * 100 + rng.integers(1, 13, n)
    mun = geo['munic_res'].unique()
    cov = np.random.default_rng(semente + 2)
    d['log_populacao'] = d['munic_res'].map(dict(zip(mun, cov.uniform(8, 13, len(mun)))))
    d['idhm'] = d['munic_res'].map(dict(zip(mun, cov.uniform(0.5, 0.85, len(mun)))))
    d['d_publico_oss'] = np.fmin(d['d_publico'], d['d_oss'])
    for t in ('filantropico', 'lucrativo'):
        d['z2_' + t] = d['d_publico_oss'] - d['d_' + t]
    return d


def painel(pacientes=3000, semente=3, municipios=60):
    """A design with the sample's columns: 05_estimadores' toy patients on the map of `semente` (the map does not
    depend on `pacientes`; three states, two years), age band, two diagnoses per condition, Charlson category, month
    of admission, and log population and IDHM by municipality (the same values whatever the number of patients)."""
    return _painel(pacientes, semente, municipios).copy()


# ------------------------------------------------------------------ the MDE
def test_mde_falls_with_n():
    """The MDE with twice the patients is smaller, on both paths and in every row. With every patient duplicated in
    the same municipalities, the independent part of the variance halves and the cluster part does not change: the
    MDE falls by exactly 1/sqrt(2) when rho = 0, and by less when rho > 0 (path 2; in path 1 the municipality
    effects absorb the cluster part)."""
    um, dois = painel(3000), painel(6000)
    for caminho in PO.CAMINHOS:
        a, b = PO.poder(um, caminho), PO.poder(dois, caminho)
        k = len(PO.ENDOGENAS_CAMINHO[caminho])
        assert len(a) == len(b) == k * len(PO.TAXAS_BASE) * len(PO.RHOS) * len(PO.ALFAS)
        assert 1.8 < b['n'].iloc[0] / a['n'].iloc[0] < 2.2
        assert (b['mde'].to_numpy() < a['mde'].to_numpy()).all(), caminho

        c = PO.poder(pd.concat([um, um], ignore_index=True), caminho)
        assert c['n'].iloc[0] == 2 * a['n'].iloc[0] and c['clusters'].iloc[0] == a['clusters'].iloc[0]
        razao = c['mde'].to_numpy() / a['mde'].to_numpy()
        zero = (a['rho'] == 0).to_numpy()
        np.testing.assert_allclose(razao[zero], 1 / np.sqrt(2), rtol=1e-8)
        assert (razao[~zero] < 1).all()
        if caminho != 'ajuste':
            assert (razao[~zero] > 1 / np.sqrt(2) + 1e-3).all()
        else:
            np.testing.assert_allclose(razao[~zero], 1 / np.sqrt(2), rtol=1e-8)


def test_mde_formula_and_layout():
    """Rows: every contrast, base rate, rho and alpha, in points; MDE = (t_{1-alpha/2} + t_{0.8}) sd with G - 1
    degrees of freedom; sd = sqrt(p0 (1 - p0) ((1 - rho) V0_jj + rho V1_jj)); larger with a smaller alpha and with
    rho on path 2; the primary contrasts flagged."""
    d = painel(3000)
    P = PO.prepara(d, 'iv')
    G = P['G']
    V0, V1 = PO.variancias(PO.ajustados(P['X'], P['W'], P['Z']), P['g'])
    r = PO.poder(d, 'iv')
    assert list(r.columns) == PO.SAIDA_COLS and r['nota'].isna().all()
    assert set(r['taxa_base']) == {8.0, 12.0, 16.0, 20.0} and set(r['rho']) == {0.0, 0.01}
    assert set(r['alfa']) == {0.05, 0.025} and list(r['contraste'].unique()) == ['filantropico', 'lucrativo', 'oss']
    assert (r['primario'] == r['contraste'].isin(['filantropico', 'lucrativo'])).all()
    for _, x in r.iterrows():
        j = list(PO.CONTRASTES).index(x['contraste'])
        p0 = x['taxa_base'] / 100
        dp = np.sqrt(p0 * (1 - p0) * ((1 - x['rho']) * V0[j, j] + x['rho'] * V1[j, j]))
        q = stats.t.ppf(1 - x['alfa'] / 2, G - 1) + stats.t.ppf(0.8, G - 1)
        np.testing.assert_allclose([x['dp'], x['mde']], [100 * dp, 100 * q * dp], rtol=1e-12)
    k = ['contraste', 'taxa_base', 'rho']
    a05 = r[r['alfa'] == 0.05].set_index(k)['mde']
    a025 = r[r['alfa'] == 0.025].set_index(k)['mde']
    assert (a025 > a05.loc[a025.index]).all()
    r0 = r[r['rho'] == 0].set_index(['contraste', 'taxa_base', 'alfa'])['mde']
    r1 = r[r['rho'] == 0.01].set_index(['contraste', 'taxa_base', 'alfa'])['mde']
    assert (r1 > r0.loc[r1.index]).all()
    # the two-type path: its two contrasts, both primary, from its own design (z2 instruments, OSS coded public)
    P2 = PO.prepara(d, 'iv_2tipos')
    assert P2['x'] == ['tipo_filantropico', 'tipo_lucrativo'] and P2['z'] == ['z2_filantropico', 'z2_lucrativo']
    r2 = PO.poder(d, 'iv_2tipos')
    assert list(r2['contraste'].unique()) == ['filantropico', 'lucrativo'] and r2['primario'].all()
    V0, V1 = PO.variancias(PO.ajustados(P2['X'], P2['W'], P2['Z']), P2['g'])
    x = r2.iloc[0]
    q = stats.t.ppf(1 - x['alfa'] / 2, P2['G'] - 1) + stats.t.ppf(0.8, P2['G'] - 1)
    p0 = x['taxa_base'] / 100
    np.testing.assert_allclose(x['mde'], 100 * q * np.sqrt(p0 * (1 - p0) * V0[0, 0]), rtol=1e-12)


# ------------------------------------------------------------------ A against the estimators
def test_coefficients_are_a_times_y():
    """b = A y, A = (X^'X^)^-1 X^': the 2SLS coefficients of the types (comum.mqo2e, 05_estimadores.iv) and the OLS
    coefficients of path 1 (comum.mqo2e with the types as exogenous regressors, and 05_estimadores.ajuste, which is
    statsmodels), to 1e-10 on a synthetic outcome; A applied to the outcome before the fixed effects are absorbed
    gives the same (to the tolerance of the alternating projections). V0 = A A'."""
    d = painel(3000)
    d['y'] = (np.random.default_rng(5).uniform(size=len(d)) < 0.12).astype(float)
    for caminho, (instrumentos, controles, fes) in PO.CAMINHOS.items():
        endogenas = PO.ENDOGENAS_CAMINHO[caminho]
        k = len(endogenas)
        di = d.assign(**{c: PE.inteiros(d[c]) for c in [c for f in fes for c in f] + [PO.CLUSTER]
                         if not pd.api.types.is_numeric_dtype(d[c])})
        P = C.prepara(di, 'y', endogenas, instrumentos, controles, fes, PO.CLUSTER)
        Q = PO.prepara(d, caminho)
        assert (P['n'], P['G'], P['singletons']) == (Q['n'], Q['G'], Q['singletons'])
        Xh = PO.ajustados(Q['X'], Q['W'], Q['Z'])
        V0, _ = PO.variancias(Xh, Q['g'])
        A_ = V0 @ Xh.T
        np.testing.assert_allclose(A_ @ A_.T, V0, rtol=1e-10, atol=1e-14)
        vazio = np.zeros((P['n'], 0))
        if instrumentos:
            b = C.mqo2e(P['y'], P['X'], P['W'], P['Z'], P['g'])[0][:k]
            ref = E.iv(di, 'y', endogenas, instrumentos, controles, fes, PO.CLUSTER)['coef'].to_numpy()
        else:
            b = C.mqo2e(P['y'], vazio, np.column_stack([P['X'], P['W']]), vazio, P['g'])[0][:k]
            ref = E.ajuste(di, 'y', endogenas, [], fes, PO.CLUSTER)['coef'].to_numpy()
        np.testing.assert_allclose(A_ @ P['y'], b, rtol=1e-10, atol=1e-13)
        np.testing.assert_allclose(ref, b, rtol=1e-10, atol=1e-13)
        bruto = C.sem_singletons(di, fes)['y'].to_numpy()
        np.testing.assert_allclose(A_ @ bruto, b, rtol=1e-8, atol=1e-11)


# ------------------------------------------------------------------ Monte Carlo
def desenho(d, caminho, fes=None):
    """A fixed design for simulated outcomes: comum.prepara of a path's specification (fixed effects `fes` if given),
    after the singletons are dropped from the frame, so that its rows are the frame's; the fixed-effect codes of those
    rows (to absorb simulated outcomes), and the type dummies."""
    instrumentos, controles, f = PO.CAMINHOS[caminho]
    f = f if fes is None else fes
    d = d.assign(**{c: PE.inteiros(d[c]) for c in [c for g in f for c in g] + [PO.CLUSTER]
                    if not pd.api.types.is_numeric_dtype(d[c])})
    d = C.sem_singletons(d, f).reset_index(drop=True)
    endogenas = PO.ENDOGENAS_CAMINHO[caminho]
    P = C.prepara(d, None, endogenas, instrumentos, controles, f, PO.CLUSTER)
    assert P['sem_dado'] == 0 and P['singletons'] == 0 and P['n'] == len(d)
    return P, C.codigos(d, f), d[endogenas].to_numpy(float)


def simula(P, cods, D, p0, rho, reps, rng, efeito=(0.0, 0.0, 0.0)):
    """`reps` outcomes on the design: Bernoulli with probability p_g + D efeito, where p_g, the probability of the
    admission's residence municipality, is p0 when rho = 0 and else drawn from Beta(p0 (1/rho - 1), (1 - p0)
    (1/rho - 1)), whose mean is p0 and whose variance is rho p0 (1 - p0): with no effect the outcome has variance
    p0 (1 - p0) and correlation rho within a municipality. Returns the coefficients of the types and their clustered
    standard errors, one row per outcome, from comum.mqo2e on the absorbed outcome (2SLS with instruments, OLS of the
    outcome on the types and controls without)."""
    g, G, n = P['g'], P['G'], P['n']
    X, W, Z = P['X'], P['W'], P['Z']
    p, vazio = X.shape[1], np.zeros((n, 0))
    b, ep = [], []
    for inicio in range(0, reps, 250):
        m = min(250, reps - inicio)
        pg = rng.beta(p0 * (1 / rho - 1), (1 - p0) * (1 / rho - 1), (G, m)) if rho > 0 else np.full((G, m), p0)
        pr = pg[g] + (D @ np.asarray(efeito))[:, None]
        assert pr.min() >= 0 and pr.max() <= 1
        Y = C.absorve((rng.uniform(size=(n, m)) < pr).astype(float), cods)
        for c in range(m):
            bc, V, _ = (C.mqo2e(Y[:, c], X, W, Z, g) if Z.shape[1]
                        else C.mqo2e(Y[:, c], vazio, np.column_stack([X, W]), vazio, g))
            b.append(bc[:p])
            ep.append(np.sqrt(np.diag(V)[:p]))
    return np.array(b), np.array(ep)


def test_variance_matches_monte_carlo():
    """The analytic sd(b) against the s.d. of the coefficients over 2,000 simulated outcomes with no effect (p0 = 0.12;
    rho = 0 and 0.05, the correlation drawn as a municipality random effect), on three designs: path 2 (2SLS, the
    main specification), OLS of the types with state x year and patient effects (where the cluster part is not
    absorbed), and path 1 (OLS with residence-municipality and month effects: V1 = 0, rho only scales by 1 - rho).
    Tolerance: 4 Monte Carlo standard errors of the simulated s.d., sqrt((kurtosis - 1) / (4 reps)) relative."""
    d = painel(4000, semente=7, municipios=100)
    rng = np.random.default_rng(20261130)
    reps, p0 = 2000, 0.12
    sem_uf = [['uf_ano']] + PE.FES_PACIENTE + [[PE.CHARLSON]]
    for nome, caminho, fes in (('iv', 'iv', None), ('ols_uf_ano', 'ajuste', sem_uf), ('ajuste', 'ajuste', None)):
        P, cods, D = desenho(d, caminho, fes)
        V0, V1 = PO.variancias(PO.ajustados(P['X'], P['W'], P['Z']), P['g'])
        if nome == 'ajuste':
            assert np.abs(V1).max() < 1e-12 * np.abs(V0).max()
        else:
            assert (np.diag(V1) > np.diag(V0)).all()      # municipalities of about 40 admissions
        for rho in (0.0, 0.05):
            b, _ = simula(P, cods, D, p0, rho, reps, rng)
            dp = PO.mde(V0, V1, P['G'], p0, rho, 0.05)[0]
            s = b.std(axis=0, ddof=1)
            curtose = ((b - b.mean(axis=0)) ** 4).mean(axis=0) / b.var(axis=0) ** 2
            ep_rel = np.sqrt((curtose - 1) / (4 * reps))
            assert (np.abs(s / dp - 1) < 4 * ep_rel).all(), (nome, rho, s / dp, ep_rel)


def test_rejection_at_mde_near_80_percent():
    """With true effects equal to the MDE of the two primary contrasts (alpha 0.05, power 80%, p0 = 0.5, at which the
    Bernoulli variance changes least under the alternative), the clustered t test of 2SLS (comum.mqo2e) rejects in
    about 80% of 2,000 simulated outcomes, for rho = 0 and 0.01; so does the t test with the analytic sd. Tolerance:
    4 Monte Carlo standard errors of a rate of 0.8, 4 sqrt(0.8 x 0.2 / 2000) = 0.036. The design has about 960
    municipalities: with about 200 the clustered sandwich understates the spread by 3-10% and this test rejects in
    81-84% (pap/implementation_notes.md)."""
    P, cods, D = desenho(painel(12000, semente=3, municipios=1000), 'iv')
    V0, V1 = PO.variancias(PO.ajustados(P['X'], P['W'], P['Z']), P['g'])
    rng = np.random.default_rng(20261131)
    reps, G = 2000, P['G']
    tc = stats.t.ppf(0.975, G - 1)
    tol = 4 * np.sqrt(0.8 * 0.2 / reps)
    for rho in (0.0, 0.01):
        dp, m = PO.mde(V0, V1, G, 0.5, rho, 0.05)
        b, ep = simula(P, cods, D, 0.5, rho, reps, rng, efeito=(m[0], m[1], 0.0))
        for j in (0, 1):
            agrupado = (np.abs(b[:, j] / ep[:, j]) > tc).mean()
            analitico = (np.abs(b[:, j] / dp[j]) > tc).mean()
            assert abs(agrupado - 0.8) < tol and abs(analitico - 0.8) < tol, (rho, j, agrupado, analitico)


# ------------------------------------------------------------------ end to end
def test_end_to_end_on_synthetic_files(tmp_path, monkeypatch):
    """06, 07 and 08 on the synthetic files of tests/test_amostra.py (years 2018-2020): no sealed file is opened;
    480 rows, every one computed; path 2 has the n, clusters and dropped rows of 07's main first stage in every
    sample; path 1 covers the population of 2018-2019 (n + sem_dado + singletons), reading it in blocks gives the
    same frame."""
    from test_amostra import escreve, mundo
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
    lidos.clear()
    PO.main(['--raiz', raiz])
    # only the sample is read, and 08's own parts when the results are assembled
    assert lidos and {os.path.basename(p) for p in lidos if PO.PARTES not in p} == {'amostra.csv.gz'}
    assert not [p for p in lidos if 'desfecho' in p]

    r = ler(os.path.join(raiz, PO.SAIDA))
    assert list(r.columns) == PO.SAIDA_COLS
    assert len(r) == len(PO.AMOSTRAS) * sum(len(e) for e in PO.ENDOGENAS_CAMINHO.values()) * 4 * 2 * 2
    assert r['nota'].isna().all() and (r['mde'] > r['dp']).all() and (r['dp'] > 0).all()
    assert list(r['caminho'].unique()) == ['iv', 'iv_2tipos', 'ajuste']
    assert list(r['amostra'].unique()) == list(PO.AMOSTRAS)
    assert set(r.loc[r['caminho'] == 'iv_2tipos', 'contraste']) == {'filantropico', 'lucrativo'}
    conta = ['n', 'clusters', 'sem_dado', 'singletons']
    todos = ler(os.path.join(raiz, PE.SAIDA))
    for caminho, esp in PO.ESPECIFICACOES_IV.items():
        pe = todos[todos['especificacao'] == esp].groupby('amostra')[conta].first()
        iv = r[r['caminho'] == caminho].groupby('amostra')[conta].agg(['min', 'max'])
        for c in conta:
            assert (iv[(c, 'min')] == iv[(c, 'max')]).all()
            assert (iv[(c, 'min')] == pe.loc[iv.index, c]).all(), (caminho, c)

    am = A.le_amostra(os.path.join(raiz, A.SAIDA), ['condicao', 'covid'])
    pop = am[~am['covid']]
    aj = r[r['caminho'] == 'ajuste'].groupby('amostra')[['n', 'sem_dado', 'singletons']].first().sum(axis=1)
    assert aj['conjunta'] == len(pop)
    for c in A.sih.CONDICOES:
        assert aj[c] == (pop['condicao'] == c).sum()
    f = PO.le_populacao(raiz, bloco=500)
    assert list(f.columns) == PO.COLUNAS_AJUSTE and len(f) == len(pop) == PO.conta_populacao(raiz, bloco=700)
    todo = A.le_amostra(os.path.join(raiz, A.SAIDA))
    todo = todo[~todo['covid']].reset_index(drop=True)
    for c in PO.COLUNAS_AJUSTE:
        if c in [g[0] for g in PO.FES_AJUSTE]:
            assert (pd.factorize(f[c])[0] == pd.factorize(todo[c])[0]).all(), c
        else:
            assert (f[c].astype(object).to_numpy() == todo[c].astype(object).to_numpy()).all(), c


def test_parts_skip_finished_blocks_and_record_runtime_errors(tmp_path, monkeypatch):
    """08 writes each (path, sample) block to its part: a rerun computes nothing and gives the same file; a removed
    part is the only block computed again (the other paths' frames are not read); a RuntimeError in one block
    (the fixed effects not absorbed) is recorded in its row and the others go on."""
    from test_amostra import escreve, mundo
    raiz = str(tmp_path)
    escreve(raiz, mundo(semente=5))
    A.main(['--raiz', raiz, '--anos', '2018', '2019', '2020'])
    PO.main(['--raiz', raiz])
    saida = os.path.join(raiz, PO.SAIDA)
    with open(saida, 'rb') as f:
        primeira = f.read()
    chamadas, lidas = [], []
    prepara, le = PO.prepara, PE.le
    monkeypatch.setattr(PO, 'prepara', lambda d, c: chamadas.append(c) or prepara(d, c))
    monkeypatch.setattr(PE, 'le', lambda raiz, esp, *a, **k: lidas.append(esp) or le(raiz, esp, *a, **k))
    PO.main(['--raiz', raiz])
    with open(saida, 'rb') as f:
        assert f.read() == primeira
    assert chamadas == [] and lidas == []
    pasta = os.path.dirname(PE.caminho_bloco(A.pasta_partes(raiz, PO.PARTES, PO.CODIGO + [os.path.join(raiz, A.SAIDA)]),
                                             'x', 'y'))
    os.remove(PE.caminho_bloco(pasta, 'iv_2tipos', 'ic'))
    PO.main(['--raiz', raiz])
    assert chamadas == ['iv_2tipos'] and lidas == ['principal_2tipos']
    with open(saida, 'rb') as f:
        assert f.read() == primeira
    # a RuntimeError in one block: recorded, the others computed
    for p in os.listdir(pasta):
        os.remove(os.path.join(pasta, p))
    chamadas.clear()

    def falha(d, c):
        chamadas.append(c)
        if len(chamadas) == 2:
            raise RuntimeError('absorve did not converge')
        return prepara(d, c)
    monkeypatch.setattr(PO, 'prepara', falha)
    PO.main(['--raiz', raiz])
    r = pd.read_csv(saida)
    notas = r[r['nota'].notna()]
    assert len(notas) == 1 and notas.iloc[0]['nota'] == 'absorve did not converge'
    assert (notas.iloc[0]['caminho'], notas.iloc[0]['amostra']) == ('iv', 'avc')
    assert r['mde'].notna().sum() == len(r) - 1
