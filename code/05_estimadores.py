"""Estimators of the effect of hospital ownership on in-hospital death, checked on simulated outcomes. No real data
and no outcome are read here.

Estimators (public hospitals are the reference; one coefficient per other type):
  ajuste  path 1, risk adjustment: linear probability model of death on the type dummies, patient controls and
          fixed effects (OLS, comum.regressao), errors clustered by residence municipality.
  iv      path 2, the main design: two-stage least squares (linear probability) with the three type dummies
          (tipo_filantropico, tipo_lucrativo, tipo_oss) endogenous and the three differential distances
          (z_<type> = distance to the nearest public hospital minus distance to the nearest hospital of the
          type) as instruments; controls (patient, d_qualquer, municipal covariates) and state x year fixed
          effects; errors clustered by residence municipality (comum.mqo2e).
  f_sw    the Sanderson-Windmeijer conditional F of each endogenous type, cluster-robust, Wald form: the
          minimum distance of the type's first stage from the span of the others', with the variance from the
          unrestricted first-stage residuals, over k - p + 1; with one endogenous regressor, the cluster-robust
          first-stage F. The statistic of the weak-instrument rule (comum.f_condicional).
  f_sw_score  the score form, reported as a check: the two-step Hansen J with the weight from the restricted
          2SLS residuals (Windmeijer 2024).
Fixed effects are absorbed (alternating projections). Rows with a missing value in a variable used are dropped
and counted (`sem_dado`), as are observations alone in a fixed-effect group (`singletons`). Inference: the
sandwich times G/(G-1) (N-1)/(N-K) and t with G-1 degrees of freedom (comum.py).

Toy geography (`geografia`): municipalities uniform on a square, split into vertical strips (states); hospitals of
each type uniform on the same square; the distance from each municipality to the nearest hospital of each type,
and the instruments, by municipality and year. Each municipality has a fixed number of patients per year.

Patients and outcomes (`pacientes`, drawn again in each replication):
  * age 18-95, sex, condition (iam, avc, ic, pneumonia);
  * a hidden severity: a patient is severe with probability PROP_GRAVE; the estimators never see it;
  * choice of hospital type: multinomial logit over the nearest hospital of each type, utility
    -distance/ESCALA_KM plus Gumbel noise, so that patients go to the nearest hospital most of the time; severe
    patients get SELECAO more utility for the public hospital (ambulances take the severe cases to the public
    reference hospital). A type listed in `ignora_distancia` is instead assigned with probability PROB_FIXA,
    whatever the distances (its instrument is then unrelated to it);
  * death: Bernoulli with a linear probability: taxa_base + the effect of the type + gravidade_oculta points if
    severe (centered at the mean severity) + age, sex, condition, municipal (urbanization, distance to any
    hospital) terms + a state-year shock + a municipality shock (the reason to cluster). A probability outside
    [0, 1] stops the simulation: clipping would change the true effects.
Hidden severity raises death and sends severe patients to public hospitals, so risk adjustment makes the private
types look better than they are (their coefficients are pushed down); the instruments are unrelated to severity,
so 2SLS recovers the effects.

Units: `efeitos` and `gravidade_oculta` are in percentage points of the death probability, and so are the
estimates and standard errors returned by `simulacao`; `iv`, `ajuste` and `f_sw` work in the units of the outcome
(0/1).

Usage (repository root): python code/05_estimadores.py
Output: results/05_simulacao.csv (one row per map, scenario and replication; every scenario runs on the same three
maps, MAPAS, whose seeds are a column).
"""
import os
import sys

import numpy as np
import pandas as pd
from scipy import stats
from scipy.spatial import cKDTree

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import comum as C  # noqa: E402

RAIZ = os.path.normpath(os.path.join(AQUI, '..'))
SAIDA = os.path.join(RAIZ, 'results', '05_simulacao.csv')

TODOS = ('publico', 'filantropico', 'lucrativo', 'oss')
TIPOS = TODOS[1:]                                          # endogenous; public is the reference
ENDOGENAS = [f'tipo_{t}' for t in TIPOS]
INSTRUMENTOS = [f'z_{t}' for t in TIPOS]
CONTROLES_PACIENTE = ['idade', 'sexo', 'condicao']
CONTROLES_IV = CONTROLES_PACIENTE + ['d_qualquer', 'urbanizacao']
FES_IV = [['uf_ano']]
FES_AJUSTE = [['munic_res'], ['uf_ano']]                   # toy stand-in for residence municipality and time
CLUSTER = 'munic_res'

