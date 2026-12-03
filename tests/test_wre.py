"""Restricted efficient wild cluster bootstrap (code/wre.py), checked against the registered estimator rerun on every
bootstrap sample, against linearmodels' LIML, and for size on the toy maps of code/05_estimadores.py and on a
synthetic panel. No real data and no outcome are read.

Re-estimation (`reestima`): the restricted LIML and the efficient first stage are computed on the rows (W partialled
out by least squares, not from cluster sums); each bootstrap sample y*, X* is built row by row from the draws of
`wre.rademacher`, written into a copy of the original frame, and the registered pipeline is rerun from scratch on it:
comum.prepara (fixed effects absorbed again from y*, X*; controls W) and comum.mqo2e. Its t* is the statistic the
PAP registers for each bootstrap sample.

The panel's fixed effects (state x year, age band) are not nested in the clusters, so the bootstrap residual is not
orthogonal to them: partialling the data once and skipping the re-projection (`atalho`, the first version of wre)
gives other t*, and test_matches_reestimation checks that the panel tells the two apart.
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
FES = [['uf_ano'], ['faixa']]


# ------------------------------------------------------------------ helpers
def painel(semente=1, n=2000, G=60, efeitos=(1.0, -0.5, 0.3)):
    """A synthetic panel of n rows in G clusters ('cl'): cluster 0 has one row; in cluster 1 no row has type 3
    (no variation of d3); the other clusters have two rows or more, of uneven sizes. Three instruments with
    cluster-level and row-level variation, three endogenous type dummies chosen by a multinomial logit on the
    instruments and on the structural error (endogeneity), controls w1, w2 and sexo (text, a dummy). Fixed effects
    not nested in the clusters: uf_ano (states of 15 clusters, two years drawn by row, so a cluster has rows in both
    years) and faixa (five age bands drawn by row). The effects of the types are not zero (unless set), so the
    restricted coefficients of the other types are not zero either."""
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
    ano = rng.integers(0, 2, n)
    faixa = rng.integers(0, 5, n)
    uf_ano = (cl // 15) * 10 + ano
    y = (D @ np.asarray(efeitos) + 0.5 * w[:, 0] - 0.2 * w[:, 1] + 0.1 * (sexo == 'M') + 0.2 * ano
         + 0.05 * (cl // 15) + 0.3 * faixa + e)
    d = pd.DataFrame({'y': y, 'cl': cl, 'uf_ano': uf_ano, 'faixa': faixa, 'sexo': sexo})
    for i in range(3):
        d[TIPOS[i]], d[INSTR[i]] = D[:, i], z[:, i]
    d['w1'], d['w2'] = w[:, 0], w[:, 1]
    return d


def preparado(d, tipos=TIPOS, instr=INSTR, com_codigos=True):
    return C.prepara(d, 'y', tipos, instr, CONTROLES, FES, 'cl', com_codigos=com_codigos)


def p_igual(t, ts):
    """Equal-tailed p-value, written out independently of wre."""
    return min(1.0, 2 * min(np.mean(ts <= t), np.mean(ts >= t)))


def fator(n, G, K):
    return G / (G - 1) * (n - 1) / (n - K)


def restrito_linhas(P, j):
    """Row-level restricted LIML and efficient first stage on the data of P with W partialled out by least squares:
    y, X, Z (net of W), beta~, u~, Z Pi~ and v~."""
    y, X, W, Z = P['y'], P['X'], P['W'], P['Z']
    sem = lambda A: A - W @ np.linalg.lstsq(W, A, rcond=None)[0]  # noqa: E731
    MZ = lambda A: A - Z @ np.linalg.lstsq(Z, A, rcond=None)[0]  # noqa: E731
    y, X, Z = sem(y), sem(X), sem(Z)
    p = X.shape[1]
    Xo = np.delete(X, j, axis=1)
    if p > 1:
        Y = np.column_stack([y, Xo])
        kappa = np.linalg.eigvals(np.linalg.solve(Y.T @ MZ(Y), Y.T @ Y)).real.min()
        beta = np.linalg.solve(Xo.T @ (Xo - kappa * MZ(Xo)), Xo.T @ (y - kappa * MZ(y)))
    else:
        beta = np.zeros(0)
    u = y - Xo @ beta
    Pi = np.linalg.lstsq(np.column_stack([Z, u]), X, rcond=None)[0][:Z.shape[1]]
    return y, X, Z, beta, u, Z @ Pi, X - Z @ Pi


def amostra_boot(P, j, peso, R):
    """Bootstrap sample with row weights peso: X* = Z Pi~ + v~ peso, y* = X*_-j beta~ + u~ peso."""
    _, _, _, beta, u, ZPi, v = R
    Xs = ZPi + v * peso[:, None]
    return np.delete(Xs, j, axis=1) @ beta + u * peso, Xs


def t_de(P, j):
    b, V, _ = C.mqo2e(P['y'], P['X'], P['W'], P['Z'], P['g'])
    return b[j] / np.sqrt(V[j, j])


def reestima(d, P, j, V, tipos=TIPOS, instr=INSTR):
    """t and the t* of the registered pipeline rerun from scratch on each bootstrap sample (columns of V, G x B):
    y* and the endogenous columns of a copy of d are replaced by the bootstrap sample, then comum.prepara (same
    specification) and comum.mqo2e with the controls."""
    assert P['n'] == len(d)                                # every row kept: the rows of P are the rows of d
    R = restrito_linhas(P, j)
    ts = np.empty(V.shape[1])
    for b in range(V.shape[1]):
        ys, Xs = amostra_boot(P, j, V[P['g'], b].astype(float), R)
        db = d.copy()
        db['y'] = ys
        for i, c in enumerate(tipos):
            db[c] = Xs[:, i]
        ts[b] = t_de(C.prepara(db, 'y', tipos, instr, CONTROLES, FES, 'cl'), j)
    return t_de(P, j), ts


def atalho(P, j, V):
    """The first version of wre, row by row: the bootstrap samples are passed to mqo2e on the data partialled once
    (no controls, no fixed effects absorbed again); t* rescaled to the factor with the controls (K = p + m)."""
    R = restrito_linhas(P, j)
    Z, n, p, m = R[2], P['n'], P['X'].shape[1], P['W'].shape[1]
    escala = np.sqrt(fator(n, P['G'], p) / fator(n, P['G'], p + m))
    ts = np.empty(V.shape[1])
    for b in range(V.shape[1]):
        ys, Xs = amostra_boot(P, j, V[P['g'], b].astype(float), R)
        bb, Vm, _ = C.mqo2e(ys, Xs, np.zeros((n, 0)), Z, P['g'])
        ts[b] = escala * bb[j] / np.sqrt(Vm[j, j])
    return ts


# ------------------------------------------------------------------ tests
def test_prepara_codes_option():
    """prepara returns the fixed-effect codes of the rows kept only when asked; the other outputs do not change."""
    d = painel()
    a, b = preparado(d, com_codigos=False), preparado(d)
    assert 'codigos' not in a and len(b['codigos']) == 2
    for k in ('y', 'X', 'W', 'Z', 'g'):
        np.testing.assert_array_equal(a[k], b[k])
    for c, f in zip(b['codigos'], FES):
        assert c.dtype == np.int32 and len(c) == b['n']
        np.testing.assert_array_equal(c, pd.factorize(d[f[0]])[0])
    k = C.prepara(d, 'y', TIPOS, INSTR, CONTROLES, [], 'cl', com_codigos=True)['codigos']
    assert len(k) == 1 and not k[0].any()                  # a constant only: one group


@pytest.mark.parametrize('j', [0, 2])
def test_matches_reestimation(j):
    """Cluster-sum bootstrap = the registered pipeline rerun on every bootstrap sample (2,000 rows, 60 clusters, one
    of them a single row, one with no variation of d3; three endogenous types, three instruments, two groupings of
    fixed effects not nested in the clusters, three controls; B = 199): t* to 1e-8, the same p-value to 1e-10, and t
    equal to mqo2e's t. The panel discriminates: skipping the re-projection moves t* by more than 1e-3."""
    d = painel()
    P = preparado(d)
    assert P['n'] == 2000 and P['G'] == 60 and P['W'].shape[1] == 3
    B, semente = 199, 7
    V = WRE.rademacher(P['G'], B, semente)
    assert V.shape == (P['G'], B) and set(np.unique(V)) == {-1, 1}
    t_r, ts_r = reestima(d, P, j, V)
    t, ts = WRE._estatisticas(P, j, B, semente)
    assert abs(t - t_r) < 1e-8
    assert np.abs(ts - ts_r).max() < 1e-8
    assert np.abs(atalho(P, j, V) - ts_r).max() > 1e-3
    r = WRE.wre(P, j, B=B, semente=semente)
    assert r['B'] == B and r['t'] == t
    assert abs(r['p'] - p_igual(t_r, ts_r)) < 1e-10
    assert 0 < r['p'] <= 1


