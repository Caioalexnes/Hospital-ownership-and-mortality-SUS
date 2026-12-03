"""Tests of code/04_distancias.py on toy maps (no real file is read)."""
import importlib

import numpy as np
import pandas as pd
import pytest

dis = importlib.import_module('04_distancias')


def mun(linhas):
    return pd.DataFrame(linhas, columns=['munic', 'uf', 'lat', 'lon'])


def hosp(linhas, meses=('202001',)):
    """linhas: (cnes, tipo, uf, munic, lat, lon); one row per month in meses."""
    rows = []
    for cnes, tipo, uf, munic, lat, lon in linhas:
        for m in meses:
            rows.append(dict(cnes=cnes, competencia=m, tipo=tipo, uf=uf, munic=munic, lat=lat, lon=lon,
                             motivo_sem_coord='' if pd.notna(lat) else 'ausente'))
    return pd.DataFrame(rows)


def vol(linhas):
    return pd.DataFrame(linhas, columns=['cnes', 'ano', 'condicao', 'n'])


def test_haversine():
    # seats of Sao Paulo and Rio de Janeiro
    d = dis.haversine_km(-23.5505, -46.6333, -22.9068, -43.1729)
    assert d == pytest.approx(357, abs=5)


def test_nearest_by_type():
    # residents on the equator at lon 0; one hospital of each type east of them at growing distances
    m = mun([('000001', 'AA', 0.0, 0.0)])
    h = hosp([('1', 'publico', 'AA', '000001', 0.0, 1.0), ('2', 'publico', 'AA', '000001', 0.0, 3.0),
              ('3', 'filantropico', 'AA', '000001', 0.0, 2.0), ('4', 'lucrativo', 'AA', '000001', 0.0, 4.0),
              ('5', 'oss', 'AA', '000001', 0.0, 0.5)])
    v = vol([(c, 2020, 'iam', 20) for c in '12345'])
    cap = dis.capazes(v, h, 12)
    out = dis.distancias(cap, m, [2020], ['iam'])
    r = out.iloc[0]
    um = dis.haversine_km(0, 0, 0, 1)
    assert r['d_publico'] == pytest.approx(um, rel=1e-6)
    assert r['d_filantropico'] == pytest.approx(2 * um, rel=1e-6)
    assert r['d_lucrativo'] == pytest.approx(4 * um, rel=1e-6)
    assert r['d_oss'] == pytest.approx(0.5 * um, rel=1e-6)
    assert r['d_qualquer'] == pytest.approx(0.5 * um, rel=1e-6)
    assert r['z_filantropico'] == pytest.approx(r['d_publico'] - r['d_filantropico'])
    assert r['z_lucrativo'] == pytest.approx(r['d_publico'] - r['d_lucrativo'])
    assert r['z_oss'] == pytest.approx(r['d_publico'] - r['d_oss'])
    assert not r['fora_da_uf_publico']


def test_no_type_in_state():
    m = mun([('000001', 'AA', 0.0, 0.0), ('000002', 'BB', 0.0, 10.0)])
    h = hosp([('1', 'publico', 'AA', '000001', 0.0, 0.1), ('2', 'lucrativo', 'BB', '000002', 0.0, 10.0),
              ('3', 'publico', 'BB', '000002', 0.0, 10.1)])
    v = vol([(c, 2020, 'iam', 20) for c in '123'])
    out = dis.distancias(dis.capazes(v, h, 12), m, [2020], ['iam']).set_index('munic')
    assert out.loc['000001', 'd_lucrativo'] == pytest.approx(dis.haversine_km(0, 0, 0, 10), rel=1e-6)
    assert out.loc['000001', 'fora_da_uf_lucrativo']
    assert not out.loc['000002', 'fora_da_uf_lucrativo']
    assert not out.loc['000001', 'fora_da_uf_publico']


