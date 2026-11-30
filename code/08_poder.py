"""Power: the minimum detectable effect (MDE) of each contrast of hospital type, from the exact variance of the linear
estimators on the analysis sample. No outcome is read: the variance is that of an outcome with no effect, whose
distribution is set by assumption (a base rate and an intra-cluster correlation), on the real design (the types,
instruments, controls, fixed effects and residence municipalities of each admission).

Variance. Both estimators are linear in the outcome, b = A y, with A fixed by the design. With the regressors of the
estimator net of the fixed effects and the controls, X^ (n x p; for 2SLS the fitted values of the types on the
instruments, both net of the controls; for OLS the types themselves), A = (X^'X^)^-1 X^' (Frisch-Waugh-Lovell; the
coefficients of the types in comum.mqo2e, tests/test_poder.py). A y equals A applied to the outcome net of the fixed
effects, since X^ is orthogonal to them. For an outcome with no effect, Bernoulli with mean p0 and a correlation rho
between two admissions of the same residence municipality (any other pair independent),
  Var(y) = s2 [(1 - rho) I + rho sum_g 1_g 1_g'],  s2 = p0 (1 - p0),
  Var(b) = s2 [(1 - rho) A A' + rho sum_g a_g a_g'] = s2 [(1 - rho) V0 + rho V1],
where a_g = A 1_g = V0 s_g, s_g the sum of X^ over the admissions of municipality g, V0 = A A' = (X^'X^)^-1 and
V1 = V0 (sum_g s_g s_g') V0. No n x n object is formed: X^ and its municipality sums are enough.
MDE of contrast j, two-sided test at level alpha and power 80%, with the t distribution of the clustered t test
(G - 1 degrees of freedom, G municipalities): MDE_j = (t_{1-alpha/2, G-1} + t_{0.80, G-1}) sd(b_j).
Assumptions: the variance under the alternative is that of the null (it differs slightly: an effect changes the
Bernoulli variance of the admissions of the type); rho is assumed, not estimated (no outcome is read); with
residence-municipality fixed effects (path 1) the municipality-level correlation is absorbed and V1 = 0, so rho only
scales the variance by 1 - rho.

Reads data/derived/amostra.csv.gz (code/06_amostra.py), years 2015-2019 and 2022-2025, and writes
results/08_poder.csv, one row per path, sample, contrast, base rate, rho and alpha (SAIDA_COLS):
  caminho     iv: path 2, 2SLS, the main specification of code/07_primeiro_estagio.py (`principal`: state x year
              effects; age band, sex, three-character diagnosis and Charlson category of the pre-existing secondary
              diagnoses absorbed; controls d_qualquer, log_populacao, urbanizacao, idhm; instruments z_<type>), on its
              sample (the IV sample of the years, less rows with a missing value and singletons: the n of 07);
              iv_2tipos: the same in the two-type design (07's `principal_2tipos`: OSS joins public, endogenous
              tipo_filantropico and tipo_lucrativo, instruments z2_<type>, sample amostra_iv2);
              ajuste: path 1, risk adjustment, OLS of the types on residence-municipality and month-of-admission
              (mes_inter) effects and the same patient groups, no IV control, on the whole population of the years
              (IV sample or not);
  amostra     conjunta (the four conditions pooled) or a condition;
  contraste   filantropico, lucrativo (primary: primario True) or oss (exploratory), each against public hospitals
              (against public and OSS hospitals in iv_2tipos, which has no oss contrast);
  taxa_base   p0, in percent (TAXAS_BASE); rho (RHOS); alfa (ALFAS: 0.05, and 0.025, the first step of Holm's
              procedure over the two primary contrasts);
  dp, mde     sd(b_j) and the MDE, in percentage points;
  n, clusters, sem_dado, singletons  observations, residence municipalities, rows dropped for a missing value and
              singletons of the fixed effects (comum.prepara);
  nota        empty, or the error when the path could not be computed on the sample (one row, no estimate).

Memory (as code/07_primeiro_estagio.py): each path's frame is read in blocks into columns allocated once (path 2 with
07's reader, path 1 with le_populacao), inside _caminho only, so that it is released with the pooled sample; one
comum.prepara per path and sample; the pooled sample last, its frame released once the matrices are built; the
absorbed matrix released once X^ exists; glibc's mmap threshold lowered (07_primeiro_estagio.devolve_memoria).

Parts (it runs in the cloud with nohup and a log, as 07): each (path, sample) block is written, when it is done, to
data/derived/poder_partes/<run>/<caminho>__<amostra>.csv; a rerun skips the blocks written (and does not read the
frame of a path whose blocks are all written), and results/08_poder.csv is assembled from the parts at the end. <run>
is the start of the SHA-256 of amostra.csv.gz and of the code (06_amostra.impressao).

Usage (repository root): python code/08_poder.py [--raiz DIR]
"""
import argparse
import gc
import importlib
import os
import sys
import time

