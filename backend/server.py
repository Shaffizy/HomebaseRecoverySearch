"""Loopback-only development server. Static allowlist never serves private files."""
import json
import re
from uuid import UUID
from . import activity
from .hosting import AccessPolicy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .repository import ROOT, get_repository
from .fintrak import FintrakRateLimit

STATIC = {'/': ('index.html', 'text/html; charset=utf-8'), '/index.html': ('index.html', 'text/html; charset=utf-8'), '/app.js': ('app.js', 'text/javascript; charset=utf-8'), '/comments.js': ('comments.js', 'text/javascript; charset=utf-8'), '/styles.css': ('styles.css', 'text/css; charset=utf-8'), '/assets/homebase-logo.png': ('assets/homebase-logo.png', 'image/png'), '/assets/favicon.svg': ('assets/favicon.svg', 'image/svg+xml')}


class Handler(BaseHTTPRequestHandler):
    access_policy = AccessPolicy()

    def request_allowed(self):
        return self.access_policy.allows(self.command, self.headers, self.client_address[0])

    def log_message(self, format, *args):
        pass  # Avoid writing customer search terms to console logs.

    def send_body(self, status, body, content_type='application/json; charset=utf-8'):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        # Do not allow other websites to read the loopback customer API.
        if not self.request_allowed():
            return self.send_body(403, {'error': 'Local access only.'})
        parsed = urlsplit(self.path)
        if parsed.path == '/health':
            return self.send_body(200, {'status': 'ok'})
        if re.fullmatch(r'/borrowers/[a-zA-Z0-9-]{1,64}/comments', parsed.path):
            return self.send_body(200, (ROOT / 'frontend' / 'comments.html').read_bytes(), 'text/html; charset=utf-8')
        if parsed.path in STATIC:
            filename, mime = STATIC[parsed.path]
            return self.send_body(200, (ROOT / 'frontend' / filename).read_bytes(), mime)
        try:
            if parsed.path == '/api/borrowers':
                params = parse_qs(parsed.query, keep_blank_values=True)
                query = params.get('q', [''])[0].strip()
                page = int(params.get('page', ['1'])[0])
                size = int(params.get('pageSize', ['25'])[0])
                position = params.get('position',['debit'])[0]
                sort = params.get('sort',['highest-debt'])[0]
                if sort not in ('highest-debt','name-asc','name-desc','balance-asc','balance-desc','account-asc','account-desc'):
                    return self.send_body(400, {'error':'Invalid account sort order.'})
                if position not in ('debit','credit','all'):
                    return self.send_body(400, {'error':'Choose Debit, Credit or All.'})
                if len(query) > 100 or len(query.split()) > 8 or page < 1 or page > 100000 or not 1 <= size <= 100:
                    return self.send_body(400, {'error': 'Use up to 100 characters, 8 name parts, and a page size from 1 to 100.'})
                return self.send_body(200, get_repository().search(query, page, size, position, sort))
            comments_match = re.fullmatch(r'/api/borrowers/([a-zA-Z0-9-]{1,64})/comments', parsed.path)
            if comments_match:
                record = get_repository().get(comments_match[1])
                if not record:
                    return self.send_body(404, {'error': 'Borrower not found.'})
                params = parse_qs(parsed.query)
                before = int(params['before'][0]) if 'before' in params else None
                if before is not None and before < 1:
                    raise ValueError('Invalid history cursor.')
                return self.send_body(200, activity.listing(record, before))
            match = re.fullmatch(r'/api/borrowers/([a-zA-Z0-9-]{1,64})', parsed.path)
            if match:
                record = get_repository().get(match[1])
                expected = parse_qs(parsed.query).get('customerCode',[''])[0]
                if record and expected and record.get('customerCode') != expected:
                    return self.send_body(409, {'error':'The customer attached to this account has changed. Refresh the account list.'})
                return self.send_body(200, record) if record else self.send_body(404, {'error': 'Borrower not found.'})
        except FintrakRateLimit as error:
            return self.send_body(503, {'error':str(error),'retryAfter':error.retry_after})
        except ValueError:
            return self.send_body(400, {'error': 'Invalid page or page size.'})
        except Exception:
            return self.send_body(503, {'error': 'Customer data is unavailable. Please try again.'})
        self.send_body(404, {'error': 'Not found.'})

    def do_POST(self):
        if not self.request_allowed():
            return self.send_body(403, {'error': 'Local access only.'})
        if self.headers.get_content_type() != 'application/json':
            return self.send_body(415, {'error': 'JSON required.'})
        match = re.fullmatch(r'/api/borrowers/([a-zA-Z0-9-]{1,64})/comments', urlsplit(self.path).path)
        if not match:
            return self.send_body(404, {'error': 'Not found.'})
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 1 <= length <= 20000:
                raise ValueError('Comment request is too large or empty.')
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError('Invalid comment.')
            author = 'Recovery officer'
            text, request_id = (data.get(k) for k in ('text','requestId'))
            if not all(isinstance(v, str) for v in (author,text,request_id)):
                raise ValueError('Comment and request ID are required.')
            author, text = author.strip(), text.strip()
            if not 1 <= len(author) <= 100 or not 1 <= len(text) <= 4000:
                raise ValueError('Enter a comment of up to 4,000 characters.')
            UUID(request_id)
            record = get_repository().get(match[1])
            if not record:
                return self.send_body(404, {'error': 'Borrower not found.'})
            return self.send_body(201, activity.add(record,author,text,request_id))
        except (ValueError, UnicodeError):
            return self.send_body(400, {'error': 'Invalid comment. Enter a comment of up to 4,000 characters.'})
        except Exception:
            return self.send_body(503, {'error': 'Unable to save comment. Please retry.'})


if __name__ == '__main__':
    print('Homebase Recovery Search: http://127.0.0.1:8012 (local development only)', flush=True)
    ThreadingHTTPServer(('127.0.0.1', 8012), Handler).serve_forever()
