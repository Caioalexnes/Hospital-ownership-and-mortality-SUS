"""Restricted efficient wild cluster bootstrap (WRE) of the two-stage least squares t statistic, with several
endogenous regressors: the check of PAP Section 8 ("Wild bootstrap check") on the two primary contrasts.

Sources: R. Davidson and J. G. MacKinnon, "Wild bootstrap tests for IV regression", Journal of Business and Economic
Statistics 28(1), 2010, 128-144, doi:10.1198/jbes.2009.07221 (the WRE: the structural equation fit by LIML under the
null, the efficient first stage, the same wild weight on the structural and first-stage residuals); D. Roodman,
M. O. Nielsen, J. G. MacKinnon and M. D. Webb, "Fast and wild: bootstrap inference in Stata using boottest", Stata
Journal 19(1), 2019, 4-60, doi:10.1177/1536867X19830877 (the WRE with several endogenous regressors, the bootstrap
computed from cluster-level cross-products instead of rows, and the equal-tailed p-value, which they recommend for
IV because bias toward OLS makes the distribution of t asymmetric).

Registered values (PAP Section 8): B = 9,999 bootstrap samples; Rademacher weights (+1 or -1 with probability 1/2)
drawn by residence municipality, the clusters g of comum.prepara; the null beta_j = 0 imposed; the 2SLS t of column
j with the clustered variance of comum.mqo2e (the same small-sample factor); the equal-tailed p-value.

Input: the dict of comum.prepara, with y, X (n x p endogenous), W (n x m controls, not partialled out), Z (n x k
instruments) and g (cluster codes 0..G-1), all net of the absorbed fixed effects. Notation below: Y = [y X], the
n x (1 + p) matrix of the outcome and the endogenous regressors; for a cluster, A_g = Z_g'Z_g and D_g = Z_g'Y_g
(rows of the cluster); A = sum_g A_g = Z'Z, D = sum_g D_g = Z'Y, S = Y'Y; X_-j is X without column j.

 0. Controls. W is partialled out of y, X and Z (least squares residuals; Frisch-Waugh-Lovell). The 2SLS
    coefficients of X, the residuals and the X block of mqo2e's clustered variance are the same with W in the
    regression and in the instruments as on the partialled data without W (the fitted X net of W is the projection
    of X net of W on Z net of W, and the 2SLS residual is orthogonal to W), so t below is mqo2e's t. The
    small-sample factor is mqo2e's with the controls counted: c = G/(G-1) (N-1)/(N-K), K = p + m, for t and for
    every t*. The columns of Z are then scaled to unit length (nothing below depends on the scale of Z). The
    row-level work is done once: the partialling, S, and A_g and D_g for every cluster (np.bincount by g).
 1. Restricted fit under beta_j = 0: LIML of y on X_-j with instruments Z. With Y_r = [y X_-j],
    kappa = the smallest eigenvalue of (Y_r'M_Z Y_r)^-1 (Y_r'Y_r), where Y_r'M_Z Y_r = Y_r'Y_r - Y_r'Z A^-1 Z'Y_r;
    beta~ = [X_-j'(I - kappa M_Z) X_-j]^-1 X_-j'(I - kappa M_Z) y (the k-class formula, from S and D);
    u~ = y - X_-j beta~ = Y a~, with a~ = (1, -beta~ in the places of X_-j, 0 in the place of x_j).
    With p = 1, X_-j is empty: the restricted model is y = u, beta~ is empty and u~ = y.
 2. Efficient first stage: Pi~ (k x p) = the coefficients of Z in the least squares regression of X on [Z u~]
    (normal equations from A, D a~ = Z'u~, a~'S a~ = u~'u~ and (S a~)_X = X'u~); v~ = X - Z Pi~.
 3. Bootstrap samples. For b = 1..B, a weight v_g per cluster, and
        X* = Z Pi~ + v~ v_g,     y* = X*_-j beta~ + u~ v_g,
    so the restricted structural equation holds in every sample with error u~ v_g and beta_j = 0, and both
    residuals get the same weight. In matrix form Y* = Z Gamma + E v_g, with Gamma = [Pi~_-j beta~, Pi~]
    (k x (1 + p)) and E = Y - Z Gamma = [u~ + v~_-j beta~, v~]; v_g = 1 for every g gives back the data.
    The structural equation of the bootstrap sample uses the bootstrap X*_-j (a recursive DGP: X* is drawn first),
    as in Roodman et al.'s implementation (WildBootTests.jl, src/estimators.jl, MakeResidualsIV!: the DGP's
    fitted outcome is built from the fitted endogenous regressors, and its outcome residual is u~ + v~_-j beta~).
    With the data's X_-j in y* instead, the error of the bootstrap structural equation would be
    u~ v_g + v~_-j beta~ (1 - v_g), which does not satisfy the null in the bootstrap world when beta~ is not zero.
 4. t* from cluster sums. Z_g'Y*_g = H_g + v_g C_g, with H_g = A_g Gamma and C_g = D_g - H_g (k x (1 + p)),
    stored per cluster. For each b:
        Z'Y* = A Gamma + sum_g v_g C_g, with columns z_y = Z'y* and Z'X*;
        Pi^ = A^-1 Z'X*, Q = (Z'X*)'A^-1 Z'X* (= X^*'X*, X^* the fitted X*), b* = Q^-1 Pi^'z_y;
        a = (1, -b*), so that Z_g'u*_g = (H_g + v_g C_g) a for the 2SLS residual u* = y* - X* b*;
        the cluster scores of mqo2e are X^*_g'u*_g = Pi^'Z_g'u*_g, so with w = Pi^ Q^-1 e_j (k-vector)
        se(b*_j)^2 = c sum_g (w'H_g a + v_g w'C_g a)^2,   t*_b = b*_j / se(b*_j).
    Each replication costs O(G k (1 + p)) (three products of a G x k(1 + p) matrix by a vector) plus a k x p
    product and a p x p inverse, not O(N). t is the same formula at v_g = 1 for every g.
 5. p = 2 min(#{t* <= t}, #{t* >= t}) / B, capped at 1.

Weights: one numpy Generator, default_rng(semente), per call. The weights of replication b are the b-th row of
draws u (B x G uniform, rng.random): v = +1 if u < 1/2, else -1. They are drawn by blocks of replications (memory:
the full matrix, G = 5,566 by B = 9,999, would be 56 MB as int8 and 445 MB as uniforms), and each uniform takes one
64-bit output of the generator, so the weights do not depend on the block size; each t* is computed from its own
weights with the same array shapes, so neither do t* nor p (rademacher returns the G x B matrix; tests/test_wre.py
checks both).
"""
import os
import sys

