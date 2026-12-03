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
  celulas          the registered (desfecho, amostra) cells, not a cross product: principal and ajuste have
                   morte x (conjunta + the four conditions) and transferencia, dias, morte_ou_transferencia x
                   conjunta only (PAP Sections 8-9; ruling of 03/12/2026: the PAP wins over the plan's table);
                   every check has (('morte', 'conjunta'),). Outcomes: morte, transferencia, dias,
                   morte_ou_transferencia (Check 5); samples: 'conjunta' (the four conditions pooled) or a condition;
  exclui_condicoes conditions the pooled sample leaves out (empty tuple except in c12).
Family membership is given only by `familias()`. `seleciona(df, entrada, amostra)` selects the rows of a cell.
c12_sem_sinalizadas (Check 12) is added only when `sinalizadas` (the conditions flagged by results/10_margem.csv)
is not empty; ValueError if all four conditions are flagged (no sample would remain) or a name is not a condition.

`familias()` (no argument) returns family name -> list of (caminho, especificacao, desfecho, amostra, contraste), the members of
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
TODAS = ('conjunta',) + CONDICOES
CELULAS_MAIN = tuple(('morte', a) for a in TODAS) + tuple(
    (d, 'conjunta') for d in ('transferencia', 'dias', 'morte_ou_transferencia'))
CELULAS_CHECK = (('morte', 'conjunta'),)
FILTROS = (None, 'sem_capitais', 'proprio_municipio')


def _verdadeiro(s):
    """Boolean numpy array: True where `s` is True, missing counting as False."""
    return s.eq(True).fillna(False).to_numpy(bool)


def aplica_filtro(df, filtro):
    """Rows of `df` kept by a registered filter: None keeps all; 'sem_capitais' the rows whose `capital` is not
    True (a missing `capital` counts as not a capital: the row is kept); 'proprio_municipio' those with
    munic_mov == munic_res, compared as text (the columns are categories with different sets as 06_amostra.le_amostra
    reads them; they need the municipality codes themselves, not per-column integer codes), a missing value on
    either side counting as False. ValueError for another value."""
    if filtro is None:
        return df
    if filtro == 'sem_capitais':
        return df[~_verdadeiro(df['capital'])]
    if filtro == 'proprio_municipio':
        igual = df['munic_mov'].astype('string').eq(df['munic_res'].astype('string')).fillna(False)
        return df[igual.to_numpy(bool)]
    raise ValueError('unknown filter %r: expected one of %s' % (filtro, ', '.join(map(str, FILTROS))))


def seleciona(df, entrada, amostra):
    """Rows of `df` (the sample file of the entry) for one cell: the years of the entry, the IV sample flag (none
    for path 1), the filter, the excluded conditions, then the sample ('conjunta' or one condition, which must be
    one of the entry's samples and not excluded)."""
    if amostra != 'conjunta' and (amostra not in CONDICOES or amostra in entrada['exclui_condicoes']):
        raise ValueError('sample %r not available in %s' % (amostra, entrada['especificacao']))
    d = df[df['ano'].isin(entrada['anos'])]
    if entrada['flag']:
        d = d[_verdadeiro(d[entrada['flag']])]
    d = aplica_filtro(d, entrada['filtro'])
    if entrada['exclui_condicoes']:
        d = d[~d['condicao'].astype('string').isin(entrada['exclui_condicoes']).fillna(False).to_numpy(bool)]
    if amostra != 'conjunta':
        d = d[d['condicao'].astype('string').eq(amostra).fillna(False).to_numpy(bool)]
    return d


def _troca(fes, de, para):
    """Copy of the list of fixed effects with the group [de] replaced by [para]; ValueError unless [de] occurs
    exactly once."""
    if fes.count([de]) != 1:
        raise ValueError('fixed effect %r must occur once in %r' % (de, fes))
    return [[para] if f == [de] else list(f) for f in fes]


def _iv(especificacao, fes=None, amostra_arquivo='amostra', filtro=None, anos=None, celulas=CELULAS_CHECK,
        exclui_condicoes=()):
    endogenas, instrumentos, flag = PE.desenho('principal')
    return {'caminho': 'iv', 'especificacao': especificacao, 'amostra_arquivo': amostra_arquivo, 'filtro': filtro,
            'fes': [list(f) for f in (PE.fes('principal') if fes is None else fes)], 'controles': list(PE.CONTROLES),
            'endogenas': list(endogenas), 'instrumentos': list(instrumentos), 'flag': flag,
            'anos': list(ANOS if anos is None else anos), 'celulas': tuple(celulas),
            'exclui_condicoes': tuple(exclui_condicoes)}


def _ajuste(especificacao, fes=None, filtro=None, celulas=CELULAS_CHECK):
    return {'caminho': 'ajuste', 'especificacao': especificacao, 'amostra_arquivo': 'amostra', 'filtro': filtro,
            'fes': [list(f) for f in (PO.FES_AJUSTE if fes is None else fes)], 'controles': [],
            'endogenas': list(PO.ENDOGENAS), 'instrumentos': [], 'flag': None, 'anos': list(ANOS),
            'celulas': tuple(celulas), 'exclui_condicoes': ()}


def estimativas(sinalizadas=()):
    """The registered estimates (see the module docstring); c12_sem_sinalizadas only if `sinalizadas`."""
    sinalizadas = tuple(sinalizadas)
    for c in sinalizadas:
        if c not in CONDICOES:
            raise ValueError('unknown condition %r: expected one of %s' % (c, ', '.join(CONDICOES)))
    if sinalizadas and set(sinalizadas) >= set(CONDICOES):
        raise ValueError('all four conditions are flagged: no sample would remain for c12_sem_sinalizadas')
    fes_p = PE.fes('principal')
    dois = PE.desenho('principal_2tipos')
    c8 = _iv('c8_dois_tipos', fes=PE.fes('principal_2tipos'))
    c8.update(caminho='iv_2tipos', endogenas=list(dois[0]), instrumentos=list(dois[1]), flag=dois[2])
    lista = [
        _iv('principal', celulas=CELULAS_MAIN),
        _ajuste('ajuste', celulas=CELULAS_MAIN),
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
        lista.append(_iv('c12_sem_sinalizadas', exclui_condicoes=sinalizadas))
    return lista


def familias():
    """Holm families: name -> list of (caminho, especificacao, desfecho, amostra, contraste). Every member is a
    cell of `principal`; c12, the other checks and the OSS contrast are in no family."""
    tipos = PO.PRIMARIOS
    p = ('iv', 'principal')
    fam = {'primaria': [p + ('morte', 'conjunta', t) for t in tipos]}
    for t in tipos:
        fam['condicao_' + t] = [p + ('morte', c, t) for c in CONDICOES]
    for d in ('transferencia', 'dias'):
        fam[d] = [p + (d, 'conjunta', t) for t in tipos]
    return fam
