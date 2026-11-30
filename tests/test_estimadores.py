"""Estimators of code/05_estimadores.py, checked on simulated outcomes built on toy maps and against linearmodels
(IV2SLS and IVGMM with the fixed effects as dummy variables). No real data and no outcome are read.

Maps: the simulations run on the maps of E.MAPAS (three seeds), the same maps as results/05_simulacao.csv. A test
that simulates on one map says which; test_committed_results_agree checks the same claims on all three maps in the
committed results.

Units: `simulacao` takes and returns effects in percentage points of the death probability; `iv`, `ajuste` and
`f_sw` work in the units of the outcome (a 0/1 death indicator).
"""
import importlib
import os

import numpy as np
import pandas as pd
import pytest
from scipy import stats

E = importlib.import_module('05_estimadores')
C = importlib.import_module('comum')

SEMENTE = 20261130
EFEITOS = {'filantropico': -2.0, 'lucrativo': 1.0}       # percentage points; oss 0
GRAVIDADE = 10.0                                          # hidden severity: +10 points of death probability
RESULTADOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'results', '05_simulacao.csv')


# ------------------------------------------------------------------ helpers
def pequena(semente=1, **kw):
    """A small simulated sample (60 municipalities, 3 states, 2 years, about 3,000 patients) for the comparisons
    with linearmodels."""
    rng = np.random.default_rng(semente)
    geo = E.geografia(rng, municipios=60, ufs=3, pacientes=3000)
    return E.pacientes(geo, rng, EFEITOS, GRAVIDADE, **kw)


CONTROLES_NUMERICOS = ['idade', 'd_qualquer', 'urbanizacao']


def exogenas_lm(d):
    """The default controls of `iv` (sex and condition as dummies, first level dropped) and one dummy per state-year
    (no constant): the fixed effects as dummy variables. Returns the matrix and the number of control columns."""
    ctrl = pd.concat([d[CONTROLES_NUMERICOS].astype(float),
                      pd.get_dummies(d[['sexo', 'condicao']], drop_first=True, dtype=float)], axis=1)
    fe = pd.get_dummies(d.uf_ano, prefix='fe', dtype=float)
    return pd.concat([ctrl, fe], axis=1), ctrl.shape[1]


def correcao(d, K):
    """Small-sample factor of comum.py: G/(G-1) x (N-1)/(N-K), with K the regressors that are not absorbed (the
    fixed effects are not counted)."""
    N, G = len(d), d.munic_res.nunique()
    return G / (G - 1) * (N - 1) / (N - K)


def grupos(d):
    return pd.Series(pd.factorize(d.munic_res)[0], index=d.index)


def preparado(d, endogenas=E.ENDOGENAS, instrumentos=E.INSTRUMENTOS):
    return C.prepara(d, None, endogenas, instrumentos, E.CONTROLES_IV, E.FES_IV, E.CLUSTER)


def f_wald_antigo(P, homocedastico=False):
    """Test-only: the plug-in recipe of the first version of f_sw (2SLS residual e_j of x_j on the others; Wald
    statistic of the instruments in the OLS of e_j on instruments and controls, over k - p + 1). That OLS has the
    unrestricted first-stage residual, so this is the Wald form's quadratic form at the 2SLS coefficient instead
    of at its minimum. With homocedastico, the variance of the instruments' coefficients is (Z~'Z~)^-1 (unit
    scale)."""
    X, W, Z, g = P['X'], P['W'], P['Z'], P['g']
    n, p, k = X.shape[0], X.shape[1], Z.shape[1]
    vazio = np.zeros((n, 0))
    F = []
    for j in range(p):
        _, _, e = C.mqo2e(X[:, j], np.delete(X, j, axis=1), W, Z, g)
        I = np.column_stack([Z, W])
        b, V, _ = C.mqo2e(e, vazio, I, vazio, g)
        if homocedastico:
            V = np.linalg.inv(I.T @ I)
        F.append(C.wald(b[:k], V[:k, :k]) / (k - p + 1))
    return F


