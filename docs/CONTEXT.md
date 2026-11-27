# Buscador de Veículos

Plataforma para busca e monitoramento de anúncios de veículos em múltiplas fontes online (classificados, leilões, revendas). Centraliza anúncios, detecta mudanças ao longo do tempo e notifica o usuário.

## Language

**Veículo**:
Bem motorizado terrestre com rodas, categorizado em segmentos suportados pelas fontes (carros, vans, utilitários e motos).
_Avoid_: Automóvel (moto não é automóvel)

**Anúncio (Listing)**:
Uma publicação original no site de origem. Tem identidade estável (link permanente), título, fotos e descrição. Persiste ao longo do tempo independente de quantas vezes o sistema o encontra. O mesmo Anúncio pode gerar várias Ofertas ao longo do tempo (inclusive com preços diferentes — mudança de preço não cria novo Anúncio).
_Avoid_: Oferta (é um conceito distinto — veja abaixo)

**Oferta (Offer)**:
Uma fotografia temporal de um Anúncio capturada em uma Verificação. Tem timestamp, preço naquele instante e detalhes. Cada Verificação gera zero ou N ofertas por anúncio. Uma oferta sempre referencia um anúncio (pelo link).
_Avoid_: Resultado, anúncio

**Verificação (Check Run)**:
Uma execução do scraper — manual ou agendada — identificada por id único e data/hora. Toda Oferta é capturada em exatamente uma Verificação; é a Verificação que detecta e recebe as Novidades.
_Avoid_: Busca, run, job, scrape

**Favorito**:
Marcação do usuário sobre um Anúncio (não sobre uma Oferta), no escopo de um Monitoramento, para acompanhamento prioritário. O mesmo Anúncio presente em dois Monitoramentos pode estar favoritado em um e não no outro. Mantém a marcação mesmo se as Ofertas mudarem de preço ou o Anúncio desaparecer das fontes (a tabela o mostra com "visto pela última vez").
_Avoid_: Saved, bookmark, like

**Exclusão (Excluded)**:
Marcação manual do usuário indicando que o Anúncio foi fechado na fonte, no escopo de um Monitoramento: a mesma carroceria presente em dois Monitoramentos pode estar excluída em um e ativa no outro (são listas independentes). Estado mutável: se a fonte publicar o mesmo link de novo, a exclusão é desfeita automaticamente (reaparição, B-014) naquele Monitoramento. Não altera o histórico (Ofertas e Verificações intocadas). Diferente de Favorito (independem um do outro) e de Vista (leitura).
_Avoid_: Deletada, apagada, bloqueada, removida

**Arquivamento (Archived)**:
Estado de um Monitoramento que encerra a busca agendada mas mantém seu histórico de Ofertas visível e separado. Distinto de Pausado (interrupção temporária, retomável) e de Deletar (destrutivo: apaga o Monitoramento e seu histórico).
_Avoid_: Deletado, desativado, pausado (são estados distintos)

**Vista (Seen)**:
Estado de leitura, pelo usuário, das Novidades de uma Verificação. Marcar como vista não altera o histórico (a Oferta continua com a Verificação descobridora original); afeta apenas o que o deep-link da notificação mostra na próxima vez — só Novidades não vistas reaparecem.
_Avoid_: Lida, consumida, limpa

**Fonte (Source)**:
Canal de origem dos anúncios. Cada fonte tem comportamento, estrutura e regras próprias.
_Subtipos_:
- **Classificado**: OLX, Mercado Livre — anúncios de PF e PJ, sem data de leilão
- **Leilão**: Superbid, VIP Leilões — tem data de leilão, lances e edital
- **Revenda**: WebMotors, iCarros — anúncios de lojas, com telefone e endereço
- **Concessionária**: (futuro) — anúncios oficiais de montadoras
_Avoid_: Site, plataforma (são termos genéricos demais para o domínio)

**Novidade (Change Event)**:
Evento de mudança detectado entre duas execuções consecutivas de scraping para um mesmo monitoramento. Divide-se em três tipos:
- **Novo Anúncio**: um listing nunca antes visto pelo sistema
- **Alteração**: um listing já conhecido que sofreu modificação
  - Preço: o valor monetário mudou
  - Detalhes: KM, cor, motor, etc. mudaram
  - Status: disponível → vendido/removido (detectado pela fonte)
- **Remoção**: um listing que estava presente na execução anterior e não aparece mais
_Avoid_: Diff, mudança, resultado novo (são imprecisos)

**Monitoramento (Watch)**:
Busca salva, identificada por título próprio (ex.: "Vans e utilitários para motorhome"), que o sistema executa recorrentemente em schedule. Contém um ou mais Parâmetros de Busca (cada um pode cobrir vários modelos), frequência própria, notificação própria (ligável/desligável) e estados Ativo/Pausado/Arquivado. Acumula histórico de ofertas e gera eventos de novidade. Possui lista de ofertas própria (não compartilhada com outros Monitoramentos).
_Avoid_: Busca agendada, filtro salvo, alerta

**Busca Avulsa (Ad-hoc Search)**:
Uma busca única com parâmetros definidos no momento. O usuário vê os resultados atuais e segue seu dia. Não gera histórico nem monitoramento. No produto, é o botão "Buscar Agora" da aba Buscar.
_Avoid_: Busca rápida, consulta

**Parâmetros de Busca (Search Parameters)**:
Conjunto de filtros que definem o que buscar: marca, modelo, ano mínimo/máximo, preço mínimo/máximo, localização. Usado tanto em Buscas Avulsas quanto em Monitoramentos.
_Avoid_: Filtros, critérios (genéricos demais)