import numpy as np
import pandas as pd
from scipy import stats

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
RAIZ = os.path.normpath(os.path.join(AQUI, '..'))
import comum as C  # noqa: E402

A = importlib.import_module('06_amostra')
PE = importlib.import_module('07_primeiro_estagio')

SAIDA = 'results/08_poder.csv'
PARTES = 'data/derived/poder_partes'
CODIGO = [os.path.join(AQUI, f) for f in ('08_poder.py', '07_primeiro_estagio.py', '06_amostra.py',
                                           '05_estimadores.py', 'comum.py')]
ENDOGENAS = PE.ENDOGENAS
CONTRASTES = tuple(x[len('tipo_'):] for x in ENDOGENAS)
PRIMARIOS = ('filantropico', 'lucrativo')
CLUSTER = PE.CLUSTER
ESPECIFICACAO_IV = 'principal'
FES_AJUSTE = [[CLUSTER], ['mes_inter']] + PE.FES_PACIENTE + [[PE.CHARLSON]]
# path: (instruments, controls, fixed effects); the IV paths take them from a specification of 07
ESPECIFICACOES_IV = {'iv': ESPECIFICACAO_IV, 'iv_2tipos': 'principal_2tipos'}
CAMINHOS = {**{c: (PE.desenho(e)[1], PE.CONTROLES, PE.fes(e)) for c, e in ESPECIFICACOES_IV.items()},
            'ajuste': ([], [], FES_AJUSTE)}
# endogenous types of each path
ENDOGENAS_CAMINHO = {**{c: PE.desenho(e)[0] for c, e in ESPECIFICACOES_IV.items()}, 'ajuste': ENDOGENAS}
AMOSTRAS = PE.AMOSTRAS
TAXAS_BASE = (0.08, 0.12, 0.16, 0.20)
RHOS = (0.0, 0.01)
ALFAS = (0.05, 0.025)
PODER = 0.80
SAIDA_COLS = ['caminho', 'amostra', 'contraste', 'primario', 'taxa_base', 'rho', 'alfa', 'dp', 'mde', 'n', 'clusters',
              'sem_dado', 'singletons', 'nota']


# ------------------------------------------------------------------ variance of the linear estimators
def ajustados(X, W, Z):
    """X^, the regressors of the estimator net of the controls W (n x p): with instruments (Z with columns), the fitted
    values of X on Z, both net of W, X^ = Z~ (Z~'Z~)^-1 Z~'X~ (2SLS); without, X net of W (OLS). The coefficients of X
    are (X^'X^)^-1 X^'y, those of comum.mqo2e (with Z) or of OLS on [X W] (without). X, W, Z are not modified."""
    n, p, k = X.shape[0], X.shape[1], Z.shape[1]
    T = np.empty((n, p + k), order='F')
    T[:, :p] = X
    T[:, p:] = Z
    T = C._sem(T, W)
    if k == 0:
        return T
    Zt = T[:, p:]
    esc = np.linalg.norm(Zt, axis=0)
    Zt /= np.where(esc > 0, esc, 1.0)
    Pi = np.linalg.solve(Zt.T @ Zt, Zt.T @ T[:, :p])
    return Zt @ Pi


def variancias(Xh, g):
    """V0 = (X^'X^)^-1 = A A' and V1 = V0 (sum_g s_g s_g') V0 = sum_g a_g a_g', s_g the sum of the rows of X^ in
    cluster g (codes 0..G-1): Var(b) = s2 [(1 - rho) V0 + rho V1] (module docstring)."""
    G = int(g.max()) + 1
    V0 = np.linalg.inv(Xh.T @ Xh)
    s = np.column_stack([np.bincount(g, weights=Xh[:, j], minlength=G) for j in range(Xh.shape[1])])
    V1 = V0 @ (s.T @ s) @ V0
    return (V0 + V0.T) / 2, (V1 + V1.T) / 2


