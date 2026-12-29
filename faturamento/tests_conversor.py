import base64
import json
import re

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from .conversor_tiss import converter
from .models import Usuario
from .tests_validador import guia_sadt, lote_401
from .validador_tiss import calcular_hash, corrigir, detalhar_guia, validar, versoes_disponiveis

VERSOES = ['3.02.00', '3.02.01', '3.02.02', '3.03.01', '3.03.02', '3.03.03', '3.04.00', '3.04.01', '3.05.00',
           '4.00.00', '4.00.01', '4.01.00', '4.02.00', '4.03.00']
ESCOLHAS = {'prestador:1': 'HOSPITAL EXEMPLO', 'regime:sadt': '01', 'regime:consulta': '01'}
DESPESA = ('<ans:outrasDespesas><ans:despesa><ans:sequencialItem>2</ans:sequencialItem><ans:codigoDespesa>03</ans:codigoDespesa>'
           '<ans:servicosExecutados><ans:dataExecucao>2026-11-01</ans:dataExecucao><ans:codigoTabela>19</ans:codigoTabela>'
           '<ans:codigoProcedimento>123</ans:codigoProcedimento><ans:quantidadeExecutada>1</ans:quantidadeExecutada><ans:unidadeMedida>036</ans:unidadeMedida>'
           '<ans:reducaoAcrescimo>1.00</ans:reducaoAcrescimo><ans:valorUnitario>10.30</ans:valorUnitario><ans:valorTotal>10.30</ans:valorTotal>'
           '<ans:descricaoProcedimento>SERINGA</ans:descricaoProcedimento></ans:servicosExecutados></ans:despesa></ans:outrasDespesas>')


def consulta(numero):
    return (f'<ans:guiaConsulta><ans:cabecalhoConsulta><ans:registroANS>999999</ans:registroANS><ans:numeroGuiaPrestador>{numero}</ans:numeroGuiaPrestador></ans:cabecalhoConsulta>'
            f'<ans:dadosBeneficiario><ans:numeroCarteira>00{numero}</ans:numeroCarteira><ans:atendimentoRN>N</ans:atendimentoRN></ans:dadosBeneficiario>'
            '<ans:contratadoExecutante><ans:codigoPrestadorNaOperadora>1</ans:codigoPrestadorNaOperadora><ans:CNES>9999999</ans:CNES></ans:contratadoExecutante>'
            '<ans:profissionalExecutante><ans:nomeProfissional>MEDICO EXEMPLO</ans:nomeProfissional><ans:conselhoProfissional>06</ans:conselhoProfissional>'
            '<ans:numeroConselhoProfissional>1</ans:numeroConselhoProfissional><ans:UF>31</ans:UF><ans:CBOS>225265</ans:CBOS></ans:profissionalExecutante>'
            '<ans:indicacaoAcidente>9</ans:indicacaoAcidente><ans:dadosAtendimento><ans:regimeAtendimento>01</ans:regimeAtendimento><ans:dataAtendimento>2026-12-01</ans:dataAtendimento>'
            '<ans:tipoConsulta>1</ans:tipoConsulta><ans:procedimento><ans:codigoTabela>22</ans:codigoTabela><ans:codigoProcedimento>10101012</ans:codigoProcedimento>'
            '<ans:valorProcedimento>100.00</ans:valorProcedimento></ans:procedimento></ans:dadosAtendimento></ans:guiaConsulta>')


def lote():
    return lote_401(guia_sadt('11').replace('</ans:procedimentosExecutados>', '</ans:procedimentosExecutados>' + DESPESA), guia_sadt('12'))


def lote_antigo(para='3.05.00', raw=None):
    """Lote válido na versão antiga, com o nome do beneficiário (que a 4.x não tem)."""
    novo, _ = converter(raw or lote(), para, ESCOLHAS)
    faltas = [e for e in validar(novo)['erros']]
    novo, _, _ = corrigir(novo, [{'tipo': 'inserir', 'caminho': e['caminho'], 'onde': e['correcao']['onde'],
                                  'campo': 'nomeBeneficiario', 'valor': 'PACIENTE EXEMPLO'} for e in faltas])
    return novo


