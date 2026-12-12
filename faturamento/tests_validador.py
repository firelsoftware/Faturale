import re
import hashlib

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from .models import Usuario
from .validador_tiss import calcular_hash, corrigir, esquema, validar, versoes_disponiveis

CABECALHO = '''<?xml version="1.0" encoding="ISO-8859-1"?>
<ans:mensagemTISS xmlns:ans="http://www.ans.gov.br/padroes/tiss/schemas">
 <ans:cabecalho>
  <ans:identificacaoTransacao><ans:tipoTransacao>ENVIO_LOTE_GUIAS</ans:tipoTransacao>
   <ans:sequencialTransacao>1</ans:sequencialTransacao><ans:dataRegistroTransacao>2026-13-01</ans:dataRegistroTransacao>
   <ans:horaRegistroTransacao>10:00:00</ans:horaRegistroTransacao></ans:identificacaoTransacao>
  <ans:origem><ans:identificacaoPrestador><ans:CNPJ>00000000000191</ans:CNPJ></ans:identificacaoPrestador></ans:origem>
  <ans:destino><ans:registroANS>999999</ans:registroANS></ans:destino>
  <ans:Padrao>3.05.00</ans:Padrao>
 </ans:cabecalho>
 <ans:epilogo><ans:hash>{hash}</ans:hash></ans:epilogo>
</ans:mensagemTISS>'''


def montar(hash_=None):
    sem = CABECALHO.replace('{hash}', '')
    h = hash_ if hash_ is not None else calcular_hash(sem.encode('latin-1')).upper()
    return CABECALHO.replace('{hash}', h).encode('latin-1')


class ValidadorTests(TestCase):
    def test_esquemas_oficiais_carregam(self):
        self.assertIn('3.05.00', versoes_disponiveis())
        for v in versoes_disponiveis():
            self.assertIsNotNone(esquema(v), v)

    def test_hash_e_estrutura(self):
        r = validar(montar(), 'x.xml')
        self.assertTrue(r['bemFormado'])
        self.assertEqual(r['versao'], '3.05.00')
        self.assertTrue(r['hash']['confere'])
        self.assertFalse(r['estruturaOk'])  # data 2026-13-01 e falta o corpo da mensagem
        self.assertTrue(any(e['campo'] == 'dataRegistroTransacao' and 'Data inválida' in e['mensagem'] for e in r['erros']))

    def test_hash_errado(self):
        r = validar(montar('0' * 32), 'x.xml')
        self.assertFalse(r['hash']['confere'])

    def test_hash_e_md5_do_texto(self):
        raw = b'<?xml version="1.0"?><a:m xmlns:a="x"><a:b> 12 </a:b><a:hash>zz</a:hash><a:c>3</a:c></a:m>'
        self.assertEqual(calcular_hash(raw), hashlib.md5(b'123').hexdigest())

    def test_xml_quebrado(self):
        r = validar(b'<a><b></a>', 'x.xml')
        self.assertFalse(r['bemFormado'])
        self.assertEqual(r['errosTotal'], 1)

    def test_nao_e_tiss(self):
        r = validar(b'<nota/>', 'x.xml')
        self.assertTrue(r['bemFormado'])
        self.assertTrue(r['avisos'])

    def test_nao_le_entidade_externa(self):
        raw = b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x SYSTEM "file:///c:/windows/win.ini">]><a>&x;</a>'
        r = validar(raw, 'x.xml')
        self.assertNotIn('fonts', str(r).lower())


@override_settings(FATURALE_MODO_DEMO=False)
class ValidadorApiTests(TestCase):
    def test_exige_login_e_valida(self):
        arq = SimpleUploadedFile('lote.xml', montar(), content_type='text/xml')
        self.assertEqual(self.client.post('/api/validador', {'arquivo': arq}).status_code, 401)
        u = Usuario.objects.create_user('fat', password='x', perfil='faturista', first_name='Fat', trocar_senha=False)
        self.client.force_login(u)
        arq = SimpleUploadedFile('lote.xml', montar(), content_type='text/xml')
        r = self.client.post('/api/validador', {'arquivo': arq})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()['hash']['confere'])

    def test_so_xml(self):
        u = Usuario.objects.create_user('fat', password='x', perfil='faturista', first_name='Fat', trocar_senha=False)
        self.client.force_login(u)
        arq = SimpleUploadedFile('lote.pdf', b'%PDF', content_type='application/pdf')
        self.assertEqual(self.client.post('/api/validador', {'arquivo': arq}).status_code, 400)


