"""Tests of code/02_hospitais.py on synthetic frames (no real CNES file is read)."""
import importlib
import io
import zipfile

import pandas as pd
import pytest

hosp = importlib.import_module('02_hospitais')

OSS_COLS = ['cnes', 'inicio', 'fim', 'inicio_documentado', 'fim_documentado', 'oss', 'oss_cnpj', 'instrumento',
            'fonte']


def oss_tab(linhas):
    """Rows given as [cnes, inicio, fim, oss_cnpj, fonte] (the old five columns) or in full OSS_COLS order."""
    cheias = []
    for l in linhas:
        if len(l) == 5:
            c, i, f, cnpj, fonte = l
            l = [c, i, f, 'S', 'S' if f else '', 'OS teste', cnpj, 'contrato_gestao', fonte]
        cheias.append(l)
    return pd.DataFrame(cheias, columns=OSS_COLS)


def test_codes():
    assert hosp.tipo_hospital('1023', False) == 'publico'
    assert hosp.tipo_hospital('2011', False) == 'publico'
    assert hosp.tipo_hospital('2038', False) == 'publico'
    assert hosp.tipo_hospital('2062', False) == 'lucrativo'
    assert hosp.tipo_hospital('3069', False) == 'filantropico'
    assert hosp.tipo_hospital('3999', False) == 'filantropico'
    assert hosp.tipo_hospital('1244', False) == 'publico'
    assert hosp.tipo_hospital('2135', False) == 'lucrativo'


def test_undefined_codes():
    for c in ['4014', '4081', '5002', '5029', '', '0000', 'abc', '12', None, '9999']:
        assert hosp.tipo_hospital(c, False) == 'indefinido', c
    assert hosp.tipo_hospital(' 3069 ', False) == 'filantropico'


def test_oss_overrides():
    tab = oss_tab([['1111111', '201801', '', '12345678000190', 'teste']])
    assert hosp.oss_em('1111111', '201712', tab) is False
    assert hosp.oss_em('1111111', '201801', tab) is True
    assert hosp.oss_em('2222222', '201801', tab) is False
    hm = pd.DataFrame({'cnes': ['1111111'] * 2, 'competencia': ['201712', '201801'], 'nat_jur': ['3999'] * 2,
                       'natureza': [''] * 2})
    out = hosp.classifica(hm, tab)
    assert list(out['tipo']) == ['filantropico', 'oss']


def test_oss_period_end():
    tab = oss_tab([['1', '201801', '201912', 'x', 's']])
    assert [hosp.oss_em('1', c, tab) for c in ['201712', '201912', '202001']] == [False, True, False]


def test_type_by_month():
    hm = pd.DataFrame({'cnes': ['1'] * 2, 'competencia': ['202002', '202003'], 'nat_jur': ['3069', '1023'],
                       'natureza': ['', '']})
    out = hosp.classifica(hm, oss_tab([]))
    assert list(out['tipo']) == ['filantropico', 'publico']


def test_natureza_fallback_map():
    # NAT_JUR missing (blank or 0000): the old NATUREZA field decides
    assert hosp.natjur_efetivo('', '1') == '1000' and hosp.tipo_hospital(hosp.natjur_efetivo('', '01'), False) == 'publico'
    assert hosp.natjur_efetivo('0000', '7') == '2062'
    assert hosp.natjur_efetivo('2062', '1') == '2062'          # NAT_JUR wins when valid
    esperado = {'1': 'publico', '2': 'publico', '3': 'publico', '4': 'publico', '5': 'publico', '6': 'publico',
                '7': 'lucrativo', '8': 'filantropico', '9': 'lucrativo', '10': 'filantropico',
                '11': 'filantropico', '12': 'publico', '13': 'filantropico'}
    for n, t in esperado.items():
        assert hosp.tipo_hospital(hosp.natjur_efetivo('', n), False) == t, n
    assert hosp.tipo_hospital(hosp.natjur_efetivo('', '99'), False) == 'indefinido'
    assert hosp.tipo_hospital(hosp.natjur_efetivo('', ''), False) == 'indefinido'


def test_hospital_filter():
    st = pd.DataFrame({'cnes': ['0000001', '0000002', '0000003', '0000004', '0000005'],
                       'tp_unid': ['5', '07', '15', '01', '1']})
    sih = {'0000004'}
    out = hosp.filtra_hospitais(st, sih)
    assert sorted(out['cnes']) == ['0000001', '0000002', '0000003', '0000004']
    assert set(out['tp_unid']) == {'05', '07', '15', '01'}