import numpy as np
from scipy import linalg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comum as C  # noqa: E402

B_PADRAO = 9999                  # PAP Section 8
SEMENTE = 20261203
BLOCO = 500                      # replications per block of draws (memory: BLOCO x G uniforms, then int8)


# ------------------------------------------------------------------ weights
def _sorteios(G, B, semente, bloco):
    """Blocks of Rademacher weights, (replications of the block) x G, int8; row i is the weights of one
    replication. See the module docstring."""
    rng = np.random.default_rng(semente)
    for ini in range(0, B, bloco):
        yield np.where(rng.random((min(bloco, B - ini), G)) < 0.5, 1, -1).astype(np.int8)


def rademacher(G, B, semente=SEMENTE, bloco=BLOCO):
    """The G x B matrix of weights of a call with this seed (column b: replication b), the same for any block size."""
    return np.concatenate(list(_sorteios(G, B, semente, bloco)), axis=0).T


# ------------------------------------------------------------------ steps 0-2
def _cruzados(P):
    """Step 0: W partialled out of y, X and Z, Z scaled to unit-length columns; S = Y'Y, A_g and D_g per cluster."""
    y = P['y']
    if y is None:
        raise ValueError('the bootstrap needs an outcome (prepara was called with y=None)')
    n = len(y)
    X, W, Z = (C._colunas(P[c], n) for c in ('X', 'W', 'Z'))
    g = np.asarray(P['g'])
    p, m, k = X.shape[1], W.shape[1], Z.shape[1]
    if k < p:
        raise ValueError(f'{k} instruments for {p} endogenous regressors')
    M = np.empty((n, 1 + p + k), order='F')             # [y X Z], partialled in place
    M[:, 0], M[:, 1:1 + p], M[:, 1 + p:] = y, X, Z
    M = C._sem(M, W)
    Y, Z = M[:, :1 + p], M[:, 1 + p:]
    esc = np.linalg.norm(Z, axis=0)
    Z /= np.where(esc > 0, esc, 1.0)
    G = int(g.max()) + 1
    K = p + m
    if G < 2 or n <= K:
        raise ValueError(f'{G} clusters and {n} observations for {K} regressors')
    Ag = np.empty((G, k, k))
    Dg = np.empty((G, k, 1 + p))
    for a in range(k):
        for b in range(a, k):
            Ag[:, a, b] = Ag[:, b, a] = np.bincount(g, weights=Z[:, a] * Z[:, b], minlength=G)
        for b in range(1 + p):
            Dg[:, a, b] = np.bincount(g, weights=Z[:, a] * Y[:, b], minlength=G)
    return {'S': Y.T @ Y, 'Ag': Ag, 'Dg': Dg, 'A': Ag.sum(axis=0), 'D': Dg.sum(axis=0), 'esc': esc,
            'n': n, 'G': G, 'p': p, 'k': k, 'c': G / (G - 1) * (n - 1) / (n - K)}


