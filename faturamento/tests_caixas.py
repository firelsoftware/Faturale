from datetime import timedelta
from unittest import mock

from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.utils import timezone

from . import views
from .models import Caixa, Convenio, Usuario


class CaixasTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        novo = lambda n, p: Usuario.objects.create_user(n, password='x', perfil=p, trocar_senha=False, first_name=n.title())
        cls.ana, cls.bia, cls.ti = novo('ana', 'faturista'), novo('bia', 'faturista'), novo('tito', 'ti')
        cls.c = Convenio.objects.create(nome='Bradesco')
        cls.d = Convenio.objects.create(nome='Cassi')

    def setUp(self):
        self.client.force_login(self.ana)

    def abrir(self):
        return self.client.post('/api/caixas', {}, content_type='application/json').json()

    def acao(self, cx, acao, **d):
        return self.client.put(f"/api/caixas/{cx['id']}", {'acao': acao, **d}, content_type='application/json')

    def pronta(self, **d):
        r = self.acao(self.abrir(), 'finalizar', **{'convenioIds': [self.c.id], 'competencia': '2026-12', **d})
        self.assertEqual(r.status_code, 200, r.content)
        return r.json()

    def parar(self, minutos=31):
        Caixa.objects.update(atualizado_em=timezone.now() - timedelta(minutes=minutos))

    def lista(self, q=''):
        return self.client.get('/api/caixas', {'busca': q}).json()['caixas']

    def test_numero_comeca_em_2500_e_nunca_repete(self):
        a, b = self.pronta(numero=7), self.pronta()
        self.assertEqual((a['numero'], b['numero'], a['aberta'], a['dono']), (2500, 2501, False, None))
        self.assertTrue(self.acao(b, 'cancelar').json()['cancelada'])
        self.assertEqual(self.pronta()['numero'], 2502)  # o número da cancelada não volta
        self.assertEqual(self.acao(b, 'abrir').status_code, 400)
        with self.assertRaises(ValueError):
            Caixa.objects.first().delete()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Caixa.objects.create(numero=2500, competencia='2026-12-01')

    def test_duas_pessoas_ao_mesmo_tempo(self):
        self.abrir()
        real, vezes = views.proximo_numero_caixa, []

        def atrasado():  # na primeira leitura ainda não vê a caixa que a outra pessoa abriu
            vezes.append(1)
            return 2500 if len(vezes) == 1 else real()
        with mock.patch.object(views, 'proximo_numero_caixa', atrasado):
            self.assertEqual(self.abrir()['numero'], 2501)

    def test_caixa_fica_com_quem_abriu(self):
        a = self.abrir()
        self.assertTrue(a['minha'] and a['aberta'])
        self.client.force_login(self.bia)
        vista = self.lista()[0]
        self.assertEqual((vista['dono'], vista['minha'], vista['podeAssumir']), ('Ana', False, False))
        for acao in ('abrir', 'manter', 'guardar', 'finalizar', 'soltar', 'cancelar'):
            self.assertEqual(self.acao(a, acao, convenioIds=[self.c.id]).status_code, 409, acao)
        self.assertEqual(self.acao(a, 'assumir').status_code, 403)
        self.assertEqual(self.abrir()['numero'], 2501)

    def test_nao_segurar_libera_e_o_numero_volta(self):
        a = self.abrir()
        self.abrir()
        self.assertTrue(self.acao(a, 'soltar').json()['liberada'])
        self.client.force_login(self.bia)
        self.assertEqual(self.abrir()['numero'], 2500)

    def test_segurar_continua_com_a_pessoa(self):
        a, b = self.abrir(), self.abrir()
        r = self.acao(a, 'guardar', segurar=True, convenioIds=[], itens='373457')
        self.assertEqual(r.status_code, 200, r.content)
        self.parar()
        self.assertEqual([c['numero'] for c in self.lista()], [2500])  # a não segurada (2501) foi liberada
        self.assertEqual(self.lista()[0]['itens'], ['373457'])
        self.assertEqual(self.acao(b, 'finalizar', convenioIds=[self.c.id]).json(), {'perdida': True})
        self.assertEqual(self.acao(a, 'finalizar').status_code, 400)  # finalizar exige convênio
        fim = self.acao(a, 'finalizar', convenioIds=[self.c.id]).json()
        self.assertEqual((fim['aberta'], fim['dono'], fim['itens']), (False, None, ['373457']))

    def test_sinal_da_tela_mantem(self):
        a = self.abrir()
        self.parar(29)
        self.acao(a, 'manter')
        self.assertEqual(len(self.lista()), 1)
        self.assertGreater(Caixa.objects.get().atualizado_em, timezone.now() - timedelta(minutes=1))

    def test_editar_finalizada(self):
        a = self.pronta(itens='1 2')
        self.assertTrue(self.acao(a, 'abrir').json()['minha'])
        self.client.force_login(self.bia)
        self.assertEqual(self.acao(a, 'abrir').status_code, 409)
        self.client.force_login(self.ana)
        self.assertEqual(self.acao(a, 'guardar', segurar=True, convenioIds=[]).status_code, 400)
        self.acao(a, 'soltar')
        self.acao(a, 'abrir')
        self.parar()
        livre = self.lista()[0]  # parada: fica livre, mas não some
        self.assertEqual((livre['numero'], livre['dono'], livre['itens']), (2500, None, ['1', '2']))

    def test_gestao_assume_sem_perder_dados(self):
        a = self.abrir()
        self.acao(a, 'guardar', segurar=True, convenioIds=[self.d.id], itens='99')
        self.client.force_login(self.ti)
        r = self.acao(a, 'assumir').json()
        self.assertEqual((r['minha'], r['itens'], r['convenios'][0]['nome']), (True, ['99'], 'Cassi'))
        self.client.force_login(self.ana)
        self.assertEqual(self.acao(a, 'guardar', itens='1').status_code, 409)

    def test_itens(self):
        self.assertEqual(self.pronta(itens='1000010207, 373457\n373457')['itens'], ['1000010207', '373457'])
        self.assertEqual(self.pronta(itens='373457')['repetidos'], [{'item': '373457', 'caixa': 2500}])
        a = self.abrir()
        for ruim in ('Maria da Silva', ' '.join(str(i) for i in range(97))):
            self.assertEqual(self.acao(a, 'finalizar', convenioIds=[self.c.id], itens=ruim).status_code, 400)
        self.assertEqual(Caixa.objects.get(pk=a['id']).ligacoes.count(), 0)
        self.assertEqual(len(self.pronta(itens=' '.join(str(i) for i in range(96)))['itens']), 96)

    def test_varios_convenios(self):
        a = self.pronta(convenioIds=[self.d.id, self.c.id, self.d.id])
        self.assertEqual([x['nome'] for x in a['convenios']], ['Cassi', 'Bradesco'])
        for q in ('cassi', 'bradesco'):
            self.assertEqual([len(x['convenios']) for x in self.lista(q)], [2])
        self.assertEqual(len(self.acao(a, 'finalizar', unidades=['isob', ' HOB ', '', 'hob']).json()['convenios']), 2)
        self.assertEqual(self.lista()[0]['unidades'], ['ISOB', 'HOB'])
        self.assertEqual(self.acao(a, 'finalizar', unidades=[]).json()['unidades'], ['HOB'])
        self.assertEqual(self.acao(a, 'finalizar', unidades=[str(i) * 20 for i in range(8)]).status_code, 400)
        self.assertEqual(self.acao(a, 'finalizar', convenioIds=[]).status_code, 400)
        self.assertEqual([x['nome'] for x in self.acao(a, 'finalizar', convenioIds=[self.c.id]).json()['convenios']], ['Bradesco'])
        with self.assertRaises(ProtectedError):
            self.c.delete()

    def test_busca_e_acesso(self):
        self.pronta(itens='373457')
        self.pronta(competencia='2026-11')
        achar = lambda q: [c['numero'] for c in self.lista(q)]
        self.assertEqual(achar('373457'), [2500])
        self.assertEqual(achar('2501'), [2501])
        self.assertEqual(achar('11-2026'), [2501])
        self.assertEqual(achar('bradesco'), [2501, 2500])
        a = self.abrir()
        for ruim in ({'convenioIds': [self.c.id, 99999]}, {'convenioIds': 'x'}, {'convenioIds': [self.c.id], 'competencia': '2026-13'}):
            self.assertEqual(self.acao(a, 'finalizar', **ruim).status_code, 400)
        self.assertEqual(self.acao(a, 'inventada').status_code, 400)
        self.client.logout()
        self.assertEqual(self.client.get('/api/caixas').status_code, 401)
