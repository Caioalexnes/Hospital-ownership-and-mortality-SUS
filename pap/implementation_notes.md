# Implementation notes

Choices that the pre-analysis plan does not fix, and any deviation from it, in the order they were made. Each
entry is dated and written before the code it describes is run on real data.

## 30/11/2026: downloads (`code/00_download.py`)

**Groups and addresses** (all checked on 30/11/2026; the data themselves are not downloaded yet, that run happens on
the user's computer, which reaches the DATASUS FTP; the cloud does not).

| Group | Source and address | Check |
|---|---|---|
| `sih` | DATASUS FTP, `ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Dados/RD{UF}{AA}{MM}.dbc`, 27 UFs, 01/2015 to 12/2025 | directory listing: all 3,564 files exist (6,074 RD files in the directory in total); sizes not summed |
| `cnes_st` | `.../CNES/200508_/Dados/ST/ST{UF}{AA}{MM}.dbc`, same period | listing: all 3,564 exist |
| `cnes_lt` | `.../CNES/200508_/Dados/LT/LT{UF}{AA}06.dbc`, June 2015-2025 | listing: all 297 exist |
| `cnes_pf` | `.../CNES/200508_/Dados/PF/PF{UF}{AA}06.dbc`, June 2015-2025 | listing: all 297 exist |
| `cnes_base` | `ftp://ftp.datasus.gov.br/cnes/BASE_DE_DADOS_CNES_201706.ZIP` (340 MB) and `..._202506.ZIP` (640 MB) | sizes by `SIZE`; the zip directory and the header of `tbEstabelecimento201706.csv` were read: it has `NU_LATITUDE`, `NU_LONGITUDE`, `DT_ATU_GEO`, `CO_NATUREZA_JUR`, `CO_ESTADO_GESTOR`, `CO_MUNICIPIO_GESTOR`. The oldest dump on the FTP is 01/2017 (monthly to 10/2026). **Not yet checked:** the share of establishments with coordinates (first step of the next task that uses them); the dump of 06/2017 is the oldest dump close to the start of the period, and 06/2025 the newest within it |
| `ibge`, seats | IBGE, `https://geoftp.ibge.gov.br/organizacao_do_territorio/estrutura_territorial/localidades/Localidades_do_Brasil/2022/Localidades_Brasil_shp.zip` (4.5 MB) | HTTP 200, downloaded: 96,163 localities, fields `CD_MUN`, `NM_LOCALID`, `SCT_LOCALI`, `LAT_LOCALI`, `LONG_LOCAL`; `SCT_LOCALI` = Sede Municipal (5,569) + Capital Estadual (26) + Capital Federal (1) covers the 5,570 municipalities. The 2010 file (`cadastro_de_localidades_selecionadas_2010`) is the older alternative |
| `ibge`, population | IBGE SIDRA API, `https://apisidra.ibge.gov.br/values/t/6579/n6/all/v/9324/p/2015,...,2021,2024,2025` (JSON, 13.6 MB) | HTTP 200, 50,139 values. **Table 6579 has no 2022 and no 2023**: those years need another rule (the Census 2022 count below for 2022; 2023 is a decision to take before the model is built) |
| `ibge`, urbanization | IBGE SIDRA API, `.../values/t/9923/n6/all/v/93/p/2022/c1/all` (Census 2022: resident population, total/urban/rural, JSON, 5 MB) | HTTP 200, 16,710 values (5,570 x 3) |
| `ibge`, IDHM 2010 | Atlas do Desenvolvimento Humano no Brasil (PNUD/Ipea/FJP), series `ADH_IDHM` served by Ipeadata, `https://ipeadata.gov.br/api/odata4/ValoresSerie(SERCODIGO='ADH_IDHM')` (JSON, 2.4 MB) | HTTP 200; 5,564 municipalities for each of 1991, 2000 and 2010 (IBGE 7-digit code in `TERCODIGO`). The Atlas site (`atlasbrasil.org.br`) answers 200 but lists its downloads through a page that needs an access key; I did not use that key, so the Ipeadata copy of the same series is the source |
| `ibge`, health regions | DATASUS territorial base, `ftp://ftp.datasus.gov.br/territorio/tabelas/2026/06-base_territorial_jun26.zip` (1.7 MB) | zip directory read: `tb_municip`, `tb_regsaud`, `tb_regmetr`, `tb_uf`, `tb_terrcid` and others, each with layout; the folder has monthly bases from 2023 to 06/2026. Which health region applies to each year is not settled (a single base of 06/2026 is downloaded) |

**Retry policy.** The FTP accepted listings and then refused connections on 30/11/2026 (it refused many connections during the checks, and
answered again a few seconds later). `download` retries `ConnectionRefusedError`, other `OSError`s, socket timeouts, `ftplib.error_temp`, `error_reply` and `error_proto` up to 5
attempts, pausing 5, 10, 20, 40 s (doubled, at most 120 s). Existing files whose checksum is recorded are trusted and not read again on a normal call (`--verificar` re-hashes them and downloads again any that differ), so later calls spend the whole budget on new files. A file is fetched into `NAME.part`, which is kept when a call is cut and resumed from its size on the next call (FTP `REST`, HTTP `Range`; a `.part` longer than the file, or a server that ignores `Range`, restarts from zero), and renamed when
complete; the FTP transfer is accepted only if the server's final reply is 226 and the byte count equals `SIZE`, and
an HTTP one only if it equals `Content-Length`. A missing file (FTP 550, HTTP 404) is not retried: it is reported as
missing, not as an error, and is asked for again on the next call. After two files in a row give up, the run stops
and exits with status 2 (files left), so the next call resumes. The CLI is `python code/00_download.py GRUPO
--segundos 150` (**superseded**: default 90 s, `--sem-limite` for a run without budget, socket timeouts capped at the time left; entry "final review fixes" below); a file that does not finish within the budget keeps its `.part`, so `cnes_base` (340 and 640 MB) finishes over several calls. Checksums go to
`DATA_SHA256SUMS.txt` (`sha256  path`, path relative to the repository root, sorted), one line per file, after each file.
The real FTP fetcher was run on the user's computer, in `/tmp` only, on three small CNES files: it fetched
`LTAC1506.dbc` (3,194 bytes, the size the server reports), `LTAC1507.dbc`, and reported `LTAC9999.dbc` as missing.

**Layouts (dictionaries).** The documents are on the FTP: SIH `ftp://ftp.datasus.gov.br/dissemin/publicos/SIHSUS/200801_/Doc/IT_SIHSUS_1603.pdf`
(technical note of 03/2016) and `.../SIHSUS/200801_/Auxiliar/TAB_SIH.zip` (auxiliary tables); CNES
`.../CNES/200508_/doc/IT_CNES_1706.pdf` and `.../CNES/200508_/Auxiliar/TAB_CNES.zip`. None was downloaded. There is no dictionary per period, so the
field list was read from the header of the `.dbc` itself (a `.dbc` is a DBF whose header is not compressed; only the first KB of each file were read, in `/tmp` of the user's computer, nothing saved). **This is a sample, not a check of the data:** one UF
and one month per year. Every file's header is read and compared with these lists when the files are reduced (a later task reads every file); nothing here is a claim about the other UFs or months.

- `RD`, UF SP, June of 2015, 2018, 2020, 2023 and 2025 (five files). Name, type and length of the fields are identical in 2015, 2018, 2020 and 2023 (113 fields); the 2025 file has one more, `FONTE_ORC`. The month when `FONTE_ORC` appeared (between 06/2023 and 06/2025) was not found. The 113 fields of 2015-2023, in file order: `UF_ZI ANO_CMPT MES_CMPT ESPEC CGC_HOSP N_AIH IDENT CEP MUNIC_RES NASC SEXO UTI_MES_IN UTI_MES_AN UTI_MES_AL UTI_MES_TO MARCA_UTI UTI_INT_IN UTI_INT_AN UTI_INT_AL UTI_INT_TO DIAR_ACOM QT_DIARIAS PROC_SOLIC PROC_REA VAL_SH VAL_SP VAL_SADT VAL_RN VAL_ACOMP VAL_ORTP VAL_SANGUE VAL_SADTSR VAL_TRANSP VAL_OBSANG VAL_PED1AC VAL_TOT VAL_UTI US_TOT DT_INTER DT_SAIDA DIAG_PRINC DIAG_SECUN COBRANCA NATUREZA NAT_JUR GESTAO RUBRICA IND_VDRL MUNIC_MOV COD_IDADE IDADE DIAS_PERM MORTE NACIONAL NUM_PROC CAR_INT TOT_PT_SP CPF_AUT HOMONIMO NUM_FILHOS INSTRU CID_NOTIF CONTRACEP1 CONTRACEP2 GESTRISCO INSC_PN SEQ_AIH5 CBOR CNAER VINCPREV GESTOR_COD GESTOR_TP GESTOR_CPF GESTOR_DT CNES CNPJ_MANT INFEHOSP CID_ASSO CID_MORTE COMPLEX FINANC FAEC_TP REGCT RACA_COR ETNIA SEQUENCIA REMESSA AUD_JUST SIS_JUST VAL_SH_FED VAL_SP_FED VAL_SH_GES VAL_SP_GES VAL_UCI MARCA_UCI DIAGSEC1 DIAGSEC2 DIAGSEC3 DIAGSEC4 DIAGSEC5 DIAGSEC6 DIAGSEC7 DIAGSEC8 DIAGSEC9 TPDISEC1 TPDISEC2 TPDISEC3 TPDISEC4 TPDISEC5 TPDISEC6 TPDISEC7 TPDISEC8 TPDISEC9`. The 2025 file: the same, plus `FONTE_ORC` at the end.
- `LT`, UF AC, June 2015 and June 2025: the same 28 fields in both: `CNES CODUFMUN REGSAUDE MICR_REG DISTRSAN DISTRADM TPGESTAO PF_PJ CPF_CNPJ NIV_DEP CNPJ_MAN ESFERA_A ATIVIDAD RETENCAO NATUREZA CLIENTEL TP_UNID TURNO_AT NIV_HIER TERCEIRO TP_LEITO CODLEITO QT_EXIST QT_CONTR QT_SUS QT_NSUS COMPETEN NAT_JUR`.
- `PF`, UF AC, June 2015 and June 2025: the same 40 fields in both: `CNES CODUFMUN REGSAUDE MICR_REG DISTRSAN DISTRADM TPGESTAO PF_PJ CPF_CNPJ NIV_DEP CNPJ_MAN ESFERA_A ATIVIDAD RETENCAO NATUREZA CLIENTEL TP_UNID TURNO_AT NIV_HIER TERCEIRO CPF_PROF CPFUNICO CBO CBOUNICO NOMEPROF CNS_PROF CONSELHO REGISTRO VINCULAC VINCUL_C VINCUL_A VINCUL_N PROF_SUS PROFNSUS HORAOUTR HORAHOSP HORA_AMB COMPETEN UFMUNRES NAT_JUR`. `CPF_PROF` and `CNS_PROF` are personal identifiers: the next steps must drop them before anything is saved outside the raw folder.
- `ST`, UF AC, June 2015: 201 fields: `CNES CODUFMUN COD_CEP CPF_CNPJ PF_PJ NIV_DEP CNPJ_MAN COD_IR REGSAUDE MICR_REG DISTRSAN DISTRADM VINC_SUS TPGESTAO ESFERA_A RETENCAO ATIVIDAD NATUREZA CLIENTEL TP_UNID TURNO_AT NIV_HIER TP_PREST CO_BANCO CO_AGENC C_CORREN CONTRATM DT_PUBLM CONTRATE DT_PUBLE ALVARA DT_EXPED ORGEXPED AV_ACRED CLASAVAL DT_ACRED AV_PNASS DT_PNASS GESPRG1E GESPRG1M GESPRG2E GESPRG2M GESPRG4E GESPRG4M NIVATE_A GESPRG3E GESPRG3M GESPRG5E GESPRG5M GESPRG6E GESPRG6M NIVATE_H QTLEITP1 QTLEITP2 QTLEITP3 LEITHOSP QTINST01 QTINST02 QTINST03 QTINST04 QTINST05 QTINST06 QTINST07 QTINST08 QTINST09 QTINST10 QTINST11 QTINST12 QTINST13 QTINST14 URGEMERG QTINST15 QTINST16 QTINST17 QTINST18 QTINST19 QTINST20 QTINST21 QTINST22 QTINST23 QTINST24 QTINST25 QTINST26 QTINST27 QTINST28 QTINST29 QTINST30 ATENDAMB QTINST31 QTINST32 QTINST33 CENTRCIR QTINST34 QTINST35 QTINST36 QTINST37 CENTROBS QTLEIT05 QTLEIT06 QTLEIT07 QTLEIT08 QTLEIT09 QTLEIT19 QTLEIT20 QTLEIT21 QTLEIT22 QTLEIT23 QTLEIT32 QTLEIT34 QTLEIT38 QTLEIT39 QTLEIT40 CENTRNEO ATENDHOS SERAP01P SERAP01T SERAP02P SERAP02T SERAP03P SERAP03T SERAP04P SERAP04T SERAP05P SERAP05T SERAP06P SERAP06T SERAP07P SERAP07T SERAP08P SERAP08T SERAP09P SERAP09T SERAP10P SERAP10T SERAP11P SERAP11T SERAPOIO RES_BIOL RES_QUIM RES_RADI RES_COMU COLETRES COMISS01 COMISS02 COMISS03 COMISS04 COMISS05 COMISS06 COMISS07 COMISS08 COMISS09 COMISS10 COMISS11 COMISS12 COMISSAO AP01CV01 AP01CV02 AP01CV05 AP01CV06 AP01CV03 AP01CV04 AP02CV01 AP02CV02 AP02CV05 AP02CV06 AP02CV03 AP02CV04 AP03CV01 AP03CV02 AP03CV05 AP03CV06 AP03CV03 AP03CV04 AP04CV01 AP04CV02 AP04CV05 AP04CV06 AP04CV03 AP04CV04 AP05CV01 AP05CV02 AP05CV05 AP05CV06 AP05CV03 AP05CV04 AP06CV01 AP06CV02 AP06CV05 AP06CV06 AP06CV03 AP06CV04 AP07CV01 AP07CV02 AP07CV05 AP07CV06 AP07CV03 AP07CV04 ATEND_PR DT_ATUAL COMPETEN NAT_JUR`.
- `ST`, UF AC, June 2025: **not verified.** Reading the header by the header length gave 208 fields, the 201 above plus `AP01CV07` ... `AP07CV07` (seven fields), with the same last four (`ATEND_PR DT_ATUAL COMPETEN NAT_JUR`); a first read that stopped at the first terminator byte had run into non-text bytes, so this header must be read again, completely, before the number 208 is relied on. The year when the layout changed (between 2015 and 2025) was not found.

**Rulings of the controller (30/11/2026).** IDHM 2010 comes from the Ipeadata copy of the Atlas series `ADH_IDHM` (accepted). Population of 2023 is the linear interpolation between the Census 2022 count and the 2024 estimate. The health regions of the 2026 base are used for all years.

## 30/11/2026: SIH reduction (`code/01_sih.py`, `code/dbc.py`)

Written before the code is run on real data; the reduction of the real files happens after the author approves the code. Tests use synthetic frames and synthetic DBF files; the comparison with pyreaddbc reads an official DATASUS `.dbc` from `data/raw/datasus/` when one is present and is skipped otherwise.

**Reading the files without pyreaddbc.** The machine that will run the reduction has Python 3.10, pandas 2.3.3, numpy 2.2.6 and gcc, and no pyreaddbc or pyarrow. `code/dbc.py` compiles zlib's `contrib/blast` (vendored, zlib license, `code/vendor/blast/`) into `build/blast` (not tracked), writes header + decompressed body of each `.dbc` as a DBF (header length = little-endian uint16 at bytes 8-9, then 4 bytes of CRC, then the PKWare-imploded records) and reads the DBF with numpy (`S<len>` fields, latin-1, stripped, deleted records `*` skipped). Written from the format description, not from pyreaddbc (AGPL). Run time needs only the standard library, numpy and pandas (plus gcc once); `requirements.txt` keeps pyreaddbc only as a development dependency of one comparison test and no longer lists pyarrow. Tests: `test_dbc_para_dbf_handbuilt_body` runs everywhere gcc exists (header + CRC + the 8-byte implode stream of blast.c, `00 04 82 24 25 8f 80 7f` = `AIAIAIAIAIAIA`); `test_official_dbc_header_consistent_with_body` checks, on an official file when present, that the decompressed body fits the header's record count and length, without pyreaddbc; `tests/test_dbc.py` also compares our DBF with pyreaddbc's (byte for byte) and our values with dbfread's, on the first `*.dbc` found under `data/raw/datasus/` (not committed), and is skipped with a stated reason when there is none. During development it was run on `tests/data/sids.dbc` of the pyreaddbc repository (AlertaDengue/pyreaddbc, AGPL-3.0; 5,355 bytes, 100 records; byte-identical DBF and equal values), a file that is **not** committed here because this repository is MIT and carries no AGPL material. The comparison is re-run on an official DATASUS file before the real reduction. The derived files are `.csv.gz` (all columns text, read with `le_derivado`), not parquet; `diag_sec` is one string, codes joined by `;`.

**Sources of the codes.** The official layout note `IT_SIHSUS_1603.pdf` (Task 2) could not be fetched from the cloud session (the FTP host does not resolve there). The codes below come from two other official or official-based documents, both read on 30/11/2026: (M) Ministerio da Saude, *Manual Tecnico do Sistema de Informacao Hospitalar*, Serie A, Brasilia, 2007 (OS 2007/0066; copy read: `rfsaldanha.github.io/sis/assets/sih/07_0066_M.pdf`), which documents the input file SISAIH01, and (I) Cerqueira, Alves, Coelho, Reis and Lima, *Uma analise da base de dados do Sistema de Informacao Hospitalar entre 2001 e 2018*, Ipea, 2019 (ISBN 978-85-7811-357-5; `repositorio.ipea.gov.br/bitstream/11058/9409/1/...pdf`), whose appendix A copies the DATASUS data dictionary of the RD files year by year ("Fonte: DATASUS") and appendix C its code tables. Page numbers are the printed ones. **Every code below must be compared with `IT_SIHSUS_1603.pdf` on the user's computer before the first real run.**

**Field mapping.** The RD layout is the same in the five sampled files of 2015-2025 (113 fields, plus `FONTE_ORC` in 2025; Task 2 entry above), so there is one mapping for the whole period; a file missing a required field stops the run with the file name.

| Ours | RD field | Note |
|---|---|---|
| `id_aih` | `N_AIH` | 13 digits: UF (2), year of issue (2), type (1; 1 general, 2 CNRAC, 5 elective medium complexity), sequence (7), check digit (1); CNRAC series start with 99 (I, pp. 21-22) |
| `competencia` | file name `RD{UF}{AA}{MM}` | AAAAMM of processing |
| `cnes` | `CNES` | |
| `munic_res`, `munic_mov` | `MUNIC_RES`, `MUNIC_MOV` | residence, hospital |
| `idade` | `IDADE`, `COD_IDADE` | years, see table |
| `sexo` | `SEXO` | raw code |
| `diag_princ` | `DIAG_PRINC` | |
| `diag_sec` | `DIAGSEC1`..`DIAGSEC9`, then `DIAG_SECUN`, de-duplicated in that order | **Superseded** by the entry "final review fixes" below: `diag_sec` holds only the valid ICD-10 codes of `DIAGSEC1-9`, and `DIAG_SECUN` has its own column `diag_secun`. `DIAG_SECUN` is the field up to 2014; `DIAGSEC1-9` and `TPDISEC1-9` were added in 2014 but "not used" that year and used from 2015, when `DIAG_SECUN` was zeroed (I, quadro A.14, p. 112; text on 2014-2015, pp. 30-31; missing share, p. 32). The 2015-2025 files carry both; the union covers a file that fills either. `TPDISEC` (type of secondary diagnosis, present on admission or acquired) is not kept: its codes are not confirmed and the brief does not list it. **Superseded** by the entry "pre-admission comorbidities" below: kept as `diag_sec_tipo` |
| `car_int`, `dt_inter` | `CAR_INT`, `DT_INTER` | raw; `DT_INTER` is `aaaammdd` |
| outcomes (sealed) | `MORTE` (0 no, 1 yes: I, quadro A.15, p. 115), `COBRANCA` (reason for billing, I quadro C.3, p. 136), `DIAS_PERM`, `DT_SAIDA`, `UTI_MES_TO` as `uti_dias` (total ICU days in the stay: I quadro A.15, p. 113), `VAL_TOT` | kept as the text read from the file |

**Code tables** (named constants in `code/01_sih.py`).

| Table | Values | Source | Status |
|---|---|---|---|
| `CONDICOES` | `iam` I21-I22; `avc` I60-I64; `ic` I50; `pneumonia` J12-J18 (three-character block of the principal diagnosis) | design, section Population (as Machado et al. 2016) | design decision |
| `IDENT_NORMAL` | `1` normal AIH. `3` continuation (AIH with more than 14 SP records), `4` civil registry, `5` long stay (psychiatry, prolonged care, home care): all dropped | M, item 7.4.4, field 010 (p. 28) and item 3.3.3 (p. 17); I, quadro A.15 (p. 113) | confirmed in both |
| `UNIDADE_IDADE` | `COD_IDADE` 0 ignored, 2 days, 3 months, 4 years, 5 "more than 100 years" | I, quadros A.12-A.15, field `COD_IDADE` (A.15: p. 115) | confirmed as listed. **Unconfirmed:** for code 5, whether `IDADE` holds age minus 100 (the code uses 100 + `IDADE`); code 1 (hours) is not in the table (age left missing) |
| `CAR_INT_ELETIVO` | `('01',)`: elective; urgent = any other code (ruling of 30/11/2026) | RD dictionary 2015-2018 (I, quadro A.15, p. 114: 1 elective, 2 urgent, 3-6 accidents and injuries); SISAIH01 table (M, item 7.4.1, pp. 26-27; I, quadro C.10, p. 147: 01 elective, 11 elective day-hospital, 03/05/20/21 urgent, 04/41 national compensation chamber, 06-09 and 26-29 external causes) | **Not yet checked against the official IT SIH/SUS document**; it is checked before the volume file is used. Under the rule, codes 11, 04, 41 and blank or ignored codes count as urgent. The run prints the `CAR_INT` codes found in the four-condition admissions; `base` keeps the raw `car_int`, so the rule can be changed and `python code/01_sih.py --so-volume` rebuilds the volume file without reading the DBC files again |

**Deduplication.** Only `IDENT` 1 rows are read (a long stay or continuation has the same `N_AIH` as the AIH that opened it, I pp. 19-20, so keeping `IDENT` 1 leaves one row per admission). An AIH presented in more than one processing competence (for example rejected and sent again) is kept once, from the latest competence (`deduplica`, stable on ties); inside a year over all UFs and months, then across years (`dedup_entre_anos`: the AIH is removed from the earlier year's `base` and `desfechos`; **superseded**: the years are assembled from per-file parts, latest first, and the ids of the later years are removed as int64, entry "final review fixes" below). So `id_aih` is unique over all `base_<ano>` files and equal, one to one, to the ids of `desfechos_<ano>`. The assumption behind using `N_AIH` alone is that it is unique per admission by construction (the sequence of 7 digits is issued per state and year, I p. 22); it is a documented property, not tested on the data: the run prints the duplicates removed within and across years, and a large number would mean the assumption fails. A year is attributed by the processing competence (the file), not by admission: an AIH processed in 2015 may have been admitted in 2014 and one admitted in December 2025 may be processed in 2026, which is not downloaded (**superseded**: January-June 2026 is downloaded and reduced, entry "final review fixes" below). The volume file counts by year of admission (`DT_INTER`), so the first and last months carry that edge.

**Volume files.** `volume_hospital.csv.gz`: `cnes, ano, condicao, n`, from the final `base` files (after the cross-year deduplication): `IDENT` 1, age 18 or more, `CAR_INT` not in `CAR_INT_ELETIVO`, `ano` = year of `DT_INTER`. `volume_hospital_mes.csv.gz`: `cnes, mes, n` (month of `DT_INTER`), all `IDENT` 1 admissions of all diagnoses, de-duplicated by `N_AIH` **within each processing year only** (the monthly count is built while reading, when the other years are not at hand); admissions repeated across years are therefore counted twice here and once in the other files. Counts only; no outcome.

**Sealing.** `base_<ano>` never contains `morte, cobranca, dias_perm, dt_saida, uti_dias, val_tot`; `desfechos_<ano>` has exactly `id_aih` plus those six columns, same rows as `base_<ano>`. No function in `code/01_sih.py` counts, summarizes or prints an outcome column; the report printed by the run has admissions per year and condition, duplicates removed, and the `CAR_INT` codes, nothing else (**superseded**: it also prints the `IDENT`, `COD_IDADE`, `SEXO` and `TPDISEC` codes, the fill rate and the most frequent secondary codes; entry "final review fixes" below). `tests/test_sih.py` checks the column split, the one-to-one ids, and that no `print`, `value_counts`, `describe`, `sum` or `mean` line names an outcome. The outcome files are not opened before the analysis plan is deposited.

## 30/11/2026: hospital classification (`code/02_hospitais.py`)

Written before the code is run on real data; tests use synthetic frames only (including a synthetic DBF without `NAT_JUR`).

**Output.** `data/derived/hospitais_mes.csv.gz` (gzip CSV, as the SIH files, not parquet): `cnes, competencia, tipo, nat_jur, uf, munic, lat, lon, tp_unid, fonte_coord`; all text except `lat`, `lon`. One row per hospital and month, from the ST files (`uf` and `competencia` from the file name `ST{UF}{AA}{MM}`, `munic` = `CODUFMUN`). `nat_jur` is the code used for the type (see below). `fonte_coord` is `cnes_2025`, `cnes_2017` or empty; the municipality-seat fallback is a later task.

**Hospital filter.** `TP_UNID` in {05 hospital geral, 07 hospital especializado, 15 unidade mista}, or the CNES is in `data/derived/sih/volume_hospital_mes.csv.gz` (when it exists). Sources of the codes: the CNES "Tipo de Estabelecimento" table as published in the RNDS value set `BRTipoEstabelecimentoSaude` (`kyriosdata.github.io/rnds-ig/ValueSet-BRTipoEstabelecimentoSaude-1.0.html`: 5 HOSPITAL GERAL, 7 HOSPITAL ESPECIALIZADO, 15 UNIDADE MISTA, 62 HOSPITAL/DIA - ISOLADO), and Portaria SAS/MS 299/2009 (SES-SP copy, `cvs.saude.sp.gov.br/zip/u_pt-sas-299_110909.pdf`) for 07. Not verified against `TAB_CNES.zip` itself, which was not downloaded: do it on the user's computer. 62 (day hospital) is left out of the `TP_UNID` rule (no inpatient beds); it enters only through the SIH list. The run prints how many SIH hospitals have no hospital `TP_UNID` in any ST month and how many of those are absent from ST (the number is not known before the real run).

**Legal-nature codes.** Authority: CONCLA/IBGE, Tabela de Natureza Juridica 2018 (Resolucao CONCLA n. 1 of 19/11/2018; `concla.ibge.gov.br`, explanatory notes `CONCLA-TNJ2018-NotasExplicativas.pdf`). The table writes codes as `NNN-D`; CNES stores four digits without the hyphen (`102-3` is `1023`). Rule by first digit: 1xxx (administracao publica) is `publico`; 2xxx (entidades empresariais) is `lucrativo`, except `2011` (empresa publica, 201-1) and `2038` (sociedade de economia mista, 203-8), which are `publico`; 3xxx (entidades sem fins lucrativos: fundacao privada 3069, associacao privada 3999, organizacao social 3301, organizacao religiosa 3220 and others) is `filantropico`. Groups 4 (pessoas fisicas: 401-4 to 412-0) and 5 (organizacoes internacionais: 501-0, 502-9, 503-7), blank, `0000` and any invalid value are `indefinido`: they are counted and printed, not forced into a type. Group 3 also holds codes that are not hospital owners (cartorio, condominio, partido): they would be `filantropico` if a hospital carried them. Cooperatives (2143, 214-3) are `lucrativo`. `oss` overrides all of these for the months of an OSS contract. The tests fix 1023, 2011, 2038 as `publico`, 2062 `lucrativo`, 3069 `filantropico`.

**Old field `NATUREZA`.** Used only for a month in which `NAT_JUR` is blank, absent from the file or not a code of groups 1-5. Map (`NATUREZA_PARA_NATJUR`): 1-6 (administracao direta da saude, direta de outros orgaos, autarquia, fundacao publica, empresa publica, organizacao social publica) to the placeholder `1000` (public); 7 empresa to `2062`; 8 fundacao privada to `3069`; 9 cooperativa to `2143`; 10 servico social autonomo to `3077`; 11 entidade beneficente sem fins lucrativos to `3999`; 12 economia mista to `2038`; 13 sindicato to `3131`; anything else stays `indefinido`. Sources: codes 7-13 from the CNES form instructions, Ficha 02 item 5.2 (`manaus.am.gov.br`, INSTRUCOES-DE-PREENCHIMENTO.pdf); codes 1-6 from the DATASUS CNES table as I remember it, **not confirmed online: check against `TAB_CNES.zip`**. The ST layout of 06/2015 and 06/2025 has both `NATUREZA` and `NAT_JUR`, so the fallback is expected to apply to few or no months; the run does not count the months where it applies (a later check). Tested in `test_natureza_fallback_map` and `test_le_st_without_nat_jur`.

**Coordinates.** The ST files have no coordinates. They come from `tbEstabelecimento*.csv` (`CO_CNES`, `NU_LATITUDE`, `NU_LONGITUDE`) inside the CNES database ZIPs, read with `zipfile` without extracting the archive, in chunks; separator (`;`, `,`, `|` or tab: the one most frequent in the header) and encoding (UTF-8, else latin-1) are detected from the first MB of the file, and a decimal comma is accepted. Values equal to 0 or outside the box lat -35 to 6, lon -75 to -30 are dropped as missing. Each hospital takes the 06/2025 coordinate if it has one (`cnes_2025`), else the 06/2017 (`cnes_2017`), else none; the same coordinate is used for all months of a hospital (a hospital that moved, or was registered after 06/2025, is not handled). The format of the real file was not seen here (the dump is not downloaded in the cloud); the detection is tested on synthetic files in latin-1, UTF-8 and pipe-separated.

**OSS list.** `data/oss/oss_hospitais.csv` has its header only; `data/oss/README.md` has the method. Official lists (state management contracts; the Ministry's 2026 *Estudo de Publicizacao*) give the hospitals and are checked with `candidatos_oss(st)`, a CNES screen (public `ESFERA_A` 1-3 and nonprofit `NAT_JUR` 3xxx, or `CNPJ_MAN` equal to the CNPJ root of a nonprofit establishment), run on the real ST files later. The Ministry's study (fetched 30/11/2026) covers 14 hospitals for a future OSS (14 smart ICUs and the ITE of HC-FMUSP), lists them by name without CNES and does not name the OSS: no row can be taken from it. The list is shown to the author before it is used. (**Superseded**: the screen runs during the pass that reduces the ST files and its output is `data/derived/oss_candidatos.csv.gz`; entry "final review fixes" below.)

**Corrections after review (30/11/2026).** (1) Output has two more columns: `nat_jur_origem` (`nat_jur` valid code; `natureza` NAT_JUR blank or invalid and the type taken from the mapped NATUREZA; `indefinido`) and `motivo_sem_coord` (empty, `ausente` = no usable value in the dumps, `zero_ou_fora` = present but 0 or outside the box). `nat_jur` is now the text as read and is never replaced; the placeholder `1000` and the other representative codes are used only to classify, never written. The run prints, per dump, rows read, missing coordinates, zero or out-of-range ones and usable ones; hospitals without coordinates by reason; the count of months by `nat_jur_origem` and the NAT_JUR and NATUREZA values where the fallback or `indefinido` applied. No check that a point lies inside the hospital's UF (a later task falls back to the municipality seat). (2) The run stops with an error listing the pairs if (`cnes`, `competencia`) is not unique after filtering. (3) `oss_hospitais.csv` is validated on reading: `cnes` 7 digits, `inicio` AAAAMM (01-12, never blank), `fim` blank or AAAAMM not before `inicio`, `oss_cnpj` and `fonte` not blank; any bad row stops the run, listing line numbers. The run prints the OSS rows, the hospital-months labelled `oss` and the listed CNES not found among the hospitals.


## 30/11/2026: municipalities (`code/03_municipios.py`)

Written before the code is run on real data; the real build happens after the author approves the code. Tests (`tests/test_municipios.py`) use small synthetic files with the real column names. Run time: standard library, numpy and pandas; the shapefile's attribute table is a DBF read with `code/dbc.py` (`le_dbf`), the coordinates are attributes, so no geometry library is used.

**Output.** `data/derived/municipios.csv.gz` (gzip CSV): `munic` (6 digits, text), `munic7`, `uf`, `regiao_saude` (text), `lat`, `lon`, `populacao_2015` ... `populacao_2025`, `urbanizacao`, `idhm`, `capital`, and the flags `populacao_2023_interpolada`, `idhm_de_origem`, `idhm_ausente`, `fora_da_base_de_sedes`, `coord_de_origem`, plus `origem_munic7` (the origin municipality used for IDHM or coordinates, else empty). Read it with `dtype=str` for the codes.

**Sources and rules** (files of the `ibge` group, `data/raw/municipios/`).
- Municipalities and coordinates: seats file (`Localidades_Brasil_shp.zip`, 2022): rows with `SCT_LOCALI` Sede Municipal, Capital Estadual or Capital Federal; `LAT_LOCALI`, `LONG_LOCAL`; `capital` is True for the last two. `munic` is the first six digits of `CD_MUN` (the seventh is the check digit). A duplicate `CD_MUN` among seats stops the run. The number of rows is the number of seats found in the file (not a fixed 5,570) plus the municipalities listed below as outside the seats file; the code checks no duplicate `munic` and that rows = seats + outside.
- Population: 2015-2021, 2024, 2025 from SIDRA 6579 (variable 9324); 2022 = Census 2022 total (SIDRA 9923, variable 93, class 0 Total); 2023 = (2022 + 2024) / 2 (ruling of the controller), flag `populacao_2023_interpolada` True only where it was computed (2022 and 2024 both present). `...`, `..`, `-`, `X` and empty in SIDRA are read as missing, not zero; any other non-numeric `V` stops the run, as does a missing year of table 6579 or a missing class 0/1 of table 9923 (the error lists what was found). Row flags `coord_ausente` (no lat or lon) and `populacao_incompleta` (some year 2015-2025 empty) mark gaps; a seat or municipality with an unknown state prefix stops the run. The columns are the estimate or count as published; nothing is imputed except 2023.
- Urbanization: Census 2022 urban population (class 1) over total (class 0), in [0, 1] (the run stops otherwise).
- IDHM: Ipeadata `ADH_IDHM`, `VALDATA` of 2010, municipal rows (`TERCODIGO` with 7 digits).
- Health region: `tb_municip` of the 06/2026 territorial base for all years (ruling of the controller), as text exactly as in the table; a municipality absent from the table gets an empty region (counted in the run's report, never guessed).
- Municipalities that are in an IBGE table (6579, 9923 or ADH_IDHM) but not in the seats file are added with `fora_da_base_de_sedes` True; their coordinates are those of the seat of the municipality they were split from when the origin is in `ORIGENS` (flag `coord_de_origem`), else empty.

**Special cases** (`ORIGENS` in the code: a case is used only when the new municipality has no IDHM, or is outside the seats file, so the table can list more cases than the data need). Sources are the laws as reported by the Portuguese Wikipedia articles of each municipality (consulted 30/11/2026), which cite the state laws; **the texts of the laws were not read, check the numbers before publication**. IBGE codes were read from the IBGE localities API (`servicodados.ibge.gov.br/api/v1/localidades/municipios`, 5,571 municipalities).

| New municipality (IBGE code) | Origin used (code) | Legal source |
|---|---|---|
| Balneario Rincao, SC (4220000) | Icara (4207007) | Lei Estadual SC n. 12.668, 03/10/2003; installed 01/01/2013 |
| Pescaria Brava, SC (4212650) | Laguna (4209409) | Lei Estadual SC n. 12.690, 25/10/2003; installed 01/01/2013 |
| Pinto Bandeira, RS (4314548) | Bento Goncalves (4302105) | Lei Estadual RS n. 10.749, 16/04/1996; installed 01/01/2013 after STF decision. The origin is Bento Goncalves according to the 2021 press reports on the STF ruling ("volte a ser distrito de Bento Goncalves"); whether part of the territory came from another municipality was not checked |
| Boa Esperanca do Norte, MT (5101837), installed 01/01/2025, outside the seats file | Nova Ubirata (5106240) | Lei Estadual MT n. 7.264, 29/03/2000; constitutionality recognised by the STF on 06/10/2023. Territory 80% from Nova Ubirata, 20% from Sorriso (5107925): the municipality with the larger share is used, both for the IDHM and for the coordinates. **The coordinates are those of the seat of Nova Ubirata, not of the town itself (about 140 km from Sorriso's seat according to the same source): a hospital located by this fallback is only placed in the right region, not in the right place** |

**Left empty and flagged (`idhm_ausente`)** when they lack an IDHM in the Ipeadata file, because the origin could not be documented to the standard of the rule: Mojui dos Campos, PA (1504752; split from Santarem according to the plebiscites reported, but the creating state law was not found), Paraiso das Aguas, MS (5006275; Lei Estadual MS n. 2.679, 29/09/2003, territory from three municipalities, Agua Clara, Costa Rica and Chapadao do Sul, no share found). The run prints every municipality with IDHM from an origin and every one left empty. Nazaria, PI (2206720, installed 2009) is in the 2010 Census and is expected to have its own IDHM; if it does not, it appears in the same list and needs a documented origin (Teresina) before it is filled.

**Not verified.** (1) The layout of `tb_municip` (zip of 06/2026) could not be read from the cloud (the DATASUS FTP does not resolve here), so `le_regioes` accepts a DBF or a delimited file named `tb_municip` and looks for the code column among `CO_MUNICIP`, `CO_MUNICIPIO`, `CO_MUNIC`, `CO_MUN`, `COD_MUNIC`, `CODMUN`, `CODMUNIC`, `CO_IBGE` and the region column among `CO_REGSAUD`, `CO_REGIAO_SAUDE`, `CO_REGSAUDE`, `CO_REG_SAUDE`, `REGSAUDE`, `COD_REGSAUD` (falling back to `rl_municip_regsaud` if the region is not in `tb_municip`); if none matches it stops and prints the columns found, and the list must then be adjusted. The names are guesses from the DATASUS naming style, tested only on synthetic files. (2) The field formats of the real localities DBF (`LAT_LOCALI`, `LONG_LOCAL` as text with a dot, or as a number) and of the SIDRA and Ipeadata files follow the descriptions of Task 2; a value that is not numeric stops the run. (3) Not run under pandas 2.3.3 (not installable in the cloud); tested here with pandas 3.0.5, and written without features specific to 3.x.

## 30/11/2026: distances and instruments (`code/04_distancias.py`)

Written before the code is run on real data; tested on toy maps (`tests/test_distancias.py`) and on a three-file toy run. Needs scipy (available in the cloud); it runs in the cloud on the derived files staged from the author's computer.

**Output.** `data/derived/distancias.csv.gz` (gzip CSV): one row per residence municipality (every row of `municipios.csv.gz`), year 2015-2025 and condition (`iam, avc, ic, pneumonia`): `munic`, `uf`, `ano`, `condicao`, `d_publico, d_filantropico, d_lucrativo, d_oss, d_qualquer` (km), the instruments `z_filantropico = d_publico - d_filantropico`, `z_lucrativo = d_publico - d_lucrativo`, `z_oss = d_publico - d_oss`, the flags `fora_da_uf_<tipo>` (publico, filantropico, lucrativo, oss, qualquer: True when the nearest capable hospital of that type is in another state) and `sem_coord_municipio`. Residence codes that are invalid have no row.

**Rules.**
- Capable hospital: at least `minimo` urgent adult admissions of the condition in the year (`volume_hospital.csv.gz`); `minimo` defaults to 12 and is passed on the command line (`--minimo`) so the analysis plan can fix it.
- Type in a year (for distances only): the type the hospital holds in most of that year's months in `hospitais_mes`; ties go to the type of the latest month. The admission-level type, by month, is a later task. Hospitals with `indefinido` in the year are not candidates; they are counted in the run's report, as are hospitals of the volume file missing from `hospitais_mes`.
- Location: CNES coordinates (latest month of the year with a value); when missing, the seat of the hospital's municipality from `municipios.csv.gz`, flagged `coord_do_municipio` (the seats of the municipalities with origin coordinates are only regional, see the municipalities entry); a hospital with neither is dropped from the candidates and counted.
- The search is national, so the nearest hospital of a type may be in another state (`fora_da_uf_<tipo>`). `d_qualquer` is over the four types, not `indefinido`.
- If a type has no capable hospital in a year and condition, its distance and instrument are NaN, its flag is False, and the run prints a WARNING naming year, condition and type. The instrument cannot be built for that cell; a later task decides what to do.
- Distances: scipy `cKDTree` on 3D unit vectors; the chord is converted to the great-circle distance, 2 R asin(chord/2), R = 6371.0088 km (mean Earth radius); `haversine_km` uses the same radius (test: Sao Paulo to Rio de Janeiro seats, 357 km +/- 5). Municipalities without coordinates get empty distances (`sem_coord_municipio`).
- `conta_residencias_invalidas(munic_res, municipios)` counts residence codes without a row by reason (`vazio`, `formato_invalido`, `codigo_zero` for 000000, `fora_de_municipios`) for the sample task.

**Not verified.** (1) Hospital `uf` in `hospitais_mes` is assumed to be the two-letter abbreviation, as in `municipios.csv.gz`; if the two differ in format every `fora_da_uf` flag would be True, so check the first real run. (2) Not run on real data.

## 30/11/2026: estimators (`code/comum.py`, `code/05_estimadores.py`)

Written before any outcome exists in the repository; checked only on simulated outcomes (`tests/test_estimadores.py`) and against linearmodels 7.1. No real data are read.

**Shared code (`code/comum.py`).** `sem_singletons`, `absorve`, `codigos`, `independentes` and `regressao` are copied from Private-management-or-public-schools, `code/comum.py` (same author), unchanged except for the default cluster (`munic_res`); `regressao` (OLS, statsmodels) is used as it was. Added for several endogenous regressors: `efeitos`, `controles_matriz`, `amostra`, `prepara`, `mqo2e`, `wald`, `j_dois_passos`, `peso_cluster`, `f_condicional`. Fixed effects are absorbed by alternating projections (tolerance 1e-9 on the largest group mean), never by dummies.

**Sample rules (both paths).** Rows with a missing value in any variable used (outcome, types, instruments, controls, fixed effects, cluster) are dropped and counted (`sem_dado`); then observations alone in a fixed-effect group, repeatedly (`singletons`). Both counts are columns of the output. Numeric and boolean controls enter as they are; text or categorical controls (sex, condition, age bands) enter as dummies with the first level dropped. After absorption, controls collinear with the types, the fixed effects or earlier controls are dropped; a type that is absorbed or collinear, or an instrument collinear with the controls, stops the estimation with an error naming it. An empty list of fixed effects means a constant only.

**Path 1, `ajuste`.** OLS of the outcome on the type dummies (public is the reference), controls and absorbed fixed effects (`regressao`), clustered by residence municipality. One row per type: `termo, coef, ep, ic_inf, ic_sup, p, n, clusters, sem_dado, singletons`. The defaults (patient controls; municipality and state-year effects) belong to the toy world; the real specification is passed by the analysis script.

**Path 2, `iv`.** 2SLS on the absorbed data, with R = [X W] (the three type dummies, then the controls) and I = [Z W] (the three instruments, then the controls): R^ = I (I'I)^-1 I'R, b = (R^'R)^-1 R^'y, residuals u = y - R b with the original (not fitted) regressors. The projection uses the cross-products of I with unit-length columns rather than a QR of the n-row matrix (much faster with millions of admissions; the columns are already net of the fixed effects and free of collinearity). Defaults: endogenous `tipo_filantropico, tipo_lucrativo, tipo_oss`; instruments `z_filantropico, z_lucrativo, z_oss`; controls `idade, sexo, condicao, d_qualquer, urbanizacao` (the toy's municipal covariate; the real call adds population and IDHM); fixed effects `uf_ano`; cluster `munic_res`. Same output columns as `ajuste`.

**Inference (both paths).** Cluster-robust sandwich V = c (R^'R)^-1 [sum_g (R^_g'u_g)(R^_g'u_g)'] (R^'R)^-1 with the small-sample factor c = G/(G-1) x (N-1)/(N-K), where G is the number of residence municipalities, N the observations and K the regressors not absorbed (types plus controls; the fixed effects are not counted, as in the previous repository; with hundreds of thousands of admissions per state-year the difference is negligible). t statistics, p-values and 95% intervals use a t distribution with G-1 degrees of freedom. This is statsmodels' clustered covariance with `use_t`, so `ajuste` and `iv` follow the same convention (and agree exactly when the types instrument themselves). linearmodels' clustered covariance is the same sandwich without c when `debiased=False`; with `debiased=True` it uses c with the dummies counted in K (checked in its source, `iv/covariance.py`).

**Weak-instrument statistics, `f_sw` and `f_sw_score`.** These are two cluster-robust forms of the Sanderson-Windmeijer conditional F of each endogenous type. The registered rule (F ≥ 10 for both private types) uses the **Wald form**, `f_sw`; the **score form**, `f_sw_score`, is reported as a check.

Sources:
- Sanderson, E. and Windmeijer, F. (2016), "A weak instrument F-test in linear IV models with multiple endogenous variables", *Journal of Econometrics* 190(2): 212-221. This gives the conditional F, its minimum-distance reading and the divisor k - p + 1 (working paper cemmap CWP31/15).
- Windmeijer, F. (2024), "Testing underidentification in linear models, with applications to dynamic panel and asset pricing models", *Journal of Econometrics* 240(2): 105104, doi:10.1016/j.jeconom.2021.03.007, sections 2.3-2.4 (read 30/11/2026 in the accepted manuscript on ora.ox.ac.uk). The robust conditional statistics "are simply the two-step Hansen J-statistics" of x_j = X_-j d + e with instruments Z, with the weight from the restricted one-step (2SLS) residuals; that is the score form.

For each type j (p = 3 types, k = 3 instruments, m controls), on data net of the fixed effects:
1. The type, the other types and the instruments are taken net of the controls (OLS). The statistics of the model with the controls among the regressors and the instruments do not change, because the controls' moments only identify their own coefficients.
2. First stage: pi_j and Pi_-j are the coefficients of the type and of the other types on the instruments. d1 is the 2SLS coefficient of the type on the others.
3. **Wald form:**
   - V = c (Z'Z)^-1 [sum_g Z_g'u_g u_g'Z_g] (Z'Z)^-1 is the cluster-robust variance of pi_j - Pi_-j d. It is built from the **unrestricted** first-stage residuals u = v_j - V_-j d1 (v the residuals of the first stages), with c = G/(G-1) (N-1)/(N-K) and K = k + m, the regressors of the first stage.
   - F_j = min_d (pi_j - Pi_-j d)' V^-1 (pi_j - Pi_-j d) / (k - p + 1).
   - Computed as the two-step GMM J of x_j on X_-j with the weight from u, since g(d) = Z'Z (pi_j - Pi_-j d).
   - With one endogenous regressor it is the cluster-robust first-stage Wald F, the Wald statistic of the excluded instruments over k.
4. **Score form:** the two-step Hansen J with the weight c sum_g Z_g'e_g e_g'Z_g from the **restricted** 2SLS residuals e = x_j - X_-j d1, with K = p - 1 + m, over k - p + 1. With one endogenous regressor it is the cluster-robust score statistic of the instruments in the first stage, over k.

The divisor k - p + 1 (here 1) follows the non-robust statistic; Windmeijer (2024) uses the robust J itself.

**Why the rule uses the Wald form.** With one endogenous regressor it is the cluster-robust first-stage F, the statistic for which the conventional threshold of 10 is read. The score form is much smaller under clustering when the instruments are strong. The restricted residual still carries the first-stage signal, which is constant within the municipality, so the clustered weight is inflated. On the toy maps the score form is 0.09 to 0.65 times the Wald form, and on the test panel, with one type and two instruments, it is 8.0 against 34. A threshold of 10 on the score form would flag instruments that the first-stage F calls strong.

**The first version's plug-in, and its inflation.** The first version of this entry evaluated the Wald form's quadratic form at d = d1, the 2SLS coefficient, instead of at its minimum. It computed (pi_j - Pi_-j d1)' V^-1 (pi_j - Pi_-j d1): the Wald statistic of the instruments in the OLS of the 2SLS residual on the instruments, whose residual is u.
- That plug-in is lambda >= 1 times the Wald form, with lambda = 1 only when V is proportional to (Z'Z)^-1 (then the minimum is at the 2SLS coefficient).
- Measured with the test helper: lambda is 1.05 to 1.12 on the test panel and 1.02 to 1.25 on the 15 distance-choice draws of `test_f_sw_flags_weak_one` (five per map). The review measured 1.03 to 1.22.
- The plug-in was therefore biased upward, though by much less than the gap between the score and Wald forms.

**An unrelated type.** If one type is unrelated to every instrument, the F of the other types is small too, in either form and at any sample size. In step 2 the coefficient on the unrelated type is fitted to the noise of its first stage and is O_p(sqrt(n)). The residuals that build the weight are then O_p(sqrt(n)), and the weight is O_p(n^2), the same order as g'g. So the statistic is O_p(1) instead of growing with n.

**Validation against linearmodels.** The test panel is a simulated sample of about 3,000 patients, 60 municipalities and 6 state-years. linearmodels gets one dummy per state-year and no constant, sex and condition as dummies, and clustering by municipality.
- `iv`: coefficients equal to those of `IV2SLS` to 1e-8. Clustered standard errors equal linearmodels' (`debiased=False`, which applies no factor) times sqrt(c), to a relative 1e-6. p-values and intervals come from t with G-1 degrees of freedom.
- `f_sw` (Wald form) against an independent reference, with three types and three instruments (k - p + 1 = 1) and with two types and three instruments (k - p + 1 = 2, which pins the divisor). The reference takes linearmodels' OLS first-stage coefficients of each type, its 2SLS d1, and its clustered variance (`debiased=False`, times c) of the instruments' coefficients in the OLS of x_j - X_-j d1. It then minimizes (pi_j - Pi_-j d)' V^-1 (pi_j - Pi_-j d) over d with scipy (BFGS), V fixed. `f_sw` equals the minimum / (k - p + 1) to a relative 1e-6 (about 1e-13 in practice).
- `f_sw` with one type and two instruments equals linearmodels' first-stage diagnostic `f.stat` (the clustered Wald statistic) / c / 2, to 1e-8.
- `f_sw_score`, with the same two designs, equals the `j_stat` of linearmodels' two-step `IVGMM` / c / (k - p + 1), to 1e-8. `IVGMM` uses a clustered weight from the first-step 2SLS residuals, `debiased=False` and no centering, and computes J at the second step with that weight (checked in its source, `iv/model.py`). With one type, it equals `IVGMM`'s J with no endogenous regressor / c / 2, and it is below the Wald form.
- Both forms against the first version's plug-in, for every type on the test panel and on a draw of the first map: the Wald form is never above the plug-in, and the score form is below it. With a homoskedastic weight (S = Z'Z, V = (Z'Z)^-1) the three are equal to a relative 1e-8.
- `iv` with the types as their own instruments equals `ajuste` (statsmodels): coefficients, standard errors, intervals and p-values.

**Toy world (`geografia`, `pacientes`, `simulacao`).** Each map has:
- 300 municipalities uniform on a 600 km square, five states (vertical strips) and two years;
- hospitals uniform on the square (40 public, 30 nonprofit, 20 for-profit, 10 OSS), the same in both years;
- distances to the nearest hospital of each type, and the instruments, by municipality and year;
- 40,000 patients split across municipality-years by a log-normal size.

The results and the tests use three maps (`MAPAS`, seeds 20261130, 20261131 and 20261132; column `semente_mapa`), and every scenario runs on each of them, so scenarios differ only in what they set. In each replication:
- age 18-95, sex and condition;
- a hidden severity (20% of patients) that the estimators never see;
- the choice of type: a multinomial logit over the nearest hospital of each type, with utility -distance/10 km plus Gumbel noise (patients go to the nearest hospital most of the time), and 1.5 more utility for the public hospital if severe;
- death drawn from a linear probability: 12% + the type's effect + `gravidade_oculta` points if severe (centered) + age, sex, condition, urbanization and distance-to-any-hospital terms + a state-year shock + a municipality shock.

A probability outside [0, 1] stops the simulation, because clipping would change the true effects. Effects and estimates in `simulacao` are in percentage points; `iv`, `ajuste`, `f_sw` and `f_sw_score` work in the units of the outcome (0/1). A type listed in `ignora_distancia` is assigned with probability 10% whatever the distances, so its instrument is unrelated to it.

**Results** (`results/05_simulacao.csv`, 3,150 rows, one per map, scenario and replication, with both forms of the F as columns `f_sw_<type>` and `f_sw_score_<type>`; medians in points, for the maps 20261130 / 20261131 / 20261132):
- `efeitos` (nonprofit -2, for-profit +1, OSS 0; hidden severity +10 points; 300 replications per map):
  - 2SLS nonprofit -2.05 / -2.00 / -1.87; for-profit 0.92 / 1.08 / 0.95; OSS 0.00 / 0.12 / 0.10;
  - risk adjustment nonprofit -4.16 / -4.22 / -4.31; for-profit -1.18 / -1.31 / -1.24; OSS -2.26 / -2.26 / -2.33.

  Hidden severity sends severe patients to public hospitals, so risk adjustment makes every private type look better than it is, by 2.2 to 2.3 points.
- `nulo` (all effects 0, same severity; 500 per map): rejection of zero at 5% by the clustered t test:
  - map 20261130: nonprofit 7.0%, for-profit 4.6%, OSS 3.8%;
  - map 20261131: 5.8%, 6.6%, 6.8%;
  - map 20261132: 5.8%, 7.4%, 5.6%;
  - pooled over the three types: 5.1%, 6.4% and 6.3% by map.
- `sem_gravidade` (effects as in `efeitos`, no hidden severity; 200 per map): risk adjustment nonprofit -2.04 / -2.00 / -2.12, for-profit 0.87 / 1.01 / 0.99, OSS -0.06 / 0.00 / 0.06, so it is unbiased without the hidden severity.
- `oss_sem_relacao` (as `efeitos`, with OSS assigned whatever the distances; 50 per map):
  - the 2SLS medians of the private types stay near the truth (nonprofit -2.12 / -1.99 / -2.16, for-profit 0.95 / 0.91 / 0.83), but their means and spreads explode;
  - the OSS 2SLS median is 14 to 17 points (not identified);
  - the median conditional F (Wald form) is 1.0-3.5 (nonprofit), 1.2-1.5 (for-profit) and 0.4-0.5 (OSS);
  - the OSS F is below 10 in 149 of 150 draws (the exception is 11.2), while the private types' F exceed 90 in some draw on every map (up to 507);
  - the score form behaves alike: OSS below 10 in 149 of 150 draws, with a maximum of 10.8.
- Conditional F when every type follows distance (`efeitos`, `nulo`, `sem_gravidade`):
  - Wald form, medians 396 / 351 / 276 (nonprofit), 55 / 106 / 113 (for-profit) and 37 / 54 / 141 (OSS); the minimum over all replications is 33.2 (OSS, map 20261130);
  - score form, medians 42 / 58 / 55, 30 / 41 / 50 and 22 / 33 / 34, minimum 20.3.

**Finite-sample shift of 2SLS.** These are the means of the estimates minus the truth, with the Monte Carlo s.e. of each cell (s.d. / sqrt(replications)), over the 9 map-scenario cells with distance-driven choice.
- Pooled (inverse-variance weights), the shift is -0.010 points (s.e. 0.015) for the nonprofit type, -0.020 (0.023) for the for-profit type and +0.056 (0.024) for OSS.
- OSS therefore shows a small positive finite-sample shift, about 2.3 Monte Carlo s.e. pooled; cells range from -0.02 to +0.17.
- Single cells of the private types reach +0.11 (s.e. 0.05) and -0.18 (s.e. 0.06) on map 20261132; these are shifts of about 2-3 s.e. in a cell, not a pooled bias.

All shifts are an order of magnitude below the standard errors of a single replication (0.8 to 1.6 points).

**Tests** (`tests/test_estimadores.py`, about 48 s).
- `test_iv_recovers_effects` and `test_iv_size` simulate on map 20261130 with the same patient seeds as the first 200 replications of `efeitos` and `nulo` on that map in the results, so they reproduce those rows.
  - Recovery: 2SLS medians -2.05 and 0.89, within 0.3 points of -2 and +1; risk adjustment -4.27 and -1.13, more than 0.5 points below both.
  - Size: s.d. of the estimates over their mean standard error 1.06, 1.03 and 1.03; rejection 7.5%, 5.0% and 5.0%, pooled 5.8%. The bands are s.d./s.e. in [0.8, 1.25] per type, rejection pooled in [2.5%, 12%] and per type in [1%, 15%]. They admit the distortion measured below and reject standard errors off by a factor of 1.5 either way: with them, s.d./s.e. is about 0.7 and pooled rejection 0.5%, or 1.55-1.59 and 19.8% (`test_size_check_catches_wrong_se`, and a mutation of `mqo2e` by hand).
- `test_f_sw_flags_weak_one` checks, with the Wald form on each of the three maps (fresh draws): every F ≥ 10, the registered rule's threshold, when choice follows distance (minimum 35); with OSS unrelated, the OSS F below 10 in at least 9 of 10 draws (all 30 were) and the median of each F below 10.
- `test_committed_results_agree` checks the same claims on all three maps of the committed results file, with the Wald form, and that both forms are columns (it is skipped if the file is absent).
- The comparisons above, the missing-value count and the out-of-range stop make up the rest.

**What the plan expected of `test_f_sw_flags_weak_one`.** The plan expected that when one instrument is unrelated to its type, that type's F is below 10 and the others' above 50.
- The first half holds, as a property of most draws: the OSS F is a random variable that does not grow with n (149 of 150 below 10).
- The second half cannot hold: by the O_p argument above, the other types' F are O_p(1) too (medians 1.0-3.5, up to about 500 in single draws).
- Consequence for the plan: under the registered rule (both private types must pass), an irrelevant OSS instrument makes path 1 the main one in most draws, through the private types' F, even though the OSS contrast is only exploratory.

**Size of the clustered t test.** The clustered standard errors of 2SLS understate the spread of the estimates by up to 15% on these maps.
- Over the 27 map-scenario-type cells with distance-driven choice, s.d./s.e. ranges from 0.99 to 1.15 (mean 1.05) and coverage of the 95% interval from 0.91 to 0.96.
- In `nulo`, s.d./s.e. is 1.00 to 1.07 and rejection 3.8% to 7.4% (pooled 5.1% to 6.4% by map). On the single map of the first version of this entry, 500 null replications gave 8.4% (nonprofit) and 9.8% (OSS), with s.d./s.e. 1.11 and 1.10.
- Cause: each type's coefficient is identified by a few municipalities. The 2SLS coefficient is sum r y / sum r x, where r is the type's first-stage fitted value net of the other types' and the controls. The share of each municipality in sum r^2 gives 36 to 77 effective clusters per type out of 300 (map 20261130: nonprofit 44, for-profit 77, OSS 51; 20261131: 58, 64, 36; 20261132: 54, 46, 56; printed by the script). For comparison, patient counts alone give 112 to 127. Hence the identifying variation comes from the municipalities near the hospitals of each type, and the clustered sandwich, dominated by those few, understates the variance (the known small-sample bias of the cluster-robust variance with few effective clusters).
- The real sample has about 5,500 residence municipalities of very unequal size, with few hospitals of some types in some states. The inference for the main contrasts (for example a restricted wild cluster bootstrap of the 2SLS t, or CR2/CR3 standard errors) is **open for the pre-analysis plan (Task 10)** and is not implemented here.

**Corrections after review (30/11/2026).**
1. `f_sw` is now the Wald-type robust conditional F, the minimum over d rather than the plug-in at the 2SLS coefficient, and it is used by the rule. The score-type two-step Hansen J is kept as `f_sw_score` (above). An intermediate version of this round had made the score form the rule's statistic; the controller's correction restored the Wald form.
2. The results use three shared maps, with the map seed recorded, and the test claims are checked on all three.
3. The weak-instrument test thresholds are tied to the registered F ≥ 10, and the size test checks s.d./s.e. and is shown to fail when the standard errors are off by 1.5.
4. The results file was regenerated from the corrected code, in a commit of its own.
5. The partial-identification citation was replaced by the O_p argument above.

**Not verified.** Not run on real data. The column names follow the interfaces of the sample task (Task 8): outcome `y` here and `morte` in Phase 2, `tipo_<type>`, `z_<type>`, `d_qualquer`, `munic_res`, `uf_ano`, `regiao_saude`, patient controls.

## 30/11/2026: analysis sample and first stage (`code/06_amostra.py`, `code/07_primeiro_estagio.py`)

Written before either script runs on real data. Both were run end to end only on synthetic files written under a temporary directory (`--raiz`); tests in `tests/test_amostra.py`. No outcome is read: `06_amostra.py` opens only the `base_<ano>` files of the SIH reduction, never the sealed files beside them; the end-to-end test records every file `pd.read_csv` opens and puts a non-gzip sealed file beside each base file, and a guard checks that neither script's source names the sealed files or an outcome column.

**Inputs and outputs.** `06_amostra.py` reads `data/derived/sih/base_<ano>.csv.gz` (file years 2015-2025, **superseded**: 2015-2026, entry "final review fixes" below; every code as text, in blocks of 400,000 rows), `hospitais_mes.csv.gz` (`cnes, competencia, tipo`), `distancias.csv.gz` and `municipios.csv.gz`, and writes `data/derived/amostra.csv.gz` (one row per admission of the population; `id_aih, cnes, munic_res, uf, regiao_saude, ano, mes_inter, condicao, diag3, idade, faixa_idade, sexo, charlson, charlson_cat (replaced by four columns: entry "pre-admission comorbidities" below), tipo, tipo_filantropico, tipo_lucrativo, tipo_oss, d_publico, d_filantropico, d_lucrativo, d_oss, d_qualquer, z_filantropico, z_lucrativo, z_oss, log_populacao, urbanizacao, idhm, capital, uf_ano, regiao_ano, covid, amostra_iv, motivo_fora_iv`) and `results/07_exclusoes.csv` (`etapa, motivo, n_removidas, n_restantes`). `id_aih` is the key Phase 2 will use to join the sealed outcomes; `mes_inter` (AAAAMM of admission) is kept for the month effects of path 1. `07_primeiro_estagio.py` reads the sample and writes `results/07_primeiro_estagio.csv`. Both take `--raiz`; `06_amostra.py` also takes `--anos` (the base files read).

**Year.** The year of admission (`DT_INTER`), as in `volume_hospital` and the distances. The base files are years of processing, so an admission of 2014 in the 2015 file is dropped (`ano_fora_do_periodo`), and admissions of late 2025 processed in 2026 are missing (2026 is not downloaded; **superseded**: the base file of 2026 is read, entry "final review fixes" below). `covid` marks 2020-2021; the rows are in the file and the main specification leaves them out.

**Population** (`populacao`), filters in this order, each a row of `07_exclusoes.csv` (etapa `populacao`):
1. The residence code is harmonized before anything else (`harmoniza_munic`): text, stripped; a float-looking `355030.0` becomes `355030`; a 7-digit code becomes its first six digits.
2. `condicao`: the first three characters of the principal diagnosis (upper case, dot removed) must be one of the four conditions (`01_sih.CODIGO3`); I20 and anything else are out. Re-checked here; the `condicao` column of the base is not used.
3. `idade_ausente` (age missing), then `menor_de_18`.
4. `eletiva`: `CAR_INT`, zero-padded to two characters, in `01_sih.CAR_INT_ELETIVO` (`01`); urgent is anything else, blank included (the rule and its open check: SIH reduction entry).
5. `data_invalida` (`DT_INTER` does not parse as AAAAMMDD), then `ano_fora_do_periodo` (year outside 2015-2025).
6. `sexo_invalido`. Codes (`SEXO`): `1` male; `3` female; `2` also female (a code of older files); anything else (`0`, `9`, blank) invalid. **Unconfirmed**: not read in a primary or official document in this task (the IT SIH/SUS note is not reachable from the cloud, and the Ipea copy of the RD dictionary was not opened); written from the RD dictionary and the TAB_SIH conversion file as remembered. The run prints the `SEXO` codes found (an identifier, not an outcome), so the map is checked on the first real run.

**Hospital type in the month of admission** (`tipo_no_mes`, etapa `tipo`). CNES and the month of `DT_INTER` are looked up in `hospitais_mes` (`cnes`, `competencia`). If that month is missing, the same CNES's nearest month within 3 months is used, the earlier month on a tie (search order 0, -1, +1, -2, +2, -3, +3); otherwise the admission is dropped as `sem_cadastro`. Type `indefinido` is dropped as `tipo_indefinido`. Both reasons leave the whole population (risk-adjusted and IV). The run prints how many admissions took their type from a neighboring month (not a removal, so not in the exclusions file). A `tipo` outside the five labels, or a non-unique (`cnes`, `competencia`), stops the run.

**IV sample** (etapa `iv`). The rows stay in `amostra.csv.gz` with `amostra_iv` False and the first reason in `motivo_fora_iv`, in this order: invalid residence (`vazio`, `formato_invalido`, `codigo_zero`, `fora_de_municipios`, from `04_distancias.motivo_residencia`, a per-row version of the counting function of the distances task, which now counts it); `sem_distancia` (no row for the municipality, year and condition); `municipio_sem_coord`; `sem_instrumento` (an instrument or `d_qualquer` missing: no capable hospital of a type in that year and condition); `sem_covariavel` (log population of the year, urbanization or IDHM missing). For these rows `n_restantes` counts the IV sample. Admissions with an invalid residence have no state or health region here (`uf`, `uf_ano`, `regiao_ano` empty); path 1 uses residence-municipality and month effects, decided in Phase 2.

**Controls.**
- Patient: age band (`faixa_idade`: 18-29, 30-39, ..., 80-89, 90+), sex, three-character principal diagnosis (`diag3`), Charlson index of the secondary diagnoses (`charlson`, the score; `charlson_cat`: 0, 1, 2, 3+).
- IV: `d_qualquer` (km), `log_populacao` (log of the residence municipality's population in the year of admission; missing if the population is missing or not positive), `urbanizacao`, `idhm`. `capital` is stored, not a control.
- Fixed-effect groups: `uf_ano` (residence state x year, main specification) and `regiao_ano` (health region x year, check).

**Charlson index.** The 17 conditions with the ICD-10 coding of Quan et al. (2005), "Coding algorithms for defining comorbidities in ICD-9-CM and ICD-10 administrative data", *Medical Care* 43(11):1130-1139, Table 1, and the original weights of Charlson et al. (1987), *Journal of Chronic Diseases* 40(5):373-383: 1 for myocardial infarction, heart failure, peripheral vascular disease, cerebrovascular disease, dementia, chronic pulmonary disease, rheumatic disease, peptic ulcer, mild liver disease and diabetes without complications; 2 for diabetes with complications, hemiplegia or paraplegia, renal disease and any malignancy; 3 for moderate or severe liver disease; 6 for metastatic solid tumor and AIDS/HIV. Hierarchy: when the severer form is present the milder counts zero (mild/severe liver disease, diabetes without/with complications, malignancy/metastatic tumor). Computed from `diag_sec` only (the principal diagnosis is the condition itself), each code stripped, upper-cased and without its dot, matched by prefix. (Superseded in part by the entry "pre-admission comorbidities" below: only pre-existing diagnoses in the main index, and the admission's own condition dropped.)
- Source of the code lists: the R package comorbidity (A. Gasparini, "comorbidity: An R package for computing comorbidity scores", *Journal of Open Source Software* 3(23):648, 2018, doi:10.21105/joss.00648, the citation the package gives), which transcribes Quan et al.'s Table 1 as the map `charlson_icd10_quan`. Read on 30/11/2026 from <https://github.com/ellessenne/comorbidity> (branch master, version 1.1.0.9000): `data-raw/make-mapping.R` (codes), `data-raw/make-weights.R` (weights `charlson`), `R/assign0.R` (hierarchy).
- Verification: a script compared `CHARLSON` in `code/06_amostra.py` with the map and weights parsed from those files. All 17 conditions, their 289 codes in the same order, and their weights are identical. No code is unverified. The paper's own Table 1 was not opened (paywalled), so the transcription rests on the package. `test_charlson_hierarchy_and_table` pins the number of codes and the weight of each condition, and `test_charlson_spot_codes` checks 29 cases.

**First stage** (`07_primeiro_estagio.py`). For each specification and sample: OLS of each endogenous type dummy (`tipo_filantropico`, `tipo_lucrativo`, `tipo_oss`; public is the reference) on the three instruments (`z_<type>`), the IV controls and the fixed effects, clustered by `munic_res`. Inference as `05_estimadores`: the sandwich times G/(G-1) (N-1)/(N-K), with K the instruments and controls; t with G-1 degrees of freedom (`comum.mqo2e`, `05_estimadores._tabela`). Then the conditional F of each type in the Wald form (`f_sw`, the rule's statistic) and the score form (`f_sw_score`, a check).
- Specifications: `principal` (state x year, 2015-2019 and 2022-2025), `regiao_saude_ano` (health region x year, same years; check) and `com_covid` (state x year, 2015-2025; check).
- Samples: `conjunta` (the four conditions pooled, the sample of the registered rule), `iam`, `avc`, `ic`, `pneumonia`.
- The patient controls are absorbed as four more fixed-effect dimensions (`[['uf_ano'], ['faixa_idade'], ['sexo'], ['diag3'], ['charlson_cat']]`), not entered as dummies. By Frisch-Waugh-Lovell the coefficients are the same, and so are the standard errors and F statistics up to the small-sample factor, because absorbed groups are not counted in K and dummies are. `test_absorbed_equals_dummies` checks to 1e-8: coefficients; standard error divided by the square root of the factor; F times the factor (F is a quadratic form in the inverse of a weight that contains the factor).
- Fixed-effect and cluster columns go to `comum` as integer codes (`inteiros`), because grouping on a categorical column depends on pandas' `observed` default, which differs between pandas 2 and 3.
- Validation (`test_first_stage_matches_linearmodels`, panel of about 3,000 patients from the toy world of the estimators entry plus the sample's controls), against linearmodels 7.1 (OLS with every fixed effect as a dummy, clustered by municipality, `debiased=False`):
  - coefficients equal to 1e-8;
  - standard errors equal linearmodels' times the square root of the factor, to 1e-6;
  - p-values from t with G-1 degrees of freedom;
  - the F rows equal `05_estimadores.f_sw` and `f_sw_score` on the same specification.
- No threshold is applied here; the rule's threshold is fixed in the plan (Task 10).

**Layout of `07_primeiro_estagio.csv`** (long, one row per estimate): `especificacao, amostra, endogena, termo, valor, ep, p, n, clusters, sem_dado, singletons, nota`.
- `termo` `z_filantropico`, `z_lucrativo` or `z_oss`: `valor` is that instrument's first-stage coefficient for `endogena`, with `ep` and `p`.
- `termo` `f_sw` or `f_sw_score`: `valor` is the statistic; `ep` and `p` are empty.
- `n`, `clusters`, `sem_dado`, `singletons` are the same on every row of a specification and sample.
- `nota` is empty, or the error message when a specification could not be estimated on a sample. That gives one row without estimates; the run also prints a WARNING.
- 3 specifications x 5 samples x 3 types x 5 rows = 225 rows.

**The IV sample of Phase 2.** The weak-instrument rule is applied to the first stage before the outcomes are unsealed. The 2SLS estimate of Phase 2 must therefore use this sample: the rows with `amostra_iv` True in the specification's years, less rows with a missing value (`sem_dado`) and singletons. If it differs, the difference must be reported. The end-to-end test checks that `n + sem_dado + singletons` equals the IV rows of the specification's years and sample.

**Memory and time** (synthetic national-size files built with the test generator: 5,570 municipalities in 27 states, 5,900 hospitals, `hospitais_mes` of 755,898 rows and `distancias` of 245,036 rows for 2015-2025; peak resident memory from `getrusage`, printed by both scripts).
- `06_amostra.py`, one synthetic year of 1.2 million rows: 722 MB, 40 s (Python 3.13, pandas 3.0.5); 758 MB, 54 s (Python 3.10, pandas 2.3.3). Two years (2.4 million rows): 764 MB, 89 s. The base is read in blocks and the sample written block by block, so the peak does not grow with the number of rows: about 0.8 GB and 8-10 minutes for 11 real years.
- `07_primeiro_estagio.py`, all 15 estimations, as first committed (superseded by the memory fix below):
  - IV sample of 1,891,659 rows: 1,394 MB and 65 s (pandas 3.0.5), 1,741 MB (pandas 2.3.3);
  - IV sample of 942,205 rows: 744 MB (pandas 3.0.5), 927 MB (pandas 2.3.3).
  - Slope 684 MB per million rows (pandas 3.0.5) and 858 MB (pandas 2.3.3).
  - **Extrapolation to 10 million rows** (`com_covid`, pooled, the largest sample): about 6.9 GB (pandas 3.0.5) and 8.7 GB (pandas 2.3.3). The `principal` pooled sample (about 8 million rows if 2020-2021 hold 2/11 of the admissions) needs about 5.7 GB. The cloud machine has 7 GB, so this is a concern for the real run.
  - The peak occurs in the largest sample's first-stage OLS (`comum.mqo2e` makes about five copies of the n x 7 matrix of instruments and controls), then in `comum.prepara`/`absorve`.
  - Measured remedies (one pooled estimation, 1.89 million rows, peak 1,324 MB):
    - (A) first-stage coefficients by Frisch-Waugh-Lovell on the type and the instruments net of the controls, as `comum.f_condicional` already does, keeping the factor of the full regression: 1,131 MB;
    - (B) `comum.absorve` without its defensive copy: no gain alone; 1,071 MB together with A.
    - Scaled to 10 million rows, A and B save about 1.0 and 1.3 GB, which is not enough alone.
  - Proposed remedy at that point: run `07_primeiro_estagio.py` on a machine with at least 12 GB of RAM, or add swap, and adopt A. The controller ruled instead that the script be made memory-lean, because no more memory is available (the author's computer has 3 GB): see the memory fix below.
- Time: the alternating projections converged quickly on the synthetic data, whose groups are nearly independent. On real data, with age, diagnosis and state correlated, convergence may take more iterations: time, not memory.

**Memory fix (30/11/2026).** Target set by the controller: extrapolated peak of at most 4 GB at 10 million rows, measured as before, on pandas 3.0 and on pandas 2.3 with Python 3.10.

Changes in `code/07_primeiro_estagio.py`:
- Each specification is read on its own, only the columns it uses. The file is read in blocks; each column is allocated once for the rows counted beforehand (`conta`, one pass over two columns) and filled block by block. Group columns become integer codes through a value-to-code map shared by the blocks; `condicao` becomes a categorical.
- One `comum.prepara` per specification and sample. The pooled sample is estimated last, and its frame is released once the matrices are built.
- `estimativas` takes the type and the instruments net of the controls once (`comum._sem`) and reuses them:
  - the first-stage coefficients are the OLS of the partialled type on the partialled instruments (Frisch-Waugh-Lovell);
  - their clustered sandwich is the full regression's block of the instruments, with the small-sample factor set to the full regression's K;
  - both F come from `comum.f_condicional` on the same data, with the weight's factor set to its K.

  The absorbed matrix is freed as soon as these exist.
- On Linux, `devolve_memoria` sets glibc's mmap threshold to 1 MB at start (`mallopt`).
  - glibc otherwise raises the threshold, up to 32 MB, as large arrays are freed, and keeps freed blocks below it in its heap. Resident memory then carries that garbage on top of the arrays in use: 926-1,021 MB instead of 786-788 MB on the 1.89 million-row sample, pandas 3, varying between identical runs.
  - It does nothing elsewhere and changes no result.

Changes in `code/comum.py`, all with the same arithmetic:
- `prepara` does not copy the frame: complete rows are found column by column, and singletons are dropped by a mask on the group codes. The final set does not depend on the order of removal, so these are the same rows as `sem_singletons`.
- `prepara` builds the matrix [y X controls Z] once, in Fortran order, absorbs it in place, and returns y, X, W, Z as views of it.
- `absorve` takes `copia=False` for that, and absorbs column by column with group sums by `np.bincount`: the same sums in the same row order as the sparse product it replaces.
- `independentes` keeps its test in `_livres`, which takes the column norms from R (equal to A's, Q being orthogonal).
- `_sem` overwrites the fresh array its callers pass, one column at a time.

Pinned in `tests/test_estimadores.py` against the previous `prepara` and `absorve`, copied verbatim (to 1e-10):
- `test_prepara_lean_equals_previous`: sample, names, counts, cluster codes and matrices, and `iv`, `f_sw`, `f_sw_score`, on the test panel and on a variant with missing values, a singleton, a collinear control and three fixed-effect dimensions; with municipality effects the instruments are absorbed and both versions raise the same error.
- `test_absorve_column_by_column_equals_previous`: with and without weights, and `ajuste` (path 1).

On the test panel the matrices of `prepara` are bitwise equal, and so is `absorve` without weights. With weights `absorve` differs by about 1e-15, where the sparse product may fuse a multiply and an add. The end-to-end test also checks that reading in blocks of 500 rows gives the same rows, values and groups as reading the whole file.

Results on the synthetic 1.89 million-row sample: every coefficient, standard error and count is identical to the 10 significant digits written; one p-value differs by 5e-10 (relative).

Peak resident memory, all 15 estimations, three runs each (Python 3.13.18 with pandas 3.0.5; Python 3.10.20 with pandas 2.3.3):

| IV sample rows | before, pandas 3.0.5 | before, pandas 2.3.3 | after, pandas 3.0.5 | after, pandas 2.3.3 |
|---|---|---|---|---|
| 942,205 | 744 MB | 927 MB | 525, 525, 527 MB (34-35 s) | 475, 475, 476 MB (39-42 s) |
| 1,891,659 | 1,376-1,404 MB | 1,714-1,741 MB | 786, 788, 788 MB (67-72 s) | 743, 743, 744 MB (80-82 s) |
| slope | 684 MB per million | 858 MB per million | 277 MB per million | 283 MB per million |
| **10 million (extrapolated)** | 6.9 GB | 8.7 GB | **3.0 GB** | **3.0 GB** |

The `principal` pooled sample (about 8 million rows) needs about 2.5 GB. Time at 10 million synthetic rows is about 6-7 minutes (the mapping of each large array costs about 15%).

**Compatibility.** The new tests pass on Python 3.13.18 with pandas 3.0.5 and on Python 3.10.20 with pandas 2.3.3 and numpy 2.2.6 (a virtual environment in the cloud), under `-W error` on both. The full suite also passes under 3.10.

**Not verified.** (1) The `SEXO` codes (above). (2) Not run on real data; the F values of the synthetic run mean nothing about the real instruments. (3) The number of admissions whose type comes from a neighboring month, and the size of each exclusion, are known only after the real run.

## 30/11/2026: pre-admission comorbidities (`code/01_sih.py`, `code/06_amostra.py`, `code/07_primeiro_estagio.py`)

Correction after review of the sample task, written before any real run.

**Rule.** The design says nothing that happens after admission is a control. The first version of the sample computed the Charlson index from every secondary diagnosis. The RD files mark each secondary diagnosis as present on admission or acquired during the stay (`TPDISEC1-9`, paired with `DIAGSEC1-9`). An acquired diagnosis is typically an in-hospital complication: renal failure (+2), severe liver disease (+3), an in-hospital stroke or infarction (+1). Such diagnoses are mediators of hospital quality. Hospitals of different types may also code secondary diagnoses with different completeness, so an index that includes them is partly an outcome of hospital type, a bad control. The main index therefore counts only diagnoses typed pre-existing.

**Type of each secondary diagnosis** (`code/01_sih.py`).
- The base file has a new column `diag_sec_tipo`: the `TPDISEC` code of each secondary diagnosis, as read, joined by `;` in the same positions as `diag_sec`.
- `DIAG_SECUN` (the single field used up to 2014) has no type, and a file whose layout lacks `TPDISEC` gives none: the type is `''`, unknown, and the run does not stop.
- A (code, type) pair that repeats is kept once, at its first position; the same code with another type is kept again, so nothing is lost in the deduplication.
- The type describes the coding of the admission, not an outcome: it stays in the base file, never in the sealed file.
- The codes are kept as read. Their meaning is given by `TPDISEC_PREEXISTENTE` (`1`) and `TPDISEC_ADQUIRIDO` (`2`).
- **UNCONFIRMED**: not read in an official or primary document in this task. The IT SIH/SUS note is not reachable from the cloud, and the Ipea copy of the RD dictionary (Cerqueira et al. 2019, quadro A.14, p. 112) lists the fields but was not read for their codes. The codes are written from the SISAIH01 layout as remembered.
- The reduction prints the `TPDISEC` codes of the secondary diagnoses for each year, and the sample prints their share by year of admission (the fill rate). Both are codes, not outcomes. **Check the codes against IT_SIHSUS_1603.pdf at the first real run**; a different meaning is a change of the two constants, without reducing the files again.

**Two indices** (`code/06_amostra.py`), each with its category 0, 1, 2, 3+.
- `charlson_pre`, `charlson_pre_cat`: only the secondary diagnoses typed pre-existing. Unknown types (blank, `0`, `9`, `DIAG_SECUN`) do not count.
- `charlson_todos`, `charlson_todos_cat`: every secondary diagnosis (the first version's index, but for the next point).
- Both drop the Charlson component of the admission's own condition (`CHARLSON_CONDICAO`): myocardial infarction for `iam`, congestive heart failure for `ic`, cerebrovascular disease for `avc`, none for `pneumonia`. A secondary code of the index condition (I21 in an AMI admission, I50 in heart failure, I6x in stroke) reflects coding practice, not comorbidity.
- They replace `charlson` and `charlson_cat` in `amostra.csv.gz`.

**First stage** (`code/07_primeiro_estagio.py`).
- The main specification, and the `regiao_saude_ano` and `com_covid` checks, absorb `charlson_pre_cat` with the other patient groups.
- A new check, `sem_charlson`, is the main sample without the Charlson category.
- `07_primeiro_estagio.csv` then has 4 specifications x 5 samples x 3 types x 5 rows = 300 rows.

**Open for the plan (Task 10).** Which index enters the outcome equations (path 1 and the IV controls) is registered in the plan: `charlson_pre` (the rule above, the default here), `charlson_todos`, or none. The choice depends on the fill rate of `TPDISEC` in the real data, which the run prints by year.

**Tests.**
- `tests/test_sih.py`: the pairing through deduplication (repeated pairs, the same code with two types, `DIAG_SECUN` without type, a type without a code); a layout without `TPDISEC` gives unknown types and no crash; the end-to-end DBF fixture carries `TPDISEC1`.
- `tests/test_amostra.py`:
  - an acquired N19 does not count in `charlson_pre` and counts in `charlson_todos`, and unknown types do not count;
  - a secondary I21 scores 0 in an AMI admission and 1 in a pneumonia admission, and likewise I50 in heart failure and I63 in stroke;
  - the four new columns and `charlson_pre <= charlson_todos` in the end-to-end run;
  - the `sem_charlson` specification is present.

## 30/11/2026: power and resource inputs (`code/08_poder.py`, `code/09_recursos.py`)

Written before either script runs on real data. Both were run only on synthetic files under a temporary `--raiz`; tests in `tests/test_poder.py` and `tests/test_recursos.py`. No outcome is read: `08_poder.py` opens only `amostra.csv.gz` (its end-to-end test records every file `pd.read_csv` opens), `09_recursos.py` only the CNES PF and LT files, and a guard checks that neither script names the sealed files or an outcome column.

### Power (`08_poder.py`)

**Deviation from the plan.** The plan computed the minimum detectable effect (MDE) by running `05_estimadores.simulacao` with the real sample sizes and first stage. The controller ruled (30/11/2026) that it comes instead from the exact variance of the linear estimators on the real design. The toy world of `simulacao` is not the real design, while the exact variance uses the real types, instruments, controls, fixed effects and residence municipalities of every admission, and is fast on 10 million rows.

**Variance.** Both estimators are linear in the outcome, b = A y, with A fixed by the design.
- X^ (n x 3) is the matrix of regressors of the estimator, net of the fixed effects and the controls:
  - for 2SLS, the fitted values of the three type dummies on the three instruments, both net of the controls: X^ = Z~ (Z~'Z~)^-1 Z~'X~;
  - for OLS, the type dummies themselves.
- Then A = (X^'X^)^-1 X^' (Frisch-Waugh-Lovell). `test_coefficients_are_a_times_y` checks that A y equals the type coefficients of `comum.mqo2e`, `05_estimadores.iv` and `05_estimadores.ajuste` (statsmodels) to 1e-10, and that A applied to the outcome before absorption gives the same (X^ is orthogonal to the fixed effects).
- Outcome with no effect: Bernoulli with mean p0, variance s2 = p0 (1 - p0), and correlation rho between any two admissions of the same residence municipality (admissions of different municipalities independent): Var(y) = s2 [(1 - rho) I + rho sum_g 1_g 1_g'].
- Hence Var(b) = s2 [(1 - rho) A A' + rho sum_g a_g a_g'] = s2 [(1 - rho) V0 + rho V1], where:
  - a_g = A 1_g = V0 s_g, and s_g is the sum of the rows of X^ over municipality g;
  - V0 = A A' = (X^'X^)^-1;
  - V1 = V0 (sum_g s_g s_g') V0.

  No n x n object is formed: X^ and its municipality sums (`np.bincount`) are enough.
- MDE of contrast j for a two-sided test at level alpha with power 80%: MDE_j = (t_{1-alpha/2, G-1} + t_{0.80, G-1}) sd(b_j), with the t distribution of the clustered t test (G - 1 degrees of freedom, G residence municipalities).

**Grid and specifications.**
- p0 in {8, 12, 16, 20}% (the brief's base rates); rho in {0, 0.01}; alpha in {0.05, 0.025}. 0.025 is the first step of Holm's procedure with the two primary contrasts.
- Contrasts, each against public hospitals: `filantropico` and `lucrativo` (primary), `oss` (exploratory).
- Samples: `conjunta` (the four conditions pooled) and each condition.
- Path 2 (`iv`): 2SLS in the main specification of `07_primeiro_estagio.py` (`principal`): state x year effects; age band, sex, three-character diagnosis and `charlson_pre_cat` absorbed; controls `d_qualquer`, `log_populacao`, `urbanizacao`, `idhm`; instruments `z_<type>`. Its sample is 07's IV sample of 2015-2019 and 2022-2025 (read with 07's reader, `07_primeiro_estagio.le`), less missing values and singletons. The end-to-end test checks that `n`, `clusters`, `sem_dado` and `singletons` equal 07's main first stage in every sample.
- Path 1 (`ajuste`): OLS of the type dummies on residence-municipality and month-of-admission (`mes_inter`) effects and the patient groups `faixa_idade`, `sexo`, `diag3`, `charlson_pre_cat`, with no IV control. Its sample is the whole population of the same years (IV sample or not), read by `le_populacao`, a copy of 07's reader without the IV filter. A blank residence is missing (`sem_dado`); an invalid but non-blank code (`999999`, `12345`, `000000`) is its own municipality group, as `comum.prepara` treats any value. Whether Phase 2 keeps those rows in path 1 is open for the plan (Task 10); it barely moves the MDE.

**Output** (`results/08_poder.csv`, one row per path, sample, contrast, base rate, rho and alpha; 2 x 5 x 3 x 4 x 2 x 2 = 480 rows): `caminho, amostra, contraste, primario, taxa_base` (%), `rho, alfa, dp, mde` (both in percentage points), `n, clusters, sem_dado, singletons, nota`. `nota` is empty, or the error when a path could not be computed on a sample (one row, no estimate, and a WARNING).

**Assumptions** (to be stated with the results).
1. The variance is the null's. Under the alternative it differs slightly: an effect changes the Bernoulli variance of the admissions of the type, from p0 (1 - p0) to (p0 + delta)(1 - p0 - delta).
2. rho is an assumption, not an estimate: no outcome is read to estimate it. The model is a single correlation within the residence municipality. With residence-municipality fixed effects (path 1) exactly that component is absorbed, so V1 = 0 (about 1e-22 in the tests) and rho only scales the variance by 1 - rho. A correlation within municipality and year, or within hospital, would not be absorbed and is not modeled.
3. The MDE is that of the t test with the true variance. The clustered t test uses an estimated variance, and that estimate is biased downward with few effective clusters (05 entry, "Size of the clustered t test"). In the simulations below, at the MDE the clustered test rejects in 79.7-82.8% with about 960 municipalities, and in 81-84% with about 200, where the sandwich understates the spread by 3-10%. That excess power has a matching cost: the clustered test over-rejects under the null (05 entry).

**Validation** (`tests/test_poder.py`, about 37 s).
- `test_mde_falls_with_n` (the brief's test): with twice the patients (the same toy map) the MDE is smaller in every row of both paths. With every patient duplicated in the same municipalities the MDE falls by exactly 1/sqrt(2) when rho = 0. When rho > 0 it falls by less on path 2 (the cluster part does not shrink) and by exactly 1/sqrt(2) on path 1 (absorbed).
- `test_mde_formula_and_layout`: every row against the formula, to 1e-12.
- `test_variance_matches_monte_carlo`: 2,000 simulated outcomes with no effect, p0 = 0.12, rho in {0, 0.05}, on a toy design of 4,000 patients in 100 municipalities, for three estimators: path 2; OLS of the types with state x year and patient effects (the cluster part not absorbed); path 1.
  - The correlation is drawn as a municipality random effect: the municipality's probability is Beta(p0 (1/rho - 1), (1 - p0)(1/rho - 1)), with mean p0 and variance rho p0 (1 - p0).
  - The coefficients come from `comum.mqo2e` on each absorbed outcome.
  - Tolerance: 4 Monte Carlo standard errors of the simulated s.d., sqrt((kurtosis - 1) / (4 x 2000)) relative, about 1.6% (so the band is about +/- 6.3%).
  - Simulated / analytic s.d. ranged from 0.968 to 1.031 (largest |z| 1.92).
  - A run of 20,000 draws per seed (vectorized, three seeds) gave 0.987-1.013.
  - Halving V1 makes the test fail (ratio 1.27-1.30 at rho = 0.05).
- `test_rejection_at_mde_near_80_percent`: true effects equal to the MDE of both primary contrasts (alpha 0.05, p0 = 0.5, where the Bernoulli variance changes least under the alternative), 2,000 outcomes, 12,000 patients in 964 municipalities, rho in {0, 0.01}.
  - Tolerance: 4 x sqrt(0.8 x 0.2 / 2000) = 0.036.
  - Clustered t rejection: 0.8065, 0.8055 (rho = 0) and 0.8095, 0.828 (rho = 0.01).
  - The t test with the analytic s.d.: 0.8055, 0.7965, 0.801, 0.8155.
  - Seeds 11-13 in scratch gave 0.79-0.82.
  - With about 200 municipalities (two seeds) the clustered rates were 0.813-0.843. Their mean, 0.824, is 2.7 Monte Carlo s.e. above 0.80, and one of the eight falls outside the band. A test there would fail by chance too often, which is why it uses about 960 municipalities.
  - Shrinking the MDE by 10% makes the test fail (0.71).
- `test_coefficients_are_a_times_y` (above); `test_end_to_end_on_synthetic_files`: 06, 07 and 08 on the synthetic files of `tests/test_amostra.py`. It checks that only `amostra.csv.gz` is read, the 480 rows, 07's counts on path 2, the population count on path 1, and that the block reader matches a plain read.

**Memory and time** (synthetic national-size files of the sample entry above: one year, 942,480 IV rows and 957,325 in the population; two years, 1,891,382 and 1,921,194; peak resident memory from `getrusage`, three runs each, all equal within 4 MB).

| | pandas 3.0.5 (Python 3.13) | pandas 2.3.3 (Python 3.10) |
|---|---|---|
| one year | 517 MB, 21 s | 475 MB, 24 s |
| two years | 781 MB, 39 s | 742 MB, 46-50 s |
| path 2 alone, slope | 274 MB per million IV rows | 281 MB per million |
| path 1 alone, slope | 123 MB per million population rows | 130 MB per million |
| **10 million rows (extrapolated)** | **3.0 GB** (path 2); 1.5 GB (path 1) | **3.0 GB** (path 2); 1.5 GB (path 1) |

- The peak is in path 2 and matches 07's (the same reader and `comum.prepara`). The `principal` IV sample, about 8 million rows, needs about 2.5 GB.
- Path 1 holds three columns in the absorbed matrix and stays below path 2 even if the population is 20% larger.
- Time at 10 million synthetic rows: about 4 minutes. Real data may need more alternating-projection iterations, especially path 1, with municipality, month and patient effects.

### Resources (`09_recursos.py`)

**Where it runs.** On the author's computer, where the raw CNES files are (3 GB of memory, 2 CPUs, Python 3.10, pandas 2.3, no pyarrow). Each call has a time limit.
- `--segundos` (default 150; **superseded**: 90, entry "final review fixes" below) is the budget. A part (state, year) is not started when the time used plus the longest part so far reaches it. A part cannot be split, so one part must fit within a call's time limit: the largest synthetic part took about 10 s here, without the decompression.
- Each part is written to `data/derived/recursos_partes/recursos_{UF}_{ano}.csv.gz` (temporary name, then renamed). The next call skips the parts written.
- When all 297 parts exist, they are joined into `data/derived/recursos.csv.gz` (gzip CSV, not the brief's parquet: standing ruling).
- Exit status: 2 while parts are left; 0 once the file is written.
- A missing PF or LT file stops the join (FileNotFoundError) unless `--permitir-faltas`.
- The decompressed DBF goes to a temporary directory outside the repository and is removed after reading.
- Inputs are the June files of 2015-2025, 27 states (`00_download.arquivos('cnes_pf')`, `arquivos('cnes_lt')`), under `--raiz`. As in `01_sih.py` and `02_hospitais.py`, the `DADOS` variable of the download script is not read.

**Output columns.** `cnes, ano, uf, leitos_exist, leitos_sus, fatia_sus, horas_hosp_medico, horas_hosp_enfermeiro, horas_hosp_tecnico, horas_amb_medico, horas_amb_enfermeiro, horas_amb_tecnico, horas_outr_medico, horas_outr_enfermeiro, horas_outr_tecnico`. One row per hospital and year; `uf` and `ano` come from the file name. A (`cnes`, `ano`) pair found in two states' files stops the join.

**Rules.**
- Universe: the CNES with `leitos_exist` > 0 in the LT file of that June.
- Beds (LT): `leitos_exist` is the sum of `QT_EXIST` and `leitos_sus` the sum of `QT_SUS` over the CNES's rows (one per bed type). `fatia_sus` = `leitos_sus` / `leitos_exist` (NaN without beds, which does not occur in the universe). A share above 1 (more SUS beds than existing ones) is kept as read.
- Hours (PF): each row is one bond. The hours of a category in a hospital are the sum over its rows, so two bonds of one physician in one hospital add up. Categories by the first four characters of the CBO (`familia`):
  - physicians 2251, 2252, 2253 (`medico`);
  - nurses 2235 (`enfermeiro`);
  - nursing technicians and assistants 3222 (`tecnico`);
  - any other CBO is not counted.

  A hospital with no PF row of a category has 0 hours. CNES codes are padded to seven characters.
- Measures: `HORAHOSP` (`hosp`, the main measure), `HORA_AMB` (`amb`), `HORAOUTR` (`outr`).
- **Unit:** hours per week, whole numbers, per bond (the weekly workload, *carga horaria semanal*, CHS).
  - Sources: the CNES form instructions, Ficha 25 (`saude.campinas.sp.gov.br/saude/cnes/fichas/cnes_integral/CNES_preench_ficha_25.pdf`): "Carga Horaria Semanal - CHS, do tipo Ambulatorial, Hospitalar e/ou Outros", "numero inteiro de horas".
  - The indicator card *Carga horaria media de profissionais de saude* (CIGETS/FACE/UFG and SGTES/MS, Feb. 2025, `files.cercomp.ufg.br/weby/up/1294/o/F1_-_Carga_horaria_media_de_profissionais_de_saude.pdf`) sums `HORA_AMB`, `HORAHOSP` and `HORAOUTR` of CNES-PF as weekly hours.
  - The DATASUS layout `IT_CNES_1706.pdf` was not read (the FTP is not reachable from the cloud). **Check the unit there.**
- Values: a blank count or hour is 0. A value that is not a number counts as 0 and is printed per part. Rows with a blank `CNES` are left out.
- `COMPETEN`, when present, must be the file's `AAAA06`: another non-blank value stops the run naming the file. Blanks are ignored.
- **CBO families.**
  - 3222 is "Tecnicos e auxiliares de enfermagem" in the CBO (MTE, 3rd edition, 2010, read in the COFEN copy).
  - 2251-2253 (physicians) replaced family 2231 in SCNES by an automatic code conversion (Nota Tecnica CGSI/DRAC/SAS/MS 54/2011, 15/08/2011, SCNES version 2.5.30: for example 223115 -> 225125, medico clinico). The run prints, per part, the bonds still coded 2231 (not counted; expected 0 from 2015).
  - The title of 2235 ("Enfermeiros e afins") was not checked in this task.

**Personal identifiers.** `CPF_PROF`, `CPFUNICO`, `CNS_PROF`, `NOMEPROF` and `REGISTRO` are never requested from the reader. Only `CNES`, `CBO`, `HORAHOSP`, `HORA_AMB`, `HORAOUTR` and, for the check, `COMPETEN` are requested. The bytes of every field are in the record array that `dbc.le_dbf` reads (a fixed-width file), but only the requested fields are decoded. The end-to-end test spies on the reader: no identifier is requested, the reader is never asked for every field, and the identifiers' synthetic values are absent from the output.

**Memory** (synthetic PF DBF of 1.5 million records with the 40-field layout; record of 240 bytes, 360 MB; the field widths are assumed, since the layout above records names only, and the reader takes them from the header).
- `dbc.le_dbf` of the six fields at once: 1,235 MB on pandas 2.3.3 (Python 3.10), 899 MB on pandas 3.0.5.
  - The bulk is the six columns of Python strings (about 150 MB each on pandas 2.3), not the record array.
  - With `np.memmap` instead of `np.fromfile` the peak was the same (1,235 and 905 MB): the mapped pages count while they are read. **So `le_dbf` is unchanged.**
- `09_recursos.py` instead calls `le_dbf` for one field at a time and stores it compactly (categoricals, floats) before the next.
- A whole part (that PF file and an LT file of 28,000 rows), measured with the decompression replaced by a copy:

  | | pandas 2.3.3 (Python 3.10) | pandas 3.0.5 (Python 3.13) |
  |---|---|---|
  | one part | 624-640 MB, 10 s | 694-696 MB, 10-11 s |
  | four such parts in one call | 721 MB | 779-787 MB |

  Below the 1.5 GB target.
- The decompression (`blast`, a child process) holds the compressed file in memory, tens of MB; not measured.

**Tests** (`tests/test_recursos.py`, about 1 s).
- `test_hours_by_cbo` (the brief's test).
- `test_categories_and_values`.
- `test_end_to_end_and_identifiers_never_requested`: synthetic PF and LT files with the 40- and 28-field layouts, two states and two years, with the reader spied on.
- `test_resume_skips_finished_parts`:
  - a second call redoes nothing, and a removed part is the only one redone, with byte-identical output;
  - `--segundos 0` starts nothing;
  - with a fake clock (30 s per part, budget 100 s), three parts are done and one left.
- `test_missing_and_inconsistent_files`: a missing file, `--permitir-faltas`, a wrong `COMPETEN`, a missing field, and a CNES in two states.
- `test_scripts_never_reference_outcomes` (08 and 09).

**Compatibility.** The new tests pass on Python 3.13.18 with pandas 3.0.5 and on Python 3.10.20 with pandas 2.3.3 (numpy 2.2.6, scipy 1.15.3), under `-W error` on both. The full suite passes under both.

**Not verified.** (1) Not run on real data. (2) The hour unit against `IT_CNES_1706.pdf`. (3) The real field widths of PF and LT, and the time of a real SP part with its decompression on the author's computer. (4) rho, which no outcome-free run can give.

## 30/11/2026: final review fixes (Phase 1 runnable within the machines' limits)

Written before the code is run on real data. The final review of Tasks 1-9 found that 01 and 02 could not run within
the author's computer's limits (calls of about 150 s, 3 GB of memory), that 06-08 wrote only at the end, and a few
smaller points; the controller's rulings and user decision 1 are applied here. Earlier passages that this entry
changes are marked **superseded** in place.

**Downloads (`code/00_download.py`).**
- The `sih` group adds the RD files of January-June 2026 (processing months; 27 x 138 = 3,726 files): admissions of
  late 2025 billed in 2026 were selected out by the timing of discharge (length of stay, death). The admission years
  kept stay 2015-2025 (06). A month not yet published is reported missing, as before.
- Files the server reports missing are recorded in `DATA_MISSING.txt` (repository root, `date  path`, sorted), and
  removed from it once downloaded; 01 and 02 read it.
- Default budget 90 s (the shell allows about 150 s); `--sem-limite` runs without a budget (for a run in PowerShell on
  Windows: standard library only). Chosen over `--segundos 0` because in 09 (same pattern) 0 means no time left.
- The socket timeout of each attempt is at most the time left in the budget (at least 1 s; at most 60 s FTP, 120 s
  HTTP), so a stalled transfer cannot outlast the call.
- `DATA_SHA256SUMS.txt` and `DATA_MISSING.txt` are written with LF line ends (`newline='\n'`) and forward slashes
  whatever the system; a CRLF file of an earlier run is still read.
- The `DADOS` environment variable (a redirection of the downloads that nothing read) is removed.

**SIH reduction in parts (`code/01_sih.py`, `code/dbc.py`).**
- A part is one RD file. It is reduced and written as four files in `data/derived/sih/partes/` (`base_`, `desfechos_`,
  `admissoes_` and `contagens_` + `RD{UF}{AA}{MM}.csv.gz`), first under temporary names, then renamed with the base
  file last; a part counts as done only when its base file exists, so a cut call leaves no partial part, and its
  temporary files are removed by the next call. Parts are done the latest year first, within `--segundos` (default
  90), judged from the longest part so far, as in 09.
- A year is assembled (`base_<ano>`, `desfechos_<ano>`, `volume_mes_<ano>`, `ids_<ano>`; base renamed last) when every
  part of the year exists and every later year is assembled. Within the year one row per AIH, the latest competence
  (`mantidos`: int64 ids; only the rows of repeated ids are sorted); then the AIHs whose id is in a later year's
  `ids_<ano>` are removed (`contidos`: binary search in the sorted int64 ids, equal to `np.isin`, tested; it copies
  neither array). Years go from 2026 down to 2015, so no file is rewritten after it is assembled, and the Python sets
  of the first version are gone. The rows are streamed from the parts to the year's files (gzip level 6).
- A missing RD file holds its year and every earlier one. A file listed in `DATA_MISSING.txt` (not published) is
  listed by the run and stops it until `--aceitar-nao-publicados`, which assembles the year without it and prints the
  files left out; a file missing for any other reason stops the run (`FileNotFoundError`) until it is downloaded.
  The partial-year problem of the first version (a year written with `--ufs` or `--permitir-faltas` and later skipped
  as reduced) cannot occur: `--ufs` and `--anos` choose only the files reduced in a call, never what a year holds.
- Volumes: `volume_hospital.csv.gz` from the base files read in blocks of 500,000 rows (only `cnes, idade, car_int,
  dt_inter, condicao`), the counts of each block summed; equal to the first version's counts (tested on a fixture).
  Written once every year is assembled, again when a base file is newer, or with `--so-volume`.
- `N_AIH` must be all digits (it is 13 digits by layout); an `IDENT` 1 row with a blank or non-digit number is dropped
  and counted. The admissions that `_compacta` drops (CNES or month of admission not a number) are counted per part
  and per year and printed.
- Report per year (codes and counts, no outcome): records read, rows dropped, duplicates removed within the year and
  found again in a later year, admissions by condition, the `IDENT` codes of every record, the `COD_IDADE`, `CAR_INT`
  and `SEXO` codes of the four-condition rows of the parts (before deduplication), the `TPDISEC` codes of the valid
  `DIAGSEC1-9` diagnoses and their fill rate, and the ten most frequent `DIAGSEC1-9` and `DIAG_SECUN` values as read.
- Secondary diagnoses: only valid ICD-10 codes (stripped, upper case, a letter and two digits first: `CID_VALIDO`)
  are kept; `0000` and other placeholders are dropped and counted. `DIAG_SECUN` (no type; zeroed from 2015) goes to its
  own column `diag_secun`, so the fill rate of `TPDISEC` (which decides user decision 3) is computed over `DIAGSEC1-9`
  only. `charlson_todos` counts `DIAGSEC1-9` and `DIAG_SECUN`; `charlson_pre` only typed `DIAGSEC1-9` codes.
- `code/dbc.py`: `le_dbf` memory-maps the records and decodes each distinct value of a field once (a column of codes
  then costs 8 bytes a row); values identical to the plain decoding (tested). `--refazer` is gone: to redo a part or a
  year, remove its files.

**Hospitals in parts (`code/02_hospitais.py`).**
- One part per ST file (`data/derived/hospitais_partes/ST{UF}{AA}{MM}.csv.gz`, written through a temporary name),
  within the budget: the hospital rows of the file with the columns the classification and the OSS screen need, and
  `motivo_oss`, the screen computed on the whole file (a maintainer that is not a hospital still flags the hospital).
  The SIH hospital list used is saved with the parts (`_filtro.txt`); another list stops the run, so parts made with
  different filters are never mixed. Without `volume_hospital_mes.csv.gz` the run stops unless `--sem-sih`.
- `data/derived/oss_candidatos.csv.gz` (one row per CNES, reason, legal nature and maintainer CNPJ, with the first and
  last month) is written from the parts once all exist: no second pass over the ST files. The controller builds the
  OSS list from it and the official lists with the author.
- The coordinates of each dump are cached as `data/derived/coordenadas_cnes_<AAAAMM>.csv.gz` (every row: `cnes, lat,
  lon, motivo`), one dump per call, as its first step.
- `--classificar` (after the OSS list is approved) builds `hospitais_mes.csv.gz` from the parts (read as categorical
  columns) and the cached coordinates. The OSS list is applied by an interval merge (`oss_vetorial`: the list merged on
  CNES with the hospital-months, then the months inside an interval), equal to the per-row `oss_em` on a fixture of
  3,000 rows (tested); the legal-nature rule and the coordinate join run once per distinct value. An empty OSS list
  prints a WARNING (06 then stops, below).

**Two-type design (user decision 1).** If the OSS conditional F is below 10, OSS joins public in the IV (two endogenous
types) and the OSS contrast comes only from path 1; otherwise OSS is a third type. So that one cloud run gives both:
- `code/04_distancias.py`: `d_publico_oss` (nearest capable public or OSS hospital), `z2_filantropico = d_publico_oss -
  d_filantropico`, `z2_lucrativo = d_publico_oss - d_lucrativo`, `fora_da_uf_publico_oss`.
- `code/06_amostra.py`: `amostra_iv2`, `motivo_fora_iv2`, the same reasons with the z2 instruments (it does not need
  `z_oss`); `07_exclusoes.csv` gains the rows of etapa `iv2`, counted again from the population.
- `code/07_primeiro_estagio.py`: specification `principal_2tipos` (as `principal`: state x year, patient groups and
  `charlson_pre_cat` absorbed, the same controls and years; endogenous `tipo_filantropico`, `tipo_lucrativo`, so OSS
  admissions count as public; instruments `z2_*`; sample `amostra_iv2`), for all five samples; validated against
  linearmodels and `05_estimadores.f_sw`/`f_sw_score` as the three-type design (tests).
- `code/08_poder.py`: path `iv_2tipos` (the MDE rows of `principal_2tipos`; contrasts filantropico and lucrativo).

**Other points.**
- `code/04_distancias.py`: the volume's CNES are padded to 7 digits (`cnes7`) before the merge with `hospitais_mes`,
  and the volume is limited to the admission years 2015-2025 before anything is counted (the rows left out are
  printed); `--minimo` other than 12 writes `distancias_minimo<N>.csv.gz`, never the main file.
- `code/06_amostra.py`: reads the base files of 2015-2026; adds `munic_mov` (harmonized as `munic_res`; for the check
  of admissions in the own municipality) and `diag4` (four-character principal diagnosis); prints the TPDISEC fill
  rate by year of admission over `DIAGSEC1-9`.
- `code/05_estimadores.py`: the docstrings of `iv` and `ajuste` say that their defaults are the toy specification and
  that real runs take the specification from 07 and 08.
- `code/09_recursos.py`: default budget 90 s.

**Parts of 06, 07 and 08 (cloud, with `nohup` and a log).** 06 writes one part per base file
(`data/derived/amostra_partes/<run>/amostra_<ano>.csv.gz`, no header, and its counts in `amostra_<ano>.json`) and joins
them into `amostra.csv.gz` (a header gzip member and the parts' bytes, which gzip readers take as one stream); 07 and 08
write one part per (specification or path, sample) block (`data/derived/primeiro_estagio_partes/<run>/`,
`data/derived/poder_partes/<run>/`) and assemble their results file at the end. A rerun skips the parts written (and
does not read a frame whose blocks are all written). `<run>` is the start of the SHA-256 of the inputs and of the code,
so a part made from other inputs or code is never reused (the folders of other runs are removed). 07 now catches a
RuntimeError (the fixed effects not absorbed within the iteration limit) and records it in its block's `nota`, as 08
did. 06 stops (`RuntimeError`, after printing the exclusions, without writing `amostra.csv.gz` or `07_exclusoes.csv`)
when `amostra_iv` or `amostra_iv2` is empty; an empty OSS list empties `amostra_iv`. In 08 each path's frame is now
read inside the function that estimates it, so it is released with the pooled sample (a deferred minor of Task 9).

**Memory and time** (cloud, synthetic files of national size; Python 3.10.20 with pandas 2.3.3 and numpy 2.2.6, as on
the author's computer; peak resident memory of the process). Target on the author's computer: 1.5 GB.

| Step | Synthetic input | Time | Peak |
|---|---|---|---|
| 01, one part | RD file of 200,000 records, 113-field layout (730-byte records, 146 MB DBF): 21,336 four-condition rows, 194,078 admissions | 3.6 s (2.8 reduce, 0.8 write) | 348 MB (the mapped DBF included) |
| 01, one year | 324 parts, 1.30 million base rows, 12.0 million admissions (103 MB of parts), ids of 11 later years (14 million) | 32 s | 609 MB |
| 01, volumes | 12 base files of 1.3 million rows (304 MB) | 34 s | 343 MB |
| 02, one part | ST file of 100,000 establishments, 201 fields (705-byte records) | 0.7 s | 178 MB |
| 02, one dump | `tbEstabelecimento` of 600,000 rows and 55 columns (540 MB of CSV) | 10.5 s | 314 MB |
| 02, candidates | 3,564 parts | 8.9 s | 109 MB |
| 02, classification | 3,564 parts, 1,003,200 hospital-months (7,600 hospitals), two coordinate tables of 600,000 rows | 30.6 s | 653 MB |

With pandas 3.0.5 (Python 3.13): 01 part 3.7 s / 407 MB, year 29 s / 659 MB, volumes 35 s / 435 MB; 02 classification
41 s / 971 MB. The first reader took 3.7 s and 587 MB for the reading and reduction of the same 200,000-record part
(now 2.8 s and 348 MB). The scripts estimate a step from these times doubled (0.7 s per MB of a year's parts, 0.25 s
per MB of base files, 5 ms per part file read) and start it only if it fits in the time left, or as the first step of
a call; the year and the volumes take about a third of a 90 s call here. The speed of the author's computer relative to
the cloud is not measured: the first real calls print the time of every part and step.

**Tests.** `tests/test_download.py` (no-limit mode and default budget, socket timeout within the budget, LF and
forward slashes, `DATA_MISSING.txt` recorded and cleared, 2026 in the list); `tests/test_sih.py` (resume with a fake
clock gives the same bytes as one long call; a cut call leaves no partial part; a year waits for every part, and
unpublished files need the flag; int64 cross-year deduplication with 13-digit ids; `mantidos` equals `deduplica`;
`contidos` equals `np.isin`; streaming volumes equal the whole-frame volumes; valid ICD codes, `diag_secun`, the fill
rate over `DIAGSEC1-9`; the report counts); `tests/test_dbc.py` (the new reader against plain decoding);
`tests/test_hospitais.py` (interval merge equals the per-row rule, categorical and text columns classify alike; parts,
coordinates and candidates with a fake clock, each ST file read once; a cut call; the classification; the filter check
and unpublished files); `tests/test_distancias.py` (two-type distances; CNES padding, years filter and the suffixed
file); `tests/test_amostra.py` (two-type IV sample; `munic_mov`, `diag4`, 2026 file; Charlson with `diag_secun` and
invalid codes; 06 and 07 parts, rerun, a RuntimeError recorded, an empty IV sample); `tests/test_poder.py` (the
two-type path; 08 parts and a RuntimeError recorded). The seven ResourceWarning failures under `-W error` of the
earlier suite are gone: four came from test code that left files open (`test_dbc.py`, `test_sih.py`, now closed),
three from 00's checksum reader (now read in a `with` block). Full suite: 183 passed, 2 skipped (the pyreaddbc and
official-file comparisons) on Python 3.13.18 / pandas 3.0.5 and on Python 3.10.20 / pandas 2.3.3, with and without
`-W error`.

**Not verified.** (1) Not run on real data. (2) The speed of the author's computer (see above). (3) The codes printed
by the report (`IDENT`, `COD_IDADE`, `CAR_INT`, `SEXO`, `TPDISEC`) still have to be checked against `IT_SIHSUS_1603.pdf`
before the results commit. (4) The layout of the real `tbEstabelecimento` (the cache reads three columns by name).

## 30/11/2026: first real downloads; DBC decoding checked against pyreaddbc

- First run on Windows (`--sem-limite`): `ibge` and `cnes_base` complete; `cnes_lt`, `cnes_pf` and `cnes_st` stopped
  after two files in a row gave up. Most attempts failed while connecting (WinError 10060), while open connections
  transferred normally (the two CNES dumps, 340 MB and 640 MB, arrived whole). All 24 files match their recorded
  SHA-256 (`sha256sum -c DATA_SHA256SUMS.txt` on the author's computer).
- Change to `code/00_download.py`: one FTP control connection is kept open and reused across files (checked with
  NOOP, replaced when it stops answering, dropped after any error or a transfer stopped halfway). Without a time
  budget a file that gives up no longer stops the run (60 s pause, then the next file), and the files left are tried
  again in further passes while passes make progress (at most 20; stop after 3 passes in a row with no download).
- DBC decoding: `code/dbc.py` (vendored blast, compiled on the author's computer) and pyreaddbc 2.0.4 (in the cloud)
  give byte-identical DBF files for two real files: `PFAL1706.dbc` (2,308,311 bytes; DBF 11,128,484 bytes, 48,379
  records, 40 fields, SHA-256 21e66c4633660f1e...) and `STAC1501.dbc` (37,202 bytes; DBF 372,727 bytes, 749 records,
  201 fields, SHA-256 bdf573b715d7f9e7...). This settles the comparison with the reference decoder (Task 3 ruling).

## 03/12/2026: real data, first steps (no outcome read)

- Downloads complete: 7,891 files, 16.4 GB (`sih` 3,726 RD files, January 2015 to June 2026, none missing on the
  server; `cnes_st` 3,564; `cnes_lt` 297; `cnes_pf` 297; `cnes_base` 2; `ibge` 5). Every file matches its SHA-256 in
  `DATA_SHA256SUMS.txt` (`sha256sum -c` on the author's computer, 0 failures). Parallel runs on 01/12 had dropped
  988 checksum lines (each process rewrites the file); the next sequential run recorded them, so one group at a time
  stays the rule.
- Code tables confirmed against the official DATASUS conversion tables, downloaded on 03/12/2026 from
  ftp.datasus.gov.br: `TAB_SIH.zip` (dissemin/publicos/SIHSUS/200801_/Auxiliar/, 6,085,117 bytes, SHA-256
  2491e8d4f2db2cc2963006a589157cd55015ad26c2d8eaf8666320f98fcd9bef) and `TAB_CNES.zip`
  (dissemin/publicos/CNES/200508_/Auxiliar/, 128,279,014 bytes, SHA-256
  41dc14876c30af3fddae1d8d6ba896c0e0a61a3b9d6e70300b97953d663fd6e1); the layout documents IT_SIHSUS_1603.pdf
  (SHA-256 1e89d5f2cc41420385d7e30ba5541a387912ab3a0efb167d39def74502076220) and IT_CNES_1706.pdf (SHA-256
  71af7438a8cd77ed3fd7af03f7594b94aecf7eaa71082e28fa85c23c5524a1bb) were downloaded with them. SIH: IDENT 1 normal, 5 long stay (`CNV/IDENT.CNV`); CAR_INT 01 eletivo, 02 urgencia,
  03-06 accidents and injuries (`CARATEND.CNV`); SEXO 1 male, 2 and 3 female (`SEXO.CNV`); TPDISEC 1 preexistente,
  2 adquirido (`TP_DIAGSEC.CNV`); COD_IDADE+IDADE 2xx days, 3xx months, 4xx years, 500-530 = 100-130 years
  (`IDADEDET.CNV`). CNES: TP_UNID 05 hospital geral, 07 especializado, 15 unidade mista (`TP_ESTAB.CNV`); NATUREZA
  01-13 as mapped in `02_hospitais.py`, 06 = organizacao social publica (`NATUREZA.CNV`); 2011 and 2038 empresa
  publica / sociedade de economia mista (`ESFERAJUR.CNV`). The code comments now say CONFIRMED (comments and printed
  labels only; no rule changed).
- SIH reduction (`01_sih.py`, code at commit 53feb50; 3,726 parts, years 2015-2026 assembled, volume files written):
  four-condition admissions (IDENT 1) per processing year, 2015 to 2025: 1.14, 1.13, 1.15, 1.15, 1.19, 0.89, 0.88,
  1.25, 1.30, 1.35 and 1.39 million (pneumonia falls in 2020-2021); 2026 (January-June files) 0.66 million. No AIH
  number repeats within or across years (also checked directly on the base files of 2023-2026 and on the São Paulo
  2025 parts). Elective admissions (CAR_INT 01) are 4-7% of the four-condition rows each year (Acre, the test state,
  is an outlier: pneumonia 43%, heart failure 27%, stroke 22%, AMI 15%). SEXO is 1 or 3 (six rows with 4 in 2026,
  invalid). COD_IDADE 5 (100 years or more) is about 0.25% of the rows. `DIAG_SECUN` is always the placeholder
  `0000`. Every valid DIAGSEC1-9 diagnosis has TPDISEC 1 or 2 (fill rate 100% in every year), about 0.2 typed
  secondary diagnoses per admission, 22-30% of them acquired.
- CNES ST: the fields ESFERA_A and NATUREZA exist only until 2015 (blank from January 2016), so the OSS screen of
  `candidatos_oss` (public sphere plus a nonprofit legal nature or maintainer) works only for 2015 and its
  "maintainer" branch matches all-zero CNPJ roots: 195 candidate hospitals, not a usable list. In July 2015, 55
  hospitals have NATUREZA 06 (organizacao social publica); 49 of them carry a public NAT_JUR (1023 or 1031) and 46 of
  the 51 still present in July 2025 keep a public NAT_JUR. OSS-managed hospitals are therefore mostly coded public by
  NAT_JUR, and the OSS list has to come from official lists (design, section "Tipo de hospital").
- Coordinates: the June 2025 CNES dump gives 517,570 usable establishment coordinates; the June 2017 dump only 4,308
  (334,079 rows without a coordinate).
- `03_municipios.py`: the 2022 localities file lists each of the 26 state capitals twice ("Capital Estadual" and
  "Sede Municipal") at the same point; the reader now keeps one row (capital True) and still stops on a code at two
  different points.
- `03_municipios.py`, second fix of the real run: in the SIDRA API response of table 9923 (Census 2022, "Situacao do
  domicilio") the class Total is 6795 (Urbana 1, Rural 2), not 0 as the reader assumed; the codes are now constants
  (CLASSE_TOTAL, CLASSE_URBANA). Dry run on the real files: 5,571 municipalities (5,570 seats plus Fernando de
  Noronha, 2605459, which the DATASUS territorial base lists without a seat), 27 capitals, IDHM empty for 3
  municipalities installed after 2010 without a documented origin (1504752, 2206720, 5006275).

## 03/12/2026: the OSS list (`data/oss/`) and the OSS checks (`code/02_hospitais.py`)

- Research: round 1, six parallel searches by region (192 rows); round 2, three searches on dates and gaps plus the
  City of Rio de Janeiro read in the author's browser (the SMS-Rio CTGOS pages list each hospital's contratos de
  gestao, OS and aditivos; the city's site refuses the cloud). Consolidated 231 rows; CNES codes from the sources
  (53), by name and municipality in the CNES dumps of June 2025 and June 2017 (131, reviewed), by hand (35); 13
  unresolved and left out. Author's decisions (03/12/2026): termos de colaboracao with OSCs that succeed a contrato
  de gestao count as OSS (instrument recorded; a check keeps contratos only); the strict date rule is the main one,
  with the doubtful-months and the continuous-management checks; the list goes ahead with its gaps (data/oss/README.md).
- Goias: eight state hospitals passed from contratos de gestao to termos de colaboracao in 2024-2025 (end dates from
  the round-2 research); their termo periods run to the end of the window on the SES-GO list of current OSS/OSC
  partnerships.
- City of Rio de Janeiro: Pedro II (BIOTECH 2012, SPDM 2015-2022; the contrato de gestao 002/2016 closed in
  02/2022 with a transition to Termo de Colaboracao 207/2021, SPDM), Maria Amelia Buarque de Hollanda (2012-2025),
  Evandro Freire (2012-2021), Albert Schweitzer (2016-2020), Rocha Faria (2016), Ronaldo Gazolla (2015-2018) and
  Mariska Ribeiro (2012-2022, the last aditivo runs to 06/01/2022). Several later passed to RioSaude, a public
  company (not OSS).
- Result: 177 strict intervals for 163 hospitals; 42 hospitals only in the doubtful list (34 without date, 8 with
  news only). Code: `oss_hospitais.csv` has the new columns (`valida_oss`), `oss_duvidosos.csv` is read by
  `le_duvidosos`, and `classifica` adds `oss_instrumento`, `oss_continuo` and `oss_duvida` to
  `hospitais_mes.csv.gz` (`zonas_oss`); the type (`tipo`) follows the strict windows. Tests: test_oss_validation,
  test_le_oss_rejects_bad_file, test_oss_check_flags.

## 03/12/2026: first stage and power on real data (no outcome read)

- Run: code at commit 2926386, in the cloud on the staged base, hospitais_mes, distancias and municipios files (no
  desfechos file staged). `06_amostra.py`: 13,463,209 four-condition rows read (processing years 2015-2026); population
  of admission years 2015-2025: 9,825,117 (dropped: under 18, 2,551,488; elective, 583,059; admission year outside
  2015-2025, 503,544; missing age, 1); IV samples (three-type and two-type): 9,804,844 (out: residence outside the
  municipality table 19,557; municipality without coordinates 101; missing municipal covariate 615). TPDISEC fill
  rate of the valid DIAGSEC1-9 diagnoses: 100% every year, 22-30% acquired, so by the author's decision 3 the main
  specification uses `charlson_pre`. Peak memory 885 MB.
- `07_primeiro_estagio.py` (`results/07_primeiro_estagio.csv`, `results/07_exclusoes.csv`): main specification,
  pooled sample (2015-2019, 2022-2025; 8,308,054 admissions, 5,566 residence municipalities): Wald-type conditional
  F 125.9 (nonprofit), 139.7 (for-profit), 74.8 (OSS); score form 429.3, 111.9, 88.7. Every specification and
  condition is above 10 (smallest: OSS, regiao_saude_ano pooled, 11.6). Under the registered rule path 2 (IV) is the
  main design, and by the author's decision 1 OSS stays a third endogenous type. Own-instrument first-stage
  coefficients are positive (per km of relative distance: nonprofit 0.00187, for-profit 0.00045, OSS 0.00014; all
  p < 1e-18). Peak memory 2,976 MB.
- `08_poder.py` (`results/08_poder.csv`): minimum detectable effects (percentage points, 80% power, pooled sample).
  Path 2, alpha 0.025 (Holm, first step), baseline 8-20%: rho = 0, nonprofit 0.26-0.38, for-profit 0.79-1.17, OSS
  1.75-2.59; rho = 0.01 (intra-municipality correlation of the outcome), nonprofit 1.43-2.11, for-profit 4.74-6.99,
  OSS 14.9-21.9. Path 1 (risk adjustment): 0.09-0.25 for all contrasts (municipality fixed effects absorb rho). The
  power of path 2 depends strongly on rho, which no outcome was read to estimate; the plan reports both.

## 03/12/2026: pre-analysis plan (`pap/pap.tex`, `pap/refs.bib`, `pap/refs_verificacao.csv`)

Written after the first stage and power on real data (entry above) and before any outcome is read; the plan is
deposited on Zenodo by the author after review (DOI to come). It records the author's decisions 1-7 (OSS in the IV,
weak-instrument rule, Charlson rule, OSS list from official documents, termos de colaboracao, strict OSS dates with two
checks, the list with its gaps), each rule stated before its result, and fixes the following, ruled by the controller
on 03/12/2026 and shown to the author with the draft:

- R1 Outcomes. Primary: death in hospital, `MORTE` = 1. Secondary: transfer out, `COBRANCA` = 31 ("Transferencia para
  outro estabelecimento", TAB_SIH SAIDAPERM.CNV, read 03/12/2026); length of stay, `DIAS_PERM` (days), over all
  admissions of the sample, read with death, never on survivors.
- R2 Secondary outcomes: path 2, pooled, the two primary contrasts, Holm across the two within each outcome.
- R3 OSS against public: exploratory, clustered t, no multiplicity adjustment, with the power caveat.
- R4 Per condition: for each primary contrast a family of four, Holm within it; secondary.
- R5 Holm on the two primary contrasts at a family-wise 5% (first step 2.5%).
- R6 WRE check on the two primary contrasts: B = 9,999, Rademacher weights by residence municipality, null imposed,
  2SLS t (Davidson and MacKinnon 2010; Roodman et al. 2019); if WRE and clustered t fall on different sides of the Holm
  threshold, both are reported; the registered inference stays the clustered t.
- R7 Checks (final list): covid years; health region x year; capitals excluded; capable minimum 6 and 24; death or
  transfer; elective admissions included; Charlson of all secondary diagnoses; two-type design; the OSS checks of
  decisions 5 and 6 (contratos only, doubtful months out, continuous management); own-municipality admissions on path
  1 only. The spec's "patients transferred in excluded" is dropped: the public SIH files have no source-of-admission
  field and no patient identifier.
- R8 Path 1: the specification of `code/08_poder.py` (municipality and month-of-admission effects, patient groups,
  clustered by residence municipality), reported beside path 2 for every contrast.
- R9 Resources: descriptive; inputs of `code/09_recursos.py` (not yet run) and, in Phase 2, admissions, survivors,
  patient-days and value paid per hospital and year from the RD files of all diagnoses; hours apportioned by the SUS
  share of beds; case-mix controls; check with SUS share >= 90%.
- R10 Theory with rival predictions (Hansmann; Glaeser and Shleifer; Hart, Shleifer and Vishny; Duggan; Eggleston et
  al.; Jones), Brazilian evidence (Martins et al. 2004; Machado et al. 2016; Cordeiro and Martins 2018), OSS
  evaluations (Coube, Fontes and Rocha; IEPS note 39), design precedent (McClellan et al. 1994) and what 2SLS
  identifies with three types (Kirkeboen et al. 2016).
- R11 Exclusion restriction stated plainly; `d_qualquer` aimed at travel time; estimates local.
- R12 Power: the pooled table of `results/08_poder.csv` at alpha 0.025, base rates 8-20%, rho 0 and 0.01, path 2
  (three and two types) and path 1, with the plain-words reading of rho.

**Choices made while writing the plan** (not settled by the spec, the decisions or R1-R12; listed for the author):
1. Rule 2 is applied in the design chosen by Rule 1 (the OSS rule first, then the F of the private types). The real
   F make the order immaterial.
2. Path 1 keeps admissions whose residence code is not blank but is not a municipality, as their own group of the
   municipality effects (5,588 groups), as `08_poder.py` did (open in the power entry of 30/11/2026).
3. OSS check (a), contratos only: months under a termo de colaboracao take the hospital's CNES type, as months outside
   a window do under the strict rule. Check (b): doubtful months (`oss_duvida`) are treated as an undefined type, so
   their admissions leave the sample and, by the majority-of-months rule of `04_distancias.py`, a hospital doubtful in
   most months of a year is not a candidate for that year's distances. In (a), (b) and (c) types, distances,
   instruments and sample are rebuilt (Phase 2 code; `06_amostra.py` does not read the OSS flags yet).
4. Checks 1-9 are reported on path 2 for the primary and OSS contrasts (pooled), with their first-stage F where the
   instruments or sample change; a check with F below 10 is reported as weak and does not change the main design.
5. Path 1 estimates have clustered intervals and unadjusted p-values and decide no hypothesis; Holm-adjusted p-values
   are reported for the families; each estimate is shown beside the mean outcome in public hospitals.
6. The WRE follows Roodman et al. (2019, CREATES working-paper version read 03/12/2026): the null fit by restricted
   LIML (efficient first stages), restricted structural and first-stage residuals multiplied by the same Rademacher
   weight per municipality, 2SLS clustered t on each sample, and the equal-tailed p-value, which they recommend for IV
   (bias toward OLS makes the distribution asymmetric). Their WRE allows several endogenous regressors.
7. Resources: the spec's "horas divididas pela fatia SUS dos leitos" is written as an apportioning (hours attributed
   to SUS patients = hours x SUS share of beds), the only reading under which a private hospital's non-SUS staff time
   is removed. SUS beds per admission and per survivor are added (spec, section 2). Hospital-year type = type held in
   most months (as for distances); weights = SUS admissions; standard errors clustered by hospital; value paid in
   nominal reais (state x year effects absorb the price level).
8. The plan lists, among what the author had seen, the scripts' printed reports (including the median distances by
   type, year and condition printed by `04_distancias.py`), to disclose more rather than less.

**References.** Every DOI was checked in OpenAlex and Crossref on 03/12/2026 (`pap/refs_verificacao.csv`). Holm
(1979) has no working DOI (10.2307/4615733 returns 404 at doi.org; cited by its JSTOR stable URL). The study the design
cites as "Coube and Rocha (2025)" is Coube, Fontes and Rocha, "Public Services Under Private Management" (2025 working
paper; Quarterly Journal of Economics 141(3), 2026), cited in its published form; IEPS technical note 39 (2025) is by
the same authors and was checked on the IEPS site (not in OpenAlex or Crossref). McClellan, McNeil and Newhouse (1994):
OpenAlex and Crossref list only the first author; the three authors come from PubMed 8078163. The numbers quoted from
Martins et al. (2004), Machado et al. (2016) and Cordeiro and Martins (2018) were read in their abstracts or full texts
(Europe PMC).

**Number check.** A script (outside the repository) compared every number of the plan that comes from
`results/07_exclusoes.csv`, `results/07_primeiro_estagio.csv` and `results/08_poder.csv` with the files (44
comparisons, all equal); the others were checked by hand against this file and `data/oss/README.md`.

**Review fixes (03/12/2026, controller's rulings on the plan review).** The plan now reports the whole 3×3 matrix of
own and cross first-stage coefficients (main, pooled; Table 3) and reads it for the next-best condition of Kirkeboen et
al.: the compliers of the nonprofit and for-profit instruments come mostly from public hospitals (the fall in public use
is 87% and 91% of the own effect), the OSS instrument draws mostly from nonprofit hospitals (88%), and z_lucrativo
raising OSS use (p = 0.005) is hard to reconcile with monotonicity; an interpretation rule says the OSS 2SLS coefficient
is not read as OSS against public (path 1 gives that contrast, risk-adjusted). The admission margin is named under
independence and registered as Check 12, a diagnostic that reads no outcome (Phase 2 code, run before any outcome is
read): admissions per 1,000 residents by residence municipality, condition and year regressed on the three
instruments with the municipal controls and state × year effects, each cell weighted by its population, clustered by
municipality, one regression per condition; a coefficient significant at 5% marks that condition's IV estimates as
possibly including selection at admission, nothing is dropped, and if any condition is flagged the pooled H1/H2
estimates are reported again without it, as a check beside the registered (primary) ones. Check 11 uses the four-character diagnosis (`diag4`) in both paths (Phase 2 code; the main
specification keeps `diag3`, with which the registered first stage was computed). Cordeiro and Martins (2018) are
reported with both measures. The equal-tailed WRE p-value is kept (Roodman et al. recommend it for IV); the WRE is Phase
2 code tested on simulated outcomes. Hours × SUS share is kept, with a plain example; the controller raises it with the
author. Rule dates cite commits of the public repository, all of 30/11 (checked by the controller with git show): d546d0e
(code/04_distancias.py) and 42d917e (notes) for Rule 1, 42d917e for Rule 2, a921b78 (code/06_amostra.py docstring) for
the 80% branch of Rule 3; the "otherwise none" branch of Rule 3 was the author's decision of 30/11, first written in the
repository on 3/12. Under the OSS instrument the implied public coefficient is also positive (+0.0022 points per km,
about 15% of the own effect, untested), stated as a second sign hard to reconcile with monotonicity. Missing or invalid
outcomes are dropped from that outcome's estimates and counted; `DIAS_PERM` is not trimmed. Smaller wording fixes
follow the review; `refs_verificacao.csv` gains a final `nota` column for the verification notes.

On 3 December 2026 the author approved the plan's choices (rulings R1-R12 and the checks added after review) and
confirmed that hours attributed to SUS patients are the hospital's hours times the SUS share of its beds.

## 03/12/2026: Phase 2 plan; resource inputs from the CNES (no outcome read)

- Phase 2 plan: `docs/superpowers/plans/2026-12-03-artigo3-fase2-plan.md`, approved by the author on 3 December 2026,
  after the deposit of the pre-analysis plan (doi:10.5281/zenodo.24786877, tag `pap-v1.0`). Outcomes are opened only
  at its last task, after the author's go-ahead.
- Unit of `HORAHOSP`. IT CNES 1706 calls it "Carga horária HOSPITALAR" with no unit. The CNES registration forms
  label the three workload fields (ambulatorial, hospitalar, outros) "Carga Horária Semanal":
  - instructions for CNES Ficha 25, Prefeitura de Campinas, updated January 2024, p. 5,
    <https://saude.campinas.sp.gov.br/saude/cnes/fichas/cnes_integral/CNES_preench_ficha_25.pdf>;
  - instructions for CNES Ficha 21, Prefeitura de Manaus (SEMSA), item 34.4.6, which also caps the total at 168
    hours per week, <https://www.manaus.am.gov.br/semsa/wp-content/uploads/sites/8/2023/01/INSTRUCOES-DE-PREENCHIMENTO.pdf>;
  - the indicator sheet F1 of CIGETS/UFG with SGTES/Ministério da Saúde (February 2025), p. 5, which reads `HORA_AMB`,
    `HORAHOSP` and `HORAOUTR` of the CNES-PF files as weekly hours worked,
    <https://files.cercomp.ufg.br/weby/up/1294/o/F1_-_Carga_hor%C3%A1ria_m%C3%A9dia_de_profissionais_de_sa%C3%BAde.pdf>.
  No Ministry regulation that defines the field was found. The hours are read as weekly hours of each June snapshot
  and enter the resource ratios as recorded (the unit does not affect comparisons across types, plan Section 10).
- Run of `code/09_recursos.py` on the author's computer, the code of tag `pap-v1.0` (unchanged since 42d917e), in
  three calls: 297 parts (27 states x 11 years), no file missing; `data/derived/recursos.csv.gz`, 92,896
  establishment-years with beds. By year: establishments with beds 7,852 (2015) to 9,077 (2025); beds 491,957 to
  554,180 and SUS beds 328,653 to 377,981 (lowest and highest years); establishments with beds and no hospital hours
  of physicians 1,060 (2015) to 1,735 (2025). These are all establishments with beds; the resource comparison keeps
  the hospitals with admissions of the analysis population (plan Section 10).

## 03/12/2026: sample variants of the checks (`code/02_hospitais.py`, `code/04_distancias.py`, `code/06_amostra.py`; no outcome read)

Written before the code runs on real data (Phase 2 plan, Task 2); tests on synthetic files only. The checks are those
of the plan's Section 9: Check 4 (capable-hospital minimum of 6 and 24), Check 6 (elective admissions included) and
Check 9 (OSS definitions), each with its own distances (where they change) and sample, built by the Phase 1 scripts
with new options, never by copies of them.

- **Types under the OSS definitions** (`02_hospitais.VARIANTES`, `tipo_variante`), from the columns of
  `hospitais_mes.csv.gz` (controller's rulings of 03/12/2026): `principal` keeps `tipo` (strict windows);
  `so_contratos` (a) gives a month whose `oss_instrumento` is `termo_colaboracao` the CNES type
  `tipo_hospital(nat_jur, oss=False)`, from `nat_jur` as written, read as text by both 04 and 06 (the file does not
  keep `NATUREZA`; NATUREZA is blank from 2016, before the termos). The runs print the hospital-months that change
  type, before and after: under so_contratos a termo month should move from `oss` to `publico` or `filantropico`, and
  a line `oss -> indefinido` is not expected; it is a fault to find before the run is used, not a rare case to
  accept; `sem_duvida` (b)
  makes every month with `oss_duvida` S `indefinido` (under the strict rule these months are not OSS, so the check
  removes the ambiguous months); `continuo` (c) makes every month with `oss_continuo` S `oss`, whatever its strict
  type. Each check reads only its own flag: a month after an end known only from evidence is both continuous and
  doubtful, so it is OSS under (c) and undefined under (b). A flag value that `--classificar` does not write stops
  the run.
- **Distances** (`04_distancias.py --variante V`, default `principal`): the types of V replace `tipo` before the
  year rule (the type held in most months; ties to the latest month), so under (b) a hospital doubtful in most months
  of a year is `indefinido` that year and not a candidate. Writes `distancias_<V>.csv.gz`, never the main file;
  `--minimo N` keeps writing `distancias_minimo<N>.csv.gz`. One check per run: `--variante` with a `--minimo` other
  than 12 raises. The file names come from `arquivo_saida`, which 06 also uses.
- **Samples** (`06_amostra.py`): `--variante V` (types of V and `distancias_<V>.csv.gz`), `--minimo N`
  (`distancias_minimo<N>.csv.gz`, main types) or `--com-eletivas` (main types and distances, since capable hospitals
  are counted on urgent admissions; `populacao` gets `car_int_eletivo=()`, so no admission is elective and the
  `eletiva` filter, and its row of the exclusions, are left out). At most one option per run (ValueError);
  `--minimo 12` is the main sample, as in 04. Outputs `data/derived/amostra_<rotulo>.csv.gz` and
  `results/07_exclusoes_<rotulo>.csv` (`rotulo`: `so_contratos`, `sem_duvida`, `continuo`, `minimo6`, `minimo24`,
  `com_eletivas`); parts in `data/derived/amostra_partes_<rotulo>/<run>/`, a folder per label, because a run removes
  the folders of other runs inside its own parts folder (the main run, `amostra_partes/`, never removes a variant's
  parts, nor the other way round). A missing distances file stops the run and names the 04 option to run first. The
  run's fingerprint now includes `code/02_hospitais.py` (`tipo_variante`), so the first main run after this change
  rebuilds its parts, with the same outputs.
- **Main outputs unchanged.** With no option 04 and 06 write the Phase 1 outputs. Checked on the synthetic files of
  the existing tests, with the code at fa93eea and after the change (04: the inputs of
  `test_main_pads_cnes_filters_years_and_suffixes_minimo` and the `mundo` world of `tests/test_amostra.py` with
  hospital coordinates and random volumes, main and `--minimo 20`; 06: `mundo(semente=5)` as the end-to-end test
  writes it): the same SHA-256 for every file's uncompressed content, for `07_exclusoes.csv`, and for the compressed
  bytes once the temporary name that gzip records in its header (`<file>.tmp<pid>`, different in every process) is
  set aside; on Python 3.13 with pandas 3.0.5 and on Python 3.10 with pandas 2.3.3.
- pandas 2.3.3 does not copy the array a Series is built from (pandas 3 does): `tipo_variante` copies the type
  column, without which a variant changed the caller's frame and the printed counts were zero (caught by
  `test_tipo_variante` on pandas 2.3.3).
- Tests: `test_tipo_variante` (tests/test_hospitais.py), `test_distancias_variante_file` (tests/test_distancias.py),
  `test_amostra_variants` (tests/test_amostra.py; also checks that the variant runs leave the main outputs and parts
  as they were and read no sealed file).
- Not run on real data: the controller runs 04 and 06 with each option after review and records the exclusion counts
  and sample sizes here.
- Review fix (03/12/2026, before any run): 04 read `hospitais_mes` without forcing `nat_jur` to text. One blank
  `nat_jur` in the file (written where the NATUREZA fallback applied) makes pandas read the column as numbers, so
  `1023` became `1023.0`, not a valid code, and under so_contratos every termo month became `indefinido` in the
  distances (its hospital no candidate) while 06, which reads text, gave the same months their CNES type. 04 now
  reads `nat_jur` as text (the main outputs do not use it and are unchanged); test
  `test_distancias_so_contratos_blank_natjur`.

## 03/12/2026: admission margin (`code/10_margem.py`; PAP Check 12, no outcome read)

- Admissions of the population per 1,000 residents by municipality, condition and main year (2015-2019, 2022-2025),
  on every cell of the distance table (zero where no admission; every row of `amostra.csv.gz` counts, inside the IV
  sample or not), regressed per condition on the three instruments with `d_qualquer`, `log_populacao`,
  `urbanizacao`, `idhm`, absorbed `uf_ano`, weights = the year's population, clustered by municipality
  (`comum.regressao` with `pesos`). p from t with G-1 degrees of freedom (`05_estimadores._tabela`); `sinalizado` is
  p < 0.05. A cell with a missing instrument, control or population is left out (and singletons of `uf_ano`);
  `n_celulas` is the cells used; `celulas_total`, `celulas_sem_dado` and `singletons` count the cells of the
  condition, those left out for missing data and those left out as singletons (total = used + the two others).
- Tests: `tests/test_margem.py` (zero-filled cells, slope recovery and flags, population weights, missing cells,
  p-value, file). Not run on real data: the controller runs it and records cells and flags here.

## 03/12/2026: registered estimates (`code/especificacoes.py`; PAP Sections 7-9, no data read)

- Library module (not numbered): `estimativas(sinalizadas=())` lists every registered estimate group and
  `familias()` the Holm families; `aplica_filtro(df, filtro)` applies `sem_capitais` (`capital` False) and
  `proprio_municipio` (`munic_mov == munic_res`). Path 2 takes controls and fixed effects from
  `07_primeiro_estagio` (`CONTROLES`, `fes`), path 1 from `08_poder.FES_AJUSTE`. Years 2015-2019 and 2022-2025,
  except `c1_com_covid` (2015-2025).
- Table (outcomes `morte` and sample `conjunta` unless stated): `principal` (iv; the four outcomes incl.
  `morte_ou_transferencia` = Check 5; pooled + four conditions); `ajuste` (path 1; same); `c1_com_covid`;
  `c2_regiao_saude_ano` (`regiao_ano` for `uf_ano`); `c3_sem_capitais`; `c4_minimo6`, `c4_minimo24`
  (`amostra_minimo6/24`); `c6_com_eletivas`; `c7_charlson_todos` (`charlson_todos_cat` for `charlson_pre_cat`);
  `c8_dois_tipos` (iv_2tipos, `amostra_iv2`); `c9a_so_contratos`, `c9b_sem_duvida`, `c9c_continuo`
  (`amostra_<rotulo>`); `c10_proprio_municipio` (ajuste); `c11_diag4` (iv and ajuste, `diag4` for `diag3`);
  `c12_sem_sinalizadas` (iv, only if `results/10_margem.csv` flags a condition; `exclui_condicoes` lists them;
  ValueError if all four are flagged).
- Holm families: `primaria` (principal, morte, conjunta; filantropico, lucrativo); `condicao_filantropico` and
  `condicao_lucrativo` (principal, morte, the four conditions); `transferencia` and `dias` (principal, conjunta,
  the two private types). Other rows have no family. Tests: `tests/test_especificacoes.py`.
- Fix round (03/12/2026, review of the entry above). Ruling: the PAP wins over the plan's table, so `principal`
  and `ajuste` carry only the registered cells, key `celulas` (list of (outcome, sample)): `morte` x (pooled + four
  conditions), and `transferencia`, `dias`, `morte_ou_transferencia` x pooled only: 8 cells each; every check has
  `(('morte', 'conjunta'),)`. `familia` is gone from the entries (`familias()`, no argument, is the only source);
  every entry has `exclui_condicoes` (empty except c12); `seleciona(df, entrada, amostra)` applies years, flag,
  filter, excluded conditions and sample. `proprio_municipio` compares the two municipality columns as text (they
  are categories with different sets in `le_amostra`; a missing value is False); `sem_capitais` keeps rows with a
  missing `capital`. Fixed-effect lists are copied, not shared with 07/08.

## 03/12/2026: wild bootstrap check (`code/wre.py`; PAP Section 8, no data read)

- `wre(P, j, B=9999, semente=20261203)` on the dict of `comum.prepara(..., com_codigos=True)`: the restricted
  efficient wild cluster bootstrap (Davidson and MacKinnon 2010; Roodman et al. 2019) of the 2SLS t of endogenous
  column j, null beta_j = 0. Restricted LIML of y on the other types (kappa = smallest eigenvalue of
  (Y'M_Z Y)^-1 Y'Y, Y = [y X_-j], W partialled out); efficient first stage (the Z coefficients of X on [Z u~]); one
  Rademacher weight per residence municipality and replication, on both residuals; t* is the registered statistic
  of each bootstrap sample: the clustered 2SLS t of `comum.mqo2e` (factor with K = p + m) after the fixed effects are
  absorbed from y*, X* again, with W in the regression; p = 2 min(share of t* <= t, share of t* >= t), capped at 1.
  Returns t (mqo2e's t), p, B; a t or t* that is not finite raises (it would otherwise bias p down).
- Bootstrap outcome: y* = X*_-j beta~ + u~ v_g, with the bootstrap X* = Z Pi~ + v~ v_g, as in Roodman et al.'s
  implementation (WildBootTests.jl), not the data's X_-j (the plan's step 3 writes X_-j beta~; the controller ruled
  for this form). With the data's X_-j the bootstrap structural error is u~ v_g + v~_-j beta~ (1 - v_g) and the null
  does not hold in the bootstrap when the other types have effects: on the test panel with effects (0, 2, 2) and
  (0, 5, -5), that version rejected a true null at 5% in 8.4% and 13.2% of 500 replications, this one in 5.8% and
  5.8% (both measured before the fix below; the exact version: 6.3% in the 300 replications of
  `test_size_other_types_with_effects`, effects (0, 5, -5)).
- Each replication is computed from cluster sums formed once (Z_g'Z_g, Z_g'[y X]_g, F'F, F_g'[y X Z]_g with F = the
  dummies of every fixed-effect level and W), O(G (k + q)(1 + p) + G k q) with q the columns of F. The weights come
  from one `default_rng(semente)` per call, drawn in blocks; neither they nor t* depend on the block size (each t* is
  computed alone, with the same array shapes). Checked on OpenBLAS 0.3.34 (Haswell kernel; the review also checked
  G = 5,566 with blocks of 1 to 3,000); a BLAS whose matrix-vector product depends on memory alignment could make a
  t* differ by an ulp across block sizes.
- Review fix (03/12/2026, before any run): the first version partialled the fixed effects and W out once and used
  the bootstrap residual u* = y* - X* b* as it was. That is exact for t but not for t*: u~ v_g and v~ v_g are not
  orthogonal to fixed effects not nested in the municipalities (state x year, age band, sex, diag3, Charlson), so the
  registered estimator rerun on a bootstrap sample has the residual M_F u*. `wre` now subtracts
  Z_g'F_g (F'F)^+ F'u* in every cluster score (generalized inverse of F'F, columns scaled to unit length, eigenvalues
  below 1e-10 of the largest dropped), from cluster sums; `prepara` returns the fixed-effect codes with
  `com_codigos=True` (default outputs unchanged) and `wre` refuses a P without them. On the 200 toy draws of the size
  test, the first version's p was too small by 0.009 (filantropico) and 0.010 (lucrativo) on average (up to 0.06);
  rejection at 5%, first version against exact: 5.0% / 4.0% and 4.5% / 4.0%.
- Cost: synthetic panel of 8.3 million rows, 5,566 clusters nested in 27 states, fixed effects state x year (243
  levels), age band (16), sex, diag3 (30) and Charlson (4), four controls (q = 299), three types and instruments:
  50 s per call with B = 9,999 (6.5 s of row-level work, about 5 ms per replication), peak memory 2.2 GB including
  the 0.9 GB panel and codes.
- Tests (`tests/test_wre.py`): t* equal, to 2.8e-12, to those of the registered pipeline rerun from scratch on each
  bootstrap sample (`comum.prepara` on the frame with y*, X*, then `comum.mqo2e`), and the same p (2,000 rows, 60
  clusters, one of a single row and one without OSS, fixed effects state x year and age band not nested in the
  clusters; B = 199; also with one type); on that panel the first version's t* differ by up to 0.74; LIML against
  linearmodels' IVLIML; single-row cluster; determinism and block size; defaults and errors (no codes, non-finite
  t*); size at 5% with B = 199: on the toy map `MAPAS[0]`, zero effects, no hidden severity, 200 replications,
  4.0% (filantropico) and 4.0% (lucrativo), oss 5.0% (clustered t on the same draws: 6.5%, 3.5%, 6.0%); on the test
  panel with the other types' effects (5, -5), 300 replications, 6.3%.

## 03/12/2026: sample variants built on real data (no outcome read)

- Run in the cloud, code at 31a5253 (`04_distancias.py`, `06_amostra.py`), on the files of the Phase 1 run
  (`hospitais_mes`, `distancias`, `municipios` identical to the author's copies by byte; base files of 2015-2026;
  `volume_hospital.csv.gz` staged from the author's computer). The main distances recomputed from these inputs equal
  `distancias.csv.gz` (decompressed content).
- Distances (04): `so_contratos` changes 265 hospital-months (9 hospitals) from OSS to their CNES type;
  `sem_duvida` makes 10,994 hospital-months (169 hospitals) undefined (10,769 public, 225 nonprofit by the CNES), and
  2,333 hospital-year-conditions stop being candidates; `continuo` changes 4,498 hospital-months (115 hospitals) to
  OSS. Capable hospital-year-conditions: 90,674 at the minimum of 12 (main), 107,719 at 6, 70,718 at 24.
- Samples (06, `results/07_exclusoes_<rotulo>.csv`): `so_contratos`, `continuo`, `minimo6` and `minimo24` keep the
  main population (9,825,117) and IV sample (9,804,844), with their own types or distances; `sem_duvida` drops
  431,261 admissions in doubtful months (type undefined), leaving 9,393,856 and an IV sample of 9,373,606;
  `com_eletivas` keeps the elective admissions: population 10,372,394, IV sample 10,350,192.

## 03/12/2026: admission margin (Check 12) on real data (no outcome read)

- Run in the cloud, code at fd885d9 (`10_margem.py`), on the main sample of the Phase 1 run. 50,139 cells per
  condition (main years), 45 left out for a missing value, 9 singletons, 50,085 used, 5,565 municipalities.
- Flagged at 5% (`results/10_margem.csv`): stroke (`z_filantropico` +, `z_oss` −), heart failure (`z_lucrativo` +,
  `z_oss` −) and pneumonia (`z_filantropico` +, `z_lucrativo` +); AMI none. One standard deviation of a flagged
  instrument moves admissions per resident by 5-13% of the condition's mean (weighted means per 1,000 residents per
  year: AMI 0.61, stroke 1.04, heart failure 0.93, pneumonia 1.86); for AMI, every instrument moves it by under 2%.
- By plan Check 12, the IV estimates of stroke, heart failure and pneumonia are reported as possibly including
  selection at admission, and the pooled H1 and H2 estimates are reported again on AMI alone
  (`c12_sem_sinalizadas`), beside the registered pooled estimates, which stay primary.

## 03/12/2026: estimates on the outcomes (`code/11_estimacao.py`; PAP Sections 5, 7-9; tested on synthetic outcomes only)

Written before any outcome is read (Phase 2 plan, Task 6). The only script that opens `desfechos_<ano>`; it runs once,
at Task 9's gate. Tests (`tests/test_estimacao.py`) use synthetic files in temporary folders only; no outcome file
exists in this repository.

- **Flagged conditions** from `results/10_margem.csv` (any `sinalizado` True); the run stops before opening any
  outcome file if it is missing. On the real file (entry above) they are stroke, heart failure and pneumonia, so
  `c12_sem_sinalizadas` is the pooled contrasts on AMI alone.
- **Outcomes** (rulings of 03/12/2026), from the text of the files, stripped: `morte` 100 for MORTE '1' or '1.0', 0
  for '0' or '0.0', else missing; `transferencia` 100 for COBRANCA '31', 0 for any other two-digit code (all-digit
  values zero-padded to two characters, so ' 31' is 31 and '1' is 01), missing if blank, not all digits or longer;
  `dias` DIAS_PERM as a number, missing unless finite and >= 0, not trimmed; `morte_ou_transferencia` (Check 5) 100
  if either part is 100, 0 if both are 0, else missing. The plan's test list said the joint outcome is missing "if
  either part is"; the ruling differs only for an admission with one part 100 and the other invalid, which the ruling
  keeps (as 100). `11_desfechos.csv` also counts, as information, MORTE 1 with COBRANCA outside 41-43 (the death
  codes; this includes an invalid COBRANCA) and COBRANCA 41-43 with MORTE 0; MORTE stays the registered definition.
- **Join** by `id_aih` as int64: a value that is not 1-18 digits, an id repeated in the outcome files (within or
  across years) or in a sample file, or a missing outcome file, stops the run. An admission of the sample with no
  outcome row, or with an invalid value, is left out of that outcome only and counted: `perdidos` per estimate;
  `11_desfechos.csv` per processing year of the files (rows, valid, invalid) and per sample file and year of
  admission (admissions, valid, invalid, without an outcome row).
- **Estimates**: for each entry of `especificacoes.estimativas` and exactly its registered cells, the rows of
  `especificacoes.seleciona`; path 2 `05_estimadores.iv`, path 1 `05_estimadores.ajuste`, clustered by residence
  municipality. One row per type (three, two in `c8_dois_tipos`). `f_sw` (path 2): the Wald-form conditional F of
  the row's type, once per entry and sample, on the cell's rows before the outcome's missing rows are dropped (the
  first-stage sample: on the synthetic sample it equals `07_primeiro_estagio`'s F for principal, com_covid,
  regiao_saude_ano and principal_2tipos; with no missing outcome it is also the F of the estimation sample);
  `nota` 'F abaixo de 10' where it is below 10 (PAP Section 9). `media_publico`: mean outcome of the cell's admissions
  in public hospitals (`tipo` publico, also in the two-type design, where OSS joins the reference) with a valid
  outcome, before the estimator drops rows with a missing value or singletons (none in the main IV sample, PAP
  Section 4).
- **Holm** within each family of `especificacoes.familias()`; a member whose estimate failed enters with p = 1 (the
  family keeps its size) and its `nota` says so. **WRE** (`wre.wre`, B = 9,999, seed `wre.SEMENTE`) on the two
  primary rows only, from one `comum.prepara(..., com_codigos=True)`; its t equals the row's clustered t (test).
  `p_wre` is 0 when t lies outside the range of the B bootstrap t*. Whether the WRE p and the clustered p of a
  primary contrast fall on different sides of its Holm threshold (PAP Section 8) is read from the file at Task 9.
- **Failures**: any error of a cell (a variant sample with no OSS hospital, collinear instruments) gives its rows
  with empty estimates and the message in `nota`, and the run goes on; a MemoryError stops the run (it would not be
  retried by a rerun if recorded).
- **Parts**: one per (entry, sample), the WRE (`wre__B<B>.csv`) and the outcome counts, in
  `data/derived/estimacao_partes/<run>/`, `<run>` the fingerprint of the code (every file of `code/` the script
  imports, `CODIGO`), `results/10_margem.csv`, the sample files and the outcome files (`06_amostra.pasta_partes`); a
  rerun skips them and reads no file it does not need.
- **Memory**: the estimators need about 350 bytes per row of an estimate (`comum.prepara` and `mqo2e`) on top of
  what the script holds. A first version, which copied each cell's rows into a new frame, peaked at 1,933 MB on a
  synthetic sample of 2 million admissions (about 8.6 GB extrapolated to the real one). The script now holds each
  sample file once as a dict of arrays (codes int16 where they fit), gives the estimators a frame that shares those
  arrays, with the residence municipality masked (missing) outside the cell, so that `comum.prepara` keeps exactly
  the cell's rows (estimates, F and counts identical to those on a copy of the rows: test), drops the columns no
  later task uses, does the tasks of a sample from the fewest rows to the most, and the main sample last, releasing
  the outcomes after its join.
- **Synthetic runs** (scratch script, not committed: the toy world of `05_estimadores` with 5,566 municipalities, 27
  states, 2015-2025, the 15 three-character diagnoses, every sample variant a copy of the main sample; B = 9,999; this
  cloud machine, 2 CPUs): 1 million admissions, 222 s, peak 735 MB; 2 million, 366 s, peak 1,188 MB. The WRE takes
  about 43 s per type, whatever the size. Linear in the admissions, the real population (9.83 million; 10.37 million
  in the elective variant) would take about 4.7 GB at the peak (c1, all years, and the elective variant) and about 25
  minutes, plus the hashing and reading of the real files.
- Review fixes (03/12/2026, before any run; review of the entry above, Minor findings M2-M4, controller's ruling):
  - the run stops (RuntimeError) unless the WRE t of each primary contrast equals the row's coef/ep to 1e-6 relative
    (absolute below |t| = 1), checked before the bootstrap part is written and again when the results are assembled:
    the two are the clustered 2SLS t of the same sample by different routes, so a difference would mean the bootstrap
    ran on another sample than the registered estimate (on the synthetic files they agree to about 1e-10);
  - the fingerprint covers all 13 files of `code/` that importing the script loads (`00_download.py`, `01_sih.py`,
    `02_hospitais.py`, `04_distancias.py`, `05_estimadores.py`, `06_amostra.py`, `07_primeiro_estagio.py`,
    `08_poder.py`, `11_estimacao.py`, `comum.py`, `dbc.py`, `especificacoes.py`, `wre.py`); the first version left out
    `00_download.py` (the processing years of the outcome files), `02_hospitais.py`, `04_distancias.py` (the types of
    the two-type design of c8) and `dbc.py`. A test checks the list against a fresh import and that a change in
    `04_distancias.py` makes a new run folder;
  - an admission of a sample with no outcome row (base and desfechos files have the same rows, so a staging or
    pipeline error) prints a WARNING naming the sample file and the count, after its join and again at the end; the
    run goes on and the count is `sem_linha` in `11_desfechos.csv`. At Task 9, `sem_linha` must be 0 in every
    sample row of `11_desfechos.csv` before the results are committed.
  - Unchanged (M1): `media_publico` is taken before the estimator's own drops of rows with a missing value and
    singletons (a difference of at most about 0.001 points on the real samples, by the review's count).
- Not run on real data. Task 9 runs it once, after the author's go-ahead.

## 03/12/2026: SUS admissions, deaths, patient-days and value paid per hospital (`code/12_recursos_sih.py`; PAP Section 10; tested on synthetic files only)

Written before any outcome is read (Phase 2 plan, Task 7). The script reads the outcome fields `MORTE`, `DIAS_PERM` and
`VAL_TOT` of the raw RD files, so it runs on real data only at Task 9 (Step 3), on the author's computer, after the
author's go-ahead. Tests (`tests/test_recursos_sih.py`) use synthetic DBF files in temporary folders only.

- **Output** `data/derived/sih/recursos_sih.csv.gz`: `cnes, ano, internacoes, obitos, dias, valor`, one row per
  establishment and year of admission (2015-2025) with at least one SUS admission, all diagnoses and ages: the SIH
  side of the resource comparison (PAP Section 10: SUS admissions; survivors, `internacoes` minus `obitos`, in Task 8
  (**superseded**: `internacoes` minus `obitos_1`, entry "survivors from the deaths of the admissions" below);
  patient-days; value paid).
- **Input**: every RD file of `01_sih.esperados()` (3,726 files, processing months 01/2015 to 06/2026, so an
  admission of late 2025 billed in 2026 counts), read through `code/dbc.py`: only `N_AIH, IDENT, CNES, DT_INTER,
  MORTE, DIAS_PERM, VAL_TOT` are decoded; the competence is the file's (`AAAAMM` of its name).
- **Rules** (rulings of 03/12/2026):
  - an admission is an `IDENT` 1 record with an all-digit `N_AIH` (as in 01: a blank or non-digit number is dropped
    and counted);
  - within a file, an `N_AIH` that repeats is kept once by `01_sih.mantidos` (the later competence; among rows of one
    competence, the last). Every row of a file has the file's competence, so this keeps the last row of the id. The
    number removed is printed per part and in total;
  - **AIH numbers are not deduplicated across files**: Phase 1 found no AIH number repeated within or across
    processing years among the four-condition admissions (entry "real data, first steps" above). An admission billed
    in two files would be counted twice here;
  - `cnes`: an all-digit `CNES`, zero-padded to 7 characters (the form of `hospitais_mes.csv.gz` and
    `recursos.csv.gz`); any other value, blank included, is dropped and counted;
  - year of admission: `DT_INTER` read as a date `AAAAMMDD`, as `06_amostra.py` reads it for the analysis
    population; a value that is not a date is dropped and counted, and years outside 2015-2025 are left out and
    counted;
  - `obitos`: `MORTE` '1'; any other value is not a death (`11_estimacao.py` also accepts '1.0', which the
    one-character numeric field of the RD files cannot hold);
  - `dias` and `valor`: `DIAS_PERM` and `VAL_TOT` as numbers; a value that is not a finite number (blank included)
    counts as 0, and the count per field is printed per part and in total. `valor` is summed in whole cents (exact)
    and written in reais with two decimals; `dias` is rounded to whole days after summing (the field holds whole
    days);
  - the run prints the rows read, the rows dropped by each rule, the admissions counted and the non-numeric values,
    per part and in total, and the admissions by year of admission; it prints no sum of deaths, days or value.
- **Parts and calls**: one part per RD file, `data/derived/sih/recursos_sih_partes/<run>/RD{UF}{AA}{MM}.csv.gz` (its
  sums by hospital and year) with `RD{UF}{AA}{MM}.json` (its counts) written first; the `.csv.gz` is renamed last, so a
  part counts as done only when it exists, and a cut call leaves only temporary files, removed by the next call (01's
  rule). `<run>` is the SHA-256 fingerprint of the files of `code/` that importing the script loads (`00_download.py`,
  `01_sih.py`, `12_recursos_sih.py`, `dbc.py`; a test checks the list in a fresh process); the folders of other runs
  are removed, as in `06_amostra.pasta_partes`, so a change in any of those files redoes every part. The raw files
  are not hashed (16 GB; `DATA_SHA256SUMS.txt` holds their checksums). Parts are done in the order of the download
  list within `--segundos` (default 90), judged from the longest part so far (01's rule). The output is assembled when
  every RD file of the list has its part, as the first step of a call or when 5 ms per part (`SEGUNDOS_POR_PARTE_JUNTA`,
  the allowance of `02_hospitais.py` for reading a part file) fits in the time left, and again when a part is newer
  than it. `--ufs` and `--anos` (processing years) choose the files read in a call. Exit 0 when the output is written
  or up to date, 2 when parts or the output are left; a missing RD file stops the run (`FileNotFoundError`) once the
  other parts are done. There is no `--aceitar-nao-publicados`: no RD file was reported missing on the server.
- **Reuse**: `01_sih.py` and `dbc.py` are unchanged. 12 uses `01_sih.esperados`, `IDENT_NORMAL`, `ANOS`, `PASTA`,
  `mantidos`, `grava_csv`, `_tmp` and `_limpa_temporarios`, and `dbc.compila_blast`, `dbc_para_dbf`, `nomes_dbf` and
  `le_dbf`. 01's `parte`, `feita` and `grava_parte` are tied to its `partes/` folder and its four files per part; 12
  follows their logic with its own two files rather than changing 01, which is in the fingerprints of 06, 07, 11 and
  12. `impressao` repeats the definition of `06_amostra.py`'s: importing `06_amostra.py` would load
  `02_hospitais.py`, `04_distancias.py` and scipy on the author's computer and put them in the fingerprint.
- **Time and memory** (cloud; a synthetic RD file of 200,000 records in a 113-field, 730-byte layout, 146 MB, the
  decompression replaced by a copy as in the Phase 1 measurement; median of three runs, each in its own process):
  - 12, one part: 0.95 s (read 0.5 s, sums 0.35 s; writing negligible), peak 273 MB, on Python 3.11 / pandas 2.3.3;
    0.96 s, 301 MB on Python 3.13 / pandas 3.0.5;
  - 01, the same file: 2.8 s to reduce and 0.86 s to write its four files, peak 353 MB (pandas 2.3.3); 3.0 s and
    0.75 s, 429 MB (pandas 3.0.5). A part of 12 takes about a quarter of 01's time, before the decompression, which
    is the same for both;
  - at that speed, about 140 million records (12 million a year) take about 11 minutes, plus the decompression and the
    opening of 3,726 files; the speed of the author's computer is not measured, and each part prints its time;
  - assembly of 3,726 synthetic parts (about 6,600 establishments, 72,831 hospital-years): 0.8-1.1 s to read and sum,
    0.4 s to write, peak 285-299 MB (pandas 2.3.3; 382-391 MB on pandas 3.0.5).
- Tests: sums per hospital and year over two states and three months (`IDENT` 5, 2014 and 2026 admissions out, a
  December 2025 admission billed in 2026 in, `MORTE` other than '1', non-numeric values, blank `CNES`, bad date, no
  AIH number, a short `CNES` padded, an empty file); within-file duplicates (the later competence, the last row,
  counted; the same id in another file counted again); resume with a fake clock (same bytes as one long call; the
  output deferred when it does not fit, written as the first step of the next call; a later call changes nothing); a
  cut call; a missing file and `--ufs`/`--anos`; the fingerprint. Run on Python 3.13 / pandas 3.0.5 and Python 3.11 /
  pandas 2.3.3, with `-W error`.
- Not run on real data. Task 9 runs it after the author's go-ahead.

## 03/12/2026: resource comparison by hospital type (`code/13_recursos.py`; PAP Section 10; tested on synthetic files only)

Written before any outcome is read (Phase 2 plan, Task 8). It reads outputs of earlier scripts only
(`recursos.csv.gz`, `recursos_sih.csv.gz`, `hospitais_mes.csv.gz`, `amostra.csv.gz`), so it runs once Task 7's output
exists. Descriptive: no test is registered, and the code treats the numbers the same way.

- **Measures** per hospital-year: SUS-attributed hours of each category (`horas_hosp_<categoria>` x `fatia_sus`; only
  the hospital hours are used) per 1,000 SUS admissions and per 1,000 survivors (`internacoes - obitos`;
  **superseded**: `internacoes - obitos_1`, entry "survivors from the deaths of the admissions" below); SUS beds the
  same two ways; `ocupacao` = `dias` / (`leitos_sus` x days of the year, 366 in leap years); `valor_medio` = `valor` /
  `internacoes`. A zero denominator gives NaN, and the run prints the count per measure.
- **Sample**: main years (2015-2019, 2022-2025), starting from the hospital-years of `recursos.csv.gz` with `leitos_exist` > 0 (PAP: "hospitals with beds"), then a SIH row with `internacoes` > 0, a defined type
  (`04_distancias.tipo_no_ano`, the type of most months) and at least one four-condition admission in
  `amostra.csv.gz`. Case mix from those admissions: share of iam, avc and ic (pneumonia omitted: the four shares sum to
  1 and the state x year effects absorb the constant), mean age, share of women, mean `charlson_pre`.
- **Regression** per measure: WLS on the three type dummies (public the reference) and the case mix, absorbed
  `uf` x year effects (`uf` of `recursos.csv.gz`), weights `internacoes`, clustered by hospital (`comum.regressao`);
  p and se from t with G-1 degrees of freedom (`05_estimadores._tabela`). Rows with a NaN measure leave that measure's
  regression. A type dummy absorbed or collinear gives NaN coefficient, se and p, not a failure.
- **Check**: the same regression with `fatia_sus` >= 0.9 (`amostra` `sus90`, against `todos`).
- **Output** `results/13_recursos.csv`: `medida, amostra, termo, coef, ep, p, n_hospital_anos, hospitais`. Besides the
  three type terms, one row per type with `termo` = `media_<tipo>`: the unadjusted mean of the measure weighted by
  admissions in `coef`, the other statistics NaN.
- Tests (`tests/test_recursos_analise.py`): hours apportioned (60% of 100 h per 1,000 admissions = 60), per survivor,
  occupancy (leap year), zero denominators counted, sample rules, the coefficients against WLS with dummies, the
  clusters and p, weighted means by hand, the 90% check and the output file.
- Not run on real data.
- **Fix round 1 (03/12/2026)**: the beds filter is `leitos_exist` > 0, not `leitos_sus` > 0. A hospital-year with SUS
  admissions and `leitos_sus` = 0 stays: `ocupacao` is NaN for it (counted); SUS beds per admission is 0 (the
  denominator is admissions, so it is defined); its attributed hours are 0 (`fatia_sus` = 0). `base()` returns the
  losses of each step (`sem_linha_sih`, `internacoes_zero`, `sem_tipo`, `tipo_indefinido`, `sem_amostra`, `sem_uf`),
  printed and written to `results/13_recursos_amostra.csv` (`passo, perdidos, restantes`).

## 03/12/2026: final review fixes (Phase 2; `code/11_estimacao.py`, `code/ensaio_desfechos.py`, `code/12_recursos_sih.py`, `code/13_recursos.py`; before any outcome is read)

Written before any run on outcomes and before 12 runs on real data. The final whole-branch review found no Critical
defect, two Important ones (I1, I2) and ten Minor ones; the controller's rulings decided each. Tests use synthetic
files in temporary folders only.

- **I1, the record of a run on the outcomes** (`11_estimacao.py`):
  - the folders of earlier runs under `data/derived/estimacao_partes/` are kept (its own `pasta_partes`; 06's removed
    them): every attempt keeps its parts;
  - `results/11_execucao.json`, the run record: the parts fingerprint and folder, B, `--teste`, the commit of the code
    (`git rev-parse HEAD`, 'unknown' outside git) and `git status` of `code/`, the md5 of every input file read
    (`10_margem.csv`, `07_primeiro_estagio.csv`, the seven sample files, the twelve outcome files), whether the
    outcomes are synthetic, the guard's F and n, start and end (local time with offset), Python, pandas and numpy
    versions and peak memory. The same record goes to `<run folder>/execucao_<start>.json` at the start (end empty)
    and at the end, so a cut attempt leaves one too;
  - an existing `results/11_estimativas.csv` stops the run before anything is read, unless `--sobrescrever`;
  - README step 11: the outcome run is logged with `tee -a` to `results/logs/11_<AAAAMMDD>.txt` (append, so a restart
    the same day keeps the earlier lines), committed with the results; `results/logs/*.txt` is not git-ignored
    (`git check-ignore` confirms).
- **I2, the guard and the rehearsal**:
  - before any outcome file is read, 11 builds the cell principal x conjunta (path 2, three types) from
    `amostra.csv.gz` and computes its first stage (`comum.prepara`, `05_estimadores._f_sw`, no outcome). The Wald F of
    each type must equal `results/07_primeiro_estagio.csv` (rows `principal`, `conjunta`, `f_sw`; 07's long layout) to
    1e-6 relative, and its first-stage n (the rows `comum.prepara` keeps) must equal 07's n; otherwise the run stops
    with a message naming the differences, before any estimate is written. The result is the part `guarda__07.csv`
    (a rerun of the same folder does not repeat it). When that cell is estimated its F and n are checked again,
    before its outcome regressions. The ruling asked for the check after the cell is estimated and before any other
    estimate is written; the main sample is estimated last (memory), so the check runs first on the first stage
    alone (it needs no outcome), and again at the cell. It costs one more read of the main sample's columns and one
    first stage (07 peaked at 2,976 MB on it), before the outcomes are held;
  - `results/07_primeiro_estagio.csv` joins the inputs of the fingerprint;
  - `code/ensaio_desfechos.py --raiz R [--semente S]` writes synthetic `desfechos_<ano>.csv.gz` with 01's columns and
    text formats, one row per `id_aih` of each `base_<ano>.csv.gz` of R, in order: MORTE '1' with probability 10%,
    else '0'; COBRANCA '41' for a death, else '31' with probability 3%, else '12'; DIAS_PERM Poisson(5); DT_SAIDA
    from DT_INTER; UTI days; VAL_TOT lognormal with two decimals (seeded by `default_rng([seed, year])`). It refuses
    (nothing written) where any file named `desfechos_*` exists under R, where its marker exists or a base file is
    missing, and prints a banner that the files are synthetic. Its marker
    `data/derived/sih/DESFECHOS_SINTETICOS.json` (written first, then with the md5 of each file) makes 11 print a
    REHEARSAL banner and record `desfechos_sinteticos` true, and stop before reading any outcome if a file differs
    from the one listed (real files staged into a rehearsal root). Cloud speed: 12 s and 909 MB for 1.2 million base
    rows, so about 2.5 minutes for the 13.5 million. Test: a rehearsal in miniature (synthetic world, base files with
    its ids, synthetic outcomes, 11 end to end).
- **M1**: `b_wre` (the B of the bootstrap) on the two primary rows of `11_estimativas.csv` and in the run record; a B
  other than 9,999 is refused unless `--teste` (the tests pass it).
- **M2**: right after the join of each sample file, if any admission has no outcome row (`sem_linha` > 0), the run
  writes that file's counts, prints them and stops, before any estimate of that file (it was a warning). Invalid
  values are still counted and dropped per outcome (PAP Section 5).
- **M3**: `nota` 'Check 12: admission margin flagged' on the path 2 rows of the conditions flagged by Check 12 (on the
  real `10_margem.csv`: stroke, heart failure, pneumonia), joined to any other note by '; '.
- **M4**: `wre_discorda` on the two primary rows: True when the WRE p and the clustered p fall on different sides of
  the row's Holm threshold, False when on the same side, empty when either is missing, and empty on every other row.
  The threshold comes from the two clustered p (a missing one counts as 1): 2.5% for the smaller (stable order among
  ties); 5% for the other if the smaller rejects, else 2.5%, since Holm stops there. A p below the threshold rejects
  (as `p < 0.05` elsewhere in the code). Nothing of PAP Section 8's comparison is left to reading.
- **M5**: `cobranca_fora_saidaperm` in `11_desfechos.csv`, on the `transferencia` rows: valid two-digit COBRANCA codes
  outside the SAIDAPERM.CNV list (11-19, 21-29, 31, 32, 41, 42, 43, 51, 61-67), per outcome file and year and per
  sample file and year, as information. The transfer rule is unchanged (31 is a transfer, any other two-digit code is
  not).
- **M6** (`12_recursos_sih.py`; written here before any run, by the controller's ruling): `internacoes` counts
  `IDENT` 1 records (admissions); `obitos`, `dias` and `valor` are summed over `IDENT` 1 and `IDENT` 5 records, every
  SUS AIH of the hospital, each in the year of its own DT_INTER (**superseded** for `IDENT` 5: the year of its
  competence, entry "long-stay records in the year of their competence" below). Reason: PAP Section 10 asks for the
  patient-days and the value paid of every SUS admission, and a long-stay continuation AIH carries its own days,
  value and closing outcome; leaving it out would understate occupancy, value per admission and deaths where long
  stays concentrate.
  A number repeated within a file is kept once within each IDENT (an `IDENT` 1 and an `IDENT` 5 record of one number
  both count); `IDENT` 3 and 4 are not read. A hospital-year with long-stay records only has `internacoes` 0 (13
  drops it at `internacoes_zero`). The counts per part and in total add the `IDENT` 5 records read and counted.
  Consequence: `valor_medio` is the value of all SUS AIHs over admissions, and survivors are admissions minus the
  deaths of all AIHs (**superseded**: minus the deaths of the admissions, `obitos_1`, entry "survivors from the
  deaths of the admissions" below).
- **M7**: README status (Phase 2 in progress), step 11 (rehearsal, `tee -a` log, run record, guards,
  `--sobrescrever`) and step 13 (in the cloud with `recursos.csv.gz` and `recursos_sih.csv.gz` staged; writes
  `13_recursos_amostra.csv`); Phase 2 plan, Task 9: Step 0 the rehearsal, the guards listed before the gate, Step 2
  the run record and the log, Step 3 `results/13_recursos_amostra.csv`; Task 7 notes the M6 rule.
- **M8**: `NOTA_F` = 'F below 10'.
- **M9**: in `c8_dois_tipos` (two-type design), `media_publico` is the mean over the design's reference group,
  public and OSS hospitals (`referencia`: the types whose dummy is not endogenous), and its rows say so in `nota`
  ('media_publico: mean over the reference group (publico and oss)'). Everywhere else it is public hospitals alone.
- **M10** (`13_recursos.py`): the first row of `13_recursos_amostra.csv`, `amostra_sem_recursos`, counts the
  hospital-years with four-condition admissions in `amostra.csv.gz` in the main years that have no row in
  `recursos.csv.gz` (`perdidos`) and those that have one (`restantes`); the steps after it start from
  `recursos.csv.gz` as before.
- Tests: `tests/test_estimacao.py` (run record, folders kept, no overwrite, B and `--teste`, the guard before the
  outcomes and at the estimate, its tolerance and 07's layout, the stop on `sem_linha`, the Check 12 note, Holm
  thresholds and `wre_discorda`, `b_wre`, the COBRANCA marks and counts, the c8 mean; the fixture now runs
  `07_primeiro_estagio.py` on the synthetic sample, and its world has every admission joined and a few codes
  outside SAIDAPERM.CNV), `tests/test_ensaio_desfechos.py` (new), `tests/test_recursos_sih.py` (long stays),
  `tests/test_recursos_analise.py` (the first step).

## 03/12/2026: rehearsal of the outcome run on synthetic outcomes (no real outcome read)

- Plan Task 9, Step 0. In a separate cloud root (`/home/claude/ens`, real folders and per-file hard links, no
  symbolic link), code at 83f3734: the six variant samples and the main sample of the real runs, the base files of
  2015-2026, and synthetic outcome files written by `code/ensaio_desfechos.py` keyed to the base ids (10% deaths,
  3% transfers, random draws; marker file `DESFECHOS_SINTETICOS.json`). No real outcome file exists in the cloud; the
  sealed files stay on the author's computer.
- `11_estimacao.py` ran end to end with B = 9,999: 92 rows (principal 24, path 1 24, each check 2-3), 11 notes
  (Check 12 on the stroke, heart failure and pneumonia rows of path 2; the c8 reference-group mean), no failed cell,
  no F below 10. The guard passed: the first stage of principal x pooled equals `results/07_primeiro_estagio.csv`
  (n 8,308,054; F 125.9494, 139.6524, 74.7920). Every sample joined with 0 admissions without an outcome row.
  Time 47 minutes; peak memory 4.9 GB (cloud machine of 7 GB). The WRE took 167 s.
- The rehearsal's estimates are of random outcomes and mean nothing; they were deleted after this entry.

## 03/12/2026: long-stay records in the year of their competence (`code/12_recursos_sih.py`; ruling before any resource number is seen)

- Reason. The first real call of `12_recursos_sih.py` on the author's computer showed that an `IDENT` 5 record (a
  long-stay continuation AIH) carries in `DT_INTER` the date of the patient's original admission, not of the period
  it bills: in `RDSP1506`, 6,603 of the 9,413 `IDENT` 5 records fell outside 2015-2025 by that date. Under the M6 rule
  (each record in the year of its own `DT_INTER`), long stays that began before 2015 dropped out entirely, and the
  later continuations of a stay piled onto its admission year instead of the years whose days and value they bill.
- Ruling (controller, 03/12/2026, before any resource number is seen): an `IDENT` 5 record is assigned to the year of
  its competence, the RD file's `AAAAMM` (already passed to `agrega` as `competencia`), and kept for competence years
  2015-2025, so a long-stay record in a file of 2026 is out. An `IDENT` 1 record keeps the year of its `DT_INTER`, as
  before. `DT_INTER` is not used for `IDENT` 5 records, so an invalid date there drops nothing.
- Counts: the drops are printed per `IDENT`, per part and in total: invalid dates (`IDENT` 1 only, `data_invalida`),
  and years outside the period for each `IDENT` (`fora_do_periodo_1` by date of admission, `fora_do_periodo_5` by
  competence; the part counts replace the single `fora_do_periodo`).
- Consequence for the output: `ano` is the year of admission for the admissions (`internacoes`, and the deaths, days
  and value of `IDENT` 1 records) and the year billed for the long-stay records. `internacoes` is unchanged. The code
  change makes a new run folder of parts (fingerprint), so the parts of the first real call are not reused and every
  RD file is read again.
- Tests (`tests/test_recursos_sih.py`): `test_long_stay_year_of_competence` (synthetic DBF files: an `IDENT` 5 record
  admitted in 2012, and one with an invalid date, in the 06/2016 file count in 2016; an `IDENT` 5 record in a 2026
  file is out and counted as `fora_do_periodo_5`; `IDENT` 1 records keep their `DT_INTER` year, 2015 billed in 2016
  and 2025 billed in 2026, and one of 2026 is out as `fora_do_periodo_1`; the printed drops per `IDENT`);
  `test_long_stay_records` updated to the rule.

## 03/12/2026: survivors from the deaths of the admissions (`code/12_recursos_sih.py`, `code/13_recursos.py`; ruling before any resource number is seen)

- Reason (scoped review of 12 and 13, a mismatch left by M6): `13_recursos.py` computed the survivors as
  `internacoes - obitos`, but since M6 `obitos` counts the deaths on `IDENT` 1 and `IDENT` 5 records while
  `internacoes` counts only `IDENT` 1 records. A death that closes a long stay was subtracted from admissions it is
  not one of, so survivors were understated, and they could turn negative (or zero, a measure left undefined) in
  hospital-years where long-stay closings are frequent, such as psychiatric and long-term care hospitals.
- Ruling (controller, 03/12/2026): `12_recursos_sih.py` also writes `obitos_1`, the deaths on `IDENT` 1 records
  (`MORTE` '1'), and `13_recursos.py` computes the survivors as `internacoes - obitos_1`. `obitos` (`IDENT` 1 and 5)
  stays in the output as information. The output columns are now `cnes, ano, internacoes, obitos, obitos_1, dias,
  valor`.
- `ano` (recorded in the docstrings of 12 and 13): the year of admission (`DT_INTER`) for `IDENT` 1 records, and the
  year billed, that of the competence, for `IDENT` 5 records (entry "long-stay records in the year of their
  competence" above). So `internacoes` and `obitos_1` are admissions of the year, while `obitos`, `dias` and `valor`
  also hold what long stays billed in the year.
- The change to 12 makes a new run folder of parts (fingerprint); its parts are made again.
- Tests: `tests/test_recursos_sih.py`, `test_deaths_of_admissions_apart` (a hospital-year with 2 admissions, one
  death among them, and three deaths on long-stay records: `obitos` 4, `obitos_1` 1), and `obitos_1` in every
  expected row; `tests/test_recursos_analise.py`, `test_per_survivor` (1,000 admissions, `obitos` 300, `obitos_1`
  100: 900 survivors) and `test_survivors_positive_when_long_stay_deaths_exceed_admissions` (100 admissions, `obitos`
  250, `obitos_1` 10: 90 survivors, every per-survivor measure positive).

## 04/12/2026: the registered estimates on the real outcomes (plan Task 9, Step 2)

- The author's go-ahead: 3 December 2026, in the conversation, after Tasks 1-8, the final review and the rehearsal.
- The twelve outcome files `desfechos_2015.csv.gz` to `desfechos_2026.csv.gz` were copied from the author's
  computer to the cloud run copy; the md5 of each copy equals that of the author's file (`results/11_execucao.json`
  holds them). No synthetic outcome file or marker was in the run copy (`desfechos_sinteticos: false`).
- Run: `code/11_estimacao.py`, code at 760da3b, B = 9,999, from 23:45 on 3 December to 00:32 on 4 December 2026
  (Brasília time), peak memory 5,155 MB; log `results/logs/11_20261203.txt`. The guard passed (the first stage of
  principal x pooled equals `results/07_primeiro_estagio.csv`: n 8,308,054; F 125.95, 139.65, 74.79). Every sample
  joined with 0 admissions without an outcome row; 0 invalid death, transfer or length-of-stay values; 122
  admissions with `MORTE` = 1 and `COBRANCA` outside 41-43 (information); 0 `COBRANCA` codes outside SAIDAPERM.CNV.
- Output: `results/11_estimativas.csv` (92 rows; no failed cell; no F below 10; notes: Check 12 on the stroke,
  heart failure and pneumonia rows of path 2, and the c8 reference-group mean), `results/11_desfechos.csv`,
  `results/11_execucao.json`. The WRE p-value and the clustered p-value of each primary contrast fall on the same
  side of its Holm threshold (`wre_discorda` False for both).
- Nothing in the code, the samples or the specifications was changed after the outcomes were read.

## 04/12/2026: resource denominators and the resource comparison on real data (plan Task 9, Step 3)

- `code/12_recursos_sih.py`, code at e1b8124 (rules of commits e4a7262 and f2ce9bd, decided before any resource
  number was seen), on the author's computer in nine calls: 3,726 parts, no file missing; 143,611,191 records,
  141,632,383 of `IDENT` 1 and 1,978,808 of `IDENT` 5; 28,319 duplicates removed within files; out of 2015-2025:
  7,202,905 `IDENT` 1 records by date of admission and 66,456 `IDENT` 5 records by competence; 1,884,033 long-stay
  records counted; no non-numeric `DIAS_PERM` or `VAL_TOT`. Output: 53,031 hospital-years, 6,137 hospitals,
  134,429,478 admissions of 2015-2025.
- `code/13_recursos.py` in the cloud, on `recursos.csv.gz` (Task 1) and `recursos_sih.csv.gz` staged from the
  author's computer: sample funnel in `results/13_recursos_amostra.csv` (75,673 establishment-years with beds in the
  main years; 32,764 without SUS admissions in the SIH, 64 with none, 7,983 without a four-condition admission of
  the sample; 90 hospital-years of the sample with no CNES bed row); 34,862 hospital-years of 4,750 hospitals
  (public 19,538, nonprofit 12,827, for-profit 2,009, OSS 488), 22,975 with at least 90% SUS beds. Measures with a
  zero denominator: occupancy 45, per-survivor measures 2. Output `results/13_recursos.csv` (140 rows). Descriptive;
  no test registered (plan Section 10).
