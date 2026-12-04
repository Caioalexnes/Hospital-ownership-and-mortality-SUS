"""Tests of code/ensaio_desfechos.py (synthetic outcome files for the rehearsal of 11_estimacao.py), on synthetic base
files in temporary folders only, and a rehearsal in miniature: 11_estimacao.py on its files."""
import contextlib
import hashlib
import importlib
import io
import json
import os
import re

import numpy as np
import pandas as pd
import pytest

R = importlib.import_module('ensaio_desfechos')
M = importlib.import_module('11_estimacao')
sih = R.sih


def _bytes(caminho):
    with open(caminho, 'rb') as f:
        return f.read()


def _base(ids, ano):
    """A base_<ano> frame (01_sih.BASE_COLS, text) for the ids `ids`; one admission date is not a date."""
    n = len(ids)
    d = pd.DataFrame({c: [''] * n for c in sih.BASE_COLS})
    d['id_aih'] = list(ids)
    d['competencia'] = '%d01' % ano
    d['dt_inter'] = ['%d%02d%02d' % (ano, 1 + i % 12, 1 + i % 28) for i in range(n)]
    if n:
        d.loc[0, 'dt_inter'] = '2019x101'
    d['condicao'] = 'iam'
    return d


def escreve_bases(raiz, por_ano):
    """base_<ano>.csv.gz for every processing year (01_sih's columns, text): the ids of `por_ano`, other years empty."""
    for a in R.ANOS:
        sih.grava_csv(_base(por_ano.get(a, []), a), os.path.join(raiz, R.BASE % a))


def _ids(ano, n, inicio=0):
    return ['%d%09d' % (ano, inicio + i) for i in range(n)]


def _arquivos(raiz):
    return {os.path.relpath(os.path.join(p, a), raiz): _bytes(os.path.join(p, a))
            for p, _, arqs in os.walk(raiz) for a in arqs}


def test_writes_synthetic_outcomes(tmp_path, capsys):
    """One row per id of each base file, in its order, with 01_sih's columns and text formats; death about 10%,
    COBRANCA 41 exactly for deaths, transfer about 3% of the others, else 12; whole days; the exit date from the
    admission date; values with two decimals. 11_estimacao reads them with no invalid value. The marker lists the md5
    of every file; the same seed gives the same bytes; a loud banner says the files are synthetic."""
    raiz = str(tmp_path / 'r')
    escreve_bases(raiz, {2019: _ids(2019, 20000), 2020: _ids(2020, 50), 2026: _ids(2026, 3)})
    assert R.main(['--raiz', raiz, '--semente', '7']) == 0
    texto = capsys.readouterr().out
    assert texto.count('SYNTHETIC OUTCOMES for a rehearsal') == 2 and texto.startswith('!' * 100)
    with open(os.path.join(raiz, R.MARCA), encoding='utf-8') as f:
        marca = json.load(f)
    assert R.MARCA == M.MARCA_SINTETICOS and marca['semente'] == 7
    assert sorted(marca['md5']) == sorted((R.DESFECHOS % a).replace(os.sep, '/') for a in R.ANOS)
    for a in R.ANOS:
        caminho = os.path.join(raiz, R.DESFECHOS % a)
        assert marca['md5'][(R.DESFECHOS % a).replace(os.sep, '/')] == \
            hashlib.md5(_bytes(caminho)).hexdigest()
        d = sih.le_derivado(caminho)
        b = sih.le_derivado(os.path.join(raiz, R.BASE % a))
        assert list(d.columns) == ['id_aih'] + sih.DESFECHO_COLS
        assert d['id_aih'].tolist() == b['id_aih'].tolist()
        if not len(d):
            continue
        assert d['morte'].isin(['0', '1']).all()
        assert ((d['cobranca'] == '41') == (d['morte'] == '1')).all()
        assert d.loc[d['morte'] == '0', 'cobranca'].isin(['31', '12']).all()
        assert d['dias_perm'].str.fullmatch(r'\d+').all() and d['uti_dias'].str.fullmatch(r'\d+').all()
        assert (d['uti_dias'].astype(int) <= d['dias_perm'].astype(int)).all()
        assert d['val_tot'].str.fullmatch(r'\d+\.\d{2}').all()
        entrada = pd.to_datetime(b['dt_inter'], format='%Y%m%d', errors='coerce')
        esperado = (entrada + pd.to_timedelta(d['dias_perm'].astype(int), unit='D')).dt.strftime('%Y%m%d')
        assert d['dt_saida'].tolist() == esperado.fillna('').tolist() and d['dt_saida'].iloc[0] == ''
    d = sih.le_derivado(os.path.join(raiz, R.DESFECHOS % 2019))
    assert abs((d['morte'] == '1').mean() - 0.10) < 0.015
    assert abs((d.loc[d['morte'] == '0', 'cobranca'] == '31').mean() - 0.03) < 0.008
    D, contas = M.le_desfechos(raiz)
    assert len(D['ids']) == 20053 and (contas['invalidos'] == 0).all()
    # the same seed, the same bytes; another seed, other draws
    outra = str(tmp_path / 'outra')
    escreve_bases(outra, {2019: _ids(2019, 20000), 2020: _ids(2020, 50), 2026: _ids(2026, 3)})
    R.escreve(outra, 7)
    for a in R.ANOS:
        assert _bytes(os.path.join(outra, R.DESFECHOS % a)) == \
            _bytes(os.path.join(raiz, R.DESFECHOS % a))
    assert not R.sinteticos(_base(_ids(2019, 100), 2019), 2019, 8).equals(
        R.sinteticos(_base(_ids(2019, 100), 2019), 2019, 7))


