"""Generate private IIS/office configuration; never print the proxy secret."""
import argparse
import json
import secrets
import xml.etree.ElementTree as ET
from pathlib import Path
from .hosting import AccessPolicy
from .repository import ROOT


def generate(root, origin, windows_group, backend_port=8013, allow_office_http=False):
    secret = secrets.token_urlsafe(48)
    policy = AccessPolicy(origin, secret, backend_port, allow_office_http)
    if not windows_group.strip() or windows_group.strip() == '*':
        raise ValueError('An explicit approved Windows group is required.')
    root = Path(root)
    private = root / 'private'
    site = root / 'deploy' / 'iis-site'
    private.mkdir(parents=True, exist_ok=True)
    site.mkdir(parents=True, exist_ok=True)
    config = {'publicOrigin':policy.origin, 'proxySecret':secret, 'backendPort':backend_port, 'windowsGroup':windows_group}
    if allow_office_http:
        config['allowOfficeHttp'] = True
    (private / 'office-hosting.json').write_text(json.dumps(config, indent=2), encoding='utf-8')
    tree = ET.Element('configuration')
    web = ET.SubElement(tree, 'system.webServer')
    security = ET.SubElement(web, 'security')
    # access/sslFlags is set in ApplicationHost.config at this site's location.
    # It is commonly locked against delegation to a site's web.config.
    auth = ET.SubElement(security, 'authorization')
    ET.SubElement(auth, 'clear')
    ET.SubElement(auth, 'add', {'accessType':'Allow', 'roles':windows_group})
    ET.SubElement(auth, 'add', {'accessType':'Deny', 'users':'*'})
    rewrite = ET.SubElement(web, 'rewrite')
    rules = ET.SubElement(rewrite, 'rules')
    rule = ET.SubElement(rules, 'rule', {'name':'Recovery backend', 'stopProcessing':'true'})
    ET.SubElement(rule, 'match', {'url':'(.*)'})
    variables = ET.SubElement(rule, 'serverVariables')
    ET.SubElement(variables, 'set', {'name':'HTTP_X_RECOVERY_PROXY_KEY', 'value':secret, 'replace':'true'})
    ET.SubElement(rule, 'action', {'type':'Rewrite', 'url':f'http://127.0.0.1:{backend_port}/{{R:1}}', 'appendQueryString':'true'})
    ET.SubElement(web, 'caching', {'enabled':'false', 'enableKernelCache':'false'})
    ET.indent(tree)
    ET.ElementTree(tree).write(site / 'web.config', encoding='utf-8', xml_declaration=True)
    return {'publicOrigin':policy.origin, 'backendPort':backend_port, 'sitePath':str(site)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--origin', required=True)
    parser.add_argument('--windows-group', required=True)
    parser.add_argument('--backend-port', type=int, default=8013)
    parser.add_argument('--allow-office-http', action='store_true')
    args = parser.parse_args()
    print(json.dumps(generate(ROOT, args.origin, args.windows_group, args.backend_port, args.allow_office_http)))