def guia_sadt(numero, tabela='22', carteira=True):
    cart = f'<ans:numeroCarteira>0000{numero}</ans:numeroCarteira>' if carteira else ''
    return (
        f'<ans:guiaSP-SADT><ans:cabecalhoGuia><ans:registroANS>999999</ans:registroANS><ans:numeroGuiaPrestador>{numero}</ans:numeroGuiaPrestador></ans:cabecalhoGuia>'
        f'<ans:dadosBeneficiario>{cart}<ans:atendimentoRN>N</ans:atendimentoRN></ans:dadosBeneficiario>'
        '<ans:dadosSolicitante><ans:contratadoSolicitante><ans:codigoPrestadorNaOperadora>1</ans:codigoPrestadorNaOperadora></ans:contratadoSolicitante>'
        '<ans:nomeContratadoSolicitante>HOSPITAL EXEMPLO</ans:nomeContratadoSolicitante><ans:profissionalSolicitante><ans:nomeProfissional>MEDICO EXEMPLO</ans:nomeProfissional>'
        '<ans:conselhoProfissional>06</ans:conselhoProfissional><ans:numeroConselhoProfissional>1</ans:numeroConselhoProfissional><ans:UF>31</ans:UF><ans:CBOS>225265</ans:CBOS></ans:profissionalSolicitante></ans:dadosSolicitante>'
        '<ans:dadosSolicitacao><ans:dataSolicitacao>2026-12-01</ans:dataSolicitacao><ans:caraterAtendimento>1</ans:caraterAtendimento></ans:dadosSolicitacao>'
        '<ans:dadosExecutante><ans:contratadoExecutante><ans:codigoPrestadorNaOperadora>1</ans:codigoPrestadorNaOperadora></ans:contratadoExecutante><ans:CNES>9999999</ans:CNES></ans:dadosExecutante>'
        '<ans:dadosAtendimento><ans:tipoAtendimento>23</ans:tipoAtendimento><ans:indicacaoAcidente>9</ans:indicacaoAcidente><ans:regimeAtendimento>01</ans:regimeAtendimento></ans:dadosAtendimento>'
        '<ans:procedimentosExecutados><ans:procedimentoExecutado><ans:sequencialItem>1</ans:sequencialItem><ans:dataExecucao>2026-12-01</ans:dataExecucao>'
        f'<ans:procedimento><ans:codigoTabela>{tabela}</ans:codigoTabela><ans:codigoProcedimento>40301630</ans:codigoProcedimento><ans:descricaoProcedimento>EXAME</ans:descricaoProcedimento></ans:procedimento>'
        '<ans:quantidadeExecutada>1</ans:quantidadeExecutada><ans:reducaoAcrescimo>1.00</ans:reducaoAcrescimo><ans:valorUnitario>10.00</ans:valorUnitario><ans:valorTotal>10.00</ans:valorTotal></ans:procedimentoExecutado></ans:procedimentosExecutados>'
        '<ans:valorTotal><ans:valorProcedimentos>10.00</ans:valorProcedimentos><ans:valorTotalGeral>10.00</ans:valorTotalGeral></ans:valorTotal></ans:guiaSP-SADT>')


def lote_401(*guias):
    """Lote 4.01.00 numa linha só (como muitos sistemas gravam), com hash certo."""
    xml = ('<?xml version="1.0" encoding="ISO-8859-1"?><ans:mensagemTISS xmlns:ans="http://www.ans.gov.br/padroes/tiss/schemas">'
           '<ans:cabecalho><ans:identificacaoTransacao><ans:tipoTransacao>ENVIO_LOTE_GUIAS</ans:tipoTransacao><ans:sequencialTransacao>7</ans:sequencialTransacao>'
           '<ans:dataRegistroTransacao>2026-12-10</ans:dataRegistroTransacao><ans:horaRegistroTransacao>10:00:00</ans:horaRegistroTransacao></ans:identificacaoTransacao>'
           '<ans:origem><ans:identificacaoPrestador><ans:codigoPrestadorNaOperadora>1</ans:codigoPrestadorNaOperadora></ans:identificacaoPrestador></ans:origem>'
           '<ans:destino><ans:registroANS>999999</ans:registroANS></ans:destino><ans:Padrao>4.01.00</ans:Padrao></ans:cabecalho>'
           f'<ans:prestadorParaOperadora><ans:loteGuias><ans:numeroLote>7</ans:numeroLote><ans:guiasTISS>{"".join(guias)}</ans:guiasTISS></ans:loteGuias></ans:prestadorParaOperadora>'
           '<ans:epilogo><ans:hash>{hash}</ans:hash></ans:epilogo></ans:mensagemTISS>')
    h = calcular_hash(xml.replace('{hash}', '').encode('latin-1'))
    return xml.replace('{hash}', h).encode('latin-1')


