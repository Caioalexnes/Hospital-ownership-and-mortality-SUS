"""Every estimate registered in the pre-analysis plan (Sections 7-9: estimation, inference and multiple testing,
checks), as data. A library like comum.py (not numbered); no data file is read. Later tasks loop over
`estimativas()`.

`estimativas(sinalizadas=())` is a list with one dict per registered group of estimates, with the keys
  caminho          'iv' (path 2, three types), 'iv_2tipos' (path 2, two types) or 'ajuste' (path 1, OLS);
  especificacao    name (principal, ajuste, c1_..., c12_...; c11_diag4 appears once per path);
  amostra_arquivo  'amostra' or 'amostra_<rotulo>' (06_amostra.rotulo): the sample file read;
  filtro           None, 'sem_capitais' or 'proprio_municipio' (aplica_filtro);
  fes, controles   list of lists of fixed-effect columns, list of control columns;
  endogenas, instrumentos   the type dummies and instruments (path 1: the three dummies, no instruments);
  flag             boolean column of the IV sample (amostra_iv, amostra_iv2) or None (path 1);
  anos             admission years (main 2015-2019 and 2022-2025; c1_com_covid 2015-2025);
  desfechos        outcomes (morte, transferencia, dias, morte_ou_transferencia);
  amostras         'conjunta' (the four conditions pooled) and/or the conditions;
  familia          'holm' for `principal` (whose members are named by `familias()`), None otherwise.
c12_sem_sinalizadas (Check 12) is added only when `sinalizadas` (the conditions flagged by results/10_margem.csv)
is not empty; its key `exclui_condicoes` lists the conditions the pooled sample leaves out. ValueError if all
four conditions are flagged (no sample would remain) or a name is not a condition.

`familias()` returns family name -> list of (caminho, especificacao, desfecho, amostra, contraste), the members of
each Holm family. The outcome `morte_ou_transferencia` (Check 5) belongs to `principal` and has no family.
"""
import importlib
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

A = importlib.import_module('06_amostra')
E = importlib.import_module('05_estimadores')
PE = importlib.import_module('07_primeiro_estagio')
PO = importlib.import_module('08_poder')

CONDICOES = tuple(A.sih.CONDICOES)
ANOS = [a for a in A.ANOS if a not in A.ANOS_COVID]
ANOS_COM_COVID = list(A.ANOS)
DESFECHOS = ('morte', 'transferencia', 'dias', 'morte_ou_transferencia')
FILTROS = (None, 'sem_capitais', 'proprio_municipio')


def aplica_filtro(df, filtro):
    """Rows of `df` kept by a registered filter: None keeps all; 'sem_capitais' the rows with `capital` False;
    'proprio_municipio' those with munic_mov == munic_res. ValueError for another value."""
    if filtro is None:
        return df
    if filtro == 'sem_capitais':
        return df[~df['capital'].astype(bool)]
    if filtro == 'proprio_municipio':
        return df[df['munic_mov'] == df['munic_res']]
    raise ValueError('unknown filter %r: expected one of %s' % (filtro, ', '.join(map(str, FILTROS))))


def _troca(fes, de, para):
    """The list of fixed effects with the group [de] replaced by [para] (one occurrence, else ValueError)."""
    if [de] not in fes:
        raise ValueError('fixed effect %r not in %r' % (de, fes))
    return [[para] if f == [de] else list(f) for f in fes]


def _iv(especificacao, fes=None, amostra_arquivo='amostra', filtro=None, anos=None, desfechos=('morte',),
        amostras=('conjunta',), familia=None, **extra):
    endogenas, instrumentos, flag = PE.desenho('principal')
    return {'caminho': 'iv', 'especificacao': especificacao, 'amostra_arquivo': amostra_arquivo, 'filtro': filtro,
            'fes': PE.fes('principal') if fes is None else fes, 'controles': list(PE.CONTROLES),
            'endogenas': list(endogenas), 'instrumentos': list(instrumentos), 'flag': flag,
            'anos': list(ANOS if anos is None else anos), 'desfechos': tuple(desfechos),
            'amostras': tuple(amostras), 'familia': familia, **extra}


