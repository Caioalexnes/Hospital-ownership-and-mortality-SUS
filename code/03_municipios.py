"""Municipalities: seats (coordinates), population 2015-2025, urbanization, IDHM 2010 and health regions.

Reads the files of the `ibge` group of code/00_download.py (data/raw/municipios/):
  ibge_localidades_2022_shp.zip              IBGE localities 2022 (shapefile; only the attribute table, a DBF, is read)
  ibge_sidra_6579_populacao_estimada.json    SIDRA table 6579, variable 9324: estimates 2015-2021, 2024, 2025
  ibge_sidra_9923_censo2022_situacao_domicilio.json   SIDRA table 9923, variable 93: Census 2022 total/urban/rural
  ipeadata_adh_idhm.json                     Ipeadata series ADH_IDHM (Atlas do Desenvolvimento Humano), 1991/2000/2010
  datasus_base_territorial_2026_06.zip       DATASUS territorial base of 06/2026 (tb_municip: health regions)
and writes data/derived/municipios.csv.gz (gzip CSV), one row per municipality:

  munic (6 digits, text), munic7 (IBGE 7 digits), uf, regiao_saude (text), lat, lon, populacao_2015 ... populacao_2025,
  urbanizacao (urban share of the Census 2022 total), idhm (2010), capital (state or federal capital), and flags
  populacao_2023_interpolada, idhm_de_origem, idhm_ausente, fora_da_base_de_sedes, coord_de_origem, origem_munic7,
  coord_ausente (no lat/lon), populacao_incompleta (some year 2015-2025 empty).

Rules (details and sources: pap/implementation_notes.md, entry of 30/11/2026):
  * Municipalities = rows of the seats file with SCT_LOCALI Sede Municipal, Capital Estadual or Capital Federal.
    The number of rows is the number of municipalities of that file (not a fixed 5,570); no duplicate munic.
  * Population: 2015-2021, 2024, 2025 from table 6579; 2022 = Census 2022 total (table 9923); 2023 = linear
    interpolation between 2022 and 2024 (flag populacao_2023_interpolada, True where it was computed, i.e. 2022 and 2024 both exist).
  * IDHM 2010; municipalities installed after 2010 take the IDHM of the municipality they were split from, only
    where the origin is documented in ORIGENS (flag idhm_de_origem); otherwise empty (flag idhm_ausente).
  * Municipalities present in the IBGE tables but not in the seats file are added (flag fora_da_base_de_sedes) with
    the coordinates of their documented origin (flag coord_de_origem), or empty coordinates.
  * Health region: tb_municip of the 06/2026 territorial base for all years (ruling of the controller), text.

Usage (repository root): python code/03_municipios.py
"""
import io
import json
import os
import posixpath
import re
import tempfile
import unicodedata
import zipfile

import numpy as np
import pandas as pd

import dbc

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.normpath(os.path.join(AQUI, '..'))

ARQ_SEDES = 'data/raw/municipios/ibge_localidades_2022_shp.zip'
ARQ_POP = 'data/raw/municipios/ibge_sidra_6579_populacao_estimada.json'
ARQ_CENSO = 'data/raw/municipios/ibge_sidra_9923_censo2022_situacao_domicilio.json'
ARQ_IDHM = 'data/raw/municipios/ipeadata_adh_idhm.json'
ARQ_BASE_TERR = 'data/raw/municipios/datasus_base_territorial_2026_06.zip'
SAIDA = 'data/derived/municipios.csv.gz'

ANOS = list(range(2015, 2026))
ANOS_ESTIMADOS = [2015, 2016, 2017, 2018, 2019, 2020, 2021, 2024, 2025]     # table 6579 has no 2022 and no 2023
SEDES_SCT = ('sede municipal', 'capital estadual', 'capital federal')
CAPITAIS_SCT = ('capital estadual', 'capital federal')

