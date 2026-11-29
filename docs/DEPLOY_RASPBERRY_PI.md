# Deploy Zokyo no Raspberry Pi

## Host e endereços

Em 29/11/2026, o perfil Ethernet do NetworkManager foi configurado com IPv4 manual. `192.168.100.250/24` é o único IPv4 da interface `eth0`, com gateway e DNS em `192.168.100.1`. O SSH pela LAN foi validado no `.250` e o readiness público respondeu HTTP 200. A faixa dinâmica do roteador ainda precisa ser confirmada para excluir ou reservar o `.250` e evitar conflitos futuros.

O deploy do Pi `192.168.100.250` usa o MariaDB e Nginx já existentes e o Cloudflare Tunnel ativo. O hostname de entrada do produto é `zokyo.tamanini.dev.br`; empresas usam subdomínios de um nível, como `empresa.tamanini.dev.br`. O código mantém `TENANT_BASE_DOMAIN=tamanini.dev.br`, e reserva `zokyo`, `www` e `pietro` para os sites da plataforma já existentes.

O Cloudflare Tunnel encaminha ambos os hosts ao Nginx local. O TLS público termina no Cloudflare; o Nginx só aceita conexões locais e encaminha para Gunicorn em `127.0.0.1:8000`. DNS exige um CNAME do host `zokyo` e um wildcard `*.tamanini.dev.br` para o tunnel.

## Arquitetura do Pi

- Raspberry Pi 3B+, Debian 13 arm64, 905 MiB de RAM visíveis e 9,7 GiB livres na inspeção de 17/11/2026.
- Deploy nativo, sem Docker: o Pi já tinha Nginx, MariaDB, Cloudflare Tunnel e o serviço systemd `zokyo`.
- O release fica em `~/sites/Zokyo/releases/<revisão>`; `.env` e `instance` são symlinks para a instalação persistente. `~/sites/Zokyo/current` aponta para o release ativo; trocar esse symlink permite rollback sem mover o banco ou uploads.
- Gunicorn usa um worker por causa dos recursos do Pi. Backups cifrados ficam em `/home/tamanini/backups/zokyo`, diretório `root:root` modo `0700`; os artefatos são `0600`, com retenção local de 14 dias.
- A chave de backup fica em `/etc/zokyo-secrets/backup.key`, root-owned e modo `0600`, fora do diretório de aplicação. O `.env` contém somente `BACKUP_ENCRYPTION_KEY_FILE` com esse caminho. `zokyo.service` e `zokyo-scheduler.service` removem qualquer `BACKUP_ENCRYPTION_KEY` do ambiente dos processos; o usuário `tamanini` não consegue ler o arquivo protegido. Para backup/restore manual, execute o script como root para que leia a chave, usando `--env-file /home/tamanini/sites/Zokyo/current/.env` para obter o `DATABASE_URL`; os artefatos ficam em diretório restrito. A unidade `zokyo-scheduler.service` permanece desativada até homologar notificações/e-mails e políticas de retenção.
- Timers systemd separados fazem backup cifrado do MariaDB às 02:15, de toda a pasta persistente `instance` às 02:35 e verificam atualidade/metadata às 04:00 (horário local). Cada classe de artefato tem retenção de 14 dias. Verifique com `systemctl list-timers 'zokyo-backup-*'` e `systemctl status zokyo-backup-database.service zokyo-backup-storage.service zokyo-backup-freshness.service`.
- `nftables` nega entrada por padrão e aceita SSH/HTTP somente da LAN `192.168.100.0/24`; SSH por senha e login root estão desativados. Configurações versionadas em `deploy/raspberry-pi/`. Confirmar regras de acesso do roteador separadamente antes de qualquer alteração nele.

**Limite operacional:** os backups estão no mesmo Pi. Configure uma cópia externa e armazene uma cópia da chave em cofre externo antes de considerar a recuperação contra perda do host atendida. O teste de restore MariaDB desta revisão usou apenas dump e schema sintéticos; os backups reais foram verificados com `--verify-only`, sem importar dados de produção.

## Procedimento de atualização

1. Salvar dump MariaDB, configuração `.env`, código atual e configurações de Nginx/tunnel.
2. Extrair o release em diretório separado e instalar `requirements-prod.lock` no arm64.
3. Verificar `flask db current`, `flask db heads`, compilação e configuração de produção.
4. Aplicar `flask db upgrade`, confirmar `flask db check` e conferir contagens de registros.
5. Trocar `WorkingDirectory` e `ExecStart` do serviço `zokyo` por um drop-in systemd reversível.
6. Instalar este virtual host, validar `nginx -t` e recarregar Nginx.
7. Adicionar o hostname e wildcard à ingress list do tunnel, validar a configuração e criar os registros DNS com `cloudflared tunnel route dns`.
8. Validar HTTPS externo, login, portal público e um subdomínio de empresa; acompanhar logs antes de remover qualquer release anterior.

Não remova a versão anterior, o dump nem uploads até concluir um ciclo de uso. O deploy técnico não substitui teste com assistência real, política de backup externo nem aprovação comercial.