def _ajuste(especificacao, fes=None, filtro=None, desfechos=('morte',), amostras=('conjunta',)):
    return {'caminho': 'ajuste', 'especificacao': especificacao, 'amostra_arquivo': 'amostra', 'filtro': filtro,
            'fes': [list(f) for f in (PO.FES_AJUSTE if fes is None else fes)], 'controles': [],
            'endogenas': list(PO.ENDOGENAS), 'instrumentos': [], 'flag': None, 'anos': list(ANOS),
            'desfechos': tuple(desfechos), 'amostras': tuple(amostras), 'familia': None}


def estimativas(sinalizadas=()):
    """The registered estimates (see the module docstring); c12_sem_sinalizadas only if `sinalizadas`."""
    sinalizadas = tuple(sinalizadas)
    for c in sinalizadas:
        if c not in CONDICOES:
            raise ValueError('unknown condition %r: expected one of %s' % (c, ', '.join(CONDICOES)))
    if sinalizadas and set(sinalizadas) >= set(CONDICOES):
        raise ValueError('all four conditions are flagged: no sample would remain for c12_sem_sinalizadas')
    todas = ('conjunta',) + CONDICOES
    fes_p = PE.fes('principal')
    dois = PE.desenho('principal_2tipos')
    c8 = _iv('c8_dois_tipos', fes=PE.fes('principal_2tipos'))
    c8.update(caminho='iv_2tipos', endogenas=list(dois[0]), instrumentos=list(dois[1]), flag=dois[2])
    lista = [
        _iv('principal', desfechos=DESFECHOS, amostras=todas, familia='holm'),
        _ajuste('ajuste', desfechos=DESFECHOS, amostras=todas),
        _iv('c1_com_covid', anos=ANOS_COM_COVID),
        _iv('c2_regiao_saude_ano', fes=_troca(fes_p, 'uf_ano', 'regiao_ano')),
        _iv('c3_sem_capitais', filtro='sem_capitais'),
        _iv('c4_minimo6', amostra_arquivo='amostra_minimo6'),
        _iv('c4_minimo24', amostra_arquivo='amostra_minimo24'),
        _iv('c6_com_eletivas', amostra_arquivo='amostra_com_eletivas'),
        _iv('c7_charlson_todos', fes=_troca(fes_p, PE.CHARLSON, 'charlson_todos_cat')),
        c8,
        _iv('c9a_so_contratos', amostra_arquivo='amostra_so_contratos'),
        _iv('c9b_sem_duvida', amostra_arquivo='amostra_sem_duvida'),
        _iv('c9c_continuo', amostra_arquivo='amostra_continuo'),
        _ajuste('c10_proprio_municipio', filtro='proprio_municipio'),
        _iv('c11_diag4', fes=_troca(fes_p, 'diag3', 'diag4')),
        _ajuste('c11_diag4', fes=_troca(PO.FES_AJUSTE, 'diag3', 'diag4')),
    ]
    if sinalizadas:
        lista.append(_iv('c12_sem_sinalizadas', exclui_condicoes=sinalizadas,
                         amostras=('conjunta',)))
    return lista


def familias(sinalizadas=()):
    """Holm families: name -> list of (caminho, especificacao, desfecho, amostra, contraste). `sinalizadas` is
    accepted for symmetry with estimativas and changes nothing: c12 belongs to no family."""
    tipos = PO.PRIMARIOS
    p = ('iv', 'principal')
    fam = {'primaria': [p + ('morte', 'conjunta', t) for t in tipos]}
    for t in tipos:
        fam['condicao_' + t] = [p + ('morte', c, t) for c in CONDICOES]
    for d in ('transferencia', 'dias'):
        fam[d] = [p + (d, 'conjunta', t) for t in tipos]
    return fam