# IBGE state codes (first two digits of the municipality code)
UF_SIGLA = {'11': 'RO', '12': 'AC', '13': 'AM', '14': 'RR', '15': 'PA', '16': 'AP', '17': 'TO', '21': 'MA',
            '22': 'PI', '23': 'CE', '24': 'RN', '25': 'PB', '26': 'PE', '27': 'AL', '28': 'SE', '29': 'BA',
            '31': 'MG', '32': 'ES', '33': 'RJ', '35': 'SP', '41': 'PR', '42': 'SC', '43': 'RS', '50': 'MS',
            '51': 'MT', '52': 'GO', '53': 'DF'}

# Municipalities installed after the 2010 Census (no IDHM 2010) or after the 2022 localities file, whose origin is
# documented. Key: IBGE code of the new municipality. 'origem': IBGE code of the municipality it was split from
# (the one with the larger share of the territory when there are two); 'lei': the state law that created it.
# Where the law or the origin could not be documented, the municipality is NOT listed: IDHM and (outside the seats
# file) coordinates stay empty and are flagged. Sources and the cases left out: pap/implementation_notes.md.
ORIGENS = {
    '4220000': dict(origem='4207007', lei='Lei Estadual SC n. 12.668, de 03/10/2003 (Balneario Rincao, de Icara; '
                                          'instalado em 01/01/2013)'),
    '4212650': dict(origem='4209409', lei='Lei Estadual SC n. 12.690, de 25/10/2003 (Pescaria Brava, de Laguna; '
                                          'instalado em 01/01/2013)'),
    '4314548': dict(origem='4302105', lei='Lei Estadual RS n. 10.749, de 16/04/1996 (Pinto Bandeira, de Bento '
                                          'Goncalves; instalado em 01/01/2013 apos decisao do STF)'),
    '5101837': dict(origem='5106240', lei='Lei Estadual MT n. 7.264, de 29/03/2000 (Boa Esperanca do Norte; '
                                          'constitucionalidade reconhecida pelo STF em 06/10/2023; instalado em '
                                          '01/01/2025; territorio 80% de Nova Ubirata e 20% de Sorriso)'),
}
ORIGENS_NOMES = {'4207007': 'Icara', '4209409': 'Laguna', '4302105': 'Bento Goncalves', '5106240': 'Nova Ubirata'}

COL_MUNIC = ('CO_MUNICIP', 'CO_MUNICIPIO', 'CO_MUNIC', 'CO_MUN', 'COD_MUNIC', 'CODMUN', 'CODMUNIC', 'CO_IBGE')
COL_REGIAO = ('CO_REGSAUD', 'CO_REGIAO_SAUDE', 'CO_REGSAUDE', 'CO_REG_SAUDE', 'REGSAUDE', 'COD_REGSAUD')


# ---------------------------------------------------------------------------------------------- helpers
def cod6(codigo):
    """IBGE municipality code as 6-digit text: a 7-digit code loses its check digit (the last one)."""
    if not isinstance(codigo, str):
        raise ValueError('municipality code must be text, got %r' % (codigo,))
    c = codigo.strip()
    if not re.fullmatch(r'\d{6,7}', c):
        raise ValueError('not a 6 or 7 digit municipality code: %r' % codigo)
    return c[:6]


def _norm(txt):
    """Lower case without accents, for comparing labels."""
    s = unicodedata.normalize('NFKD', str(txt))
    return ''.join(ch for ch in s if not unicodedata.combining(ch)).strip().lower()


def _extrai(zf, membro, destino_dir):
    """Copies one zip member to destino_dir under a fixed name (the member name is never used as a path)."""
    destino = os.path.join(destino_dir, 'membro' + os.path.splitext(membro)[1].lower())
    with zf.open(membro) as o, open(destino, 'wb') as d:
        d.write(o.read())
    return destino


def _numero(serie, nome):
    out = pd.to_numeric(serie.str.replace(',', '.', regex=False), errors='coerce')
    ruins = out.isna() & (serie != '')
    if ruins.any():
        raise ValueError('%s: %d non-numeric values, e.g. %r' % (nome, int(ruins.sum()), serie[ruins].iloc[0]))
    return out.astype(float)