# toy world
SEMENTE = 20261130
HOSPITAIS = {'publico': 40, 'filantropico': 30, 'lucrativo': 20, 'oss': 10}
CONDICOES = ('iam', 'avc', 'ic', 'pneumonia')
PROB_CONDICAO = (0.2, 0.3, 0.2, 0.3)
EFEITO_CONDICAO = {'iam': 0.02, 'avc': 0.03, 'ic': -0.02, 'pneumonia': -0.01}
TAXA_BASE = 0.12
PROP_GRAVE = 0.2
SELECAO = 1.5
ESCALA_KM = 10.0
PROB_FIXA = 0.10


# ------------------------------------------------------------------ estimators
def _tabela(termos, b, ep, G, extra):
    """One row per term: coefficient, clustered SE, 95% interval and p-value from t with G-1 degrees of freedom."""
    b, ep = np.asarray(b, dtype=float), np.asarray(ep, dtype=float)
    q = stats.t.ppf(0.975, G - 1)
    return pd.DataFrame({'termo': list(termos), 'coef': b, 'ep': ep, 'ic_inf': b - q * ep, 'ic_sup': b + q * ep,
                         'p': 2 * stats.t.sf(np.abs(b / ep), G - 1), **extra})


def ajuste(df, y='y', tipos=ENDOGENAS, controles=CONTROLES_PACIENTE, fes=FES_AJUSTE, cluster=CLUSTER):
    """Path 1: OLS of y on the type dummies `tipos`, the controls (column names; text columns become dummies)
    and the fixed effects `fes` (list of lists of columns), clustered by `cluster`. One row per type. The defaults
    are the toy specification of this module's simulation; a real run takes its specification from
    code/07_primeiro_estagio.py and code/08_poder.py (FES_AJUSTE: residence municipality, month of admission and
    the patient groups)."""
    tipos, controles = list(tipos), list(controles or [])
    d, fes, sem_dado = C.amostra(df, [y] + tipos + controles + [cluster], fes)
    r, ok = C.regressao(d, tipos, fes, cluster, C.controles_matriz(d, controles), y)
    perdidos = [t for t in tipos if t not in r.params.index]
    if perdidos:
        raise ValueError(f'absorbed by the fixed effects or collinear: {perdidos}')
    G = ok[cluster].nunique()
    return _tabela(tipos, r.params[tipos], r.bse[tipos], G,
                   {'n': len(ok), 'clusters': G, 'sem_dado': sem_dado, 'singletons': len(d) - len(ok)})


def iv(df, y='y', endogenas=ENDOGENAS, instrumentos=INSTRUMENTOS, controles=CONTROLES_IV, fes=FES_IV,
       cluster=CLUSTER):
    """Path 2: 2SLS of y on the endogenous type dummies with the excluded instruments, controls and absorbed fixed
    effects, clustered by `cluster` (comum.mqo2e). One row per endogenous type. The defaults are the toy
    specification of this module's simulation; a real run takes its specification from
    code/07_primeiro_estagio.py (ESPECIFICACOES and DESENHOS: endogenous types, instruments, CONTROLES and fes, three
    or two types)."""
    return _iv(C.prepara(df, y, endogenas, instrumentos, controles, fes, cluster))


def _iv(P):
    b, V, _ = C.mqo2e(P['y'], P['X'], P['W'], P['Z'], P['g'])
    p = len(P['x'])
    return _tabela(P['x'], b[:p], np.sqrt(np.diag(V)[:p]), P['G'],
                   {'n': P['n'], 'clusters': P['G'], 'sem_dado': P['sem_dado'], 'singletons': P['singletons']})


def f_sw(df, endogenas=ENDOGENAS, instrumentos=INSTRUMENTOS, controles=CONTROLES_IV, fes=FES_IV, cluster=CLUSTER):
    """Sanderson-Windmeijer conditional F of each endogenous regressor, cluster-robust, Wald form: the statistic of
    the weak-instrument rule (comum.f_condicional for the formula and the sources). Same sample rules as `iv`,
    without an outcome."""
    return _f_sw(C.prepara(df, None, endogenas, instrumentos, controles, fes, cluster))


def f_sw_score(df, endogenas=ENDOGENAS, instrumentos=INSTRUMENTOS, controles=CONTROLES_IV, fes=FES_IV,
               cluster=CLUSTER):
    """The score form of the same statistic (two-step Hansen J with the weight from the restricted 2SLS residuals,
    Windmeijer 2024), reported as a check; comum.f_condicional."""
    return _f_sw(C.prepara(df, None, endogenas, instrumentos, controles, fes, cluster), forma='score')


def _f_sw(P, forma='wald'):
    return dict(zip(P['x'], C.f_condicional(P['X'], P['W'], P['Z'], P['g'], forma=forma)))


