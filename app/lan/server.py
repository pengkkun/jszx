"""LAN word bank. Only managed hosts can populate missing, preconfigured groups."""
from __future__ import annotations

import argparse
import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from .. import RELEASE_VERSION
from ..xiyou_keywords import CreditsExhausted
from .word_repo import LocalWordRepository, default_db_path

API_PREFIX = '/api/v1'
VALID_TYPES = ('keyword', 'longtail', 'attribute')


def create_server(repo, host: str = '127.0.0.1', port: int = 8765, token: str = ''):
    if host not in ('127.0.0.1', 'localhost', '::1') and not token:
        raise ValueError('局域网共享必须设置访问密钥')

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
            return hmac.compare_digest(presented.encode(), self.server.token.encode())

        def do_GET(self):
            parsed = urlparse(self.path)
            path = parsed.path.rstrip('/') or '/'
            query = parse_qs(parsed.query)
            flat = {k: v[0] for k, v in query.items()}

            if path == f'{API_PREFIX}/health':
                self._ok({'app': 'JSZX无敌标题王', 'version': RELEASE_VERSION,
                          'service': 'wordbank', 'read_only': not hasattr(self.server.repo, 'refresh')})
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
                elif path == f'{API_PREFIX}/aba':
                    self._ok(self.server.repo.aba_board(flat.get('category', '')))
                elif path == f'{API_PREFIX}/bank':
                    category = flat.get('category', '')
                    if not category:
                        self._err(400, 'missing category')
                    else:
                        self._ok({'category': category,
                                  'rows': self.server.repo.bank_rows(category)})
                else:
                    self._err(404, 'not found')
            except ValueError:
                self._err(400, 'invalid category')
            except Exception:
                self._err(500, 'word bank unavailable')

        def do_POST(self):
            parsed = urlparse(self.path)
            if parsed.path.rstrip('/') == f'{API_PREFIX}/wordbank/refresh':
                query = parse_qs(parsed.query)
                if not self._authorized(query):
                    self._err(401, 'unauthorized')
                    return
                if not hasattr(self.server.repo, 'refresh'):
                    self._err(501, 'read-only host')
                    return
                if not self.server.token:
                    self._err(403, 'host token required')
                    return
                category = query.get('category', [''])[0]
                try:
                    self._ok(self.server.repo.refresh(category))
                except CreditsExhausted:
                    self._err(402, 'insufficient credits')
                except Exception:
                    self._err(503, 'word bank unavailable')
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
