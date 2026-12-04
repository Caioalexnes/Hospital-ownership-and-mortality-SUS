"""Tests of code/11_estimacao.py: outcomes, the one-to-one join, Holm, failed cells and the registered estimates end to
end, on synthetic files only (no real outcome exists in this repository; every desfechos file below is written in a
temporary directory)."""
import contextlib
import datetime
import glob
import hashlib
import importlib
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys

import numpy as np
import pandas as pd
import pytest

A = importlib.import_module('06_amostra')
E = importlib.import_module('05_estimadores')
PE = importlib.import_module('07_primeiro_estagio')
S = importlib.import_module('especificacoes')
W = importlib.import_module('wre')
M = importlib.import_module('11_estimacao')
sih = A.sih

DESFECHOS = ('morte', 'transferencia', 'dias', 'morte_ou_transferencia')
ROTULOS = ('minimo6', 'minimo24', 'com_eletivas', 'so_contratos', 'sem_duvida', 'continuo')
B_TESTE = 99
SELADO = re.compile(r'desfechos_\d{4}\.csv\.gz')        # the sealed outcome files (not the count parts)


def _bytes(caminho):
    with open(caminho, 'rb') as f:
        return f.read()


# ------------------------------------------------------------------ outcomes
def test_outcome_codes():
    d = pd.DataFrame({
        'morte': ['1', '1.0', '0', '2', '', ' 1 ', '0.0', '0', '1', None],
        'cobranca': ['31', ' 31', 31, '41', '', '12', 'x1', '1', '', '31'],
        'dias_perm': ['3', '-1', '0', '2.5', '', ' 7', 'abc', 'inf', '4', '5'],
    }, index=[10, 11, 12, 13, 14, 15, 16, 17, 18, 19])
    o = M.desfechos(d)
    assert list(o.columns) == list(DESFECHOS) and list(o.index) == list(d.index)
    nan = np.nan
    np.testing.assert_array_equal(o['morte'], [100, 100, 0, nan, nan, 100, 0, 0, 100, nan])
    # COBRANCA zero-padded to two characters ('1' -> '01', a valid code that is not a transfer); non-digits invalid
    np.testing.assert_array_equal(o['transferencia'], [100, 100, 100, 0, nan, 0, nan, 0, nan, 100])
    np.testing.assert_array_equal(o['dias'], [3, nan, 0, 2.5, nan, 7, nan, nan, 4, 5])
    # the joint outcome is NaN if either part is, unless the other part already makes it 100 (ruling of 03/12/2026:
    # 100 if either is 100, 0 if both are 0)
    np.testing.assert_array_equal(o['morte_ou_transferencia'], [100, 100, 100, nan, nan, 100, nan, 0, 100, 100])
    assert all(o[c].dtype == np.float64 for c in DESFECHOS)
    # numbers as read by a careless reader give the same outcomes
    num = M.desfechos(pd.DataFrame({'morte': [1.0, 0.0, 1], 'cobranca': [31, 41, 12], 'dias_perm': [2.0, 0, 1]}))
    np.testing.assert_array_equal(num['morte'], [100, 0, 100])
    np.testing.assert_array_equal(num['transferencia'], [100, 0, 0])


def test_holm():
    np.testing.assert_allclose(M.holm(pd.Series([0.01, 0.04])), [0.02, 0.04])
    np.testing.assert_allclose(M.holm(pd.Series([0.04, 0.01])), [0.04, 0.02])
    # a NaN member counts as p = 1: the family keeps its size
    np.testing.assert_allclose(M.holm(pd.Series([0.01, np.nan])), [0.02, 1.0])
    np.testing.assert_allclose(M.holm(pd.Series([0.01, 0.02, 0.03, 0.04])), [0.04, 0.06, 0.06, 0.06])
    # monotone, capped at 1, index kept
    r = M.holm(pd.Series([0.5, 0.3, 0.9], index=['a', 'b', 'c']))
    assert list(r.index) == ['a', 'b', 'c']
    np.testing.assert_allclose(r, [1.0, 0.9, 1.0])


def test_holm_family_with_failed_member():
    """A member of a family whose estimate failed enters Holm with p = 1 and its row says so; rows outside the
    families have no family and no p_holm."""
    fam = S.familias()
    linhas = []
    for nome, membros in fam.items():
        for i, m in enumerate(membros):
            linhas.append(dict(zip(M.CHAVE, m), p=0.001 * (i + 1), nota=np.nan))
    linhas.append(dict(zip(M.CHAVE, ('iv', 'principal', 'morte', 'conjunta', 'oss')), p=0.001, nota=np.nan))
    tab = pd.DataFrame(linhas)
    tab['nota'] = tab['nota'].astype(object)
    falha =(tab['especificacao'] == 'principal') & (tab['desfecho'] == 'morte') & (tab['amostra'] == 'ic') & \
        (tab['contraste'] == 'filantropico')
    tab.loc[falha, 'p'] = np.nan
    tab.loc[falha, 'nota'] = 'absorbed by the fixed effects or collinear with each other'
    r = M.familias_holm(tab)
    assert r['familia'].iloc[-1] is None or pd.isna(r['familia'].iloc[-1])
    assert np.isnan(r['p_holm'].iloc[-1])
    cond = r[r['familia'] == 'condicao_filantropico']
    assert len(cond) == 4
    np.testing.assert_allclose(cond['p_holm'], M.holm(cond['p']))
    assert cond.loc[falha[cond.index], 'p_holm'].iloc[0] == 1.0
    nota = r.loc[falha, 'nota'].iloc[0]
    assert nota.startswith('absorbed') and 'p = 1' in nota and 'condicao_filantropico' in nota
    assert r.loc[~falha, 'nota'].isna().all()
    prim = r[r['familia'] == 'primaria']
    np.testing.assert_allclose(prim['p_holm'], [0.002, 0.002])
    # a member missing from the table is an error, not a smaller family
    with pytest.raises(ValueError, match='primaria'):
        M.familias_holm(tab[~((tab['especificacao'] == 'principal') & (tab['amostra'] == 'conjunta')
                              & (tab['desfecho'] == 'morte') & (tab['contraste'] == 'lucrativo'))])


# ------------------------------------------------------------------ join
def escreve_desfechos(raiz, por_ano):
    """desfechos_<ano>.csv.gz for every processing year 2015-2026 (01_sih's columns, text): the frames of `por_ano`,
    the other years empty."""
    for a in M.ANOS_DESFECHOS:
        d = por_ano.get(a, pd.DataFrame(columns=['id_aih'] + sih.DESFECHO_COLS))
        sih.grava_csv(d.reindex(columns=['id_aih'] + sih.DESFECHO_COLS).fillna(''),
                      os.path.join(raiz, M.ARQ_DESFECHOS % a))


def _desf(ids, morte, cobranca, dias):
    n = len(ids)
    return pd.DataFrame({'id_aih': ids, 'morte': morte, 'cobranca': cobranca, 'dias_perm': dias,
                         'dt_saida': ['20180110'] * n, 'uti_dias': ['0'] * n, 'val_tot': ['100.00'] * n})


