"""Office background entry point: loopback Waitress behind authenticated IIS."""
import os
from .hosting import load_office_config
from .wsgi import create_app


def main():
    from waitress import serve
    config, policy = load_office_config()  # Refuse startup without office configuration.
    os.environ['RECOVERY_SOURCE'] = 'api'
    serve(create_app(policy), host='127.0.0.1', port=config.get('backendPort', 8013),
          threads=8, max_request_body_size=20000, max_request_header_size=16384,
          channel_timeout=30, expose_tracebacks=False)


if __name__ == '__main__':
    main()
