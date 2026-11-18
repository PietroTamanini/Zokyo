"""SEO de HTML publicado e arquivos de descoberta por domínio de empresa."""
import tempfile
import unittest

from zokyo_test_support import publish_test_bundle

from app import create_app
from app.extensions import db
from app.models import Organization, TenantSite

ALPHA_HTML = '''<!doctype html><title>Empresa Alpha | Tecnologia</title>
<meta property="og:title" content="Empresa Alpha | Tecnologia">
<meta property="og:description" content="Assistencia tecnica especializada.">
<meta property="og:image" content="https://exemplo.test/og.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="canonical" href="https://alpha.tamanini.dev.br/">
<script type="application/ld+json">{"@type":"LocalBusiness","name":"Empresa Alpha"}</script>'''


class PublicLandingSeoTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app('development')
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app.config.update(TESTING=True, SITES_UPLOAD_FOLDER=folder.name)
        with self.app.app_context():
            db.create_all()
            db.session.add_all([Organization(id=1, nome='Empresa Alpha', slug='alpha', subdomain='alpha'),
                                Organization(id=2, nome='Empresa Beta', slug='beta', subdomain='beta')])
            a = TenantSite(organization_id=1, site_enabled=True)
            b = TenantSite(organization_id=2, site_enabled=True)
            db.session.add_all([a, b])
            db.session.flush()
            publish_test_bundle(a, ALPHA_HTML)
            publish_test_bundle(b, '<title>Empresa Beta Solucoes</title>')

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def test_landing_org_alpha_preserva_meta_seo_do_html(self):
        response = self.app.test_client().get('/', headers={'Host': 'alpha.tamanini.dev.br'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), ALPHA_HTML)
        self.assertEqual(response.headers['X-Robots-Tag'], 'noindex, nofollow')

    def test_landing_org_beta_meta_seo_diferente(self):
        response = self.app.test_client().get('/', headers={'Host': 'beta.tamanini.dev.br'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, b'<title>Empresa Beta Solucoes</title>')
        self.assertNotIn(b'Empresa Alpha', response.data)

    def test_sitemap_xml_individuo_por_tenant(self):
        response = self.app.test_client().get('/sitemap.xml', headers={'Host': 'alpha.tamanini.dev.br'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, 'application/xml')
        self.assertIn('http://alpha.tamanini.dev.br/', response.get_data(as_text=True))
        self.assertNotIn('beta.tamanini.dev.br', response.get_data(as_text=True))

    def test_robots_txt_individuo_por_tenant(self):
        response = self.app.test_client().get('/robots.txt', headers={'Host': 'alpha.tamanini.dev.br'})
        self.assertEqual(response.status_code, 200)
        self.assertIn('Disallow: /consulta-os', response.get_data(as_text=True))
