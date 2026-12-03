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

Input: the dict of comum.prepara called with com_codigos=True: y, X (n x p endogenous), W (n x m controls, not
partialled out), Z (n x k instruments) and g (cluster codes 0..G-1), all net of the absorbed fixed effects, and
`codigos`, the fixed-effect codes of the rows (one array per grouping). Notation below: Y = [y X], the n x (1 + p)
matrix of the outcome and the endogenous regressors; for a cluster, A_g = Z_g'Z_g and D_g = Z_g'Y_g (rows of the
cluster); A = sum_g A_g = Z'Z, D = sum_g D_g = Z'Y, S = Y'Y; X_-j is X without column j. F = [Dum W] is the n x q
matrix of the dummies of every level of every fixed-effect grouping (Dum; collinear: each grouping's dummies sum to
one) and the controls; M_F projects off its span.

 0. Controls. W is partialled out of y, X and Z (least squares residuals; Frisch-Waugh-Lovell). The 2SLS
    coefficients of X, the residuals and the X block of mqo2e's clustered variance are the same with W in the
    regression and in the instruments as on the partialled data without W (the fitted X net of W is the projection
    of X net of W on Z net of W, and the 2SLS residual is orthogonal to W), so t below is mqo2e's t. The
    small-sample factor is mqo2e's with the controls counted: c = G/(G-1) (N-1)/(N-K), K = p + m, for t and for
    every t*. The columns of Z are then scaled to unit length (nothing below depends on the scale of Z). The
    row-level work is done once: the partialling, S, A_g and D_g for every cluster (np.bincount by g), F'F (counts
    of the levels and of pairs of levels, sums of W by level, W'W) and F_g'Y_g, F_g'Z_g for every cluster
    (np.bincount by cluster and level, and by g for the columns of W).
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
 4. t* from cluster sums. The registered statistic of a bootstrap sample is mqo2e's t after prepara has absorbed
    the fixed effects from y*, X* again, with W among the regressors and the instruments. Its coefficients are
    those of 2SLS on the partialled data, because Z (net of the fixed effects and W) is orthogonal to F; its
    residual is M_F u*, where u* = y* - X* b*, not u* itself. u~ v_g and v~ v_g are not orthogonal to fixed effects
    that are not nested in the clusters (state x year, age band, sex, diagnosis and Charlson category are not nested
    in residence municipalities), nor to W, so partialling the data once is exact for t but not for t*. With
    Z_g'Y*_g = H_g + v_g C_g and F_g'Y*_g = F_g'Z_g Gamma + v_g R_g, where H_g = A_g Gamma, C_g = D_g - H_g
    (k x (1 + p)) and R_g = F_g'Y_g - F_g'Z_g Gamma (q x (1 + p)), stored per cluster, for each b:
        Z'Y* = A Gamma + sum_g v_g C_g, with columns z_y = Z'y* and Z'X*;
        Pi^ = A^-1 Z'X*, Q = (Z'X*)'A^-1 Z'X* (= X^*'X*, X^* the fitted X*), b* = Q^-1 Pi^'z_y;
        a = (1, -b*), so that u* = Y* a, Z_g'u*_g = (H_g + v_g C_g) a and F'u* = phi with
        phi = (F'Z Gamma + sum_g v_g R_g) a (F'Z is zero up to the tolerance of the absorption; kept);
        Z_g'(M_F u*)_g = Z_g'u*_g - Z_g'F_g (F'F)^+ phi, with (F'F)^+ a generalized inverse (the projection
        F (F'F)^+ F' onto the span of F does not depend on which one);
        the cluster scores of mqo2e are X^*_g'(M_F u*)_g = Pi^'Z_g'(M_F u*)_g, so with w = Pi^ Q^-1 e_j (k-vector)
        and L_g = Z_g'F_g (F'F)^+ (k x q, stored per cluster)
        se(b*_j)^2 = c sum_g (w'H_g a + v_g w'C_g a - w'L_g phi)^2,   t*_b = b*_j / se(b*_j).
    Each replication costs O(G (k + q) (1 + p) + G k q) (products of the stored G x k(1 + p), G x q(1 + p) and
    G x kq matrices by a vector) plus small solves, not O(N). t is the same formula at v_g = 1 for every g (there
    the correction is zero up to the tolerance of the absorption: Y is net of F). The generalized inverse is taken
    on F'F with its columns scaled to unit length (scipy.linalg.pinvh, eigenvalues below 1e-10 of the largest
    treated as zero: on the test panel, the toy map and a panel shaped like the real one, with five groupings, the
    dummies' collinearity gave eigenvalues below 2e-15 of the largest and the other eigenvalues were above 0.19).
 5. p = 2 min(#{t* <= t}, #{t* >= t}) / B, capped at 1.

Weights: one numpy Generator, default_rng(semente), per call. The weights of replication b are the b-th row of
draws u (B x G uniform, rng.random): v = +1 if u < 1/2, else -1. They are drawn by blocks of replications (memory:
the full matrix, G = 5,566 by B = 9,999, would be 56 MB as int8 and 445 MB as uniforms), and each uniform takes one
64-bit output of the generator, so the weights do not depend on the block size; each t* is computed from its own
weights with the same array shapes, so neither do t* nor p (rademacher returns the G x B matrix; tests/test_wre.py
checks both; checked on OpenBLAS: a BLAS whose matrix-vector product depends on memory alignment could make a t*
differ by an ulp across block sizes).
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
TOL_PINV = 1e-10                 # eigenvalues of the scaled F'F treated as zero, relative to the largest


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
def _codigos(P, n):
    """The fixed-effect codes of P, checked. prepara absorbs at least a constant, so a P without them is an error; an
    empty list means data with no fixed effect absorbed."""
    if 'codigos' not in P:
        raise ValueError("P has no 'codigos' (fixed-effect codes): call comum.prepara with com_codigos=True; the "
                         'bootstrap residuals must be projected off the fixed effects')
    cods = [np.asarray(c) for c in P['codigos']]
    for c in cods:
        if c.shape != (n,) or not np.issubdtype(c.dtype, np.integer) or (n and c.min() < 0):
            raise ValueError('each array of codigos must hold n non-negative integer codes')
    return cods


def _fixos(cods, W, M, g, G):
    """F'F (q x q) and F_g'M_g for every cluster (G x q x columns of M), F = [dummies of every grouping, W]."""
    L = [int(c.max()) + 1 if len(c) else 0 for c in cods]
    ini = np.cumsum([0] + L)
    o, m, ncol = int(ini[-1]), W.shape[1], M.shape[1]
    FF = np.zeros((o + m, o + m))
    FM = np.empty((G, o + m, ncol))
    for d, (c, Ld) in enumerate(zip(cods, L)):
        c = c.astype(np.int64)
        idx = g * Ld + c                                   # (cluster, level)
        for col in range(ncol):
            FM[:, ini[d]:ini[d + 1], col] = np.bincount(idx, weights=M[:, col], minlength=G * Ld).reshape(G, Ld)
        del idx
        FF[ini[d]:ini[d + 1], ini[d]:ini[d + 1]] = np.diag(np.bincount(c, minlength=Ld).astype(float))
        for e in range(d):                                 # pairs of levels of two groupings
            par = np.bincount(cods[e].astype(np.int64) * Ld + c, minlength=L[e] * Ld).reshape(L[e], Ld)
            FF[ini[e]:ini[e + 1], ini[d]:ini[d + 1]] = par
            FF[ini[d]:ini[d + 1], ini[e]:ini[e + 1]] = par.T
        for a in range(m):
            FF[ini[d]:ini[d + 1], o + a] = FF[o + a, ini[d]:ini[d + 1]] = np.bincount(c, weights=W[:, a],
                                                                                       minlength=Ld)
    for a in range(m):
        for col in range(ncol):
            FM[:, o + a, col] = np.bincount(g, weights=W[:, a] * M[:, col], minlength=G)
    FF[o:, o:] = W.T @ W
    return FF, FM


def _cruzados(P):
    """Step 0: W partialled out of y, X and Z, Z scaled to unit-length columns; S = Y'Y, A_g and D_g per cluster;
    F'F and F_g'[Y Z]_g per cluster."""
    y = P['y']
    if y is None:
        raise ValueError('the bootstrap needs an outcome (prepara was called with y=None)')
    n = len(y)
    cods = _codigos(P, n)
    X, W, Z = (C._colunas(P[c], n) for c in ('X', 'W', 'Z'))
    g = np.asarray(P['g']).astype(np.int64, copy=False)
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
    FF, FM = _fixos(cods, W, M, g, G)
    return {'S': Y.T @ Y, 'Ag': Ag, 'Dg': Dg, 'A': Ag.sum(axis=0), 'D': Dg.sum(axis=0), 'esc': esc,
            'FF': FF, 'FM': FM, 'n': n, 'G': G, 'p': p, 'k': k, 'c': G / (G - 1) * (n - 1) / (n - K)}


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
def _t(v, K):
    """Step 4 for one replication with cluster weights v (G): its t*. K holds the stored pieces (_pedacos): Hf and Cf
    (H_g and C_g flattened, G x k(1 + p)), AG = A Gamma flattened, Ai = A^-1, Rf (R_g flattened, G x q(1 + p)), FZG =
    F'Z Gamma flattened, Lf (L_g flattened, G x kq), the factor c and the sizes. One replication at a time, with the
    same array shapes in every replication, so that a t* does not depend on the block of draws it came in (a product
    of a stored matrix by a block of weights rounds differently with the width of the block)."""
    k, p, q, j = K['k'], K['p'], K['q'], K['j']
    ZY = (K['AG'] + K['Cf'].T @ v).reshape(k, 1 + p)        # Z'Y*
    zy, ZX = ZY[:, 0], ZY[:, 1:]
    Pih = K['Ai'] @ ZX                                     # A^-1 Z'X*
    Qi = np.linalg.inv(ZX.T @ Pih)
    b = Qi @ (Pih.T @ zy)
    a = np.concatenate([[1.0], -b])
    w = Pih @ Qi[:, j]
    m = np.outer(w, a).reshape(-1)
    r = K['Hf'] @ m + v * (K['Cf'] @ m)                    # w'Z_g'u*_g for every cluster
    if q:
        phi = (K['FZG'] + K['Rf'].T @ v).reshape(q, 1 + p) @ a     # F'u*
        r -= K['Lf'] @ np.outer(w, phi).reshape(-1)        # w'Z_g'F_g (F'F)^+ F'u*
    return b[j] / np.sqrt(K['c'] * (r @ r))


def _pedacos(Q, j):
    """Steps 1-3 and the stored pieces of step 4 for column j."""
    p, k, G = Q['p'], Q['k'], Q['G']
    S, D, A = Q['S'], Q['D'], Q['A']
    _, beta, a = _liml(S, D, A, j)
    Pi = _primeiro_estagio(S, D, A, a)
    Gamma = np.column_stack([np.delete(Pi, j, axis=1) @ beta, Pi])
    H = Q['Ag'] @ Gamma
    K = {'Hf': H.reshape(G, -1), 'Cf': (Q['Dg'] - H).reshape(G, -1), 'AG': (A @ Gamma).reshape(-1),
         'Ai': np.linalg.inv(A), 'c': Q['c'], 'k': k, 'p': p, 'j': j, 'q': Q['FF'].shape[0]}
    if K['q']:
        FF, FZ = Q['FF'], Q['FM'][:, :, 1 + p:]
        s = np.sqrt(np.diag(FF))
        s = np.where(s > 0, s, 1.0)
        FFi = linalg.pinvh(FF / np.outer(s, s), atol=0, rtol=TOL_PINV) / np.outer(s, s)
        K['Rf'] = (Q['FM'][:, :, :1 + p] - FZ @ Gamma).reshape(G, -1)
        K['FZG'] = (FZ.sum(axis=0) @ Gamma).reshape(-1)
        K['Lf'] = (FZ.transpose(0, 2, 1) @ FFi).reshape(G, -1)
    return K


def _estatisticas(P, j, B, semente=SEMENTE, bloco=BLOCO):
    """t and the B bootstrap t* (steps 0-4)."""
    _checa(P, j, B)
    Q = _cruzados(P)
    K = _pedacos(Q, j)
    del Q
    t = float(_t(np.ones(K['Hf'].shape[0]), K))
    ts = np.empty(B)
    b = 0
    for V in _sorteios(K['Hf'].shape[0], B, semente, bloco):
        for v in V.astype(float):
            ts[b] = _t(v, K)
            b += 1
    return t, ts


def wre(P, j, B=B_PADRAO, semente=SEMENTE, bloco=BLOCO):
    """WRE of the 2SLS t of endogenous column j of the comum.prepara dict P (null beta_j = 0); P must come from
    prepara with com_codigos=True. Returns a dict: t (the clustered 2SLS t of column j, as comum.mqo2e with the
    controls), p (equal-tailed bootstrap p-value) and B. A t or t* that is not finite raises FloatingPointError.
    `bloco` (replications per block of draws) changes memory use, not the result."""
    t, ts = _estatisticas(P, j, B, semente, bloco)
    ruins = int((~np.isfinite(ts)).sum())
    if ruins or not np.isfinite(t):
        raise FloatingPointError(f't = {t}; {ruins} of {B} bootstrap t* are not finite (a zero variance or a '
                                 'singular first stage): no p-value')
    p = min(1.0, 2 * min(int((ts <= t).sum()), int((ts >= t).sum())) / B)
    return {'t': t, 'p': p, 'B': B}
