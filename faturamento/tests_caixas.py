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
        cls.thalita, cls.larissa = novo('thalita', 'coordenadora'), novo('larissa', 'supervisora')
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
        self.assertEqual(self.acao(b, 'cancelar').status_code, 400)  # não existe mais cancelar
        Caixa.objects.filter(pk=b['id']).update(cancelada=True)  # cancelada antiga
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
        self.assertEqual(self.lista(), [])  # cada um vê só as próprias caixas
        for acao in ('abrir', 'manter', 'guardar', 'finalizar', 'soltar'):
            self.assertEqual(self.acao(a, acao, convenioIds=[self.c.id]).status_code, 409, acao)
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

    def como(self, u):
        self.client.force_login(u)

    def autorizar(self, cx, quem=None):
        quem = quem or self.ana
        self.como(quem)
        self.assertEqual(self.acao(cx, 'pedir', motivo='corrigir a unidade').status_code, 200)
        self.como(self.thalita)
        p = next(c for c in self.lista() if c['id'] == cx['id'])['pedidos'][-1]
        self.assertEqual(self.acao(cx, 'autorizar', pedido=p['id']).status_code, 200)
        self.como(quem)

    def test_editar_finalizada_so_com_autorizacao(self):
        a = self.pronta(itens='1')
        self.assertFalse(self.lista()[0]['podeEditar'])
        for u in (self.ana, self.bia, self.larissa):
            self.como(u)
            for acao in ('abrir', 'manter', 'guardar', 'finalizar'):
                self.assertEqual(self.acao(a, acao, itens='9').status_code, 403, (u, acao))
        self.assertEqual(Caixa.objects.get().itens, '1')
        self.assertIsNone(Caixa.objects.get().dono)
        self.como(self.ana)
        self.assertEqual(self.acao(a, 'pedir', motivo=' ').status_code, 400)
        self.assertEqual(self.acao(a, 'pedir', motivo='trocar lote').json()['meuPedido'], 'pendente')
        self.assertEqual(self.acao(a, 'pedir', motivo='de novo').status_code, 400)
        self.assertEqual(self.acao(a, 'abrir').status_code, 403)
        p = Caixa.objects.get().pedidos_edicao.get()
        for u in (self.ana, self.bia, self.larissa):  # nem quem pediu, nem colega, nem supervisão
            self.como(u)
            self.assertEqual(self.acao(a, 'autorizar', pedido=p.id).status_code, 403)
            self.assertFalse([c for c in self.lista() if c['pedidos']])
        self.como(self.thalita)
        self.assertIn('1 pedido(s) para editar caixa', [x['titulo'] for x in self.client.get('/api/alertas').json()['alertas']])
        self.assertEqual(self.lista()[0]['pedidos'][0]['motivo'], 'trocar lote')
        self.assertEqual(self.acao(a, 'autorizar', pedido='x').status_code, 409)
        self.acao(a, 'autorizar', pedido=p.id)
        self.assertEqual(self.acao(a, 'recusar', pedido=p.id).status_code, 409)
        self.como(self.bia)
        self.assertEqual(self.acao(a, 'abrir').status_code, 403)  # vale só para quem pediu
        self.como(self.ana)
        self.assertIn('Edição de caixa autorizada', [x['titulo'] for x in self.client.get('/api/alertas').json()['alertas']])
        self.assertEqual(self.acao(a, 'abrir').status_code, 200)
        self.assertEqual(self.acao(a, 'finalizar', itens='2').json()['itens'], ['2'])
        self.assertEqual(self.acao(a, 'abrir').status_code, 403)  # vale uma edição

    def test_pedido_recusado_pode_pedir_de_novo(self):
        a = self.pronta()
        self.acao(a, 'pedir', motivo='trocar')
        self.como(self.thalita)
        self.acao(a, 'recusar', pedido=self.lista()[0]['pedidos'][0]['id'])
        self.como(self.ana)
        self.assertEqual((self.lista()[0]['meuPedido'], self.acao(a, 'abrir').status_code), ('recusado', 403))
        self.autorizar(a)
        self.assertEqual(self.acao(a, 'abrir').status_code, 200)

    def test_coordenacao_edita_sem_pedir(self):
        a = self.pronta()
        self.como(self.thalita)
        self.assertTrue(self.lista()[0]['podeEditar'])
        self.assertEqual(self.acao(a, 'abrir').status_code, 200)
        self.assertEqual(self.acao(a, 'finalizar', unidade='ISOB').json()['unidade'], 'ISOB')

    def test_dev_tem_o_mesmo_poder_da_coordenacao(self):
        a = self.pronta(itens='1 2')  # da Ana
        self.acao(a, 'pedir', motivo='trocar lote')
        self.como(self.ti)
        vista = self.lista()[0]
        self.assertEqual((vista['podeEditar'], vista['podeRetirar'], len(vista['pedidos'])), (True, True, 1))
        self.assertEqual(self.acao(a, 'autorizar', pedido=vista['pedidos'][0]['id']).status_code, 200)
        self.assertEqual(self.acao(a, 'retirar', itens=['1']).json()['itens'], ['2'])
        self.assertEqual(self.acao(a, 'abrir').status_code, 200)
        self.assertEqual(self.acao(a, 'finalizar', itens='2 3').json()['itens'], ['2', '3'])
        self.como(self.ana)  # a autorização dada pelo Dev vale
        self.assertEqual(self.acao(a, 'abrir').status_code, 200)
        self.como(self.ti)  # com outra pessoa mexendo, nem o Dev entra
        self.assertEqual(self.acao(a, 'abrir').status_code, 409)

    def test_editar_finalizada(self):
        a = self.pronta(itens='1 2')
        self.autorizar(a)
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

    def test_ninguem_assume_caixa_de_outra_pessoa(self):
        a = self.abrir()
        self.acao(a, 'guardar', segurar=True, convenioIds=[self.d.id], itens='99')
        for u in (self.bia, self.ti, self.larissa, self.thalita):
            self.como(u)
            self.assertEqual(self.acao(a, 'assumir').status_code, 400)
            self.assertEqual(self.acao(a, 'abrir').status_code, 409)
        c = Caixa.objects.get()
        self.assertEqual((c.dono, c.itens), (self.ana, '99'))

    def test_so_a_coordenacao_retira_lotes(self):
        a = self.abrir()  # caixa segurada por alguém que saiu
        self.acao(a, 'guardar', segurar=True, convenioIds=[self.d.id], itens='1 2 3')
        for u in (self.ana, self.bia, self.larissa):
            self.como(u)
            self.assertFalse([c for c in self.lista() if c['podeRetirar']])
            self.assertEqual(self.acao(a, 'retirar', itens=['1']).status_code, 403)
        self.como(self.thalita)
        self.assertTrue(self.lista()[0]['podeRetirar'])
        for ruim in ([], ['9'], 'x', None):
            self.assertEqual(self.acao(a, 'retirar', itens=ruim).status_code, 400)
        self.assertEqual(self.acao(a, 'retirar', itens=['1', '3', '9']).json()['itens'], ['2'])
        c = Caixa.objects.get()
        self.assertEqual((c.dono, c.segurar, c.retiradas.get().itens, c.retiradas.get().por), (self.ana, True, '1\n3', self.thalita))
        self.como(self.ana)  # tela antiga não devolve o que saiu
        self.assertEqual(self.acao(a, 'guardar', segurar=True, itens='1 2 3').status_code, 400)
        self.assertEqual(Caixa.objects.get().itens, '2')
        self.assertEqual(self.acao(a, 'guardar', segurar=True, itens='2 4').status_code, 200)
        self.como(self.bia)  # a outra pessoa refaz em caixa nova, sem aviso de repetido
        self.assertEqual(self.pronta(itens='1 3')['repetidos'], [])

    def test_itens(self):
        self.assertEqual(self.pronta(itens='1000010207, 373457\n373457')['itens'], ['1000010207', '373457'])
        self.assertEqual(self.pronta(itens='373457')['repetidos'], [{'item': '373457', 'caixa': 2500}])
        a = self.abrir()
        for ruim in ('Maria da Silva', ' '.join(str(i) for i in range(97))):
            self.assertEqual(self.acao(a, 'finalizar', convenioIds=[self.c.id], itens=ruim).status_code, 400)
        self.assertEqual(Caixa.objects.get(pk=a['id']).ligacoes.count(), 0)
        self.assertEqual(len(self.pronta(itens=' '.join(str(i) for i in range(96)))['itens']), 96)

    def test_quem_fechou_so_dev_e_coordenacao(self):
        a = self.pronta(itens='77')  # fechada pela Ana
        b = self.abrir()  # com a Ana
        self.assertEqual(self.lista()[-1]['fechadaPor'], 'Você')
        for u in (self.bia, self.larissa):
            self.como(u)
            r = self.client.get('/api/caixas')
            self.assertNotIn('Ana', r.content.decode())
            self.assertEqual((r.json()['caixas'], r.json()['total'], self.lista('77')), ([], 0, []))
            for cx, acao in ((a, 'pedir'), (a, 'abrir'), (a, 'manter'), (b, 'abrir'), (b, 'guardar')):
                resposta = self.acao(cx, acao, motivo='ver a caixa')
                self.assertIn(resposta.status_code, (403, 409))
                self.assertNotIn('Ana', resposta.content.decode())
                self.assertNotIn('77', resposta.content.decode())
        for u in (self.ti, self.thalita):
            self.como(u)
            fechada = self.lista('77')[0]
            self.assertEqual(fechada['fechadaPor'], 'Ana')
            self.assertTrue(fechada['fechadaEm'])
            self.assertEqual(self.lista()[0]['dono'], 'Ana')
        self.assertEqual(self.acao(a, 'finalizar', itens='78').json()['fechadaPor'], 'Ana')  # editar não troca quem fechou

    def test_filtros(self):
        a = self.pronta(itens='1 2', unidades=['ISOB'])
        b = self.pronta(itens='3', convenioIds=[self.d.id], unidades=['HOB', 'HOG'])
        Caixa.objects.filter(pk=a['id']).update(criado_em=timezone.now() - timedelta(days=10), unidade='ISOB,')
        self.acao(a, 'pedir', motivo='trocar')
        self.como(self.bia)
        c = self.abrir()
        self.como(self.thalita)
        ver = lambda **f: self.client.get('/api/caixas', f).json()
        nums = lambda **f: sorted(x['numero'] for x in ver(**f)['caixas'])
        ontem, hoje = (timezone.localdate() - timedelta(days=1)).isoformat(), timezone.localdate().isoformat()
        casos = [({'de': ontem}, [b, c]), ({'ate': ontem}, [a]), ({'de': hoje, 'ate': hoje}, [b, c]), ({'convenio': self.d.id}, [b]),
                 ({'unidade': 'HOB'}, [b, c]), ({'unidade': 'ISOB'}, [a]), ({'unidade': 'HOG'}, [b]), ({'unidade': '.*'}, []),
                 ({'situacao': 'aberta'}, [c]), ({'situacao': 'finalizada'}, [a, b]), ({'situacao': 'pedido'}, [a]),
                 ({'pessoa': self.ana.id}, [a, b]), ({'pessoa': self.bia.id}, [c]), ({'pessoa': self.ana.id, 'de': ontem}, [b]),
                 ({'de': 'x', 'convenio': 'x', 'pessoa': '²'}, [a, b, c]), ({'busca': '3', 'situacao': 'finalizada'}, [b])]
        for f, esperado in casos:
            self.assertEqual(nums(**f), sorted(x['numero'] for x in esperado), f)
        r = ver(unidade='HOG')
        self.assertEqual((r['total'], r['lotes'], [x['numero'] for x in r['comPedido']]), (1, 1, [a['numero']]))  # pedido não some com filtro
        self.assertEqual(([p['nome'] for p in r['opcoes']['pessoas']], r['opcoes']['unidades']), (['Ana', 'Bia'], ['HOB', 'HOG', 'ISOB']))
        self.como(self.bia)  # quem não vê todas: filtro de pessoa não abre nada nem mostra nomes
        r = ver(pessoa=self.ana.id)
        self.assertEqual(([x['numero'] for x in r['caixas']], r['opcoes']['pessoas'], r['comPedido']), ([c['numero']], [], []))

    def test_unidade_sem_pontuacao_sobrando(self):
        for digitado, fica in (('hob,', 'HOB'), ('HOB/', 'HOB'), ('hob/isob', 'HOB / ISOB'), (' , ', 'HOB')):
            self.assertEqual(self.pronta(unidade=digitado)['unidade'], fica)

    def test_varios_convenios(self):
        a = self.pronta(convenioIds=[self.d.id, self.c.id, self.d.id])
        self.assertEqual([x['nome'] for x in a['convenios']], ['Cassi', 'Bradesco'])
        for q in ('cassi', 'bradesco'):
            self.assertEqual([len(x['convenios']) for x in self.lista(q)], [2])
        self.como(self.thalita)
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
