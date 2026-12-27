"""firelsoft.com.br vai para a página da Firelsoft; o endereço do Faturale segue igual."""
from django.test import TestCase, override_settings


@override_settings(FATURALE_ENCAMINHAR=['firelsoft.com.br', 'www.firelsoft.com.br'],
                   FATURALE_ENCAMINHAR_PARA='lindice-firel',
                   ALLOWED_HOSTS=['firelsoft.com.br', 'www.firelsoft.com.br', 'faturale.firelsoft.com.br'])
class DominioTests(TestCase):
    def test_firelsoft_e_encaminhado_sem_mostrar_o_faturale(self):
        for host in ('firelsoft.com.br', 'www.firelsoft.com.br'):
            for caminho in ('/', '/doces-e-mais/', '/api/publico/pessoas'):
                r = self.client.get(caminho, HTTP_HOST=host)
                self.assertEqual(r['fly-replay'], 'app=lindice-firel')
                self.assertEqual(r['Cache-Control'], 'no-store')
                self.assertNotIn('Location', r)
                self.assertEqual(r.content, b'')

    def test_faturale_continua_no_endereco_dele(self):
        r = self.client.get('/', HTTP_HOST='faturale.firelsoft.com.br')
        self.assertEqual(r.status_code, 200)
        self.assertNotIn('fly-replay', r)
        self.assertContains(r, 'Faturale')

    def test_sem_app_de_destino_nao_encaminha(self):
        with self.settings(FATURALE_ENCAMINHAR_PARA=''):
            self.assertNotIn('fly-replay', self.client.get('/', HTTP_HOST='firelsoft.com.br'))