# ---------------------------------------------------------------------------------------------- readers
def le_sedes(caminho):
    """Municipal seats from the localities shapefile (zip): munic7, uf, lat, lon, capital. The attribute table is a
    DBF (CD_MUN, SCT_LOCALI, LAT_LOCALI, LONG_LOCAL); no geometry is read. A capital listed twice at the same point
    (\"Capital Estadual\" and \"Sede Municipal\") is kept once; a code at two different points raises ValueError."""
    with zipfile.ZipFile(caminho) as zf:
        dbfs = [n for n in zf.namelist() if n.lower().endswith('.dbf')]
        if not dbfs:
            raise KeyError('no .dbf in %s' % caminho)
        with tempfile.TemporaryDirectory() as tmp:
            df = dbc.le_dbf(_extrai(zf, dbfs[0], tmp), ['CD_MUN', 'SCT_LOCALI', 'LAT_LOCALI', 'LONG_LOCAL'])
    sct = df['SCT_LOCALI'].map(_norm)
    df = df[sct.isin(SEDES_SCT)].copy()
    df['capital'] = sct[df.index].isin(CAPITAIS_SCT).to_numpy()
    df['munic7'] = df['CD_MUN'].astype(str).str.strip()
    if not df['munic7'].str.fullmatch(r'\d{7}').all():
        raise ValueError('CD_MUN of a seat is not a 7-digit code: %r' % df.loc[~df['munic7'].str.fullmatch(r'\d{7}'),
                                                                               'munic7'].iloc[0])
    df['lat'] = _numero(df['LAT_LOCALI'], 'LAT_LOCALI')
    df['lon'] = _numero(df['LONG_LOCAL'], 'LONG_LOCAL')
    # A state capital is listed twice in the 2022 file, as "Capital Estadual" and as "Sede Municipal", with the same
    # point: one row is kept (capital True). Two rows of one municipality at different points stay an error.
    vezes = df.groupby('munic7')[['lat', 'lon']].transform('nunique')
    outros = (vezes['lat'] > 1) | (vezes['lon'] > 1)
    if outros.any():
        raise ValueError('duplicate seats at different points in the localities file, e.g. %s (%d codes)'
                         % (df.loc[outros, 'munic7'].iloc[0], df.loc[outros, 'munic7'].nunique()))
    df['capital'] = df.groupby('munic7')['capital'].transform('any')
    df = df.drop_duplicates('munic7')
    desconhecido = ~df['munic7'].str[:2].isin(UF_SIGLA)
    if desconhecido.any():
        raise ValueError('seat with an unknown state prefix: %s' % df['munic7'][desconhecido].iloc[0])
    df['uf'] = df['munic7'].str[:2].map(UF_SIGLA)
    return df[['munic7', 'uf', 'lat', 'lon', 'capital']].reset_index(drop=True)


# Table 9923, classification 'Situacao do domicilio': 6795 Total, 1 Urbana, 2 Rural (codes in the API response of
# 30/11/2026, D4C/D4N).
CLASSE_TOTAL, CLASSE_URBANA = '6795', '1'
SIDRA_AUSENTE = ('...', '..', '-', 'X', '')       # SIDRA symbols for a value that does not exist or is withheld


def _valor_sidra(valores):
    """V of SIDRA as float: the known placeholders are NaN, any other non-numeric text raises ValueError."""
    out = []
    for v in valores:
        t = str(v).strip()
        if t in SIDRA_AUSENTE:
            out.append(np.nan)
            continue
        try:
            out.append(float(t))
        except ValueError:
            raise ValueError('SIDRA: non-numeric value %r (placeholders accepted: %s)' % (v, SIDRA_AUSENTE))
    return pd.Series(out, dtype=float)


