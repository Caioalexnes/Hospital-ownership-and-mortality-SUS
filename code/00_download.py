"""Downloads the public files of Article 3 (hospital ownership and in-hospital mortality of SUS patients) and
records their SHA-256 checksums.

Files, by group (addresses checked on 30/11/2026):

  sih        DATASUS FTP, ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/: the reduced AIH files (RD),
             one per state and month of processing, January 2015 to June 2026 (27 x 138 = 3,726 files; the 3,564 of
             2015-2025 were in the directory listing of 30/11/2026). The months of 2026 carry admissions of late
             2025 billed in 2026 (code/01_sih.py; the admission years kept are 2015-2025). Layout:
             Doc/IT_SIHSUS_1603.pdf and Auxiliar/TAB_SIH.zip in the same tree.
  cnes_st    DATASUS FTP, .../CNES/200508_/Dados/ST/: CNES establishments (ST), one per state and month, same
             period (3,564 files, all listed).
  cnes_lt    .../CNES/200508_/Dados/LT/: CNES beds (LT), June of each year 2015-2025 (297 files, all listed).
  cnes_pf    .../CNES/200508_/Dados/PF/: CNES professionals (PF), June of each year 2015-2025 (297 files, all
             listed). Layout of the three CNES groups: CNES/200508_/doc/IT_CNES_1706.pdf and Auxiliar/TAB_CNES.zip.
  cnes_base  DATASUS FTP, ftp.datasus.gov.br/cnes/: the full CNES database dumps of June 2017 (the oldest dump is
             January 2017) and June 2025 (BASE_DE_DADOS_CNES_YYYYMM.ZIP, 340 MB and 640 MB). Their table
             tbEstabelecimento carries the establishment coordinates (NU_LATITUDE, NU_LONGITUDE, DT_ATU_GEO) and
             CO_NATUREZA_JUR; the header was read on 30/11/2026 (June 2017). How many establishments have
             coordinates is not checked yet.
  ibge       Files by municipality (the group holds files that do not all come from IBGE):
               - municipal seats (IBGE, geoftp.ibge.gov.br/organizacao_do_territorio/estrutura_territorial/
                 localidades/Localidades_do_Brasil/2022/Localidades_Brasil_shp.zip, Census 2022 localities; the
                 seats are the rows with SCT_LOCALI "Sede Municipal", "Capital Estadual" or "Capital Federal",
                 5,570 municipalities);
               - population estimates 2015-2021, 2024 and 2025 (IBGE, SIDRA API, table 6579, variable 9324,
                 as JSON). The table has no 2022 and no 2023 (the estimates were replaced by the Census);
               - Census 2022 resident population, total, urban and rural (IBGE, SIDRA API, table 9923,
                 variable 93, as JSON): the urbanization share and the 2022 population;
               - IDHM 2010 (Atlas do Desenvolvimento Humano no Brasil, PNUD/Ipea/FJP), as the series ADH_IDHM
                 of Ipeadata, ipeadata.gov.br/api/odata4 (JSON; 5,564 municipalities in 2010). The Atlas site
                 itself serves its files through a page that needs a key, so the Ipeadata copy of the same
                 series is used;
               - health regions (Ministry of Health, DATASUS territorial base of June 2026,
                 ftp.datasus.gov.br/territorio/tabelas/2026/06-base_territorial_jun26.zip: tb_municip, tb_regsaud).

The DATASUS FTP is unreliable: it often lets a new connection time out (WinError 10060 on Windows) while an open one
keeps working, so one FTP control connection is kept open and reused across the files of a run (checked with NOOP
and replaced when it stops answering; dropped after any error or a transfer stopped halfway). A
refused connection, a timeout or a temporary FTP error is retried with a growing pause (`espera`, doubled each
time, up to 120 s). A file is written to NAME.part and renamed when complete, so a cut call never leaves a
partial file that looks complete; the .part is kept and the next call resumes from its size (FTP REST, HTTP Range).
The socket timeout of a transfer is at most the time left in the call's budget. A file the server does not have
(not yet published) is reported as missing, not as an error, recorded in DATA_MISSING.txt and tried again on the
next call (a later download removes it from that file).

Usage (from the repository root): python code/00_download.py GRUPO [--segundos 90 | --sem-limite] [--verificar]
  --segundos (default 90): the call stops before the budget, keeping the partly downloaded file, and the next call
  resumes it. --sem-limite: no time budget (a run in a terminal of its own, for instance PowerShell on Windows: the
  script needs only the standard library, and every path it writes is relative to the repository root).
  Without a budget a file that gives up does not stop the run (a pause of 60 s, then the next file), and the files
  left are tried again in further passes while passes make progress (at most 20; it stops after 3 passes in a row
  that download nothing).
  Exit status: 0 when every file of the group is present or reported missing; 2 when files are left (time or
  connection), with their number on the last line. cnes_base (340 MB and 640 MB) takes several calls.
Outputs: data/raw/datasus/{sih,cnes/ST,cnes/LT,cnes/PF,cnes_base}/ and data/raw/municipios/ (not in the
repository); DATA_SHA256SUMS.txt (in the repository: `sha256  path`, sorted, path relative to the repository root
with forward slashes, LF line ends on every system); DATA_MISSING.txt (in the repository, same conventions:
`date  path` of each file the server reported missing at the last call that asked for it; code/01_sih.py and
code/02_hospitais.py read it). A file already present with a recorded checksum is trusted and not read again;
--verificar re-hashes it and downloads again a file that no longer matches.
"""
import argparse
import ftplib
import hashlib
import os
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.normpath(os.path.join(AQUI, '..'))
SOMAS = 'DATA_SHA256SUMS.txt'
AUSENTES = 'DATA_MISSING.txt'
UFS = ['AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS', 'MG', 'PA', 'PB', 'PR', 'PE', 'PI',
       'RJ', 'RN', 'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO']
