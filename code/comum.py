"""Regression with absorbed fixed effects and clustered errors; two-stage least squares with several endogenous
regressors; the Sanderson-Windmeijer conditional F.

sem_singletons, absorve, codigos, independentes and regressao are copied from Private-management-or-public-schools,
code/comum.py (same author; there copied from Education-incentive-analysis), unchanged except for the default
cluster (`munic_res`, the residence municipality) and, in absorve (column by column, group sums by np.bincount,
optionally in place) and independentes (its test split out as _livres), changes that save memory and keep the
arithmetic. regressao is ordinary least squares and is used as it was.

Added here for several endogenous regressors (Article 3):
  efeitos, controles_matriz, prepara  sample, controls and absorbed matrices shared by the estimators;
  mqo2e                               two-stage least squares on absorbed data with the cluster-robust variance;
  wald                                Wald statistic of a block of coefficients;
  j_dois_passos, peso_cluster         two-step GMM J statistic (weight from the restricted or the unrestricted
                                      residual) and its clustered weight;
  f_condicional                       Sanderson-Windmeijer conditional F of each endogenous regressor,
                                      cluster-robust: the Wald form (used by the weak-instrument rule) and the
                                      score form (Windmeijer 2024; a check).

Fixed effects are absorbed by alternating projections (absorve), not by dummies: the state x year groups and,
in risk adjustment, the residence municipalities are many.

Small-sample correction and degrees of freedom (the same as regressao, which is statsmodels' clustered covariance
with use_t): the sandwich is multiplied by c = G/(G-1) x (N-1)/(N-K), where G is the number of clusters, N the
observations and K the regressors that are not absorbed (the fixed effects are not counted: with hundreds of
thousands of admissions per state-year the difference is negligible); t statistics are referred to a t
distribution with G-1 degrees of freedom. linearmodels' clustered covariance with debiased=False is the same
sandwich without c; with debiased=True it uses c with the dummies counted in K (tests/test_estimadores.py).
"""
import numpy as np
import pandas as pd
import scipy.sparse as sp
import statsmodels.api as sm


def sem_singletons(df, fes):
    """Drops, until none is left, observations alone in a fixed-effect group (they carry no information)."""
    while True:
        n = len(df)
        for cols in fes:
            df = df[df.groupby(cols)[cols[0]].transform('size') > 1]
        if len(df) == n:
            return df


def absorve(M, codigos, tol=1e-9, maxit=50000, pesos=None, copia=True):
    """Residuals of the columns of M on the dummies of each grouping (alternating projections), with weighted
    means when weights are given.

    Memory (Article 3): the columns are absorbed one at a time, on a Fortran-ordered matrix, and the group sums are
    np.bincount's, so neither an n x columns temporary nor a sparse matrix per grouping is made; the sums and their
    order (rows in increasing order within each group) are those of the sparse product they replace. M is copied
    unless copia=False and M is a float64 Fortran-ordered array, which is then absorbed in place (prepara)."""
    if copia or not (isinstance(M, np.ndarray) and M.dtype == np.float64 and M.flags.f_contiguous):
        M = np.array(M, dtype=float, order='F', copy=True)
    if M.ndim == 1:
        M = M[:, None]
    w = None if pesos is None else np.asarray(pesos, dtype=float)
    tam = [np.bincount(c, weights=w, minlength=c.max() + 1) for c in codigos]
    for it in range(maxit):
        mudanca = 0.0
        for c, k in zip(codigos, tam):
            for j in range(M.shape[1]):
                media = np.bincount(c, weights=M[:, j] if w is None else w * M[:, j], minlength=len(k)) / k
                M[:, j] -= media[c]
                mudanca = max(mudanca, np.abs(media).max())
        if mudanca < tol:
            return M
    raise RuntimeError('alternating projections did not converge')


def codigos(df, fes):
    return [df.groupby(cols, sort=False).ngroup().to_numpy() for cols in fes]


def independentes(Xt, tol=1e-8):
    """Keeps, in order, the columns that are not in the span of the previous ones. The regressors of interest come
    first, so they are dropped only if they are themselves absorbed."""
    return Xt.loc[:, _livres(Xt.to_numpy(), tol)]


def _livres(A, tol=1e-8):
    """Mask of the columns of the array A that are not in the span of the previous ones (independentes). The column
    norms are taken from R, whose columns have the norms of A's (A = QR, Q orthogonal), so no n-row temporary is
    made."""
    R = np.linalg.qr(A, mode='r')
    return np.abs(np.diag(R)) > tol * np.maximum(np.linalg.norm(R, axis=0), 1e-12)