def _liml(S, D, A, j):
    """Step 1: kappa, beta~ (coefficients of X_-j, in order) and a~ (u~ = Y a~) of the restricted LIML fit."""
    p = S.shape[0] - 1
    outros = [1 + i for i in range(p) if i != j]           # columns of X_-j in Y
    a = np.zeros(1 + p)
    a[0] = 1.0
    if not outros:
        return None, np.zeros(0), a
    r = [0] + outros
    Srr, Dr = S[np.ix_(r, r)], D[:, r]
    PZ = Dr.T @ np.linalg.solve(A, Dr)                     # Y_r'P_Z Y_r
    kappa = float(linalg.eigh(Srr, Srr - PZ, eigvals_only=True)[0])
    H = (1 - kappa) * Srr + kappa * PZ                     # Y_r'(I - kappa M_Z) Y_r
    beta = np.linalg.solve(H[1:, 1:], H[1:, 0])
    a[outros] = -beta
    return kappa, beta, a


def _primeiro_estagio(S, D, A, a):
    """Step 2: Pi~, the coefficients of Z in the regression of X on [Z u~] (u~ = Y a)."""
    k = A.shape[0]
    Zu, Sa = D @ a, S @ a
    N = np.block([[A, Zu[:, None]], [Zu[None, :], np.array([[a @ Sa]])]])
    return np.linalg.solve(N, np.vstack([D[:, 1:], Sa[None, 1:]]))[:k]


def _restrito(P, j):
    """The restricted fit and efficient first stage of steps 1-2: kappa (None with one endogenous regressor), beta~
    and Pi~ in the units of Z net of W (tests)."""
    _checa(P, j)
    Q = _cruzados(P)
    kappa, beta, a = _liml(Q['S'], Q['D'], Q['A'], j)
    Pi = _primeiro_estagio(Q['S'], Q['D'], Q['A'], a)
    return {'kappa': kappa, 'beta': beta, 'Pi': Pi / np.where(Q['esc'] > 0, Q['esc'], 1.0)[:, None]}


def _checa(P, j, B=1):
    """j an endogenous column of P and B a positive integer (checked before the row-level work)."""
    p = 1 if np.ndim(P['X']) == 1 else np.shape(P['X'])[1]
    if not (isinstance(j, (int, np.integer)) and 0 <= j < p):
        raise ValueError(f'j must be an endogenous column, 0 to {p - 1}; got {j!r}')
    if not (isinstance(B, (int, np.integer)) and B >= 1):
        raise ValueError(f'B must be a positive integer; got {B!r}')


# ------------------------------------------------------------------ steps 3-5
def _t(v, Hf, Cf, AG, Ai, j, c, k, p):
    """Step 4 for one replication with cluster weights v (G): its t*. Hf and Cf are H_g and C_g flattened
    (G x k(1 + p)), AG = A Gamma flattened, Ai = A^-1. One replication at a time, with the same array shapes in
    every replication, so that a t* does not depend on the block of draws it came in (a product of a G x k(1 + p)
    matrix by a block of weights rounds differently with the width of the block)."""
    ZY = (AG + Cf.T @ v).reshape(k, 1 + p)                 # Z'Y*
    zy, ZX = ZY[:, 0], ZY[:, 1:]
    Pih = Ai @ ZX                                          # A^-1 Z'X*
    Qi = np.linalg.inv(ZX.T @ Pih)
    b = Qi @ (Pih.T @ zy)
    a = np.concatenate([[1.0], -b])
    m = np.outer(Pih @ Qi[:, j], a).reshape(-1)            # w a', flattened
    r = Hf @ m + v * (Cf @ m)                              # w'Z_g'u*_g for every cluster
    return b[j] / np.sqrt(c * (r @ r))


def _estatisticas(P, j, B, semente=SEMENTE, bloco=BLOCO):
    """t and the B bootstrap t* (steps 0-4)."""
    _checa(P, j, B)
    Q = _cruzados(P)
    p, k, G = Q['p'], Q['k'], Q['G']
    S, D, A = Q['S'], Q['D'], Q['A']
    _, beta, a = _liml(S, D, A, j)
    Pi = _primeiro_estagio(S, D, A, a)
    Gamma = np.column_stack([np.delete(Pi, j, axis=1) @ beta, Pi])
    H = Q['Ag'] @ Gamma
    Hf, Cf = H.reshape(G, -1), (Q['Dg'] - H).reshape(G, -1)
    AG, Ai = (A @ Gamma).reshape(-1), np.linalg.inv(A)
    t = float(_t(np.ones(G), Hf, Cf, AG, Ai, j, Q['c'], k, p))
    ts = np.empty(B)
    b = 0
    for V in _sorteios(G, B, semente, bloco):
        for v in V.astype(float):
            ts[b] = _t(v, Hf, Cf, AG, Ai, j, Q['c'], k, p)
            b += 1
    return t, ts


def wre(P, j, B=B_PADRAO, semente=SEMENTE, bloco=BLOCO):
    """WRE of the 2SLS t of endogenous column j of the comum.prepara dict P (null beta_j = 0). Returns a dict: t (the
    clustered 2SLS t of column j, as comum.mqo2e with the controls), p (equal-tailed bootstrap p-value) and B.
    `bloco` (replications per block of draws) changes memory use, not the result."""
    t, ts = _estatisticas(P, j, B, semente, bloco)
    p = min(1.0, 2 * min(int((ts <= t).sum()), int((ts >= t).sum())) / B)
    return {'t': t, 'p': p, 'B': B}
