"""Resource comparison by hospital type (pre-analysis plan, Section 10): staff hours, beds, occupancy and value paid
per SUS admission, by the type the hospital holds in the year. Descriptive: no hypothesis is registered. It reads only
outputs of earlier scripts, never raw files.

Reads
  data/derived/recursos.csv.gz            09_recursos.py: cnes, ano, uf, leitos_exist, leitos_sus, fatia_sus and the
                                          hospital hours horas_hosp_<medico|enfermeiro|tecnico> (the other hours are
                                          not read);
  data/derived/sih/recursos_sih.csv.gz    12_recursos_sih.py: cnes, ano, internacoes, obitos, obitos_1, dias,
                                          valor. internacoes and obitos_1 are the admissions (IDENT 1 records) and
                                          their deaths; obitos, dias and valor are over IDENT 1 and long-stay
                                          (IDENT 5) records. ano is the year of admission for IDENT 1 records and
                                          the year billed (the competence) for IDENT 5 records;
  data/derived/hospitais_mes.csv.gz       the type of the hospital-year, 04_distancias.tipo_no_ano (the type held in
                                          most months);
  data/derived/amostra.csv.gz             06_amostra.py, columns cnes, ano, condicao, idade, sexo, charlson_pre: the
                                          case mix of the hospital-year's four-condition admissions.
CNES codes are 7-character text (02_hospitais.cnes7).

Measures per hospital-year (medidas; PAP Section 10). Hours are apportioned by the SUS share of beds: the SUS-attributed
hours of a category are horas_hosp_<categoria> x fatia_sus. Then
  horas_<categoria>_por_mil_internacoes / _por_mil_sobreviventes   attributed hours per 1,000 SUS admissions, and per
                                          1,000 survivors (internacoes - obitos_1, the admissions less their own
                                          deaths; obitos, which adds the deaths closing long-stay records, is not
                                          used: ruling of 03/12/2026);
  leitos_sus_por_mil_internacoes / _por_mil_sobreviventes          SUS beds, the same way;
  ocupacao                                dias / (leitos_sus x days of the year; 366 in leap years);
  valor_medio                             valor / internacoes.
A measure whose denominator is 0 is NaN; the run prints how many hospital-years of the sample each measure loses.

Sample (base): hospital-years of recursos.csv.gz in the main years (2015-2019 and 2022-2025) with leitos_exist > 0 (PAP:
"hospitals with beds"; leitos_sus may be 0), a SIH row with internacoes > 0, a
defined type (not 'indefinido', not missing), at least one four-condition admission in amostra.csv.gz and a uf. The
losses of each step are printed and written to results/13_recursos_amostra.csv (passo, perdidos, restantes). Its first
row (amostra_sem_recursos, final review M10) counts the other side: the hospital-years with four-condition admissions
in amostra.csv.gz in the main years that have no row in recursos.csv.gz (perdidos) and those that have one
(restantes); the steps after it start from recursos.csv.gz (inicio). Where
leitos_sus is 0 the measures with it as denominator (beds per admission, occupancy) are NaN and counted; the attributed
hours are 0 (fatia_sus = 0). The case mix
(CASO_MIX) is the share of each condition (pneumonia is the omitted one: the four shares sum to 1 and the state x year
effects absorb the constant), the mean age, the share of women (sexo 'F') and the mean charlson_pre.

Regression (regride), for each measure: WLS on the type dummies (public is the reference; terms filantropico,
lucrativo, oss) and the case mix, with absorbed uf x year effects (uf of recursos.csv.gz), weights internacoes,
clustered by hospital (comum.regressao); p and ep from t with G-1 degrees of freedom (05_estimadores._tabela).
Hospital-years with a NaN measure or a missing control are left out of that measure's regression, and so are the
singletons of the fixed effects. The check (amostra 'sus90') is the same regression on hospital-years with
fatia_sus >= 0.9; 'todos' is the whole sample.

Writes results/13_recursos.csv, columns SAIDA_COLS, per measure and sample the three type terms and, for each type,
a row termo = media_<tipo>: the unadjusted mean of the measure in that type weighted by admissions (coef; ep and p
NaN; n_hospital_anos and hospitais count its rows with the measure defined). n_hospital_anos and hospitais of the
regression rows are those of the estimate (after the singletons).

Usage (repository root): python code/13_recursos.py [--raiz DIR]
"""
import argparse
import calendar
import importlib
import os
import sys