def test_candidatos_oss():
    st = pd.DataFrame([
        # cnes, comp, esfera, nat_jur, cnpj_man, cpf_cnpj
        ['1', '201801', '3', '3301', '11111111000100', '11111111000100'],   # public sphere, OS legal nature
        ['2', '201801', '2', '1023', '22222222000100', '33333333000100'],   # public, maintainer is a nonprofit in CNES
        ['3', '201801', '2', '1023', '44444444000100', '55555555000100'],   # plain public
        ['4', '201801', '4', '3069', '66666666000100', '66666666000100'],   # private nonprofit: not a candidate
        ['5', '201801', '1', '1023', '', '77777777000100'],                 # public, no maintainer
        ['6', '201801', '4', '2062', '88888888000100', '88888888000100'],   # for-profit private
        ['9', '201801', '4', '3999', '22222222000100', '22222222000100'],   # the nonprofit maintainer itself
    ], columns=['cnes', 'competencia', 'esfera_a', 'nat_jur', 'cnpj_man', 'cpf_cnpj'])
    out = hosp.candidatos_oss(st)
    assert sorted(out['cnes']) == ['1', '2']
    m = dict(zip(out['cnes'], out['motivo']))
    assert m['1'] == 'natjur_sem_fins' and m['2'] == 'mantenedora_sem_fins'
    assert list(out.columns) == ['cnes', 'competencia', 'esfera_a', 'nat_jur', 'cnpj_man', 'motivo']


def test_coordinates_from_zip(tmp_path):
    def zip_com(nome, conteudo, enc):
        p = tmp_path / nome
        with zipfile.ZipFile(p, 'w') as z:
            z.writestr('tbEstabelecimento201706.csv', conteudo.encode(enc))
            z.writestr('outra.csv', 'x;y\n1;2\n')
        return str(p)
    csv = ('CO_UNIDADE;CO_CNES;NO_FANTASIA;NU_LATITUDE;NU_LONGITUDE\n'
           '1;0000011;Hospital São José;-16,6869;-49,2648\n'
           '2;0000022;B;0;0\n'
           '3;0000033;C;;\n'
           '4;0000044;D;-90,5;-49,2\n')
    for enc, sep in [('latin-1', ';'), ('utf-8', ';')]:
        z = zip_com('a_%s.zip' % enc, csv.replace(';', sep), enc)
        co = hosp.le_coordenadas_zip(z)
        assert set(co['cnes']) == {'0000011'}
        assert abs(float(co['lat'].iloc[0]) + 16.6869) < 1e-9 and abs(float(co['lon'].iloc[0]) + 49.2648) < 1e-9
    z = zip_com('c.zip', csv.replace(';', '|').replace(',', '.'), 'utf-8')
    assert set(hosp.le_coordenadas_zip(z)['cnes']) == {'0000011'}


def test_coordinate_sources():
    hm = pd.DataFrame({'cnes': ['0000001', '0000002', '0000003', '0000004'], 'competencia': ['201801'] * 4})
    c25 = pd.DataFrame({'cnes': ['0000001'], 'lat': [-10.0], 'lon': [-50.0]})
    c17 = pd.DataFrame({'cnes': ['0000001', '0000002'], 'lat': [-11.0, -12.0], 'lon': [-51.0, -52.0]})
    out = hosp.junta_coordenadas(hm, c25, c17, {'0000004': 'zero_ou_fora'}).set_index('cnes')
    assert out.loc['0000001', 'fonte_coord'] == 'cnes_2025' and out.loc['0000001', 'lat'] == -10.0
    assert out.loc['0000002', 'fonte_coord'] == 'cnes_2017' and out.loc['0000002', 'lat'] == -12.0
    assert out.loc['0000003', 'fonte_coord'] == '' and pd.isna(out.loc['0000003', 'lat'])
    assert out['motivo_sem_coord'].to_dict() == {'0000001': '', '0000002': '', '0000003': 'ausente',
                                                 '0000004': 'zero_ou_fora'}


def _dbf(caminho, campos, linhas):
    """Minimal DBF writer (character fields only)."""
    import struct
    tam_cab = 32 + 32 * len(campos) + 1
    tam_reg = 1 + sum(t for _, t in campos)
    cab = struct.pack('<BBBBIHH20x', 3, 26, 11, 30, len(linhas), tam_cab, tam_reg)
    desc = b''.join(n.encode().ljust(11, b'\0') + b'C' + b'\0' * 4 + bytes([t]) + b'\0' * 15 for n, t in campos)
    corpo = b''.join(b' ' + b''.join(str(l[n]).encode('latin-1').ljust(t) for n, t in campos) for l in linhas)
    with open(caminho, 'wb') as f:
        f.write(cab + desc + b'\r' + corpo)