ANOS = range(2015, 2026)
# Months of processing of the RD files: 2015-2025, and January-June 2026 (late-2025 admissions billed in 2026).
MESES_RD = [(a, m) for a in ANOS for m in range(1, 13)] + [(2026, m) for m in range(1, 7)]
SEGUNDOS = 90
PAUSA_FALHA = 60.0                                     # pause after a file gives up, no-limit mode (s)
PASSADAS = 20                                          # no-limit mode: passes over the files left
FTP = 'ftp://ftp.datasus.gov.br/'
SIH = FTP + 'dissemin/publicos/SIHSUS/200801_/Dados/'
CNES = FTP + 'dissemin/publicos/CNES/200508_/Dados/'
GRUPOS = ('sih', 'cnes_st', 'cnes_lt', 'cnes_pf', 'cnes_base', 'ibge')


class Ausente(Exception):
    """The server does not have the file."""


class ParcialInvalido(Exception):
    """The partial file cannot be resumed (longer than the file, or the server ignores ranges): start again."""


class Orcamento(Exception):
    """The time budget ended before the file was complete."""


def arquivos(grupo):
    """(url, path relative to the repository root) of every file of the group, in a fixed order."""
    if grupo == 'sih':
        return [(f'{SIH}RD{uf}{a % 100:02d}{m:02d}.dbc', f'data/raw/datasus/sih/RD{uf}{a % 100:02d}{m:02d}.dbc')
                for uf in UFS for a, m in MESES_RD]
    if grupo == 'cnes_st':
        return [(f'{CNES}ST/ST{uf}{a % 100:02d}{m:02d}.dbc', f'data/raw/datasus/cnes/ST/ST{uf}{a % 100:02d}{m:02d}.dbc')
                for uf in UFS for a in ANOS for m in range(1, 13)]
    if grupo in ('cnes_lt', 'cnes_pf'):
        g = grupo[-2:].upper()
        return [(f'{CNES}{g}/{g}{uf}{a % 100:02d}06.dbc', f'data/raw/datasus/cnes/{g}/{g}{uf}{a % 100:02d}06.dbc')
                for uf in UFS for a in ANOS]
    if grupo == 'cnes_base':
        return [(f'{FTP}cnes/BASE_DE_DADOS_CNES_{ym}.ZIP', f'data/raw/datasus/cnes_base/BASE_DE_DADOS_CNES_{ym}.ZIP')
                for ym in ('201706', '202506')]
    if grupo == 'ibge':
        sidra = 'https://apisidra.ibge.gov.br/values/'
        anos = ','.join(str(a) for a in list(range(2015, 2022)) + [2024, 2025])
        return [
            ('https://geoftp.ibge.gov.br/organizacao_do_territorio/estrutura_territorial/localidades/'
             'Localidades_do_Brasil/2022/Localidades_Brasil_shp.zip',
             'data/raw/municipios/ibge_localidades_2022_shp.zip'),
            (sidra + f't/6579/n6/all/v/9324/p/{anos}',
             'data/raw/municipios/ibge_sidra_6579_populacao_estimada.json'),
            (sidra + 't/9923/n6/all/v/93/p/2022/c1/all',
             'data/raw/municipios/ibge_sidra_9923_censo2022_situacao_domicilio.json'),
            ("https://ipeadata.gov.br/api/odata4/ValoresSerie(SERCODIGO='ADH_IDHM')",
             'data/raw/municipios/ipeadata_adh_idhm.json'),
            (FTP + 'territorio/tabelas/2026/06-base_territorial_jun26.zip',
             'data/raw/municipios/datasus_base_territorial_2026_06.zip'),
        ]
    raise KeyError(grupo)


