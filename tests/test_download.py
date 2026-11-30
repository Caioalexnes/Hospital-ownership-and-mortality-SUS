"""Tests of code/00_download.py with a stub fetcher (no network)."""
import hashlib
import importlib
import os
import time

import pytest

dl = importlib.import_module('00_download')


def sha(b):
    return hashlib.sha256(b).hexdigest()


def test_skips_existing_with_same_checksum(tmp_path):
    dest = tmp_path / 'a' / 'RDAC1501.dbc'
    dest.parent.mkdir()
    dest.write_bytes(b'abc')

    def buscar(url):
        raise AssertionError('the stub must not be called')

    assert dl.download('ftp://x/RDAC1501.dbc', str(dest), buscar, esperado=sha(b'abc')) == sha(b'abc')


def test_retries_then_succeeds(tmp_path):
    dest = tmp_path / 'RDAC1501.dbc'
    chamadas = []

    def buscar(url):
        chamadas.append(url)
        if len(chamadas) <= 2:
            raise ConnectionRefusedError('refused')
        return b'dados'

    assert dl.download('ftp://x/f', str(dest), buscar, tentativas=5, espera=0) == sha(b'dados')
    assert len(chamadas) == 3
    assert dest.read_bytes() == b'dados'
    assert not os.path.exists(str(dest) + '.part')


def test_gives_up_after_all_attempts_and_leaves_no_file(tmp_path):
    dest = tmp_path / 'f.dbc'

    def buscar(url):
        raise ConnectionRefusedError('refused')

    with pytest.raises(ConnectionRefusedError):
        dl.download('ftp://x/f', str(dest), buscar, tentativas=3, espera=0)
    assert not dest.exists() and not os.path.exists(str(dest) + '.part')


def test_missing_file_is_not_retried(tmp_path):
    chamadas = []

    def buscar(url):
        chamadas.append(url)
        raise dl.Ausente(url)

    with pytest.raises(dl.Ausente):
        dl.download('ftp://x/f', str(tmp_path / 'f.dbc'), buscar, tentativas=5, espera=0)
    assert len(chamadas) == 1


def test_interrupted_stream_keeps_part_but_no_complete_looking_file(tmp_path):
    dest = tmp_path / 'f.dbc'

    def buscar(url):
        yield b'meio'
        raise TimeoutError('cut')

    with pytest.raises(TimeoutError):
        dl.download('ftp://x/f', str(dest), buscar, tentativas=1, espera=0)
    assert not dest.exists()
    assert (tmp_path / 'f.dbc.part').read_bytes() == b'meio'


def test_resumes_from_part_file(tmp_path):
    total = bytes(range(256)) * 40
    metade = len(total) // 2
    dest = tmp_path / 'BASE.ZIP'
    (tmp_path / 'BASE.ZIP.part').write_bytes(total[:metade])
    offsets = []

    def buscar(url, inicio=0):
        offsets.append(inicio)
        return total[inicio:]

    assert dl.download('ftp://x/BASE.ZIP', str(dest), buscar, espera=0) == sha(total)
    assert offsets == [metade]
    assert dest.read_bytes() == total
    assert not (tmp_path / 'BASE.ZIP.part').exists()


def test_cut_call_then_next_call_resumes(tmp_path):
    total = b'0123456789' * 100
    dest = tmp_path / 'BASE.ZIP'
    offsets = []

    def corta(url, inicio=0):
        offsets.append(inicio)
        yield total[inicio:inicio + 300]
        raise TimeoutError('cut')

    with pytest.raises(TimeoutError):
        dl.download('ftp://x/f', str(dest), corta, tentativas=1, espera=0)
    assert not dest.exists() and (tmp_path / 'BASE.ZIP.part').stat().st_size == 300

    def resto(url, inicio=0):
        offsets.append(inicio)
        return total[inicio:]

    assert dl.download('ftp://x/f', str(dest), resto, espera=0) == sha(total)
    assert offsets == [0, 300]


def test_invalid_part_restarts_from_zero(tmp_path):
    total = b'abcdef'
    dest = tmp_path / 'f.bin'
    (tmp_path / 'f.bin.part').write_bytes(b'XXXXXXXXXXXX')   # longer than the file

    def buscar(url, inicio=0):
        if inicio:
            raise dl.ParcialInvalido(url)
        return total

    assert dl.download('ftp://x/f', str(dest), buscar, espera=0) == sha(total)


def test_stops_within_budget(tmp_path):
    def buscar(url):
        raise AssertionError('nothing may be fetched with a budget of 0 seconds')

    r = dl.executar('cnes_lt', 0, buscar=buscar, raiz=str(tmp_path))
    assert r['baixados'] == [] and r['ausentes'] == []
    assert len(r['pendentes']) == len(dl.arquivos('cnes_lt')) == 27 * 11
    assert dl.status_de_saida(r) == 2


