"""Site Respawn com proxy da consulta pública de OS, compatível com o modelo DJ."""
import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

PANEL_API = os.environ.get('PANEL_API', 'http://127.0.0.1:8000').rstrip('/')
HOST = os.environ.get('HOST', '127.0.0.1')
PORT = int(os.environ.get('PORT', '5501'))
SITE_ORIGIN = os.environ.get('SITE_ORIGIN', 'https://respawn.tec.br').rstrip('/')
ROOT = Path(__file__).resolve().parent
ENDPOINT = '/api/public/os-consulta'


def _panel_api_is_allowed(value):
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    return parsed.scheme in ('http', 'https') and bool(parsed.hostname)


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, fmt, *args):
        # Nunca registrar documento ou corpo da consulta.
        super().log_message(fmt, *args)

    def _json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self._response(status, body, 'application/json; charset=utf-8')

    def _response(self, status, body, content_type):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != ENDPOINT:
            self._json(404, {'status': False, 'message': 'Rota não encontrada.'})
            return
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            length = 0
        if not 0 < length <= 4096:
            self._json(400, {'status': False, 'message': 'Requisição inválida.'})
            return
        try:
            data = json.loads(self.rfile.read(length))
            numero, documento = data.get('numero', ''), data.get('documento', '')
            if not isinstance(numero, str) or not isinstance(documento, str):
                raise ValueError()
            if not numero.isascii() or not numero.isdigit() or len(numero) > 20:
                raise ValueError()
            if not documento.isascii() or not documento.isdigit() or len(documento) not in (11, 14):
                raise ValueError()
        except (ValueError, TypeError, AttributeError, UnicodeDecodeError):
            self._json(400, {'status': False, 'message': 'Confira o número da OS e o CPF/CNPJ.'})
            return
        if not _panel_api_is_allowed(PANEL_API):
            self._json(502, {'status': False, 'message': 'Consulta temporariamente indisponível.'})
            return
        request = Request(PANEL_API + ENDPOINT,
                          data=json.dumps({'numero': numero, 'documento': documento}).encode(),
                          headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                     'Origin': SITE_ORIGIN,
                     # Pin the upstream tenant; never trust a client supplied company slug.
                     'Host': 'respawntech.tamanini.dev.br'}, method='POST')
        try:
            # PANEL_API is allowlisted as HTTP(S), and urllib rejects non-HTTP redirects.
            with urlopen(request, timeout=10) as response:  # nosec B310
                payload = json.loads(response.read(1024 * 1024))
                self._json(response.status, payload)
        except HTTPError as error:
            if error.code < 500:
                self._json(error.code, {'status': False, 'message': 'Não foi possível localizar a OS com os dados informados.'})
            else:
                self._json(502, {'status': False, 'message': 'Consulta temporariamente indisponível.'})
        except (URLError, TimeoutError, OSError, ValueError):
            self._json(502, {'status': False, 'message': 'Consulta temporariamente indisponível.'})

    def do_GET(self):
        path = urlsplit(self.path).path
        if path.startswith('/api/'):
            self._json(405, {'status': False, 'message': 'Utilize POST.'})
            return
        # Publicar apenas arquivos do site, sem expor configurações e código Python.
        allowed = path in ('/', '/index.html', '/os', '/os/', '/os/index.html', '/robots.txt', '/sitemap.xml', '/favicon.svg', '/respawn-identidade.png', '/circuit.jpg') or path.startswith(('/css/', '/js/', '/assets/', '/fonts/'))
        if not allowed or '..' in path or '\\' in path:
            self.send_error(404)
            return
        return super().do_GET()

    def list_directory(self, path):
        self.send_error(404)
        return None


if __name__ == '__main__':
    print(f'Respawn Tech: http://{HOST}:{PORT}/', flush=True)
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