def test_one_endogenous_matches_reestimation():
    """With one endogenous regressor the restricted model is y = u (no LIML): same agreement."""
    d = painel()
    P = preparado(d, tipos=['d1'], instr=['z1', 'z2'])
    V = WRE.rademacher(P['G'], 99, 3)
    t_r, ts_r = reestima(d, P, 0, V, tipos=['d1'], instr=['z1', 'z2'])
    t, ts = WRE._estatisticas(P, 0, 99, 3)
    assert abs(t - t_r) < 1e-8
    assert np.abs(ts - ts_r).max() < 1e-8
    assert abs(WRE.wre(P, 0, B=99, semente=3)['p'] - p_igual(t_r, ts_r)) < 1e-10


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
    """A cluster with one row does not raise, and the bootstrap still equals the re-estimation."""
    d = painel(semente=3, n=400, G=40)
    P = preparado(d)
    assert np.bincount(P['g']).min() == 1
    r = WRE.wre(P, 1, B=49, semente=5)
    assert np.isfinite(r['t']) and 0 < r['p'] <= 1
    t_r, ts_r = reestima(d, P, 1, WRE.rademacher(P['G'], 49, 5))
    assert abs(r['p'] - p_igual(t_r, ts_r)) < 1e-10


def test_deterministic():
    """Same seed, same t* and p; another seed, other draws; neither the draws nor t* depend on the block size."""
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


