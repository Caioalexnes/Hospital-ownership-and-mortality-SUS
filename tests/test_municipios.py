"""Tests of code/03_municipios.py on small synthetic files with the real column names (no real file is read)."""
import importlib
import io
import json
import struct
import zipfile

import numpy as np
import pandas as pd
import pytest

mun = importlib.import_module('03_municipios')


# ---------------------------------------------------------------------------------------------- builders
def _dbf(caminho, campos, linhas):
    """Minimal DBF writer (character fields only)."""
    tam_cab = 32 + 32 * len(campos) + 1
    tam_reg = 1 + sum(t for _, t in campos)
    cab = struct.pack('<BBBBIHH20x', 3, 26, 11, 30, len(linhas), tam_cab, tam_reg)
    desc = b''.join(n.encode().ljust(11, b'\0') + b'C' + b'\0' * 4 + bytes([t]) + b'\0' * 15 for n, t in campos)
    corpo = b''.join(b' ' + b''.join(str(l[n]).encode('latin-1').ljust(t) for n, t in campos) for l in linhas)
    with open(caminho, 'wb') as f:
        f.write(cab + desc + b'\r' + corpo)


SEDES_CAMPOS = [('CD_MUN', 7), ('NM_LOCALID', 40), ('SCT_LOCALI', 20), ('LAT_LOCALI', 12), ('LONG_LOCAL', 12)]


def zip_sedes(caminho, tmp_path, linhas, nome='BR_Localidades_2022.dbf'):
    d = tmp_path / 'dbf_tmp'
    d.mkdir(exist_ok=True)
    _dbf(str(d / nome), SEDES_CAMPOS, linhas)
    with zipfile.ZipFile(caminho, 'w') as z:
        z.write(str(d / nome), nome)
        z.writestr(nome.replace('.dbf', '.shp'), b'not read')


def loc(cd, nome, sct, lat, lon):
    return dict(CD_MUN=cd, NM_LOCALID=nome, SCT_LOCALI=sct, LAT_LOCALI=lat, LONG_LOCAL=lon)


# base municipalities used by several tests (7-digit IBGE codes are real)
SEDES = [
    loc('5300108', 'Brasilia', 'Capital Federal', '-15.79', '-47.88'),
    loc('5208707', 'Goiania', 'Capital Estadual', '-16.68', '-49.25'),
    loc('5201405', 'Aparecida de Goiania', 'Sede Municipal', '-16.82', '-49.24'),
    loc('5201405', 'Vila Qualquer', 'Vila', '-1.0', '-1.0'),
    loc('4207007', 'Icara', 'Sede Municipal', '-28.71', '-49.30'),
    loc('4209409', 'Laguna', 'Sede Municipal', '-28.48', '-48.78'),
    loc('5106240', 'Nova Ubirata', 'Sede Municipal', '-12.99', '-55.26'),
    loc('5107925', 'Sorriso', 'Sede Municipal', '-12.54', '-55.71'),
    loc('4302105', 'Bento Goncalves', 'Sede Municipal', '-29.17', '-51.52'),
    loc('1504752', 'Mojui dos Campos', 'Sede Municipal', '-2.68', '-54.64'),
]
BASE7 = ['5300108', '5208707', '5201405', '4207007', '4209409', '5106240', '5107925', '4302105', '1504752']


def sidra(linhas, classe=False):
    cab = {'NC': 'Nivel Territorial (Codigo)', 'NN': 'Nivel Territorial', 'MC': 'Unidade de Medida (Codigo)',
           'MN': 'Unidade de Medida', 'V': 'Valor', 'D1C': 'Município (Código)', 'D1N': 'Município',
           'D2C': 'Variável (Código)', 'D2N': 'Variável', 'D3C': 'Ano (Código)', 'D3N': 'Ano'}
    if classe:
        cab.update({'D4C': 'Situação do domicílio (Código)', 'D4N': 'Situação do domicílio'})
    out = [cab]
    for l in linhas:
        r = {'NC': '6', 'NN': 'Município', 'MC': '45', 'MN': 'Pessoas', 'V': str(l[2]), 'D1C': l[0],
             'D1N': 'X - UF', 'D2C': '9324', 'D2N': 'Pop', 'D3C': str(l[1]), 'D3N': str(l[1])}
        if classe:
            r.update({'D4C': l[3], 'D4N': 'x'})
        out.append(r)
    return out


