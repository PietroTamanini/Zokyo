# Respawn Tech — site público e consulta de OS

Mesmo modelo técnico do projeto DJ: HTML, CSS, JavaScript, `/os/`, servidor Python com proxy e Docker. Não precisa de Node, npm ou compilação. Mantém a identidade Respawn e os seis serviços, incluindo lava e seca e ar-condicionado.

## Rodar no computador

Requer Python 3.10 ou superior. Abra o terminal dentro desta pasta:

```sh
python server.py
```

- Início: http://127.0.0.1:5501/
- Consulta: http://127.0.0.1:5501/os/

A DJ pode continuar na porta 5500; a Respawn usa 5501 por padrão.

## Conectar ao sistema de OS

A integração segue o contrato presente no arquivo da DJ:

`POST /api/public/os-consulta`

```json
{"numero":"2668","documento":"00000000000"}
```

O navegador consulta o próprio domínio. `server.py` encaminha a solicitação ao sistema indicado por `PANEL_API` (padrão: `http://127.0.0.1:8000`). O arquivo enviado da DJ não contém o sistema Zokyo nem o banco de dados; portanto, eles não estão neste pacote. Sem a API em execução, a página informa indisponibilidade e não inventa resultados.

Resposta de sucesso esperada:

```json
{
  "status": true,
  "result": {
    "numero": "2668",
    "status_label": "Em análise",
    "cliente": "Nome retornado pelo sistema",
    "equipamento": "Notebook",
    "entrada": "2026-11-17",
    "previsao": null,
    "saida": null,
    "garantia_dias": null
  }
}
```

Retorno de consulta sem correspondência: `{"status":false,"message":"Confira os dados."}`. Datas e garantia ausentes aparecem como não definidas ou para consultar a equipe; não há garantia de 90 dias presumida.

### Variáveis de ambiente

| Variável | Padrão | Função |
|---|---|---|
| `PANEL_API` | `http://127.0.0.1:8000` | URL interna do sistema de OS |
| `SITE_ORIGIN` | `https://respawn.tec.br` | Origem enviada à API para identificar/autorizar o site Respawn |
| `HOST` | `127.0.0.1` | Interface do servidor |
| `PORT` | `5501` | Porta do site |

Linux:

```sh
PANEL_API=http://127.0.0.1:8000 SITE_ORIGIN=https://respawn.tec.br python server.py
```

PowerShell:

```powershell
$env:PANEL_API="http://127.0.0.1:8000"
$env:SITE_ORIGIN="https://respawn.tec.br"
python server.py
```

Se o sistema atende DJ e Respawn, configure no backend a associação da origem `https://respawn.tec.br` à empresa Respawn e a separação das ordens por empresa. O nome exato dessa configuração não consta no projeto DJ enviado. Não aponte uma API exclusiva da DJ para a Respawn sem ajustar o backend. A página usa o mesmo contrato da DJ, sem criar um identificador de empresa arbitrário.

## Docker

```sh
docker build -t respawn-tech .
docker run --rm -p 5501:5500 -e PANEL_API=http://app:8000 -e SITE_ORIGIN=https://respawn.tec.br --network SUA_REDE respawn-tech
```

`app:8000` precisa ser o serviço do sistema de OS acessível na rede Docker escolhida. Não é outro site estático.

## Publicação com Nginx

Você também pode servir a pasta estática no Nginx e encaminhar somente a consulta ao backend. Exemplo de trecho dentro do servidor HTTPS da Respawn:

```nginx
location = /api/public/os-consulta {
    proxy_pass http://127.0.0.1:8000/api/public/os-consulta;
    proxy_set_header Host $host;
    proxy_set_header Origin https://respawn.tec.br;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    add_header Cache-Control "no-store" always;
}
```

A raiz estática deve expor os arquivos do site, não configurações privadas do servidor. `assets/js/config.js` deixa `apiBase` vazio para usar o mesmo domínio. O resultado da consulta não é salvo em localStorage, enviado automaticamente ao WhatsApp ou incluído na URL.

## Estrutura

- `index.html`, `css/style.css`, `js/main.js`: página inicial e suas interações.
- `os/index.html`: consulta por número e CPF/CNPJ.
- `assets/js/config.js`: configuração pública e catálogo dos serviços.
- `assets/js/os-consulta.js`: validação, chamada da API e apresentação do resultado.
- `assets/css/os-consulta.css`: aparência da consulta na identidade Respawn.
- `server.py`, `Dockerfile`: servidor e empacotamento.
- `assets/plates/`, `fonts/`, `respawn-identidade.png`: imagens e fontes locais.

Verificação local: páginas e arquivos estáticos; validação dos campos; proxy e contrato com API simulada de teste; tratamento de indisponibilidade. Não foi possível validar ordens reais porque o backend e o banco não vieram no arquivo DJ.

## Contato e imagens

WhatsApp confirmado da Respawn: **(47) 99959-6049** (`5547999596049`). O botão Abrir WhatsApp leva a mensagem preparada para a conversa; o envio é feito pelo visitante. Instagram permanece como rede social adicional.

Lava e seca e ar-condicionado possuem imagens ilustrativas próprias, em PNG e WebP, incluídas em `assets/plates/`.

A seção de contato inclui os botões **Chamar no WhatsApp** e **Ligar agora**, seguindo a função da referência DJ. No formulário, **Continuar no WhatsApp** leva equipamento e descrição preenchidos para a conversa; o visitante confirma o envio no aplicativo.
