"""First stage of the IV design on the analysis sample: for each specification, sample and endogenous type, the
first-stage coefficients of the three instruments and the Sanderson-Windmeijer conditional F, in the Wald form
(the statistic of the weak-instrument rule) and the score form (a check). No outcome is read, and no threshold is
applied here (the plan fixes it).

Reads data/derived/amostra.csv.gz (code/06_amostra.py) once per specification, only the columns it uses and the
rows of the IV sample in its years, and writes results/07_primeiro_estagio.csv, long layout, one row per estimate
(SAIDA_COLS):
  especificacao, amostra, endogena, termo, valor, ep, p, n, clusters, sem_dado, singletons, nota
  termo z_filantropico, z_lucrativo, z_oss (z2_filantropico, z2_lucrativo in principal_2tipos): valor is the
      coefficient of that instrument in the first stage of
      `endogena` (OLS of the type dummy on the instruments, the controls and the fixed effects, computed by
      Frisch-Waugh-Lovell: estimativas), ep its standard error clustered by residence municipality (sandwich times
      G/(G-1) (N-1)/(N-K), K the instruments and controls, not the absorbed groups) and p from t with G-1 degrees
      of freedom (05_estimadores._tabela);
  termo f_sw: the conditional F of `endogena`, Wald form (05_estimadores.f_sw); f_sw_score: the score form
      (05_estimadores.f_sw_score); ep and p empty;
  n, clusters, sem_dado, singletons: observations, residence municipalities, rows dropped for a missing value and
      singletons of the fixed effects (comum.prepara), the same on every row of a specification and sample;
  nota: empty, or the error when the specification could not be estimated on the sample (one row, no estimate):
      a ValueError or LinAlgError of the estimation, or a RuntimeError (the fixed effects not absorbed within the
      iteration limit); the other blocks go on.
Specifications (ESPECIFICACOES): principal, state x year effects, years 2015-2019 and 2022-2025, the Charlson
category of the pre-existing secondary diagnoses (charlson_pre_cat); regiao_saude_ano, health region x year, same
years (a check); com_covid, state x year, all years 2015-2025 (a check); sem_charlson, as principal without the
Charlson category (a check); principal_2tipos, as principal in the two-type design (below). Samples (AMOSTRAS):
conjunta, the four conditions pooled (the sample of the registered rule), and each condition. Designs (DESENHOS):
three types (every specification but principal_2tipos): endogenous tipo_filantropico, tipo_lucrativo, tipo_oss
(public is the reference), instruments z_<type>, sample amostra_iv; two types (principal_2tipos; user decision 1:
if the OSS conditional F is below the threshold, OSS joins public): endogenous tipo_filantropico, tipo_lucrativo
(OSS admissions then count as public, the reference), instruments z2_<type> (from the nearest public or OSS
hospital, code/04_distancias.py), sample amostra_iv2. In every one: controls d_qualquer, log_populacao, urbanizacao,
idhm; the patient's age band, sex, three-character diagnosis and (but in sem_charlson) Charlson category absorbed as
fixed effects (the same estimates as dummies, by Frisch-Waugh-Lovell; F and standard errors differ only by the
small-sample factor, since absorbed groups are not counted in K: tests/test_amostra.py); errors clustered by
munic_res.

The first-stage sample of a specification is the IV sample of its design (amostra_iv or amostra_iv2) and years,
less rows with a missing value and singletons. The IV estimate of Phase 2 must use the same sample, or report the
difference.

Memory: the sample of a specification is read in blocks into columns allocated once (le); one comum.prepara per
specification and sample, whose absorbed matrix is reused for the coefficients and both F (estimativas); the pooled
sample is estimated last and its frame released once the matrix is built (principal); on Linux, freed arrays are
returned to the system at once (devolve_memoria).

Parts (it runs in the cloud with nohup and a log): each (specification, sample) block is written, when it is done, to
data/derived/primeiro_estagio_partes/<run>/<especificacao>__<amostra>.csv; a rerun skips the blocks written (and does
not read the sample of a specification whose blocks are all written), and the results file is assembled from the
parts at the end. <run> is the start of the SHA-256 of amostra.csv.gz and of the code (06_amostra.impressao), so a
block of another sample or code is never reused.

Usage (repository root): python code/07_primeiro_estagio.py [--raiz DIR]
"""
import argparse
import gc
import importlib
import os
import sys
import time

import numpy as np
import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
RAIZ = os.path.normpath(os.path.join(AQUI, '..'))
import comum as C  # noqa: E402

A = importlib.import_module('06_amostra')
E = importlib.import_module('05_estimadores')