def test_join_one_to_one(tmp_path):
    raiz = str(tmp_path)
    a = _desf(['2018000000001', '2018000000002', '2018000000003'], ['0', '1', '0'], ['12', '41', ''], ['3', '5', '2'])
    b = _desf(['2019000000001', '2018000000002'], ['0', '0'], ['31', '12'], ['1', '1'])
    escreve_desfechos(raiz, {2018: a, 2019: b})
    with pytest.raises(ValueError, match='2018000000002'):            # repeated across years
        M.le_desfechos(raiz)
    escreve_desfechos(raiz, {2018: pd.concat([a, a.iloc[[0]]]), 2019: b.iloc[[0]]})
    with pytest.raises(ValueError, match='2018000000001'):            # repeated within a year
        M.le_desfechos(raiz)
    os.remove(os.path.join(raiz, M.ARQ_DESFECHOS % 2023))
    with pytest.raises(FileNotFoundError, match='desfechos_2023'):
        M.le_desfechos(raiz)

    escreve_desfechos(raiz, {2018: a, 2019: b.iloc[[0]]})
    D, contas = M.le_desfechos(raiz)
    assert list(contas.columns) == M.DESFECHOS_COLS
    arq = contas[contas['fonte'] == 'desfechos'].set_index(['ano', 'desfecho'])
    assert len(arq) == len(M.ANOS_DESFECHOS) * 4
    assert arq.loc[(2018, 'morte'), 'linhas'] == 3 and arq.loc[(2018, 'morte'), 'validos'] == 3
    assert arq.loc[(2018, 'transferencia'), 'invalidos'] == 1 and arq.loc[(2017, 'dias'), 'linhas'] == 0

    # the sample: an admission with no outcome row, one with an invalid COBRANCA only
    ids = np.array([2018000000002, 2018000000003, 2018000000004, 2019000000001], dtype=np.int64)
    ano = np.array([2018, 2018, 2018, 2019], dtype=np.int16)
    J, tem, disc = M.junta(ids, D)
    assert tem.tolist() == [True, True, False, True]
    np.testing.assert_array_equal(J['morte'], [100, 0, np.nan, 0])
    np.testing.assert_array_equal(J['transferencia'], [0, np.nan, np.nan, 100])   # left out of that outcome only
    np.testing.assert_array_equal(J['dias'], [5, 2, np.nan, 1])
    np.testing.assert_array_equal(J['morte_ou_transferencia'], [100, np.nan, np.nan, 100])
    c = M.conta_juncao('amostra', ano, J, tem, disc).set_index(['ano', 'desfecho'])
    assert c.loc[(2018, 'morte'), ['linhas', 'validos', 'invalidos', 'sem_linha']].tolist() == [3, 2, 0, 1]
    assert c.loc[(2018, 'transferencia'), ['linhas', 'validos', 'invalidos', 'sem_linha']].tolist() == [3, 1, 1, 1]
    assert c.loc[(2019, 'dias'), ['linhas', 'validos', 'invalidos', 'sem_linha']].tolist() == [1, 1, 0, 0]
    # a repeated admission in the sample is an error too
    with pytest.raises(ValueError, match='2018000000002'):
        M.junta(np.array([2018000000002, 2018000000002], dtype=np.int64), D)


def test_death_and_discharge_codes_counted():
    """MORTE 1 with COBRANCA outside 41-43, and COBRANCA 41-43 with MORTE 0, are counted (information only)."""
    d = _desf(['1', '2', '3', '4', '5'], ['1', '1', '0', '0', '1'], ['41', '12', '42', '31', '43'], ['1'] * 5)
    o, disc = M._desfechos(d)
    assert disc.tolist() == [0, 1, 2, 0, 0]
    pd.testing.assert_frame_equal(o, M.desfechos(d))


# ------------------------------------------------------------------ synthetic world
def mundo(semente=21, municipios=150, ufs=3, anos=(2019, 2020, 2022), pacientes=36000, efeito=2.0):
    """The toy world of 05_estimadores (map and patients, with the hidden severity) written as a sample with every
    column the specifications use, and its outcomes: death from the toy model, with a true effect of `efeito`
    points for nonprofit hospitals and none for the others; transfer and length of stay unrelated to the type.
    Outcome codes in several spellings, a few invalid values, a few COBRANCA codes outside SAIDAPERM.CNV ('99', and
    '0', which is '00') and outcome rows of admissions outside the sample; every admission of the sample has an
    outcome row. Returns (sample frame, {processing year: desfechos frame})."""
    geo = E.mapa(semente, municipios=municipios, ufs=ufs, anos=anos, pacientes=pacientes)
    rng = np.random.default_rng(semente + 1)
    d = E.pacientes(geo, rng, {'filantropico': efeito}, 10.0)
    n = len(d)
    d['id_aih'] = ['%d%09d' % (a, i) for i, a in enumerate(d['ano'])]
    mun = geo['munic_res'].unique()
    capitais = set(geo.groupby('uf')['munic_res'].first())
    outro = rng.choice(mun, n)
    d['munic_mov'] = np.where(rng.uniform(size=n) < 0.5, d['munic_res'], outro)
    d['capital'] = d['munic_res'].isin(capitais)
    d['mes_inter'] = d['ano'] * 100 + rng.integers(1, 13, n)
    d['condicao'] = d['condicao'].astype(str)
    codigos = {'iam': ['I21', 'I22'], 'avc': ['I61', 'I63', 'I64'], 'ic': ['I50'], 'pneumonia': ['J15', 'J18']}
    d['diag3'] = [codigos[c][k % len(codigos[c])] for c, k in zip(d['condicao'], rng.integers(0, 6, n))]
    d['diag4'] = d['diag3'] + pd.Series(rng.integers(0, 3, n)).astype(str)
    d['faixa_idade'] = A.faixa_idade(d['idade']).astype(str)
    d['sexo'] = d['sexo'].astype(str)
    pre = rng.integers(0, 5, n)
    d['charlson_pre'] = pre
    d['charlson_todos'] = pre + rng.integers(0, 2, n)
    d['charlson_pre_cat'] = A.categoria_charlson(pre).astype(str)
    d['charlson_todos_cat'] = A.categoria_charlson(d['charlson_todos']).astype(str)
    d['tipo'] = d['tipo'].astype(str)
    for t in A.ENDOGENOS:
        d['tipo_' + t] = d['tipo_' + t].astype(int)
    d['d_publico_oss'] = np.fmin(d['d_publico'], d['d_oss'])
    for t in A.ENDOGENOS2:
        d['z2_' + t] = d['d_publico_oss'] - d['d_' + t]
    cov = np.random.default_rng(semente + 2)
    d['log_populacao'] = d['munic_res'].map(dict(zip(mun, cov.uniform(8, 13, len(mun)))))
    d['idhm'] = d['munic_res'].map(dict(zip(mun, cov.uniform(0.5, 0.85, len(mun)))))
    d['regiao_ano'] = d['regiao_saude'] + '_' + d['ano'].astype(str)
    d['covid'] = d['ano'].isin(A.ANOS_COVID)
    fora = rng.uniform(size=n)
    d['amostra_iv'] = fora >= 0.02
    d['amostra_iv2'] = fora >= 0.01
    d['motivo_fora_iv'] = np.where(d['amostra_iv'], '', 'sem_covariavel')
    d['motivo_fora_iv2'] = np.where(d['amostra_iv2'], '', 'sem_covariavel')
    d['cnes'] = '0000001'
    am = d.reindex(columns=A.AMOSTRA_COLS)

    morte = d['y'].astype(int).to_numpy()
    r = rng.uniform(size=n)
    morte_txt = np.where(morte == 1, np.where(r < 0.1, '1.0', '1'), np.where(r < 0.1, '0.0', '0')).astype(object)
    morte_txt[r > 0.995] = ''                                               # invalid
    transf = (morte == 0) & (rng.uniform(size=n) < 0.06)
    cob = np.where(morte == 1, rng.choice(['41', '42', '43'], n), rng.choice(['12', '11', '14'], n)).astype(object)
    cob[transf] = np.where(rng.uniform(size=int(transf.sum())) < 0.1, ' 31', '31')
    cob[(morte == 1) & (rng.uniform(size=n) < 0.02)] = '12'                 # MORTE 1, COBRANCA not a death code
    fora = (morte == 0) & ~transf & (rng.uniform(size=n) < 0.01)            # valid, outside SAIDAPERM.CNV
    cob[fora] = np.where(rng.uniform(size=int(fora.sum())) < 0.5, '99', '0')
    cob[rng.uniform(size=n) < 0.004] = ''                                   # invalid
    dias = rng.poisson(6, n).astype(str).astype(object)
    dias[rng.uniform(size=n) < 0.003] = '-1'
    desf = pd.DataFrame({'id_aih': d['id_aih'], 'morte': morte_txt, 'cobranca': cob, 'dias_perm': dias,
                         'dt_saida': '', 'uti_dias': '0', 'val_tot': '100.00'})
    extra = pd.DataFrame({'id_aih': ['%d%09d' % (anos[0], 900000000 + i) for i in range(300)], 'morte': '0',
                          'cobranca': '12', 'dias_perm': '2', 'dt_saida': '', 'uti_dias': '0', 'val_tot': '1'})
    desf = pd.concat([desf, extra], ignore_index=True)
    processado = desf['id_aih'].str[:4].astype(int) + (rng.uniform(size=len(desf)) < 0.3)
    por_ano = {int(a): g.reset_index(drop=True) for a, g in desf.groupby(processado)}
    return am, por_ano


