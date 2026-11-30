# Artigo 3: tipo de hospital e mortalidade do paciente do SUS (desenho)

30/11/2026. Revisado por um leitor independente e aprovado por você em 30/11/2026. Os itens marcados *(minha escolha)* foram propostos por mim; o resto foi decidido por você nesta conversa.

**Ordem dos artigos de saúde:** este primeiro; depois, a avaliação do programa Agora Tem Especialistas (decidido em 29/11/2026). Os artigos de educação (1 e 2) estão parados à espera de dados.

## 1. Intenção

O ensaio "Dinheiro dos Outros nos Outros" sustenta que o problema do SUS é a organização, e não a falta de dinheiro, e que o paciente de mesma gravidade morre mais no hospital público (a previsão P4 do ensaio). O ensaio só sai depois dos artigos que validam suas teses. Este artigo testa P4 com o maior rigor que os dados públicos permitem.

**Pergunta:** o paciente do SUS internado em urgência pela mesma doença tem chance diferente de morrer no hospital conforme o hospital seja público, privado sem fins lucrativos (filantrópico) ou privado com fins lucrativos?

**Por que essa comparação é a certa.** O SUS paga a mesma tabela aos três tipos de hospital pela mesma internação. O que muda é quem administra e com que incentivo: o público não fecha nem tem lucro; o filantrópico pode quebrar, mas não distribui lucro; o lucrativo tem lucro e pode quebrar. Por isso os dois tipos privados ficam separados: a tese é sobre incentivos, e os incentivos deles são diferentes (decidido em 29/11/2026).

**O que o artigo não testa.** Ele não mede o custo total do hospital público, que inclui orçamento próprio fora da tabela, nem a mortalidade depois da alta. O resultado pode contrariar a tese: a literatura brasileira é mista (Martins, Blais e Leite, 2004, acharam o público melhor depois do ajuste; Machado, Martins e Leite, 2016, não acharam diferença; Cordeiro e Martins, 2018, acharam o filantrópico melhor e o público e o lucrativo parecidos na razão padronizada). O resultado sai de um plano registrado antes de qualquer óbito ser ligado ao tipo de hospital e é publicado seja qual for.

**O que é novo.** Nenhum estudo brasileiro é nacional e recente fora da covid, e nenhum enfrenta a gravidade não registrada nos dados; todos ajustam só pelo que o registro traz. Este usa a distância como instrumento (McClellan, McNeil e Newhouse, 1994), com dados nacionais.

## 2. Metas, não metas e anti-metas

**Metas**
- Efeito crível do tipo de hospital sobre a morte no hospital, em dois contrastes registrados à parte: filantrópico contra público e lucrativo contra público.
- Uma análise secundária e descritiva de "sucesso por recurso": horas de profissional e leitos por internação e por sobrevivente, ocupação dos leitos e valor pago pelo SUS por internação, por tipo de hospital, com o mesmo ajuste por gravidade (decidido em 29/11/2026).
- Preprint em inglês no SSRN e, depois, uma revista sem taxa para o autor.

**Não metas**
- Custo em reais por hospital. O custo real do hospital público (salários de servidores, manutenção) sai do orçamento do ente e não existe por hospital em base nacional; comparar só o valor pago pela tabela faria o público parecer barato. O valor pago entra apenas como contexto, com essa ressalva explícita (decidido em 29/11/2026).
- Avaliar as OSS como política (já feito por Coube e Rocha, 2025, e pela nota técnica 39 do IEPS).
- Julgar o SUS como um todo; o artigo trata de quatro condições de urgência.

**Anti-metas** (fracasso mesmo que o código funcione)
- Um artigo que pareça montado para confirmar a tese do ensaio.
- Ligar óbitos ao tipo de hospital antes de o plano estar depositado.
- Ler o resultado do instrumento como efeito para todos os pacientes: ele vale para quem a geografia leva a um ou outro tipo de hospital.
- Usar dados de espelhos não oficiais como fonte principal.

## 3. Restrições

- **Dados:** só públicos. SIH/SUS (internações), CNES (estabelecimentos, leitos, profissionais) e IBGE (coordenadas e características dos municípios), baixados do FTP do DATASUS e dos sites oficiais, com checksum de cada arquivo.
- **Acesso:** o FTP do DATASUS não abre do ambiente na nuvem; abre do seu computador (testado em 30/11/2026). O download e a primeira redução dos arquivos rodam no seu computador, em etapas curtas; o resto pode rodar em qualquer um dos dois.
- **Volume:** as internações são milhões por ano; os arquivos de 2015 a 2025 somam alguns gigabytes. O pipeline reduz cada arquivo às internações das quatro condições logo depois de baixar.
- **Endereço do paciente:** o SIH público traz o município de residência (e um CEP cuja qualidade precisa ser verificada). A distância parte do centro do município de residência *(minha escolha, salvo se o CEP se mostrar confiável)*.
- **Regras de trabalho, iguais às dos Artigos 1 e 2:**
  - plano de análise no Zenodo antes de ligar óbito a tipo de hospital;
  - código commitado antes de rodar em dado real, e resultados num commit separado;
  - commits só com o seu nome, sem coautoria;
  - nenhuma edição ou commit sem a sua aprovação;
  - artigo em inglês, primeira pessoa do singular, LaTeX, todo número gerado por código.