def test_le_st_without_nat_jur(tmp_path, monkeypatch):
    # a period whose ST header has no NAT_JUR: the field comes back empty and NATUREZA is kept for the fallback
    campos = [('CNES', 7), ('CODUFMUN', 6), ('TP_UNID', 2), ('NATUREZA', 2), ('ESFERA_A', 2)]
    fonte = tmp_path / 'x.dbf'
    _dbf(str(fonte), campos, [dict(CNES='2077485', CODUFMUN='520870', TP_UNID='05', NATUREZA='11', ESFERA_A='04')])
    import shutil
    monkeypatch.setattr(hosp.dbc, 'dbc_para_dbf', lambda o, d, b: shutil.copy(str(fonte), d))
    arq = tmp_path / 'STGO1506.dbc'
    arq.write_bytes(b'')
    out = hosp.le_st(str(arq), 'blast', str(tmp_path))
    assert out.iloc[0]['competencia'] == '201506' and out.iloc[0]['uf'] == 'GO' and out.iloc[0]['nat_jur'] == ''
    cl = hosp.classifica(out, oss_tab([]))
    assert cl.iloc[0]['nat_jur'] == '' and cl.iloc[0]['nat_jur_origem'] == 'natureza'
    assert cl.iloc[0]['tipo'] == 'filantropico'


def test_invalid_natjur_keeps_text_and_flags_origin():
    hm = pd.DataFrame({'cnes': ['0000001'] * 4, 'competencia': ['202001', '202002', '202003', '202004'],
                       'nat_jur': ['9999', '1023', '4014', ''], 'natureza': ['7', '7', '7', '']})
    out = hosp.classifica(hm, oss_tab([]))
    assert list(out['nat_jur']) == ['9999', '1023', '4014', '']              # text as read, never replaced
    assert list(out['nat_jur_origem']) == ['natureza', 'nat_jur', 'nat_jur', 'indefinido']
    assert list(out['tipo']) == ['lucrativo', 'publico', 'indefinido', 'indefinido']
    assert hosp.natjur_origem('9999', '12') == ('2038', 'natureza')


def test_coordinate_reasons_and_counts(tmp_path):
    p = tmp_path / 'b.zip'
    csv = ('CO_CNES;NU_LATITUDE;NU_LONGITUDE\n0000011;-16,6;-49,2\n0000022;0;0\n0000033;;\n'
           '0000044;-90,5;-49,2\n0000055;abc;-49,2\n')
    with zipfile.ZipFile(p, 'w') as z:
        z.writestr('tbEstabelecimento201706.csv', csv)
    full = hosp.le_coordenadas_zip_completo(str(p))
    assert dict(zip(full['cnes'], full['motivo'])) == {'0000011': '', '0000022': 'zero_ou_fora', '0000033': 'ausente',
                                                       '0000044': 'zero_ou_fora', '0000055': 'ausente'}
    assert hosp.resumo_coordenadas(full) == (5, 2, 2, 1)


def test_uniqueness_check():
    ok = pd.DataFrame({'cnes': ['1', '1'], 'competencia': ['202001', '202002']})
    hosp.confere_unicidade(ok)
    dup = pd.DataFrame({'cnes': ['1', '1', '2'], 'competencia': ['202001', '202001', '202001']})
    with pytest.raises(ValueError, match='1/202001 x2'):
        hosp.confere_unicidade(dup)