def test_run_records_checksums_and_reports_missing(tmp_path):
    lista = dl.arquivos('cnes_lt')[:3]
    conteudo = {lista[0][0]: b'um', lista[1][0]: b'dois'}

    def buscar(url):
        if url in conteudo:
            return conteudo[url]
        raise dl.Ausente(url)

    r = dl.executar('cnes_lt', 100, buscar=buscar, raiz=str(tmp_path), limite=3, espera=0)
    assert len(r['baixados']) == 2 and len(r['ausentes']) == 1 and r['pendentes'] == []
    assert dl.status_de_saida(r) == 0
    linhas = (tmp_path / 'DATA_SHA256SUMS.txt').read_text().splitlines()
    assert linhas == sorted(linhas) and len(linhas) == 2
    assert linhas[0].split('  ')[0] in (sha(b'um'), sha(b'dois'))
    assert linhas[0].split('  ')[1].startswith('data/raw/datasus/cnes/LT/')
    # a second call fetches nothing
    r2 = dl.executar('cnes_lt', 100, buscar=lambda u: (_ for _ in ()).throw(dl.Ausente(u)), raiz=str(tmp_path),
                     limite=2, espera=0)
    assert r2['baixados'] == [] and len(r2['ja_presentes']) == 2


def test_file_lists():
    sih = dl.arquivos('sih')
    assert len(sih) == 27 * (11 * 12 + 6)                # 2015-2025 and January-June 2026 (processing months)
    assert sih[0] == ('ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/RDAC1501.dbc',
                      'data/raw/datasus/sih/RDAC1501.dbc')
    assert len({c for _, c in sih}) == len(sih)
    assert sih[-1][1].endswith('RDTO2606.dbc')
    assert {c[-8:-4] for _, c in sih if '/RDGO26' in c} == {'2601', '2602', '2603', '2604', '2605', '2606'}
    st = dl.arquivos('cnes_st')
    assert len(st) == 27 * 11 * 12
    assert st[0][1] == 'data/raw/datasus/cnes/ST/STAC1501.dbc'
    for g, pref in (('cnes_lt', 'LT'), ('cnes_pf', 'PF')):
        a = dl.arquivos(g)
        assert len(a) == 27 * 11
        assert all(c.endswith('06.dbc') for _, c in a)
        assert all(f'/{pref}/{pref}' in u for u, _ in a)
    ibge = dl.arquivos('ibge')
    assert all(c.startswith('data/raw/municipios/') for _, c in ibge)
    assert len(ibge) == 5
    base = dl.arquivos('cnes_base')
    assert all(c.startswith('data/raw/datasus/cnes_base/') for _, c in base)
    with pytest.raises(KeyError):
        dl.arquivos('nada')


def test_stops_after_two_consecutive_failures(tmp_path):
    chamadas = []

    def buscar(url):
        chamadas.append(url)
        raise ConnectionRefusedError('refused')

    r = dl.executar('cnes_lt', 100, buscar=buscar, raiz=str(tmp_path), limite=6, espera=0, tentativas=2)
    assert len(chamadas) == 4          # 2 files x 2 attempts, then it stops
    assert len(r['pendentes']) == 6 and dl.status_de_saida(r) == 2


def test_normal_run_trusts_recorded_files_without_hashing(tmp_path, monkeypatch):
    lista = dl.arquivos('cnes_lt')[:3]
    # first call downloads the first two files
    conteudo = {lista[0][0]: b'um', lista[1][0]: b'dois', lista[2][0]: b'tres'}
    dl.executar('cnes_lt', 100, buscar=lambda u: conteudo[u], raiz=str(tmp_path), limite=2, espera=0)
    lidos = []
    original = dl.sha256
    monkeypatch.setattr(dl, 'sha256', lambda c: lidos.append(c) or original(c))
    r = dl.executar('cnes_lt', 100, buscar=lambda u: conteudo[u], raiz=str(tmp_path), limite=3, espera=0)
    assert len(r['ja_presentes']) == 2 and len(r['baixados']) == 1
    assert len(lidos) == 1 and lidos[0].endswith(lista[2][1])      # only the new file was hashed


