"""Restricted efficient wild cluster bootstrap (code/wre.py), checked against a row-by-row bootstrap on the same
Rademacher draws, against linearmodels' LIML, and for size on the toy maps of code/05_estimadores.py. No real data
and no outcome are read.

Brute force (`forca_bruta`): W is partialled out by least squares, the restricted LIML and the efficient first stage
are computed on the rows (not from cluster sums), and each bootstrap sample y*, X* is built row by row from the
draws of `wre.rademacher` and passed to comum.mqo2e with no controls. mqo2e then counts K = p regressors in its
small-sample factor, wre counts K = p + m (the registered t, with the controls); the factor is common to t and
every t*, so the p-values are the same and the t* agree once rescaled.
"""
import importlib

import numpy as np
import pandas as pd
import pytest

C = importlib.import_module('comum')
E = importlib.import_module('05_estimadores')
WRE = importlib.import_module('wre')

TIPOS = ['d1', 'd2', 'd3']
INSTR = ['z1', 'z2', 'z3']
CONTROLES = ['w1', 'w2', 'sexo']


# ------------------------------------------------------------------ helpers
def painel(semente=1, n=2000, G=60, efeitos=(1.0, -0.5, 0.3)):
    """A synthetic panel of n rows in G clusters ('cl'): cluster 0 has one row; in cluster 1 no row has type 3
    (no variation of d3); the other clusters have two rows or more, of uneven sizes. Three instruments with
    cluster-level and row-level variation, three endogenous type dummies chosen by a multinomial logit on the
    instruments and on the structural error (endogeneity), controls w1, w2 and sexo (text, a dummy), and four
    fixed-effect groups ('fe'). The effects of the types are not zero, so the restricted coefficients of the other
    types are not zero either."""
    rng = np.random.default_rng(semente)
    cl = np.concatenate([[0], np.repeat(np.arange(1, G), 2),
                         rng.choice(np.arange(1, G), n - 1 - 2 * (G - 1), p=rng.dirichlet(np.ones(G - 1)))])
    zc = rng.normal(size=(G, 3))
    z = zc[cl] + 0.3 * rng.normal(size=(n, 3))
    e = rng.normal(size=n) + 0.5 * rng.normal(size=G)[cl]
    U = np.column_stack([0.8 * e, 1.2 * z]) + rng.gumbel(size=(n, 4))
    tipo = U.argmax(axis=1)
    tipo[(cl == 1) & (tipo == 3)] = 0
    D = np.column_stack([(tipo == t).astype(float) for t in (1, 2, 3)])
    w = np.column_stack([rng.normal(size=n), rng.uniform(size=n)])
    sexo = rng.choice(['F', 'M'], n)
    fe = rng.integers(0, 4, n)
    y = D @ np.asarray(efeitos) + 0.5 * w[:, 0] - 0.2 * w[:, 1] + 0.1 * (sexo == 'M') + 0.2 * fe + e
    d = pd.DataFrame({'y': y, 'cl': cl, 'fe': fe, 'sexo': sexo})
    for i in range(3):
        d[TIPOS[i]], d[INSTR[i]] = D[:, i], z[:, i]
    d['w1'], d['w2'] = w[:, 0], w[:, 1]
    return d


def preparado(d, tipos=TIPOS, instr=INSTR):
    return C.prepara(d, 'y', tipos, instr, CONTROLES, [['fe']], 'cl')


def p_igual(t, ts):
    """Equal-tailed p-value, written out independently of wre."""
    return min(1.0, 2 * min(np.mean(ts <= t), np.mean(ts >= t)))


def fator(n, G, K):
    return G / (G - 1) * (n - 1) / (n - K)