import numpy as np
import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
RAIZ = os.path.normpath(os.path.join(AQUI, '..'))
import comum as C  # noqa: E402

H = importlib.import_module('02_hospitais')
D = importlib.import_module('04_distancias')
A = importlib.import_module('06_amostra')
E = importlib.import_module('05_estimadores')

ARQ_RECURSOS = 'data/derived/recursos.csv.gz'
ARQ_SIH = 'data/derived/sih/recursos_sih.csv.gz'
SAIDA = 'results/13_recursos.csv'
SAIDA_COLS = ['medida', 'amostra', 'termo', 'coef', 'ep', 'p', 'n_hospital_anos', 'hospitais']
CATEGORIAS = ('medico', 'enfermeiro', 'tecnico')
TIPOS = A.TIPOS
ENDOGENOS = list(A.ENDOGENOS)                      # the types against public: filantropico, lucrativo, oss
ANOS = [a for a in A.ANOS if a not in A.ANOS_COVID]
FATIA_MIN = 0.9
CONDICOES = list(D.CONDICOES)
CASO_MIX = ['p_' + c for c in CONDICOES[:-1]] + ['idade_media', 'p_feminino', 'charlson_medio']
MEDIDAS = ([f'horas_{c}_por_mil_{d}' for c in CATEGORIAS for d in ('internacoes', 'sobreviventes')]
           + ['leitos_sus_por_mil_internacoes', 'leitos_sus_por_mil_sobreviventes', 'ocupacao', 'valor_medio'])
AMOSTRAS = ('todos', 'sus90')


def _por(num, den):
    """num / den, NaN where den is 0 (or missing)."""
    den = pd.Series(den, index=num.index).astype(float)
    return num.astype(float) / den.where(den > 0)


def medidas(df):
    """df (cnes, ano, horas_hosp_<categoria>, leitos_sus, fatia_sus, internacoes, obitos_1, dias, valor, ...) with
    the columns MEDIDAS added (the other columns are kept). Survivors are internacoes - obitos_1: the deaths of the
    admissions (IDENT 1 records) only, not obitos, which also counts the deaths closing long-stay records."""
    m = df.copy()
    sobrev = m['internacoes'] - m['obitos_1']
    for c in CATEGORIAS:
        atribuidas = m['horas_hosp_' + c] * m['fatia_sus']
        m[f'horas_{c}_por_mil_internacoes'] = 1000 * _por(atribuidas, m['internacoes'])
        m[f'horas_{c}_por_mil_sobreviventes'] = 1000 * _por(atribuidas, sobrev)
    m['leitos_sus_por_mil_internacoes'] = 1000 * _por(m['leitos_sus'], m['internacoes'])
    m['leitos_sus_por_mil_sobreviventes'] = 1000 * _por(m['leitos_sus'], sobrev)
    dias_ano = m['ano'].astype(int).map(lambda a: 366 if calendar.isleap(a) else 365)
    m['ocupacao'] = _por(m['dias'], m['leitos_sus'] * dias_ano)
    m['valor_medio'] = _por(m['valor'], m['internacoes'])
    return m


def conta_nan(m):
    """Hospital-years with each measure undefined (NaN)."""
    return {k: int(m[k].isna().sum()) for k in MEDIDAS}


