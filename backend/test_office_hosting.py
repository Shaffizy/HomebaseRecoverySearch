import io,json,tempfile,unittest
from pathlib import Path
from .hosting import AccessPolicy
from .office_config import generate
from .wsgi import create_app

ORIGIN='https://recovery.example.internal'
SECRET='fictional-proxy-secret-'+'a'*48

class OfficeHostingTests(unittest.TestCase):
    def test_private_ip_http_requires_explicit_opt_in_and_keeps_proxy_checks(self):
        origin='http://10.10.5.133:8014'
        with self.assertRaises(ValueError): AccessPolicy(origin,SECRET)
        for address in ('http://8.8.8.8:8014','http://recovery.example.internal:8014','http://127.0.0.1:8014'):
            with self.assertRaises(ValueError): AccessPolicy(address,SECRET,allow_office_http=True)
        policy=AccessPolicy(origin,SECRET,allow_office_http=True)
        headers={'Host':'10.10.5.133:8014','X-Recovery-Proxy-Key':SECRET,'Origin':origin}
        self.assertTrue(policy.allows('POST',headers))
        self.assertFalse(policy.allows('POST',headers|{'Origin':'http://attacker.example'}))
        self.assertFalse(policy.allows('GET',headers,peer='10.10.5.20'))
        self.assertFalse(policy.allows('GET',headers|{'X-Recovery-Proxy-Key':''}))
        self.assertEqual(self.request('/health',headers=headers,policy=policy)['status'],200)

    def test_http_config_round_trip_preserves_group_auth_without_requiring_ssl(self):
        from .hosting import load_office_config
        import xml.etree.ElementTree as ET
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            generate(root,'http://10.10.5.133:8014','EXAMPLE\\RecoveryOfficers',allow_office_http=True)
            config,policy=load_office_config(root/'private/office-hosting.json')
            self.assertTrue(config['allowOfficeHttp'])
            self.assertEqual(policy.origin,'http://10.10.5.133:8014')
            tree=ET.parse(root/'deploy/iis-site/web.config')
            self.assertIsNone(tree.find('.//access'))
            self.assertEqual(tree.find('.//authorization')[1].get('roles'),'EXAMPLE\\RecoveryOfficers')
            self.assertEqual(tree.find('.//authorization')[2].get('accessType'),'Deny')

    def request(self,path='/',method='GET',headers=None,body=b'',peer='127.0.0.1',policy=None,query=''):
        env={'REQUEST_METHOD':method,'PATH_INFO':path,'QUERY_STRING':query,'REMOTE_ADDR':peer,'wsgi.input':io.BytesIO(body),'HTTP_HOST':'127.0.0.1:8013'}
        for key,value in (headers or {}).items(): env['HTTP_'+key.upper().replace('-','_')]=value
        if body: env.update(CONTENT_TYPE='application/json',CONTENT_LENGTH=str(len(body)))
        result={}
        def start(status,headers): result.update(status=int(status.split()[0]),headers=dict(headers))
        result['body']=b''.join(create_app(policy or AccessPolicy(ORIGIN,SECRET))(env,start))
        return result

    def authorized(self,**extra):
        return {'X-Recovery-Proxy-Key':SECRET,'X-Recovery-User':'EXAMPLE\\Officer',**extra}

    def test_selected_customer_code_must_match_account_details(self):
        from unittest.mock import Mock,patch
        repository=Mock()
        repository.get.return_value={'id':'ft-0000000123','customerCode':'EXPECTED','name':'Fictional'}
        with patch('backend.server.get_repository',return_value=repository):
            wrong=self.request('/api/borrowers/ft-0000000123',headers=self.authorized(),query='customerCode=OTHER')
            self.assertEqual(wrong['status'],409)
            right=self.request('/api/borrowers/ft-0000000123',headers=self.authorized(),query='customerCode=EXPECTED')
            self.assertEqual(right['status'],200)

    def test_office_denies_direct_spoofed_or_missing_auth(self):
        for headers in ({}, {'X-Recovery-User':'EXAMPLE\\Officer'}, {'X-Recovery-Proxy-Key':'wrong','X-Recovery-User':'EXAMPLE\\Officer'}):
            self.assertEqual(self.request(headers=headers)['status'],403)
        self.assertEqual(self.request(headers=self.authorized(),peer='10.0.0.8')['status'],403)
        self.assertEqual(self.request(headers=self.authorized(Host='attacker.example'))['status'],403)

    def test_authorized_iis_routes_static_and_health(self):
        result=self.request(headers=self.authorized(Host='recovery.example.internal'))
        self.assertEqual(result['status'],200)
        self.assertIn(b'Recovery Search',result['body'])
        self.assertEqual(result['headers']['Cache-Control'],'no-store')
        self.assertEqual(self.request('/health',headers=self.authorized())['status'],200)
        self.assertEqual(self.request('/private/fintrak.json',headers=self.authorized())['status'],404)

    def test_post_origin_and_body_validation(self):
        body=json.dumps({'text':'','requestId':'invalid'}).encode()
        self.assertEqual(self.request('/api/borrowers/ft-123/comments','POST',self.authorized(Origin='https://attacker.example'),body)['status'],403)
        self.assertEqual(self.request('/api/borrowers/ft-123/comments','POST',self.authorized(Origin=ORIGIN),body)['status'],400)

    def test_office_config_cannot_fall_back_to_open_access(self):
        for origin,secret in [('http://recovery.example.internal',SECRET),(ORIGIN,'short')]:
            with self.assertRaises(ValueError): AccessPolicy(origin,secret)

    def test_config_and_iis_authorization_generation(self):
        import xml.etree.ElementTree as ET
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            result=generate(root,ORIGIN,'EXAMPLE\\RecoveryOfficers')
            config=json.loads((root/'private/office-hosting.json').read_text())
            self.assertNotIn('proxySecret',result)
            policy=AccessPolicy(config['publicOrigin'],config['proxySecret'],config['backendPort'])
            self.assertTrue(policy.allows('GET',{'Host':'127.0.0.1:8013','X-Recovery-Proxy-Key':config['proxySecret'],'X-Recovery-User':'EXAMPLE\\Officer'}))
            tree=ET.parse(root/'deploy/iis-site/web.config')
            self.assertIsNone(tree.find('.//access'))
            auth=tree.find('./system.webServer/security/authorization')
            self.assertEqual(auth[1].get('roles'),'EXAMPLE\\RecoveryOfficers')
            self.assertEqual(auth[2].get('accessType'),'Deny')
            self.assertEqual(tree.find('.//action').get('url'),'http://127.0.0.1:8013/{R:1}')

    def test_explicit_default_https_port_is_normalized(self):
        policy=AccessPolicy(ORIGIN+':443',SECRET)
        self.assertEqual(policy.origin,ORIGIN)
        self.assertTrue(policy.allows('POST',{'Host':'recovery.example.internal','X-Recovery-Proxy-Key':SECRET,'Origin':ORIGIN}))

    def test_local_preview_remains_local(self):
        policy=AccessPolicy()
        self.assertEqual(self.request(headers={'Host':'127.0.0.1:8012'},policy=policy)['status'],200)
        self.assertEqual(self.request(headers={'Host':'recovery.example.internal'},policy=policy)['status'],403)