def sha256(caminho):
    h = hashlib.sha256()
    with open(caminho, 'rb') as f:
        for bloco in iter(lambda: f.read(1 << 20), b''):
            h.update(bloco)
    return h.hexdigest()


# ---------------------------------------------------------------- real fetchers (return an iterator of blocks)
_CONEXOES = {}                                        # (host, port) -> open ftplib.FTP, reused across files


def _conexao(host, port, timeout):
    """An FTP control connection to host:port, logged in and in binary mode, reused across files: the DATASUS server
    often lets a new connection time out (WinError 10060) while an open one keeps working. A cached connection is
    checked with NOOP and replaced when it no longer answers."""
    f = _CONEXOES.get((host, port))
    if f is not None:
        try:
            f.timeout = timeout
            f.sock.settimeout(timeout)
            f.voidcmd('NOOP')
            return f
        except Exception:
            _descarta(host, port)
    f = ftplib.FTP(timeout=timeout)
    f.connect(host, port)
    f.login()
    f.voidcmd('TYPE I')
    _CONEXOES[(host, port)] = f
    return f


def _descarta(host, port):
    f = _CONEXOES.pop((host, port), None)
    if f is not None:
        try:
            f.close()
        except Exception:
            pass


def fecha_conexoes():
    """Closes the cached FTP connections (end of a run)."""
    for host, port in list(_CONEXOES):
        f = _CONEXOES.get((host, port))
        try:
            f.quit()
        except Exception:
            pass
        _descarta(host, port)


def _ftp(url, inicio=0, timeout=60):
    p = urllib.parse.urlparse(url)
    caminho = urllib.parse.unquote(p.path)
    host, port = p.hostname, p.port or 21
    ok = False
    try:
        f = _conexao(host, port, timeout)
        try:
            tamanho = f.size(caminho)
        except ftplib.error_perm as e:
            if str(e).startswith('550'):
                ok = True                             # the connection is fine; the file is not there
                raise Ausente(url)
            tamanho = None
        if tamanho is not None and inicio > tamanho:
            ok = True
            raise ParcialInvalido(url)
        if tamanho is not None and inicio == tamanho:
            ok = True
            return                                    # the partial file is already complete
        c = f.transfercmd('RETR ' + caminho, rest=inicio or None)
        lidos = inicio
        try:
            while True:
                bloco = c.recv(1 << 20)
                if not bloco:
                    break
                lidos += len(bloco)
                yield bloco
        finally:
            c.close()
        f.voidresp()                                  # 226, or error_temp when the server cut the transfer
        if tamanho is not None and lidos != tamanho:
            raise ConnectionError(f'{url}: received {lidos} of {tamanho} bytes')
        ok = True
    finally:
        if not ok:                                    # an error or a transfer stopped halfway: never reuse it
            _descarta(host, port)