MARGEM_SINALIZA_IC = pd.DataFrame(
    [{'condicao': c, 'instrumento': z, 'coef': 0.0, 'ep': 1.0, 'p': 0.01 if (c, z) == ('ic', 'z_lucrativo') else 0.5,
      'n_celulas': 100, 'celulas_total': 100, 'celulas_sem_dado': 0, 'singletons': 0, 'clusters': 50,
      'sinalizado': (c, z) == ('ic', 'z_lucrativo')}
     for c in sih.CONDICOES for z in E.INSTRUMENTOS])


def escreve_mundo(raiz, am, por_ano, margem=MARGEM_SINALIZA_IC, primeiro_estagio=True):
    """The sample as amostra.csv.gz and as every variant file (the variant sem_duvida without OSS hospitals: its
    estimates cannot be computed), the outcome files (none if `por_ano` is None), results/10_margem.csv and, with
    `primeiro_estagio`, results/07_primeiro_estagio.csv (07_primeiro_estagio.py on the sample, its output
    silenced)."""
    der = os.path.join(raiz, 'data', 'derived')
    os.makedirs(der, exist_ok=True)
    caminho = os.path.join(raiz, A.SAIDA)
    am.to_csv(caminho, index=False, compression='gzip')
    for r in ROTULOS:
        if r == 'sem_duvida':
            v = am.copy()
            v['tipo'] = v['tipo'].replace('oss', 'publico')
            v['tipo_oss'] = 0
            v.to_csv(os.path.join(raiz, A.SAIDA_VARIANTE % r), index=False, compression='gzip')
        else:
            shutil.copyfile(caminho, os.path.join(raiz, A.SAIDA_VARIANTE % r))
    if por_ano is not None:
        escreve_desfechos(raiz, por_ano)
    if margem is not None:
        os.makedirs(os.path.join(raiz, 'results'), exist_ok=True)
        margem.to_csv(os.path.join(raiz, M.MARGEM), index=False)
    if primeiro_estagio:
        with contextlib.redirect_stdout(io.StringIO()):
            assert PE.main(['--raiz', raiz]) == 0


def esperado(am, por_ano):
    """The sample with its outcomes, joined by pandas on the text id (not by the script's int64 join)."""
    desf = pd.concat(list(por_ano.values()), ignore_index=True)
    o = M.desfechos(desf)
    o['id_aih'] = desf['id_aih'].to_numpy()
    return am.merge(o, on='id_aih', how='left', validate='one_to_one')


@pytest.fixture(scope='module')
def rodada(tmp_path_factory):
    raiz = str(tmp_path_factory.mktemp('estimacao'))
    am, por_ano = mundo()
    escreve_mundo(raiz, am, por_ano)
    lidos = []
    ler = pd.read_csv

    def espia(caminho, *args, **kw):
        lidos.append(str(caminho))
        return ler(caminho, *args, **kw)
    pd.read_csv = espia
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            assert M.main(['--raiz', raiz, '--b-wre', str(B_TESTE), '--teste']) == 0
    finally:
        pd.read_csv = ler
    est = pd.read_csv(os.path.join(raiz, M.SAIDA))
    desf = pd.read_csv(os.path.join(raiz, M.SAIDA_DESFECHOS))
    return {'raiz': raiz, 'am': am, 'por_ano': por_ano, 'est': est, 'desf': desf,
            'base': esperado(am, por_ano), 'lidos': lidos, 'log': log.getvalue()}


def _linha(est, caminho, esp, desf, amostra, contraste):
    r = est[(est['caminho'] == caminho) & (est['especificacao'] == esp) & (est['desfecho'] == desf)
            & (est['amostra'] == amostra) & (est['contraste'] == contraste)]
    assert len(r) == 1
    return r.iloc[0]


def _entrada(nome, caminho='iv', sinalizadas=('ic',)):
    r = [e for e in S.estimativas(sinalizadas) if e['especificacao'] == nome and e['caminho'] == caminho]
    assert len(r) == 1
    return r[0]