def test_verify_mode_rehashes_and_repairs(tmp_path):
    lista = dl.arquivos('cnes_lt')[:1]
    url, rel = lista[0]
    dl.executar('cnes_lt', 100, buscar=lambda u: b'bom', raiz=str(tmp_path), limite=1, espera=0)
    (tmp_path / rel).write_bytes(b'estragado')
    r = dl.executar('cnes_lt', 100, buscar=lambda u: b'bom', raiz=str(tmp_path), limite=1, espera=0)
    assert r['ja_presentes'] == [rel] and (tmp_path / rel).read_bytes() == b'estragado'
    r = dl.executar('cnes_lt', 100, buscar=lambda u: b'bom', raiz=str(tmp_path), limite=1, espera=0, verificar=True)
    assert r['baixados'] == [rel] and (tmp_path / rel).read_bytes() == b'bom'


def test_no_limit_mode_and_default_budget(tmp_path, monkeypatch):
    """--sem-limite runs without a time budget (executar with segundos None fetches everything); the default budget of
    a call is 90 s."""
    r = dl.executar('cnes_lt', None, buscar=lambda u: b'x', raiz=str(tmp_path), limite=4, espera=0)
    assert len(r['baixados']) == 4 and r['pendentes'] == []
    pedidos = []
    monkeypatch.setattr(dl, 'executar', lambda g, s, verificar=False: pedidos.append((g, s)) or
                        {'baixados': [], 'ja_presentes': [], 'ausentes': [], 'pendentes': []})
    assert dl.main(['cnes_lt', '--sem-limite']) == 0 and dl.main(['cnes_lt']) == 0
    assert dl.main(['cnes_lt', '--segundos', '30']) == 0
    assert pedidos == [('cnes_lt', None), ('cnes_lt', 90), ('cnes_lt', 30)]
    with pytest.raises(SystemExit):
        dl.main(['cnes_lt', '--sem-limite', '--segundos', '30'])


def test_socket_timeout_capped_at_time_left(tmp_path, monkeypatch):
    """The default fetcher's socket timeout is the time left in the budget (at least 1 s), never more than the
    protocol's default; without a deadline it is the default."""
    vistos = []

    def falso(protocolo):
        def f(url, inicio=0, timeout=None):
            vistos.append((protocolo, timeout))
            yield b'ok'
        return f
    monkeypatch.setattr(dl, '_ftp', falso('ftp'))
    monkeypatch.setattr(dl, '_http', falso('http'))
    dl.download('ftp://x/a', str(tmp_path / 'a'), prazo=time.monotonic() + 5)
    dl.download('https://x/b', str(tmp_path / 'b'), prazo=time.monotonic() + 1000)
    dl.download('ftp://x/c', str(tmp_path / 'c'))
    with pytest.raises(dl.Orcamento):                  # past the deadline: 1 s timeout, then the budget stops it
        dl.download('ftp://x/d', str(tmp_path / 'd'), prazo=time.monotonic() - 10)
    (p1, t1), (p2, t2), (p3, t3), (p4, t4) = vistos
    assert p1 == 'ftp' and 1 <= t1 <= 5
    assert p2 == 'http' and t2 == dl.TIMEOUT_HTTP
    assert p3 == 'ftp' and t3 == dl.TIMEOUT_FTP
    assert t4 == 1.0


def test_checksum_file_lf_and_forward_slashes(tmp_path):
    """DATA_SHA256SUMS.txt and DATA_MISSING.txt: LF line ends and forward slashes, whatever the system (a path with
    backslashes, as Windows would give, is written with forward slashes); a CRLF file from an earlier run is read."""
    dl.grava_somas({'data\\raw\\b.dbc': 'h2', 'data/raw/a.dbc': 'h1'}, str(tmp_path))
    bruto = (tmp_path / dl.SOMAS).read_bytes()
    assert bruto == b'h1  data/raw/a.dbc\nh2  data/raw/b.dbc\n'
    (tmp_path / dl.SOMAS).write_bytes(b'h1  data/raw/a.dbc\r\nh2  data/raw/b.dbc\r\n')
    assert dl.somas_registradas(str(tmp_path)) == {'data/raw/a.dbc': 'h1', 'data/raw/b.dbc': 'h2'}
    dl.grava_ausentes({'data\\raw\\c.dbc': '2026-11-30'}, str(tmp_path))
    bruto = (tmp_path / dl.AUSENTES).read_bytes()
    assert b'\r' not in bruto and bruto.endswith(b'2026-11-30  data/raw/c.dbc\n') and bruto.startswith(b'#')
    assert dl.ausentes_registrados(str(tmp_path)) == {'data/raw/c.dbc': '2026-11-30'}