def caso_misto(amostra):
    """Case mix per hospital-year of the main years from the admissions of the sample (cnes, ano, condicao, idade,
    sexo, charlson_pre): the share of each condition (p_<condicao>), mean age, share of women, mean charlson_pre."""
    a = amostra[amostra['ano'].isin(ANOS)]
    d = pd.DataFrame({'cnes': a['cnes'].astype(str).map(H.cnes7).to_numpy(), 'ano': a['ano'].astype(int).to_numpy(),
                      'condicao': a['condicao'].astype(str).to_numpy(), 'idade': a['idade'].astype(float).to_numpy(),
                      'feminino': (a['sexo'].astype(str) == 'F').astype(float).to_numpy(),
                      'charlson': a['charlson_pre'].astype(float).to_numpy()})
    g = d.groupby(['cnes', 'ano'])
    out = g.agg(n_amostra=('condicao', 'size'), idade_media=('idade', 'mean'), p_feminino=('feminino', 'mean'),
                charlson_medio=('charlson', 'mean'))
    for c in CONDICOES:
        out['p_' + c] = (d['condicao'] == c).groupby([d['cnes'], d['ano']]).mean()
    return out.reset_index()


PASSOS_COLS = ['passo', 'perdidos', 'restantes']
SAIDA_AMOSTRA = 'results/13_recursos_amostra.csv'


def base(raiz=RAIZ):
    """The hospital-years of the sample (see the module docstring) and the losses of each step. Returns (b, passos):
    b has the type, its dummies tipo_<tipo>, uf_ano, the case mix and the inputs of the measures, and every measure
    (medidas); passos is a DataFrame (PASSOS_COLS) whose first row (amostra_sem_recursos) counts the hospital-years
    with four-condition admissions in amostra.csv.gz in the main years that are absent from recursos.csv.gz
    (perdidos) and present in it (restantes); then it starts from the hospital-years of recursos.csv.gz in the main
    years with leitos_exist > 0 (inicio) and counts, in order, those lost for having no SIH row (sem_linha_sih), no
    admission (internacoes_zero), no type (sem_tipo), an undefined type (tipo_indefinido), no four-condition
    admission (sem_amostra) and a missing uf (sem_uf)."""
    rec = pd.read_csv(os.path.join(raiz, ARQ_RECURSOS), dtype={'cnes': str})
    cols = ['cnes', 'ano', 'uf', 'leitos_exist', 'leitos_sus', 'fatia_sus'] + ['horas_hosp_' + c for c in CATEGORIAS]
    rec = rec[cols].copy()
    rec['cnes'] = rec['cnes'].map(H.cnes7)
    am = A.le_amostra(os.path.join(raiz, A.SAIDA), colunas=['cnes', 'ano', 'condicao', 'idade', 'sexo', 'charlson_pre'])
    cm = caso_misto(am)
    del am
    em_rec = cm[['cnes', 'ano']].merge(rec[['cnes', 'ano']].drop_duplicates(), on=['cnes', 'ano'], how='left',
                                      indicator='_rec')['_rec'].eq('both').to_numpy()
    d = rec[rec['ano'].isin(ANOS) & (rec['leitos_exist'] > 0)].reset_index(drop=True)
    passos = [('amostra_sem_recursos', int((~em_rec).sum()), int(em_rec.sum())), ('inicio', 0, len(d))]

    def passo(nome, ficam):
        nonlocal d
        passos.append((nome, int((~ficam).sum()), int(ficam.sum())))
        d = d[ficam].reset_index(drop=True)

    sihr = pd.read_csv(os.path.join(raiz, ARQ_SIH), dtype={'cnes': str})
    sihr['cnes'] = sihr['cnes'].map(H.cnes7)
    d = d.merge(sihr, on=['cnes', 'ano'], how='left', indicator='_sih')
    passo('sem_linha_sih', d.pop('_sih') == 'both')
    passo('internacoes_zero', d['internacoes'] > 0)
    hm = pd.read_csv(os.path.join(raiz, A.ARQ_HOSPITAIS), dtype={'cnes': str, 'competencia': str, 'munic': str},
                     keep_default_na=False, na_values=[''])
    hm['cnes'] = hm['cnes'].map(H.cnes7)
    tipo = D.tipo_no_ano(hm)[['cnes', 'ano', 'tipo']]
    d = d.merge(tipo, on=['cnes', 'ano'], how='left')
    passo('sem_tipo', d['tipo'].notna())
    passo('tipo_indefinido', d['tipo'].isin(TIPOS))
    d = d.merge(cm, on=['cnes', 'ano'], how='left')
    passo('sem_amostra', d['n_amostra'].notna())
    passo('sem_uf', d['uf'].notna())
    d['uf_ano'] = d['uf'].astype(str) + '_' + d['ano'].astype(str)
    for t in ENDOGENOS:
        d['tipo_' + t] = (d['tipo'] == t).astype(int)
    return medidas(d), pd.DataFrame(passos, columns=PASSOS_COLS)


