"""Request policy for local preview and authenticated IIS office hosting."""
import hmac
import ipaddress
import json
from pathlib import Path
from urllib.parse import urlsplit
from .repository import ROOT

CONFIG = ROOT / 'private' / 'office-hosting.json'


class AccessPolicy:
    def __init__(self, origin=None, secret=None, backend_port=8013):
        self.origin = origin
        self.secret = secret
        if origin:
            parsed = urlsplit(origin)
            if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('', '/'):
                raise ValueError('Office hosting requires an HTTPS origin without a path.')
            if not isinstance(secret, str) or len(secret) < 40:
                raise ValueError('Office proxy secret is missing or too short.')
            if not isinstance(backend_port, int) or not 1024 <= backend_port <= 65535:
                raise ValueError('Invalid office backend port.')
            port = parsed.port
            self.origin = 'https://' + parsed.hostname.lower() + (f':{port}' if port not in (None, 443) else '')
            self.hosts = {parsed.netloc.lower(), urlsplit(self.origin).netloc, f'127.0.0.1:{backend_port}', f'localhost:{backend_port}'}
        else:
            self.hosts = {'127.0.0.1:8012', 'localhost:8012'}

    def allows(self, method, headers, peer='127.0.0.1'):
        if headers.get('Host', '').lower() not in self.hosts:
            return False
        if headers.get('Sec-Fetch-Site') == 'cross-site':
            return False
        if self.origin:
            try:
                if not ipaddress.ip_address(peer).is_loopback:
                    return False
            except ValueError:
                return False
            supplied = headers.get('X-Recovery-Proxy-Key', '')
            if not hmac.compare_digest(supplied.encode('utf-8'), self.secret.encode('utf-8')):
                return False
        if method == 'POST':
            origin = headers.get('Origin')
            allowed = {self.origin} if self.origin else {'http://127.0.0.1:8012', 'http://localhost:8012'}
            if origin and origin.lower() not in allowed:
                return False
        return True


def load_office_config(path=CONFIG):
    config = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    policy = AccessPolicy(config['publicOrigin'], config['proxySecret'], config.get('backendPort', 8013))
    return config, policy
