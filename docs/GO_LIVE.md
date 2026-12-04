# Checklist de go-live

Use este checklist em staging e novamente antes de liberar produção. Registre responsável, data e evidência para cada item; não marque por suposição. O modelo de registro está em [Homologacao e evidencias](HOMOLOGACAO_EVIDENCIAS.md).

## Estado observado no Raspberry Pi — 2026-11-30

- O servidor SMTP configurado aceitou STARTTLS com verificação de certificado e nome em TLS 1.3. A autenticação passou sem envio de e-mail.

A checagem pelo alias SSH `zokyo-pi` confirmou o release ativo `435796a`. O Gunicorn local respondeu com sucesso em `/healthz` e `/readyz`, incluindo a conexão com o banco. As alterações locais em `develop` aguardam integração e promoção a `prod`.

A configuração versionada do Nginx preserva o HTTP 410 dos dois hosts antigos e omite URLs dos logs de acesso desses hosts e dos hosts ativos. O teste isolado confirmou o HTTP 410 e a omissão de caminhos e parâmetros. A instalação no Pi requer acesso administrativo ao Nginx.

## Estado observado no Raspberry Pi — 2026-11-29

Às 12:10, o atualizador do Pi concluiu o deploy do release `435796a` a partir de `prod`. O backend foi integrado a `develop` no PR #27 e promovido no PR #29, preparado sobre `prod` para preservar a interface publicada. `/healthz` e `/readyz` retornaram HTTP 200. O ambiente passou a usar `WHATSAPP_ALLOW_MANUAL_ONLY=true`; na validação estrita do novo código com essa configuração, restaram `REQUIRE_ADMIN_2FA` e `ALERT_CHANNEL`.