def test_oss_validation():
    bom = oss_tab([['1111111', '201801', '', '12345678000190', 'Estudo X p. 9'],
                   ['2222222', '201801', '201912', '12345678000190', 'contrato Y'],
                   ['3333333', '201612', '202001', 'A', 'A', 'OS sem CNPJ', '', 'termo_colaboracao', 'pagina Z']])
    assert hosp.valida_oss(bom) is bom
    hosp.valida_oss(oss_tab([]))                                  # header only is valid
    extra = bom.assign(hospital='H', confianca='parcial')         # documentation columns are kept
    assert hosp.valida_oss(extra) is extra
    ruins = [['1111111', '2018-01', '', 'x', 's'], ['1111111', '', '', 'x', 's'], ['1111111', '201813', '', 'x', 's'],
             ['1111111', '201801', '2018', 'x', 's'], ['1111111', '201905', '201801', 'x', 's'],
             ['1111111', '201801', '', 'x', ''], ['111', '201801', '', 'x', 's'],
             ['1111111', '201801', '', 'S', '', '', '', 'contrato_gestao', 's'],             # no OSS name nor CNPJ
             ['1111111', '201801', '', 'X', '', 'OS', '', 'contrato_gestao', 's'],           # bad inicio_documentado
             ['1111111', '201801', '201901', 'S', '', 'OS', '', 'contrato_gestao', 's'],     # fim without its flag
             ['1111111', '201801', '', 'S', 'N', 'OS', '', 'contrato_gestao', 's'],          # flag without fim
             ['1111111', '201801', '', 'S', '', 'OS', '', 'convenio', 's']]                  # unknown instrument
    for r in ruins:
        with pytest.raises(ValueError, match='malformed'):
            hosp.valida_oss(oss_tab([r]))
    with pytest.raises(ValueError, match='missing'):
        hosp.valida_oss(pd.DataFrame({'cnes': []}))


def test_le_oss_rejects_bad_file(tmp_path):
    f = tmp_path / 'o.csv'
    cab = ','.join(OSS_COLS)
    f.write_text(cab + '\n1111111,2018-01,,S,,OS,,contrato_gestao,s\n')
    with pytest.raises(ValueError, match='line 2'):
        hosp.le_oss(str(f))
    f.write_text(cab + '\n')
    assert len(hosp.le_oss(str(f))) == 0
    d = tmp_path / 'd.csv'
    d.write_text('cnes,motivo,fonte\n123,sem data,x\n')
    with pytest.raises(ValueError, match='malformed'):
        hosp.le_duvidosos(str(d))
    assert len(hosp.le_duvidosos(str(tmp_path / 'nao_existe.csv'))) == 0


def test_oss_check_flags():
    """Strict OSS months, the continuous check and the doubtful months, by how the bounds are documented."""
    tab = oss_tab([
        ['1000001', '201601', '201812', 'S', 'S', 'OS', '', 'contrato_gestao', 'a'],   # both bounds documented
        ['1000002', '201612', '202001', 'A', 'A', 'OS', '', 'contrato_gestao', 'b'],   # years only
        ['1000003', '201703', '202102', 'N', 'N', 'OS', '', 'contrato_gestao', 'c'],   # evidence only
        ['1000004', '201501', '201905', 'S', 'S', 'OS', '', 'contrato_gestao', 'd'],   # contract, then a termo
        ['1000004', '201906', '', 'S', '', 'OSC', '', 'termo_colaboracao', 'e']])
    duvidosos = pd.DataFrame({'cnes': ['1000005'], 'motivo': ['sem data'], 'fonte': ['f']})
    meses = ['%d%02d' % (a, m) for a in range(2015, 2026) for m in range(1, 13)]
    hm = pd.DataFrame([(c, m) for c in ['1000001', '1000002', '1000003', '1000004', '1000005', '1000006']
                       for m in meses], columns=['cnes', 'competencia'])
    hm['nat_jur'], hm['natureza'] = '1023', ''
    t = hosp.classifica(hm, tab, duvidosos).set_index(['cnes', 'competencia'])
    oss = lambda c, m: t.loc[(c, m), 'tipo'] == 'oss'            # noqa: E731
    cont = lambda c, m: bool(t.loc[(c, m), 'oss_continuo'])      # noqa: E731
    duv = lambda c, m: bool(t.loc[(c, m), 'oss_duvida'])         # noqa: E731
    # documented bounds: nothing doubtful, the continuous check ends at the documented end
    assert oss('1000001', '201601') and not oss('1000001', '201512') and not oss('1000001', '201901')
    assert not any(duv('1000001', m) for m in meses) and not cont('1000001', '201901')
    # year-only bounds: strict window Dec 2016 - Jan 2020; Jan-Nov 2016 and Feb-Dec 2020 doubtful; 2015 and 2021 not
    assert oss('1000002', '201612') and not oss('1000002', '201611') and oss('1000002', '202001')
    assert duv('1000002', '201601') and duv('1000002', '201611') and not duv('1000002', '201512')
    assert duv('1000002', '202002') and duv('1000002', '202012') and not duv('1000002', '202101')
    assert not cont('1000002', '202002')
    # evidence only: everything before and after is doubtful; the continuous check runs to the end of the window
    assert duv('1000003', '201501') and duv('1000003', '201702') and not duv('1000003', '201703')
    assert duv('1000003', '202103') and duv('1000003', '202512') and cont('1000003', '202512')
    # contract then termo: OSS throughout, instrument by month
    assert oss('1000004', '201905') and oss('1000004', '202512')
    assert t.loc[('1000004', '201905'), 'oss_instrumento'] == 'contrato_gestao'
    assert t.loc[('1000004', '201906'), 'oss_instrumento'] == 'termo_colaboracao'
    assert t.loc[('1000006', '201906'), 'oss_instrumento'] == ''
    # a hospital in the doubtful list is doubtful in every month; an unlisted hospital never is
    assert all(duv('1000005', m) for m in meses) and not any(duv('1000006', m) for m in meses)
    assert not t['oss_duvida'][t['tipo'] == 'oss'].any()