class CorrecaoTests(TestCase):
    def test_lote_de_exemplo_e_valido(self):
        r = validar(lote_401(guia_sadt('11'), guia_sadt('12')), 'x.xml')
        self.assertTrue(r['estruturaOk'], r['erros'])
        self.assertTrue(r['hash']['confere'])
        self.assertEqual(r['resumo']['numerosGuia'], ['11', '12'])
        self.assertIn('codigoTabela', r['campos'])
        self.assertTrue(any(o['valor'] == '22' and 'TUSS' in o['rotulo'] for o in r['campos']['codigoTabela']['opcoes']))

    def test_sem_carteirinha_mostra_a_guia_e_deixa_preencher(self):
        raw = lote_401(guia_sadt('11'), guia_sadt('12', carteira=False))
        r = validar(raw, 'x.xml')
        self.assertFalse(r['estruturaOk'])
        e = r['erros'][0]
        self.assertEqual(e['guia']['numero'], '12')  # arquivo numa linha só: a guia vem do caminho, não da linha
        self.assertEqual(e['correcao']['tipo'], 'inserir')
        self.assertIn('numeroCarteira', e['correcao']['campos'])
        novo, n, avisos = corrigir(raw, [{'tipo': 'inserir', 'caminho': e['caminho'], 'onde': e['correcao']['onde'],
                                          'campo': 'numeroCarteira', 'valor': '123456'}])
        self.assertEqual((n, avisos), (1, []))
        r2 = validar(novo, 'x.xml')
        self.assertTrue(r2['estruturaOk'], r2['erros'])
        self.assertTrue(r2['hash']['confere'])
        self.assertTrue(novo.startswith(b'<?xml version="1.0" encoding="ISO-8859-1"?>'))

    def test_trocar_tabela_no_lote_e_so_numa_guia(self):
        raw = lote_401(guia_sadt('11', tabela='77'), guia_sadt('12', tabela='77'))
        r = validar(raw, 'x.xml')
        self.assertEqual(r['erros'][0]['correcao']['tipo'], 'valor')
        self.assertTrue(r['erros'][0]['correcao']['opcoes'])
        novo, n, _ = corrigir(raw, [{'tipo': 'trocar', 'campo': 'codigoTabela', 'de': '77', 'para': '22', 'guia': '12'}])
        self.assertEqual(n, 1)
        r2 = validar(novo, 'x.xml')
        self.assertEqual([e['guia']['numero'] for e in r2['erros']], ['11'])
        novo, n, _ = corrigir(novo, [{'tipo': 'trocar', 'campo': 'codigoTabela', 'de': '77', 'para': '22'}])
        self.assertTrue(validar(novo, 'x.xml')['estruturaOk'])

    def test_caminho_e_campo_invalidos_nao_mexem(self):
        raw = lote_401(guia_sadt('11'))
        novo, n, avisos = corrigir(raw, [
            {'tipo': 'valor', 'caminho': '/ans:mensagemTISS/../x', 'valor': '1'},
            {'tipo': 'valor', 'caminho': "/ans:mensagemTISS/ans:cabecalho[position()=1]", 'valor': '1'},
            {'tipo': 'inserir', 'caminho': '/ans:mensagemTISS/ans:cabecalho', 'onde': 'dentro', 'campo': '<x>', 'valor': '1'},
            {'tipo': 'valor', 'caminho': '/ans:mensagemTISS/ans:cabecalho', 'valor': '1'},
        ])
        self.assertEqual(n, 0)
        self.assertEqual(len(avisos), 4)


