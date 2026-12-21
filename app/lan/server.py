"""Read-only LAN JSON service for the shared Xiyou word bank.

Run manually (final phase adds a UI switch / tray / installer firewall rule)::

    python -m app.lan.server --host 0.0.0.0 --port 8765 --token <shared-secret>

Security default: binding to a non-loopback host without a token is refused
unless ``JSZX_LAN_ALLOW_OPEN=1`` is explicitly set. The server never writes the
word bank; the refresh endpoint is reserved (501) until background Xiyou jobs
and authorization are implemented.
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from .. import RELEASE_VERSION
from .word_repo import LocalWordRepository, default_db_path

API_PREFIX = '/api/v1'
VALID_TYPES = ('keyword', 'longtail', 'attribute')


def create_server(repo, host: str = '127.0.0.1', port: int = 8765, token: str = ''):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'JSZXWordBank/1.0'

        def log_message(self, fmt, *args):  # quiet by default
            if os.getenv('JSZX_LAN_VERBOSE'):
                super().log_message(fmt, *args)

        def _send(self, code: int, payload: dict):
            body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(body)

        def _ok(self, data, code: int = 200):
            self._send(code, {'ok': True, 'data': data})

        def _err(self, code: int, message: str):
            self._send(code, {'ok': False, 'error': message})

        def _authorized(self, query: dict) -> bool:
            if not self.server.token:
                return True
            header = self.headers.get('Authorization', '')
            presented = ''
            if header.startswith('Bearer '):
                presented = header[7:].strip()
            else:
                presented = query.get('token', [''])[0]
            return hmac.compare_digest(str(presented), str(self.server.token))

        def do_OPTIONS(self):  # simple CORS preflight for future browser clients
            self.send_response(204)
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
            self.send_header('Access-Control-Allow-Headers',
                            'Authorization, Content-Type')
            self.end_headers()

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip('/') or '/'
            query = parse_qs(parsed.query)
            flat = {k: v[0] for k, v in query.items()}

            if path == f'{API_PREFIX}/health':
                self._ok({'app': 'JSZX无敌标题王', 'version': RELEASE_VERSION,
                          'service': 'wordbank', 'read_only': True})
                return

            if not self._authorized(query):
                self._err(401, 'unauthorized')
                return

            try:
                if path == f'{API_PREFIX}/categories':
                    self._ok(self.server.repo.categories())
                elif path == f'{API_PREFIX}/status':
                    category = flat.get('category', '')
                    if not category:
                        self._err(400, 'missing category')
                    else:
                        self._ok(self.server.repo.status(category))
                elif path == f'{API_PREFIX}/words':
                    category = flat.get('category', '')
                    wtype = flat.get('type', 'keyword')
                    if not category:
                        self._err(400, 'missing category')
                    elif wtype not in VALID_TYPES:
                        self._err(400, f'type must be one of {VALID_TYPES}')
                    else:
                        self._ok({'category': category, 'type': wtype,
                                  'words': self.server.repo.words(category, wtype)})
                elif path == f'{API_PREFIX}/bank':
                    category = flat.get('category', '')
                    if not category:
                        self._err(400, 'missing category')
                    else:
                        self._ok({'category': category,
                                  'rows': self.server.repo.bank_rows(category)})
                else:
                    self._err(404, 'not found')
            except Exception as exc:  # never crash the LAN server on one request
                self._err(500, f'{type(exc).__name__}: {str(exc)[:200]}')

        def do_POST(self):
            parsed = urlparse(self.path)
            if parsed.path.rstrip('/') == f'{API_PREFIX}/wordbank/refresh':
                query = parse_qs(parsed.query)
                if not self._authorized(query):
                    self._err(401, 'unauthorized')
                    return
                # Reserved final phase: enqueue a host-side Xiyou refresh job,
                # honor 30-day TTL/credits, and broadcast completion.
                self._err(501, 'refresh job reserved; run on the host desktop app')
            else:
                self._err(404, 'not found')

    httpd = ThreadingHTTPServer((host, int(port)), Handler)
    httpd.repo = repo
    httpd.token = token or ''
    return httpd


def main(argv=None):
    parser = argparse.ArgumentParser(description='JSZX LAN word-bank service')
    parser.add_argument('--host', default=os.getenv('JSZX_LAN_HOST', '127.0.0.1'))
    parser.add_argument('--port', type=int, default=int(os.getenv('JSZX_LAN_PORT', '8765')))
    parser.add_argument('--token', default=os.getenv('JSZX_LAN_TOKEN', ''))
    parser.add_argument('--db', default=os.getenv('JSZX_STUDIO_DB', default_db_path()))
    args = parser.parse_args(argv)

    if args.host not in ('127.0.0.1', 'localhost', '::1') and not args.token \
            and os.getenv('JSZX_LAN_ALLOW_OPEN') != '1':
        raise SystemExit(
            '拒绝在局域网开放无令牌服务：请用 --token 设置访问密钥，'
            '或显式设置 JSZX_LAN_ALLOW_OPEN=1（不推荐）。')

    server = create_server(LocalWordRepository(args.db),
                           host=args.host, port=args.port, token=args.token)
    print(f'JSZX word-bank API on http://{args.host}:{args.port}{API_PREFIX} '
          f'(db={args.db}, auth={"on" if args.token else "off"})')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
