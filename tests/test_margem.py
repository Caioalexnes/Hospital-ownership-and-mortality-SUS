"""Tests of code/10_margem.py: the admission margin (PAP Check 12)."""
import importlib
import os

import numpy as np
import pandas as pd

M = importlib.import_module('10_margem')

CONDS = ['iam', 'avc', 'ic', 'pneumonia']
ANOS = [2015, 2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025]


def _tabelas(n_mun=120, semente=2, efeito=None, popfixa=None):
    """Synthetic distances, municipalities and admissions. `efeito`: instrument -> true slope of por_mil."""
    rng = np.random.default_rng(semente)
    mun = [100000 + i for i in range(n_mun)]
    uf = {m: ('GO' if i % 2 else 'MG') for i, m in enumerate(mun)}
    pop = {m: float(rng.integers(20000, 200000)) if popfixa is None else popfixa for m in mun}
    mdf = pd.DataFrame({'munic': mun, 'uf': [uf[m] for m in mun], 'urbanizacao': rng.uniform(.3, 1, n_mun),
                        'idhm': rng.uniform(.5, .85, n_mun)})
    for a in range(2015, 2026):
        mdf['populacao_%d' % a] = [pop[m] for m in mun]
    linhas = []
    for m in mun:
        for a in ANOS:
            for c in CONDS:
                linhas.append({'munic': m, 'uf': uf[m], 'ano': a, 'condicao': c, 'd_qualquer': rng.uniform(5, 60),
                               'z_filantropico': rng.normal(), 'z_lucrativo': rng.normal(), 'z_oss': rng.normal()})
    dist = pd.DataFrame(linhas)
    efeito = efeito or {}
    taxa = 2 + sum(b * dist[z] for z, b in efeito.items()) + rng.normal(0, .05, len(dist))
    cont = np.maximum(np.round(taxa * dist['munic'].map(pop) / 1000), 0).astype(int)
    linhas = [(m, a, c) for m, a, c, k in zip(dist['munic'], dist['ano'], dist['condicao'], cont) for _ in range(k)]
    am = pd.DataFrame(linhas, columns=['munic_res', 'ano', 'condicao'])
    am['munic_res'] = am['munic_res'].astype(str)
    return am, dist, mdf


def test_cells_zero_filled():
    """A municipality-condition-year with no admission has n == 0 and stays; 2020-2021 are out."""
    am = pd.DataFrame({'munic_res': ['100000', '100000'], 'ano': [2015, 2020], 'condicao': ['iam', 'iam']})
    dist = pd.DataFrame({'munic': [100000] * 3, 'uf': ['GO'] * 3, 'ano': [2015, 2016, 2020], 'condicao': ['iam'] * 3,
                         'd_qualquer': 10.0, 'z_filantropico': 1.0, 'z_lucrativo': 1.0, 'z_oss': 1.0})
    mun = pd.DataFrame({'munic': [100000], 'uf': ['GO'], 'urbanizacao': .5, 'idhm': .7,
                        **{'populacao_%d' % a: 1000.0 for a in range(2015, 2026)}})
    c = M.celulas(am, dist, mun).set_index('ano')
    assert sorted(c.index) == [2015, 2016]
    assert c.loc[2015, 'n'] == 1 and c.loc[2016, 'n'] == 0
    assert c.loc[2015, 'por_mil'] == 1.0 and c.loc[2016, 'por_mil'] == 0.0
    assert c.loc[2016, 'uf_ano'] == 'GO_2016'
    assert np.isclose(c.loc[2015, 'log_populacao'], np.log(1000))


def test_margin_recovers_slope():
    am, dist, mun = _tabelas(efeito={'z_filantropico': 0.5})
    out = M.margem(M.celulas(am, dist, mun))
    assert list(out.columns) == M.SAIDA_COLS and len(out) == 12
    f = out[out['instrumento'] == 'z_filantropico']
    assert (abs(f['coef'] - 0.5) < 0.05).all()
    assert (out[out['instrumento'] != 'z_filantropico']['coef'].abs() < 0.05).all()
    assert out.loc[out['sinalizado'], 'instrumento'].eq('z_filantropico').all()
    assert out.loc[out['instrumento'] == 'z_filantropico', 'sinalizado'].all()
    assert (out['n_celulas'] == 120 * 9).all() and (out['clusters'] == 120).all()


def test_weights_are_population():
    """Two municipalities' rates differ in the slope; the larger population dominates the fit."""
    am, dist, mun = _tabelas(n_mun=40, semente=2)
    cel = M.celulas(am, dist, mun)
    cel = cel[cel['condicao'] == 'iam'].copy()
    big = cel['munic'] < 100020
    cel['populacao'] = np.where(big, 1e7, 1.0)
    cel['por_mil'] = np.where(big, 1.0 + 3 * cel['z_oss'], 1.0 - 3 * cel['z_oss'])
    cel['condicao'] = 'iam'
    out = M.margem(pd.concat([cel.assign(condicao=c) for c in CONDS]))
    b = out[(out['condicao'] == 'iam') & (out['instrumento'] == 'z_oss')]['coef'].iloc[0]
    assert abs(b - 3) < 0.01


def test_missing_cells_left_out_and_counted():
    am, dist, mun = _tabelas(n_mun=60, semente=3)
    dist.loc[dist.index[:20], 'z_oss'] = np.nan
    out = M.margem(M.celulas(am, dist, mun))
    assert (out['celulas_total'] == 540).all() and (out['celulas_sem_dado'] == 5).all()
    assert (out['singletons'] == 0).all() and (out['n_celulas'] == 535).all()
    assert len(out) == 12


def test_p_uses_t_with_g_minus_1():
    from scipy import stats
    am, dist, mun = _tabelas(n_mun=30, semente=4, efeito={'z_oss': 0.2})
    o = M.margem(M.celulas(am, dist, mun)).iloc[0]
    assert np.isclose(o['p'], 2 * stats.t.sf(abs(o['coef'] / o['ep']), o['clusters'] - 1))


def test_main_writes_file(tmp_path):
    am, dist, mun = _tabelas(n_mun=40, semente=5)
    os.makedirs(tmp_path / 'data' / 'derived')
    am.to_csv(tmp_path / 'data' / 'derived' / 'amostra.csv.gz', index=False)
    dist.to_csv(tmp_path / 'data' / 'derived' / 'distancias.csv.gz', index=False)
    mun.to_csv(tmp_path / 'data' / 'derived' / 'municipios.csv.gz', index=False)
    assert M.main(['--raiz', str(tmp_path)]) == 0
    out = pd.read_csv(tmp_path / 'results' / '10_margem.csv')
    assert list(out.columns) == M.SAIDA_COLS and len(out) == 12