@override_settings(FATURALE_MODO_DEMO=False)
class CorrecaoApiTests(TestCase):
    def test_corrige_pela_api(self):
        import base64, json
        u = Usuario.objects.create_user('fat', password='x', perfil='faturista', first_name='Fat', trocar_senha=False)
        self.client.force_login(u)
        arq = SimpleUploadedFile('lote.xml', lote_401(guia_sadt('11', tabela='77')), content_type='text/xml')
        r = self.client.post('/api/validador/corrigir', {'arquivo': arq, 'alteracoes': json.dumps(
            [{'tipo': 'trocar', 'campo': 'codigoTabela', 'de': '77', 'para': '22'}])})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d['aplicadas'], 1)
        self.assertTrue(d['resultado']['estruturaOk'])
        self.assertIn(b'<ans:codigoTabela>22<', base64.b64decode(d['xml']))


class EditarGuiaTests(TestCase):
    def _lote_com_dois_itens(self):
        g = guia_sadt('11').replace(
            '</ans:procedimentoExecutado></ans:procedimentosExecutados>',
            '</ans:procedimentoExecutado><ans:procedimentoExecutado><ans:sequencialItem>2</ans:sequencialItem><ans:dataExecucao>2026-12-01</ans:dataExecucao>'
            '<ans:procedimento><ans:codigoTabela>22</ans:codigoTabela><ans:codigoProcedimento>41301013</ans:codigoProcedimento><ans:descricaoProcedimento>TONOMETRIA</ans:descricaoProcedimento></ans:procedimento>'
            '<ans:quantidadeExecutada>2</ans:quantidadeExecutada><ans:reducaoAcrescimo>1.00</ans:reducaoAcrescimo><ans:valorUnitario>15.00</ans:valorUnitario><ans:valorTotal>30.00</ans:valorTotal>'
            '</ans:procedimentoExecutado></ans:procedimentosExecutados>').replace(
            '<ans:valorProcedimentos>10.00</ans:valorProcedimentos><ans:valorTotalGeral>10.00</ans:valorTotalGeral>',
            '<ans:valorProcedimentos>40.00</ans:valorProcedimentos><ans:valorTotalGeral>40.00</ans:valorTotalGeral>')
        return lote_401(g, guia_sadt('12'))

    def test_mostra_itens_da_guia(self):
        from .validador_tiss import detalhar_guia
        gs = detalhar_guia(self._lote_com_dois_itens(), '11')
        self.assertEqual(len(gs), 1)
        self.assertEqual([i['descricao'] for i in gs[0]['itens']], ['EXAME', 'TONOMETRIA'])
        self.assertEqual(gs[0]['totais']['valorTotalGeral'], '40.00')
        self.assertEqual(detalhar_guia(self._lote_com_dois_itens(), '99'), [])

    def test_quantidade_2_para_1_recalcula_item_e_guia(self):
        from .validador_tiss import detalhar_guia
        raw = self._lote_com_dois_itens()
        tono = detalhar_guia(raw, '11')[0]['itens'][1]
        novo, n, avisos = corrigir(raw, [{'tipo': 'item', 'caminho': tono['caminho'], 'quantidade': '1'}])
        self.assertEqual((n, avisos), (1, []))
        g = detalhar_guia(novo, '11')[0]
        self.assertEqual((g['itens'][1]['quantidade'], g['itens'][1]['valorTotal']), ('1', '15.00'))
        self.assertEqual(g['totais'], {'valorProcedimentos': '25.00', 'valorTotalGeral': '25.00'})
        r = validar(novo, 'x.xml')
        self.assertTrue(r['estruturaOk'], r['erros'])
        self.assertTrue(r['hash']['confere'])
        self.assertEqual(r['divergencias'], [])
        self.assertEqual(detalhar_guia(novo, '12')[0]['totais']['valorTotalGeral'], '10.00')  # outra guia intacta

    def test_divergencia_e_recalcular_totais(self):
        raw = self._lote_com_dois_itens().replace(b'<ans:valorTotalGeral>40.00<', b'<ans:valorTotalGeral>55.00<')
        r = validar(raw, 'x.xml')
        self.assertEqual([(d['guia'], d['soma'], d['informado']) for d in r['divergencias']], [('11', 40.0, 55.0)])
        novo, n, _ = corrigir(raw, [{'tipo': 'totais', 'caminho': r['divergencias'][0]['caminho']}])
        self.assertEqual(n, 1)
        self.assertEqual(validar(novo, 'x.xml')['divergencias'], [])

    def test_quantidade_invalida(self):
        from .validador_tiss import detalhar_guia
        raw = self._lote_com_dois_itens()
        tono = detalhar_guia(raw, '11')[0]['itens'][1]
        for q in ('0', '-1', 'abc'):
            with self.assertRaises(ValueError):
                corrigir(raw, [{'tipo': 'item', 'caminho': tono['caminho'], 'quantidade': q}])