def test_tipo_variante():
    """The type of each hospital-month under the OSS checks (PAP Check 9), from the columns of hospitais_mes.csv.gz:
    principal keeps tipo; so_contratos gives a month under a termo de colaboracao its CNES type (tipo_hospital of
    nat_jur, not OSS); sem_duvida makes every doubtful month (oss_duvida S) indefinido; continuo makes every month of
    a continuous zone (oss_continuo S) oss. Blank text read as missing (as 04_distancias reads the file) gives the
    same types; the frame is not changed; an unknown variant raises."""
    import numpy as np
    linhas = [  # cnes, competencia, tipo, nat_jur, oss_instrumento, oss_continuo, oss_duvida
        ('1000001', '201905', 'oss', '1023', 'contrato_gestao', 'S', 'N'),       # a contrato, then termos
        ('1000001', '201906', 'oss', '1023', 'termo_colaboracao', 'S', 'N'),
        ('1000001', '201907', 'oss', '3069', 'termo_colaboracao', 'S', 'N'),     # a nonprofit legal nature
        ('1000002', '201801', 'publico', '1023', '', 'N', 'S'),                   # doubtful, before the window
        ('1000002', '201802', 'oss', '1023', 'contrato_gestao', 'S', 'N'),
        ('1000002', '201803', 'publico', '1023', '', 'S', 'N'),                   # continuous zone, after the window
        ('1000002', '201804', 'publico', '1023', '', 'S', 'S'),                   # continuous and doubtful
        ('1000003', '201801', 'lucrativo', '2062', '', 'N', 'N'),
        ('1000004', '201801', 'indefinido', '4014', '', 'N', 'N')]
    hm = pd.DataFrame(linhas, columns=['cnes', 'competencia', 'tipo', 'nat_jur', 'oss_instrumento', 'oss_continuo',
                                       'oss_duvida'], index=range(10, 19))
    copia = hm.copy()
    assert hosp.VARIANTES == ('principal', 'so_contratos', 'sem_duvida', 'continuo')
    esperado = {
        'principal': list(hm['tipo']),
        'so_contratos': ['oss', 'publico', 'filantropico', 'publico', 'oss', 'publico', 'publico', 'lucrativo',
                         'indefinido'],
        'sem_duvida': ['oss', 'oss', 'oss', 'indefinido', 'oss', 'publico', 'indefinido', 'lucrativo', 'indefinido'],
        'continuo': ['oss', 'oss', 'oss', 'publico', 'oss', 'oss', 'oss', 'lucrativo', 'indefinido']}
    lido = hm.replace('', np.nan)
    for v in hosp.VARIANTES:
        t = hosp.tipo_variante(hm, v)
        assert isinstance(t, pd.Series) and list(t.index) == list(hm.index), v
        assert list(t) == esperado[v], v
        assert list(hosp.tipo_variante(lido, v)) == esperado[v], v
    pd.testing.assert_frame_equal(hm, copia)
    with pytest.raises(ValueError, match='variant'):
        hosp.tipo_variante(hm, 'so_termos')