def regressao(df, x, fes, cluster='munic_res', controles=None, y='y', pesos=None):
    """OLS of y on the columns x (and controls), net of the fixed effects fes, clustered by `cluster`; weighted
    least squares if `pesos` names a column of weights."""
    ok = sem_singletons(df, fes)
    X = ok[x] if controles is None else pd.concat([ok[x], controles.loc[ok.index]], axis=1)
    w = None if pesos is None else ok[pesos].to_numpy(float)
    M = absorve(np.column_stack([ok[y].to_numpy(float), X.to_numpy(float)]), codigos(ok, fes), pesos=w)
    if w is not None:
        M = M * np.sqrt(w)[:, None]
    Xt = independentes(pd.DataFrame(M[:, 1:], columns=X.columns))
    r = sm.OLS(M[:, 0], Xt).fit(cov_type='cluster', cov_kwds={'groups': pd.factorize(ok[cluster])[0]}, use_t=True)
    return r, ok


# ------------------------------------------------------------------ several endogenous regressors (Article 3)
CONSTANTE = '_constante'


def efeitos(fes):
    """Fixed effects as a list of lists of column names ('uf_ano' is read as ['uf_ano']). An empty list means a
    constant only, absorbed as one group (column `_constante`, added by prepara)."""
    fes = [[f] if isinstance(f, str) else list(f) for f in (fes or [])]
    return fes or [[CONSTANTE]]


def controles_matriz(df, controles):
    """Control columns: numeric and boolean ones as they are, others (text, categories) as dummies with the first
    level dropped (`<column>_<level>`). Columns collinear with the fixed effects or earlier columns are dropped
    later, after absorption."""
    partes = []
    for c in controles or []:
        s = df[c]
        if pd.api.types.is_bool_dtype(s) or pd.api.types.is_numeric_dtype(s):
            partes.append(s.astype(float).rename(c))
        else:
            partes.append(pd.get_dummies(s, prefix=c, drop_first=True, dtype=float))
    return pd.concat(partes, axis=1) if partes else pd.DataFrame(index=df.index)


def amostra(df, colunas, fes):
    """Rows with no missing value in `colunas` or the fixed-effect columns, with a fresh index (row labels must be
    unique for regressao). Returns the frame, the fixed effects (efeitos) and the number of rows dropped."""
    fes = efeitos(fes)
    usadas = list(colunas) + [c for f in fes for c in f if c != CONSTANTE]
    d = df.dropna(subset=list(dict.fromkeys(usadas))).reset_index(drop=True)
    if fes == [[CONSTANTE]]:
        d = d.assign(**{CONSTANTE: 0})
    return d, fes, len(df) - len(d)