SAIDA = 'results/07_primeiro_estagio.csv'
PARTES = 'data/derived/primeiro_estagio_partes'
CODIGO = [os.path.join(AQUI, f) for f in ('07_primeiro_estagio.py', '06_amostra.py', '05_estimadores.py', 'comum.py')]
ENDOGENAS = E.ENDOGENAS
INSTRUMENTOS = E.INSTRUMENTOS
CLUSTER = E.CLUSTER
CONTROLES = ['d_qualquer', 'log_populacao', 'urbanizacao', 'idhm']
FES_PACIENTE = [['faixa_idade'], ['sexo'], ['diag3']]
CHARLSON = 'charlson_pre_cat'
# design: (endogenous types, instruments, IV sample flag)
DESENHOS = {'3tipos': (ENDOGENAS, INSTRUMENTOS, 'amostra_iv'),
            '2tipos': (['tipo_' + t for t in A.ENDOGENOS2], ['z2_' + t for t in A.ENDOGENOS2], 'amostra_iv2')}
# name: (geographic fixed effect, covid years kept, Charlson category absorbed or None, design)
ESPECIFICACOES = {'principal': ('uf_ano', False, CHARLSON, '3tipos'),
                  'regiao_saude_ano': ('regiao_ano', False, CHARLSON, '3tipos'),
                  'com_covid': ('uf_ano', True, CHARLSON, '3tipos'), 'sem_charlson': ('uf_ano', False, None, '3tipos'),
                  'principal_2tipos': ('uf_ano', False, CHARLSON, '2tipos')}
AMOSTRAS = ('conjunta',) + tuple(A.sih.CONDICOES)
FORMAS_F = (('f_sw', 'wald'), ('f_sw_score', 'score'))
ESTIMATIVA_COLS = ['endogena', 'termo', 'valor', 'ep', 'p', 'n', 'clusters', 'sem_dado', 'singletons']
SAIDA_COLS = ['especificacao', 'amostra'] + ESTIMATIVA_COLS + ['nota']


def fes(especificacao):
    """Fixed effects of a specification: the geographic group, then the patient groups."""
    geo, _, charlson, _ = ESPECIFICACOES[especificacao]
    return [[geo]] + FES_PACIENTE + ([[charlson]] if charlson else [])


def desenho(especificacao):
    """(endogenous types, instruments, IV sample flag) of a specification's design."""
    return DESENHOS[ESPECIFICACOES[especificacao][3]]


def colunas(especificacao):
    """Columns a specification uses (condicao selects the samples)."""
    endogenas, instrumentos, _ = desenho(especificacao)
    return endogenas + instrumentos + CONTROLES + [CLUSTER] + [f[0] for f in fes(especificacao)] + ['condicao']


def inteiros(s):
    """Codes of a text or categorical column as nullable integers, missing kept missing. Fixed-effect and cluster
    columns go to comum as integers: grouping on a categorical column depends on pandas' `observed` default, which
    changed between pandas 2 and 3."""
    cod = pd.factorize(s)[0]
    return pd.Series(pd.arrays.IntegerArray(cod.astype('int32'), cod < 0), index=s.index, name=s.name)


def estimativas(P):
    """First-stage rows (columns ESTIMATIVA_COLS) from the matrices of comum.prepara (no outcome): per endogenous
    type, the coefficient, clustered standard error and p of each instrument, then the conditional F in the Wald and
    score forms.

    The types and the instruments are taken net of the controls once (comum._sem, Frisch-Waugh-Lovell) and reused.
    The OLS of a type on the instruments alone, on these data, has the coefficients and residuals of its regression
    on instruments and controls, and its clustered sandwich is that regression's block of the instruments; only the
    small-sample factor differs (K = k instead of k + m), and it is set to the full regression's. The F statistics
    are comum.f_condicional's on the same data (whose first step is this same partialling out), with the weight's
    factor set to its K (k + m in the Wald form, p - 1 + m in the score form): the same as 05_estimadores.f_sw and
    f_sw_score (tests/test_amostra.py).

    Consumes P: its matrices (views of one absorbed matrix) are taken out of it, so that the matrix is freed once
    the partialled-out types and instruments exist."""
    n, G, g = P['n'], P['G'], P['g']
    X, W, Z = P.pop('X'), P.pop('W'), P.pop('Z')
    p, k, m = X.shape[1], Z.shape[1], W.shape[1]
    T = C._sem(np.column_stack([X, Z]), W)
    del X, W, Z
    Xt, Zt = T[:, :p], T[:, p:]
    vazio = np.zeros((n, 0))
    extra = {'n': n, 'clusters': G, 'sem_dado': P['sem_dado'], 'singletons': P['singletons']}

    def fator(K):
        return G / (G - 1) * (n - 1) / (n - K)
    partes = []
    for j, x in enumerate(P['x']):
        b, V, _ = C.mqo2e(Xt[:, j], vazio, Zt, vazio, g)
        ep = np.sqrt(np.diag(V) * fator(k + m) / fator(k))
        partes.append(E._tabela(P['z'], b, ep, G, extra).rename(columns={'coef': 'valor'}).assign(endogena=x))
    for termo, forma in FORMAS_F:
        c = fator(k + m if forma == 'wald' else p - 1 + m)
        F = C.f_condicional(Xt, vazio, Zt, g, peso=lambda Zs, r, c=c: C.peso_cluster(Zs, r, g, c), forma=forma)
        partes.append(pd.DataFrame({'endogena': P['x'], 'termo': termo, 'valor': F, **extra}))
    out = pd.concat(partes, ignore_index=True)
    for c in ('ep', 'p'):
        out[c] = out[c].astype(float)
    return out[ESTIMATIVA_COLS]


