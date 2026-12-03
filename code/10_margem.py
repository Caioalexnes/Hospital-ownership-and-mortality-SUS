"""Admission margin (PAP Check 12; no outcome is read): do the distance instruments change how many people are
admitted? Admissions of the analysis population per 1,000 residents, by residence municipality, condition and year
of the main years, are regressed for each condition on the three instruments, with the municipal controls and
state x year effects, each cell weighted by its population and clustered by residence municipality. An instrument
whose coefficient is significant at 5% flags that condition (`sinalizado`): its IV estimates may include selection
at admission, and the paper says so; nothing is dropped.

Reads data/derived/amostra.csv.gz (columns munic_res, condicao, ano only; every row is a population admission,
inside the IV sample or not), data/derived/distancias.csv.gz and data/derived/municipios.csv.gz, and writes
results/10_margem.csv, one row per condition and instrument:
  condicao, instrumento, coef, ep, p, n_celulas, celulas_total, celulas_sem_dado, singletons, clusters, sinalizado
  coef, ep: coefficient (admissions per 1,000 residents per unit of the instrument) and its standard error
      clustered by residence municipality; p from t with G-1 degrees of freedom (05_estimadores._tabela);
  celulas_total, celulas_sem_dado, singletons: cells of the condition in the main years, cells left out for a
      missing instrument, control or population, and cells left out as singletons of the fixed effects
      (celulas_total = n_celulas + celulas_sem_dado + singletons);
  n_celulas, clusters: cells (municipality-year) and municipalities used; a cell with a missing instrument,
      control or population is left out, and so are singletons of the fixed effects;
  sinalizado: p < 0.05.

Cells: every row of the distance table in a main year (2015-2019 and 2022-2025) and condition, `n` admissions of
the population (zero where there is none), `populacao` of the year, `por_mil` = 1000 n / populacao,
`log_populacao` (log of the year's population, as 06_amostra), `uf_ano`.

Usage (repository root): python code/10_margem.py [--raiz DIR]
"""
import argparse
import importlib
import os
import sys

import numpy as np
import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
RAIZ = os.path.normpath(os.path.join(AQUI, '..'))
import comum as C  # noqa: E402

A = importlib.import_module('06_amostra')
E = importlib.import_module('05_estimadores')

SAIDA = 'results/10_margem.csv'
INSTRUMENTOS = list(E.INSTRUMENTOS)
CONTROLES = ['d_qualquer', 'log_populacao', 'urbanizacao', 'idhm']
SAIDA_COLS = ['condicao', 'instrumento', 'coef', 'ep', 'p', 'n_celulas', 'celulas_total', 'celulas_sem_dado', 'singletons', 'clusters',
              'sinalizado']
ALFA = 0.05
ANOS = [a for a in A.ANOS if a not in A.ANOS_COVID]


def _codigo(s):
    """Municipality codes as integers (text or number), missing kept as NaN."""
    return pd.to_numeric(s, errors='coerce')


def celulas(amostra, distancias, municipios):
    """One row per municipality, condition and main year of the distance table: `n` admissions of the population
    (zero where there is none; every row of `amostra` counts), `populacao` (year), `por_mil`, the three
    instruments, `d_qualquer`, `log_populacao`, `urbanizacao`, `idhm`, `uf_ano`. Missing values are kept."""
    d = distancias[distancias['ano'].isin(ANOS)].copy()
    d['munic'] = _codigo(d['munic'])
    a = pd.DataFrame({'munic': _codigo(amostra['munic_res'].astype(object)),
                      'ano': amostra['ano'].to_numpy(), 'condicao': amostra['condicao'].astype(object).to_numpy()})
    n = a[a['ano'].isin(ANOS)].groupby(['munic', 'ano', 'condicao']).size().rename('n').reset_index()
    d['condicao'] = d['condicao'].astype(object)
    d = d.merge(n, on=['munic', 'ano', 'condicao'], how='left')
    d['n'] = d['n'].fillna(0).astype(int)
    m = municipios.copy()
    m['munic'] = _codigo(m['munic'])
    pop = m.melt(id_vars='munic', value_vars=['populacao_%d' % y for y in ANOS], value_name='populacao')
    pop['ano'] = pop.pop('variable').str[-4:].astype(int)
    d = d.merge(pop, on=['munic', 'ano'], how='left')
    d = d.merge(m[['munic', 'urbanizacao', 'idhm']], on='munic', how='left')
    d['populacao'] = d['populacao'].where(d['populacao'] > 0)
    d['por_mil'] = 1000.0 * d['n'] / d['populacao']
    d['log_populacao'] = np.log(d['populacao'])
    d['uf_ano'] = d['uf'].astype(str) + '_' + d['ano'].astype(str)
    cols = ['munic', 'uf', 'ano', 'condicao', 'n', 'populacao', 'por_mil'] + INSTRUMENTOS + CONTROLES + ['uf_ano']
    return d[cols].reset_index(drop=True)


def margem(cel):
    """Check 12: per condition, WLS of `por_mil` on the three instruments with the controls, absorbed `uf_ano`,
    weights `populacao`, clustered by municipality. One row per condition and instrument (SAIDA_COLS)."""
    linhas = []
    for cond in list(A.sih.CONDICOES):
        total = cel[cel['condicao'].astype(str) == cond]
        d = total
        usadas = ['por_mil', 'populacao', 'munic', 'uf_ano'] + INSTRUMENTOS + CONTROLES
        d = d.dropna(subset=usadas).reset_index(drop=True)
        r, ok = C.regressao(d, INSTRUMENTOS, [['uf_ano']], 'munic', d[CONTROLES], 'por_mil', 'populacao')
        G = ok['munic'].nunique()
        t = E._tabela(INSTRUMENTOS, r.params[INSTRUMENTOS], r.bse[INSTRUMENTOS], G, {})
        for _, f in t.iterrows():
            linhas.append({'condicao': cond, 'instrumento': f['termo'], 'coef': f['coef'], 'ep': f['ep'],
                           'p': f['p'], 'n_celulas': len(ok), 'celulas_total': len(total),
                           'celulas_sem_dado': len(total) - len(d), 'singletons': len(d) - len(ok), 'clusters': G, 'sinalizado': bool(f['p'] < ALFA)})
    return pd.DataFrame(linhas, columns=SAIDA_COLS)


def principal(raiz=RAIZ):
    amostra = A.le_amostra(os.path.join(raiz, A.SAIDA), colunas=['munic_res', 'condicao', 'ano'])
    dist = pd.read_csv(os.path.join(raiz, A.ARQ_DISTANCIAS))
    mun = pd.read_csv(os.path.join(raiz, A.ARQ_MUNICIPIOS))
    cel = celulas(amostra, dist, mun)
    out = margem(cel)
    destino = os.path.join(raiz, SAIDA)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    A.grava_atomico(lambda t: out.to_csv(t, index=False, float_format='%.10g'), destino)
    print(out.to_string(index=False))
    for c, f in out.groupby('condicao', sort=False):
        f = f.iloc[0]
        print('%s: %d cells, %d left out for missing data, %d singletons, %d used' % (
            c, f['celulas_total'], f['celulas_sem_dado'], f['singletons'], f['n_celulas']))
    print('flagged: %s' % (', '.join(sorted(out.loc[out['sinalizado'], 'condicao'].unique())) or 'none'))
    print('written: %s (%d rows)' % (destino, len(out)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', default=RAIZ)
    principal(ap.parse_args(argv).raiz)
    return 0


if __name__ == '__main__':
    sys.exit(main())