def pop_estimada(mapa):
    """mapa: munic7 -> {ano: valor} for the estimate years."""
    return sidra([(m, a, v) for m, d in mapa.items() for a, v in d.items()])


def censo(mapa):
    """mapa: munic7 -> (total, urbana, rural)."""
    linhas = []
    for m, (t, u, r) in mapa.items():
        linhas += [(m, 2022, t, '6795'), (m, 2022, u, '1'), (m, 2022, r, '2')]
    return sidra(linhas, classe=True)


def idhm_json(mapa, anos=('1991', '2000', '2010')):
    v = []
    for m, x in mapa.items():
        for a in anos:
            v.append({'SERCODIGO': 'ADH_IDHM', 'VALDATA': a + '-01-01T00:00:00-02:00', 'VALVALOR': x if a == '2010' else 0.1,
                      'NIVNOME': 'Municípios', 'TERCODIGO': m})
    return {'@odata.context': 'x', 'value': v}


ANOS_EST = [2015, 2016, 2017, 2018, 2019, 2020, 2021, 2024, 2025]


def pops(base):
    return {m: {a: base + i * 1000 + k for k, a in enumerate(ANOS_EST)} for i, m in enumerate(BASE7)}


def censos():
    return {m: (10000 + i, 8000 + i, 2000) for i, m in enumerate(BASE7)}


def regioes_df(codigos6, regiao='52001'):
    return pd.DataFrame({'munic': codigos6, 'regiao_saude': [regiao] * len(codigos6)})


# ---------------------------------------------------------------------------------------------- Step 1 tests
def test_six_digit_codes():
    assert mun.cod6('5300108') == '530010'
    assert mun.cod6('1100015') == '110001'
    assert mun.cod6(' 3550308 ') == '355030'
    assert mun.cod6('355030') == '355030'      # already six digits
    for ruim in ['', '12345', '12345678', 'abcdefg', None]:
        with pytest.raises(ValueError):
            mun.cod6(ruim)


def test_every_municipality_once(tmp_path):
    zip_sedes(str(tmp_path / 's.zip'), tmp_path, SEDES)
    sedes = mun.le_sedes(str(tmp_path / 's.zip'))
    assert len(sedes) == len(BASE7)
    out = mun.monta(sedes, mun.le_sidra(pop_estimada(pops(50000))), mun.le_sidra(censo(censos())),
                    mun.le_idhm(idhm_json({m: 0.7 for m in BASE7})), regioes_df([mun.cod6(m) for m in BASE7]))
    assert not out['munic'].duplicated().any()
    assert len(out) == len(sedes) == 9
    assert (out['munic'].str.len() == 6).all()
    assert not out['fora_da_base_de_sedes'].any()


def test_capital_listed_twice_at_the_same_point_is_kept_once(tmp_path):
    """The 2022 localities file lists each state capital as "Capital Estadual" and as "Sede Municipal" with the same
    point (e.g. Porto Velho, 1100205): one seat, flagged as capital."""
    zip_sedes(str(tmp_path / 's.zip'), tmp_path, SEDES + [loc('5208707', 'Goiania', 'Sede Municipal', '-16.68',
                                                                '-49.25')])
    s = mun.le_sedes(str(tmp_path / 's.zip')).set_index('munic7')
    assert len(s) == len(BASE7) and s.loc['5208707', 'capital']
    assert s.loc['5208707', 'lat'] == pytest.approx(-16.68)


def test_duplicate_seat_is_an_error(tmp_path):
    zip_sedes(str(tmp_path / 's.zip'), tmp_path, SEDES + [loc('4207007', 'Icara', 'Sede Municipal', '-28.7', '-49.3')])
    with pytest.raises(ValueError, match='duplicate'):
        mun.le_sedes(str(tmp_path / 's.zip'))


