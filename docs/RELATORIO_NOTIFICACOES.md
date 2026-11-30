# RELATORIO_NOTIFICACOES.md

> Auditoria da funcionalidade de notificações (Web Push) — 2026-10-20.
> Gerado a partir de investigação por subagente (somente leitura), transcript `deleg_b3e56124`.

## Fluxo atual (como funciona)

```
APScheduler (cron) ──► _run_scrape_job() ──► run_scrape() ──► detect_new_offers()
      api.py:158-208           api.py:46-86     main.py:8-29   difference_detector.py:53-77
                                                                     │ só ofertas novas
                                                                     ▼
                                              notification_service.send_new_offers_notification()
                                                             notification_service.py:99-125
                                                                     │ pywebpush + VAPID
                                                                     ▼
                                              FCM (Google) ──► Chrome ──► sw.js exibe a notificação
                                                                          web-interface/public/sw.js:18-50
```

## Problemas identificados

| # | Problema | Evidência | Severidade |
|---|---|---|---|
| 1 | Chave VAPID privada ausente — `VAPID_PRIVATE_KEY` lida de env com default `''`; não há `.env` nem var no docker-compose | notification_service.py:81 | 🔴 Bloqueador |
| 2 | Par público/privada sem garantia de corresponder (pública hardcoded no front) | notificationService.js:45 vs notification_service.py:81 | 🔴 Bloqueador |
| 3 | Inscrição existente usa endpoint FCM legado (`fcm.googleapis.com/fcm/send/...`) | subscriptions.json:3 | 🟠 Alto |
| 4 | `notification.show()` não existe na API — erro silencioso | notificationService.js:190 | 🟡 Médio |
| 5 | `GET /stats/differences` tem efeito colateral (atualiza histórico, consome a detecção) | api.py:243-244 | 🟡 Médio |
| 6 | CORS `origins=["*"]` + `allow_credentials=True` — combinação inválida/insegura | api.py:19-25 | 🟡 Médio |
| 7 | Cron (APScheduler) só em memória — reiniciar o container perde o agendamento | api.py:34 | 🟡 Médio |
| 8 | "Testar Notificação" é só local (`new Notification(...)`), não testa o pipeline Web Push real | notificationService.js:178-192 | 🟡 Médio |

## Dúvidas respondidas