def problemas_tamanho(s):
    """Checks of the clustered t test of 2SLS under null effects, from the estimates and standard errors (so that
    wrong standard errors show): per type, the s.d. of the estimates over their mean standard error in [0.8, 1.25];
    rejection at 5% (t with G-1 degrees of freedom) pooled over the three types in [2.5%, 12%] and per type in
    [1%, 15%]. The bands admit the distortion measured on the three maps (rejection up to about 10% for one
    type) and exclude standard errors off by a factor of 1.5 either way (test_size_check_catches_wrong_se).
    Returns the list of failed checks."""
    q = stats.t.ppf(0.975, s.clusters - 1)
    falhas, rej = [], []
    for t in E.TIPOS:
        razao = s[f'iv_{t}'].std() / s[f'iv_{t}_ep'].mean()
        r = (np.abs(s[f'iv_{t}'] / s[f'iv_{t}_ep']) > q).mean()
        rej.append(r)
        if not 0.8 <= razao <= 1.25:
            falhas.append(f'{t}: s.d./s.e. {razao:.3f}')
        if not 0.01 <= r <= 0.15:
            falhas.append(f'{t}: rejection {r:.3f}')
    if not 0.025 <= np.mean(rej) <= 0.12:
        falhas.append(f'pooled rejection {np.mean(rej):.3f}')
    return falhas


# ------------------------------------------------------------------ the three tests of the plan
@pytest.fixture(scope='module')
def sim_efeitos():
    """Map MAPAS[0]; the same map and patient seed as the first 200 replications of scenario `efeitos` on that map
    in results/05_simulacao.csv."""
    return E.simulacao(200, EFEITOS, GRAVIDADE, semente=SEMENTE, semente_mapa=E.MAPAS[0],
                       estimadores=('iv', 'ajuste'))


@pytest.fixture(scope='module')
def sim_nulo():
    """Map MAPAS[0], null effects; the same map and patient seed as the first 200 replications of scenario `nulo`
    on that map in results/05_simulacao.csv."""
    return E.simulacao(200, {}, GRAVIDADE, semente=SEMENTE + 10, semente_mapa=E.MAPAS[0], estimadores=('iv',))


def checa_recuperacao(s):
    """2SLS medians within 0.3 points of -2 and +1; risk adjustment more than 0.5 points below both."""
    assert abs(s.iv_filantropico.median() - (-2.0)) < 0.3
    assert abs(s.iv_lucrativo.median() - 1.0) < 0.3
    assert s.ajuste_filantropico.median() < -2.0 - 0.5
    assert s.ajuste_lucrativo.median() < 1.0 - 0.5


def test_iv_recovers_effects(sim_efeitos):
    """Map MAPAS[0] (the other two maps: test_committed_results_agree). True effects of -2 (nonprofit) and +1
    (for-profit) points; a hidden severity that raises death by 10 points and sends sicker patients to public
    hospitals. The median, not the mean: a just-identified IV estimator has no finite moments. 200 replications:
    the s.d. of the for-profit estimate is about 1.3 points, so the Monte Carlo s.e. of its median is about 0.11
    and the tolerance of 0.3 is about 2.7 of them. Risk adjustment does not see the severity, so the public
    hospitals look worse than they are: both private coefficients are pushed down."""
    assert len(sim_efeitos) == 200
    checa_recuperacao(sim_efeitos)


def test_iv_size(sim_nulo):
    """Map MAPAS[0] (the other two maps: test_committed_results_agree). Null effects, the same hidden severity:
    the checks of problemas_tamanho."""
    assert problemas_tamanho(sim_nulo) == []


def test_size_check_catches_wrong_se(sim_nulo):
    """The size checks fail when the standard errors are multiplied or divided by 1.5."""
    for fator in (1.5, 1 / 1.5):
        s = sim_nulo.copy()
        for t in E.TIPOS:
            s[f'iv_{t}_ep'] *= fator
        assert problemas_tamanho(s), fator


