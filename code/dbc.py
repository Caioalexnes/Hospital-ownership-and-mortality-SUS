"""Reads DATASUS .dbc files with the standard library, numpy and pandas only (plus gcc, once).

A .dbc file is a dBase III (DBF) file whose records are compressed:
  bytes 0..hl-1   the DBF header, uncompressed; hl is the little-endian uint16 at bytes 8-9
  next 4 bytes    a CRC (not used here)
  the rest        the records, compressed in the PKWare Data Compression Library format ("implode")
Writing header + decompressed records gives a plain DBF. The decompressor is zlib's contrib/blast (zlib licence,
vendored in code/vendor/blast/, see its README), compiled on first use into a command that reads stdin and writes
stdout. This module was written from that format description, not from the code of pyreaddbc or read.dbc.

  compila_blast(destino)             compile the decompressor (if needed) and return its path
  dbc_para_dbf(origem, destino, blast)  .dbc -> .dbf
  nomes_dbf(caminho)                 field names of a DBF, in file order (reads only the header)
  le_dbf(caminho, colunas=None)      fixed-width DBF -> DataFrame of stripped latin-1 strings (memory-mapped;
                                     each distinct value of a field decoded once)
"""
import os
import struct
import subprocess

import numpy as np
import pandas as pd

VENDOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vendor', 'blast')
FONTES = ('blast.c', 'blast-test.c')


def compila_blast(destino):
    """Compiles zlib's blast (blast.c + the stdin-to-stdout main of blast-test.c) into `destino` unless a binary
    newer than the sources is already there. Returns the path."""
    fontes = [os.path.join(VENDOR, f) for f in FONTES] + [os.path.join(VENDOR, 'blast.h')]
    if os.path.isfile(destino) and os.access(destino, os.X_OK) and \
            os.path.getmtime(destino) >= max(os.path.getmtime(f) for f in fontes):
        return destino
    os.makedirs(os.path.dirname(os.path.abspath(destino)), exist_ok=True)
    tmp = destino + '.tmp%d' % os.getpid()
    r = subprocess.run(['gcc', '-O2', '-I', VENDOR, '-o', tmp] + fontes[:2], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError('gcc failed: ' + r.stderr)
    os.replace(tmp, destino)
    return destino


def dbc_para_dbf(origem, destino, blast):
    """Writes the DBF equivalent of the .dbc `origem` to `destino`, using the compiled decompressor `blast`."""
    with open(origem, 'rb') as f:
        dados = f.read()
    if len(dados) < 32:
        raise ValueError('%s: too short to be a DBC' % origem)
    tam_cab = struct.unpack_from('<H', dados, 8)[0]
    if tam_cab < 33 or len(dados) < tam_cab + 4:
        raise ValueError('%s: invalid header length %d' % (origem, tam_cab))
    corpo = dados[tam_cab + 4:]
    tmp = destino + '.tmp%d' % os.getpid()
    try:
        with open(tmp, 'wb') as out:
            out.write(dados[:tam_cab])
            out.flush()
            r = subprocess.run([blast], input=corpo, stdout=out, stderr=subprocess.PIPE)
        if r.returncode != 0:
            raise ValueError('%s: decompression failed (%s)' % (origem, r.stderr.decode('latin-1').strip()))
        os.replace(tmp, destino)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _campos(cab, tam_cab):
    campos = []
    pos = 32
    while pos + 32 <= tam_cab and cab[pos] != 0x0D:
        nome = cab[pos:pos + 11].split(b'\0')[0].decode('latin-1')
        campos.append((nome, cab[pos + 16]))
        pos += 32
    return campos


def nomes_dbf(caminho):
    """Field names of a DBF in file order; reads only the header."""
    with open(caminho, 'rb') as f:
        cab = f.read(32)
        tam_cab = struct.unpack_from('<H', cab, 8)[0]
        cab += f.read(tam_cab - 32)
    return [n for n, _ in _campos(cab, tam_cab)]


def _texto(col):
    """Stripped latin-1 strings of a fixed-width byte column (numpy S array), as an object array: each distinct value
    is decoded once and shared by its rows (a field of few distinct codes then costs 8 bytes a row, not a Python
    string a row)."""
    u, inv = np.unique(col, return_inverse=True)
    dec = np.char.strip(np.char.decode(u, 'latin-1')).astype(object)
    return dec[inv.reshape(-1)]


def le_dbf(caminho, colunas=None):
    """Reads a fixed-width DBF. Returns a DataFrame of strings (latin-1, stripped) with the requested columns in
    the order requested (all columns, in file order, when `colunas` is None). Records marked deleted ('*') are
    skipped. Raises KeyError for an unknown column and ValueError for a file shorter than its header says.
    The records are memory-mapped, not read into memory, and only the requested fields are copied out, one at a
    time; each distinct value of a field is decoded once (_texto)."""
    with open(caminho, 'rb') as f:
        cab = f.read(32)
        nrec, tam_cab, tam_reg = struct.unpack_from('<IHH', cab, 4)
        cab += f.read(tam_cab - 32)
    campos = _campos(cab, tam_cab)
    if sum(t for _, t in campos) + 1 != tam_reg:
        raise ValueError('%s: field lengths do not add up to the record length' % caminho)
    esperado = tam_cab + nrec * tam_reg
    if os.path.getsize(caminho) < esperado:
        raise ValueError('%s: truncated (%d bytes, header says at least %d)' % (caminho, os.path.getsize(caminho),
                                                                              esperado))
    nomes = [n for n, _ in campos]
    if colunas is None:
        colunas = nomes
    faltam = [c for c in colunas if c not in nomes]
    if faltam:
        raise KeyError('columns not in %s: %s' % (caminho, faltam))
    if nrec == 0:
        return pd.DataFrame({c: np.array([], dtype=object) for c in colunas}, columns=list(colunas))
    dt = np.dtype([('_del', 'S1')] + [('f%d' % i, 'S%d' % t) for i, (_, t) in enumerate(campos)])
    arr = np.memmap(caminho, dtype=dt, mode='r', offset=tam_cab, shape=(nrec,))
    try:
        vivo = arr['_del'] != b'*'
        todos = bool(vivo.all())
        saida = {}
        for c in colunas:
            col = arr['f%d' % nomes.index(c)]
            saida[c] = _texto(np.array(col) if todos else col[vivo])
            del col
    finally:
        del arr
    return pd.DataFrame(saida, columns=list(colunas))