def _http(url, inicio=0, timeout=120):
    cab = {'User-Agent': 'Mozilla/5.0'}
    if inicio:
        cab['Range'] = f'bytes={inicio}-'
    req = urllib.request.Request(url, headers=cab)
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise Ausente(url)
        if e.code == 416:
            raise ParcialInvalido(url)
        raise
    with r:
        if inicio and r.status != 206:
            raise ParcialInvalido(url)                # the server ignored the Range header
        esperado = r.headers.get('Content-Length')
        lidos = 0
        while True:
            bloco = r.read(1 << 20)
            if not bloco:
                break
            lidos += len(bloco)
            yield bloco
        if esperado is not None and esperado.isdigit() and lidos != int(esperado):
            raise ConnectionError(f'{url}: received {lidos} of {esperado} bytes')


TIMEOUT_FTP, TIMEOUT_HTTP = 60.0, 120.0


def tempo_restante(prazo):
    """Seconds left before `prazo` (a time.monotonic() instant), at least 1; None without a deadline."""
    return None if prazo is None else max(1.0, prazo - time.monotonic())


def buscar_url(url, inicio=0, timeout=None):
    """Blocks of `url` from byte `inicio` (FTP or HTTP(S)); the socket timeout is `timeout` seconds, capped at the
    protocol's default (60 s FTP, 120 s HTTP)."""
    if url.startswith('ftp://'):
        return _ftp(url, inicio, min(TIMEOUT_FTP, timeout) if timeout else TIMEOUT_FTP)
    return _http(url, inicio, min(TIMEOUT_HTTP, timeout) if timeout else TIMEOUT_HTTP)


TRANSITORIOS = (OSError, EOFError, socket.timeout, ftplib.error_temp, ftplib.error_reply, ftplib.error_proto,
                urllib.error.URLError)


def _blocos(resposta):
    if isinstance(resposta, (bytes, bytearray)):
        yield bytes(resposta)
    else:
        yield from resposta


def download(url, dest, buscar=None, tentativas=5, esperado=None, espera=5.0, prazo=None):
    """SHA-256 of dest, fetching url into it unless it exists and matches `esperado` (or exists and no checksum is
    recorded). `buscar(url)` returns bytes or an iterator of byte blocks; the default speaks FTP and HTTP(S).
    The transfer goes to dest + '.part', which is kept when a call is cut (retries, time budget, crash) and resumed
    from its size: `buscar(url, inicio)` is then called with the offset and returns the bytes from there on (FTP
    REST, HTTP Range). The file is renamed to dest only when complete. Refused connections, timeouts and temporary
    FTP errors are retried, up to `tentativas` attempts, pausing `espera` s, doubled each time (at most 120 s). A
    missing file raises Ausente without retries. `prazo` is a time.monotonic() instant: past it the transfer stops
    (the .part is kept) and Orcamento is raised; with the default fetcher the socket timeout of each attempt is at
    most the time left (tempo_restante), so a stalled transfer cannot outlast the budget."""
    if buscar is None:
        def buscar(u, inicio=0):
            return buscar_url(u, inicio, tempo_restante(prazo))
    if os.path.exists(dest):
        h = sha256(dest)
        if esperado is None or h == esperado:
            return h
    os.makedirs(os.path.dirname(dest) or '.', exist_ok=True)
    tmp = dest + '.part'
    for i in range(tentativas):
        inicio = os.path.getsize(tmp) if os.path.exists(tmp) else 0
        try:
            with open(tmp, 'ab' if inicio else 'wb') as f:
                for bloco in _blocos(buscar(url, inicio) if inicio else buscar(url)):
                    f.write(bloco)
                    if prazo is not None and time.monotonic() > prazo:
                        raise Orcamento(url)
            os.replace(tmp, dest)
            return sha256(dest)
        except ParcialInvalido:
            os.remove(tmp)                            # start again from zero (counts as an attempt)
            if i == tentativas - 1:
                raise
        except TRANSITORIOS as e:
            if i == tentativas - 1:
                raise
            pausa = min(espera * 2 ** i, 120)
            print(f'retrying {os.path.basename(dest)} in {pausa:.0f} s after: {e!r}', file=sys.stderr, flush=True)
            if prazo is not None and time.monotonic() + pausa > prazo:
                raise Orcamento(url)
            time.sleep(pausa)
        except (Orcamento, Ausente):
            raise
        finally:
            if os.path.exists(tmp) and os.path.getsize(tmp) == 0:
                os.remove(tmp)