## 4. Caminhos considerados

| | Caminho | Ganha | Perde |
|---|---|---|---|
| 1 | Só ajuste por gravidade (idade, sexo, diagnóstico, comorbidades, urgência, município de residência) | Simples, muito poder, comparável à literatura | É o que já existe; não responde à gravidade não registrada |
| **2 (escolhido, principal)** | Distância relativa até cada tipo de hospital como instrumento | Enfrenta a gravidade não registrada; inédito em escala nacional | Distância a partir do centro do município; precisa controlar o que a distância carrega (ruralidade, distância a qualquer hospital); efeito local |
| 3 | Mudança de tipo do mesmo hospital (antes e depois) | Mesmo hospital | Poucas mudanças; a parte das OSS já foi feita |

Você escolheu, em 30/11/2026: **caminho 2 como principal, caminho 1 como comparação com a literatura**, com uma regra fixada antes de olhar a mortalidade: se o instrumento for fraco, o caminho 1 passa a principal.

## 5. Desenho

**População** *(minha escolha)*
- Internações pagas pelo SUS (AIH de internação; as AIH de continuação de longa permanência saem), em todo o país.
- Adultos de 18 anos ou mais, internados em caráter de urgência.
- Diagnóstico principal em uma de quatro condições, as mesmas de Machado et al. (2016): infarto agudo do miocárdio (CID I21–I22), acidente vascular cerebral (I60–I64), insuficiência cardíaca (I50) e pneumonia (J12–J18).
- Período: 2015–2019 e 2022–2025 na análise principal; 2020–2021, anos da covid, só numa verificação, porque a pneumonia e a ocupação dos hospitais mudaram de natureza nesses anos.

**Tipo de hospital** (decidido por você: três grupos). A natureza jurídica do estabelecimento no CNES no mês da internação: administração pública, entidade empresarial (privado lucrativo) ou entidade sem fins lucrativos (filantrópico). Empresas estatais (empresa pública, sociedade de economia mista, como o Grupo Hospitalar Conceição), que o CNES põe entre as entidades empresariais, contam como públicas: o dono é o Estado e não há lucro distribuído *(minha escolha)*. **Hospitais públicos geridos por OSS** formam um grupo próprio (decidido por você em 30/11/2026): o dono é o Estado, mas a gestão é privada sem fins lucrativos, contrata pela CLT e pode perder o contrato, um incentivo diferente dos três grupos. Eles ficam fora dos dois contrastes registrados e são relatados à parte, como contraste exploratório. Para não caírem no grupo de referência, entram no modelo como um terceiro tipo, com instrumento próprio (a distância relativa até o hospital de OSS mais próximo). A identificação usa o CNES (mantenedora e natureza jurídica) e, onde ele não bastar, listas oficiais dos estados e o estudo de publicização do Ministério da Saúde (2026), com a fonte de cada hospital registrada. Se a identificação não for segura em algum estado, uma verificação exclui os hospitais duvidosos.

**Desfechos**
- Principal: morte no hospital.
- Secundários: transferência para outro hospital (porque um hospital que transfere mais "morre menos" no registro) e tempo de permanência.

**Caminho 1 (comparação).** Regressão da morte no hospital nos tipos de hospital, com idade, sexo, diagnóstico principal detalhado, comorbidades tiradas dos diagnósticos secundários, efeitos de município de residência e de mês. Nada que aconteça depois da admissão (UTI, procedimentos) entra como controle.