# ---------------------------------------------------------------------------------------------- readers
def test_le_sedes_keeps_seats_and_capitals_only(tmp_path):
    zip_sedes(str(tmp_path / 's.zip'), tmp_path, SEDES)
    s = mun.le_sedes(str(tmp_path / 's.zip')).set_index('munic7')
    assert set(s.index) == set(BASE7)                      # the 'Vila' row is dropped
    assert s.loc['5300108', 'capital'] and s.loc['5208707', 'capital']
    assert not s.loc['5201405', 'capital']
    assert s.loc['5201405', 'uf'] == 'GO' and s.loc['4207007', 'uf'] == 'SC' and s.loc['5300108', 'uf'] == 'DF'
    assert s.loc['5208707', 'lat'] == pytest.approx(-16.68) and s.loc['5208707', 'lon'] == pytest.approx(-49.25)


def test_le_sedes_missing_column_raises(tmp_path):
    d = tmp_path / 'x'
    d.mkdir()
    _dbf(str(d / 'a.dbf'), [('CD_MUN', 7), ('SCT_LOCALI', 20)], [dict(CD_MUN='1100015', SCT_LOCALI='Sede Municipal')])
    with zipfile.ZipFile(str(tmp_path / 's.zip'), 'w') as z:
        z.write(str(d / 'a.dbf'), 'a.dbf')
    with pytest.raises(KeyError):
        mun.le_sedes(str(tmp_path / 's.zip'))


def test_le_sidra_estimates_and_census():
    p = mun.le_sidra(pop_estimada({'5300108': {2015: 2914830, 2025: 3094325}, '1100015': {2015: '...', 2024: 21}}))
    assert set(p.columns) >= {'munic7', 'ano', 'valor'}
    a = p.set_index(['munic7', 'ano'])['valor']
    assert a[('5300108', 2015)] == 2914830 and a[('5300108', 2025)] == 3094325
    assert np.isnan(a[('1100015', 2015)])                  # '...' is missing, not zero
    c = mun.le_sidra(censo({'5300108': (2817381, 2800000, 17381)}))
    assert c.set_index('classe')['valor'].to_dict() == {'6795': 2817381, '1': 2800000, '2': 17381}


def test_le_sidra_without_expected_column_raises():
    with pytest.raises(KeyError):
        mun.le_sidra([{'V': 'Valor', 'D1C': 'Outra coisa'}, {'V': '1', 'D1C': 'x'}])


def test_le_idhm_takes_2010_only():
    d = mun.le_idhm(idhm_json({'5300108': 0.824, '1100015': 0.641}))
    assert d.set_index('munic7')['idhm'].to_dict() == {'5300108': 0.824, '1100015': 0.641}


# ---------------------------------------------------------------------------------------------- population
def test_population_years_census_2022_and_interpolated_2023(tmp_path):
    zip_sedes(str(tmp_path / 's.zip'), tmp_path, SEDES)
    sedes = mun.le_sedes(str(tmp_path / 's.zip'))
    est = pops(50000)
    cen = censos()
    out = mun.monta(sedes, mun.le_sidra(pop_estimada(est)), mun.le_sidra(censo(cen)),
                    mun.le_idhm(idhm_json({m: 0.7 for m in BASE7})), regioes_df([mun.cod6(m) for m in BASE7]))
    r = out.set_index('munic7').loc['5201405']
    assert r['populacao_2015'] == est['5201405'][2015] and r['populacao_2021'] == est['5201405'][2021]
    assert r['populacao_2022'] == cen['5201405'][0]
    assert r['populacao_2024'] == est['5201405'][2024] and r['populacao_2025'] == est['5201405'][2025]
    assert r['populacao_2023'] == pytest.approx((cen['5201405'][0] + est['5201405'][2024]) / 2)
    assert out['populacao_2023_interpolada'].all()      # every row of this synthetic set has 2022 and 2024
    assert r['urbanizacao'] == pytest.approx(cen['5201405'][1] / cen['5201405'][0])
    assert out['urbanizacao'].between(0, 1).all()