def _posix(rel):
    """A path relative to the repository root with forward slashes, whatever the system."""
    return rel.replace('\\', '/')


def _le_registro(caminho):
    """{path: value} of a `value  path` file (DATA_SHA256SUMS.txt, DATA_MISSING.txt); lines starting with # skipped."""
    out = {}
    if os.path.exists(caminho):
        with open(caminho, encoding='utf-8') as f:
            for linha in f:
                if linha.strip() and not linha.startswith('#'):
                    valor, rel = linha.rstrip('\r\n').split('  ', 1)
                    out[_posix(rel)] = valor
    return out


def _grava_registro(caminho, registro, cabecalho=None):
    """Writes {path: value} as `value  path` lines sorted by path, with LF line ends and forward slashes on every
    system (newline='\\n'), through a temporary file."""
    linhas = sorted((_posix(rel), valor) for rel, valor in registro.items())
    with open(caminho + '.tmp', 'w', encoding='utf-8', newline='\n') as f:
        if cabecalho:
            f.write(f'# {cabecalho}\n')
        for rel, valor in linhas:
            f.write(f'{valor}  {rel}\n')
    os.replace(caminho + '.tmp', caminho)


def somas_registradas(raiz=RAIZ):
    return _le_registro(os.path.join(raiz, SOMAS))


def grava_somas(somas, raiz=RAIZ):
    _grava_registro(os.path.join(raiz, SOMAS), somas)


def ausentes_registrados(raiz=RAIZ):
    """{path: date} of the files the server reported missing (DATA_MISSING.txt)."""
    return _le_registro(os.path.join(raiz, AUSENTES))


def grava_ausentes(ausentes, raiz=RAIZ):
    _grava_registro(os.path.join(raiz, AUSENTES), ausentes,
                    'files the server reported missing (not published) at the last call that asked for them: '
                    'date  path (code/00_download.py)')