# ------------------------------------------------------------------ vectorized classification
def test_interval_merge_equals_per_row_oss():
    """oss_vetorial (the list merged with the hospital-months, then the interval) gives oss_em's answer for every
    row: several intervals per hospital, open ends, CNES not zero-padded on either side, months at the bounds; and
    classifica on categorical columns gives the types of plain text columns."""
    import numpy as np
    rng = np.random.default_rng(3)
    tab = oss_tab([['1111111', '201801', '201812', 'x', 's'], ['1111111', '202003', '', 'x', 's'],
                   ['0000022', '201506', '201506', 'y', 's'], ['3333333', '201901', '202012', 'z', 's'],
                   ['4444444', '202501', '', 'w', 's']])
    cnes = rng.choice(['1111111', '22', '0000022', '3333333', '5555555', '4444444'], 3000)
    meses = np.array(['%d%02d' % (a, m) for a in range(2015, 2026) for m in range(1, 13)])
    comp = rng.choice(meses, 3000)
    ref = np.array([hosp.oss_em(c, m, tab) for c, m in zip(cnes, comp)])
    assert ref.any() and not ref.all()
    assert (hosp.oss_vetorial(cnes, comp, tab) == ref).all()
    assert not hosp.oss_vetorial(cnes, comp, oss_tab([])).any()
    hm = pd.DataFrame({'cnes': cnes, 'competencia': comp,
                       'nat_jur': rng.choice(['1023', '3999', '2062', '', '4014', '9999'], 3000),
                       'natureza': rng.choice(['', '7', '11', '1'], 3000)})
    texto = hosp.classifica(hm, tab)
    cat = hosp.classifica(hm.astype('category'), tab)
    assert list(cat['tipo']) == list(texto['tipo']) and list(cat['nat_jur_origem']) == list(texto['nat_jur_origem'])
    um_a_um = [hosp.tipo_hospital(hosp.natjur_efetivo(n, z), hosp.oss_em(c, m, tab))
               for c, m, n, z in zip(cnes, comp, hm['nat_jur'], hm['natureza'])]
    assert list(texto['tipo']) == um_a_um


# ------------------------------------------------------------------ parts, candidates, coordinates, classification
ST_LAYOUT = [('CNES', 7), ('CODUFMUN', 6), ('COD_CEP', 8), ('CPF_CNPJ', 14), ('CNPJ_MAN', 14), ('ESFERA_A', 2),
             ('NATUREZA', 2), ('TP_UNID', 2), ('COMPETEN', 6), ('NAT_JUR', 4)]


def _st(cnes, tp, natjur, esfera='02', cpf='', man='', natureza=''):
    return dict(CNES=cnes, CODUFMUN='520870', COD_CEP='74000000', CPF_CNPJ=cpf, CNPJ_MAN=man, ESFERA_A=esfera,
                NATUREZA=natureza, TP_UNID=tp, COMPETEN='', NAT_JUR=natjur)


def _zip_coordenadas(caminho, linhas):
    import os as _os
    _os.makedirs(_os.path.dirname(caminho), exist_ok=True)
    with zipfile.ZipFile(caminho, 'w') as z:
        z.writestr('tbEstabelecimento.csv', 'CO_CNES;NU_LATITUDE;NU_LONGITUDE\n' +
                   ''.join('%s;%s;%s\n' % l for l in linhas))


@pytest.fixture
def cnes_raiz(tmp_path, monkeypatch):
    """A repository root with the ST files of GO, 2018 (twelve months, plain DBF standing in for the .dbc), the SIH
    volume file and both coordinate dumps. Hospitals: 0000001 public (1023); 0000002 public sphere, legal nature 3301
    (candidate natjur_sem_fins) from March; 0000003 public whose maintainer's CNPJ is that of 0000009, a nonprofit
    clinic (TP_UNID 01, not kept) of the same file (candidate mantenedora_sem_fins); 0000004 a day hospital (62) kept
    because it is in the SIH list; 0000005 a for-profit office (not kept)."""
    import os as _os
    monkeypatch.setattr(hosp.dl, 'UFS', ['GO'])
    monkeypatch.setattr(hosp.dl, 'ANOS', range(2018, 2019))
    monkeypatch.setattr(hosp.dbc, 'dbc_para_dbf', lambda o, d, b: __import__('shutil').copy(o, d))
    monkeypatch.setattr(hosp.dbc, 'compila_blast', lambda d: 'unused')
    raiz = str(tmp_path)
    pasta = _os.path.join(raiz, 'data', 'raw', 'datasus', 'cnes', 'ST')
    _os.makedirs(pasta)
    for m in range(1, 13):
        linhas = [_st('0000001', '05', '1023'), _st('0000002', '07', '3301' if m >= 3 else '1023'),
                  _st('0000003', '05', '1023', man='55555555000100'),
                  _st('0000009', '01', '3999', esfera='04', cpf='55555555000199'),
                  _st('0000004', '62', '2062', esfera='04'), _st('0000005', '01', '2062', esfera='04')]
        _dbf(_os.path.join(pasta, 'STGO18%02d.dbc' % m), ST_LAYOUT, linhas)
    sih_dir = _os.path.join(raiz, 'data', 'derived', 'sih')
    _os.makedirs(sih_dir)
    pd.DataFrame({'cnes': ['0000004', '0000001'], 'mes': ['201801', '201801'], 'n': [3, 9]}).to_csv(
        _os.path.join(sih_dir, 'volume_hospital_mes.csv.gz'), index=False, compression='gzip')
    base = _os.path.join(raiz, 'data', 'raw', 'datasus', 'cnes_base')
    _zip_coordenadas(_os.path.join(base, 'BASE_DE_DADOS_CNES_202506.ZIP'),
                     [('0000001', '-16,6', '-49,2'), ('0000002', '0', '0')])
    _zip_coordenadas(_os.path.join(base, 'BASE_DE_DADOS_CNES_201706.ZIP'),
                     [('0000001', '-16,0', '-49,0'), ('0000003', '-15,9', '-48,9')])
    return raiz