# ---------------------------------------------------------------------------------------------- IDHM and special cases
def sedes_com_novos(tmp_path):
    extra = [loc('4220000', 'Balneario Rincao', 'Sede Municipal', '-28.83', '-49.24'),
             loc('4314548', 'Pinto Bandeira', 'Sede Municipal', '-29.10', '-51.45')]
    zip_sedes(str(tmp_path / 's.zip'), tmp_path, SEDES + extra)
    return mun.le_sedes(str(tmp_path / 's.zip'))


def test_idhm_from_origin_for_new_municipalities(tmp_path):
    sedes = sedes_com_novos(tmp_path)
    todos = BASE7 + ['4220000', '4314548']
    p = pops(1000)
    p['4220000'] = p['5201405']
    p['4314548'] = p['5201405']
    c = censos()
    c['4220000'] = (10, 5, 5)
    c['4314548'] = (10, 5, 5)
    # no IDHM for 4220000 (Balneario Rincao, from Icara), 4314548 (Pinto Bandeira, from Bento Goncalves)
    # and 1504752 (Mojui dos Campos: law number not documented, so it stays empty)
    idhm = {m: 0.5 + i / 100 for i, m in enumerate(BASE7) if m != '1504752'}
    out = mun.monta(sedes, mun.le_sidra(pop_estimada(p)), mun.le_sidra(censo(c)), mun.le_idhm(idhm_json(idhm)),
                    regioes_df([mun.cod6(m) for m in todos])).set_index('munic7')
    assert out.loc['4220000', 'idhm'] == out.loc['4207007', 'idhm'] and out.loc['4220000', 'idhm_de_origem']
    assert out.loc['4314548', 'idhm'] == out.loc['4302105', 'idhm'] and out.loc['4314548', 'idhm_de_origem']
    assert not out.loc['4207007', 'idhm_de_origem']
    assert np.isnan(out.loc['1504752', 'idhm']) and not out.loc['1504752', 'idhm_de_origem']
    assert out.loc['1504752', 'idhm_ausente'] and not out.loc['4207007', 'idhm_ausente']


def test_municipality_outside_seats_file_is_added_with_flag(tmp_path):
    # Boa Esperanca do Norte (5101837), installed 2025: in the 2025 estimate, not in the 2022 seats file;
    # coordinates from Nova Ubirata (5106240, 80% of the territory), IDHM from the same.
    zip_sedes(str(tmp_path / 's.zip'), tmp_path, SEDES)
    sedes = mun.le_sedes(str(tmp_path / 's.zip'))
    p = pops(1000)
    p['5101837'] = {2025: 5800}
    c = censos()
    out = mun.monta(sedes, mun.le_sidra(pop_estimada(p)), mun.le_sidra(censo(c)),
                    mun.le_idhm(idhm_json({m: 0.7 for m in BASE7})),
                    regioes_df([mun.cod6(m) for m in BASE7] + ['510183'])).set_index('munic7')
    assert len(out) == len(sedes) + 1
    assert out['fora_da_base_de_sedes'].sum() == 1
    r = out.loc['5101837']
    assert r['fora_da_base_de_sedes'] and r['munic'] == '510183' and r['uf'] == 'MT'
    assert r['lat'] == out.loc['5106240', 'lat'] and r['lon'] == out.loc['5106240', 'lon'] and r['coord_de_origem']
    assert r['populacao_2025'] == 5800 and np.isnan(r['populacao_2015'])
    assert r['idhm'] == 0.7 and r['idhm_de_origem']


def test_municipality_outside_seats_file_without_documented_origin_has_no_coordinates(tmp_path):
    zip_sedes(str(tmp_path / 's.zip'), tmp_path, SEDES)
    sedes = mun.le_sedes(str(tmp_path / 's.zip'))
    p = pops(1000)
    p['3199999'] = {2025: 100}                       # invented code, no documented origin
    out = mun.monta(sedes, mun.le_sidra(pop_estimada(p)), mun.le_sidra(censo(censos())),
                    mun.le_idhm(idhm_json({m: 0.7 for m in BASE7})), regioes_df([mun.cod6(m) for m in BASE7]))
    r = out.set_index('munic7').loc['3199999']
    assert r['fora_da_base_de_sedes'] and np.isnan(r['lat']) and np.isnan(r['lon']) and not r['coord_de_origem']
    assert np.isnan(r['idhm']) and r['idhm_ausente']


