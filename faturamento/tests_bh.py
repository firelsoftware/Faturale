from datetime import timedelta
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from . import models, views
from .models import LancamentoHora, RegistroHora, Usuario, conferir_registros


def criar(login, perfil='faturista'):
    return Usuario.objects.create_user(login, password='x', perfil=perfil, trocar_senha=False, first_name=login.title())


class BhTests(TestCase):
    def setUp(self):
        # Simula o BH+ liberado para todos (sem lista de teste)
        for alvo in (models, views):
            p = mock.patch.object(alvo, 'BH_TESTE', ())
            p.start(); self.addCleanup(p.stop)
        self.ana = criar('ana')
        self.thalita = criar('thalita', 'coordenadora')
        self.diretor = criar('dir', 'diretor')
        self.hoje = timezone.localdate().isoformat()

    def lancar(self, quem, **kw):
        self.client.force_login(quem)
        corpo = {'data': self.hoje, 'inicio': '18:00', 'fim': '21:00', **kw}
        return self.client.post('/api/bh', corpo, content_type='application/json')

    def test_fluxo_aprovar(self):
        r = self.lancar(self.ana)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()['minutos'], 180)
        lid = r.json()['id']
        # a própria pessoa não aprova
        self.assertEqual(self.client.post(f'/api/bh/{lid}/decidir', {'aprovar': True}, content_type='application/json').status_code, 403)
        self.client.force_login(self.thalita)
        d = self.client.get('/api/bh').json()
        self.assertEqual([x['id'] for x in d['paraAprovar']], [lid])
        r = self.client.post(f'/api/bh/{lid}/decidir', {'aprovar': True}, content_type='application/json')
        self.assertEqual(r.json()['situacao'], 'aprovado')
        # decidido não muda mais
        r = self.client.post(f'/api/bh/{lid}/decidir', {'aprovar': False, 'resposta': 'não'}, content_type='application/json')
        self.assertEqual(r.status_code, 400)
        self.client.force_login(self.ana)
        d = self.client.get('/api/bh').json()
        self.assertEqual((d['saldoMinutos'], d['mesMinutos'], d['porMes'][0]['minutos']), (180, 180, 180))
        self.assertEqual([x.acao for x in RegistroHora.objects.all()], ['solicitou', 'aprovou'])
        self.assertEqual(conferir_registros(), (2, []))

    def test_recusar_exige_motivo_e_cancelar(self):
        lid = self.lancar(self.ana).json()['id']
        self.client.force_login(self.thalita)
        self.assertEqual(self.client.post(f'/api/bh/{lid}/decidir', {'aprovar': False}, content_type='application/json').status_code, 400)
        self.client.post(f'/api/bh/{lid}/decidir', {'aprovar': False, 'resposta': 'não houve hora extra'}, content_type='application/json')
        lid2 = self.lancar(self.ana, inicio='07:00', fim='08:00').json()['id']
        self.assertEqual(self.client.post(f'/api/bh/{lid2}/cancelar').json()['situacao'], 'cancelado')
        self.assertEqual(self.client.post(f'/api/bh/{lid}/cancelar').status_code, 400)  # já recusado

    def test_validacoes(self):
        self.assertEqual(self.lancar(self.ana, fim='17:00').status_code, 400)
        amanha = (timezone.localdate() + timedelta(days=1)).isoformat()
        self.assertEqual(self.lancar(self.ana, data=amanha).status_code, 400)
        self.assertEqual(self.lancar(self.ana).status_code, 201)
        self.assertEqual(self.lancar(self.ana, inicio='20:00', fim='22:00').status_code, 400)  # sobrepõe

    def test_coordenacao_nao_aprova_o_proprio(self):
        lid = self.lancar(self.thalita).json()['id']
        self.assertEqual(self.client.post(f'/api/bh/{lid}/decidir', {'aprovar': True}, content_type='application/json').status_code, 403)
        self.client.force_login(self.diretor)
        self.assertEqual(self.client.post(f'/api/bh/{lid}/decidir', {'aprovar': True}, content_type='application/json').status_code, 200)

    def test_faturista_nao_ve_equipe_nem_aprova(self):
        lid = self.lancar(self.thalita).json()['id']
        self.client.force_login(self.ana)
        d = self.client.get('/api/bh').json()
        self.assertNotIn('equipe', d)
        self.assertEqual(self.client.get(f'/api/bh/{lid}/registro').status_code, 404)
        self.assertEqual(self.client.get('/api/bh/conferir').status_code, 403)

    def test_nao_edita_nem_apaga(self):
        lid = self.lancar(self.ana).json()['id']
        l = LancamentoHora.objects.get(id=lid)
        l.fim = l.inicio
        with self.assertRaises(ValueError):
            l.save()
        with self.assertRaises(ValueError):
            l.delete()
        with self.assertRaises(ValueError):
            RegistroHora.objects.first().delete()

    def test_conferir_acusa_alteracao_por_fora(self):
        lid = self.lancar(self.ana).json()['id']
        self.lancar(self.ana, inicio='07:00', fim='08:00')
        LancamentoHora.objects.filter(id=lid).update(fim='23:00', minutos=300)  # mexeu direto no banco
        n, problemas = conferir_registros()
        self.assertTrue(any('alterado por fora' in p for p in problemas))
        RegistroHora.objects.filter(lancamento_id=lid).update(dados={'situacao': 'aprovado'})
        self.assertTrue(any('conteúdo foi alterado' in p for p in conferir_registros()[1]))


class BhTesteTests(TestCase):
    def test_so_quem_testa_ve_a_aba(self):
        with mock.patch.object(models, 'BH_TESTE', ('fabricio.alves',)), mock.patch.object(views, 'BH_TESTE', ('fabricio.alves',)):
            f = criar('fabricio.alves', 'ti')
            t = criar('thalita', 'coordenadora')
            self.assertIn('bh', f.abas)
            self.assertNotIn('bh', t.abas)
            self.client.force_login(t)
            self.assertEqual(self.client.get('/api/bh').status_code, 403)
            self.client.force_login(f)
            lid = self.client.post('/api/bh', {'data': timezone.localdate().isoformat(), 'inicio': '18:00', 'fim': '19:30', 'motivo': 'teste'},
                                   content_type='application/json').json()['id']
            r = self.client.post(f'/api/bh/{lid}/decidir', {'aprovar': True}, content_type='application/json')
            self.assertEqual(r.json()['situacao'], 'aprovado')  # no teste, quem testa aprova