def test_end_to_end_synthetic(rodada):
    est, base = rodada['est'], rodada['base']
    assert list(est.columns) == M.SAIDA_COLS
    # every registered cell exactly once, in the order of the specifications
    chaves = [(e['caminho'], e['especificacao'], y, a, x[len('tipo_'):])
              for e in S.estimativas(('ic',)) for y, a in e['celulas'] for x in e['endogenas']]
    assert list(zip(*[est[c] for c in M.CHAVE])) == chaves

    # the primary nonprofit estimate covers the true 2 points; the estimates equal 05_estimadores on the sample
    # joined independently
    p = _entrada('principal')
    iv = base[base['amostra_iv'] & base['ano'].isin(p['anos'])].reset_index(drop=True)
    ref = E.iv(iv, 'morte', p['endogenas'], p['instrumentos'], p['controles'], p['fes'], 'munic_res')
    for _, r in ref.iterrows():
        o = _linha(est, 'iv', 'principal', 'morte', 'conjunta', r['termo'][len('tipo_'):])
        np.testing.assert_allclose([o['coef'], o['ep'], o['p']], [r['coef'], r['ep'], r['p']], rtol=1e-7)
        assert (o['n'], o['clusters']) == (r['n'], r['clusters'])
    np.testing.assert_allclose(ref['coef'], _linhas_coef(est, 'iv', 'principal', 'morte', 'conjunta'), rtol=1e-7)
    nf = _linha(est, 'iv', 'principal', 'morte', 'conjunta', 'filantropico')
    assert nf['ic_inf'] <= 2.0 <= nf['ic_sup'] and nf['ep'] < 1.5
    # the mean death rate of public admissions with a valid outcome, and the admissions lost
    pub = iv.loc[(iv['tipo'] == 'publico') & iv['morte'].notna(), 'morte']
    np.testing.assert_allclose(nf['media_publico'], pub.mean(), rtol=1e-9)
    assert nf['perdidos'] == iv['morte'].isna().sum() > 0
    dias = _linha(est, 'iv', 'principal', 'dias', 'conjunta', 'lucrativo')
    np.testing.assert_allclose(dias['media_publico'], iv.loc[iv['tipo'] == 'publico', 'dias'].mean(), rtol=1e-9)
    assert dias['perdidos'] == iv['dias'].isna().sum()
    # F of each type, once per specification and sample, on the sample before outcome rows are dropped
    F = E.f_sw(iv, p['endogenas'], p['instrumentos'], p['controles'], p['fes'], 'munic_res')
    for y in DESFECHOS:
        for x, f in F.items():
            np.testing.assert_allclose(_linha(est, 'iv', 'principal', y, 'conjunta', x[len('tipo_'):])['f_sw'], f,
                                       rtol=1e-7)
    assert est.loc[est['caminho'] == 'ajuste', 'f_sw'].isna().all()
    assert est.loc[est['caminho'] != 'ajuste', 'f_sw'].notna().sum() == (est['caminho'] != 'ajuste').sum() - 3

    # path 1 on the population of the main years
    a = _entrada('ajuste', 'ajuste')
    pop = base[base['ano'].isin(a['anos'])].reset_index(drop=True)
    ref = E.ajuste(pop, 'morte', a['endogenas'], a['controles'], a['fes'], 'munic_res')
    np.testing.assert_allclose(_linhas_coef(est, 'ajuste', 'ajuste', 'morte', 'conjunta'), ref['coef'], rtol=1e-7)
    # a condition sample
    ic = iv[iv['condicao'] == 'ic']
    ref = E.iv(ic, 'morte', p['endogenas'], p['instrumentos'], p['controles'], p['fes'], 'munic_res')
    np.testing.assert_allclose(_linhas_coef(est, 'iv', 'principal', 'morte', 'ic'), ref['coef'], rtol=1e-7)

    # WRE: the two primary rows only
    prim = (est['especificacao'] == 'principal') & (est['caminho'] == 'iv') & (est['desfecho'] == 'morte') & \
        (est['amostra'] == 'conjunta') & est['contraste'].isin(['filantropico', 'lucrativo'])
    assert (est['p_wre'].notna() == prim).all()
    assert est.loc[prim, 'p_wre'].between(0, 1).all()
    wre = pd.read_csv(glob.glob(os.path.join(rodada['raiz'], M.PARTES, '*', 'wre__B%d.csv' % B_TESTE))[0])
    for _, w in wre.iterrows():
        o = _linha(est, 'iv', 'principal', 'morte', 'conjunta', w['contraste'])
        np.testing.assert_allclose(w['t'], o['coef'] / o['ep'], rtol=1e-6)
        assert w['B'] == B_TESTE
    # Holm on the primary family
    assert (est.loc[prim, 'familia'] == 'primaria').all()
    np.testing.assert_allclose(est.loc[prim, 'p_holm'], M.holm(est.loc[prim, 'p']))
    fam = est[est['familia'].notna()]
    assert len(fam) == sum(len(m) for m in S.familias().values()) and fam['p_holm'].notna().all()
    assert est.loc[est['familia'].isna(), 'p_holm'].isna().all()

    # Check 12 without the flagged condition (ic)
    c12 = _entrada('c12_sem_sinalizadas')
    assert c12['exclui_condicoes'] == ('ic',)
    sem = iv[iv['condicao'] != 'ic']
    ref = E.iv(sem, 'morte', c12['endogenas'], c12['instrumentos'], c12['controles'], c12['fes'], 'munic_res')
    np.testing.assert_allclose(_linhas_coef(est, 'iv', 'c12_sem_sinalizadas', 'morte', 'conjunta'), ref['coef'],
                               rtol=1e-7)
    assert _linha(est, 'iv', 'c12_sem_sinalizadas', 'morte', 'conjunta', 'oss')['n'] == ref['n'].iloc[0]

    # the outcome files and the sealed fields other than MORTE, COBRANCA and DIAS_PERM are read as needed only; the
    # main sample twice (the guard, before any outcome file, then its estimates), each variant once
    lidos = [os.path.basename(x) for x in rodada['lidos']]
    assert sorted(x for x in lidos if SELADO.fullmatch(x)) == \
        sorted('desfechos_%d.csv.gz' % a for a in M.ANOS_DESFECHOS)
    assert sorted(x for x in lidos if x.startswith('amostra')) == \
        sorted(['amostra.csv.gz'] * 2 + ['amostra_%s.csv.gz' % r for r in ROTULOS])
    primeiro_desfecho = min(i for i, x in enumerate(lidos) if SELADO.fullmatch(x))
    assert lidos.index(os.path.basename(M.PRIMEIRO_ESTAGIO)) < lidos.index('amostra.csv.gz') < primeiro_desfecho
    assert not [x for x in lidos[:primeiro_desfecho] if x.startswith('amostra_')]


def test_bootstrap_b_and_holm_threshold_flag(rodada):
    """b_wre is the B of the bootstrap on the two primary rows (empty elsewhere); wre_discorda is True or False on
    those rows only, against each row's Holm threshold from the two clustered p."""
    est = rodada['est']
    prim = (est['familia'] == 'primaria').to_numpy()
    assert (est.loc[prim, 'b_wre'] == B_TESTE).all() and est.loc[~prim, 'b_wre'].isna().all()
    assert est.loc[~prim, 'wre_discorda'].isna().all()
    lim = M.limiares_holm(est.loc[prim, 'p'])
    esperado_ = [(p < li) != (w < li) for p, w, li in zip(est.loc[prim, 'p'], est.loc[prim, 'p_wre'], lim)]
    assert est.loc[prim, 'wre_discorda'].astype(str).tolist() == [str(x) for x in esperado_]
    texto = _bytes(os.path.join(rodada['raiz'], M.SAIDA)).decode('utf-8').splitlines()
    assert texto[0].split(',') == M.SAIDA_COLS


def test_holm_thresholds_and_wre_flag():
    """The threshold of the smaller clustered p is 2.5%; the other's is 5% if the smaller rejects (p < 2.5%), else
    2.5% (Holm stops). wre_discorda is True when p_wre and p are on different sides of it, missing if either p is."""
    np.testing.assert_allclose(M.limiares_holm([0.01, 0.04]), [0.025, 0.05])
    np.testing.assert_allclose(M.limiares_holm([0.04, 0.01]), [0.05, 0.025])
    np.testing.assert_allclose(M.limiares_holm([0.03, 0.04]), [0.025, 0.025])
    np.testing.assert_allclose(M.limiares_holm([0.01, np.nan]), [0.025, 0.05])       # a missing p counts as 1
    np.testing.assert_allclose(M.limiares_holm([0.02, 0.02]), [0.025, 0.05])         # ties: stable order
    np.testing.assert_allclose(M.limiares_holm([0.001, 0.01, 0.03, 0.04]), [0.0125, 0.05 / 3, 0.025, 0.025])
    np.testing.assert_allclose(M.limiares_holm([0.001, 0.02, 0.03, 0.04]), [0.0125] + [0.05 / 3] * 3)

    def tabela(p, w):
        t = pd.DataFrame({'familia': ['primaria', 'primaria', 'transferencia'], 'p': p + [0.001],
                          'p_wre': w + [0.9]})
        return M.wre_discorda(t).tolist()
    # smaller p rejects at 2.5%, the other at 5%: the WRE p of the first does not reject, of the second does
    assert tabela([0.01, 0.04], [0.03, 0.045])[:2] == [True, False]
    assert pd.isna(tabela([0.01, 0.04], [0.03, 0.045])[2])
    # the smaller does not reject: the other's threshold is 2.5%, so 0.04 against 0.02 disagree
    assert tabela([0.03, 0.04], [0.03, 0.02])[:2] == [False, True]
    r = tabela([0.01, 0.04], [np.nan, 0.06])                           # 0.04 rejects at 5%, 0.06 does not
    assert pd.isna(r[0]) and r[1] is True


