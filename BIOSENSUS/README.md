# BIOSENSUS — protótipo com Flask + SQLite

Protótipo de monitoramento e apoio à decisão para soja. **Não há IA nem integração real com sensores**:
todos os dados iniciais são *demonstrativos* (`origem_dado = 'demonstracao'`) e a interface os identifica como tal.

## Como executar
```bash
pip install -r requirements.txt
python app.py            # http://127.0.0.1:5000
```
Acesse http://127.0.0.1:5000 → você é levado à tela de login.
**Acesso inicial para demonstração local:** ID da fazenda `FAZ-4817` · senha `Gv7k-Ndp2-Qx8m`.
Troque a senha com `flask --app app set-password FAZ-4817` (ou defina `BIOSENSUS_SENHA_INICIAL` antes da 1ª execução).

Na primeira execução o arquivo `biosensus.db` é criado com as tabelas, 1 usuário padrão, 4 talhões
demonstrativos e 30 dias de leituras. Para regerar as leituras demonstrativas a partir do momento atual
(elas ficam "desatualizadas" com o tempo, como deve ser):
```bash
flask --app app reseed-demo
```
Testes: `python -m unittest discover -s tests -v`

## Login
- Etapa 1: ID da fazenda + senha → `POST /api/login` (senha guardada apenas como hash em `usuarios.senha_hash`;
  ID da fazenda em `usuarios.fazenda_id`). Etapa 2: nome da propriedade e como ser chamado → `POST /api/perfil` (grava no banco).
- Sessão por cookie assinado (12 h). Todas as páginas e `/api/*` exigem login (páginas → redirecionam a `/login`; API → 401), exceto `/login`, `/api/login`, `/api/saude`.
- 5 erros seguidos (mesmo ID + IP) bloqueiam por 30 s. Botão "Sair" na barra superior (`POST /logout`).
- Chave da sessão: `BIOSENSUS_SECRET_KEY` ou arquivo `.biosensus_secret` gerado ao lado do banco (não versionar).
- Bancos criados antes do login são migrados automaticamente (coluna `fazenda_id`).
- Em produção use HTTPS e `SESSION_COOKIE_SECURE=True`.

## Estrutura
```
app.py        rotas Flask (páginas + API JSON), validação de entrada, tratamento de erros
database.py   conexão (foreign_keys ON), esquema, inserção com transação, dados demonstrativos
rules.py      validação de integridade e avaliação por limites configuráveis
templates/    login.html, base.html, index.html (Dashboard), historico.html, configuracoes.html
static/css    CSS original + api-states.css (apenas classes novas para carregando/vazio/erro/desatualizado)
static/js     login.js, common.js, dashboard.js, historico.js, configuracoes.js (consomem a API; sem dados fixos)
tests/        38 testes (cenários do documento + login)
```

## API
| Método | Rota | Função |
|---|---|---|
| GET | `/api/talhoes?status=ativo\|inativo\|todos` | lista talhões |
| GET/POST | `/api/talhoes`, `/api/talhoes/<id>` | consulta / cadastro |
| PUT | `/api/talhoes/<id>` | atualiza (inclui reativar com `{"status":"ativo"}`) |
| DELETE | `/api/talhoes/<id>` | **desativa** (preserva histórico). `?definitivo=true` só exclui talhão sem nenhum registro |
| GET | `/api/talhoes/<id>/leituras?inicio=AAAA-MM-DD&fim=AAAA-MM-DD` | histórico do talhão |
| POST | `/api/leituras` | registra leitura (valida; campos fisiológicos ausentes ficam `NULL`) |
| GET | `/api/talhoes/<id>/dashboard` | última leitura, avaliação, desatualização, série das 24 h |
| GET | `/api/talhoes/<id>/relatorio?inicio&fim` | consolidação (médias ignoram `NULL`) |
| GET/PUT | `/api/configuracoes` | perfil + limites + notificações |
| POST | `/api/configuracoes/resetar` | `{"confirmar": true}` restaura padrões |
| GET/PUT | `/api/alertas`, `/api/alertas/<id>` | lista / muda status (aberto, visualizado, resolvido) |
| GET/POST/PUT | `/api/aplicacoes` | registro de aplicações (cancelar mantém o registro) |
| GET | `/api/sensores` | sensores cadastrados (hoje: apenas *planejados*) |
| GET | `/api/saude` | verificação rápida |

Erros voltam em JSON `{"erro": "...", "detalhes": {campo: motivo}}` com 400/404/409/422/503; detalhes internos do banco nunca são expostos.

## Decisões de modelagem (leia antes de evoluir)
* **Vento** é armazenado em **m/s** (como no documento) e exibido em km/h (×3,6).
* **Delta ar–dossel = temperatura do ar − temperatura do dossel** (documento). Por isso o rótulo "ΔT Folha-Ar" do protótipo
  virou **"ΔT Ar-Dossel"** (dashboard, histórico e configurações) — o sinal é o oposto. O limite padrão (-2,0) significa
  "dossel mais de 2 °C acima do ar".
* **Avaliação** (`rules.avaliar`): compara cada indicador *disponível* com os limites configurados. 0 motivos + indicadores
  meteorológicos e fisiológicos presentes → `favoravel`; 1 motivo → `atencao`; 2+ → `desfavoravel`; faltando
  meteorologia ou fisiologia → `indeterminado` (nunca "favorável" só porque o clima está bom). Os limites são parâmetros
  do projeto/usuário, **sem validação agronômica**. Ao salvar limites, `status_condicao` de todas as leituras é recalculado;
  alertas já emitidos permanecem como histórico.
* **Dados desatualizados**: `configuracoes.horas_desatualizado` (padrão 6 h). O Dashboard mostra aviso e a data/hora da leitura
  e deixa de falar em "agora".
* **Duplicidade**: no máximo uma leitura por talhão e instante (`UNIQUE(talhao_id, data_hora)` → HTTP 409).
* **Talhão inativo** só aceita leituras com `origem_dado = 'importacao'`.
* Colunas **além** das do documento (todas anuláveis ou com padrão): `leituras.condutancia_estomatica, umidade_solo,
  nebulosidade, estresse_hidrico, area_estresse_termico_pct` (cartões que já existiam na tela); `configuracoes.limite_*`
  adicionais, `horas_desatualizado` e 4 `notif_*` (os 4 interruptores da tela); `usuarios.fazenda/fazenda_local`;
  `origem_dado` em alertas/sensores/aplicações; `sensores.status` aceita `planejado`.
* Limites sem campo na tela (temperatura do ar, umidade do ar, vento, horas de desatualização) existem no banco com padrões
  (35 °C, 40 %, 5,5 m/s, 6 h) e podem ser alterados pela API; nenhum campo visual novo foi criado.
* A imagem do mapa térmico é **ilustrativa** (a mesma para todos os talhões); o aviso de estresse térmico só aparece se a leitura
  tiver `area_estresse_termico_pct > 0`.
* O botão de notificações (sino) só indica alertas em aberto; o envio de notificações **não** está implementado.
* Página de Relatórios: só a rota `/api/talhoes/<id>/relatorio` foi criada (não existia tela).