def le_sidra(dados):
    """SIDRA JSON (list of dicts; the first one holds the column labels). Returns munic7, ano (int), valor (float,
    NaN for '...', '-', 'X') and, when the table has the dimension, classe (code of 'Situacao do domicilio')."""
    cab = dados[0]
    rot = {k: _norm(v) for k, v in cab.items()}

    def chave(inicio):
        achadas = [k for k, v in rot.items() if v.startswith(inicio)]
        if not achadas:
            raise KeyError('SIDRA header has no column "%s": %s' % (inicio, sorted(rot.values())))
        return achadas[0]

    k_mun, k_ano = chave('municipio (codigo)'), chave('ano (codigo)')
    k_cls = next((k for k, v in rot.items() if v.startswith('situacao do domicilio (codigo)')), None)
    linhas = dados[1:]
    df = pd.DataFrame({'munic7': [str(l[k_mun]).strip() for l in linhas],
                       'ano': [int(l[k_ano]) for l in linhas],
                       'valor': _valor_sidra([l['V'] for l in linhas])})
    if k_cls:
        df['classe'] = [str(l[k_cls]).strip() for l in linhas]
    chaves = ['munic7', 'ano'] + (['classe'] if k_cls else [])
    if df.duplicated(chaves).any():
        raise ValueError('SIDRA: repeated municipality/year/class rows')
    return df


def le_idhm(dados):
    """Ipeadata ADH_IDHM (OData: {'value': [{VALDATA, VALVALOR, TERCODIGO, ...}]}): IDHM of 2010 by 7-digit code."""
    v = pd.DataFrame(dados['value'])
    for c in ('VALDATA', 'VALVALOR', 'TERCODIGO'):
        if c not in v.columns:
            raise KeyError('ADH_IDHM has no field %s: %s' % (c, list(v.columns)))
    v = v[v['VALDATA'].astype(str).str[:4] == '2010'].copy()
    v['munic7'] = v['TERCODIGO'].astype(str).str.strip()
    v = v[v['munic7'].str.fullmatch(r'\d{7}')]                  # municipal rows only
    if v['munic7'].duplicated().any():
        raise ValueError('ADH_IDHM: repeated municipality in 2010')
    v['idhm'] = pd.to_numeric(v['VALVALOR'], errors='coerce').astype(float)
    return v[['munic7', 'idhm']].reset_index(drop=True)


def _acha_coluna(colunas, candidatas):
    por_nome = {str(c).strip().upper(): c for c in colunas}
    return next((por_nome[c] for c in candidatas if c in por_nome), None)


def _le_membro(zf, membro):
    """A table of the territorial base: DBF (read with code/dbc.py) or delimited text (latin-1). All text."""
    with tempfile.TemporaryDirectory() as tmp:
        arq = _extrai(zf, membro, tmp)
        if membro.lower().endswith('.dbf'):
            return dbc.le_dbf(arq)
        with open(arq, 'rb') as f:
            texto = f.read().decode('latin-1')
        primeira = texto.splitlines()[0] if texto else ''
        sep = ';' if primeira.count(';') >= primeira.count(',') and ';' in primeira else ','
        return pd.read_csv(io.StringIO(texto), sep=sep, dtype=str, keep_default_na=False)


def le_regioes(caminho):
    """Health region of each municipality from tb_municip of the DATASUS territorial base: munic (6 digits),
    regiao_saude (text, as in the table). If tb_municip has no health-region column, the relation table
    rl_municip_regsaud is tried. KeyError (listing the columns found) when the layout is not recognized."""
    with zipfile.ZipFile(caminho) as zf:
        def membro(nome):
            for n in zf.namelist():
                base = posixpath.basename(n.replace('\\', '/')).lower()
                if os.path.splitext(base)[0] == nome and base.endswith(('.dbf', '.csv')):
                    return n
            return None
        m = membro('tb_municip')
        if m is None:
            raise KeyError('tb_municip (.dbf or .csv) not in %s: %s' % (caminho, zf.namelist()[:40]))
        tab = _le_membro(zf, m)
        c_mun, c_reg = _acha_coluna(tab.columns, COL_MUNIC), _acha_coluna(tab.columns, COL_REGIAO)
        if c_mun is not None and c_reg is None:
            rl = membro('rl_municip_regsaud')
            if rl is not None:
                tab = _le_membro(zf, rl)
                c_mun, c_reg = _acha_coluna(tab.columns, COL_MUNIC), _acha_coluna(tab.columns, COL_REGIAO)
    if c_mun is None or c_reg is None:
        raise KeyError('tb_municip: municipality or health-region column not recognized; columns found: %s'
                       % list(tab.columns))
    out = pd.DataFrame({'munic': tab[c_mun].astype(str).str.strip().map(cod6),
                        'regiao_saude': tab[c_reg].astype(str).str.strip()})
    conflito = out.drop_duplicates().duplicated('munic')
    if conflito.any():
        raise ValueError('tb_municip: municipality with two health regions, e.g. %s' % out['munic'][conflito].iloc[0])
    return out.drop_duplicates('munic').reset_index(drop=True)