def test_minimo_and_year_type():
    m = mun([('000001', 'AA', 0.0, 0.0)])
    # hospital 1 is publico 2 months and lucrativo 1 month in 2020 -> publico; hospital 2 ties -> latest month
    h = pd.concat([hosp([('1', 'publico', 'AA', '000001', 0.0, 1.0)], ('202001', '202002')),
                   hosp([('1', 'lucrativo', 'AA', '000001', 0.0, 1.0)], ('202003',)),
                   hosp([('2', 'publico', 'AA', '000001', 0.0, 2.0)], ('202001',)),
                   hosp([('2', 'oss', 'AA', '000001', 0.0, 2.0)], ('202002',))])
    v = vol([('1', 2020, 'iam', 12), ('2', 2020, 'iam', 11), ('2', 2020, 'avc', 30)])
    cap = dis.capazes(v, h, 12)
    assert set(zip(cap['cnes'], cap['condicao'], cap['tipo'])) == {('1', 'iam', 'publico'), ('2', 'avc', 'oss')}


def test_indefinido_and_missing_coordinates():
    m = mun([('000001', 'AA', 0.0, 0.0), ('000002', 'AA', 0.0, 2.0)])
    h = hosp([('1', 'indefinido', 'AA', '000001', 0.0, 1.0), ('2', 'publico', 'AA', '000002', np.nan, np.nan),
              ('3', 'publico', 'AA', '999999', np.nan, np.nan)])
    v = vol([(c, 2020, 'iam', 20) for c in '123'] + [('9', 2020, 'iam', 20)])
    rel = {}
    cap = dis.capazes(v, h, 12, municipios=m, relatorio=rel)
    assert list(cap['cnes']) == ['2']
    assert bool(cap.iloc[0]['coord_do_municipio'])
    assert (cap.iloc[0]['lat'], cap.iloc[0]['lon']) == (0.0, 2.0)
    assert rel['indefinido'] == 1 and rel['sem_localizacao'] == 1 and rel['sem_cadastro'] == 1


def test_missing_type_warns_and_nan(capsys):
    m = mun([('000001', 'AA', 0.0, 0.0)])
    h = hosp([('1', 'publico', 'AA', '000001', 0.0, 1.0)])
    out = dis.distancias(dis.capazes(vol([('1', 2020, 'iam', 20)]), h, 12), m, [2020], ['iam'])
    assert np.isnan(out.iloc[0]['d_lucrativo']) and np.isnan(out.iloc[0]['z_lucrativo'])
    assert not out.iloc[0]['fora_da_uf_lucrativo']
    txt = capsys.readouterr().out
    assert 'WARNING' in txt and '2020' in txt and 'iam' in txt and 'lucrativo' in txt


def test_invalid_residence():
    m = mun([('000001', 'AA', 0.0, 0.0)])
    h = hosp([('1', 'publico', 'AA', '000001', 0.0, 1.0)])
    out = dis.distancias(dis.capazes(vol([('1', 2020, 'iam', 20)]), h, 12), m, [2020], ['iam'])
    assert 'munic' in out and not (out['munic'] == '000000').any()
    res = pd.Series(['000001', '000000', '000000', '999999', '', None, '00001'])
    c = dis.conta_residencias_invalidas(res, m)
    assert c['codigo_zero'] == 2 and c['fora_de_municipios'] == 1 and c['vazio'] == 2 and c['formato_invalido'] == 1


