"""WSGI adapter reusing the existing HTTP routes under a production WSGI server."""
from email.message import Message
from http import HTTPStatus
from io import BytesIO
from .hosting import AccessPolicy
from .server import Handler


class WsgiHandler(Handler):
    def __init__(self, environ, policy):
        self.command = environ['REQUEST_METHOD']
        self.path = environ.get('PATH_INFO', '/')
        if environ.get('QUERY_STRING'):
            self.path += '?' + environ['QUERY_STRING']
        self.client_address = (environ.get('REMOTE_ADDR', ''), 0)
        self.headers = Message()
        for key, value in environ.items():
            if key.startswith('HTTP_'):
                self.headers[key[5:].replace('_', '-')] = value
        for key, header in [('CONTENT_TYPE', 'Content-Type'), ('CONTENT_LENGTH', 'Content-Length')]:
            if environ.get(key):
                self.headers[header] = environ[key]
        self.rfile = environ['wsgi.input']
        self.wfile = BytesIO()
        self.access_policy = policy
        self.status = 500
        self.response_headers = []

    def send_response(self, code, message=None):
        self.status = code
        self.response_headers = []

    def send_header(self, name, value):
        self.response_headers.append((name, str(value)))

    def end_headers(self):
        pass


def create_app(policy=None):
    policy = policy or AccessPolicy()
    def application(environ, start_response):
        handler = WsgiHandler(environ, policy)
        if handler.command == 'GET':
            handler.do_GET()
        elif handler.command == 'POST':
            handler.do_POST()
        else:
            handler.send_body(405, {'error': 'Method not allowed.'})
        start_response(f'{handler.status} {HTTPStatus(handler.status).phrase}', handler.response_headers)
        return [handler.wfile.getvalue()]
    return application