def test_f_sw_flags_weak_one():
    """On each of the three maps: when every type's choice follows distance, the three conditional F are at least
    10, the threshold of the registered rule (five draws per map); when OSS patients are assigned whatever the
    distances (z_oss unrelated to its type), the OSS F is below 10 in at least 9 of 10 draws per map, and the
    median of each of the three F is below 10.

    The OSS F is then a random variable that does not grow with n, so in principle it can exceed 10 in a few
    draws. The other two F are small as well, though not in every draw (above 200 in some): with one type
    unrelated to every instrument, the first-step coefficient on it is
    O_p(sqrt(n)), so the residuals that build the weight are O_p(sqrt(n)) and the statistic is O_p(1) at any
    sample size (comum.f_condicional). Under the registered rule (both private types must pass), an irrelevant
    OSS instrument therefore makes path 1 the main one in most draws. f_sw is the Wald form, the rule's
    statistic."""
    for i, sm in enumerate(E.MAPAS):
        geo = E.mapa(sm)
        rng = np.random.default_rng(SEMENTE + 20 + i)
        forte = [E.f_sw(E.pacientes(geo, rng, EFEITOS, GRAVIDADE)) for _ in range(5)]
        fraco = [E.f_sw(E.pacientes(geo, rng, EFEITOS, GRAVIDADE, ignora_distancia=('oss',))) for _ in range(10)]
        assert min(f[k] for f in forte for k in E.ENDOGENAS) >= 10, sm
        assert np.mean([f['tipo_oss'] < 10 for f in fraco]) >= 0.9, sm
        for k in E.ENDOGENAS:
            assert np.median([f[k] for f in fraco]) < 10, (sm, k)


# ------------------------------------------------------------------ checks against linearmodels
def test_iv_matches_linearmodels():
    """Coefficients equal to 1e-8; clustered standard errors equal once linearmodels' uncorrected sandwich
    (debiased=False) gets the factor of comum.py; p-values from t with G-1 degrees of freedom."""
    from linearmodels.iv import IV2SLS
    d = pequena()
    meu = E.iv(d).set_index('termo')
    X, m = exogenas_lm(d)
    lm = IV2SLS(d.y, X, d[E.ENDOGENAS], d[E.INSTRUMENTOS]).fit(cov_type='clustered', clusters=grupos(d),
                                                                debiased=False)
    c = correcao(d, len(E.ENDOGENAS) + m)
    G = d.munic_res.nunique()
    assert (meu.n == len(d)).all() and (meu.clusters == G).all()
    for t in E.ENDOGENAS:
        assert meu.loc[t, 'coef'] == pytest.approx(lm.params[t], abs=1e-8)
        assert meu.loc[t, 'ep'] == pytest.approx(lm.std_errors[t] * np.sqrt(c), rel=1e-6)
        tt = meu.loc[t, 'coef'] / meu.loc[t, 'ep']
        assert meu.loc[t, 'p'] == pytest.approx(2 * stats.t.sf(abs(tt), G - 1), rel=1e-9)
        q = stats.t.ppf(0.975, G - 1) * meu.loc[t, 'ep']
        assert meu.loc[t, 'ic_inf'] == pytest.approx(meu.loc[t, 'coef'] - q, rel=1e-9)
        assert meu.loc[t, 'ic_sup'] == pytest.approx(meu.loc[t, 'coef'] + q, rel=1e-9)


def f_distancia_minima(d, j, outras, instrumentos):
    """Independent reference for the Wald form, from linearmodels and scipy only: first-stage coefficients of each
    type on the instruments, controls and state-year dummies (OLS); the 2SLS coefficient d1 of type j on the
    others; V, the clustered variance (debiased=False, times c with K = k + controls) of the instruments'
    coefficients in the OLS of x_j - X_-j d1, whose residual is the unrestricted first-stage residual at d1; then
    a numerical minimization over d of (pi_j - Pi_-j d)' V^-1 (pi_j - Pi_-j d), V held fixed. Returns the minimum."""
    from linearmodels.iv import IV2SLS
    from scipy.optimize import minimize
    X, m = exogenas_lm(d)
    ZX = pd.concat([d[instrumentos], X], axis=1)
    pi = {t: IV2SLS(d[t], ZX, None, None).fit(cov_type='unadjusted').params[instrumentos].to_numpy()
          for t in [j] + outras}
    a = pi[j]
    if outras:
        d1 = IV2SLS(d[j], X, d[outras], d[instrumentos]).fit(cov_type='unadjusted').params[outras].to_numpy()
        B = np.column_stack([pi[t] for t in outras])
        w = d[j] - d[outras].to_numpy() @ d1
    else:
        d1, B, w = np.zeros(0), np.zeros((len(a), 0)), d[j]
    r = IV2SLS(w, ZX, None, None).fit(cov_type='clustered', clusters=grupos(d), debiased=False)
    V = r.cov.loc[instrumentos, instrumentos].to_numpy() * correcao(d, len(instrumentos) + m)
    Vi = np.linalg.inv(V)
    Q = lambda x: float((a - B @ x) @ Vi @ (a - B @ x))  # noqa: E731
    if not outras:
        return Q(d1)
    return minimize(Q, d1, method='BFGS', options={'gtol': 1e-10}).fun


