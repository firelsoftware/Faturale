import io
import json
import zipfile
from xml.sax.saxutils import escape

from django.test import TestCase

from .models import Convenio, PacoteCirurgia, RegraConvenio, Usuario
from .pacotes import ler_planilha

PACOTES_CAB = ['Convenio_base', 'Pacote', 'Código procedimento pacote', 'Procedimento do pacote', 'Itens/procedimentos incluídos',
               'Categorias incluídas', 'Itens/procedimentos excluídos', 'Categorias excluídas', 'Estabelecimento']


def xlsx(abas):
    """Monta um .xlsx mínimo (texto inline) com as abas dadas: {nome: [linhas]}."""
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        folhas, rels = [], []
        for i, (nome, linhas) in enumerate(abas.items(), 1):
            rows = ''.join(f'<row r="{n}">' + ''.join(
                f'<c r="{chr(65 + j)}{n}" t="inlineStr"><is><t>{escape(str(v))}</t></is></c>' for j, v in enumerate(l) if v != '')
                + '</row>' for n, l in enumerate(linhas, 1))
            z.writestr(f'xl/worksheets/sheet{i}.xml', '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                       f'<sheetData>{rows}</sheetData></worksheet>')
            folhas.append(f'<sheet name="{escape(nome)}" sheetId="{i}" r:id="rId{i}"/>')
            rels.append(f'<Relationship Id="rId{i}" Type="worksheet" Target="worksheets/sheet{i}.xml"/>')
        z.writestr('xl/workbook.xml', '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                   'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>' + ''.join(folhas) + '</sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + ''.join(rels) + '</Relationships>')
    return b.getvalue()


PLANILHA = {
    'Resumo por Convênio': [['Convenio', 'Exames - Pacote (CONSULTA)', 'Exames FORA do Pacote'],
                            ['Bradesco', 'BIOMICROSCOPIA, TONOMETRIA', 'OS DEMAIS EXAMES ESTÃO FORA DO PACOTE'],
                            [' Cassi ', 'MAPEAMENTO DE RETINA', 'OCT']],
    'Detalhamento dos Pacotes': [PACOTES_CAB,
                                 ['Bradesco', '104.0', '3.0306027E7', 'Facectomia Com Lente', '', 'Diárias e Taxas; Gases', 'Facectomia', 'Capítulo 3', 'HOB Brasilia - 01-66 Matriz'],
                                 ['Bradesco', '9.0', '3.0306027E7', 'Facectomia Com Lente', '', '', '', '', 'VISCLIN - 01-03 Matriz Itaim']],
    'Cruzamento dos Exames': [['Convenio', 'Exame', 'Status', 'Descrições'],
                              ['Bradesco', 'TONOMETRIA', 'Encontrado', 'Tonometria - Binocular'],
                              ['Bradesco', 'BIOMICROSCOPIA', 'Não localizado por correspondência textual']],
}


class PacotesTests(TestCase):
    def setUp(self):
        self.brad = Convenio.objects.create(nome='Bradesco Saúde')
        self.cassi = Convenio.objects.create(nome='Cassi')
        RegraConvenio.objects.create(convenio=self.cassi, unidade='ISOB', titulo='Novo pacote', composicao='não mexer')

    def test_leitura_so_hob(self):
        d = ler_planilha(xlsx(PLANILHA))
        self.assertEqual(len(d['resumo']), 2)
        self.assertEqual([(p['numero'], p['codigo']) for p in d['pacotes']], [('104', '30306027')])  # VISCLIN fica de fora

    def test_ler_e_gravar(self):
        ti = Usuario.objects.create_user('ti', password='x', perfil='ti', trocar_senha=False)
        self.client.force_login(ti)
        f = io.BytesIO(xlsx(PLANILHA)); f.name = 'POP convênios.xlsx'
        r = self.client.post('/api/regras/pacotes/ler', {'arquivo': f}).json()
        mapa = {x['nome']: x['convenios'] for x in r['nomes']}
        self.assertEqual(mapa, {'Bradesco': [self.brad.id], 'Cassi': [self.cassi.id]})
        f = io.BytesIO(xlsx(PLANILHA)); f.name = 'POP convênios.xlsx'
        r = self.client.post('/api/regras/pacotes/gravar', {'arquivo': f, 'mapa': json.dumps(mapa)}).json()
        self.assertEqual((r['regras'], r['pacotes']), (2, 1))
        regra = RegraConvenio.objects.get(convenio=self.brad, titulo='Pacote de consulta')
        self.assertIn('TONOMETRIA', regra.composicao)
        self.assertIn('✓ TONOMETRIA', regra.descricao)
        self.assertIn('? BIOMICROSCOPIA', regra.descricao)
        self.assertEqual(RegraConvenio.objects.get(titulo='Novo pacote').composicao, 'não mexer')
        # importar de novo refaz a regra e troca os pacotes, sem duplicar
        f = io.BytesIO(xlsx(PLANILHA)); f.name = 'x.xlsx'
        self.client.post('/api/regras/pacotes/gravar', {'arquivo': f, 'mapa': json.dumps(mapa)})
        self.assertEqual(RegraConvenio.objects.filter(titulo='Pacote de consulta').count(), 2)
        self.assertEqual(PacoteCirurgia.objects.count(), 1)
        r = self.client.get('/api/regras/pacotes', {'busca': 'facec'}).json()
        self.assertEqual(r['itens'][0]['convenio'], 'Bradesco Saúde')

    def test_faturista_consulta_mas_nao_importa(self):
        fat = Usuario.objects.create_user('fat', password='x', trocar_senha=False)
        self.client.force_login(fat)
        f = io.BytesIO(xlsx(PLANILHA)); f.name = 'p.xlsx'
        self.assertEqual(self.client.post('/api/regras/pacotes/ler', {'arquivo': f}).status_code, 403)
        self.assertEqual(self.client.get('/api/regras/pacotes', {'busca': 'facec'}).status_code, 200)

    def test_arquivo_invalido(self):
        ti = Usuario.objects.create_user('ti', password='x', perfil='ti', trocar_senha=False)
        self.client.force_login(ti)
        f = io.BytesIO(b'nada'); f.name = 'p.xlsx'
        self.assertEqual(self.client.post('/api/regras/pacotes/ler', {'arquivo': f}).status_code, 400)