def mde(V0, V1, G, taxa_base, rho, alfa, poder=PODER):
    """(sd(b), MDE) of each coefficient, in the units of the outcome, for a Bernoulli outcome of mean `taxa_base` with
    intra-cluster correlation `rho`: a two-sided test at level `alfa` with power `poder`, t with G - 1 degrees of
    freedom."""
    dp = np.sqrt(taxa_base * (1 - taxa_base) * ((1 - rho) * np.diag(V0) + rho * np.diag(V1)))
    return dp, (stats.t.ppf(1 - alfa / 2, G - 1) + stats.t.ppf(poder, G - 1)) * dp


def linhas(P, caminho, amostra='conjunta'):
    """Output rows (SAIDA_COLS) of a path and sample from the matrices of comum.prepara (no outcome). Consumes P: its
    matrices (views of one absorbed matrix) are taken out of it, so that the matrix is freed once X^ exists."""
    n, G, g = P['n'], P['G'], P['g']
    X, W, Z = P.pop('X'), P.pop('W'), P.pop('Z')
    Xh = ajustados(X, W, Z)
    del X, W, Z
    V0, V1 = variancias(Xh, g)
    del Xh
    saida = []
    for taxa in TAXAS_BASE:
        for rho in RHOS:
            for alfa in ALFAS:
                dp, m = mde(V0, V1, G, taxa, rho, alfa)
                for j, x in enumerate(P['x']):
                    c = x[len('tipo_'):]
                    saida.append({'caminho': caminho, 'amostra': amostra, 'contraste': c, 'primario': c in PRIMARIOS,
                                  'taxa_base': 100 * taxa, 'rho': rho, 'alfa': alfa, 'dp': 100 * dp[j],
                                  'mde': 100 * m[j], 'n': n, 'clusters': G, 'sem_dado': P['sem_dado'],
                                  'singletons': P['singletons']})
    return pd.DataFrame(saida).reindex(columns=SAIDA_COLS)


def prepara(d, caminho):
    """comum.prepara of a path's specification (CAMINHOS, ENDOGENAS_CAMINHO) on the frame `d`, without an outcome.
    Text or categorical fixed-effect and cluster columns are turned into integer codes first
    (07_primeiro_estagio.inteiros)."""
    instrumentos, controles, fes = CAMINHOS[caminho]
    grupos = [c for f in fes for c in f] + [CLUSTER]
    texto = {c: PE.inteiros(d[c]) for c in grupos if not pd.api.types.is_numeric_dtype(d[c])}
    if texto:
        d = d.assign(**texto)
    return C.prepara(d, None, ENDOGENAS_CAMINHO[caminho], instrumentos, controles, fes, CLUSTER)


def poder(d, caminho, amostra='conjunta'):
    """Output rows of a path (`iv` or `ajuste`) on the frame `d` (prepara, then linhas)."""
    return linhas(prepara(d, caminho), caminho, amostra)


# ------------------------------------------------------------------ reading
COLUNAS_AJUSTE = ENDOGENAS + [f[0] for f in FES_AJUSTE] + ['condicao']


def conta_populacao(raiz, bloco=A.BLOCO):
    """Rows of the population outside the covid years (path 1)."""
    n = 0
    with pd.read_csv(os.path.join(raiz, A.SAIDA), usecols=['covid'], dtype=bool, chunksize=bloco) as leitor:
        for b in leitor:
            n += int((~b['covid'].to_numpy()).sum())
    return n