# ------------------------------------------------------------------ toy geography and patients
def geografia(rng, municipios=300, ufs=5, anos=(2018, 2019), pacientes=40000, lado_km=600.0, hospitais=None):
    """Toy map: `municipios` points uniform on a square of side `lado_km`, states = `ufs` vertical strips, health
    regions = four horizontal bands within each state; hospitals of each type (counts in `hospitais`, default
    HOSPITAIS) uniform on the square, the same in every year. One row per municipality and year: munic_res, uf,
    ano, uf_ano, regiao_saude, urbanizacao, d_<type> (km to the nearest hospital of the type), d_qualquer,
    z_<type> = d_publico - d_<type>, and n_pacientes (`pacientes` split by a log-normal municipality size)."""
    hospitais = HOSPITAIS if hospitais is None else hospitais
    xy = rng.uniform(0, lado_km, (municipios, 2))
    uf = 11 + np.minimum((xy[:, 0] / lado_km * ufs).astype(int), ufs - 1)
    faixa = np.minimum((xy[:, 1] / lado_km * 4).astype(int), 3)
    m = pd.DataFrame({'munic_res': [f'{u}{i:04d}' for u, i in zip(uf, range(municipios))],
                      'uf': uf.astype(str), 'regiao_saude': [f'{u}{f:03d}' for u, f in zip(uf, faixa)],
                      'urbanizacao': rng.uniform(0, 1, municipios)})
    for t in TODOS:
        m[f'd_{t}'] = cKDTree(rng.uniform(0, lado_km, (hospitais[t], 2))).query(xy)[0]
    m['d_qualquer'] = m[[f'd_{t}' for t in TODOS]].min(axis=1)
    for t in TIPOS:
        m[f'z_{t}'] = m.d_publico - m[f'd_{t}']
    tamanho = rng.lognormal(0, 1, municipios)
    g = pd.concat([m.assign(ano=a) for a in anos], ignore_index=True)
    g['uf_ano'] = g.uf + '_' + g.ano.astype(str)
    g['n_pacientes'] = rng.multinomial(pacientes, np.tile(tamanho, len(anos)) / (tamanho.sum() * len(anos)))
    return g


def _pontos(efeitos):
    """True effects by type, in points (missing types are 0)."""
    efeitos = dict(efeitos or {})
    erro = set(efeitos) - set(TIPOS)
    if erro:
        raise ValueError(f'unknown types in efeitos: {sorted(erro)}')
    return {t: float(efeitos.get(t, 0.0)) for t in TIPOS}


def pacientes(geo, rng, efeitos, gravidade_oculta, ignora_distancia=(), taxa_base=TAXA_BASE,
              prop_grave=PROP_GRAVE, selecao=SELECAO, escala_km=ESCALA_KM, prob_fixa=PROB_FIXA):
    """Patients of one replication on the map `geo` (see the module docstring): controls, hospital type (`tipo`
    and the dummies tipo_<type>) and the death indicator `y`. `efeitos` and `gravidade_oculta` in points."""
    tau = _pontos(efeitos)
    if not set(ignora_distancia) <= set(TIPOS):
        raise ValueError(f'ignora_distancia must list types among {TIPOS}')
    linha = np.repeat(np.arange(len(geo)), geo.n_pacientes.to_numpy())    # map row of each patient
    d = geo.drop(columns='n_pacientes').iloc[linha].reset_index(drop=True)
    n = len(d)
    idade = rng.integers(18, 96, n)
    homem = rng.uniform(size=n) < 0.5
    cond = rng.choice(len(CONDICOES), n, p=PROB_CONDICAO)
    d['idade'] = idade
    d['sexo'] = pd.Categorical.from_codes(homem.astype(int), ['F', 'M'])
    d['condicao'] = pd.Categorical.from_codes(cond, CONDICOES)
    grave = rng.uniform(size=n) < prop_grave

    dist = geo[[f'd_{t}' for t in TODOS]].to_numpy()[linha]
    U = -dist / escala_km + rng.gumbel(size=(n, len(TODOS)))
    U[:, 0] += selecao * grave
    fixo = rng.uniform(size=n)
    for t in ignora_distancia:
        U[:, TODOS.index(t)] = -np.inf
    escolha = U.argmax(axis=1)
    for i, t in enumerate(ignora_distancia):
        escolha[(fixo >= i * prob_fixa) & (fixo < (i + 1) * prob_fixa)] = TODOS.index(t)
    d['tipo'] = pd.Categorical.from_codes(escolha, TODOS)
    efeito = np.zeros(n)
    for t in TIPOS:
        D = (escolha == TODOS.index(t)).astype(float)
        d[f'tipo_{t}'] = D
        efeito += tau[t] / 100 * D

    cod_ufano, ufanos = pd.factorize(geo.uf_ano)
    cod_munic, munics = pd.factorize(geo.munic_res)
    choque = (rng.uniform(-0.01, 0.01, len(ufanos))[cod_ufano]
              + rng.uniform(-0.015, 0.015, len(munics))[cod_munic])          # state-year and municipality
    m = geo[['urbanizacao', 'd_qualquer']].to_numpy()[linha]
    p = (taxa_base + efeito + gravidade_oculta / 100 * (grave - prop_grave)
         + 0.0004 * (idade - 60) + np.array([EFEITO_CONDICAO[c] for c in CONDICOES])[cond] + 0.005 * homem
         - 0.01 * (m[:, 0] - 0.5) + 0.0001 * m[:, 1] + choque[linha])
    if p.min() < 0 or p.max() > 1:
        raise ValueError(f'death probability outside [0, 1] ({p.min():.3f} to {p.max():.3f}): the parameters do '
                         'not fit a linear probability model')
    d['y'] = (rng.uniform(size=n) < p).astype(float)
    return d