def _linhas_coef(est, caminho, esp, desf, amostra):
    r = est[(est['caminho'] == caminho) & (est['especificacao'] == esp) & (est['desfecho'] == desf)
            & (est['amostra'] == amostra)]
    return r['coef'].to_numpy()


def _fora_saidaperm(cobranca):
    """Valid two-digit COBRANCA codes outside SAIDAPERM.CNV, counted by hand."""
    t = pd.Series(cobranca, dtype=object).fillna('').astype(str).str.strip()
    cod = t.str.zfill(2)
    return int((t.str.fullmatch(r'[0-9]+') & (cod.str.len() == 2) & ~cod.isin(sorted(M.SAIDAPERM))).sum())


def test_outcome_counts_file(rodada):
    desf, por_ano, base = rodada['desf'], rodada['por_ano'], rodada['base']
    assert list(desf.columns) == M.DESFECHOS_COLS
    arq = desf[desf['fonte'] == 'desfechos'].set_index(['ano', 'desfecho'])
    assert len(arq) == 4 * len(M.ANOS_DESFECHOS)
    for a in M.ANOS_DESFECHOS:
        o = M.desfechos(por_ano[a]) if a in por_ano else pd.DataFrame(columns=DESFECHOS)
        for y in DESFECHOS:
            assert arq.loc[(a, y), 'linhas'] == len(o)
            assert arq.loc[(a, y), 'validos'] == o[y].notna().sum()
            assert arq.loc[(a, y), 'invalidos'] == o[y].isna().sum()
        fora = _fora_saidaperm(por_ano[a]['cobranca']) if a in por_ano else 0
        assert arq.loc[(a, 'transferencia'), 'cobranca_fora_saidaperm'] == fora
    assert arq.loc[arq.index.get_level_values('desfecho') != 'transferencia', 'cobranca_fora_saidaperm'].isna().all()
    am = desf[desf['fonte'] == 'amostra'].set_index(['ano', 'desfecho'])
    desf_todos = pd.concat(list(por_ano.values()), ignore_index=True).set_index('id_aih')
    for (a, y), r in am.iterrows():
        b = base[base['ano'] == a]
        assert r['linhas'] == len(b) == r['validos'] + r['invalidos'] and r['sem_linha'] == 0
        assert r['validos'] == b[y].notna().sum()
        if y == 'transferencia':
            assert r['cobranca_fora_saidaperm'] == _fora_saidaperm(desf_todos.loc[b['id_aih'], 'cobranca'])
    assert am.xs('transferencia', level='desfecho')['cobranca_fora_saidaperm'].sum() > 0
    assert am.xs('morte', level='desfecho')['morte1_cobranca_fora_41_43'].sum() > 0
    for r in ROTULOS:
        assert (desf['fonte'] == 'amostra_' + r).sum() == len(am)


def test_failed_check_is_a_row(rodada):
    """The variant sample of Check 9(b) has no OSS hospital: its rows carry the error, with no estimate; every other
    estimate is computed and the run finishes."""
    est = rodada['est']
    c9b = est['especificacao'] == 'c9b_sem_duvida'
    assert c9b.sum() == 3
    assert est.loc[c9b, ['coef', 'ep', 'ic_inf', 'ic_sup', 'p', 'n', 'clusters', 'f_sw']].isna().all().all()
    assert est.loc[c9b, 'nota'].str.contains('tipo_oss').all()
    assert est.loc[~c9b, 'coef'].notna().all() and est.loc[~c9b, 'n'].notna().all()
    assert est.loc[c9b, 'perdidos'].notna().all() and est.loc[c9b, 'media_publico'].notna().all()


def test_check12_note_on_flagged_conditions(rodada):
    """The path 2 rows of the condition flagged by Check 12 (ic in the synthetic margin file) say so in nota; no
    other row does."""
    est = rodada['est']
    marca = est['nota'].fillna('').str.contains(M.NOTA_C12, regex=False)
    alvo = (est['caminho'] != 'ajuste') & (est['amostra'] == 'ic')
    assert alvo.sum() > 0 and (marca == alvo).all()
    assert M.NOTA_C12 == 'Check 12: admission margin flagged'


def test_two_type_mean_over_reference_group(rodada):
    """In the two-type design (c8), media_publico is the mean over its reference group, public and OSS hospitals,
    and the rows say so; in the three-type design and path 1 it is public hospitals alone, with no such note."""
    est, base = rodada['est'], rodada['base']
    e = _entrada('c8_dois_tipos', 'iv_2tipos')
    assert M.referencia(e) == ['publico', 'oss'] and M.referencia(_entrada('principal')) == ['publico']
    assert M.referencia(_entrada('ajuste', 'ajuste')) == ['publico']
    c8 = est[est['especificacao'] == 'c8_dois_tipos']
    cel = base[base[e['flag']] & base['ano'].isin(e['anos'])]
    for _, r in c8.iterrows():
        v = cel[r['desfecho']]
        np.testing.assert_allclose(r['media_publico'], v[cel['tipo'].isin(['publico', 'oss']) & v.notna()].mean(),
                                   rtol=1e-9)
        assert 'media_publico: mean over the reference group (publico and oss)' in r['nota']
    assert not est.loc[est['especificacao'] != 'c8_dois_tipos', 'nota'].fillna('').str.contains(
        'reference group').any()


def _amostra_lida(raiz, entradas, arquivo=A.SAIDA):
    f = M.le_colunas(os.path.join(raiz, arquivo), M.colunas_grupo(entradas), M.grupos_codigos(entradas))
    D, _ = M.le_desfechos(raiz)
    M.acrescenta_desfechos(f, D)
    return f


@pytest.mark.parametrize('nome,caminho,amostra', [('principal', 'iv', 'conjunta'), ('principal', 'iv', 'avc'),
                                                  ('ajuste', 'ajuste', 'conjunta'),
                                                  ('c10_proprio_municipio', 'ajuste', 'conjunta'),
                                                  ('c3_sem_capitais', 'iv', 'conjunta')])
def test_cell_view_equals_a_copy(rodada, nome, caminho, amostra):
    """The frame the estimators get shares the sample's arrays and masks the cluster outside the cell: the estimates,
    F and counts are exactly those of 05_estimadores on a copy of the cell's rows (especificacoes.seleciona on the
    sample as a frame)."""
    e = _entrada(nome, caminho)
    f = _amostra_lida(rodada['raiz'], [e])
    quadro = pd.DataFrame(f, copy=False)
    copia = S.seleciona(quadro, e, amostra).reset_index(drop=True)
    pos = M._linhas(f, e, amostra)
    assert len(pos) == len(copia)
    d = M.celula(f, pos, e, DESFECHOS)
    assert np.shares_memory(d[e['instrumentos'][0] if e['instrumentos'] else 'tipo_oss'].to_numpy(),
                            np.asarray(f[e['instrumentos'][0] if e['instrumentos'] else 'tipo_oss']))
    ys = [y for y, a in e['celulas'] if a == amostra]
    r = M.estima(d, e, amostra, ys)
    for y in ys:
        if caminho == 'ajuste':
            ref = E.ajuste(copia, y, e['endogenas'], e['controles'], e['fes'], 'munic_res')
        else:
            ref = E.iv(copia, y, e['endogenas'], e['instrumentos'], e['controles'], e['fes'], 'munic_res')
        o = r[r['desfecho'] == y]
        for c in ('coef', 'ep', 'p', 'n', 'clusters'):
            np.testing.assert_array_equal(o[c].to_numpy(float), ref[c].to_numpy(float), err_msg=c)
        v = copia[y].astype(float)
        assert (o['perdidos'] == v.isna().sum()).all()
        np.testing.assert_allclose(o['media_publico'], v[(copia['tipo'] == 'publico') & v.notna()].mean(),
                                   rtol=1e-12)
    if caminho != 'ajuste':
        F = E.f_sw(copia, e['endogenas'], e['instrumentos'], e['controles'], e['fes'], 'munic_res')
        np.testing.assert_array_equal(r['f_sw'].to_numpy(), [F[x] for _ in ys for x in e['endogenas']])


