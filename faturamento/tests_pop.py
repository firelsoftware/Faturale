import io
import zipfile

from django.test import TestCase

from .models import Convenio, PopGeral, Usuario
from .pop import limpar, ler_pop, separar


def odt(*linhas):
    """Monta um .odt mínimo com um parágrafo por linha."""
    from xml.sax.saxutils import escape
    corpo = ''.join(f'<text:p>{escape(l)}</text:p>' for l in linhas)
    content = ('<?xml version="1.0" encoding="UTF-8"?><office:document-content '
               'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
               'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"><office:body><office:text>'
               f'{corpo}</office:text></office:body></office:document-content>')
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr('mimetype', 'application/vnd.oasis.opendocument.text')
        z.writestr('content.xml', content)
    return b.getvalue()


LINHAS = [
    'POP - FINALIZAÇÃO CONVÊNIOS',
    '- SEMPRE FAZER A CONFERÊNCIA DO VALOR DOS PROTOCOLOS (TASY E SITE);',
    'Login: EMPRESA1',
    'Senha: Segredo@2024',
    'CASSI – PortalNOVO ENVIO -PORTAL ORIZON',
    'NÃO TEM NOTA FISCAL',
    'FATURA DIGITALIZADA',
    'Login: DF.00000000000100',
    'Senha: Faturamento@@2026',
    'STF – Portal(1A 21 PARA PASSAR O XML )',
    'Nota Fiscal PÓS (CSI) – 1 de cada certidão',
    'Escanear todas as faturas e anexar no site. CAPESESP – Portal',
    'Site: https://portal.exemplo.com.br/Account/Loginfulano@exemplo.com.brSenha123@',
    'GRAVIA – Motoboy',
    'Nota fiscal por protocolo',
    'Os convênios que exigem o envio da guia física (GRAVIA, EMBRATEL (TELOS)).',
]


class LeituraPopTests(TestCase):
    def test_separa_por_convenio_tira_senhas_e_classifica(self):
        geral, secoes = separar(__import__('faturamento.pop', fromlist=['ler_odt']).ler_odt(odt(*LINHAS)))
        titulos = [s['titulo'] for s in secoes]
        self.assertEqual(titulos, ['CASSI', 'STF', 'CAPESESP', 'GRAVIA'])
        tudo = geral + '\n'.join(s['texto'] for s in secoes)
        for segredo in ('Segredo@2024', 'EMPRESA1', 'Faturamento@@2026', 'DF.00000000000100', 'Senha123@', 'fulano@exemplo'):
            self.assertNotIn(segredo, tudo)
        self.assertIn('CONFERÊNCIA DO VALOR', geral)
        tags = {s['titulo']: s['etiquetas'] for s in secoes}
        self.assertEqual(set(tags['CASSI']), {'portal', 'escaneado', 'sem_nf'})
        self.assertEqual(set(tags['STF']), {'portal', 'escaneado', 'nf_pos'})
        self.assertEqual(set(tags['GRAVIA']), {'motoboy', 'nf_protocolo', 'guia_fisica'})

    def test_limpar_mantem_email_e_link_comuns(self):
        self.assertEqual(limpar('Enviar para contas@exemplo.com.br até dia 5'), 'Enviar para contas@exemplo.com.br até dia 5')
        self.assertEqual(limpar('Site: https://www.exemplo.gov.br/login.jsf'), 'Site: https://www.exemplo.gov.br/login.jsf')
        self.assertNotIn('Opty@2024', limpar('USUÁRIO: x@y.com SENHA: Opty@2024'))

    def test_casa_com_convenios_do_faturale(self):
        _, secoes = ler_pop(odt(*LINHAS), [(1, 'Cassi'), (2, 'STF - Supremo'), (3, 'Gravia'), (4, 'Amil')])
        self.assertEqual({s['titulo']: s['convenios'] for s in secoes}, {'CASSI': [1], 'STF': [2], 'CAPESESP': [], 'GRAVIA': [3]})


class PopApiTests(TestCase):
    def setUp(self):
        self.sup = Usuario.objects.create_user('sup', password='x', perfil='supervisora', trocar_senha=False)
        self.fat = Usuario.objects.create_user('fat', password='x', perfil='faturista', trocar_senha=False)
        self.cassi = Convenio.objects.create(nome='CASSI')

    def test_ler_e_gravar_so_gestao(self):
        self.client.force_login(self.fat)
        r = self.client.post('/api/pop/ler', {'arquivo': io.BytesIO(odt(*LINHAS))})
        self.assertEqual(r.status_code, 403)
        self.client.force_login(self.sup)
        f = io.BytesIO(odt(*LINHAS)); f.name = 'pop.odt'
        r = self.client.post('/api/pop/ler', {'arquivo': f})
        self.assertEqual(r.status_code, 200, r.content)
        sec = next(s for s in r.json()['secoes'] if s['titulo'] == 'CASSI')
        self.assertEqual(sec['convenios'], [self.cassi.id])
        r = self.client.post('/api/pop/gravar', {'geral': r.json()['geral'] + '\nSenha: Vazou@123', 'arquivo': 'pop.odt',
                                                 'convenios': [{'id': self.cassi.id, 'pop': sec['texto'] + '\nlogin: abc', 'etiquetas': sec['etiquetas'] + ['inventada']}]},
                             content_type='application/json')
        self.assertEqual(r.json()['convenios'], 1)
        self.cassi.refresh_from_db()
        self.assertIn('DIGITALIZADA', self.cassi.pop)
        self.assertNotIn('abc', self.cassi.pop)
        self.assertNotIn('inventada', self.cassi.pop_etiquetas)
        self.assertNotIn('Vazou', PopGeral.objects.get().texto)
        # todos logados leem; consulta sem login não recebe o texto do POP
        self.client.force_login(self.fat)
        self.assertTrue(self.client.get('/api/pop').json()['texto'])
        c = next(x for x in self.client.get('/api/convenios').json() if x['id'] == self.cassi.id)
        self.assertIn('escaneado', c['pop_etiquetas'])
        self.client.logout()
        pub = self.client.get('/api/publico/convenios')
        if pub.status_code == 200:
            self.assertEqual(next(x for x in pub.json() if x['id'] == self.cassi.id)['pop'], '')

    def test_supervisao_edita_pop_de_um_convenio(self):
        self.client.force_login(self.sup)
        r = self.client.put(f'/api/convenios/{self.cassi.id}', {'particularidades': {'pop': 'Envio toda quinta', 'pop_etiquetas': ['portal']}},
                            content_type='application/json')
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()['pop_etiquetas'], ['portal'])


class PopTiTests(TestCase):
    def test_ti_importa_pop(self):
        ti = Usuario.objects.create_user('ti', password='x', perfil='ti', trocar_senha=False)
        c = Convenio.objects.create(nome='STF')
        self.client.force_login(ti)
        f = io.BytesIO(odt(*LINHAS)); f.name = 'pop.odt'
        self.assertEqual(self.client.post('/api/pop/ler', {'arquivo': f}).status_code, 200)
        r = self.client.post('/api/pop/gravar', {'convenios': [{'id': c.id, 'pop': 'Escanear', 'etiquetas': ['escaneado']}]}, content_type='application/json')
        self.assertEqual(r.json()['convenios'], 1)