def test_missing_files_recorded_then_cleared(tmp_path, monkeypatch):
    """A file the server reports missing is recorded in DATA_MISSING.txt (path and date); once it is downloaded it
    leaves that file. The DADOS environment variable no longer moves the downloads."""
    monkeypatch.setenv('DADOS', str(tmp_path / 'outro'))
    lista = dl.arquivos('sih')[:2]
    r = dl.executar('sih', 100, buscar=lambda u: (_ for _ in ()).throw(dl.Ausente(u)) if u == lista[1][0] else b'a',
                    raiz=str(tmp_path), limite=2, espera=0)
    assert r['ausentes'] == [lista[1][1]] and (tmp_path / lista[0][1]).exists()
    assert not (tmp_path / 'outro').exists()
    assert set(dl.ausentes_registrados(str(tmp_path))) == {lista[1][1]}
    r = dl.executar('sih', 100, buscar=lambda u: b'b', raiz=str(tmp_path), limite=2, espera=0)
    assert r['baixados'] == [lista[1][1]] and dl.ausentes_registrados(str(tmp_path)) == {}


def test_no_limit_mode_goes_on_after_failures(tmp_path):
    """Without a budget, files that give up do not stop the run: the next files are still fetched."""
    lista = dl.arquivos('cnes_lt')[:6]
    ruins = {u for u, _ in lista[:3]}

    def buscar(url):
        if url in ruins:
            raise TimeoutError(10060, 'connection attempt failed')
        return b'ok'

    r = dl.executar('cnes_lt', None, buscar=buscar, raiz=str(tmp_path), limite=6, espera=0, tentativas=1,
                    pausa_falha=0)
    assert len(r['pendentes']) == 3 and len(r['baixados']) == 3


class _FTPFalso:
    conexoes = 0
    falhar_proxima = False
    arquivos = {'/d/A.dbc': b'aaaa', '/d/B.dbc': b'bb'}

    def __init__(self, timeout=None):
        self.timeout = timeout
        self.sock = type('S', (), {'settimeout': lambda self, t: None})()
        self.vivo = True

    def connect(self, host, port):
        _FTPFalso.conexoes += 1

    def login(self):
        pass

    def voidcmd(self, cmd):
        if not self.vivo:
            raise EOFError('closed')
        return '200 ok'

    def size(self, caminho):
        return len(self.arquivos[caminho])

    def transfercmd(self, cmd, rest=None):
        dados = self.arquivos[cmd.split(' ', 1)[1]][rest or 0:]
        falhar = _FTPFalso.falhar_proxima
        _FTPFalso.falhar_proxima = False

        class Canal:
            enviado = False

            def recv(self, n):
                if falhar:
                    raise TimeoutError('cut')
                if self.enviado:
                    return b''
                self.enviado = True
                return dados

            def close(self):
                pass
        return Canal()

    def voidresp(self):
        return '226'

    def close(self):
        self.vivo = False

    def quit(self):
        self.vivo = False


def test_ftp_connection_reused_and_replaced_after_error(monkeypatch):
    monkeypatch.setattr(dl.ftplib, 'FTP', _FTPFalso)
    monkeypatch.setattr(_FTPFalso, 'conexoes', 0)
    dl.fecha_conexoes()
    assert b''.join(dl._ftp('ftp://h/d/A.dbc')) == b'aaaa'
    assert b''.join(dl._ftp('ftp://h/d/B.dbc')) == b'bb'
    assert _FTPFalso.conexoes == 1                     # one control connection for both files
    _FTPFalso.falhar_proxima = True
    with pytest.raises(TimeoutError):
        b''.join(dl._ftp('ftp://h/d/A.dbc'))
    assert dl._CONEXOES == {}                          # dropped after the error
    assert b''.join(dl._ftp('ftp://h/d/A.dbc', 2)) == b'aa'      # resumed on a new connection
    assert _FTPFalso.conexoes == 2
    gerador = dl._ftp('ftp://h/d/B.dbc')
    next(gerador)
    gerador.close()                                    # a transfer stopped halfway is never reused
    assert dl._CONEXOES == {}
    dl.fecha_conexoes()


def test_no_limit_main_repeats_passes_while_progress(monkeypatch):
    vazio = {'baixados': [], 'ja_presentes': [], 'ausentes': [], 'pendentes': []}
    respostas = [dict(vazio, baixados=['a'], pendentes=['b', 'c']), dict(vazio, baixados=['b'], pendentes=['c']),
                 dict(vazio, pendentes=['c']), dict(vazio, pendentes=['c']), dict(vazio, pendentes=['c']),
                 dict(vazio, pendentes=['c'])]
    chamadas = []
    monkeypatch.setattr(dl, 'executar', lambda g, s, verificar=False: chamadas.append(s) or respostas.pop(0))
    assert dl.main(['cnes_lt', '--sem-limite']) == 2
    assert chamadas == [None] * 5                      # 2 passes with progress, then 3 without: stop
    respostas[:] = [dict(vazio, pendentes=['x'])]
    chamadas.clear()
    assert dl.main(['cnes_lt']) == 2 and chamadas == [90]          # with a budget: one pass only