# ---------------------------------------------------------------------------------------------- build
def monta(sedes, pop, censo, idhm, regioes):
    """Joins the sources. Returns one row per municipality of the seats file plus the municipalities that appear in
    the IBGE tables (population, census, IDHM) but not in the seats file (fora_da_base_de_sedes)."""
    base = sedes.copy()
    base['fora_da_base_de_sedes'] = False
    conhecidos = set(base['munic7'])
    fora = sorted((set(pop['munic7']) | set(censo['munic7']) | set(idhm['munic7'])) - conhecidos)
    if fora:
        ruins = [c for c in fora if c[:2] not in UF_SIGLA]
        if ruins:
            raise ValueError('municipality outside the seats file with an unknown state prefix: %s' % ruins[0])
        extra = pd.DataFrame({'munic7': fora, 'uf': [UF_SIGLA[c[:2]] for c in fora], 'lat': np.nan, 'lon': np.nan,
                              'capital': False, 'fora_da_base_de_sedes': True}, columns=list(base.columns))
        extra = extra.astype(base.dtypes.to_dict())
        base = pd.concat([base, extra], ignore_index=True)
    base['munic'] = base['munic7'].map(cod6)
    if base['munic'].duplicated().any():
        raise ValueError('duplicate municipality code (6 digits): %s' % base['munic'][base['munic'].duplicated()].iloc[0])
    if len(base) != len(sedes) + len(fora):
        raise ValueError('row count %d is not seats %d + outside the seats file %d' % (len(base), len(sedes), len(fora)))
    base = base.set_index('munic7', drop=False)

    # population: estimates, Census 2022 total, 2023 interpolated
    est = pop[pop['ano'].isin(ANOS_ESTIMADOS)].pivot(index='munic7', columns='ano', values='valor')
    cen = censo.pivot(index='munic7', columns='classe', values='valor')
    faltam = [a for a in ANOS_ESTIMADOS if a not in est.columns]
    if faltam:
        raise KeyError('table 6579: years %s missing; years found: %s' % (faltam, sorted(est.columns)))
    faltam = [c for c in (CLASSE_TOTAL, CLASSE_URBANA) if c not in cen.columns]
    if faltam:
        raise KeyError('table 9923: classes %s (%s Total, %s Urbana) missing; classes found: %s'
                       % (faltam, CLASSE_TOTAL, CLASSE_URBANA, sorted(cen.columns)))
    for a in ANOS_ESTIMADOS:
        base['populacao_%d' % a] = est[a].reindex(base.index)
    total = cen[CLASSE_TOTAL].reindex(base.index)
    urbana = cen[CLASSE_URBANA].reindex(base.index)
    base['populacao_2022'] = total
    base['populacao_2023'] = (base['populacao_2022'] + base['populacao_2024']) / 2
    base['populacao_2023_interpolada'] = base['populacao_2023'].notna()     # True only where it was computed
    base['populacao_incompleta'] = base[['populacao_%d' % a for a in ANOS]].isna().any(axis=1)
    base['urbanizacao'] = (urbana / total.where(total > 0))
    if ((base['urbanizacao'] < 0) | (base['urbanizacao'] > 1)).any():
        raise ValueError('urban share outside [0, 1] for %s' % base.index[(base['urbanizacao'] < 0) |
                                                                          (base['urbanizacao'] > 1)][0])

    # IDHM 2010, from the origin where the municipality was installed later and the origin is documented
    base['idhm'] = idhm.set_index('munic7')['idhm'].reindex(base.index)
    base['idhm_de_origem'] = False
    base['coord_de_origem'] = False
    base['origem_munic7'] = ''
    base['lat'] = base['lat'].astype(float)
    base['lon'] = base['lon'].astype(float)
    for novo, o in ORIGENS.items():
        if novo not in base.index:
            continue
        orig = o['origem']
        if np.isnan(base.at[novo, 'idhm']) and orig in base.index and not np.isnan(base.at[orig, 'idhm']):
            base.at[novo, 'idhm'] = base.at[orig, 'idhm']
            base.at[novo, 'idhm_de_origem'] = True
            base.at[novo, 'origem_munic7'] = orig
        if base.at[novo, 'fora_da_base_de_sedes'] and orig in base.index and not base.at[orig, 'fora_da_base_de_sedes']:
            base.at[novo, 'lat'] = base.at[orig, 'lat']
            base.at[novo, 'lon'] = base.at[orig, 'lon']
            base.at[novo, 'coord_de_origem'] = True
            base.at[novo, 'origem_munic7'] = orig
    base['idhm_ausente'] = base['idhm'].isna()
    base['coord_ausente'] = base['lat'].isna() | base['lon'].isna()

    reg = regioes.set_index('munic')['regiao_saude']
    base['regiao_saude'] = base['munic'].map(reg).fillna('').astype(str)

    cols = (['munic', 'munic7', 'uf', 'regiao_saude', 'lat', 'lon'] + ['populacao_%d' % a for a in ANOS] +
            ['urbanizacao', 'idhm', 'capital', 'populacao_2023_interpolada', 'idhm_de_origem', 'idhm_ausente',
             'fora_da_base_de_sedes', 'coord_de_origem', 'origem_munic7', 'coord_ausente', 'populacao_incompleta'])
    return base[cols].sort_values('munic').reset_index(drop=True)