def primeiro_estagio(d, fes, controles=CONTROLES, cluster=CLUSTER, endogenas=ENDOGENAS, instrumentos=INSTRUMENTOS):
    """First stage of the types `endogenas` (the three types by default) on the frame `d` (estimativas after
    comum.prepara). Text or categorical fixed-effect and cluster columns are turned into integer codes (inteiros)
    first."""
    grupos = [c for f in fes for c in f] + [cluster]
    texto = {c: inteiros(d[c]) for c in grupos if not pd.api.types.is_numeric_dtype(d[c])}
    if texto:
        d = d.assign(**texto)
    return estimativas(C.prepara(d, None, endogenas, instrumentos, controles, fes, cluster))


def _codigos(s, mapa):
    """Integer codes of the values of a block `s` in `mapa` (value -> code, grown with the new values, shared by the
    blocks); -1 where missing."""
    cod, valores = pd.factorize(s)
    novos = np.array([mapa.setdefault(v, len(mapa)) for v in valores], dtype=np.int32)
    return np.where(cod >= 0, novos[cod] if len(novos) else -1, -1).astype(np.int32)


AMOSTRAS_IV = ('amostra_iv', 'amostra_iv2')


def conta(raiz, bloco=A.BLOCO):
    """Rows of each IV sample (amostra_iv, amostra_iv2), by whether the covid years are kept: {flag: {False: without
    2020-2021, True: all years}}."""
    n = {f: {False: 0, True: 0} for f in AMOSTRAS_IV}
    with pd.read_csv(os.path.join(raiz, A.SAIDA), usecols=['covid'] + list(AMOSTRAS_IV), dtype=bool,
                     chunksize=bloco) as leitor:
        for b in leitor:
            covid = b['covid'].to_numpy()
            for f in AMOSTRAS_IV:
                iv = b[f].to_numpy()
                n[f][False] += int((iv & ~covid).sum())
                n[f][True] += int(iv.sum())
    return n


def le(raiz, especificacao, n=None, bloco=A.BLOCO):
    """Rows of the IV sample of the specification's design in its years, only the columns it uses (colunas):
    fixed-effect and cluster columns as nullable integer codes, condicao as a categorical. The file is read in blocks;
    each column is allocated once, for the `n` rows (conta, if not given), and filled block by block, so that no copy
    of the text and no pile of small arrays is held."""
    com_covid = ESPECIFICACOES[especificacao][1]
    flag = desenho(especificacao)[2]
    n = conta(raiz, bloco)[flag][com_covid] if n is None else n
    usadas = colunas(especificacao)
    grupos = [CLUSTER] + [g[0] for g in fes(especificacao)]
    mapas = {c: {} for c in grupos}
    condicoes = list(A.sih.CONDICOES)
    dados = {c: np.empty(n, dtype=np.int32 if c in grupos else np.int8 if c == 'condicao' else A.TIPOS_COLUNAS[c])
             for c in usadas}
    lidas = usadas + ['covid', flag]
    i = 0
    with pd.read_csv(os.path.join(raiz, A.SAIDA), usecols=lidas, dtype={c: A.TIPOS_COLUNAS[c] for c in lidas},
                     chunksize=bloco) as leitor:
        for b in leitor:
            m = b[flag].to_numpy() & (com_covid | ~b['covid'].to_numpy())
            k = int(m.sum())
            if i + k > n:
                raise RuntimeError('more IV rows than counted: the sample changed while it was read')
            for c in usadas:
                s = b[c][m]
                if c in grupos:
                    dados[c][i:i + k] = _codigos(s, mapas[c])
                elif c == 'condicao':
                    dados[c][i:i + k] = pd.Categorical(s, categories=condicoes).codes
                else:
                    dados[c][i:i + k] = s.to_numpy()
            i += k
    if i != n:
        raise RuntimeError('fewer IV rows than counted: the sample changed while it was read')
    for c in grupos:
        dados[c] = pd.arrays.IntegerArray(dados[c], dados[c] < 0)
    dados['condicao'] = pd.Categorical.from_codes(dados['condicao'], condicoes)
    return pd.DataFrame(dados, copy=False)