class EditarDadosGuiaTests(TestCase):
    def test_acha_pela_guia_da_operadora_e_edita_dados_e_item(self):
        from .validador_tiss import detalhar_guia
        g = guia_sadt('11').replace('</ans:cabecalhoGuia>', '</ans:cabecalhoGuia><ans:dadosAutorizacao><ans:numeroGuiaOperadora>OP77</ans:numeroGuiaOperadora>'
                                    '<ans:dataAutorizacao>2026-11-30</ans:dataAutorizacao><ans:senha>S1</ans:senha></ans:dadosAutorizacao>')
        raw = lote_401(g, guia_sadt('12'))
        self.assertTrue(validar(raw, 'x.xml')['estruturaOk'])
        gs = detalhar_guia(raw, 'OP77')
        self.assertEqual((len(gs), gs[0]['numero'], gs[0]['achadaPor']), (1, '11', 'operadora'))
        campos = {c['campo']: c for c in gs[0]['campos']}
        for c in ('numeroGuiaOperadora', 'dataAutorizacao', 'senha', 'numeroCarteira', 'tipoAtendimento', 'caraterAtendimento', 'dataSolicitacao'):
            self.assertIn(c, campos)
        self.assertTrue(campos['tipoAtendimento']['opcoes'])
        item = gs[0]['itens'][0]
        novo, n, avisos = corrigir(raw, [
            {'tipo': 'valor', 'caminho': campos['numeroCarteira']['caminho'], 'valor': '999888'},
            {'tipo': 'valor', 'caminho': campos['tipoAtendimento']['caminho'], 'valor': '04'},
            {'tipo': 'valor', 'caminho': campos['dataAutorizacao']['caminho'], 'valor': '2026-11-29'},
            {'tipo': 'valor', 'caminho': item['caminhos']['codigoProcedimento'], 'valor': '41301250'},
            {'tipo': 'valor', 'caminho': item['caminhos']['dataExecucao'], 'valor': '2026-12-02'},
            {'tipo': 'item', 'caminho': item['caminho'], 'quantidade': '3'},
        ])
        self.assertEqual((n, avisos), (6, []))
        g2 = detalhar_guia(novo, '11')[0]
        c2 = {c['campo']: c['valor'] for c in g2['campos']}
        self.assertEqual((c2['numeroCarteira'], c2['tipoAtendimento'], c2['dataAutorizacao']), ('999888', '04', '2026-11-29'))
        self.assertEqual((g2['itens'][0]['codigo'], g2['itens'][0]['data'], g2['itens'][0]['valorTotal']), ('41301250', '2026-12-02', '30.00'))
        self.assertEqual(g2['totais']['valorTotalGeral'], '30.00')
        r = validar(novo, 'x.xml')
        self.assertTrue(r['estruturaOk'], r['erros'])
        self.assertTrue(r['hash']['confere'])