def test_f_equals_first_stage(rodada):
    """The F of path 2 is the registered first stage's: 07_primeiro_estagio on the same sample file (the fixture's
    results/07_primeiro_estagio.csv) gives the same F for principal (pooled and per condition), com_covid (c1),
    regiao_saude_ano (c2) and principal_2tipos (c8)."""
    pe = pd.read_csv(os.path.join(rodada['raiz'], PE.SAIDA))
    pe = pe[pe['termo'] == 'f_sw'].set_index(['especificacao', 'amostra', 'endogena'])['valor']
    est = rodada['est']
    pares = [('principal', a) for a in PE.AMOSTRAS] + [('com_covid', 'conjunta'), ('regiao_saude_ano', 'conjunta'),
                                                        ('principal_2tipos', 'conjunta')]
    nome = {'principal': 'principal', 'com_covid': 'c1_com_covid', 'regiao_saude_ano': 'c2_regiao_saude_ano',
            'principal_2tipos': 'c8_dois_tipos'}
    for esp, a in pares:
        r = est[(est['especificacao'] == nome[esp]) & (est['amostra'] == a) & (est['caminho'] != 'ajuste')]
        assert len(r)
        for _, o in r.iterrows():
            np.testing.assert_allclose(o['f_sw'], pe[(esp, a, 'tipo_' + o['contraste'])], rtol=1e-8)


def test_f_below_10_note(rodada, monkeypatch):
    """A path 2 row whose type has a conditional F below 10 says so ('F below 10'); the other types of the same
    estimate do not."""
    assert M.NOTA_F == 'F below 10'
    e = _entrada('principal')
    f = _amostra_lida(rodada['raiz'], [e])
    d = M.celula(f, M._linhas(f, e, 'conjunta'), e, DESFECHOS)
    real = E._f_sw
    monkeypatch.setattr(M.E, '_f_sw', lambda *a, **k: {**real(*a, **k), 'tipo_lucrativo': 4.5})
    r = M.estima(d, e, 'conjunta', ['morte', 'dias'])
    assert len(r) == 6
    luc = r['contraste'] == 'lucrativo'
    assert (r.loc[luc, 'nota'] == M.NOTA_F).all() and (r.loc[luc, 'f_sw'] == 4.5).all()
    assert r.loc[~luc, 'nota'].isna().all() and (r.loc[~luc, 'f_sw'] > 10).all()


def _espia_leituras(monkeypatch):
    """The base names of the files pd.read_csv opens from now on (a list that grows)."""
    lidos = []
    ler = pd.read_csv

    def espia(caminho, *args, **kw):
        lidos.append(os.path.basename(str(caminho)))
        return ler(caminho, *args, **kw)
    monkeypatch.setattr(pd, 'read_csv', espia)
    return lidos


def _pastas(raiz):
    return sorted(glob.glob(os.path.join(raiz, M.PARTES, '*')))


def test_resume_and_margin_required(rodada, tmp_path, monkeypatch):
    """A rerun computes nothing and reads no sample or outcome file, and writes the same files; a removed part is
    the only estimate computed again, from its own sample file. Without results/10_margem.csv the run stops before
    any outcome file is opened."""
    raiz = str(tmp_path / 'r')
    shutil.copytree(rodada['raiz'], raiz)
    saida = [os.path.join(raiz, s) for s in (M.SAIDA, M.SAIDA_DESFECHOS)]
    antes = [_bytes(s) for s in saida]
    chamadas = []
    lidos = _espia_leituras(monkeypatch)
    for nome in ('iv', 'ajuste', '_f_sw'):
        f = getattr(E, nome)
        monkeypatch.setattr(M.E, nome, lambda *a, _f=f, _n=nome, **k: chamadas.append(_n) or _f(*a, **k))
    w = W.wre
    monkeypatch.setattr(M.WRE, 'wre', lambda *a, **k: chamadas.append('wre') or w(*a, **k))
    opcoes = ['--raiz', raiz, '--b-wre', str(B_TESTE), '--teste', '--sobrescrever']
    assert M.main(opcoes) == 0
    assert chamadas == []
    assert not [x for x in lidos if x.startswith('amostra') or SELADO.fullmatch(x)]
    assert [_bytes(s) for s in saida] == antes

    pasta = _pastas(raiz)
    assert len(pasta) == 1
    os.remove(os.path.join(pasta[0], 'iv__c4_minimo6__conjunta.csv'))
    lidos.clear()
    assert M.main(opcoes) == 0
    assert chamadas == ['_f_sw', 'iv']
    assert sorted(x for x in lidos if x.startswith('amostra')) == ['amostra_minimo6.csv.gz']
    assert [_bytes(s) for s in saida] == antes
    # another B: only the bootstrap is computed again
    chamadas.clear()
    assert M.main(['--raiz', raiz, '--b-wre', '49', '--teste', '--sobrescrever']) == 0
    assert chamadas == ['wre', 'wre']
    # a bootstrap part whose t is not the estimate's coef/ep (another sample) stops the run
    wre = os.path.join(pasta[0], 'wre__B49.csv')
    w = pd.read_csv(wre)
    w.loc[0, 't'] *= 1 + 1e-5
    w.to_csv(wre, index=False)
    with pytest.raises(RuntimeError, match='did not run on the sample of the registered estimate'):
        M.main(['--raiz', raiz, '--b-wre', '49', '--teste', '--sobrescrever'])

    os.remove(os.path.join(raiz, M.MARGEM))
    lidos.clear()
    with pytest.raises(FileNotFoundError, match='Check 12'):
        M.main(['--raiz', raiz, '--sobrescrever'])
    assert not [x for x in lidos if SELADO.fullmatch(x)]