@pytest.mark.parametrize('caso', ['de_novo', 'parte_real', 'contagem_11', 'marca', 'sem_base'])
def test_refuses_where_outcomes_exist(tmp_path, capsys, caso):
    """Nothing is written (exit 1) where any file named desfechos_* exists under the root (earlier synthetic files,
    the parts of 01_sih.py, the count parts of 11), where the marker exists, or when a base file is missing."""
    raiz = str(tmp_path / 'r')
    escreve_bases(raiz, {2019: _ids(2019, 10)})
    if caso == 'de_novo':
        assert R.main(['--raiz', raiz]) == 0
    elif caso == 'parte_real':
        os.makedirs(os.path.join(raiz, sih.PASTA, 'partes'))
        open(os.path.join(raiz, sih.PASTA, 'partes', 'desfechos_RDGO1501.csv.gz'), 'wb').close()
    elif caso == 'contagem_11':
        os.makedirs(os.path.join(raiz, M.PARTES, 'x'))
        open(os.path.join(raiz, M.PARTES, 'x', 'desfechos__arquivos.csv'), 'wb').close()
    elif caso == 'marca':
        open(os.path.join(raiz, R.MARCA), 'w').close()
    else:
        os.remove(os.path.join(raiz, R.BASE % 2024))
    antes = _arquivos(raiz)
    capsys.readouterr()
    assert R.main(['--raiz', raiz]) == 1
    texto = capsys.readouterr().out
    assert 'REFUSED, nothing written' in texto and 'SYNTHETIC OUTCOMES' in texto
    assert _arquivos(raiz) == antes
    with pytest.raises(RuntimeError, match='refused'):
        R.escreve(raiz)
    assert _arquivos(raiz) == antes


def test_rehearsal_end_to_end(tmp_path):
    """A rehearsal in miniature: the synthetic world of tests/test_estimacao.py without outcome files, base files
    with the ids of its sample (and others), the synthetic outcomes of ensaio_desfechos, then 11_estimacao: it runs,
    says its outcomes are synthetic and records it, with every admission joined. An outcome file that is not the
    one the marker lists then stops 11 before any outcome file is read."""
    import test_estimacao as T
    raiz = str(tmp_path / 'r')
    am, _ = T.mundo()
    T.escreve_mundo(raiz, am, None)
    por_ano = {}
    for a, g in am.groupby('ano'):
        por_ano[int(a)] = list(g['id_aih']) + _ids(int(a), 20, 900000000)
    escreve_bases(raiz, por_ano)
    with contextlib.redirect_stdout(io.StringIO()):
        assert R.main(['--raiz', raiz]) == 0
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        assert M.main(['--raiz', raiz, '--b-wre', '19', '--teste']) == 0
    texto = log.getvalue()
    assert len(re.findall('REHEARSAL: .*SYNTHETIC', texto)) == 2
    with open(os.path.join(raiz, M.EXECUCAO), encoding='utf-8') as f:
        assert json.load(f)['desfechos_sinteticos'] is True
    desf = pd.read_csv(os.path.join(raiz, M.SAIDA_DESFECHOS))
    amostras = desf[desf['fonte'] != 'desfechos']
    assert (amostras['sem_linha'] == 0).all() and (amostras['invalidos'] == 0).all()
    est = pd.read_csv(os.path.join(raiz, M.SAIDA))
    assert est.loc[est['especificacao'] != 'c9b_sem_duvida', 'coef'].notna().all()
    assert (est.loc[est['familia'] == 'primaria', 'b_wre'] == 19).all()

    # a real-looking file staged into the rehearsal root: 11 stops before reading any outcome
    caminho = os.path.join(raiz, M.ARQ_DESFECHOS % 2019)
    d = sih.le_derivado(caminho)
    d.loc[0, 'morte'] = '1' if d.loc[0, 'morte'] == '0' else '0'
    sih.grava_csv(d, caminho)
    lidos = []
    ler = pd.read_csv
    try:
        pd.read_csv = lambda c, *a, **k: lidos.append(os.path.basename(str(c))) or ler(c, *a, **k)
        with pytest.raises(RuntimeError, match='must not be staged into a rehearsal root'):
            M.main(['--raiz', raiz, '--b-wre', '19', '--teste', '--sobrescrever'])
    finally:
        pd.read_csv = ler
    assert not [x for x in lidos if x.startswith('desfechos_')]
    assert np.isfinite(est['coef']).sum() > 0