def test_two_type_distances_and_instruments():
    """d_publico_oss is the nearest capable public or OSS hospital; z2_<type> = d_publico_oss - d_<type>; its
    fora_da_uf flag; without OSS hospitals it equals d_publico. The columns of the file, in order."""
    m = mun([('000001', 'AA', 0.0, 0.0), ('000002', 'BB', 0.0, 9.0)])
    h = hosp([('1', 'publico', 'AA', '000001', 0.0, 3.0), ('3', 'filantropico', 'AA', '000001', 0.0, 2.0),
              ('4', 'lucrativo', 'AA', '000001', 0.0, 4.0), ('5', 'oss', 'BB', '000002', 0.0, 8.0),
              ('6', 'oss', 'AA', '000001', 0.0, 1.0)])
    um = dis.haversine_km(0, 0, 0, 1)
    out = dis.distancias(dis.capazes(vol([(c, 2020, 'iam', 20) for c in '13456']), h, 12), m, [2020], ['iam'])
    assert list(out.columns) == list(dis.COLUNAS)
    r = out.set_index('munic')
    assert r.loc['000001', 'd_publico_oss'] == pytest.approx(um, rel=1e-6)            # the OSS hospital at lon 1
    assert r.loc['000001', 'z2_filantropico'] == pytest.approx(um - 2 * um, rel=1e-6)
    assert r.loc['000001', 'z2_lucrativo'] == pytest.approx(um - 4 * um, rel=1e-6)
    assert r.loc['000001', 'z_filantropico'] == pytest.approx(3 * um - 2 * um, rel=1e-6)
    assert r.loc['000002', 'd_publico_oss'] == pytest.approx(um, rel=1e-6)            # OSS hospital 5, in BB
    assert not r.loc['000002', 'fora_da_uf_publico_oss'] and not r.loc['000001', 'fora_da_uf_publico_oss']
    assert r.loc['000002', 'fora_da_uf_publico']                                        # public 1 is in AA
    sem_oss = dis.distancias(dis.capazes(vol([(c, 2020, 'iam', 20) for c in '134']), h, 12), m, [2020], ['iam'])
    np.testing.assert_allclose(sem_oss['d_publico_oss'], sem_oss['d_publico'])
    assert sem_oss['d_oss'].isna().all() and sem_oss['z2_lucrativo'].notna().all()


def test_main_pads_cnes_filters_years_and_suffixes_minimo(tmp_path):
    """The volume's CNES are padded to 7 digits before the merge with hospitais_mes (an unpadded code still finds its
    hospital); volume rows of admission years outside 2015-2025 are left out before anything is counted; a --minimo
    other than 12 writes distancias_minimo<N>.csv.gz and leaves the main file as it was."""
    import os
    der = tmp_path / 'data' / 'derived'
    (der / 'sih').mkdir(parents=True)
    pd.DataFrame([('77485', 2018, 'iam', 30), ('0000002', 2018, 'iam', 15), ('0077485', 2014, 'iam', 99),
                  ('0077485', 2026, 'iam', 99)], columns=['cnes', 'ano', 'condicao', 'n']).to_csv(
        der / 'sih' / 'volume_hospital.csv.gz', index=False, compression='gzip')
    h = hosp([('0077485', 'publico', 'AA', '000001', 0.0, 1.0), ('0000002', 'lucrativo', 'AA', '000001', 0.0, 2.0)],
             meses=('201801', '201802'))
    h.to_csv(der / 'hospitais_mes.csv.gz', index=False, compression='gzip')
    mun([('000001', 'AA', 0.0, 0.0)]).to_csv(der / 'municipios.csv.gz', index=False, compression='gzip')
    v, fora = dis.le_volume(str(der / 'sih' / 'volume_hospital.csv.gz'))
    assert fora == 2 and list(v['cnes']) == ['0077485', '0000002']
    assert dis.main(['--raiz', str(tmp_path)]) == 0
    out = pd.read_csv(der / 'distancias.csv.gz', dtype={'munic': str})
    assert len(out) == len(dis.ANOS) * len(dis.CONDICOES)
    r = out[(out['ano'] == 2018) & (out['condicao'] == 'iam')].iloc[0]
    assert r['d_publico'] == pytest.approx(dis.haversine_km(0, 0, 0, 1), rel=1e-5)
    assert r['d_lucrativo'] == pytest.approx(dis.haversine_km(0, 0, 0, 2), rel=1e-5)
    assert out.loc[out['ano'] != 2018, 'd_publico'].isna().all()
    antes = (der / 'distancias.csv.gz').read_bytes()
    assert dis.main(['--raiz', str(tmp_path), '--minimo', '20']) == 0
    assert (der / 'distancias.csv.gz').read_bytes() == antes
    alt = pd.read_csv(der / 'distancias_minimo20.csv.gz')
    a = alt[(alt['ano'] == 2018) & (alt['condicao'] == 'iam')].iloc[0]
    assert np.isnan(a['d_lucrativo']) and a['d_publico'] > 0                      # 15 admissions < 20
    assert sorted(os.listdir(der)) == ['distancias.csv.gz', 'distancias_minimo20.csv.gz', 'hospitais_mes.csv.gz',
                                       'municipios.csv.gz', 'sih']


