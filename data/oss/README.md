# OSS hospitals (`oss_hospitais.csv`, `oss_duvidosos.csv`)

Old format (until 03/12/2026): `cnes, inicio, fim, oss_cnpj, fonte`. `cnes` has 7 digits; `inicio` and `fim` are months (AAAAMM; `inicio` is never blank, `fim` not before `inicio`; the file is validated on reading and a bad row stops the run), `fim` empty
means still in force; `oss_cnpj` is the CNPJ of the organizacao social (OSS) that manages the hospital; `fonte` names
the document (and page or table) that supports the row. One source per row; no row without a source.
A hospital listed here is labelled `oss` in `data/derived/hospitais_mes.csv.gz` for the months from `inicio` to `fim`,
whatever its legal nature in CNES (`code/02_hospitais.py`, `tipo_hospital`).

**Status (03/12/2026):** 177 intervals for 163 hospitals in `oss_hospitais.csv` and 42 hospitals in
`oss_duvidosos.csv`, from two rounds of research in official sources (state and municipal health secretariats,
Diarios Oficiais, Tribunais de Contas, contract PDFs), each row with its source. The author approved the list on
03/12/2026 with its gaps (below).

## Definition (author's decisions of 03/12/2026)

- **OSS group:** a publicly owned hospital under private nonprofit management by contract: a *contrato de gestao*
  with an organizacao social, or a *termo de colaboracao* (Law 13,019/2014) with an OSC that succeeds it. Column
  `instrumento` records which; a check keeps contratos de gestao only.
- **Dates (strict rule, main analysis):** a hospital is OSS only in the months that official documents cover:
  from the documented start of management (or, without it, the earliest document showing it) to the documented end
  (or, without it, the latest document). A year-only start counts from December of that year and a year-only end up
  to January (`inicio_documentado`/`fim_documentado` = A). Outside these windows the hospital takes its CNES type.
- **Checks:** (1) the months the documents leave open (before an undocumented start, after an undocumented end, the
  rest of a year-only year, and every month of the hospitals in `oss_duvidosos.csv`) leave the sample
  (`oss_duvida` in `hospitais_mes`); (2) OSS management continues from the start until a document shows its end
  (`oss_continuo`); (3) contratos de gestao only (`oss_instrumento`).

## Files

- `oss_hospitais.csv`: `cnes, inicio, fim, inicio_documentado, fim_documentado, oss, oss_cnpj, instrumento, fonte`
  (checked by `code/02_hospitais.py`, `valida_oss`) plus documentation columns `uf, hospital, confianca,
  fonte_descricao, fontes_extra`. `inicio`/`fim` are AAAAMM; `fim` blank = to the end of the study window;
  `*_documentado`: S (month of the start/end), A (year only), N (no start/end found: the bound is the earliest/latest
  document); `oss_cnpj` is blank when no source gives it; `confianca`: confirmado (a source names hospital, OSS and
  dates) or parcial (a source confirms OSS management, some date uncertain).
- `oss_duvidosos.csv`: `cnes, motivo, fonte` plus `uf, hospital, oss`: hospitals with an official sign of OSS
  management but no date (motivo `sem data`) or only unofficial sources (`so noticia`).
- The research files (briefs, per-region tables and reports, the consolidation script and the review list
  `lista_oss_rascunho.csv`) are kept outside the repository, in `data/derived/oss_pesquisa/`.

## Coverage and gaps

By state (hospitals with a window): SP 58, BA 25, GO 22, RJ 22 (state and the City of Rio de Janeiro), PE 15, MT 5,
ES 4, MS 3, PI 2, SC 2, AM 1, DF 1, MG 1, PA 1, SE 1. Only 11 hospitals are documented for the whole of 2015-2025.
Gaps: Ceara (the ISGH hospitals: the state site did not answer, so they are in `oss_duvidosos.csv` or missing),
Piaui (2024 calls without signed contracts found), Para (official list without dates), and no hospital found with
an official source in AC, AL, AP, MA, PR, RN, RO, RR, RS and TO. The CNES does not record OSS management after
2015 (ESFERA_A and NATUREZA are blank from 2016) and OSS hospitals keep a public NAT_JUR, so they cannot be found or
dated from CNES (implementation notes, 03/12/2026).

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