def forca_bruta(P, j, V):
    """Row-level WRE on the draws V (G x B): returns t and the B bootstrap t*, both from comum.mqo2e with no
    controls (on data with W partialled out), hence with mqo2e's factor for K = p."""
    y, X, W, Z, g = P['y'], P['X'], P['W'], P['Z'], P['g']
    sem = lambda A: A - W @ np.linalg.lstsq(W, A, rcond=None)[0]  # noqa: E731
    MZ = lambda A: A - Z @ np.linalg.lstsq(Z, A, rcond=None)[0]  # noqa: E731
    y, X, Z = sem(y), sem(X), sem(Z)
    n, p = X.shape
    Xo = np.delete(X, j, axis=1)
    if p > 1:
        Y = np.column_stack([y, Xo])
        kappa = np.linalg.eigvals(np.linalg.solve(Y.T @ MZ(Y), Y.T @ Y)).real.min()
        beta = np.linalg.solve(Xo.T @ (Xo - kappa * MZ(Xo)), Xo.T @ (y - kappa * MZ(y)))
    else:
        beta = np.zeros(0)
    u = y - Xo @ beta
    Pi = np.linalg.lstsq(np.column_stack([Z, u]), X, rcond=None)[0][:Z.shape[1]]
    v = X - Z @ Pi
    vazio = np.zeros((n, 0))

    def t_de(yy, XX):
        b, Vm, _ = C.mqo2e(yy, XX, vazio, Z, g)
        return b[j] / np.sqrt(Vm[j, j])

    ts = np.empty(V.shape[1])
    for b in range(V.shape[1]):
        peso = V[g, b].astype(float)
        Xs = Z @ Pi + v * peso[:, None]
        ys = np.delete(Xs, j, axis=1) @ beta + u * peso
        ts[b] = t_de(ys, Xs)
    return t_de(y, X), ts


def t_mqo2e(P, j):
    b, V, _ = C.mqo2e(P['y'], P['X'], P['W'], P['Z'], P['g'])
    return b[j] / np.sqrt(V[j, j])


# ------------------------------------------------------------------ tests
@pytest.mark.parametrize('j', [0, 2])
def test_matches_brute_force(j):
    """Cluster-sum bootstrap = row-by-row bootstrap on the same draws (2,000 rows, 60 clusters, one of them a single
    row, one with no variation of d3; three endogenous types, three instruments, B = 199): the same p-value to
    1e-10, the same t* once mqo2e's factor is rescaled, and t equal to mqo2e's t with the controls."""
    P = preparado(painel())
    assert P['n'] == 2000 and P['G'] == 60 and P['W'].shape[1] == 3
    B, semente = 199, 7
    V = WRE.rademacher(P['G'], B, semente)
    assert V.shape == (P['G'], B) and set(np.unique(V)) == {-1, 1}
    t_bf, ts_bf = forca_bruta(P, j, V)
    t, ts = WRE._estatisticas(P, j, B, semente)
    n, G, p, m = P['n'], P['G'], 3, P['W'].shape[1]
    escala = np.sqrt(fator(n, G, p) / fator(n, G, p + m))
    assert abs(t - t_mqo2e(P, j)) < 1e-8
    assert abs(t - escala * t_bf) < 1e-8
    assert np.abs(ts - escala * ts_bf).max() < 1e-8
    r = WRE.wre(P, j, B=B, semente=semente)
    assert r['B'] == B and r['t'] == t
    assert abs(r['p'] - p_igual(t_bf, ts_bf)) < 1e-10
    assert 0 < r['p'] <= 1


def test_one_endogenous_matches_brute_force():
    """With one endogenous regressor the restricted model is y = u (no LIML): same agreement."""
    P = preparado(painel(), tipos=['d1'], instr=['z1', 'z2'])
    V = WRE.rademacher(P['G'], 99, 3)
    t_bf, ts_bf = forca_bruta(P, 0, V)
    t, ts = WRE._estatisticas(P, 0, 99, 3)
    escala = np.sqrt(fator(P['n'], P['G'], 1) / fator(P['n'], P['G'], 1 + 3))
    assert abs(t - t_mqo2e(P, 0)) < 1e-8
    assert np.abs(ts - escala * ts_bf).max() < 1e-8
    assert abs(WRE.wre(P, 0, B=99, semente=3)['p'] - p_igual(t_bf, ts_bf)) < 1e-10