def test_distancias_variante_file(tmp_path, capsys):
    """An OSS variant (PAP Check 9) writes distancias_<variante>.csv.gz from the types of 02_hospitais.tipo_variante
    and leaves distancias.csv.gz as it was. Under sem_duvida a hospital doubtful in most months of a year is
    'indefinido' that year, so not a candidate; one doubtful in fewer months keeps its type. The run prints the
    hospital-months whose type the variant changes. A variant with a --minimo other than 12, or an unknown variant,
    raises."""
    import os
    der = tmp_path / 'data' / 'derived'
    (der / 'sih').mkdir(parents=True)
    pd.DataFrame([(c, 2018, 'iam', 30) for c in ('0000001', '0000002', '0000003', '0000004')],
                 columns=['cnes', 'ano', 'condicao', 'n']).to_csv(der / 'sih' / 'volume_hospital.csv.gz', index=False,
                                                                  compression='gzip')
    meses = ['2018%02d' % m for m in range(1, 13)]
    h = hosp([('0000001', 'publico', 'AA', '000001', 0.0, 1.0), ('0000002', 'publico', 'AA', '000001', 0.0, 3.0),
              ('0000003', 'filantropico', 'AA', '000001', 0.0, 2.0),
              ('0000004', 'lucrativo', 'AA', '000001', 0.0, 4.0)], meses=meses)
    h['nat_jur'] = h['tipo'].map({'publico': '1023', 'filantropico': '3999', 'lucrativo': '2062'})
    h['oss_instrumento'], h['oss_continuo'] = '', 'N'
    h['oss_duvida'] = 'N'
    h.loc[(h['cnes'] == '0000001') & (h['competencia'] <= '201807'), 'oss_duvida'] = 'S'    # 7 of 12 months
    h.loc[(h['cnes'] == '0000003') & (h['competencia'] <= '201805'), 'oss_duvida'] = 'S'    # 5 of 12 months
    h.to_csv(der / 'hospitais_mes.csv.gz', index=False, compression='gzip')
    mun([('000001', 'AA', 0.0, 0.0)]).to_csv(der / 'municipios.csv.gz', index=False, compression='gzip')
    um = dis.haversine_km(0, 0, 0, 1)

    assert dis.principal(str(tmp_path)) == str(der / 'distancias.csv.gz')
    antes = (der / 'distancias.csv.gz').read_bytes()
    principal = pd.read_csv(der / 'distancias.csv.gz')
    p = principal[(principal['ano'] == 2018) & (principal['condicao'] == 'iam')].iloc[0]
    assert p['d_publico'] == pytest.approx(um, rel=1e-5)

    capsys.readouterr()
    destino = dis.principal(str(tmp_path), variante='sem_duvida')
    assert destino == str(der / 'distancias_sem_duvida.csv.gz')
    assert 'OSS variant sem_duvida: 12 hospital-months (2 hospitals) change type' in capsys.readouterr().out
    assert (der / 'distancias.csv.gz').read_bytes() == antes
    alt = pd.read_csv(destino)
    assert list(alt.columns) == list(dis.COLUNAS) and len(alt) == len(principal)
    a = alt[(alt['ano'] == 2018) & (alt['condicao'] == 'iam')].iloc[0]
    assert a['d_publico'] == pytest.approx(3 * um, rel=1e-5)          # hospital 1 is mostly doubtful: not a candidate
    assert a['d_filantropico'] == pytest.approx(2 * um, rel=1e-5)     # hospital 3 is doubtful in 5 months only
    assert a['d_lucrativo'] == pytest.approx(4 * um, rel=1e-5)
    assert dis.main(['--raiz', str(tmp_path), '--variante', 'continuo']) == 0
    assert (der / 'distancias.csv.gz').read_bytes() == antes
    assert sorted(os.listdir(der)) == ['distancias.csv.gz', 'distancias_continuo.csv.gz',
                                       'distancias_sem_duvida.csv.gz', 'hospitais_mes.csv.gz', 'municipios.csv.gz',
                                       'sih']
    with pytest.raises(ValueError):
        dis.principal(str(tmp_path), minimo=6, variante='sem_duvida')
    with pytest.raises(ValueError):
        dis.principal(str(tmp_path), variante='so_termos')