# ------------------------------------------------------------------ simulation
ESTIMADORES = ('iv', 'ajuste', 'f_sw')
MAPAS = (20261130, 20261131, 20261132)                    # seeds of the toy maps of the results and tests


def mapa(semente_mapa, **opcoes_mapa):
    """The toy map of a seed: geografia with a generator of its own, so that a seed always gives the same map."""
    return geografia(np.random.default_rng(semente_mapa), **opcoes_mapa)


def simulacao(reps, efeitos, gravidade_oculta, semente=SEMENTE, semente_mapa=MAPAS[0], taxa_base=TAXA_BASE,
              ignora_distancia=(), estimadores=ESTIMADORES, **opcoes_mapa):
    """`reps` replications on the toy map of `semente_mapa` (`opcoes_mapa` go to geografia); patients, choices and
    deaths are drawn again in each replication from `semente`, and the estimators listed in `estimadores` (default
    all) run with their default specifications. One row per replication, in points: semente_mapa, semente, rep,
    iv_<type>, iv_<type>_ep, iv_<type>_p, iv_<type>_cobre (the 95% interval covers the true effect), the same for
    ajuste, f_sw_<type> (Wald form, the rule's) and f_sw_score_<type> (score form), efeito_<type> (true), n and
    clusters (of iv), taxa_morte (simulated death rate, %)."""
    tau = _pontos(efeitos)
    if not set(estimadores) <= set(ESTIMADORES):
        raise ValueError(f'estimadores must be among {ESTIMADORES}')
    geo = mapa(semente_mapa, **opcoes_mapa)
    rng = np.random.default_rng(semente)
    linhas = []
    for r in range(reps):
        d = pacientes(geo, rng, tau, gravidade_oculta, ignora_distancia, taxa_base)
        linha = {'semente_mapa': semente_mapa, 'semente': semente, 'rep': r, 'taxa_morte': 100 * d.y.mean()}
        tabelas = []
        if 'iv' in estimadores or 'f_sw' in estimadores:
            P = C.prepara(d, 'y', ENDOGENAS, INSTRUMENTOS, CONTROLES_IV, FES_IV, CLUSTER)
            linha.update(n=P['n'], clusters=P['G'])
        if 'iv' in estimadores:
            tabelas.append(('iv', _iv(P)))
        if 'ajuste' in estimadores:
            tabelas.append(('ajuste', ajuste(d)))
        for nome, tab in tabelas:
            tab = tab.set_index('termo')
            for t in TIPOS:
                c = tab.loc[f'tipo_{t}']
                linha[f'{nome}_{t}'] = 100 * c.coef
                linha[f'{nome}_{t}_ep'] = 100 * c.ep
                linha[f'{nome}_{t}_p'] = c.p
                linha[f'{nome}_{t}_cobre'] = bool(100 * c.ic_inf <= tau[t] <= 100 * c.ic_sup)
        if 'f_sw' in estimadores:
            for forma, nome in (('wald', 'f_sw'), ('score', 'f_sw_score')):
                for k, v in _f_sw(P, forma).items():
                    linha[f'{nome}_{k[len("tipo_"):]}'] = v
        for t in TIPOS:
            linha[f'efeito_{t}'] = tau[t]
        linhas.append(linha)
    return pd.DataFrame(linhas)