def executar(grupo, segundos, buscar=None, raiz=RAIZ, limite=None, espera=5.0, tentativas=5, verificar=False,
             pausa_falha=PAUSA_FALHA):
    """Downloads the files of the group not yet present, until `segundos` have passed (None: no time limit). Returns
    a dict of lists of relative paths: baixados, ja_presentes, ausentes, pendentes (not done: time or connection). A
    file that exists and has a recorded checksum is trusted without being read again (it only reaches its final name
    when complete); `verificar=True` re-hashes every existing file and downloads again the ones that differ. Files
    reported missing are recorded in DATA_MISSING.txt, and removed from it once present. With a time budget the call
    stops after two consecutive files give up (the next call resumes); without one (segundos None) it pauses
    `pausa_falha` s after a file gives up and goes on with the next file."""
    prazo = None if segundos is None else time.monotonic() + segundos
    lista = arquivos(grupo)[:limite]
    somas = somas_registradas(raiz)
    ausentes = ausentes_registrados(raiz)
    r = {'baixados': [], 'ja_presentes': [], 'ausentes': [], 'pendentes': []}
    parar = False
    falhas = 0                                       # consecutive files that gave up

    def presente(rel):
        if rel in ausentes:
            del ausentes[rel]
            grava_ausentes(ausentes, raiz)
    for url, rel in lista:
        if parar or (prazo is not None and time.monotonic() >= prazo):
            parar = True
            r['pendentes'].append(rel)
            continue
        dest = os.path.join(raiz, rel)
        existia = os.path.exists(dest)
        if existia and rel in somas and (not verificar or sha256(dest) == somas[rel]):
            r['ja_presentes'].append(rel)
            presente(rel)
            continue
        try:
            h = download(url, dest, buscar, tentativas=tentativas, esperado=somas.get(rel), espera=espera,
                         prazo=prazo)
        except Ausente:
            r['ausentes'].append(rel)
            print(f'missing  {rel}', flush=True)
            ausentes[rel] = time.strftime('%Y-%m-%d')
            grava_ausentes(ausentes, raiz)
            continue
        except Orcamento:
            parar = True
            r['pendentes'].append(rel)
            continue
        except TRANSITORIOS as e:
            print(f'failed   {rel}: {e!r}', file=sys.stderr, flush=True)
            r['pendentes'].append(rel)
            falhas += 1
            if prazo is not None:
                parar = falhas >= 2                  # the server keeps refusing: stop and let the next call resume
            elif pausa_falha:
                time.sleep(pausa_falha)              # no budget: give the server a rest, then go on
            continue
        falhas = 0
        if rel in somas and somas[rel] != h:
            print(f'warning: {rel} changed on its server; checksum updated', file=sys.stderr, flush=True)
        if existia and rel not in somas:           # present but unrecorded: now hashed and recorded
            r['ja_presentes'].append(rel)
        else:
            r['baixados'].append(rel)
            print(f'{h[:12]}  {rel}', flush=True)
        if somas.get(rel) != h:
            somas[rel] = h
            grava_somas(somas, raiz)                 # after each new file, so an interruption keeps the rest
        presente(rel)
    return r


def status_de_saida(r):
    return 2 if r['pendentes'] else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('grupo', choices=GRUPOS)
    limite = ap.add_mutually_exclusive_group()
    limite.add_argument('--segundos', type=float, default=SEGUNDOS, help='time budget of the call (default 90 s)')
    limite.add_argument('--sem-limite', action='store_true', help='no time budget (a run in a terminal of its own)')
    ap.add_argument('--verificar', action='store_true',
                    help='re-hash every file already present (slow) and download again the ones that differ')
    a = ap.parse_args(argv)
    try:
        passada, sem_avanco = 0, 0
        while True:
            passada += 1
            r = executar(a.grupo, None if a.sem_limite else a.segundos, verificar=a.verificar)
            total = sum(len(v) for v in r.values())
            print(f"{a.grupo}: {len(r['baixados'])} downloaded, {len(r['ja_presentes'])} already present, "
                  f"{len(r['ausentes'])} missing on the server, {len(r['pendentes'])} left of {total}", flush=True)
            # without a budget, go over the files left again while passes make progress (at most PASSADAS passes,
            # stopping after 3 passes in a row that download nothing)
            sem_avanco = 0 if r['baixados'] else sem_avanco + 1
            if not (a.sem_limite and r['pendentes'] and passada < PASSADAS and sem_avanco < 3):
                break
            print(f"{a.grupo}: pass {passada + 1} over the {len(r['pendentes'])} files left", flush=True)
    finally:
        fecha_conexoes()
    return status_de_saida(r)


if __name__ == '__main__':
    sys.exit(main())