def _media(d, medida, amostra):
    linhas = []
    for t in TIPOS:
        f = d[(d['tipo'] == t) & d[medida].notna()]
        w = f['internacoes'].to_numpy(float)
        coef = float(np.average(f[medida], weights=w)) if len(f) else np.nan
        linhas.append({'medida': medida, 'amostra': amostra, 'termo': 'media_' + t, 'coef': coef, 'ep': np.nan,
                       'p': np.nan, 'n_hospital_anos': len(f), 'hospitais': f['cnes'].nunique()})
    return linhas


def regride(b, medida, amostra='todos'):
    """The rows (SAIDA_COLS) of one measure in one sample ('todos' or 'sus90'): the three type terms of the WLS, then
    the weighted mean by type. `b` is the output of base."""
    d = b if amostra == 'todos' else b[b['fatia_sus'] >= FATIA_MIN]
    d = d.reset_index(drop=True)
    x = ['tipo_' + t for t in ENDOGENOS]
    u = d.dropna(subset=[medida] + CASO_MIX + ['uf_ano', 'cnes', 'internacoes']).reset_index(drop=True)
    r, ok = C.regressao(u, x, [['uf_ano']], 'cnes', u[CASO_MIX], medida, 'internacoes')
    G = ok['cnes'].nunique()
    b_, ep = r.params.reindex(x), r.bse.reindex(x)          # NaN for a dummy absorbed or collinear
    t = E._tabela(ENDOGENOS, b_.to_numpy(), ep.to_numpy(), G, {})
    linhas = [{'medida': medida, 'amostra': amostra, 'termo': f['termo'], 'coef': f['coef'], 'ep': f['ep'],
               'p': f['p'], 'n_hospital_anos': len(ok), 'hospitais': G} for _, f in t.iterrows()]
    return pd.DataFrame(linhas + _media(d, medida, amostra), columns=SAIDA_COLS)


def analise(b):
    """regride for every measure and sample, in the order of MEDIDAS and AMOSTRAS."""
    return pd.concat([regride(b, m, a) for m in MEDIDAS for a in AMOSTRAS], ignore_index=True)[SAIDA_COLS]


def principal(raiz=RAIZ):
    b, passos = base(raiz)
    print(passos.to_string(index=False))
    print('hospital-years in the sample: %d (%d hospitals); with fatia_sus >= %.1f: %d'
          % (len(b), b['cnes'].nunique(), FATIA_MIN, int((b['fatia_sus'] >= FATIA_MIN).sum())))
    print('hospital-years by type: %s' % b['tipo'].value_counts().to_dict())
    for k, v in conta_nan(b).items():
        print('undefined (denominator 0) %s: %d' % (k, v))
    out = analise(b)
    destino = os.path.join(raiz, SAIDA)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    A.grava_atomico(lambda t: out.to_csv(t, index=False, float_format='%.10g'), destino)
    A.grava_atomico(lambda t: passos.to_csv(t, index=False), os.path.join(raiz, SAIDA_AMOSTRA))
    print('written: %s (%d rows)' % (destino, len(out)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', default=RAIZ)
    principal(ap.parse_args(argv).raiz)
    return 0


if __name__ == '__main__':
    sys.exit(main())