def test_parts_resume_and_candidates_in_the_same_pass(cnes_raiz, monkeypatch):
    """With a clock, the first call caches one coordinate dump (and nothing else that would not fit), the next calls
    the other dump and the ST parts (stopping before a part that would not end within the budget), and the last one
    writes the candidates from the parts: no ST file is read twice. A maintainer outside the hospitals still makes a
    hospital a candidate (motivo computed on the whole file)."""
    import os as _os
    lidos = []
    le = hosp.le_st
    agora = [0.0]

    def le_st(caminho, *a):
        lidos.append(_os.path.basename(caminho))
        agora[0] += 10.0
        return le(caminho, *a)
    coord = hosp.cache_coordenadas

    def cache(*a):
        agora[0] += 50.0
        return coord(*a)
    monkeypatch.setattr(hosp, 'le_st', le_st)
    monkeypatch.setattr(hosp, 'cache_coordenadas', cache)
    estados = []
    for _ in range(10):
        r = hosp.executa(cnes_raiz, 90, relogio=lambda: agora[0])
        estados.append((r['coordenadas'], len(r['feitas']), r['candidatos']))
        agora[0] += 1000.0
        if not r['tempo_esgotado']:
            break
    assert estados == [(['202506'], 3, ''), (['201706'], 3, ''), ([], 6, 'escritos')]
    assert sorted(lidos) == sorted('STGO18%02d.dbc' % m for m in range(1, 13))     # each file once
    c = pd.read_csv(_os.path.join(cnes_raiz, hosp.CANDIDATOS), dtype=str)
    assert list(c.columns) == hosp.CANDIDATOS_COLS
    assert c[['cnes', 'motivo', 'primeiro', 'ultimo', 'meses']].values.tolist() == [
        ['0000002', 'natjur_sem_fins', '201803', '201812', '10'],
        ['0000003', 'mantenedora_sem_fins', '201801', '201812', '12']]
    p = pd.read_csv(hosp.caminho_parte(cnes_raiz, 'STGO1801'), dtype=str, keep_default_na=False)
    assert list(p.columns) == hosp.PARTE_COLS and sorted(p['cnes']) == ['0000001', '0000002', '0000003', '0000004']
    # nothing is redone
    lidos.clear()
    r = hosp.executa(cnes_raiz, 90)
    assert lidos == [] and r['candidatos'] == 'em_dia' and not r['tempo_esgotado']


def test_cut_call_leaves_no_partial_st_part(cnes_raiz, monkeypatch):
    import os as _os
    real = _os.replace

    def falha(origem, destino):
        if _os.path.basename(str(destino)) == 'STGO1805.csv.gz':
            raise KeyboardInterrupt('cut')
        return real(origem, destino)
    monkeypatch.setattr(hosp.os, 'replace', falha)
    with pytest.raises(KeyboardInterrupt):
        hosp.executa(cnes_raiz, 1000)
    monkeypatch.setattr(hosp.os, 'replace', real)
    pasta = _os.path.join(cnes_raiz, hosp.PARTES)
    assert not _os.path.exists(_os.path.join(pasta, 'STGO1805.csv.gz'))
    assert [f for f in _os.listdir(pasta) if '.tmp' in f]
    assert hosp.main(['--raiz', cnes_raiz]) == 0
    assert _os.path.exists(_os.path.join(pasta, 'STGO1805.csv.gz')) and not [f for f in _os.listdir(pasta)
                                                                              if '.tmp' in f]


