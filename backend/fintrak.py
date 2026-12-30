"""Read-only FinTrak transport. Never expose raw customer-view fields to the UI."""
import json
import os
import threading
import time
from decimal import Decimal
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

CONFIG_PATH = Path(__file__).resolve().parents[1] / 'private' / 'fintrak.json'


class FintrakError(RuntimeError):
    pass


class FintrakRateLimit(FintrakError):
    def __init__(self, retry_after=900):
        self.retry_after = max(1,min(3600,int(retry_after)))
        super().__init__('The bank API request limit was reached. Please wait before trying again.')


_RATE_LOCK = threading.Lock()
_RETRY_AT = 0


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Do not forward the integration key to a redirect target.
        return None


class FintrakClient:
    def __init__(self, base_url, api_key, opener=None):
        parsed = urlsplit(base_url)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise FintrakError('Invalid FinTrak base URL.')
        if not api_key or '\n' in api_key or '\r' in api_key:
            raise FintrakError('FinTrak API key is missing or invalid.')
        self.base_url = base_url.rstrip('/')
        self.api_key = api_key
        self.opener = opener or build_opener(NoRedirect())

    def _read(self, path, envelope=False):
        global _RETRY_AT
        with _RATE_LOCK:
            remaining = _RETRY_AT - time.monotonic()
        if remaining > 0:
            raise FintrakRateLimit(int(remaining)+1)
        request = Request(self.base_url + path, headers={'x-api-key': self.api_key, 'Accept': 'application/json'}, method='GET')
        try:
            with self.opener.open(request, timeout=10) as response:
                raw = response.read(5_000_001)
            if len(raw) > 5_000_000:
                raise FintrakError('FinTrak response exceeded the supported size.')
            payload = json.loads(raw, parse_float=Decimal)
            if not isinstance(payload, dict) or payload.get('success') is not True or not isinstance(payload.get('data'), list) or not all(isinstance(v, dict) for v in payload['data']):
                raise FintrakError('FinTrak returned an unsupported response format.')
            return payload if envelope else payload['data']
        except HTTPError as error:
            if error.code == 429:
                try:
                    delay = int(error.headers.get('Retry-After') or error.headers.get('RateLimit-Reset') or 900)
                except (ValueError,TypeError,AttributeError):
                    delay = 900
                limited = FintrakRateLimit(delay)
                with _RATE_LOCK:
                    _RETRY_AT = max(_RETRY_AT,time.monotonic()+limited.retry_after)
                raise limited from None
            messages = {401:'FinTrak rejected the API key.',403:'FinTrak denied access for this key.',404:'FinTrak endpoint or customer was not found.',503:'FinTrak integration is unavailable.'}
            raise FintrakError(messages.get(error.code, f'FinTrak returned HTTP {error.code}.')) from None
        except (URLError, TimeoutError, OSError):
            raise FintrakError('Cannot reach the FinTrak API. Check the office network and API service.') from None
        except (ValueError, UnicodeError):
            raise FintrakError('FinTrak returned invalid JSON.') from None

    @staticmethod
    def _code(value):
        if not isinstance(value,str) or not value.strip() or len(value.strip()) > 50 or any(ord(c)<32 for c in value):
            raise FintrakError('Supply a customer code of 1 to 50 characters.')
        return value.strip()

    def customer(self, code):
        return self._read('/api/fintrak/customers/' + quote(self._code(code), safe=''))

    def customer_summary(self, code):
        return self._read('/api/fintrak/customers/' + quote(self._code(code), safe='') + '/summary')

    def accounts(self, code):
        return self._read('/api/fintrak/casa?' + urlencode({'customerCode': self._code(code)}))


    def account_lookup(self, account_number):
        return self._read('/api/fintrak/accountLookup?' + urlencode({'accountNumber': self._code(account_number)}))

    def list_accounts(self, page, page_size):
        if type(page) is not int or not 1 <= page <= 21474836 or type(page_size) is not int or not 1 <= page_size <= 100:
            raise ValueError('Invalid account pagination.')
        result = self._read('/api/fintrak/accounts?' + urlencode({'page':page,'pageSize':page_size}), envelope=True)
        if (type(result.get('totalCount')) is not int or result['totalCount'] < 0
                or type(result.get('page')) is not int or result['page'] != page
                or type(result.get('pageSize')) is not int or result['pageSize'] != page_size
                or len(result['data']) > page_size or len(result['data']) > result['totalCount']):
            raise FintrakError('FinTrak returned invalid account pagination.')
        return result


def configured_client():
    config = {}
    if CONFIG_PATH.exists():
        try:
            config = json.loads(CONFIG_PATH.read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            raise FintrakError('Private FinTrak configuration could not be read.') from None
    return FintrakClient(os.environ.get('RECOVERY_API_BASE_URL') or config.get('baseUrl',''), os.environ.get('RECOVERY_API_KEY') or config.get('apiKey',''))


if __name__ == '__main__':
    # One deliberately nonexistent code verifies transport/auth without enumerating customers.
    try:
        data = configured_client().accounts('RECOVERY_CONNECTION_CHECK')
        print(json.dumps({'connection':'accepted','returnedRows':len(data)}))
    except FintrakError as error:
        print(str(error))
        raise SystemExit(1)