def test_distancias_so_contratos_blank_natjur(tmp_path, capsys):
    """Under so_contratos a hospital under a termo de colaboracao takes its CNES type (tipo_hospital of nat_jur) and
    stays a candidate, even when another row of hospitais_mes.csv.gz has a blank nat_jur (where the NATUREZA fallback
    applied): nat_jur is read as text, so '1023' is never read as the number 1023.0, which is not a valid code."""
    der = tmp_path / 'data' / 'derived'
    (der / 'sih').mkdir(parents=True)
    pd.DataFrame([('000000%d' % i, 2018, 'iam', 30) for i in range(1, 6)],
                 columns=['cnes', 'ano', 'condicao', 'n']).to_csv(der / 'sih' / 'volume_hospital.csv.gz', index=False,
                                                                  compression='gzip')
    h = hosp([('0000001', 'oss', 'AA', '000001', 0.0, 1.0), ('0000002', 'publico', 'AA', '000001', 0.0, 3.0),
              ('0000003', 'oss', 'AA', '000001', 0.0, 2.0), ('0000004', 'lucrativo', 'AA', '000001', 0.0, 4.0),
              ('0000005', 'publico', 'AA', '000001', 0.0, 5.0)], meses=['2018%02d' % m for m in range(1, 13)])
    h['nat_jur'] = h['cnes'].map({'0000001': '1023', '0000002': '1023', '0000003': '3069', '0000004': '2062',
                                  '0000005': ''})                          # hospital 5: type from NATUREZA
    h['oss_instrumento'] = np.where(h['tipo'] == 'oss', 'termo_colaboracao', '')
    h['oss_continuo'] = np.where(h['tipo'] == 'oss', 'S', 'N')
    h['oss_duvida'] = 'N'
    h.to_csv(der / 'hospitais_mes.csv.gz', index=False, compression='gzip')
    mun([('000001', 'AA', 0.0, 0.0)]).to_csv(der / 'municipios.csv.gz', index=False, compression='gzip')
    um = dis.haversine_km(0, 0, 0, 1)
    capsys.readouterr()
    destino = dis.principal(str(tmp_path), variante='so_contratos')
    txt = capsys.readouterr().out
    assert 'OSS variant so_contratos: 24 hospital-months (2 hospitals) change type' in txt
    assert 'tipo indefinido 0' in txt
    r = pd.read_csv(destino)
    r = r[(r['ano'] == 2018) & (r['condicao'] == 'iam')].iloc[0]
    assert r['d_publico'] == pytest.approx(um, rel=1e-5)               # termo hospital 1: public (NAT_JUR 1023)
    assert r['d_filantropico'] == pytest.approx(2 * um, rel=1e-5)      # termo hospital 3: nonprofit (NAT_JUR 3069)
    assert np.isnan(r['d_oss'])