@pytest.mark.parametrize('endogenas, instrumentos', [
    (E.ENDOGENAS, E.INSTRUMENTOS),                                       # k - p + 1 = 1
    (['tipo_filantropico', 'tipo_lucrativo'], E.INSTRUMENTOS),           # k - p + 1 = 2: pins the divisor
])
def test_f_sw_is_minimum_distance(endogenas, instrumentos):
    """(a), (c): f_sw (Wald form) of each type is the minimum over d of the robust distance of its first stage
    from the others', computed independently (linearmodels and scipy), over k - p + 1."""
    d = pequena()
    k, p = len(instrumentos), len(endogenas)
    meu = E.f_sw(d, endogenas=endogenas, instrumentos=instrumentos)
    for j in endogenas:
        ref = f_distancia_minima(d, j, [e for e in endogenas if e != j], instrumentos)
        assert meu[j] == pytest.approx(ref / (k - p + 1), rel=1e-6), j


def test_f_sw_one_endogenous_is_first_stage_f():
    """(b): with one endogenous regressor f_sw is the cluster-robust first-stage F: linearmodels' first-stage
    diagnostic `f.stat` (the clustered Wald statistic of the excluded instruments, debiased=False) over c and k."""
    from linearmodels.iv import IV2SLS
    d = pequena()
    Z = ['z_filantropico', 'z_lucrativo']
    meu = E.f_sw(d, endogenas=['tipo_filantropico'], instrumentos=Z)['tipo_filantropico']
    X, m = exogenas_lm(d)
    lm = IV2SLS(d.y, X, d[['tipo_filantropico']], d[Z]).fit(cov_type='clustered', clusters=grupos(d),
                                                             debiased=False)
    wald = float(lm.first_stage.diagnostics.loc['tipo_filantropico', 'f.stat'])
    assert meu == pytest.approx(wald / correcao(d, len(Z) + m) / len(Z), rel=1e-8)


def j_ivgmm(d, j, outras, instrumentos):
    """Reference for the score form: linearmodels' two-step IVGMM of type j on the other types, with the controls
    and state-year dummies as exogenous regressors and the instruments; clustered weight from the first-step
    (2SLS) residuals, no small-sample factor (debiased=False) and not centered; its j_stat is g'S^-1 g at the
    second step with that weight, the two-step Hansen J. Returns J and the number of control columns."""
    from linearmodels.iv import IVGMM
    X, m = exogenas_lm(d)
    r = IVGMM(d[j], X, d[outras] if outras else None, d[instrumentos], weight_type='clustered',
              clusters=grupos(d)).fit()
    return r.j_stat.stat, m


@pytest.mark.parametrize('endogenas, instrumentos', [
    (E.ENDOGENAS, E.INSTRUMENTOS),
    (['tipo_filantropico', 'tipo_lucrativo'], E.INSTRUMENTOS),
])
def test_f_sw_score_is_two_step_j(endogenas, instrumentos):
    """The score form of each type is linearmodels' two-step Hansen J of that type on the others, over the factor
    c of comum.py (K = p - 1 + controls) and k - p + 1."""
    d = pequena()
    k, p = len(instrumentos), len(endogenas)
    meu = E.f_sw_score(d, endogenas=endogenas, instrumentos=instrumentos)
    for j in endogenas:
        J, m = j_ivgmm(d, j, [e for e in endogenas if e != j], instrumentos)
        assert meu[j] == pytest.approx(J / correcao(d, p - 1 + m) / (k - p + 1), rel=1e-8), j


def test_f_sw_score_one_endogenous():
    """With one endogenous regressor the score form is the cluster-robust score statistic of the instruments in the
    first stage (variance from the restricted residual) over k: linearmodels' IVGMM J of the type on the controls
    with the instruments. Under clustering with strong instruments it is well below the first-stage F (the Wald
    form): about 8.0 against 34 on this panel."""
    d = pequena()
    Z = ['z_filantropico', 'z_lucrativo']
    meu = E.f_sw_score(d, endogenas=['tipo_filantropico'], instrumentos=Z)['tipo_filantropico']
    J, m = j_ivgmm(d, 'tipo_filantropico', [], Z)
    assert meu == pytest.approx(J / correcao(d, m) / len(Z), rel=1e-8)
    assert meu < E.f_sw(d, endogenas=['tipo_filantropico'], instrumentos=Z)['tipo_filantropico']