def test_run_record(rodada):
    """results/11_execucao.json records the parts fingerprint, B, the commit, the md5 of every input file read, the
    start and end and the versions; the same record is in the run folder."""
    raiz = rodada['raiz']
    with open(os.path.join(raiz, M.EXECUCAO), encoding='utf-8') as f:
        r = json.load(f)
    pasta = _pastas(raiz)
    assert len(pasta) == 1 and r['impressao'] == os.path.basename(pasta[0])
    assert r['pasta_partes'] == os.path.relpath(pasta[0], raiz).replace(os.sep, '/')
    assert r['b_wre'] == B_TESTE and r['teste'] is True and r['desfechos_sinteticos'] is False
    assert r['commit'] == 'unknown' or re.fullmatch(r'[0-9a-f]{40}', r['commit'])
    assert r['codigo_alterado'] is None or isinstance(r['codigo_alterado'], list)
    esperados = ([M.MARGEM, M.PRIMEIRO_ESTAGIO, A.SAIDA] + [A.SAIDA_VARIANTE % x for x in ROTULOS]
                 + [M.ARQ_DESFECHOS % a for a in M.ANOS_DESFECHOS])
    assert sorted(r['entradas']) == sorted(x.replace(os.sep, '/') for x in esperados)
    for k, v in r['entradas'].items():
        assert v == hashlib.md5(_bytes(os.path.join(raiz, k))).hexdigest()
    inicio = datetime.datetime.fromisoformat(r['inicio'])
    fim = datetime.datetime.fromisoformat(r['fim'])
    assert inicio <= fim and inicio.tzinfo is not None
    assert r['python'] == platform.python_version() and r['pandas'] == pd.__version__
    g = r['guarda_07']
    assert g['n'] == g['n_07'] and g['f_sw'].keys() == g['f_sw_07'].keys() == {'tipo_filantropico', 'tipo_lucrativo',
                                                                                  'tipo_oss'}
    proprios = glob.glob(os.path.join(pasta[0], 'execucao_*.json'))
    assert len(proprios) == 1
    with open(proprios[0], encoding='utf-8') as f:
        assert json.load(f) == r
    assert 'guard: the first stage of principal, conjunta equals' in rodada['log']


def test_results_not_overwritten(rodada, tmp_path, monkeypatch):
    """An existing results/11_estimativas.csv stops the run before any file is read, unless --sobrescrever."""
    raiz = str(tmp_path / 'r')
    shutil.copytree(rodada['raiz'], raiz)
    antes = _bytes(os.path.join(raiz, M.SAIDA))
    lidos = _espia_leituras(monkeypatch)
    with pytest.raises(FileExistsError, match='--sobrescrever'):
        M.main(['--raiz', raiz, '--b-wre', str(B_TESTE), '--teste'])
    assert lidos == [] and _bytes(os.path.join(raiz, M.SAIDA)) == antes


def test_b_other_than_registered_needs_teste(capsys):
    """B is 9,999 (PAP Section 8) unless --teste."""
    assert M.argumentos([]).b_wre == 9999 == M.B_REGISTRADO
    assert M.argumentos(['--b-wre', '99', '--teste']).b_wre == 99
    for argv in (['--b-wre', '99'], ['--b-wre', '0', '--teste']):
        with pytest.raises(SystemExit):
            M.argumentos(argv)
    assert '9999' in capsys.readouterr().err


def _altera_07(raiz, tipo='tipo_oss', fator=1.0, mais_n=0):
    """results/07_primeiro_estagio.csv with the registered F of `tipo` (principal, conjunta) times `fator` and the n
    of those rows plus `mais_n`."""
    caminho = os.path.join(raiz, M.PRIMEIRO_ESTAGIO)
    t = pd.read_csv(caminho, dtype={'nota': object})
    m = (t['especificacao'] == 'principal') & (t['amostra'] == 'conjunta') & (t['termo'] == 'f_sw')
    t.loc[m & (t['endogena'] == tipo), 'valor'] *= fator
    t.loc[m, 'n'] += mais_n
    t.to_csv(caminho, index=False)


@pytest.mark.parametrize('fator,mais_n,erro', [(1 + 2e-6, 0, 'tipo_oss: F'), (1.0, 1, 'first-stage n')])
def test_guard_before_outcomes(rodada, tmp_path, monkeypatch, fator, mais_n, erro):
    """The F of principal x conjunta must equal the registered first stage to 1e-6 relative, and its n 07's n:
    otherwise the run stops before any outcome file is read and before any estimate is written."""
    raiz = str(tmp_path / 'r')
    shutil.copytree(rodada['raiz'], raiz)
    _altera_07(raiz, fator=fator, mais_n=mais_n)
    antes = _pastas(raiz)
    lidos = _espia_leituras(monkeypatch)
    with pytest.raises(RuntimeError, match='guard \\(before any outcome is read\\).*%s' % erro):
        M.main(['--raiz', raiz, '--b-wre', str(B_TESTE), '--teste', '--sobrescrever'])
    assert not [x for x in lidos if SELADO.fullmatch(x)]
    nova = [p for p in _pastas(raiz) if p not in antes]
    assert len(nova) == 1 and sorted(os.path.basename(x) for x in os.listdir(nova[0])) == \
        [x for x in sorted(os.listdir(nova[0])) if x.startswith('execucao_')]


def test_guard_tolerance_and_layout(rodada, tmp_path):
    """The comparison is relative, to 1e-6; a 07 file without one f_sw row per type stops the run."""
    e = _entrada('principal')
    ref = M.registrado(rodada['raiz'], e)
    F, n = dict(ref[0]), ref[1]
    M.confere_primeiro_estagio(F, n, ref, 'teste')
    M.confere_primeiro_estagio({k: v * (1 + 9e-7) for k, v in F.items()}, n, ref, 'teste')
    for F_, n_ in (({k: v * (1 - 2e-6) for k, v in F.items()}, n), ({**F, 'tipo_oss': np.nan}, n), ({}, n),
                   (F, None), (F, n - 1)):
        with pytest.raises(RuntimeError, match='guard'):
            M.confere_primeiro_estagio(F_, n_, ref, 'teste')
    raiz = str(tmp_path / 'r')
    os.makedirs(os.path.join(raiz, 'results'))
    t = pd.read_csv(os.path.join(rodada['raiz'], M.PRIMEIRO_ESTAGIO), dtype={'nota': object})
    fora = (t['especificacao'] == 'principal') & (t['amostra'] == 'conjunta') & (t['termo'] == 'f_sw') & \
        (t['endogena'] == 'tipo_oss')
    t[~fora].to_csv(os.path.join(raiz, M.PRIMEIRO_ESTAGIO), index=False)
    with pytest.raises(ValueError, match='one per type'):
        M.registrado(raiz, e)


def test_guard_at_the_estimate(rodada, tmp_path, monkeypatch):
    """When the cell principal x conjunta is estimated, its F and first-stage n are checked again against the
    registered first stage before its outcome regressions run: a difference stops the run and its part is not
    written."""
    raiz = str(tmp_path / 'r')
    shutil.copytree(rodada['raiz'], raiz)
    pasta = _pastas(raiz)[0]
    os.remove(os.path.join(pasta, 'iv__principal__conjunta.csv'))
    os.remove(os.path.join(pasta, 'wre__B%d.csv' % B_TESTE))
    real = M.primeiro_estagio
    chamadas = []
    iv = E.iv
    monkeypatch.setattr(M.E, 'iv', lambda *a, **k: chamadas.append(1) or iv(*a, **k))
    for altera in (lambda F, n: ({k: v * (1 + 1e-5) for k, v in F.items()}, n), lambda F, n: (F, n + 1)):
        monkeypatch.setattr(M, 'primeiro_estagio', lambda d, e, _a=altera: _a(*real(d, e)))
        with pytest.raises(RuntimeError, match='guard \\(at the estimate\\)'):
            M.main(['--raiz', raiz, '--b-wre', str(B_TESTE), '--teste', '--sobrescrever'])
        assert not os.path.exists(os.path.join(pasta, 'iv__principal__conjunta.csv')) and chamadas == []