def test_origins_table_points_to_seats_in_the_same_state():
    # every documented origin: the new municipality and its origin are in the same UF (first two digits)
    for novo, o in mun.ORIGENS.items():
        assert novo[:2] == o['origem'][:2], novo
        assert o['lei'] and o['origem'] in mun.ORIGENS_NOMES


# ---------------------------------------------------------------------------------------------- health regions
REG_CAMPOS = [('CO_MUNICIP', 6), ('CO_REGSAUD', 5)]


def zip_regioes(caminho, tmp_path, membro, campos, linhas):
    d = tmp_path / 'reg_tmp'
    d.mkdir(exist_ok=True)
    _dbf(str(d / 'x.dbf'), campos, linhas)
    with zipfile.ZipFile(caminho, 'w') as z:
        z.write(str(d / 'x.dbf'), membro)
        z.writestr('tb_regsaud.dbf', b'not read')


def test_le_regioes_from_tb_municip_dbf(tmp_path):
    zip_regioes(str(tmp_path / 'r.zip'), tmp_path, 'TABELAS/TB_MUNICIP.DBF', REG_CAMPOS,
                [dict(CO_MUNICIP='530010', CO_REGSAUD='53001'), dict(CO_MUNICIP='520870', CO_REGSAUD='52005'),
                 dict(CO_MUNICIP='110001', CO_REGSAUD='')])
    r = mun.le_regioes(str(tmp_path / 'r.zip')).set_index('munic')['regiao_saude']
    assert r.to_dict() == {'530010': '53001', '520870': '52005', '110001': ''}


def test_le_regioes_from_tb_municip_csv_with_seven_digit_code(tmp_path):
    with zipfile.ZipFile(str(tmp_path / 'r.zip'), 'w') as z:
        z.writestr('tb_municip.csv', 'CO_MUNICIP;CO_REGSAUD;DS_NOME\n5300108;53001;BRASILIA\n')
    r = mun.le_regioes(str(tmp_path / 'r.zip')).set_index('munic')['regiao_saude']
    assert r.to_dict() == {'530010': '53001'}


def test_le_regioes_unknown_layout_raises_with_column_list(tmp_path):
    zip_regioes(str(tmp_path / 'r.zip'), tmp_path, 'tb_municip.dbf', [('AAA', 6), ('BBB', 5)],
                [dict(AAA='530010', BBB='53001')])
    with pytest.raises(KeyError, match='AAA'):
        mun.le_regioes(str(tmp_path / 'r.zip'))


def test_le_regioes_no_tb_municip_raises(tmp_path):
    with zipfile.ZipFile(str(tmp_path / 'r.zip'), 'w') as z:
        z.writestr('tb_uf.dbf', b'x')
    with pytest.raises(KeyError, match='tb_municip'):
        mun.le_regioes(str(tmp_path / 'r.zip'))


