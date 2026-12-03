"""Capable hospitals, distance to the nearest capable hospital of each ownership type, and the instruments.

Reads data/derived/sih/volume_hospital.csv.gz (cnes, ano, condicao, n), data/derived/hospitais_mes.csv.gz and
data/derived/municipios.csv.gz and writes data/derived/distancias.csv.gz (gzip CSV; a check writes its own file,
arquivo_saida, below): one row per residence municipality (every row of municipios.csv.gz), year (2015-2025) and
condition (iam, avc, ic, pneumonia):

  munic, uf, ano, condicao, d_publico, d_filantropico, d_lucrativo, d_oss, d_qualquer   (km, great circle)
  d_publico_oss: distance to the nearest capable hospital that is public or OSS (the two-type design)
  z_filantropico = d_publico - d_filantropico, z_lucrativo = d_publico - d_lucrativo, z_oss = d_publico - d_oss
      (three types: OSS is a type of its own)
  z2_filantropico = d_publico_oss - d_filantropico, z2_lucrativo = d_publico_oss - d_lucrativo (two types: OSS
      joins public; the rule of user decision 1 chooses between the designs by the OSS conditional F, Task 10)
  fora_da_uf_<tipo> (publico, filantropico, lucrativo, oss, qualquer, publico_oss): True when the nearest capable
  hospital of that type lies in another state than the municipality
  sem_coord_municipio: the municipality has no coordinates (all its distances are empty)

Rules (details: pap/implementation_notes.md, entry of 30/11/2026, distances and instruments):
  * Capable hospital: at least `minimo` (default 12, option --minimo) urgent adult admissions of the condition in
    the year (volume_hospital.csv.gz, years of admission 2015-2025 only; its CNES padded to 7 digits as in
    hospitais_mes), so the capable set depends on year and condition. A --minimo other than 12 writes
    distancias_minimo<N>.csv.gz (PAP Check 4), never the main file.
  * Type of a hospital in a year (for distances only): the type it holds in most of that year's months in
    hospitais_mes; ties go to the type of the latest month. 'indefinido' hospitals are not candidates (counted).
    --variante (PAP Check 9: so_contratos, sem_duvida, continuo; default principal) first gives each hospital-month
    the type of that OSS definition (02_hospitais.tipo_variante; under sem_duvida a doubtful month is 'indefinido', so
    a hospital doubtful in most months of a year is not a candidate that year) and writes
    distancias_<variante>.csv.gz, never the main file. One check per run: --variante with a --minimo other than 12
    raises (notes, entry of 03/12/2026, sample variants of the checks).
  * Location: the CNES coordinates (latest month of the year with a coordinate); when missing, the seat of the
    hospital's municipality from municipios.csv.gz (flag coord_do_municipio); a hospital with neither is dropped
    from the candidates and counted. Hospitals in the volume file but not in hospitais_mes are dropped and counted.
  * The search is national (the nearest hospital of the type anywhere in Brazil). d_qualquer is over the four
    types (not 'indefinido'); d_publico_oss over public and OSS hospitals.
  * If a type has no capable hospital in a year and condition, its distance (and the instrument that uses it) is
    NaN, its fora_da_uf flag is False, and a WARNING names the year, condition and type.
  * Distances: scipy cKDTree on 3D unit vectors; the chord found is converted to the great-circle distance
    2 R asin(chord / 2) with R = 6371.0088 km (IUGG mean Earth radius). haversine_km uses the same radius.
  * Residence codes that are invalid (000000, empty, not 6 digits, not in municipios) have no row here;
    motivo_residencia gives the reason of each code for the sample task (code/06_amostra.py), and
    conta_residencias_invalidas counts them by reason.

Usage (repository root): python code/04_distancias.py [--minimo 12 | --variante V] [--raiz DIR]
"""
import argparse
import importlib
import os
import sys

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
RAIZ = os.path.normpath(os.path.join(AQUI, '..'))
hosp = importlib.import_module('02_hospitais')

