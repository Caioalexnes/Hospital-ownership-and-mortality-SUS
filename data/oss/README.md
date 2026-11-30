# OSS hospitals (`oss_hospitais.csv`)

Columns: `cnes, inicio, fim, oss_cnpj, fonte`. `cnes` has 7 digits; `inicio` and `fim` are months (AAAAMM; `inicio` is never blank, `fim` not before `inicio`; the file is validated on reading and a bad row stops the run), `fim` empty
means still in force; `oss_cnpj` is the CNPJ of the organizacao social (OSS) that manages the hospital; `fonte` names
the document (and page or table) that supports the row. One source per row; no row without a source.
A hospital listed here is labelled `oss` in `data/derived/hospitais_mes.csv.gz` for the months from `inicio` to `fim`,
whatever its legal nature in CNES (`code/02_hospitais.py`, `tipo_hospital`).

**Status (30/11/2026): the file has its header only.** No hospital has been entered, because no document read so far
gives hospital, OSS and period together with a CNES code. The list is shown to the author before it is used.

## Method

1. **Official lists.** (a) State and municipal lists of management contracts (contratos de gestao) with OSS, from
   the health secretariats' transparency pages (for example Sao Paulo, Goias, Bahia, Pernambuco, Ceara, Rio de
   Janeiro); each gives hospital name, OSS and contract dates, and the CNES code is found by name and municipality
   in CNES. (b) The Ministry of Health's 2026 publicizacao study, see below.
2. **CNES screen to check the lists.** `candidatos_oss(st)` in `code/02_hospitais.py` flags, in the ST files, units
   whose administrative sphere (`ESFERA_A`) is public (1 federal, 2 state, 3 municipal) and either (i) whose legal
   nature `NAT_JUR` is nonprofit (3xxx, for instance 3301 organizacao social) or (ii) whose maintainer CNPJ
   (`CNPJ_MAN`, first 8 digits) is the CNPJ root of a nonprofit establishment (`NAT_JUR` 3xxx) in the same file. It
   is a screen, not proof: a public hospital run by a philanthropic foundation under an agreement is also flagged,
   and an OSS hospital registered with a plain public code is not. It is run on the real ST files after they are
   downloaded; its output is compared with the official lists, hospital by hospital.
3. A hospital enters the CSV only when an official document says that an OSS manages it (source and period in the
   row); the CNES screen alone does not add rows.

## Ministry of Health study of 2026

`https://www.gov.br/saude/pt-br/centrais-de-conteudo/publicacoes/estudos-e-notas-informativas/2026/estudo-de-publicizacao.pdf`
(fetched on 30/11/2026). It is a *Estudo de Publicizacao* that justifies passing the support of the "Rede Nacional de
Hospitais e Servicos Inteligentes e Medicina de Alta Precisao" to an OSS (Decree 9.190/2017, Law 9.637/1998): axis 1,
14 intelligent ICUs; axis 2, the Instituto Tecnologico de Emergencia at HC-FMUSP. Section 1.1 (p. 9, as the fetch
shows it) lists 14 hospitals by city and name, **without CNES codes**, and **does not name the OSS** (to be chosen by
a public selection; tables 12 and 14). It describes a prospective arrangement for a few hospitals, not a list of
hospitals already run by OSS in 2015-2025. So it supplies no row for this file. (The page numbers are approximate:
the fetch shows the text, not the PDF layout.)