def test_f_sw_below_plug_in_wald():
    """(d): on clustered samples (the small panel and one draw on MAPAS[0]) the Wald form is at most the plug-in
    Wald of the first version for every type (the same quadratic form, at its minimum rather than at the 2SLS
    coefficient), and the score form is below it. With a homoskedastic weight (S = Z'Z, V = (Z'Z)^-1) the three
    coincide to 1e-8: the minimum is then at the 2SLS coefficient and all are e'P_Z e."""
    rng = np.random.default_rng(SEMENTE + 30)
    for d in (pequena(), E.pacientes(E.mapa(E.MAPAS[0]), rng, EFEITOS, GRAVIDADE)):
        P = preparado(d)
        antigo = np.array(f_wald_antigo(P))
        wald = np.array(C.f_condicional(P['X'], P['W'], P['Z'], P['g']))
        score = np.array(C.f_condicional(P['X'], P['W'], P['Z'], P['g'], forma='score'))
        assert np.all(wald <= antigo * (1 + 1e-12)) and np.all(score < antigo)
        unit = lambda Z, r: Z.T @ Z  # noqa: E731
        homo = f_wald_antigo(P, homocedastico=True)
        for forma in C.FORMAS:
            assert np.allclose(C.f_condicional(P['X'], P['W'], P['Z'], P['g'], peso=unit, forma=forma), homo,
                               rtol=1e-8, atol=0), forma


def test_iv_is_ajuste_when_types_instrument_themselves():
    """2SLS with the types as their own instruments is OLS: `iv` (own code) and `ajuste` (statsmodels, through
    comum.regressao) give the same coefficients, clustered errors, intervals and p-values."""
    d = pequena()
    a = E.ajuste(d, fes=[['uf_ano']]).set_index('termo')
    b = E.iv(d, instrumentos=E.ENDOGENAS, controles=E.CONTROLES_PACIENTE, fes=[['uf_ano']]).set_index('termo')
    for col in ['coef', 'ep', 'ic_inf', 'ic_sup', 'p']:
        assert np.allclose(a[col], b.loc[a.index, col], rtol=1e-6, atol=1e-12), col


# ------------------------------------------------------------------ the committed results
def test_committed_results_agree():
    """results/05_simulacao.csv (when present) shows, on each of its three maps, what the tests above check on one:
    recovery and the bias of risk adjustment (scenario `efeitos`), the size checks (`nulo`), every conditional F
    (Wald form, the rule's) at least 10 when choice follows distance (`efeitos`, `nulo`, `sem_gravidade`), and,
    when OSS is unrelated to distance (`oss_sem_relacao`, 50 draws per map), the OSS F below 10 in at least 95% of
    draws and the median of each of the three F below 10. Both forms of the F are columns."""
    if not os.path.exists(RESULTADOS):
        pytest.skip('results/05_simulacao.csv not present')
    r = pd.read_csv(RESULTADOS)
    assert sorted(r.semente_mapa.unique()) == sorted(E.MAPAS)
    assert {f'f_sw_score_{t}' for t in E.TIPOS} <= set(r.columns)
    for sm, g in r.groupby('semente_mapa'):
        checa_recuperacao(g[g.cenario == 'efeitos'])
        assert problemas_tamanho(g[g.cenario == 'nulo']) == [], sm
        forte = g[g.cenario.isin(['efeitos', 'nulo', 'sem_gravidade'])]
        assert (forte[[f'f_sw_{t}' for t in E.TIPOS]] >= 10).all().all(), sm
        fraco = g[g.cenario == 'oss_sem_relacao']
        assert (fraco.f_sw_oss < 10).mean() >= 0.95, sm
        assert (fraco[[f'f_sw_{t}' for t in E.TIPOS]].median() < 10).all(), sm


# ------------------------------------------------------------------ guards
def test_missing_values_are_counted():
    """Rows with a missing instrument leave the sample and are counted, never silently."""
    d = pequena()
    d.loc[d.index[:25], 'z_oss'] = np.nan
    r = E.iv(d)
    assert (r.n == len(d) - 25).all() and (r.sem_dado == 25).all()