def caminho_bloco(pasta, nome, amostra):
    """Path of the part of a block (specification or path, sample)."""
    return os.path.join(pasta, '%s__%s.csv' % (nome, amostra))


def junta_blocos(pasta, blocos, colunas, destino):
    """The results file `destino` (columns `colunas`) from the parts of `blocos` ((name, sample), in order), written
    through a temporary file. Returns the frame."""
    out = pd.concat([pd.read_csv(caminho_bloco(pasta, n, a)) for n, a in blocos],
                    ignore_index=True).reindex(columns=colunas)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    A.grava_atomico(lambda t: out.to_csv(t, index=False, float_format='%.10g'), destino)
    return out


def principal(raiz=RAIZ):
    """Each specification is read on its own; the pooled sample is estimated last, and its frame is released once
    comum.prepara has built the matrices, so the largest sample is never held twice. Each block is written to its
    part when done; blocks already written are skipped (module docstring)."""
    pasta = A.pasta_partes(raiz, PARTES, CODIGO + [os.path.join(raiz, A.SAIDA)])
    print('parts: %s' % os.path.relpath(pasta, raiz), flush=True)
    n = None
    ordem = AMOSTRAS[1:] + AMOSTRAS[:1]
    for esp in ESPECIFICACOES:
        if all(os.path.exists(caminho_bloco(pasta, esp, am)) for am in ordem):
            print('%s: every block already written' % esp)
            continue
        endogenas, instrumentos, flag = desenho(esp)
        n = conta(raiz) if n is None else n
        f = le(raiz, esp, n[flag][ESPECIFICACOES[esp][1]])
        print('%s: IV sample of the years, %d admissions' % (esp, len(f)), flush=True)
        for am in ordem:
            destino = caminho_bloco(pasta, esp, am)
            if os.path.exists(destino):
                print('%s, %s: block already written' % (esp, am))
                f = None if am == 'conjunta' else f
                continue
            t0 = time.time()
            d = f if am == 'conjunta' else f[(f['condicao'] == am).to_numpy()]
            if am == 'conjunta':
                f = None
            try:
                P = C.prepara(d, None, endogenas, instrumentos, CONTROLES, fes(esp), CLUSTER)
                d = None
                r = estimativas(P)
            except (ValueError, np.linalg.LinAlgError, RuntimeError) as e:
                print('WARNING: %s, %s: %s' % (esp, am, e))
                r = pd.DataFrame({'nota': [str(e)]})
            d = P = None
            gc.collect()
            r = r.assign(especificacao=esp, amostra=am)
            A.grava_atomico(lambda t: r.to_csv(t, index=False), destino)
            if 'n' in r:
                tab = r[r['termo'].isin([t for t, _ in FORMAS_F])].pivot(index='endogena', columns='termo',
                                                                         values='valor')
                print('%s, %s: n %d, clusters %d, sem_dado %d, singletons %d (%.0f s)'
                      % (esp, am, r['n'].iloc[0], r['clusters'].iloc[0], r['sem_dado'].iloc[0],
                         r['singletons'].iloc[0], time.time() - t0))
                print('    ' + tab.round(2).to_string().replace('\n', '\n    '), flush=True)
        f = None
    destino = os.path.join(raiz, SAIDA)
    out = junta_blocos(pasta, [(e, a) for e in ESPECIFICACOES for a in AMOSTRAS], SAIDA_COLS, destino)
    pico = A.pico_memoria_mb()
    if pico is not None:
        print('peak memory: %.0f MB' % pico)
    print('written: %s (%d rows)' % (destino, len(out)))


def devolve_memoria(limiar=1 << 20):
    """glibc only (Linux): allocations of `limiar` bytes or more are mapped on their own, so that freeing them returns
    the memory to the system at once. Otherwise malloc raises this threshold as large arrays are freed (up to 32 MB)
    and keeps freed blocks below it in its heap: the resident memory then carries that garbage on top of the arrays
    in use (measured: 0.93-1.02 GB instead of 0.79 GB on the 1.9 million-row synthetic sample, pandas 3). No effect
    elsewhere; no result changes."""
    try:
        import ctypes
        ctypes.CDLL('libc.so.6').mallopt(-3, limiar)          # M_MMAP_THRESHOLD (malloc.h)
    except (OSError, AttributeError):
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', default=RAIZ)
    devolve_memoria()
    principal(ap.parse_args(argv).raiz)
    return 0


if __name__ == '__main__':
    sys.exit(main())