RAIO_TERRA_KM = 6371.0088
TIPOS = ('publico', 'filantropico', 'lucrativo', 'oss')
PUBLICO_OSS = ('publico', 'oss')                 # the reference group of the two-type design
TIPOS2 = ('filantropico', 'lucrativo')           # the endogenous types of the two-type design
CONDICOES = ('iam', 'avc', 'ic', 'pneumonia')
ANOS = tuple(range(2015, 2026))
MINIMO = 12
ARQ_VOLUME = 'data/derived/sih/volume_hospital.csv.gz'
ARQ_HOSPITAIS = 'data/derived/hospitais_mes.csv.gz'
ARQ_MUNICIPIOS = 'data/derived/municipios.csv.gz'
SAIDA = 'data/derived/distancias.csv.gz'
SAIDA_MINIMO = 'data/derived/distancias_minimo%d.csv.gz'
SAIDA_VARIANTE = 'data/derived/distancias_%s.csv.gz'
VARIANTES = hosp.VARIANTES


def haversine_km(lat1, lon1, lat2, lon2):
    """Great-circle distance in km (haversine), Earth radius 6371.0088 km."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    return 2 * RAIO_TERRA_KM * np.arcsin(np.sqrt(a))


def _vetores(lat, lon):
    la, lo = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    return np.column_stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)])


def _corda_para_km(corda):
    return 2 * RAIO_TERRA_KM * np.arcsin(np.clip(corda / 2, 0, 1))


def tipo_no_ano(hospitais):
    """One row per hospital and year: tipo (most months; ties to the latest month), and uf, munic, lat, lon
    (latest month of the year that has a value)."""
    h = hospitais.copy()
    h['ano'] = h['competencia'].astype(str).str[:4].astype(int)
    h['lat'] = pd.to_numeric(h['lat'], errors='coerce')
    h['lon'] = pd.to_numeric(h['lon'], errors='coerce')
    h = h.sort_values(['cnes', 'competencia'])
    t = h.groupby(['cnes', 'ano', 'tipo'], as_index=False).agg(meses=('competencia', 'size'),
                                                                ultimo=('competencia', 'max'))
    t = t.sort_values(['cnes', 'ano', 'meses', 'ultimo']).drop_duplicates(['cnes', 'ano'], keep='last')
    loc = h.groupby(['cnes', 'ano'], as_index=False)[['uf', 'munic', 'lat', 'lon']].last()
    return t[['cnes', 'ano', 'tipo']].merge(loc, on=['cnes', 'ano'], how='left')


def capazes(volume, hospitais, minimo=MINIMO, municipios=None, relatorio=None):
    """Hospitals with at least `minimo` urgent adult admissions of the condition in the year, with the type they
    hold that year and their location. Columns: cnes, ano, condicao, n, tipo, uf, munic, lat, lon,
    coord_do_municipio. Rows dropped (counted in `relatorio`, a dict, when given): sem_cadastro (not in
    hospitais), indefinido (type undefined), sem_localizacao (no coordinate and no municipality seat)."""
    v = volume[volume['n'] >= minimo]
    ha = tipo_no_ano(hospitais)
    m = v.merge(ha, on=['cnes', 'ano'], how='left', indicator=True)
    sem_cad = m['_merge'] == 'left_only'
    m = m[~sem_cad].drop(columns='_merge')
    indef = m['tipo'] == 'indefinido'
    m = m[~indef].copy()
    m['coord_do_municipio'] = False
    falta = m['lat'].isna() | m['lon'].isna()
    if municipios is not None and falta.any():
        sede = municipios.set_index('munic')[['lat', 'lon']]
        la = m.loc[falta, 'munic'].map(sede['lat'])
        lo = m.loc[falta, 'munic'].map(sede['lon'])
        ok = la.notna() & lo.notna()
        m.loc[ok[ok].index, 'lat'] = la[ok]
        m.loc[ok[ok].index, 'lon'] = lo[ok]
        m.loc[ok[ok].index, 'coord_do_municipio'] = True
    sem_loc = m['lat'].isna() | m['lon'].isna()
    m = m[~sem_loc].reset_index(drop=True)
    if relatorio is not None:
        relatorio.update(sem_cadastro=int(sem_cad.sum()), indefinido=int(indef.sum()),
                         sem_localizacao=int(sem_loc.sum()))
    return m[['cnes', 'ano', 'condicao', 'n', 'tipo', 'uf', 'munic', 'lat', 'lon', 'coord_do_municipio']]


def _mais_proximo(alvo_vet, hosp_lat, hosp_lon):
    """(distance km, index of the nearest hospital) for each row of alvo_vet."""
    corda, idx = cKDTree(_vetores(hosp_lat, hosp_lon)).query(alvo_vet, k=1)
    return _corda_para_km(corda), idx


def distancias(cap, municipios, anos=ANOS, condicoes=CONDICOES):
    """Distance table, one row per municipality, year and condition (see module docstring)."""
    mu = municipios.reset_index(drop=True)
    tem = (mu['lat'].notna() & mu['lon'].notna()).to_numpy()
    vet = _vetores(mu.loc[tem, 'lat'], mu.loc[tem, 'lon'])
    uf_mun = mu['uf'].to_numpy()
    blocos = []
    for ano in anos:
        for cond in condicoes:
            c = cap[(cap['ano'] == ano) & (cap['condicao'] == cond)]
            bl = pd.DataFrame({'munic': mu['munic'], 'uf': mu['uf'], 'ano': ano, 'condicao': cond,
                               'sem_coord_municipio': ~tem})
            grupos = ([(t, c[c['tipo'] == t]) for t in TIPOS] + [('qualquer', c)]
                      + [('publico_oss', c[c['tipo'].isin(PUBLICO_OSS)])])
            for nome, sub in grupos:
                d = np.full(len(mu), np.nan)
                fora = np.zeros(len(mu), bool)
                if len(sub) and tem.any():
                    dk, idx = _mais_proximo(vet, sub['lat'], sub['lon'])
                    d[tem] = dk
                    fora[tem] = sub['uf'].to_numpy()[idx] != uf_mun[tem]
                elif nome != 'qualquer' and not len(sub):
                    print('WARNING: no capable %s hospital in %d for %s: d_%s is empty and the instrument '
                          'cannot be built for this cell' % (nome, ano, cond, nome))
                elif nome == 'qualquer':
                    print('WARNING: no capable hospital of any type in %d for %s' % (ano, cond))
                bl['d_' + nome] = d
                bl['fora_da_uf_' + nome] = fora
            blocos.append(bl)
    out = pd.concat(blocos, ignore_index=True)
    for t in TIPOS[1:]:
        out['z_' + t] = out['d_publico'] - out['d_' + t]
    for t in TIPOS2:
        out['z2_' + t] = out['d_publico_oss'] - out['d_' + t]
    return out[COLUNAS]


COLUNAS = (['munic', 'uf', 'ano', 'condicao'] + ['d_' + t for t in TIPOS] + ['d_qualquer', 'd_publico_oss']
           + ['z_' + t for t in TIPOS[1:]] + ['z2_' + t for t in TIPOS2] + ['fora_da_uf_' + t for t in TIPOS]
           + ['fora_da_uf_qualquer', 'fora_da_uf_publico_oss', 'sem_coord_municipio'])


MOTIVOS_RESIDENCIA = ('vazio', 'formato_invalido', 'codigo_zero', 'fora_de_municipios')


def motivo_residencia(munic_res, municipios):
    """For each residence code of `munic_res`, the reason it has no row in the distance table, '' when it has one:
    vazio (missing or blank), formato_invalido (not 6 digits), codigo_zero (000000), fora_de_municipios (6 digits
    but not in municipios). Returns a Series of text aligned with `munic_res`."""
    s = munic_res.astype('string').str.strip()
    vazio = (s.isna() | (s == '')).fillna(True).to_numpy(bool)
    formato = ~vazio & ~s.str.fullmatch(r'\d{6}').fillna(False).to_numpy(bool)
    zero = ~vazio & ~formato & (s == '000000').fillna(False).to_numpy(bool)
    fora = ~vazio & ~formato & ~zero & ~s.isin(set(municipios['munic'])).to_numpy(bool)
    return pd.Series(np.select([vazio, formato, zero, fora], MOTIVOS_RESIDENCIA, default=''), index=munic_res.index,
                     dtype=object)


def conta_residencias_invalidas(munic_res, municipios):
    """Counts, by reason (motivo_residencia), the residence codes of `munic_res` that have no row in the distance
    table. Returns a Series indexed by reason (all four reasons, zeros included)."""
    m = motivo_residencia(munic_res, municipios)
    return pd.Series({r: int((m == r).sum()) for r in MOTIVOS_RESIDENCIA})


def le_volume(caminho, anos=ANOS):
    """volume_hospital.csv.gz with the CNES padded to 7 digits (cnes7, as in hospitais_mes) and only the years of
    admission `anos`. Returns (frame, rows of other years)."""
    v = pd.read_csv(caminho, dtype={'cnes': str})
    v['cnes'] = v['cnes'].map(hosp.cnes7)
    fica = v['ano'].isin(list(anos))
    return v[fica].reset_index(drop=True), int((~fica).sum())


def arquivo_saida(minimo=MINIMO, variante='principal'):
    """The distance file of a run, relative to the root: SAIDA (minimum 12, main OSS definition), SAIDA_MINIMO for
    another minimum (PAP Check 4) or SAIDA_VARIANTE for an OSS variant (Check 9). One check at a time: ValueError when
    a variant comes with a minimum other than 12, or for an unknown variant."""
    if variante not in VARIANTES:
        raise ValueError('unknown OSS variant %r: expected one of %s' % (variante, ', '.join(VARIANTES)))
    if variante != 'principal' and minimo != MINIMO:
        raise ValueError('one check at a time: --variante %s with --minimo %d' % (variante, minimo))
    if variante != 'principal':
        return SAIDA_VARIANTE % variante
    return SAIDA if minimo == MINIMO else SAIDA_MINIMO % minimo


def principal(raiz=RAIZ, minimo=MINIMO, variante='principal'):
    saida = arquivo_saida(minimo, variante)
    volume, fora = le_volume(os.path.join(raiz, ARQ_VOLUME))
    # nat_jur as text: one blank code would otherwise make the column numeric ('1023' read as 1023.0, not a valid code)
    hosp_mes = pd.read_csv(os.path.join(raiz, ARQ_HOSPITAIS),
                           dtype={'cnes': str, 'competencia': str, 'munic': str, 'nat_jur': str},
                           keep_default_na=False, na_values=[''])
    mun = pd.read_csv(os.path.join(raiz, ARQ_MUNICIPIOS), dtype={'munic': str})
    rel = {}
    if variante != 'principal':
        tipo = hosp.tipo_variante(hosp_mes, variante)
        mudou = (tipo != hosp_mes['tipo']).to_numpy()
        print('OSS variant %s: %d hospital-months (%d hospitals) change type; by type before and after:'
              % (variante, mudou.sum(), hosp_mes.loc[mudou, 'cnes'].nunique()))
        print(pd.DataFrame({'antes': hosp_mes['tipo'].to_numpy()[mudou], 'depois': tipo.to_numpy()[mudou]})
              .value_counts().to_string())
        hosp_mes['tipo'] = tipo
    print('volume rows outside the years of admission %d-%d (left out): %d' % (ANOS[0], ANOS[-1], fora))
    cap = capazes(volume, hosp_mes, minimo, municipios=mun, relatorio=rel)
    print('minimum urgent adult admissions: %d; capable hospital-year-conditions: %d' % (minimo, len(cap)))
    print('dropped (hospital-year-conditions): not in hospitais_mes %d, tipo indefinido %d, no location %d'
          % (rel['sem_cadastro'], rel['indefinido'], rel['sem_localizacao']))
    print('located by the municipality seat: %d' % int(cap['coord_do_municipio'].sum()))
    out = distancias(cap, mun)
    destino = os.path.join(raiz, saida)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    tmp = destino + '.tmp%d' % os.getpid()
    out.to_csv(tmp, index=False, compression={'method': 'gzip', 'mtime': 0}, float_format='%.6g')
    os.replace(tmp, destino)
    print('municipalities without coordinates: %d' % int(mun['lat'].isna().sum()))
    print('rows: %d' % len(out))
    print(out.groupby(['ano', 'condicao'])[['d_publico', 'd_filantropico', 'd_lucrativo', 'd_oss', 'd_publico_oss']]
          .median().round(1).to_string())
    print('written: %s' % destino)
    return destino


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', default=RAIZ)
    ap.add_argument('--minimo', type=int, default=MINIMO,
                    help='minimum admissions of a capable hospital (another value writes distancias_minimo<N>)')
    ap.add_argument('--variante', default='principal',
                    help='OSS definition (%s; another than principal writes distancias_<variante>)'
                    % ', '.join(VARIANTES))
    a = ap.parse_args(argv)
    principal(a.raiz, a.minimo, a.variante)
    return 0


if __name__ == '__main__':
    sys.exit(main())