def prepara(df, y, x, instrumentos, controles, fes, cluster, com_codigos=False):
    """Sample and absorbed matrices shared by the estimators.

    Rows with a missing value in any variable used are dropped (count `sem_dado`), then observations alone in a
    fixed-effect group (count `singletons`). Every column (outcome, x, controls, instruments) is net of the fixed
    effects. Controls collinear with x, the fixed effects or earlier controls are dropped; an x column or an
    instrument that is absorbed, or collinear with the controls, is an error.

    Returns a dict: y (n,) or None, X (n, p), W (n, m) controls, Z (n, k), g (n,) cluster codes 0..G-1, and
    the names (x, w, z), n, G, sem_dado, singletons. With com_codigos, also `codigos`: the fixed-effect codes of the
    rows kept, one int32 array 0..levels-1 per grouping (a constant only: one array of zeros), which the wild
    bootstrap needs to project its residuals off the fixed effects (wre.py); without it they are freed as before.

    Memory (Article 3; the same results as the version that copied the frame, pinned by tests/test_estimadores.py):
    the frame is not copied. Complete rows are found column by column, singletons are dropped by a mask on the group
    codes (the same rows as sem_singletons, whose result does not depend on the order of removal), and only the
    columns used are taken, for the rows kept. The matrix [y X controls Z] is built once (Fortran order), absorbed in
    place, and y, X, W, Z are views of it (W a copy if a control was dropped): they must not be modified in place."""
    controles, x, instrumentos = list(controles or []), list(x), list(instrumentos)
    fes = efeitos(fes)
    usadas = ([y] if y is not None else []) + x + instrumentos + controles + [cluster]
    completa = np.ones(len(df), dtype=bool)
    for c in dict.fromkeys(usadas + [c for f in fes for c in f if c != CONSTANTE]):
        completa &= df[c].notna().to_numpy()
    linhas = np.flatnonzero(completa)
    sem_dado = len(df) - len(linhas)
    cods = [np.zeros(len(linhas), dtype=np.int64) if f == [CONSTANTE]
            else df[f].iloc[linhas].groupby(f, sort=False, observed=True).ngroup().to_numpy() for f in fes]
    fica = np.ones(len(linhas), dtype=bool)
    while True:
        antes = int(fica.sum())
        for c in cods:
            fica &= np.bincount(c[fica], minlength=c.max() + 1 if len(c) else 0)[c] > 1
        if int(fica.sum()) == antes:
            break
    singletons = len(linhas) - antes
    linhas = linhas[fica]
    cods = [pd.factorize(c[fica])[0].astype(np.int32) for c in cods]
    del fica, completa

    C = controles_matriz(df[controles].iloc[linhas], controles)
    pedacos = ([(c, None) for c in ([y] if y is not None else []) + x] + [(c, C) for c in C.columns]
               + [(c, None) for c in instrumentos])          # (column, frame it comes from: None = df, rows kept)
    nomes = [c for c, _ in pedacos]
    M = np.empty((len(linhas), len(nomes)), order='F')
    for j, (c, fonte) in enumerate(pedacos):
        M[:, j] = (df[c].iloc[linhas] if fonte is None else fonte[c]).to_numpy(dtype=float)
    del C, pedacos
    M = absorve(M, cods, copia=False)
    if not com_codigos:
        del cods
    o = 1 if y is not None else 0
    cx = list(range(o, o + len(x)))
    cw = list(range(o + len(x), len(nomes) - len(instrumentos)))
    cz = list(range(len(nomes) - len(instrumentos), len(nomes)))
    reg = [c for c, livre in zip(cx + cw, _livres(_bloco(M, cx + cw))) if livre] if cx + cw else []
    perdidas = [nomes[c] for c in cx if c not in reg]
    if perdidas:
        raise ValueError(f'absorbed by the fixed effects or collinear with each other: {perdidas}')
    cw = [c for c in cw if c in reg]
    if cz:
        inst = [c for c, livre in zip(cw + cz, _livres(_bloco(M, cw + cz))) if livre]
        perdidas = [nomes[c] for c in cz if c not in inst]
        if perdidas:
            raise ValueError(f'instruments absorbed or collinear with the controls or each other: {perdidas}')
    g = pd.factorize(df[cluster].iloc[linhas])[0]
    P = {'y': M[:, 0] if y is not None else None, 'X': _bloco(M, cx), 'W': _bloco(M, cw), 'Z': _bloco(M, cz),
         'g': g, 'x': x, 'w': [nomes[c] for c in cw], 'z': instrumentos, 'n': len(linhas), 'G': int(g.max()) + 1,
         'sem_dado': sem_dado, 'singletons': singletons}
    if com_codigos:
        P['codigos'] = cods
    return P


def _bloco(M, colunas):
    """Columns of M: a view when they are consecutive, else a copy."""
    if len(colunas) and list(colunas) == list(range(colunas[0], colunas[0] + len(colunas))):
        return M[:, colunas[0]:colunas[0] + len(colunas)]
    return M[:, list(colunas)]


def _colunas(A, n):
    """A as an n x columns float matrix (a vector is one column)."""
    A = np.asarray(A, dtype=float)
    A = A[:, None] if A.ndim == 1 else A
    if A.ndim != 2 or A.shape[0] != n:
        raise ValueError(f'expected {n} rows, got shape {A.shape}')
    return A


def _somas(g, A):
    """Sums of the rows of A within each cluster (G x columns)."""
    G = int(g.max()) + 1
    S = sp.csr_matrix((np.ones(len(g)), (g, np.arange(len(g)))), shape=(G, len(g)))
    return S @ A