def le_populacao(raiz, n=None, bloco=A.BLOCO):
    """The population outside the covid years (IV sample or not), only the columns of path 1 (COLUNAS_AJUSTE):
    fixed-effect and cluster columns as nullable integer codes, condicao as a categorical. As
    07_primeiro_estagio.le, without its IV filter: read in blocks, each column allocated once for the `n` rows
    (conta_populacao, if not given)."""
    n = conta_populacao(raiz, bloco) if n is None else n
    grupos = [f[0] for f in FES_AJUSTE]
    mapas = {c: {} for c in grupos}
    condicoes = list(A.sih.CONDICOES)
    dados = {c: np.empty(n, dtype=np.int32 if c in grupos else np.int8 if c == 'condicao' else A.TIPOS_COLUNAS[c])
             for c in COLUNAS_AJUSTE}
    lidas = COLUNAS_AJUSTE + ['covid']
    i = 0
    with pd.read_csv(os.path.join(raiz, A.SAIDA), usecols=lidas, dtype={c: A.TIPOS_COLUNAS[c] for c in lidas},
                     chunksize=bloco) as leitor:
        for b in leitor:
            m = ~b['covid'].to_numpy()
            k = int(m.sum())
            if i + k > n:
                raise RuntimeError('more rows than counted: the sample changed while it was read')
            for c in COLUNAS_AJUSTE:
                s = b[c][m]
                if c in grupos:
                    dados[c][i:i + k] = PE._codigos(s, mapas[c])
                elif c == 'condicao':
                    dados[c][i:i + k] = pd.Categorical(s, categories=condicoes).codes
                else:
                    dados[c][i:i + k] = s.to_numpy()
            i += k
    if i != n:
        raise RuntimeError('fewer rows than counted: the sample changed while it was read')
    for c in grupos:
        dados[c] = pd.arrays.IntegerArray(dados[c], dados[c] < 0)
    dados['condicao'] = pd.Categorical.from_codes(dados['condicao'], condicoes)
    return pd.DataFrame(dados, copy=False)


def _caminho(ler, caminho, pasta, rotulo):
    """Every sample of a path on the frame returned by `ler()` (read only if a block is left; held only here, so it is
    released with the pooled sample): the conditions first, the pooled sample last, its frame released once
    comum.prepara has built the matrices; each block written to its part when done, blocks already written
    skipped."""
    ordem = AMOSTRAS[1:] + AMOSTRAS[:1]
    if all(os.path.exists(PE.caminho_bloco(pasta, caminho, am)) for am in ordem):
        print('%s: every block already written' % caminho)
        return
    f = ler()
    print('%s: %s, %d admissions' % (caminho, rotulo, len(f)), flush=True)
    for am in ordem:
        destino = PE.caminho_bloco(pasta, caminho, am)
        if os.path.exists(destino):
            print('%s, %s: block already written' % (caminho, am))
            f = None if am == 'conjunta' else f
            continue
        t0 = time.time()
        d = f if am == 'conjunta' else f[(f['condicao'] == am).to_numpy()]
        if am == 'conjunta':
            f = None
        try:
            P = prepara(d, caminho)
            d = None
            r = linhas(P, caminho, am)
            print('%s, %s: n %d, clusters %d, sem_dado %d, singletons %d (%.0f s)'
                  % (caminho, am, r['n'].iloc[0], r['clusters'].iloc[0], r['sem_dado'].iloc[0],
                     r['singletons'].iloc[0], time.time() - t0), flush=True)
        except (ValueError, np.linalg.LinAlgError, RuntimeError) as e:
            print('WARNING: %s, %s: %s' % (caminho, am, e))
            r = pd.DataFrame({'caminho': [caminho], 'amostra': [am], 'nota': [str(e)]})
        d = P = None
        gc.collect()
        A.grava_atomico(lambda t: r.to_csv(t, index=False), destino)


def principal(raiz=RAIZ):
    pasta = A.pasta_partes(raiz, PARTES, CODIGO + [os.path.join(raiz, A.SAIDA)])
    print('parts: %s' % os.path.relpath(pasta, raiz), flush=True)
    for caminho, esp in ESPECIFICACOES_IV.items():
        _caminho(lambda esp=esp: PE.le(raiz, esp), caminho, pasta,
                 'IV sample of the years (%s)' % PE.desenho(esp)[2])
        gc.collect()
    _caminho(lambda: le_populacao(raiz), 'ajuste', pasta, 'population of the years')
    destino = os.path.join(raiz, SAIDA)
    out = PE.junta_blocos(pasta, [(c, a) for c in CAMINHOS for a in AMOSTRAS], SAIDA_COLS, destino)
    tab = out[(out['amostra'] == 'conjunta') & (out['taxa_base'] == 12) & (out['alfa'] == 0.05)]
    if len(tab):
        print('MDE in points, pooled sample, base rate 12%, alpha 0.05, power 80%:')
        print('    ' + tab.pivot_table(index=['caminho', 'rho'], columns='contraste', values='mde')
              .round(2).to_string().replace('\n', '\n    '))
    pico = A.pico_memoria_mb()
    if pico is not None:
        print('peak memory: %.0f MB' % pico)
    print('written: %s (%d rows)' % (destino, len(out)))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', default=RAIZ)
    PE.devolve_memoria()
    principal(ap.parse_args(argv).raiz)
    return 0


if __name__ == '__main__':
    sys.exit(main())
