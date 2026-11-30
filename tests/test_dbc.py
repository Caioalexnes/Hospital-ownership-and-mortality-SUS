"""Tests of code/dbc.py: a synthetic DBF and a real small DBC compared with pyreaddbc."""
import glob
import os
import struct

import pytest

import dbc

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.normpath(os.path.join(AQUI, '..'))


def primeiro_dbc():
    """First official DATASUS .dbc under data/raw/datasus/ (not committed), or None."""
    achados = sorted(glob.glob(os.path.join(RAIZ, 'data', 'raw', 'datasus', '**', '*.dbc'), recursive=True))
    return achados[0] if achados else None


def _bytes(caminho):
    with open(caminho, 'rb') as f:
        return f.read()


def escreve_dbf(caminho, campos, registros, apagados=()):
    """Writes a dBase III file: campos = [(nome, tipo, tamanho)], registros = list of lists of str."""
    tam_reg = 1 + sum(c[2] for c in campos)
    tam_cab = 32 + 32 * len(campos) + 1
    cab = struct.pack('<BBBBIHH20x', 3, 126, 1, 1, len(registros), tam_cab, tam_reg)
    desc = b''
    for nome, tipo, tam in campos:
        desc += nome.encode('latin-1').ljust(11, b'\0') + tipo.encode() + b'\0' * 4 + bytes([tam, 0]) + b'\0' * 14
    corpo = b''
    for i, r in enumerate(registros):
        corpo += (b'*' if i in apagados else b' ')
        for (nome, tipo, tam), v in zip(campos, r):
            corpo += v.encode('latin-1').ljust(tam, b' ')
    with open(caminho, 'wb') as f:
        f.write(cab + desc + b'\r' + corpo + b'\x1a')


def test_le_dbf_synthetic(tmp_path):
    p = str(tmp_path / 'a.dbf')
    escreve_dbf(p, [('N_AIH', 'C', 13), ('NOME', 'C', 8), ('IDADE', 'N', 3)],
                [['3515000000001', 'ANA ', ' 45'], ['3515000000002', 'JOSÉ', '  7'],
                 ['3515000000003', 'APAGADO', ' 99'], ['3515000000004', '', '']], apagados=(2,))
    df = dbc.le_dbf(p)
    assert dbc.nomes_dbf(p) == ['N_AIH', 'NOME', 'IDADE']
    assert list(df.columns) == ['N_AIH', 'NOME', 'IDADE']
    assert df['N_AIH'].tolist() == ['3515000000001', '3515000000002', '3515000000004']
    assert df['NOME'].tolist() == ['ANA', 'JOSÉ', '']
    assert df['IDADE'].tolist() == ['45', '7', '']
    sub = dbc.le_dbf(p, ['IDADE', 'N_AIH'])
    assert list(sub.columns) == ['IDADE', 'N_AIH']
    with pytest.raises(KeyError):
        dbc.le_dbf(p, ['NAO_EXISTE'])


def test_le_dbf_truncated_file_raises(tmp_path):
    p = str(tmp_path / 'a.dbf')
    escreve_dbf(p, [('A', 'C', 5)], [['x'], ['y']])
    dados = _bytes(p)
    with open(p, 'wb') as f:
        f.write(dados[:-4])
    with pytest.raises(ValueError):
        dbc.le_dbf(p)


def test_compila_blast_is_cached(tmp_path):
    destino = str(tmp_path / 'blast')
    b1 = dbc.compila_blast(destino)
    assert os.path.isfile(b1) and os.access(b1, os.X_OK)
    t = os.path.getmtime(b1)
    assert dbc.compila_blast(destino) == b1
    assert os.path.getmtime(b1) == t


def test_dbc_para_dbf_handbuilt_body(tmp_path):
    """No pyreaddbc, no data/raw: header + 4 CRC bytes + the 8-byte implode stream documented in blast.c
    (00 04 82 24 25 8f 80 7f, which decompresses to 'AIAIAIAIAIAIA') must give header + those 13 bytes."""
    corpo_comprimido = bytes([0x00, 0x04, 0x82, 0x24, 0x25, 0x8F, 0x80, 0x7F])
    ref = str(tmp_path / 'ref.dbf')
    escreve_dbf(ref, [('X', 'C', 12)], [['IAIAIAIAIAIA']])
    dbf = _bytes(ref)
    tam_cab = struct.unpack_from('<H', dbf, 8)[0]
    cab = dbf[:tam_cab]
    origem = str(tmp_path / 'a.dbc')
    with open(origem, 'wb') as f:
        f.write(cab + b'\xde\xad\xbe\xef' + corpo_comprimido)      # the CRC bytes are skipped, not checked
    blast = dbc.compila_blast(str(tmp_path / 'blast'))
    destino = str(tmp_path / 'a.dbf')
    dbc.dbc_para_dbf(origem, destino, blast)
    assert _bytes(destino) == cab + b'AIAIAIAIAIAIA'
    df = dbc.le_dbf(destino)
    assert df['X'].tolist() == ['IAIAIAIAIAIA']
    # a corrupt body is an error, and leaves no destination file
    ruim = str(tmp_path / 'b.dbc')
    with open(ruim, 'wb') as f:
        f.write(cab + b'\0\0\0\0' + b'\x07\x04\xff\xff')
    with pytest.raises(ValueError):
        dbc.dbc_para_dbf(ruim, str(tmp_path / 'b.dbf'), blast)
    assert not os.path.exists(str(tmp_path / 'b.dbf'))