**Caminho 2 (principal).**
- Para cada paciente, a distância do centro do município de residência até o hospital mais próximo de cada tipo, entre os hospitais que tratam a condição naquele ano (com um número mínimo de internações da condição, fixado no plano).
- Instrumentos: a distância até o mais próximo público menos a distância até o mais próximo filantrópico, e o mesmo para o lucrativo.
- Três tipos de hospital endógenos (filantrópico, lucrativo e OSS, com o público como referência) e três instrumentos, um por tipo; mínimos quadrados em dois estágios com probabilidade linear. Só os contrastes filantrópico e lucrativo são registrados como principais.
- Controles: as características do paciente do caminho 1 (idade, sexo, diagnóstico, comorbidades), a distância até o hospital mais próximo de qualquer tipo, efeitos de estado por ano e características do município de residência (população, urbanização, IDHM). **Sem** efeitos fixos de município de residência: o instrumento varia só por município e ano, e com esses efeitos a identificação viria apenas de aberturas e fechamentos de hospitais, um desenho diferente e mais fraco. A comparação é entre municípios do mesmo estado e ano, como no desenho clássico; efeitos de região de saúde por ano entram como verificação *(minha escolha)*.
- O CEP do paciente não é usado: decidir depois se ele é "confiável" seria uma escolha feita olhando os dados *(minha escolha)*.
- Erros agrupados por município de residência.
- **Regra do instrumento fraco**, fixada no plano: o caminho 2 é o principal se a estatística F condicional (Sanderson–Windmeijer) dos **dois** tipos endógenos passar do limite registrado, na amostra conjunta das quatro condições; se um dos dois falhar, o caminho 1 passa a principal para os dois contrastes e o 2 é reportado. O mesmo caminho vale para todas as condições *(minha escolha: uma regra só, sem mistura de caminhos entre contrastes ou condições)*. O primeiro estágio depende só de onde o paciente mora e de para onde foi, sem olhar quem morreu, e é calculado antes do depósito do plano, como no Artigo 2.
- **O que fica fechado até o depósito:** morte, transferência e tempo de permanência não são lidos por tipo de hospital nem por distância antes de o plano estar no Zenodo; antes disso só se usam idade, sexo, diagnóstico, residência e hospital escolhido *(minha escolha)*.

**Hipóteses e inferência** *(minha escolha)*.
- As duas hipóteses principais são os dois contrastes (filantrópico contra público, lucrativo contra público) na amostra conjunta das quatro condições, com correção de Holm entre as duas.
- Por condição, cada contraste forma uma família de quatro estimativas, com Holm dentro dela; são secundárias.

**Verificações** *(minha escolha; a lista final vai no plano)*: anos da covid; sem pacientes transferidos de outro hospital; sem as capitais; outros limites de "hospital que trata a condição"; morte ou transferência como desfecho conjunto; só pacientes internados no próprio município.

**Análise secundária, "sucesso por recurso"** (descritiva, rotulada como tal):
- Do CNES: carga horária hospitalar de médicos, enfermeiros e técnicos de enfermagem por hospital e mês; leitos SUS.
- Do SIH: internações, dias de internação, valor pago.
- Por tipo de hospital, com o mesmo ajuste por gravidade: horas de profissional por internação e por sobrevivente, ocupação dos leitos (dias de internação sobre leitos disponíveis) e valor pago por internação, este com a ressalva de que não inclui o orçamento próprio do hospital público.
- O SIH só registra as internações do SUS, mas a equipe do hospital privado atende também pacientes de plano e particulares. As horas de cada hospital são divididas pela fatia SUS dos seus leitos no CNES, e uma verificação usa só hospitais com pelo menos 90% dos leitos no SUS *(minha escolha)*.

## 6. Produto

- O repositório público github.com/Caioalexnes/Hospital-ownership-and-mortality-SUS (criado por você em 30/11/2026), com o código, os checksums dos dados, as notas de implementação datadas e o artigo.
- O plano de análise no Zenodo antes de ligar óbito a tipo de hospital.
- O artigo em LaTeX, em inglês, com os números gerados por código, como no Artigo 2.

## 7. O que fica para quem constrói

- Os nomes e códigos exatos das variáveis do SIH e do CNES em cada ano (natureza jurídica, motivo de saída, caráter da internação, diagnósticos secundários), conferidos no dicionário de cada período.
- A fonte das coordenadas dos hospitais (CNES, com o centro do município como reserva) e dos centros dos municípios (IBGE).
- O número mínimo de internações para "hospital que trata a condição", o limite da regra do instrumento fraco e o cálculo de poder, todos fixados no plano antes dos dados de mortalidade.
- A forma do ajuste de comorbidades possível com os diagnósticos secundários do SIH.
- A divisão do trabalho entre o seu computador (download) e a nuvem.

## 8. Decisões depois da leitura independente (30/11/2026)

- **Repositório:** um novo, só para este artigo (seção 6). O repositório "Analysis-of-the-Brazilian-Unified-Health-System-SUS-" fica para as análises de saúde do ensaio.
- **OSS:** grupo próprio (seção 5).
- **Minhas escolhas, registradas na seção 5:** sem efeitos fixos de município no caminho 2; o CEP fica de fora; empresas estatais contam como públicas; uma única regra de instrumento fraco, aplicada aos dois contrastes na amostra conjunta; as hipóteses principais são os dois contrastes na amostra conjunta; morte, transferência e permanência ficam fechadas até o depósito; as horas de equipe são divididas pela fatia SUS dos leitos.