def test_probability_out_of_range_raises():
    """The outcome model is a linear probability: parameters that push a probability outside [0, 1] stop the
    simulation instead of being clipped (clipping would change the true effects)."""
    with pytest.raises(ValueError):
        pequena(taxa_base=0.01)


# ------------------------------------------------------------------ memory-lean prepara and absorve (Article 3, Task 8)
# The versions of 72e44e4, verbatim except for their names: comum.prepara copied the frame (dropna, then
# sem_singletons) and absorbed a copy of the stacked matrix; comum.absorve worked on the whole matrix at once.
def _absorve_antes(M, codigos, tol=1e-9, maxit=50000, pesos=None):
    import scipy.sparse as sp
    M = np.array(M, dtype=float, copy=True)
    if M.ndim == 1:
        M = M[:, None]
    n = len(M)
    w = np.ones(n) if pesos is None else np.asarray(pesos, dtype=float)
    P = [sp.csr_matrix((w, (c, np.arange(n))), shape=(c.max() + 1, n)) for c in codigos]
    tam = [np.asarray(p.sum(axis=1)).ravel() for p in P]
    for it in range(maxit):
        mudanca = 0.0
        for c, p, k in zip(codigos, P, tam):
            media = (p @ M) / k[:, None]
            M -= media[c]
            mudanca = max(mudanca, np.abs(media).max())
        if mudanca < tol:
            return M
    raise RuntimeError('alternating projections did not converge')


def _independentes_antes(Xt, tol=1e-8):
    A = Xt.to_numpy()
    d = np.abs(np.diag(np.linalg.qr(A, mode='r')))
    return Xt.loc[:, d > tol * np.maximum(np.linalg.norm(A, axis=0), 1e-12)]


def _prepara_antes(df, y, x, instrumentos, controles, fes, cluster):
    controles = list(controles or [])
    d, fes, sem_dado = C.amostra(df, ([y] if y is not None else []) + list(x) + list(instrumentos) + controles
                                 + [cluster], fes)
    ok = C.sem_singletons(d, fes)
    Cm = C.controles_matriz(ok, controles)
    x, instrumentos = list(x), list(instrumentos)
    blocos = [ok[[y]] if y is not None else ok[[]], ok[x], Cm, ok[instrumentos]]
    nomes = [c for b in blocos for c in b.columns]
    M = _absorve_antes(np.column_stack([b.to_numpy(float) for b in blocos]), C.codigos(ok, fes))
    M = pd.DataFrame(M, columns=pd.Index(range(len(nomes))))
    fim = np.cumsum([b.shape[1] for b in blocos])
    cx, cw, cz = (list(range(fim[i] - blocos[i].shape[1], fim[i])) for i in (1, 2, 3))
    reg = _independentes_antes(M[cx + cw]).columns.tolist() if cx + cw else []
    perdidas = [nomes[c] for c in cx if c not in reg]
    if perdidas:
        raise ValueError(f'absorbed by the fixed effects or collinear with each other: {perdidas}')
    cw = [c for c in cw if c in reg]
    if cz:
        inst = _independentes_antes(M[cw + cz]).columns.tolist()
        perdidas = [nomes[c] for c in cz if c not in inst]
        if perdidas:
            raise ValueError(f'instruments absorbed or collinear with the controls or each other: {perdidas}')
    g = pd.factorize(ok[cluster])[0]
    return {'y': M[0].to_numpy() if y is not None else None, 'X': M[cx].to_numpy(), 'W': M[cw].to_numpy(),
            'Z': M[cz].to_numpy(), 'g': g, 'x': x, 'w': [nomes[c] for c in cw], 'z': instrumentos, 'n': len(ok),
            'G': int(g.max()) + 1, 'sem_dado': sem_dado, 'singletons': len(d) - len(ok)}


