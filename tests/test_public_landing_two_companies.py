"""Publicação de ZIPs estáticos, assets anônimos e isolamento entre empresas."""
import tempfile
import unittest

from zokyo_test_support import publish_test_bundle

from app import create_app
from app.extensions import db
from app.models import Organization, TenantSite


class PublicLandingTwoCompaniesTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app('development')
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app.config.update(TESTING=True, SITES_UPLOAD_FOLDER=folder.name)
        with self.app.app_context():
            db.create_all()
            db.session.add_all([Organization(id=1, nome='Empresa Alpha', slug='alpha', subdomain='alpha'),
                                Organization(id=2, nome='Empresa Beta', slug='beta', subdomain='beta')])
            db.session.add_all([TenantSite(organization_id=1, site_enabled=True),
                                TenantSite(organization_id=2, site_enabled=True)])
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def publish(self, org_id, html, assets=None):
        with self.app.app_context():
            site = TenantSite.query.filter_by(organization_id=org_id).one()
            publish_test_bundle(site, html, assets)

    def get(self, host, path='/'):
        return self.app.test_client().get(path, headers={'Host': host + '.tamanini.dev.br'})

    def test_landing_da_empresa_alpha_renderiza_conteudo_diferente_da_empresa_beta(self):
        self.publish(1, '<h1>Assistencia Alpha</h1>')
        self.publish(2, '<h1>Tecnica Beta</h1>')
        response = self.get('alpha')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b'<h1>Assistencia Alpha</h1>')
        self.assertNotIn(b'Tecnica Beta', response.data)

    def test_landing_da_empresa_beta_renderiza_conteudo_diferente_da_empresa_alpha(self):
        self.publish(1, '<h1>Assistencia Alpha</h1>', {'alpha.txt': 'privado deste site'})
        self.publish(2, '<h1>Tecnica Beta</h1>')
        response = self.get('beta')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b'<h1>Tecnica Beta</h1>')
        self.assertEqual(self.get('beta', '/alpha.txt').status_code, 404)

    def test_site_sem_bundle_nao_gera_landing_automatica(self):
        root = self.get('alpha')
        self.assertEqual(root.status_code, 302)
        self.assertTrue(root.headers['Location'].endswith('/login'))
        self.assertEqual(self.get('alpha', '/style.css').status_code, 404)

    def test_html_e_assets_publicados_sao_acessiveis_sem_login(self):
        html = '<h1>Nossos serviços</h1><section id="contato">Contato Joinville SC</section>'
        self.publish(1, html, {'css/style.css': 'body{color:red}', 'js/main.js': 'window.loaded=true;'})
        response = self.get('alpha')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), html)
        css = self.get('alpha', '/css/style.css')
        self.assertEqual(css.status_code, 200)
        self.assertEqual(css.data, b'body{color:red}')
        self.assertEqual(self.get('alpha', '/js/main.js').status_code, 200)
        self.assertNotIn('Location', css.headers)