# ---------------------------------------------------------------------------------------------- whole run
def test_end_to_end_on_synthetic_raw_files(tmp_path):
    raw = tmp_path / 'data' / 'raw' / 'municipios'
    raw.mkdir(parents=True)
    zip_sedes(str(raw / 'ibge_localidades_2022_shp.zip'), tmp_path, SEDES)
    p = pops(50000)
    p['5101837'] = {2025: 5800}
    (raw / 'ibge_sidra_6579_populacao_estimada.json').write_text(json.dumps(pop_estimada(p)))
    (raw / 'ibge_sidra_9923_censo2022_situacao_domicilio.json').write_text(json.dumps(censo(censos())))
    (raw / 'ipeadata_adh_idhm.json').write_text(json.dumps(idhm_json({m: 0.7 for m in BASE7})))
    zip_regioes(str(raw / 'datasus_base_territorial_2026_06.zip'), tmp_path, 'tb_municip.dbf', REG_CAMPOS,
                [dict(CO_MUNICIP=mun.cod6(m), CO_REGSAUD='52001') for m in BASE7])
    mun.principal(str(tmp_path))
    out = pd.read_csv(str(tmp_path / 'data' / 'derived' / 'municipios.csv.gz'), dtype=str, keep_default_na=False)
    assert list(out.columns[:6]) == ['munic', 'munic7', 'uf', 'regiao_saude', 'lat', 'lon']
    for c in ['populacao_2015', 'populacao_2022', 'populacao_2023', 'populacao_2025', 'urbanizacao', 'idhm', 'capital',
              'fora_da_base_de_sedes', 'populacao_2023_interpolada', 'idhm_de_origem']:
        assert c in out.columns
    assert len(out) == 10 and not out['munic'].duplicated().any()
    assert (out['munic'].str.len() == 6).all()
    assert out.set_index('munic').loc['510183', 'fora_da_base_de_sedes'] == 'True'
    assert out.set_index('munic').loc['530010', 'capital'] == 'True'
    assert out.set_index('munic').loc['520140', 'regiao_saude'] == '52001'
    assert out.set_index('munic').loc['510183', 'regiao_saude'] == ''     # absent from tb_municip: empty, not guessed


# ---------------------------------------------------------------------------------------------- fix round 1
def test_sidra_non_numeric_value_raises():
    with pytest.raises(ValueError, match='non-numeric'):
        mun.le_sidra(pop_estimada({'5300108': {2015: 'abc'}}))
    mun.le_sidra(pop_estimada({'5300108': {2015: 'X', 2016: '-', 2017: '..'}}))     # placeholders are fine


def test_missing_year_or_census_class_raises(tmp_path):
    zip_sedes(str(tmp_path / 's.zip'), tmp_path, SEDES)
    sedes = mun.le_sedes(str(tmp_path / 's.zip'))
    est = pops(1000)
    sem_2021 = {m: {a: v for a, v in d.items() if a != 2021} for m, d in est.items()}
    args = (mun.le_sidra(censo(censos())), mun.le_idhm(idhm_json({m: 0.7 for m in BASE7})),
            regioes_df([mun.cod6(m) for m in BASE7]))
    with pytest.raises(KeyError, match='2021'):
        mun.monta(sedes, mun.le_sidra(pop_estimada(sem_2021)), *args)
    c = censo(censos())
    c = [c[0]] + [l for l in c[1:] if l['D4C'] != '1']
    with pytest.raises(KeyError, match='classes'):
        mun.monta(sedes, mun.le_sidra(pop_estimada(est)), mun.le_sidra(c), args[1], args[2])


def test_gap_flags_and_interpolation_flag_only_where_computed(tmp_path):
    ruim = [loc('5201405', 'Aparecida', 'Sede Municipal', '', '-49.24')] + [l for l in SEDES if l['CD_MUN'] != '5201405']
    zip_sedes(str(tmp_path / 's.zip'), tmp_path, ruim)
    sedes = mun.le_sedes(str(tmp_path / 's.zip'))
    est = pops(1000)
    del est['5208707'][2024]                              # no 2024 -> no interpolated 2023
    cen = censos()
    out = mun.monta(sedes, mun.le_sidra(pop_estimada(est)), mun.le_sidra(censo(cen)),
                    mun.le_idhm(idhm_json({m: 0.7 for m in BASE7})),
                    regioes_df([mun.cod6(m) for m in BASE7])).set_index('munic7')
    assert out.loc['5201405', 'coord_ausente'] and not out.loc['5208707', 'coord_ausente']
    assert out.loc['5208707', 'populacao_incompleta'] and not out.loc['5201405', 'populacao_incompleta']
    assert np.isnan(out.loc['5208707', 'populacao_2023']) and not out.loc['5208707', 'populacao_2023_interpolada']
    assert out.loc['5201405', 'populacao_2023_interpolada']


def test_unknown_state_prefix_raises(tmp_path):
    zip_sedes(str(tmp_path / 's.zip'), tmp_path, SEDES + [loc('9900001', 'X', 'Sede Municipal', '-1', '-1')])
    with pytest.raises(ValueError, match='state prefix'):
        mun.le_sedes(str(tmp_path / 's.zip'))