class SenhaTests(TestCase):
    def _lote(self):
        com = guia_sadt('11').replace('</ans:cabecalhoGuia>', '</ans:cabecalhoGuia><ans:dadosAutorizacao><ans:numeroGuiaOperadora>OP1</ans:numeroGuiaOperadora>'
                                      '<ans:dataAutorizacao>2026-11-30</ans:dataAutorizacao><ans:senha>S1</ans:senha></ans:dadosAutorizacao>')
        sem = guia_sadt('12').replace('</ans:cabecalhoGuia>', '</ans:cabecalhoGuia><ans:dadosAutorizacao><ans:numeroGuiaOperadora>OP2</ans:numeroGuiaOperadora>'
                                      '<ans:dataAutorizacao>2026-11-30</ans:dataAutorizacao></ans:dadosAutorizacao>')
        return lote_401(com, sem, guia_sadt('13'))

    def test_remover_todas_e_de_uma_guia(self):
        from .validador_tiss import detalhar_guia
        raw = self._lote()
        self.assertEqual(validar(raw, 'x')['resumo']['comSenha'], 1)
        novo, n, _ = corrigir(raw, [{'tipo': 'remover', 'campo': 'senha', 'guia': '12'}])
        self.assertEqual(n, 0)
        novo, n, _ = corrigir(raw, [{'tipo': 'remover', 'campo': 'senha', 'guia': ''}])
        self.assertEqual(n, 1)
        r = validar(novo, 'x')
        self.assertTrue(r['estruturaOk'], r['erros'])
        self.assertEqual(r['resumo']['comSenha'], 0)
        self.assertTrue(r['hash']['confere'])

    def test_colocar_senha_numa_guia(self):
        from .validador_tiss import detalhar_guia
        raw = self._lote()
        novo, n, avisos = corrigir(raw, [{'tipo': 'senha', 'guia': '12', 'valor': 'ABC123'}])
        self.assertEqual((n, avisos), (1, []))
        self.assertEqual(detalhar_guia(novo, '12')[0]['senha'], 'ABC123')
        r = validar(novo, 'x')
        self.assertTrue(r['estruturaOk'], r['erros'])
        self.assertEqual(r['resumo']['comSenha'], 2)
        novo, n, _ = corrigir(novo, [{'tipo': 'senha', 'guia': '11', 'valor': 'NOVA'}])  # troca a que existe
        self.assertEqual(detalhar_guia(novo, '11')[0]['senha'], 'NOVA')
        _, n, avisos = corrigir(raw, [{'tipo': 'senha', 'guia': '13', 'valor': 'X'}])  # sem dados de autorização
        self.assertEqual(n, 0)
        self.assertTrue(avisos)
        _, n, avisos = corrigir(raw, [{'tipo': 'remover', 'campo': 'numeroCarteira'}])
        self.assertEqual(n, 0)
        self.assertTrue(avisos)


class TirarGuiaTests(TestCase):
    def test_tira_a_guia_inteira_e_recalcula_o_hash(self):
        from .validador_tiss import detalhar_guia
        raw = lote_401(guia_sadt('21'), guia_sadt('22'), guia_sadt('23'))
        g = detalhar_guia(raw, '22')[0]
        novo, n, avisos = corrigir(raw, [{'tipo': 'tirar_guia', 'caminho': g['caminho']}])
        self.assertEqual((n, avisos), (1, []))
        r = validar(novo, 'x')
        self.assertTrue(r['estruturaOk'], r['erros'])
        self.assertTrue(r['hash']['confere'])
        self.assertEqual(r['resumo']['guias'], 2)
        self.assertEqual(sorted(r['resumo']['numerosGuia']), ['21', '23'])
        self.assertFalse(detalhar_guia(novo, '22'))

    def test_tirar_junto_com_outra_alteracao_e_a_ultima_guia(self):
        from .validador_tiss import detalhar_guia
        raw = lote_401(guia_sadt('31'), guia_sadt('32'))
        g31, g32 = detalhar_guia(raw, '31')[0], detalhar_guia(raw, '32')[0]
        # a guia 31 vem antes: tirá-la não pode atrapalhar o caminho da alteração na 32
        cart = next(c for c in g32['campos'] if c['campo'] == 'numeroCarteira')
        novo, n, _ = corrigir(raw, [{'tipo': 'tirar_guia', 'caminho': g31['caminho']},
                                    {'tipo': 'valor', 'caminho': cart['caminho'], 'valor': '999'}])
        self.assertEqual(n, 2)
        self.assertEqual(detalhar_guia(novo, '32')[0]['carteira'], '999')
        # a que sobrou é a última: não sai
        g = detalhar_guia(novo, '32')[0]
        novo2, n, avisos = corrigir(novo, [{'tipo': 'tirar_guia', 'caminho': g['caminho']}])
        self.assertEqual(n, 0)
        self.assertTrue(avisos)
        # caminho que não é guia
        _, n, avisos = corrigir(raw, [{'tipo': 'tirar_guia', 'caminho': cart['caminho']}])
        self.assertEqual(n, 0)
        self.assertTrue(avisos)


