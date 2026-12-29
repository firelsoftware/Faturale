from unittest import mock

from django.db import IntegrityError, transaction
from django.db.models import Max
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from .models import Caixa, Convenio, Usuario


class CaixasTests(TestCase):
    def setUp(self):
        self.u = Usuario.objects.create_user('fat', password='x', perfil='faturista', trocar_senha=False)
        self.c = Convenio.objects.create(nome='Bradesco')
        self.d = Convenio.objects.create(nome='Cassi')
        self.client.force_login(self.u)

    def nova(self, **d):
        return self.client.post('/api/caixas', {'convenioIds': [self.c.id], 'competencia': '2026-12', **d}, content_type='application/json')

    def mudar(self, pk, **d):
        return self.client.put(f'/api/caixas/{pk}', d, content_type='application/json')

    def test_numero_comeca_em_2500_e_nunca_repete(self):
        a, b = self.nova(numero=7).json(), self.nova().json()
        self.assertEqual((a['numero'], b['numero']), (2500, 2501))
        self.assertTrue(self.mudar(b['id'], cancelar=True).json()['cancelada'])
        self.assertEqual(self.nova().json()['numero'], 2502)  # o número da cancelada não volta
        self.assertEqual(self.mudar(a['id'], numero=9, unidade='isob').json()['numero'], 2500)
        self.assertEqual(self.mudar(b['id'], unidade='X').status_code, 400)
        with self.assertRaises(ValueError):
            Caixa.objects.first().delete()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Caixa.objects.create(numero=2500, competencia='2026-12-01')

    def test_duas_pessoas_ao_mesmo_tempo(self):
        self.nova()
        real, vezes = Caixa.objects.aggregate, []

        def atrasado(*a, **k):  # na primeira leitura ainda não vê a caixa que a outra pessoa criou
            vezes.append(1)
            return {'n': 2499} if len(vezes) == 1 else real(n=Max('numero'))
        with mock.patch.object(type(Caixa.objects), 'aggregate', side_effect=atrasado):
            r = self.nova()
        self.assertEqual((r.status_code, r.json()['numero']), (201, 2501))

    def test_itens(self):
        a = self.nova(itens='1000010207, 373457\n373457').json()
        self.assertEqual(a['itens'], ['1000010207', '373457'])
        self.assertEqual(self.nova(itens='373457').json()['repetidos'], [{'item': '373457', 'caixa': 2500}])
        for ruim in ('Maria da Silva', ' '.join(str(i) for i in range(97))):
            self.assertEqual(self.nova(itens=ruim).status_code, 400)
        self.assertEqual(len(self.nova(itens=' '.join(str(i) for i in range(96))).json()['itens']), 96)

    def test_varios_convenios(self):
        a = self.nova(convenioIds=[self.d.id, self.c.id, self.d.id]).json()
        self.assertEqual([x['nome'] for x in a['convenios']], ['Cassi', 'Bradesco'])
        for q in ('cassi', 'bradesco'):
            r = self.client.get('/api/caixas', {'busca': q}).json()
            self.assertEqual((r['total'], len(r['caixas'][0]['convenios'])), (1, 2))
        # editar outra coisa não mexe nos convênios; mandar lista vazia não apaga
        self.assertEqual(len(self.mudar(a['id'], unidade='ISOB').json()['convenios']), 2)
        self.assertEqual(self.mudar(a['id'], convenioIds=[]).status_code, 400)
        self.assertEqual([x['nome'] for x in self.mudar(a['id'], convenioIds=[self.c.id]).json()['convenios']], ['Bradesco'])
        with self.assertRaises(ProtectedError):
            self.c.delete()

    def test_busca_e_acesso(self):
        self.nova(itens='373457')
        self.nova(competencia='2026-11')
        achar = lambda q: [c['numero'] for c in self.client.get('/api/caixas', {'busca': q}).json()['caixas']]
        self.assertEqual(achar('373457'), [2500])
        self.assertEqual(achar('2501'), [2501])
        self.assertEqual(achar('11-2026'), [2501])
        self.assertEqual(achar('bradesco'), [2501, 2500])
        for ruim in ({'convenioIds': []}, {'convenioIds': [self.c.id, 99999]}, {'convenioIds': 'x'}, {'competencia': '2026-13'}):
            self.assertEqual(self.nova(**ruim).status_code, 400)
        self.client.logout()
        self.assertEqual(self.client.get('/api/caixas').status_code, 401)
