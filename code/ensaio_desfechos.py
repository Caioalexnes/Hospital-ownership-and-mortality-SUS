"""SYNTHETIC outcome files for the rehearsal of code/11_estimacao.py on the real design (Phase 2 plan, Task 9; final
review I2): random draws keyed to the ids of the base files, never derived from any outcome. They are not outcomes.

Reads <raiz>/data/derived/sih/base_<ano>.csv.gz (01_sih.py; only id_aih and dt_inter) for every processing year
2015-2026 (01_sih.ANOS_ARQUIVOS) and writes beside each one desfechos_<ano>.csv.gz with the columns and text formats
of 01_sih.py's (id_aih and 01_sih.DESFECHO_COLS, every column text, gzip), one row per id_aih of base_<ano>, in its
order (the join of 11 is then one to one and complete):
  morte      '1' with probability P_MORTE (10%), else '0';
  cobranca   '41' (discharge by death) when morte is '1'; else '31' (transfer) with probability P_TRANSFERENCIA (3%),
             else '12' (discharge);
  dias_perm  a Poisson(5) number of days, as a whole number;
  dt_saida   dt_inter plus dias_perm, AAAAMMDD ('' where dt_inter is not a date);
  uti_dias   0, or for 10% a Poisson(3) number of days, at most dias_perm;
  val_tot    a lognormal amount in reais (median 1,500), with two decimals.
The draws come from numpy's default_rng([semente, ano]): the same seed gives the same files.

Before writing anything it refuses (exit status 1, nothing written) if any file whose name starts with desfechos_
exists anywhere under the root (real outcome files, their parts, earlier synthetic files or the count parts of 11),
if the marker below exists, or if a base file is missing. It writes the marker MARCA (the same path as
11_estimacao.MARCA_SINTETICOS) first, then the outcome files, then the marker again with the md5 of each file: with
the marker, 11_estimacao.py prints that its outcomes are synthetic, records it in results/11_execucao.json, and stops
if an outcome file of the root is not one listed there. A loud banner says that the files are synthetic.

Usage: python code/ensaio_desfechos.py --raiz R [--semente S]   (R a separate rehearsal root, never the run copy
       that will receive the real outcome files)
"""
import argparse
import datetime
import hashlib
import importlib
import json
import os
import sys

import numpy as np
import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sih = importlib.import_module('01_sih')

ANOS = list(sih.ANOS_ARQUIVOS)                                      # processing years 2015-2026
BASE = os.path.join(sih.PASTA, 'base_%d.csv.gz')
DESFECHOS = os.path.join(sih.PASTA, 'desfechos_%d.csv.gz')
MARCA = os.path.join(sih.PASTA, 'DESFECHOS_SINTETICOS.json')       # 11_estimacao.MARCA_SINTETICOS
PREFIXO = 'desfechos_'
SEMENTE = 20261203
P_MORTE = 0.10
P_TRANSFERENCIA = 0.03
DIAS_MEDIA = 5
P_UTI = 0.10
UTI_MEDIA = 3
VALOR_MEDIANA = 1500.0
VALOR_SIGMA = 0.8


def faixa(texto):
    linha = '!' * 100
    return '\n'.join([linha, '!!! ' + texto, linha])


def existentes(raiz):
    """Files under `raiz` (walked whole) whose name starts with desfechos_, as relative paths, sorted."""
    out = []
    for pasta, _, arquivos in os.walk(raiz):
        out += [os.path.relpath(os.path.join(pasta, a), raiz) for a in arquivos if a.startswith(PREFIXO)]
    return sorted(out)