class RegraCassiTests(TestCase):
    def _guia(self, numero, data, unit='246.32', qtd='1'):
        from decimal import Decimal
        total = f"{(Decimal(unit) * Decimal(qtd)):.2f}"
        g = guia_sadt(numero)
        g = re.sub(r'<ans:dataExecucao>[^<]*</ans:dataExecucao>', f'<ans:dataExecucao>{data}</ans:dataExecucao>', g)
        g = re.sub(r'<ans:quantidadeExecutada>[^<]*</ans:quantidadeExecutada>', f'<ans:quantidadeExecutada>{qtd}</ans:quantidadeExecutada>', g)
        g = re.sub(r'<ans:valorUnitario>[^<]*</ans:valorUnitario>', f'<ans:valorUnitario>{unit}</ans:valorUnitario>', g)
        g = re.sub(r'(<ans:procedimentoExecutado>.*?)<ans:valorTotal>[^<]*</ans:valorTotal>', rf'\g<1><ans:valorTotal>{total}</ans:valorTotal>', g, flags=re.S)
        g = re.sub(r'<ans:valorProcedimentos>[^<]*', f'<ans:valorProcedimentos>{total}', g)
        g = re.sub(r'<ans:valorTotalGeral>[^<]*', f'<ans:valorTotalGeral>{total}', g)
        return g

    def test_volta_3_por_cento_ate_10_11_e_deixa_o_resto(self):
        from .validador_tiss import detalhar_guia
        raw = lote_401(self._guia('41', '2026-11-10'), self._guia('42', '2026-11-11'), self._guia('43', '2026-10-01', '100.00', '2'))
        r = validar(raw, 'x')
        self.assertTrue(r['estruturaOk'], r['erros'])
        regra = next(g for g in r['regras'] if g['chave'] == 'cassi_3')
        self.assertEqual((regra['noPeriodo'], regra['depois']), (2, 1))
        novo, n, avisos = corrigir(raw, [{'tipo': 'regra', 'regra': 'cassi_3'}])
        self.assertEqual(n, 2)
        self.assertTrue(any('depois de 10/11/2026' in a for a in avisos))
        g41, g42, g43 = (detalhar_guia(novo, x)[0] for x in ('41', '42', '43'))
        self.assertEqual((g41['itens'][0]['valorUnitario'], g41['itens'][0]['valorTotal']), ('239.15', '239.15'))
        self.assertEqual(g41['totais']['valorTotalGeral'], '239.15')
        self.assertEqual(g42['itens'][0]['valorUnitario'], '246.32')  # 11/11: fica
        self.assertEqual((g43['itens'][0]['valorUnitario'], g43['itens'][0]['valorTotal']), ('97.09', '194.18'))
        r = validar(novo, 'x')
        self.assertTrue(r['estruturaOk'], r['erros'])
        self.assertTrue(r['hash']['confere'])
        self.assertFalse(r['divergencias'])

    def test_volta_exato_para_qualquer_valor_reajustado(self):
        from decimal import Decimal, ROUND_HALF_UP
        from .validador_tiss import _voltar_reajuste
        from lxml import etree
        for c in range(1, 200001, 7):
            antigo = Decimal(c) / 100
            novo = (antigo * Decimal('1.03')).quantize(Decimal('0.01'), ROUND_HALF_UP)
            volta = (novo / Decimal('1.03')).quantize(Decimal('0.01'), ROUND_HALF_UP)
            self.assertEqual(volta, antigo, c)

    def test_material_nao_muda(self):
        from .validador_tiss import detalhar_guia
        desp = ('<ans:outrasDespesas><ans:despesa><ans:sequencialItem>2</ans:sequencialItem><ans:codigoDespesa>03</ans:codigoDespesa>'
                '<ans:servicosExecutados><ans:dataExecucao>2026-11-01</ans:dataExecucao><ans:codigoTabela>19</ans:codigoTabela>'
                '<ans:codigoProcedimento>123</ans:codigoProcedimento><ans:quantidadeExecutada>1</ans:quantidadeExecutada><ans:unidadeMedida>036</ans:unidadeMedida>'
                '<ans:reducaoAcrescimo>1.00</ans:reducaoAcrescimo><ans:valorUnitario>10.30</ans:valorUnitario><ans:valorTotal>10.30</ans:valorTotal>'
                '<ans:descricaoProcedimento>SERINGA</ans:descricaoProcedimento></ans:servicosExecutados></ans:despesa></ans:outrasDespesas>')
        g = self._guia('44', '2026-11-01').replace('</ans:procedimentosExecutados>', '</ans:procedimentosExecutados>' + desp)
        novo, n, _ = corrigir(lote_401(g), [{'tipo': 'regra', 'regra': 'cassi_3'}])
        self.assertEqual(n, 1)
        d = detalhar_guia(novo, '44')[0]
        mat = next(i for i in d['itens'] if i['tipo'] == 'despesa')
        self.assertEqual(mat['valorTotal'], '10.30')
        self.assertEqual(d['totais']['valorProcedimentos'], '239.15')
        self.assertEqual(d['totais']['valorTotalGeral'], '249.45')