O [CI do commit em `prod`](https://github.com/PietroTamanini/Zokyo/actions/runs/46276789824) concluiu com sucesso. Na conferência posterior, o Pi continuava no mesmo SHA e o readiness público retornou `database: ok`.

O dump cifrado criado antes do deploy, `zokyo_zokyo_20261129_151017.sql.gz.enc` (12:10 no Pi), passou em `--verify-only`. A opção de WhatsApp manual foi confirmada no ambiente do processo Gunicorn ativo.

O release `7028eeb` está na migration `20261120_0069`. A URL pública, a configuração de Redis e o SMTP foram recuperados. A autenticação SMTP passou sem envio de mensagem, e os dois endpoints públicos responderam HTTP 200. Os backups automáticos de MariaDB e storage passaram em `--verify-only`. Veja o [registro de backup](BACKUP_RESTORE.md) e o [backlog atual](../oque_falta.md).

## Estado observado no Raspberry Pi — 2026-11-18

Este registro é evidência pontual do host e não equivale a aprovação de go-live. Serviço nativo `zokyo` ativo; Nginx, MariaDB, Redis e Cloudflare Tunnel ativos. `nginx -t` passou. Pelo Nginx local, `/healthz`, `/readyz` e as páginas de login dos dois tenants retornaram 200; as URLs públicas retornaram 403 do Cloudflare Access nesta sessão, portanto a validação pública autenticada segue pendente. `flask db check` não encontrou operações de migration e `privacy-encryption-audit --strict` reportou 0 valores legados em claro e 0 ciphertexts ilegíveis. MariaDB escuta em `127.0.0.1:3306`; Redis e Gunicorn também escutam em loopback. O serviço SSH escuta em todas as interfaces e não há UFW instalado nem regras nftables visíveis; confirmar exposição do SSH no roteador e definir firewall em janela de manutenção. `apt` listou 151 pacotes atualizáveis, incluindo atualizações de segurança; não foram aplicados para evitar reinicialização/manutenção não planejada. `production-check --strict-integrations` continua reprovando somente a integração Meta do WhatsApp Cloud. Não há timer nem remoto externo homologado para backup; `zokyo-scheduler.service` permanece desativado.

### Atualização de host e backup — 2026-11-19

`nftables` está ativo com política de entrada deny-by-default e SSH/HTTP permitidos apenas pela LAN `192.168.100.0/24`. SSH por senha, autenticação interativa e login root estão desativados; uma nova conexão por chave via túnel e a rejeição de senha foram verificadas. Timers locais de banco (02:15), storage `instance` (02:35) e freshness watchdog (04:00), todos com retenção de 14 dias, estão ativos. Serviços executados com sucesso; artefatos cifrados reais passaram `--verify-only`; restore MariaDB validado apenas em schema descartável com dump sintético. SMTP aceitou uma mensagem de teste; entrega na caixa não foi confirmada. Uma cópia manual dos oito arquivos cifrados/metadados foi feita para outro equipamento e conferida por SHA-256, mas não é off-site, automática ou acompanhada pela chave. UPnP não encontrou gateway IGD; TCP 80/443 do gateway responde, mas não foi possível consultar regras de encaminhamento sem acesso ao painel. `apt upgrade` atualizou 140 pacotes sem remoções. Simulação de `full-upgrade` prevê 10 upgrades, 11 instalações novas, 1 remoção (`libcamera0.7` substituído por `libcamera0.8`) e atualização do kernel para 6.18.60; não aplicada por exigir reboot remoto sem canal físico de recuperação. O kernel atual não exige reboot. Pós-upgrade, serviços principais e os quatro endpoints testados responderam normalmente.

Na verificação externa seguinte, `/healthz` de Zokyo, os logins de DJTech e Respawn Tech e a página inicial de Respawn Tech também retornaram HTTP 200 (rodada pontual, sem autenticação nos logins).

## Aprovação do produto

- [ ] Fluxo de OS homologado por atendente, técnico e proprietário.
- [ ] Ciclo de orçamento, aprovação, pagamento parcial, entrega e garantia concluído.
- [ ] PDFs conferidos em tela e impressora real.
- [ ] Estoque inicial contado e conciliado.
- [ ] Português, identidade visual e contatos revisados.
- [ ] Termos, privacidade, retenção e assinatura aprovados pelo responsável jurídico.

## Ambiente e segurança

- [ ] Domínio e DNS apontam para o host correto.
- [ ] HTTPS válido, redirecionamento HTTP e HSTS confirmados.
- [~] Segredos fora do repositório: `.env` de produção em `0600`; chave de backup em arquivo root-only separado. Falta comprovar cofre/secret manager externo para recuperação segura das chaves.
- [ ] `FLASK_ENV=production` e `REQUIRE_ADMIN_2FA=true` estão ativos.
- [~] Três de cinco administradores ativos tinham TOTP configurado e códigos de recuperação disponíveis em 29/11. Uma das duas contas pendentes precisa concluir a troca obrigatória de senha no primeiro acesso. Falta cadastrar TOTP nessas duas contas e confirmar que os responsáveis guardaram os códigos com segurança.
- [x] MariaDB não está exposta publicamente segundo o bind observado (`127.0.0.1:3306`); Nginx não encaminha a porta SQL.
- [~] Firewall e SSH endurecidos e testados; `apt upgrade` aplicado e 140 pacotes atualizados. Simulação completa prevê atualização de kernel e troca de `libcamera0.7` por `libcamera0.8`; exige reboot, não aplicado remotamente sem recuperação física. UPnP não revelou IGD e falta acesso ao painel para revisar encaminhamentos.
- [~] A checagem estrita do release `435796a` aceita o WhatsApp manual e o canal de alertas. Resta `REQUIRE_ADMIN_2FA`. A verificação pós-deploy conferiu 82 eventos de auditoria sem erros; a fila de notificações estava vazia e o scheduler inativo.

## Dados e recuperação

- [x] Migrations executadas e `flask --app wsgi:app db check` sem divergência no Pi em 2026-11-18.
- [x] `flask --app wsgi:app privacy-encryption-audit --strict` retornou zero campos em claro e zero ciphertexts ilegíveis no banco de produção em 2026-11-18; backups antigos não foram avaliados nesta execução.
- [~] Backups locais cifrados de MariaDB e `instance` ativos por timer; falta cópia externa, cofre da chave e validação de restore do artefato real.
- [~] Restore E2E sintético de MariaDB aprovado em schema descartável; restore integral dos dados reais não foi executado.
- [ ] RPO/RTO e responsáveis confirmados conforme [recuperação de desastre](DISASTER_RECOVERY.md).
- [~] O watchdog usa o endereço autorizado em `ALERT_EMAIL`. Em 29/11, o SMTP aceitou um alerta identificado como teste. Falta confirmar a entrega na caixa de entrada.

## Integrações

- [ ] SMTP enviou recuperação de senha real para endereço controlado.
- [ ] Canal operacional recebeu alerta de teste.
- [x] Uso manual do WhatsApp aprovado e configurado no release `435796a`. A homologação do envio automático pela Meta segue pendente.
- [ ] `PUBLIC_BASE_URL`, links do portal e assets usam o domínio HTTPS final.
- [ ] Gateway de cobrança foi homologado, se a cobrança recorrente estiver habilitada.

## Observabilidade e desempenho

- [x] `/healthz` e `/readyz` retornaram HTTP 200 no endereço público em 29/11.
- [ ] Métricas exigem `METRICS_TOKEN` e são coletadas pelo Prometheus.
- [ ] Dashboard e regras de alerta estão ativos.
- [ ] Logs incluem request ID e chegam ao destino operacional.
- [ ] Teste de carga no host final atende ao limite de p95 definido.
- [ ] Sentry foi testado, se configurado.

## Liberação

- [ ] Imagem imutável aprovada em staging.
- [ ] Versão/tag e changelog definidos.
- [ ] Plano e responsável de rollback confirmados.
- [ ] Janela de implantação e comunicação aos usuários definidas.
- [ ] Monitoramento reforçado nas primeiras 24 horas.
- [ ] Aprovação final registrada pelo proprietário do produto.

## Evidência mínima

Guarde a saída do production check, versão implantada, resultado das migrations, data do último backup/restore, testes das integrações e nome dos aprovadores. Não armazene senhas, tokens ou chaves nas evidências. Use `scripts/generate_production_env.py` apenas para gerar segredos iniciais e armazene o resultado fora do repositório.