def test_official_dbc_header_consistent_with_body(tmp_path):
    """On an official DATASUS file (when present): the decompressed body matches the record count and record length
    of the header. Needs gcc only."""
    oficial = primeiro_dbc()
    if oficial is None:
        pytest.skip('no official DATASUS .dbc under data/raw/datasus/ (data/raw is not committed)')
    blast = dbc.compila_blast(str(tmp_path / 'blast'))
    dbf = str(tmp_path / 'x.dbf')
    dbc.dbc_para_dbf(oficial, dbf, blast)
    dados = _bytes(dbf)
    nrec, tam_cab, tam_reg = struct.unpack_from('<IHH', dados, 4)
    assert len(dados) - tam_cab in (nrec * tam_reg, nrec * tam_reg + 1)   # optional 0x1A end mark
    assert len(dbc.le_dbf(dbf, dbc.nomes_dbf(dbf)[:1])) <= nrec


def test_dbc_equals_pyreaddbc(tmp_path):
    """Extra check, only where pyreaddbc is installed (development)."""
    pyreaddbc = pytest.importorskip('pyreaddbc')
    SIDS = primeiro_dbc()
    if SIDS is None:
        pytest.skip('no official DATASUS .dbc under data/raw/datasus/ (data/raw is not committed)')
    blast = dbc.compila_blast(str(tmp_path / 'blast'))
    meu = str(tmp_path / 'meu.dbf')
    ref = str(tmp_path / 'ref.dbf')
    dbc.dbc_para_dbf(SIDS, meu, blast)
    pyreaddbc.dbc2dbf(SIDS, ref)
    assert _bytes(meu) == _bytes(ref)
    df = dbc.le_dbf(meu)
    assert len(df) > 0 and df.shape[1] > 3
    dbfread = pytest.importorskip('dbfread')
    ref_rec = list(dbfread.DBF(ref, encoding='latin-1', raw=True))
    assert len(ref_rec) == len(df)
    for col in df.columns:
        esperado = [r[col].decode('latin-1').strip() if isinstance(r[col], bytes) else str(r[col]).strip()
                    for r in ref_rec]
        assert df[col].tolist() == esperado, col


def test_le_dbf_shared_values_equal_plain_decoding(tmp_path):
    """The memory-mapped reader that decodes each distinct value once gives the values of a plain record-by-record
    decoding (repeated codes, blanks, latin-1 text, deleted records), and a file without records gives an empty
    frame with the requested columns; the file can be removed right after reading."""
    import numpy as np
    rng = np.random.default_rng(1)
    campos = [('N_AIH', 'C', 13), ('IDENT', 'C', 1), ('DIAG', 'C', 4), ('NOME', 'C', 6)]
    cods = ['I219', 'J189', '', 'I10 ', '0000']
    regs = [['%013d' % i, rng.choice(['1', '5', '']), rng.choice(cods), rng.choice(['JOSÉ', ' ANA', ''])]
            for i in range(500)]
    apagados = set(rng.choice(500, 40, replace=False).tolist())
    p = str(tmp_path / 'a.dbf')
    escreve_dbf(p, campos, regs, apagados=apagados)
    df = dbc.le_dbf(p, ['DIAG', 'N_AIH', 'IDENT', 'NOME'])
    vivos = [r for i, r in enumerate(regs) if i not in apagados]
    assert df['N_AIH'].tolist() == [r[0] for r in vivos]
    assert df['IDENT'].tolist() == [r[1] for r in vivos]
    assert df['DIAG'].tolist() == [r[2].strip() for r in vivos]
    assert df['NOME'].tolist() == [r[3].strip() for r in vivos]
    os.remove(p)
    vazio = str(tmp_path / 'v.dbf')
    escreve_dbf(vazio, campos, [])
    e = dbc.le_dbf(vazio, ['IDENT', 'DIAG'])
    assert list(e.columns) == ['IDENT', 'DIAG'] and len(e) == 0