def mqo2e(y, X, W, Z, g):
    """Two-stage least squares of y on the endogenous X (n x p) and the exogenous W (n x m), with the excluded
    instruments Z (n x k, k >= p), on data already net of the fixed effects; clustered by the codes g.

    With R = [X W] and I = [Z W], the fitted regressors are R^ = I (I'I)^-1 I'R (W reproduces itself),
    b = (R^'R)^-1 R^'y and the residuals u = y - R b use the original (not fitted) regressors. The cluster-robust
    variance is V = c (R^'R)^-1 [sum_g (R^_g'u_g)(R^_g'u_g)'] (R^'R)^-1, with c = G/(G-1) (N-1)/(N-K),
    K = p + m. With p = k = 0 this is OLS of y on W with the clustered sandwich.

    The projection uses the cross-products of I with its columns scaled to unit length (not a QR of the n-row
    matrix): with millions of admissions and a few dozen columns it is much faster, and the controls arrive here
    already net of the fixed effects and without collinear columns (prepara).

    Returns b (p + m; X first), V and u."""
    n = len(y)
    y = np.asarray(y, dtype=float)
    X, W, Z = (_colunas(A, n) for A in (X, W, Z))
    if Z.shape[1] < X.shape[1]:
        raise ValueError(f'{Z.shape[1]} instruments for {X.shape[1]} endogenous regressors')
    R = np.column_stack([X, W])
    if R.shape[1] == 0:
        return np.zeros(0), np.zeros((0, 0)), y
    I = np.column_stack([Z, W])
    esc = np.linalg.norm(I, axis=0)
    I = I / np.where(esc > 0, esc, 1.0)
    IR = I.T @ R
    Pi = np.linalg.solve(I.T @ I, IR)                      # first-stage coefficients of every regressor
    Rh = I @ Pi
    A = IR.T @ Pi                                          # R^'R = R'P R
    b = np.linalg.solve(A, Rh.T @ y)
    u = y - R @ b
    G, K = int(g.max()) + 1, R.shape[1]
    if G < 2 or n <= K:
        raise ValueError(f'{G} clusters and {n} observations for {K} regressors')
    s = _somas(g, Rh * u[:, None])
    Ai = np.linalg.inv(A)
    V = G / (G - 1) * (n - 1) / (n - K) * Ai @ (s.T @ s) @ Ai
    return b, (V + V.T) / 2, u


def wald(b, V):
    """Wald statistic b' V^-1 b of the hypothesis that the coefficients b are all zero."""
    b = np.asarray(b, dtype=float)
    return float(b @ np.linalg.solve(V, b))


def _sem(A, W):
    """Columns of A net of the columns of W (OLS residuals; W scaled to unit-length columns). A float A is
    overwritten, one column at a time (the callers pass a fresh array; no n x columns temporary is made)."""
    if W.shape[1] == 0:
        return A
    esc = np.linalg.norm(W, axis=0)
    Ws = W / np.where(esc > 0, esc, 1.0)
    B = np.linalg.solve(Ws.T @ Ws, Ws.T @ A)
    for j in range(A.shape[1]):
        A[:, j] -= Ws @ B[:, j]
    return A


def peso_cluster(Z, e, g, c):
    """Cluster-robust covariance of the moments Z'e: c x sum_g (Z_g'e_g)(Z_g'e_g)'."""
    s = _somas(g, Z * e[:, None])
    return c * (s.T @ s)


def j_dois_passos(y, X, Z, peso, irrestrito=False):
    """Two-step GMM J statistic of y = X d + e with instruments Z (k >= columns of X), on data already net of the
    fixed effects and controls. First stage: pi_y and Pi_X, the coefficients of y and X on Z. First step: 2SLS,
    d1. Weight: S = peso(Z, r), the covariance of Z'r, where r is
      - the restricted residual e1 = y - X d1 (score form; Windmeijer 2024), or, with irrestrito,
      - the unrestricted first-stage residual at d1, u = (y - Z pi_y) - (X - Z Pi_X) d1 (Wald form).
    Second step: d2 = (X'Z S^-1 Z'X)^-1 X'Z S^-1 Z'y; J = g'S^-1 g, g = Z'(y - X d2). Since g(d) = Z'Z (pi_y -
    Pi_X d), J = min_d (pi_y - Pi_X d)' V^-1 (pi_y - Pi_X d) with V = (Z'Z)^-1 S (Z'Z)^-1, the variance of the
    first-stage combination: with irrestrito it is the minimum-distance (Wald) statistic. With no X, J is
    pi_y' V^-1 pi_y: the Wald statistic of the first stage with irrestrito, the score statistic without. The
    instruments are scaled to unit-length columns first (J does not change under a linear transformation of the
    moments)."""
    esc = np.linalg.norm(Z, axis=0)
    Z = Z / np.where(esc > 0, esc, 1.0)
    ZZ = Z.T @ Z
    a = np.linalg.solve(ZZ, Z.T @ y)                     # pi_y, then pi_y - Pi_X d1
    if X.shape[1]:
        PX = np.linalg.solve(ZZ, Z.T @ X)
        Xh = Z @ PX
        d1 = np.linalg.solve(Xh.T @ X, Xh.T @ y)
        e1 = y - X @ d1
        a = a - PX @ d1
    else:
        e1 = y
    S = peso(Z, e1 - Z @ a if irrestrito else e1)
    Zy, ZX = Z.T @ y, Z.T @ X
    if X.shape[1]:
        SiZX = np.linalg.solve(S, ZX)
        d2 = np.linalg.solve(ZX.T @ SiZX, SiZX.T @ Zy)
        gb = Zy - ZX @ d2
    else:
        gb = Zy
    return float(gb @ np.linalg.solve(S, gb))