def test_missing_outcome_rows_stop(rodada, tmp_path, monkeypatch):
    """Admissions of a sample with no outcome row (base and desfechos have the same rows, so a staging error) stop
    the run right after the join of the first sample file, before any estimate; the counts of that file are written
    to its part."""
    raiz = str(tmp_path / 'r')
    shutil.copytree(rodada['raiz'], raiz)
    antes = _pastas(raiz)
    resultado = _bytes(os.path.join(raiz, M.SAIDA))
    a = min(rodada['por_ano'])
    d = rodada['por_ano'][a]
    ids = set(rodada['am']['id_aih'])
    tira = d.index[d['id_aih'].isin(ids)][:5]
    sih.grava_csv(d.drop(tira).fillna(''), os.path.join(raiz, M.ARQ_DESFECHOS % a))
    chamadas = []
    for nome in ('iv', 'ajuste'):
        f = getattr(E, nome)
        monkeypatch.setattr(M.E, nome, lambda *x, _f=f, **k: chamadas.append(1) or _f(*x, **k))
    with pytest.raises(RuntimeError, match='without an outcome row \\(amostra[a-z_0-9]*: 5\\)'):
        M.main(['--raiz', raiz, '--b-wre', str(B_TESTE), '--teste', '--sobrescrever'])
    assert chamadas == []
    nova = [p for p in _pastas(raiz) if p not in antes]
    assert len(nova) == 1
    partes = sorted(os.listdir(nova[0]))
    contas = [x for x in partes if x.startswith('desfechos__amostra')]
    assert len(contas) == 1 and not [x for x in partes if x.startswith(('iv__', 'ajuste__', 'iv_2tipos__', 'wre__'))]
    c = pd.read_csv(os.path.join(nova[0], contas[0]))
    assert c.loc[c['desfecho'] == 'morte', 'sem_linha'].sum() == 5
    assert _bytes(os.path.join(raiz, M.SAIDA)) == resultado
    # the check itself: no admission without an outcome row passes
    desf = rodada['desf']
    M.confere_sem_linha(desf)
    with pytest.raises(RuntimeError, match='amostra_minimo6: 2'):
        M.confere_sem_linha(desf.assign(sem_linha=np.where((desf['fonte'] == 'amostra_minimo6')
                                                           & (desf['desfecho'] == 'morte') & (desf['ano'] == 2019),
                                                           2, desf['sem_linha'])))


def test_outcome_marks():
    """COBRANCA codes outside SAIDAPERM.CNV are marked (counted as information) without changing the transfer rule;
    the MORTE/COBRANCA discordance marks are unchanged."""
    d = _desf(['1', '2', '3', '4', '5', '6', '7', '8'], ['0', '0', '0', '1', '0', '0', '0', '0'],
              ['99', '0', '20', '12', '68', '61', '', 'x9'], ['1'] * 8)
    o, marca = M._desfechos(d)
    np.testing.assert_array_equal(o['transferencia'], [0, 0, 0, 0, 0, 0, np.nan, np.nan])
    assert ((marca & M.FORA_SAIDAPERM) != 0).tolist() == [True, True, True, False, True, False, False, False]
    assert (marca & 3).tolist() == [0, 0, 0, 1, 0, 0, 0, 0]
    c = M._contas('desfechos', 2019, {k: o[k].to_numpy() for k in DESFECHOS}, len(d), disc=marca)
    c = {r['desfecho']: r for r in c}
    assert c['transferencia']['cobranca_fora_saidaperm'] == 4 and 'cobranca_fora_saidaperm' not in c['morte']
    assert c['morte']['morte1_cobranca_fora_41_43'] == 1
    assert M.SAIDAPERM == {'11', '12', '13', '14', '15', '16', '17', '18', '19', '21', '22', '23', '24', '25', '26',
                           '27', '28', '29', '31', '32', '41', '42', '43', '51', '61', '62', '63', '64', '65', '66',
                           '67'}


def test_wre_t_checked_against_estimate():
    """The bootstrap t must be the estimate's coef/ep (to 1e-6 relative): equal passes, a failed bootstrap row is not
    compared, a different t or a missing estimate stops the run."""
    (cam, esp, y, am), tipos = M.primaria()
    linhas = pd.DataFrame([dict(zip(M.CHAVE, (cam, esp, y, am, t)), coef=c, ep=0.5)
                           for t, c in zip(tipos + ['oss'], (2.0, -0.3, 1.0))])
    w = pd.DataFrame({'contraste': tipos, 't': [4.0, -0.6], 'p_wre': [0.01, 0.5], 'B': 99, 'nota': np.nan})
    M.confere_wre(w, linhas)
    M.confere_wre(w.assign(t=[4.0 * (1 + 5e-7), -0.6 + 5e-7]), linhas)
    M.confere_wre(w.assign(t=[np.nan, -0.6]), linhas)
    for t in ([4.0 * (1 + 2e-6), -0.6], [4.0, -0.6 + 2e-6]):
        with pytest.raises(RuntimeError, match='did not run on the sample'):
            M.confere_wre(w.assign(t=t), linhas)
    with pytest.raises(RuntimeError, match='did not run on the sample'):
        M.confere_wre(w, linhas.assign(coef=np.nan))


def test_code_fingerprint(rodada, tmp_path, monkeypatch):
    """The parts' fingerprint covers every file of code/ that importing the script loads (checked in a fresh
    process), and a change in one of them (04_distancias.py, which defines the two-type design) makes a new run
    folder: every part is computed again, and the folder of the earlier run is kept."""
    codigo = os.path.dirname(M.__file__)
    prog = ('import importlib, os, sys; sys.path.insert(0, %r); importlib.import_module("11_estimacao"); '
            'print("\\n".join(sorted(os.path.basename(m.__file__) for m in list(sys.modules.values()) '
            'if getattr(m, "__file__", None) and os.path.dirname(os.path.abspath(m.__file__)) == %r)))'
            % (codigo, codigo))
    carregados = subprocess.run([sys.executable, '-c', prog], capture_output=True, text=True, check=True)
    assert carregados.stdout.split() == sorted(os.path.basename(c) for c in M.CODIGO)
    assert '04_distancias.py' in carregados.stdout.split()

    copia = tmp_path / 'code'
    copia.mkdir()
    for c in M.CODIGO:
        shutil.copyfile(c, copia / os.path.basename(c))
    monkeypatch.setattr(M, 'CODIGO', [str(copia / os.path.basename(c)) for c in M.CODIGO])
    raiz = str(tmp_path / 'r')
    shutil.copytree(rodada['raiz'], raiz)
    antes = _pastas(raiz)
    chamadas = []
    iv = E.iv
    monkeypatch.setattr(M.E, 'iv', lambda *a, **k: chamadas.append(1) or iv(*a, **k))
    opcoes = ['--raiz', raiz, '--b-wre', str(B_TESTE), '--teste', '--sobrescrever']
    assert M.main(opcoes) == 0       # same names and contents: same folder
    assert chamadas == [] and _pastas(raiz) == antes
    partes_antes = sorted(os.listdir(antes[0]))
    with open(copia / '04_distancias.py', 'a', encoding='utf-8') as f:
        f.write('\n# changed\n')
    assert M.main(opcoes) == 0
    depois = _pastas(raiz)
    assert len(depois) == 2 and set(antes) < set(depois) and len(chamadas) == sum(
        len(e['celulas']) for e in S.estimativas(('ic',)) if e['caminho'] != 'ajuste')       # every path 2 cell
    assert sorted(os.listdir(antes[0])) == partes_antes                                    # the earlier run is kept
    with open(os.path.join(raiz, M.EXECUCAO), encoding='utf-8') as f:
        assert json.load(f)['impressao'] == os.path.basename([p for p in depois if p not in antes][0])