def sinteticos(base, ano, semente=SEMENTE):
    """The synthetic outcome rows of the frame `base` (id_aih and dt_inter, text) of processing year `ano`: a frame of
    text columns id_aih and 01_sih.DESFECHO_COLS (module docstring)."""
    rng = np.random.default_rng([int(semente), int(ano)])
    n = len(base)
    morte = rng.uniform(size=n) < P_MORTE
    transf = ~morte & (rng.uniform(size=n) < P_TRANSFERENCIA)
    dias = rng.poisson(DIAS_MEDIA, n)
    uti = np.minimum(np.where(rng.uniform(size=n) < P_UTI, rng.poisson(UTI_MEDIA, n), 0), dias)
    valor = rng.lognormal(np.log(VALOR_MEDIANA), VALOR_SIGMA, n)
    entrada = pd.to_datetime(pd.Series(base['dt_inter'], dtype=object), format='%Y%m%d', errors='coerce')
    saida = (entrada + pd.to_timedelta(dias, unit='D')).dt.strftime('%Y%m%d')
    out = pd.DataFrame({'id_aih': base['id_aih'].to_numpy(dtype=object),
                        'morte': np.where(morte, '1', '0').astype(object),
                        'cobranca': np.where(morte, '41', np.where(transf, '31', '12')).astype(object),
                        'dias_perm': dias.astype(str).astype(object),
                        'dt_saida': saida.where(entrada.notna(), '').to_numpy(dtype=object),
                        'uti_dias': uti.astype(str).astype(object),
                        'val_tot': np.char.mod('%.2f', valor).astype(object)})
    return out[['id_aih'] + sih.DESFECHO_COLS]


def md5(caminho):
    h = hashlib.md5()
    with open(caminho, 'rb') as f:
        for bloco in iter(lambda: f.read(1 << 20), b''):
            h.update(bloco)
    return h.hexdigest()


def _grava_marca(raiz, marca):
    destino = os.path.join(raiz, MARCA)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    tmp = destino + '.tmp%d' % os.getpid()
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(marca, f, indent=2)
        f.write('\n')
    os.replace(tmp, destino)


def recusa(raiz):
    """The reasons not to write in `raiz` (an empty list when it may): files named desfechos_*, the marker, a base
    file missing."""
    motivos = []
    ja = existentes(raiz)
    if ja:
        motivos.append('%d files named %s* exist under the root (first: %s): this tool never writes where outcome '
                       'files, real or synthetic, exist' % (len(ja), PREFIXO, ja[0]))
    if os.path.exists(os.path.join(raiz, MARCA)):
        motivos.append('%s exists (an earlier rehearsal)' % MARCA)
    faltam = [BASE % a for a in ANOS if not os.path.exists(os.path.join(raiz, BASE % a))]
    if faltam:
        motivos.append('base files missing: %s' % ', '.join(faltam))
    return motivos


def escreve(raiz, semente=SEMENTE):
    """Writes the synthetic files of every year and the marker (module docstring). Returns {relative path: md5}.
    RuntimeError (nothing written) when recusa gives a reason."""
    motivos = recusa(raiz)
    if motivos:
        raise RuntimeError('refused: ' + '; '.join(motivos))
    marca = {'aviso': 'SYNTHETIC outcome files for a rehearsal of code/11_estimacao.py; not outcomes',
             'script': 'code/ensaio_desfechos.py', 'semente': int(semente),
             'escrito': datetime.datetime.now().astimezone().isoformat(timespec='seconds'), 'md5': {}}
    _grava_marca(raiz, marca)
    for a in ANOS:
        base = pd.read_csv(os.path.join(raiz, BASE % a), usecols=['id_aih', 'dt_inter'], dtype=str,
                           keep_default_na=False)
        d = sinteticos(base, a, semente)
        destino = os.path.join(raiz, DESFECHOS % a)
        sih.grava_csv(d, destino)
        marca['md5'][(DESFECHOS % a).replace(os.sep, '/')] = md5(destino)
        print('%s: %d SYNTHETIC rows (deaths %d, transfers %d)'
              % (DESFECHOS % a, len(d), int((d['morte'] == '1').sum()), int((d['cobranca'] == '31').sum())),
              flush=True)
    _grava_marca(raiz, marca)
    return marca['md5']


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--raiz', required=True, help='the rehearsal root (holds data/derived/sih/base_<ano>.csv.gz)')
    ap.add_argument('--semente', type=int, default=SEMENTE)
    a = ap.parse_args(argv)
    aviso = faixa('SYNTHETIC OUTCOMES for a rehearsal: random draws, NOT the sealed outcome files (root %s)'
                  % os.path.abspath(a.raiz))
    print(aviso, flush=True)
    motivos = recusa(a.raiz)
    if motivos:
        print('REFUSED, nothing written:\n  ' + '\n  '.join(motivos), flush=True)
        return 1
    escreve(a.raiz, a.semente)
    print(aviso, flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