class ConversorTests(TestCase):
    def valido(self, raw, versao):
        r = validar(raw)
        self.assertEqual(r['versao'], versao)
        self.assertTrue(r['estruturaOk'], (versao, r['erros'][:3]))
        self.assertTrue(r['hash']['confere'])
        return r

    def test_todas_as_versoes_da_ans(self):
        self.assertEqual(versoes_disponiveis(), VERSOES)

    def test_vai_e_volta_em_todas_as_versoes(self):
        for raw in (lote(), lote_401(consulta('31'), consulta('32'))):
            self.valido(raw, '4.01.00')
            for v in VERSOES:
                if v == '4.01.00':
                    continue
                with self.subTest(v):
                    if v.startswith('3'):
                        novo = lote_antigo(v, raw)
                        self.valido(novo, v)
                        volta, rel = converter(novo, '4.03.00', ESCOLHAS)
                        self.assertEqual(rel['pendentes'], 0)
                        self.valido(volta, '4.03.00')
                    else:
                        novo, rel = converter(raw, v, {})
                        self.assertEqual(rel['perguntas'], [])
                        self.valido(novo, v)

    def test_sobe_da_305_perguntando_o_regime(self):
        raw = lote_antigo()
        self.assertIn(b'<ans:tipoAtendimento>05<', raw)
        novo, rel = converter(raw, '4.02.00')
        self.assertEqual([(p['chave'], p['qtd']) for p in rel['perguntas']], [('regime:sadt', 2)])
        self.assertEqual(rel['pendentes'], 1)
        self.assertNotIn(b'regimeAtendimento', novo)  # sem resposta, não inventa
        novo, rel = converter(raw, '4.02.00', {'regime:sadt': '99'})  # fora da lista
        self.assertEqual(rel['pendentes'], 1)
        novo, rel = converter(raw, '4.02.00', {'regime:sadt': '01'})
        self.valido(novo, '4.02.00')
        self.assertIn({'campo': 'tipoAtendimento', 'nome': 'Tipo de atendimento', 'de': '05', 'para': '23', 'qtd': 2}, rel['muda'])
        self.assertIn(('nomeBeneficiario', 2), [(s['campo'], s['qtd']) for s in rel['sai']])
        self.assertNotIn('PACIENTE', json.dumps(rel))  # o relato não traz dado pessoal
        self.assertIn(b'<ans:nomeContratadoSolicitante>HOSPITAL EXEMPLO<', novo)

    def test_tipo_que_virou_regime_e_saude_ocupacional(self):
        raw = lote_antigo().replace(b'<ans:tipoAtendimento>05<', b'<ans:tipoAtendimento>11<', 1).replace(b'<ans:tipoAtendimento>05<', b'<ans:tipoAtendimento>14<', 1)
        novo, rel = converter(raw, '4.03.00')
        self.assertEqual({p['chave'] for p in rel['perguntas']}, {'tipo:11', 'tipo:14', 'regime:sadt'})
        novo, rel = converter(raw, '4.03.00', {'tipo:11': '04', 'tipo:14': '04', 'regime:sadt': '01'})
        self.valido(novo, '4.03.00')
        self.assertIn(b'<ans:regimeAtendimento>04<', novo)
        self.assertIn(b'<ans:saudeOcupacional>01<', novo)

    def test_302_usa_outro_cabecalho_conselho_e_sem_sequencial(self):
        novo = lote_antigo('3.02.00')
        self.assertIn(b'<ans:versaoPadrao>3.02.00<', novo)
        self.assertIn(b'<ans:conselhoProfissional>6<', novo)
        self.assertNotIn(b'sequencialItem', novo)
        volta, _ = converter(novo, '3.04.00')
        self.valido(volta, '3.04.00')
        self.assertIn(b'<ans:Padrao>3.04.00<', volta)
        self.assertEqual(re.findall(rb'<ans:sequencialItem>(\d+)<', volta), [b'1', b'2', b'1'])  # 11: exame e seringa; 12: exame

    def test_guias_itens_e_valores_iguais(self):
        for v in VERSOES:
            if v != '4.01.00':
                novo, _ = converter(lote(), v, ESCOLHAS)
                for g in ('11', '12'):
                    a, b = detalhar_guia(lote(), g)[0], detalhar_guia(novo, g)[0]
                    self.assertEqual(a['totais'], b['totais'])
                    chave = ('codigo', 'quantidade', 'valorUnitario', 'valorTotal', 'data')
                    self.assertEqual([[i[k] for k in chave] for i in a['itens']], [[i[k] for k in chave] for i in b['itens']])

    def test_converte_a_partir_da_300_e_recusa_o_resto(self):
        raw = lote_antigo('3.02.00').replace(b'>3.02.00<', b'>3.00.00<')
        novo, _ = converter(raw, '4.03.00', ESCOLHAS)
        self.valido(novo, '4.03.00')
        for ruim, para in ((raw.replace(b'>3.00.00<', b'>2.02.03<'), '4.03.00'), (lote(), '4.01.00'), (lote(), '3.03.00'),
                           (lote(), '../x'), (b'<a><b></a>', '4.03.00'), (b'<nota/>', '4.03.00')):
            with self.assertRaises(ValueError):
                converter(ruim, para)

    def test_identado_continua_identado_e_utf8(self):
        raw = lote_antigo().replace(b'><ans:', b'>\n<ans:')
        raw = re.sub(rb'(<ans:hash>)[^<]*', lambda m: m[1] + calcular_hash(raw).encode(), raw)
        novo, _ = converter(raw, '4.03.00', ESCOLHAS)
        self.valido(novo, '4.03.00')
        self.assertIn(b'\n<ans:regimeAtendimento>', novo)

    @override_settings(FATURALE_MODO_DEMO=False)
    def test_api(self):
        envio = lambda **d: self.client.post('/api/validador/converter', {'arquivo': SimpleUploadedFile('l.xml', lote_antigo(), content_type='text/xml'), **d})
        self.assertEqual(envio(para='4.03.00').status_code, 401)
        self.client.force_login(Usuario.objects.create_user('fat', password='x', perfil='faturista', first_name='Fat', trocar_senha=False))
        self.assertEqual(envio(para='9.99.99').status_code, 400)
        self.assertEqual(envio(para='4.03.00', escolhas='{').status_code, 400)
        d = envio(para='4.03.00', escolhas=json.dumps({'regime:sadt': '01'})).json()
        self.assertEqual((d['de'], d['para'], d['pendentes']), ('3.05.00', '4.03.00', 0))
        self.assertTrue(d['resultado']['estruturaOk'])
        self.valido(base64.b64decode(d['xml']), '4.03.00')