FORMAS = ('wald', 'score')


def f_condicional(X, W, Z, g, peso=None, forma='wald'):
    """Sanderson-Windmeijer conditional F of each endogenous regressor, cluster-robust, in two forms. The weak-
    instrument rule uses forma='wald'; forma='score' is reported as a check.

    Sources: E. Sanderson and F. Windmeijer, "A weak instrument F-test in linear IV models with multiple endogenous
    variables", Journal of Econometrics 190(2), 2016, 212-221 (the conditional F, and its divisor k - p + 1);
    F. Windmeijer, "Testing underidentification in linear models, with applications to dynamic panel and asset
    pricing models", Journal of Econometrics 240(2), 2024, 105104, doi:10.1016/j.jeconom.2021.03.007, sections
    2.3-2.4: the robust conditional statistics as two-step Hansen J statistics of the model x_j = X_-j d + e with
    instruments Z, the weight built from the restricted one-step (2SLS) residuals (the score form below).

    For endogenous x_j (p endogenous regressors, k instruments, m controls W), on data net of the fixed effects:
      1. x_j, X_-j and Z are taken net of W (OLS); the statistics of the model with W among the regressors and the
         instruments are unchanged (the W moments only identify the W coefficients);
      2. first stage: pi_j and Pi_-j, the coefficients of x_j and X_-j on Z; d1, the 2SLS coefficient of x_j on
         X_-j with instruments Z;
      3. wald: V = c (Z'Z)^-1 [sum_g Z_g'u_g u_g'Z_g] (Z'Z)^-1, the cluster-robust variance of pi_j - Pi_-j d, built
         from the unrestricted first-stage residuals u = v_j - V_-j d1; c = G/(G-1) (N-1)/(N-K) with K = k + m, the
         regressors of the first stage (fixed effects not counted);
         F_j = min_d (pi_j - Pi_-j d)' V^-1 (pi_j - Pi_-j d) / (k - p + 1)
         (the two-step GMM J of x_j on X_-j with the weight from u: j_dois_passos with irrestrito). With p = 1 it is
         the cluster-robust first-stage Wald F: the Wald statistic of the excluded instruments over k.
         score: the two-step Hansen J with the weight c sum_g Z_g'e_g e_g'Z_g from the restricted 2SLS residuals
         e = x_j - X_-j d1, K = p - 1 + m (Windmeijer 2024), over k - p + 1. With p = 1 it is the cluster-robust
         score statistic of the instruments in the first stage, over k.
    The divisor is the non-robust statistic's (the residual has k - p + 1 free dimensions in the space of the
    instruments); Windmeijer (2024) uses the robust J itself, without a divisor. The two forms differ in the
    residual of the weight. Under clustering with strong instruments the restricted residual carries the
    first-stage signal, which is constant within the municipality, so the score form is much smaller.

    The first version of this function evaluated the same quadratic form as the Wald form at d = d1 (the 2SLS
    coefficient) instead of at its minimum: (pi_j - Pi_-j d1)' V^-1 (pi_j - Pi_-j d1), a plug-in that exceeds
    the Wald form by a factor lambda >= 1, equal to 1 only when V is proportional to (Z'Z)^-1.

    If one endogenous regressor is unrelated to every instrument, the F of the others is small too, at any sample
    size: in step 2 the coefficient on the unrelated regressor is O_p(sqrt(n)), because it is fitted to the noise
    of its first stage, so the residuals that build the weight are O_p(sqrt(n)) and the weight O_p(n^2), the
    order of g'g; J is then O_p(1) instead of growing with n.

    `peso(Z, r)`, if given, replaces the clustered weight (tests use Z'Z). Returns a list of p values of F, in the
    order of the columns of X."""
    if forma not in FORMAS:
        raise ValueError(f'forma must be one of {FORMAS}')
    n = X.shape[0]
    p, k, m = X.shape[1], Z.shape[1], W.shape[1]
    if k < p:
        raise ValueError(f'{k} instruments for {p} endogenous regressors')
    A = _sem(np.column_stack([X, Z]), W)
    X, Z = A[:, :p], A[:, p:]
    G = int(g.max()) + 1
    K = k + m if forma == 'wald' else p - 1 + m
    c = G / (G - 1) * (n - 1) / (n - K)
    if peso is None:
        peso = lambda Zs, r: peso_cluster(Zs, r, g, c)  # noqa: E731
    return [j_dois_passos(X[:, j], np.delete(X, j, axis=1), Z, peso, irrestrito=(forma == 'wald')) / (k - p + 1)
            for j in range(p)]