def painel_lacunas():
    """The test panel with what the sample rules handle: missing values in an instrument, a control and a fixed
    effect, a singleton state-year, a collinear control (dropped), and extra fixed-effect dimensions (age band,
    sex)."""
    d = pequena()
    d.loc[d.index[:7], 'z_oss'] = np.nan
    d.loc[d.index[7:12], 'urbanizacao'] = np.nan
    d.loc[d.index[12:15], 'uf_ano'] = None
    d.loc[d.index[15], 'uf_ano'] = 'unico'
    d['faixa'] = (d['idade'] // 10).astype(int).astype(str)
    d['urb2'] = 2 * d['urbanizacao']
    return d


@pytest.mark.parametrize('caso', ['iv', 'gaps', 'ajuste_fes', 'constante', 'paciente'])
def test_prepara_lean_equals_previous(caso):
    """comum.prepara (no frame copies, in-place absorption, views) gives the same sample, names, cluster codes and
    matrices as the previous version, and the same 2SLS and conditional F, to 1e-10, on the test panels."""
    d = painel_lacunas() if caso in ('gaps', 'paciente') else pequena()
    y = None if caso == 'paciente' else 'y'
    ctrl = E.CONTROLES_IV + (['urb2'] if caso == 'gaps' else [])
    fes = {'iv': E.FES_IV, 'gaps': E.FES_IV, 'ajuste_fes': E.FES_AJUSTE, 'constante': [],
           'paciente': [['uf_ano'], ['faixa'], ['sexo']]}[caso]
    if caso == 'paciente':        # sex as a fixed effect, as text: the previous version grouped categoricals with
        ctrl = [c for c in ctrl if c != 'sexo']      # pandas' `observed` default, which warns on pandas 2.x
        d = d.assign(sexo=d['sexo'].astype(str))
    instrumentos = [] if caso == 'ajuste_fes' else E.INSTRUMENTOS
    if caso == 'ajuste_fes':            # instruments fixed by municipality: absorbed, the same error in both versions
        erros = []
        for f in (C.prepara, _prepara_antes):
            with pytest.raises(ValueError) as e:
                f(d, y, E.ENDOGENAS, E.INSTRUMENTOS, ctrl, fes, E.CLUSTER)
            erros.append(str(e.value))
        assert erros[0] == erros[1] and 'instruments absorbed' in erros[0]
    args = (d, y, E.ENDOGENAS, instrumentos, ctrl, fes, E.CLUSTER)
    novo, antes = C.prepara(*args), _prepara_antes(*args)
    for k in ('x', 'w', 'z', 'n', 'G', 'sem_dado', 'singletons'):
        assert novo[k] == antes[k], k
    assert (novo['g'] == antes['g']).all()
    if caso == 'gaps':
        assert novo['sem_dado'] == 15 and novo['singletons'] >= 1 and 'urb2' not in novo['w']
    for k in ('y', 'X', 'W', 'Z'):
        if antes[k] is not None:
            assert novo[k].shape == antes[k].shape, k
        if antes[k] is not None and antes[k].size:
            np.testing.assert_allclose(novo[k], antes[k], rtol=1e-10, atol=1e-10 * np.abs(antes[k]).max(), err_msg=k)
    if not instrumentos:
        return
    if y is not None:
        a, b = E._iv(novo), E._iv(antes)
        np.testing.assert_allclose(a[['coef', 'ep', 'p']], b[['coef', 'ep', 'p']], rtol=1e-10)
    for forma in C.FORMAS:
        np.testing.assert_allclose(list(E._f_sw(novo, forma).values()), list(E._f_sw(antes, forma).values()),
                                   rtol=1e-10)


def test_absorve_column_by_column_equals_previous(monkeypatch):
    """comum.absorve (column by column, Fortran order, group sums by np.bincount) equals the previous whole-matrix
    version (sparse products), with and without weights (bitwise without; about 1e-15 with, where the sparse product
    may fuse the multiply and add), and path 1 (ajuste, through comum.regressao) gives the same table."""
    d = painel_lacunas().dropna(subset=['uf_ano', 'urbanizacao', 'z_oss'])
    M = d[['y', 'idade', 'urbanizacao', 'd_qualquer']].to_numpy(float)
    cods = C.codigos(d, [['munic_res'], ['uf_ano'], ['faixa']])
    pesos = np.random.default_rng(0).uniform(0.5, 2, len(d))
    for w in (None, pesos):
        novo, antes = C.absorve(M, cods, pesos=w), _absorve_antes(M, cods, pesos=w)
        np.testing.assert_allclose(novo, antes, rtol=1e-10, atol=1e-10 * np.abs(antes).max())
    assert (M == d[['y', 'idade', 'urbanizacao', 'd_qualquer']].to_numpy(float)).all()     # input untouched
    a = E.ajuste(d)
    monkeypatch.setattr(C, 'absorve', _absorve_antes)
    b = E.ajuste(d)
    np.testing.assert_allclose(a[['coef', 'ep', 'p']], b[['coef', 'ep', 'p']], rtol=1e-10)