def test_restricted_liml_matches_linearmodels():
    """Restricted fit under beta_j = 0: kappa and coefficients equal linearmodels' IVLIML of y on X_-j with
    instruments Z, on data with W partialled out; the efficient first stage is the Z block of X on [Z, u~]."""
    from linearmodels.iv import IVLIML
    P = preparado(painel())
    W = P['W']
    sem = lambda A: A - W @ np.linalg.lstsq(W, A, rcond=None)[0]  # noqa: E731
    y, X, Z = sem(P['y']), sem(P['X']), sem(P['Z'])
    j = 1
    Xo = np.delete(X, j, axis=1)
    r = IVLIML(y, None, Xo, Z).fit(cov_type='unadjusted')
    R = WRE._restrito(P, j)
    assert abs(R['kappa'] - r.kappa) < 1e-10
    np.testing.assert_allclose(R['beta'], r.params.to_numpy(), rtol=0, atol=1e-10)
    u = y - Xo @ r.params.to_numpy()
    Pi = np.linalg.lstsq(np.column_stack([Z, u]), X, rcond=None)[0][:3]
    np.testing.assert_allclose(Z @ R['Pi'], Z @ Pi, rtol=0, atol=1e-10)
    assert R['beta'].shape == (2,)
    R1 = WRE._restrito(preparado(painel(), tipos=['d1'], instr=['z1', 'z2']), 0)
    assert R1['beta'].shape == (0,)


def test_single_admission_cluster():
    """A cluster with one row does not raise, and the bootstrap still equals the brute force."""
    P = preparado(painel(semente=3, n=400, G=40))
    assert np.bincount(P['g']).min() == 1
    r = WRE.wre(P, 1, B=49, semente=5)
    assert np.isfinite(r['t']) and 0 < r['p'] <= 1
    t_bf, ts_bf = forca_bruta(P, 1, WRE.rademacher(P['G'], 49, 5))
    assert abs(r['p'] - p_igual(t_bf, ts_bf)) < 1e-10


def test_deterministic():
    """Same seed, same t* and p; another seed, other draws; the draws do not depend on the block size."""
    P = preparado(painel())
    a = WRE.wre(P, 0, B=199, semente=20261203)
    b = WRE.wre(P, 0, B=199, semente=20261203)
    assert a == b
    _, t1 = WRE._estatisticas(P, 0, 199, 1)
    _, t2 = WRE._estatisticas(P, 0, 199, 2)
    assert not np.array_equal(t1, t2)
    _, t3 = WRE._estatisticas(P, 0, 199, 1, bloco=7)
    np.testing.assert_array_equal(t1, t3)
    V = WRE.rademacher(P['G'], 199, 1)
    for bloco in (1, 7, 64, 1000):
        np.testing.assert_array_equal(WRE.rademacher(P['G'], 199, 1, bloco=bloco), V)
    assert abs(V.mean()) < 0.05


def test_defaults_and_errors():
    """The registered defaults (B = 9,999, seed 20261203); j out of range, no outcome or B < 1 are errors."""
    assert WRE.B_PADRAO == 9999 and WRE.SEMENTE == 20261203
    P = preparado(painel(n=300, G=30))
    assert WRE.wre(P, 0, B=19)['B'] == 19
    with pytest.raises(ValueError):
        WRE.wre(P, 3, B=19)
    with pytest.raises(ValueError):
        WRE.wre(P, 0, B=0)
    with pytest.raises(ValueError):
        WRE.wre({**P, 'y': None}, 0, B=19)


def test_size_on_toy_maps():
    """Size on the toy map of seed E.MAPAS[0] (300 municipalities, 40,000 patients a replication, the default
    toy specification of 05_estimadores.iv), all effects zero and no hidden severity: 200 replications, B = 199;
    the WRE of each primary contrast (filantropico, lucrativo) rejects at 5% in 2-9% of replications. Full toy
    size (about 15 seconds)."""
    geo = E.mapa(E.MAPAS[0])
    rng = np.random.default_rng(20261203)
    reps, rejeita = 200, np.zeros(2)
    for r in range(reps):
        d = E.pacientes(geo, rng, {}, 0.0)
        P = C.prepara(d, 'y', E.ENDOGENAS, E.INSTRUMENTOS, E.CONTROLES_IV, E.FES_IV, E.CLUSTER)
        for j in (0, 1):
            rejeita[j] += WRE.wre(P, j, B=199, semente=1000 + r)['p'] < 0.05
    taxa = rejeita / reps
    assert ((taxa >= 0.02) & (taxa <= 0.09)).all(), taxa