def principal(raiz=RAIZ):
    def json_de(rel):
        with open(os.path.join(raiz, rel), encoding='utf-8') as f:
            return json.load(f)
    sedes = le_sedes(os.path.join(raiz, ARQ_SEDES))
    pop = le_sidra(json_de(ARQ_POP))
    censo = le_sidra(json_de(ARQ_CENSO))
    idhm = le_idhm(json_de(ARQ_IDHM))
    regioes = le_regioes(os.path.join(raiz, ARQ_BASE_TERR))
    out = monta(sedes, pop, censo, idhm, regioes)
    destino = os.path.join(raiz, SAIDA)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    out.to_csv(destino, index=False, compression='gzip', float_format='%.10g')
    # ---- report -----------------------------------------------------------------------------------------
    f = out['fora_da_base_de_sedes']
    print('municipalities: %d (seats file: %d, outside the seats file: %d)' % (len(out), len(sedes), int(f.sum())))
    for c in out[f].itertuples():
        print('  outside the seats file: %s %s, coordinates %s (origin %s)'
              % (c.munic7, c.uf, 'from origin' if c.coord_de_origem else 'EMPTY', c.origem_munic7 or 'none'))
    print('capitals: %d' % int(out['capital'].sum()))
    print('without coordinates: %d' % int(out['lat'].isna().sum()))
    print('without health region: %d' % int((out['regiao_saude'] == '').sum()))
    for a in ANOS:
        n = int(out['populacao_%d' % a].isna().sum())
        if n:
            print('without population %d: %d' % (a, n))
    print('without urbanization: %d' % int(out['urbanizacao'].isna().sum()))
    print('IDHM: from source %d, from origin %d, empty %d'
          % (int((~out['idhm'].isna() & ~out['idhm_de_origem']).sum()), int(out['idhm_de_origem'].sum()),
             int(out['idhm_ausente'].sum())))
    for c in out[out['idhm_de_origem']].itertuples():
        print('  IDHM of the origin: %s %s from %s' % (c.munic7, c.uf, c.origem_munic7))
    for c in out[out['idhm_ausente']].itertuples():
        print('  IDHM empty: %s %s' % (c.munic7, c.uf))
    print('written: %s' % destino)


if __name__ == '__main__':
    principal()