def test_defaults_and_errors(monkeypatch):
    """The registered defaults (B = 9,999, seed 20261203); j out of range, no outcome, B < 1 and missing fixed-effect
    codes are errors; a t* that is not finite stops the bootstrap instead of biasing p."""
    assert WRE.B_PADRAO == 9999 and WRE.SEMENTE == 20261203
    P = preparado(painel(n=300, G=30))
    assert WRE.wre(P, 0, B=19)['B'] == 19
    with pytest.raises(ValueError):
        WRE.wre(P, 3, B=19)
    with pytest.raises(ValueError):
        WRE.wre(P, 0, B=0)
    with pytest.raises(ValueError):
        WRE.wre({**P, 'y': None}, 0, B=19)
    with pytest.raises(ValueError, match='codigos'):
        WRE.wre({k: v for k, v in P.items() if k != 'codigos'}, 0, B=19)
    original = WRE._t
    chamadas = []

    def nan_na_terceira(*a):
        chamadas.append(1)
        return np.nan if len(chamadas) == 3 else original(*a)

    monkeypatch.setattr(WRE, '_t', nan_na_terceira)
    with pytest.raises(FloatingPointError):
        WRE.wre(P, 0, B=19)


def test_size_on_toy_maps():
    """Size on the toy map of seed E.MAPAS[0] (300 municipalities, 40,000 patients a replication, the default
    toy specification of 05_estimadores.iv), all effects zero and no hidden severity: 200 replications, B = 199;
    the WRE of each primary contrast (filantropico, lucrativo) rejects at 5% in 2-9% of replications. Full toy
    size."""
    geo = E.mapa(E.MAPAS[0])
    rng = np.random.default_rng(20261203)
    reps, rejeita = 200, np.zeros(2)
    for r in range(reps):
        d = E.pacientes(geo, rng, {}, 0.0)
        P = C.prepara(d, 'y', E.ENDOGENAS, E.INSTRUMENTOS, E.CONTROLES_IV, E.FES_IV, E.CLUSTER, com_codigos=True)
        for j in (0, 1):
            rejeita[j] += WRE.wre(P, j, B=199, semente=1000 + r)['p'] < 0.05
    taxa = rejeita / reps
    assert ((taxa >= 0.02) & (taxa <= 0.09)).all(), taxa


def test_size_other_types_with_effects():
    """Size when the types not tested have effects (5 and -5) and the tested one has none: on the synthetic panel,
    300 replications, B = 199, the WRE of d1 rejects at 5% in 2-9% of replications. This is where the bootstrap
    outcome must use the bootstrap X*_-j: with the data's X_-j the first version rejected 13.2% (notes,
    03/12/2026)."""
    reps, rejeita = 300, 0
    for r in range(reps):
        P = preparado(painel(semente=100 + r, efeitos=(0.0, 5.0, -5.0)))
        rejeita += WRE.wre(P, 0, B=199, semente=1000 + r)['p'] < 0.05
    assert 0.02 <= rejeita / reps <= 0.09, rejeita / reps
