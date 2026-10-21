# 🔔 Sistema de Notificações Automáticas

Este projeto agora inclui um sistema completo de notificações automáticas com scraping agendado e detecção de diferenças.

## 🚀 Funcionalidades Implementadas

### ✅ Cron Job Scheduler
- **Agendamento automático** de scraping usando APScheduler
- **Múltiplas opções** de frequência (30min, 1h, 2h, 4h, 6h, 12h, diário, etc.)
- **Controle via API** para iniciar/parar agendamentos
- **Status em tempo real** do agendamento

### ✅ Detecção de Diferenças
- **Comparação inteligente** entre resultados antigos e novos
- **Hash único** para cada oferta baseado em campos-chave
- **Histórico de scraping** com timestamps
- **Estatísticas detalhadas** de ofertas

### ✅ Push Notifications
- **Notificações Chrome** usando Web Push API
- **Service Worker** para notificações em background
- **VAPID** para autenticação segura
- **Gerenciamento de inscrições** via API

### ✅ Interface Web Atualizada
- **Abas organizadas** (Buscar, Configurações, Notificações)
- **Painel de controle** para notificações
- **Status em tempo real** do sistema
- **Estatísticas visuais** de scraping

## 🛠️ Configuração

### 1. Instalar Dependências
```bash
cd Scraper
pip install -r requirements.txt
```

### 2. Gerar Chaves VAPID
```bash
cd Scraper
python generate_vapid_keys.py
```

O script (`Scraper/generate_vapid_keys.py`) gera um par de chaves VAPID e:
- escreve a chave **privada** em `Scraper/.env` (`VAPID_PRIVATE_KEY=...`) — **não commitar** (`.env` está no `.gitignore`);
- imprime a chave **pública** para colar no frontend.

O `docker-compose.yml` injeta o `Scraper/.env` no serviço `scraper` via `env_file`, então não é preciso configurar variáveis manualmente. Se as chaves forem regeneradas, atualize também a chave pública no frontend (abaixo) — o front detecta automaticamente inscrições criadas com uma chave VAPID antiga e as refaz.

### 3. Chaves VAPID (referência)
O backend lê `VAPID_PRIVATE_KEY` do ambiente. A chave pública correspondente fica em `web-interface/src/services/notificationService.js` (constante `VAPID_PUBLIC_KEY`).

### 4. Executar o Sistema
```bash
# Terminal 1 - Scraper API
cd Scraper
uvicorn api:app --host 0.0.0.0 --port 8000

# Terminal 2 - Web Interface
cd web-interface
npm run dev
```

## 📱 Como Usar

### 1. Ativar Notificações
1. Acesse a aba **🔔 Notificações**
2. Clique em **"Ativar Notificações"**
3. Permita notificações no navegador
4. Teste com **"Testar Notificação"**

### 2. Configurar Agendamento
1. Na aba **🔔 Notificações**
2. Escolha uma frequência (ex: "A cada 2 horas")
3. Clique em **"Iniciar"**
4. Monitore o status em tempo real

### 3. Monitorar Resultados
- **Status do agendamento**: Ativo/Inativo
- **Última execução**: Data e hora
- **Próxima execução**: Quando será executado
- **Novas ofertas**: Quantidade detectada

## 🔧 API Endpoints

### Notificações
- `POST /notifications/subscribe` - Inscrever em notificações
- `DELETE /notifications/unsubscribe` - Cancelar inscrição
- `GET /notifications/subscriptions` - Listar inscrições
- `POST /notifications/test` - Enviar notificação de teste **real** (Web Push) para todas as inscrições

### Cron
- `POST /cron/start` - Iniciar agendamento
- `POST /cron/stop` - Parar agendamento
- `GET /cron/status` - Status do agendamento

### Estatísticas
- `GET /stats/scrape` - Estatísticas de scraping
- `GET /stats/offers` - Estatísticas de ofertas
- `GET /stats/differences` - Novas ofertas detectadas

## 🎯 Exemplos de Uso

### Iniciar Agendamento via API
```bash
curl -X POST "http://localhost:8000/cron/start" \
  -H "Content-Type: application/json" \
  -d '{"cron": "0 */2 * * *"}'
```

### Verificar Status
```bash
curl "http://localhost:8000/cron/status"
```

### Obter Estatísticas
```bash
curl "http://localhost:8000/stats/differences"
```

## 🔍 Como Funciona

### 1. Scraping Automático
- O cron job executa o scraping conforme agendado
- Cada execução salva os resultados em `results/resultados.json`
- O sistema compara com a execução anterior

### 2. Detecção de Diferenças
- Cada oferta recebe um hash único baseado em campos-chave
- Compara hashes da execução atual com a anterior
- Identifica ofertas novas, removidas ou modificadas

### 3. Notificações
- Quando novas ofertas são detectadas, envia notificação
- Notificação inclui título, descrição e dados das ofertas
- Usuários inscritos recebem notificações em tempo real

### 4. Persistência
- Histórico de scraping salvo em `results/scrape_history.json`
- Inscrições de notificação salvas em `subscriptions.json`
- Dados persistem entre reinicializações

### 5. Re-inscrição automática (refresh)
O frontend mantém a inscrição do browser sempre sincronizada com o backend:
- Ao ativar notificações, se a inscrição existente usar o **endpoint GCM legado** (`android.googleapis.com/gcm/send/`) ou tiver sido criada com uma **chave VAPID diferente** da atual, ela é descartada e uma nova é criada; a antiga é removida do backend. Endpoints `fcm.googleapis.com/fcm/send/` são os padrão do Chrome e são considerados válidos.
- A inscrição atual do browser é (re)enviada ao backend sempre (`POST /notifications/subscribe` deduplica por endpoint).
- Inscrições inválidas (HTTP 410/404) são removidas automaticamente pelo backend no primeiro envio falho.

### 6. Notificação de teste real
O botão **"Testar Notificação"** chama `POST /notifications/test`, que envia um Web Push de verdade (via `pywebpush`) para todas as inscrições registradas. Se não houver inscrição ativa, o frontend exibe uma notificação local como fallback.

## 🚨 Troubleshooting

### Notificações não funcionam
1. Verifique se o navegador suporta notificações
2. Confirme se as chaves VAPID estão corretas
3. Verifique se o service worker está registrado
4. Teste a conexão com a API

### Cron não executa
1. Verifique se o agendamento está ativo
2. Confirme se a expressão cron está correta
3. Verifique logs do servidor para erros
4. Teste execução manual via API

### Diferenças não detectadas
1. Verifique se existem resultados anteriores
2. Confirme se os arquivos de histórico existem
3. Verifique permissões de escrita nos diretórios
4. Teste com dados de exemplo

## 📊 Monitoramento

O sistema fornece métricas em tempo real:
- **Total de ofertas** encontradas
- **Novas ofertas** desde última execução
- **Frequência de execução** do cron
- **Status das notificações** (ativas/inativas)
- **Histórico de execuções** com timestamps

## 🔒 Segurança

- **VAPID** para autenticação segura de push notifications
- **CORS** configurado para desenvolvimento local
- **Validação** de dados de entrada nas APIs
- **Tratamento de erros** robusto em todas as operações

---

🎉 **Sistema completo implementado!** Agora você tem scraping automático com notificações inteligentes para novas ofertas de veículos.


