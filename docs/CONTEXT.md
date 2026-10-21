# Buscador de Veículos

Plataforma para busca e monitoramento de anúncios de veículos em múltiplas fontes online (classificados, leilões, revendas). Centraliza anúncios, detecta mudanças ao longo do tempo e notifica o usuário.

## Language

**Veículo**:
Bem motorizado terrestre com rodas, categorizado em segmentos suportados pelas fontes (carros, vans, utilitários e motos).
_Avoid_: Automóvel (moto não é automóvel)

**Anúncio (Listing)**:
Uma publicação original no site de origem. Tem identidade estável (link permanente), título, fotos e descrição. Persiste ao longo do tempo independente de quantas vezes o sistema o encontra.
_Avoid_: Oferta (é um conceito distinto — veja abaixo)

**Oferta (Offer)**:
Uma fotografia temporal de um Anúncio capturada em uma execução de scraping. Tem timestamp, preço naquele instante e detalhes. Cada execução gera zero ou N ofertas por anúncio. Uma oferta sempre referencia um anúncio (pelo link/hash).
_Avoid_: Resultado, anúncio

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
Uma busca salva com parâmetros fixos (marca, modelo, faixa de ano, faixa de preço, localização) que o sistema executa recorrentemente em schedule. Acumula histórico de ofertas e gera eventos de novidade.
_Avoid_: Busca agendada, filtro salvo, alerta

**Busca Avulsa (Ad-hoc Search)**:
Uma busca única com parâmetros definidos no momento. O usuário vê os resultados atuais e segue seu dia. Não gera histórico nem monitoramento.
_Avoid_: Busca rápida, consulta

**Parâmetros de Busca (Search Parameters)**:
Conjunto de filtros que definem o que buscar: marca, modelo, ano mínimo/máximo, preço mínimo/máximo, localização. Usado tanto em Buscas Avulsas quanto em Monitoramentos.
_Avoid_: Filtros, critérios (genéricos demais)