- **VAPID (1-2)**: assinatura digital que prova ao serviço de push (FCM) quem pode enviar push para as inscrições do app. A **privada** fica no backend e assina cada envio; a **pública** vai no front (`applicationServerKey`) e é embutida na inscrição. O FCM só aceita o push se as duas formarem o mesmo par. Sem chave válida → `403 UnauthorizedRegistration` (nenhum push sai).
- **CORS (#6)**: `origins=["*"]` + `allow_credentials=True` viola a spec CORS — com credenciais permitidas, o navegador não aceita wildcard; ou se listam origens explícitas (`http://localhost:5173`), ou se mantém `*` sem credentials.
- **Cron Windows (#7)**: alternativas — (a) persistir o schedule em JSON e re-agendar no startup; (b) `restart: unless-stopped` no compose + re-agendamento no boot; (c) agendador externo (schtasks/Agente) chamando `POST /scrape`; (d) daemon loop no serviço. Recomendado: (a)+(b).

## Plano de correção (delegado a subagente)

- [x] Testar notificação via pipeline Web Push real (item 8) — novo endpoint no backend + uso no front
- [x] `sendTestNotification` corrigido (item 4) — chamada `notification.show()` inexistente removida
- [x] Endpoint de inscrição em versão nova (item 3) — fluxo de re-inscrição para endpoints atuais do FCM; backend já remove 410/404
- [x] Pré-requisito do item 8: par de chaves VAPID gerado (`generate_vapid_keys.py`), `VAPID_PRIVATE_KEY` em `Scraper/.env` (fora do git) + `env_file` no compose, pública alinhada no front (itens 1-2)

> ✅ Rodada 1 (itens 1-4, 8) validada em 2026-10-21: `POST /notifications/test` ao vivo sem crash; bug raiz extra corrigido (`e.response` falsy para 4xx impedia cleanup — agora `e.response is not None`), inscrição 410 auto-removida comprovada.
- [x] **Concluído e validado em 2026-10-21** (via containers Docker): CORS explícito (6) — preflight com `Origin: http://localhost:5173` ecoa `access-control-allow-origin` e `Origin: http://evil.com` é rejeitado (400); efeito colateral do `/stats/differences` (5) — parâmetro `update_history` em `detect_new_offers`, GET é leitura pura (hash de `scrape_history.json` inalterado); persistência do cron (7) — `cron_config.json` persistido no `/cron/start`, restaurado no startup após `docker compose restart scraper` (log "Cron schedule restored"), `restart: unless-stopped` nos serviços do compose

## Rodada 2 — bugs encontrados no teste ao vivo (2026-10-21)

Ao clicar em "Ativar Notificações" com a correção da Rodada 1 no ar, surgiram dois bugs novos:

| # | Problema | Evidência | Correção |
|---|---|---|---|
| 9 | `DataCloneError` ao gravar a inscrição no IndexedDB — objeto `PushSubscription` não é structured-cloneable | console: `put` on `IDBObjectStore` falha (notificationService.js:204) | Gravar `subscription.toJSON()` em vez do objeto cru |
| 10 | Falso positivo na detecção de inscrição obsoleta: endpoints `fcm.googleapis.com/fcm/send/` são os **padrão atuais do Chrome** e válidos; o que foi descontinuado é o GCM antigo (`android.googleapis.com/gcm/send/`). Com a detecção errada, cada clique em "Ativar" desinscrevia/reinscrevia em loop | console: "Inscrição obsoleta detectada, refazendo" em endpoint FCM novo; nova inscrição também `fcm.googleapis.com/fcm/send/` | `LEGACY_FCM_ENDPOINT` → `LEGACY_GCM_ENDPOINT = 'android.googleapis.com/gcm/send/'` |

> ✅ Corrigido em 2026-10-21 (notificationService.js). A inscrição nova chegou intacta no backend (JSON válido com `keys.p256dh`/`auth`) → confirma que o par VAPID está correto e o pipeline de inscrição funciona.

## Rodada 3 — push aceito pelo FCM mas não exibido (2026-11-05)

Sintoma: "Testar Notificação" sem efeito visual, embora o backend reportasse sucesso.

Diagnóstico por elo do pipeline (2026-11-05):
- ✅ Backend → FCM: `POST /notifications/test` → `{"total":1,"sent":1,"failed":0}` — **o FCM aceitou o push** (sem exceção, sem 403/410). Exclui VAPID/chave privada/inscrição morta.
- ✅ Vite servindo `sw.js` atualizado (`Cache-Control: no-cache`, ETag novo).
- ❌ Exibição no Chrome: push entregue mas nada exibido.

| # | Problema | Causa provável | Correção |
|---|---|---|---|
| 11 | Push aceito pelo FCM mas não exibido — service worker desatualizado no perfil do browser | A aba/vínculo do SW persistiu por vários dias sobre edições do `sw.js`; a inscrição de push ficou amarrada a uma versão velha/quebrada do SW (sem handler `push` vigente), que falha silenciosamente ao receber o evento | `chrome://serviceworker-internals` → Unregister → recarregar (Ctrl+Shift+R) → reativar notificações. Funcionou na 1ª tentativa |

> ✅ Resolvido pelo usuário em 2026-11-05: unregister do SW + reativação → teste exibiu a notificação. Lição: ao editar `sw.js`, força-se atualização no browser (hard reload ou unregister) — o SW velho pode ficar amarrado à inscrição antiga sem sinalizar erro.

## Referências

- Transcrição completa da investigação: `C:\Users\Jogos\AppData\Local\hermes\cache\delegation\live\deleg_b3e56124\task-0.log`
- Containers no ar: scraper (localhost:8000) + web (localhost:5173)
