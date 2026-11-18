# Checklist de go-live

Use este checklist em staging e novamente antes de liberar produção. Registre responsável, data e evidência para cada item; não marque por suposição. O modelo de registro está em [Homologacao e evidencias](HOMOLOGACAO_EVIDENCIAS.md).

## Estado observado no Raspberry Pi — 2026-11-18

Este registro é evidência pontual do host e não equivale a aprovação de go-live. Serviço nativo `zokyo` ativo; Nginx, MariaDB, Redis e Cloudflare Tunnel ativos. `nginx -t` passou. Pelo Nginx local, `/healthz`, `/readyz` e as páginas de login dos dois tenants retornaram 200; as URLs públicas retornaram 403 do Cloudflare Access nesta sessão, portanto a validação pública autenticada segue pendente. `flask db check` não encontrou operações de migration e `privacy-encryption-audit --strict` reportou 0 valores legados em claro e 0 ciphertexts ilegíveis. MariaDB escuta em `127.0.0.1:3306`; Redis e Gunicorn também escutam em loopback. O serviço SSH escuta em todas as interfaces e não há UFW instalado nem regras nftables visíveis; confirmar exposição do SSH no roteador e definir firewall em janela de manutenção. `apt` listou 151 pacotes atualizáveis, incluindo atualizações de segurança; não foram aplicados para evitar reinicialização/manutenção não planejada. `production-check --strict-integrations` continua reprovando somente a integração Meta do WhatsApp Cloud. Não há timer nem remoto externo homologado para backup; `zokyo-scheduler.service` permanece desativado.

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
- [ ] Todos os administradores configuraram TOTP e guardaram códigos de recuperação.
- [x] MariaDB não está exposta publicamente segundo o bind observado (`127.0.0.1:3306`); Nginx não encaminha a porta SQL.
- [~] Firewall, SSH, atualizações do host e acesso administrativo revisados parcialmente: SSH escuta na porta 22 em todas as interfaces, UFW ausente, sem regras nftables observadas; 151 pacotes atualizáveis. Confirmar exposição no roteador e executar manutenção planejada.
- [~] `production-check --strict-integrations` executado; reprovou apenas `WHATSAPP_CLOUD` por ausência de credenciais Meta.

## Dados e recuperação

- [x] Migrations executadas e `flask --app wsgi:app db check` sem divergência no Pi em 2026-11-18.
- [x] `flask --app wsgi:app privacy-encryption-audit --strict` retornou zero campos em claro e zero ciphertexts ilegíveis no banco de produção em 2026-11-18; backups antigos não foram avaliados nesta execução.
- [ ] Backup de banco e uploads executado, criptografado e enviado para destino externo.
- [ ] Restore completo realizado em ambiente descartável.
- [ ] RPO/RTO e responsáveis confirmados conforme [recuperação de desastre](DISASTER_RECOVERY.md).
- [ ] Alertas de backup falho e vencido testados.

## Integrações

- [ ] SMTP enviou recuperação de senha real para endereço controlado.
- [ ] Canal operacional recebeu alerta de teste.
- [ ] WhatsApp oficial entregou mensagem de homologação ou o uso somente manual foi aprovado.
- [ ] `PUBLIC_BASE_URL`, links do portal e assets usam o domínio HTTPS final.
- [ ] Gateway de cobrança foi homologado, se a cobrança recorrente estiver habilitada.

## Observabilidade e desempenho

- [ ] `/healthz` e `/readyz` retornam sucesso pelo endereço público esperado.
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