CENARIOS = {                     # name: (effects in points, hidden severity, reps per map, types unrelated to distance)
    'efeitos': ({'filantropico': -2.0, 'lucrativo': 1.0}, 10.0, 300, ()),
    'nulo': ({}, 10.0, 500, ()),
    'sem_gravidade': ({'filantropico': -2.0, 'lucrativo': 1.0}, 0.0, 200, ()),
    'oss_sem_relacao': ({'filantropico': -2.0, 'lucrativo': 1.0}, 10.0, 50, ('oss',)),
}


def clusters_efetivos(d):
    """Diagnostic of the clustered t test of `iv`: for each endogenous type, the number of residence municipalities
    that carry the identification of its 2SLS coefficient, 1 / sum_g w_g^2, where w_g is municipality g's share of
    sum_i r_i^2 and r is the type's first-stage fitted value net of the other types' fitted values and the controls
    (the 2SLS coefficient is sum r y / sum r x). The fewer they are, the more a few municipalities dominate the
    clustered sandwich, and the more it understates the variance."""
    P = C.prepara(d, None, ENDOGENAS, INSTRUMENTOS, CONTROLES_IV, FES_IV, CLUSTER)
    X, W, Z, g = P['X'], P['W'], P['Z'], P['g']
    I = np.column_stack([Z, W])
    Xh = I @ np.linalg.lstsq(I, X, rcond=None)[0]
    out = {}
    for j, nome in enumerate(P['x']):
        R = np.column_stack([np.delete(Xh, j, axis=1), W])
        r = Xh[:, j] - R @ np.linalg.lstsq(R, Xh[:, j], rcond=None)[0]
        w = np.asarray(C._somas(g, (r ** 2)[:, None])).ravel()
        out[nome] = float(1 / ((w / w.sum()) ** 2).sum())
    return out


def resumo(s):
    """Per map, scenario and type: median and mean of each estimator, s.d. of iv over its mean standard error,
    coverage, rejection of zero at 5%, the median and minimum conditional F (Wald form) and the median of the
    score form."""
    linhas = []
    for (mp, cen), g in s.groupby(['semente_mapa', 'cenario'], sort=False):
        for t in TIPOS:
            linhas.append({'mapa': mp, 'cenario': cen, 'tipo': t, 'efeito': g[f'efeito_{t}'].iloc[0],
                           'iv_mediana': g[f'iv_{t}'].median(), 'iv_media': g[f'iv_{t}'].mean(),
                           'iv_ep_mc_media': g[f'iv_{t}'].std() / np.sqrt(len(g)),
                           'iv_dp_ep': g[f'iv_{t}'].std() / g[f'iv_{t}_ep'].mean(),
                           'iv_cobre': g[f'iv_{t}_cobre'].mean(), 'iv_rejeita_0': (g[f'iv_{t}_p'] < 0.05).mean(),
                           'ajuste_mediana': g[f'ajuste_{t}'].median(), 'ajuste_cobre': g[f'ajuste_{t}_cobre'].mean(),
                           'f_sw_mediana': g[f'f_sw_{t}'].median(), 'f_sw_min': g[f'f_sw_{t}'].min(),
                           'f_score_mediana': g[f'f_sw_score_{t}'].median()})
    return pd.DataFrame(linhas)


def main():
    """Every scenario on the same maps (MAPAS), so that scenarios differ only in what they set."""
    partes = []
    for i, sm in enumerate(MAPAS):
        for j, (cen, (ef, grav, reps, ignora)) in enumerate(CENARIOS.items()):
            partes.append(simulacao(reps, ef, grav, semente=SEMENTE + 100 * i + 10 * j, semente_mapa=sm,
                                    ignora_distancia=ignora).assign(cenario=cen))
    s = pd.concat(partes, ignore_index=True)
    s = s[['cenario'] + [c for c in s.columns if c != 'cenario']]
    os.makedirs(os.path.dirname(SAIDA), exist_ok=True)
    s.to_csv(SAIDA, index=False, float_format='%.8g')
    with pd.option_context('display.width', 250, 'display.max_columns', 30):
        print(resumo(s).round(3).to_string(index=False))
    print('effective clusters of each type (one draw of patients per map, null effects):')
    for sm in MAPAS:
        ef = clusters_efetivos(pacientes(mapa(sm), np.random.default_rng(sm + 1), {}, 10.0))
        print(f'  map {sm}: ' + ', '.join(f'{k[len("tipo_"):]} {v:.0f}' for k, v in ef.items()) + ' of 300')
    print(f'wrote {os.path.relpath(SAIDA, RAIZ)} ({len(s)} rows)')


if __name__ == '__main__':
    main()