def test_classification_from_parts(cnes_raiz, capsys):
    """--classificar waits for every part and both coordinate files; then the types by month (the OSS list
    overrides from its first month), the coordinates (2025 first, then 2017, zero as zero_ou_fora) and the warning
    for an empty OSS list."""
    import os as _os
    with pytest.raises(FileNotFoundError, match='needs every ST part'):
        hosp.main(['--raiz', cnes_raiz, '--classificar'])
    assert [hosp.main(['--raiz', cnes_raiz]) for _ in range(2)] == [2, 0]       # one dump per call
    hosp.main(['--raiz', cnes_raiz, '--classificar'])
    assert 'WARNING' in capsys.readouterr().out
    _os.makedirs(_os.path.join(cnes_raiz, 'data', 'oss'))
    oss_tab([['0000003', '201806', '', '55555555000199', 'contrato teste']]).to_csv(
        _os.path.join(cnes_raiz, hosp.OSS_LISTA), index=False)
    assert hosp.main(['--raiz', cnes_raiz, '--classificar']) == 0
    hm = pd.read_csv(_os.path.join(cnes_raiz, hosp.SAIDA), dtype=str, keep_default_na=False)
    assert list(hm.columns) == hosp.SAIDA_COLS and len(hm) == 4 * 12
    assert hm['cnes'].is_monotonic_increasing
    t = hm.set_index(['cnes', 'competencia'])
    assert t.loc[('0000003', '201805'), 'tipo'] == 'publico' and t.loc[('0000003', '201806'), 'tipo'] == 'oss'
    assert t.loc[('0000002', '201802'), 'tipo'] == 'publico' and t.loc[('0000002', '201803'), 'tipo'] == 'filantropico'
    assert t.loc[('0000004', '201801'), 'tipo'] == 'lucrativo' and t.loc[('0000004', '201801'), 'tp_unid'] == '62'
    assert (t.loc[('0000001', '201801'), 'fonte_coord'], t.loc[('0000001', '201801'), 'lat']) == ('cnes_2025', '-16.6')
    assert t.loc[('0000003', '201801'), 'fonte_coord'] == 'cnes_2017'
    assert t.loc[('0000002', '201801'), 'motivo_sem_coord'] == 'zero_ou_fora'
    assert t.loc[('0000004', '201801'), 'motivo_sem_coord'] == 'ausente'


def test_filter_change_and_unpublished_files(cnes_raiz):
    """Parts made with one SIH list are not mixed with parts of another (ValueError); without the SIH file the run
    stops unless --sem-sih; an ST file reported missing on the server stops the run until --aceitar-nao-publicados."""
    import os as _os
    _os.remove(_os.path.join(cnes_raiz, 'data', 'raw', 'datasus', 'cnes', 'ST', 'STGO1812.dbc'))
    hosp.dl.grava_ausentes({'data/raw/datasus/cnes/ST/STGO1812.dbc': '2026-11-30'}, cnes_raiz)
    vol = _os.path.join(cnes_raiz, hosp.VOLUME_MES)
    _os.remove(vol)
    with pytest.raises(FileNotFoundError, match='sem-sih'):
        hosp.executa(cnes_raiz, 1000)
    pd.DataFrame({'cnes': ['0000004'], 'mes': ['201801'], 'n': [3]}).to_csv(vol, index=False, compression='gzip')
    hosp.executa(cnes_raiz, 1000)
    pd.DataFrame({'cnes': ['0000001'], 'mes': ['201801'], 'n': [3]}).to_csv(vol, index=False, compression='gzip')
    with pytest.raises(ValueError, match='hospital filter'):
        hosp.executa(cnes_raiz, 1000)
    pd.DataFrame({'cnes': ['0000004'], 'mes': ['201801'], 'n': [3]}).to_csv(vol, index=False, compression='gzip')
    with pytest.raises(FileNotFoundError, match='aceitar-nao-publicados'):
        hosp.main(['--raiz', cnes_raiz])
    assert hosp.main(['--raiz', cnes_raiz, '--aceitar-nao-publicados']) == 0
    assert _os.path.exists(_os.path.join(cnes_raiz, hosp.CANDIDATOS))
    assert hosp.main(['--raiz', cnes_raiz, '--classificar', '--aceitar-nao-publicados']) == 0
    hm = pd.read_csv(_os.path.join(cnes_raiz, hosp.SAIDA), dtype=str)
    assert '201812' not in set(hm['competencia']) and len(hm) == 3 * 11 + 11
