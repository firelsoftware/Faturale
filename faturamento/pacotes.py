"""Planilha "POP convênios" (.xlsx): o que está dentro e fora do pacote de consulta de cada
convênio, o cruzamento dos exames e a composição dos pacotes de cirurgia.

A planilha é lida aqui no servidor e o conteúdo vai para o banco. O arquivo não fica guardado,
e nada dele entra no repositório (é informação comercial dos contratos).
"""
import re
import zipfile
from decimal import Decimal, InvalidOperation
from io import BytesIO

from lxml import etree

from .pop import casar, normalizar

MAX_ARQUIVO = 15 * 1024 * 1024
MAX_PARTE = 60 * 1024 * 1024  # cada XML descompactado
MAX_LINHAS = 50000
NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
NS_R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'

ABA_RESUMO = 'resumo por convenio'
ABA_PACOTES = 'detalhamento dos pacotes'
ABA_CRUZAMENTO = 'cruzamento dos exames'
SO_UNIDADES = 'HOB'  # dos pacotes de cirurgia, só os estabelecimentos do HOB
TITULO_REGRA = 'Pacote de consulta'

# Nomes da planilha que não batem sozinhos com o cadastro do Faturale
APELIDOS = {
    'BRADESCO': 'BRADESCO SAUDE', 'GDF SAUDE': 'INAS', 'CODEVASF': 'CASEC', 'CODEVASF CASEC': 'CASEC',
    'SINDIFISCO': 'UNAFISCO', 'CAPESESP': 'CAPSESP', 'BENEFIZ': 'BENEFIS', 'CBMDF': 'BOMBEIRO',
    'CBMDF CONVENIO': 'BOMBEIRO', 'CORPO DE BOMBEIROS MILITAR DO DISTRITO FEDERAL': 'BOMBEIRO',
    'HOSPITAL NAVAL': 'NAVAL', 'MEDISERVICE': 'MEDSERVICE', 'POLICIA POLICIA FEDERAL': 'POLICIA FEDERAL',
    'ALLIANS WORLDWIDE': 'ALLIANZ', 'ALLIANZ SAUDE AGF': 'ALLIANZ', 'NOTRE DAME': 'NOTREDAME',
    'NOTRE DAME MINAS GERAIS': 'NOTREDAME MINAS', 'NOTRE DAME INTERMEDICA SAUDE S A': 'NOTRE DAME INTERMEDICA SAUDE S A',
    'POSTAL SAUDE ECT': 'POSTAL SAUDE', 'RISA SAUDE': 'RISA', 'AFEB BRASAL': 'AFEB', 'PETROBRAS SAUDE': 'PETROBRAS',
    'MAPFRE SAUDE': 'MAPFRE', 'CENTRO MEDICO CHECKUP': 'CENTRO MEDICO', 'PREVERMED': 'PREVERMED',
    'STJ PRO SER': 'STJ', 'TJDFT PRO SAUDE': 'TJDFT', 'TRF 1A REGIAO PRO SOCIAL': 'TRF 1A REGIAO',
    'TRE SAUDE': 'TRE', 'TRT SAUDE': 'TRT', 'BRB SAUDE': 'BRB', 'GAMA SAUDE': 'GAMA', 'SUL AMERICA': 'SULAMERICA',
    'CAMARA DOS DEPUTADOS': 'CAMARA', 'SENADO FEDERAL': 'SENADO', 'PLENUM ASSISTENCIA MEDICA': 'PLENUM',
    'LIFE EMPRESARIAL': 'LIFE', 'MPU': 'MPU', 'PLAN ASSISTE MPU': 'PLAN ASSISTE MPU',
    'SUL AMERICA REDE EXCLUSIVA': 'SULAMERICA', 'CNU INTERCAMBIO': 'CNU INTERCAMBIO',
    'CNU CENTRAL NACIONAL UNIMED': 'CNU', 'TRF': 'TRF 1A REGIAO',
}


def _ler_zip(dados):
    if len(dados) > MAX_ARQUIVO:
        raise ValueError('Planilha muito grande (máximo 15 MB).')
    try:
        z = zipfile.ZipFile(BytesIO(dados))
    except zipfile.BadZipFile:
        raise ValueError('Isso não é uma planilha .xlsx.')
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=True)

    def xml(nome):
        try:
            info = z.getinfo(nome)
        except KeyError:
            return None
        if info.file_size > MAX_PARTE:
            raise ValueError('Planilha com conteúdo grande demais.')
        return etree.fromstring(z.read(nome), parser)
    return xml


def _coluna(ref):
    n = 0
    for ch in re.match(r'[A-Z]+', ref)[0]:
        n = n * 26 + ord(ch) - 64
    return n - 1


def ler_xlsx(dados):
    """{nome da aba (minúsculo, sem acento): [linhas]}; cada linha é uma lista de textos."""
    xml = _ler_zip(dados)
    wb, rels = xml('xl/workbook.xml'), xml('xl/_rels/workbook.xml.rels')
    if wb is None or rels is None:
        raise ValueError('Isso não é uma planilha .xlsx.')
    textos = []
    ss = xml('xl/sharedStrings.xml')
    if ss is not None:
        for si in ss.iter(f'{{{NS}}}si'):
            textos.append(''.join(t.text or '' for t in si.iter(f'{{{NS}}}t')))
    alvo = {r.get('Id'): r.get('Target') for r in rels}
    abas = {}
    for s in wb.iter(f'{{{NS}}}sheet'):
        caminho = (alvo.get(s.get(f'{{{NS_R}}}id')) or '').lstrip('/')
        caminho = caminho if caminho.startswith('xl/') else f'xl/{caminho}'
        folha = xml(caminho)
        if folha is None:
            continue
        linhas = []
        for row in folha.iter(f'{{{NS}}}row'):
            vals = {}
            for c in row.iter(f'{{{NS}}}c'):
                v, tipo = c.find(f'{{{NS}}}v'), c.get('t')
                if tipo == 's' and v is not None:
                    x = textos[int(v.text)] if v.text and v.text.isdigit() and int(v.text) < len(textos) else ''
                elif tipo == 'inlineStr':
                    x = ''.join(t.text or '' for t in c.iter(f'{{{NS}}}t'))
                else:
                    x = v.text if v is not None else ''
                x = (x or '').strip()
                if x and c.get('r'):
                    vals[_coluna(c.get('r'))] = x
            if vals:
                linhas.append([vals.get(i, '') for i in range(max(vals) + 1)])
            if len(linhas) > MAX_LINHAS:
                raise ValueError('Planilha com linhas demais.')
        abas[normalizar(s.get('name')).lower()] = linhas
    return abas


def _numero(txt):
    """'104.0' → '104'; '3.0306027E7' → '30306027'. Texto que não é número fica como está."""
    try:
        d = Decimal(str(txt).strip())
    except (InvalidOperation, ValueError):
        return str(txt or '').strip()
    return str(int(d)) if d == d.to_integral_value() else str(d)


def _col(linha, i):
    return linha[i].strip() if i < len(linha) else ''


def ler_planilha(dados):
    abas = ler_xlsx(dados)
    faltam = [a for a in (ABA_RESUMO, ABA_PACOTES, ABA_CRUZAMENTO) if a not in abas]
    if faltam:
        raise ValueError('A planilha precisa das abas "Resumo por Convênio", "Detalhamento dos Pacotes" '
                         'e "Cruzamento dos Exames".')
    resumo = {}
    for l in abas[ABA_RESUMO][1:]:
        nome = _col(l, 0)
        if not nome:
            continue
        r = resumo.setdefault(nome, {'nome': nome, 'dentro': [], 'fora': []})
        for i, campo in ((1, 'dentro'), (2, 'fora')):
            if _col(l, i) and _col(l, i) not in r[campo]:
                r[campo].append(_col(l, i))
    cruzamento = {}
    for l in abas[ABA_CRUZAMENTO][1:]:
        if _col(l, 0) and _col(l, 1):
            cruzamento.setdefault(_col(l, 0), []).append(
                {'exame': _col(l, 1), 'achado': normalizar(_col(l, 2)) == 'ENCONTRADO', 'na_tabela': _col(l, 3)})
    pacotes = []
    for l in abas[ABA_PACOTES][1:]:
        unidade = _col(l, 8)
        if not _col(l, 0) or not unidade.upper().startswith(SO_UNIDADES):
            continue
        pacotes.append({'convenio': _col(l, 0), 'numero': _numero(_col(l, 1)), 'codigo': _numero(_col(l, 2)),
                        'procedimento': _col(l, 3), 'itens_incluidos': _col(l, 4), 'categorias_incluidas': _col(l, 5),
                        'itens_excluidos': _col(l, 6), 'categorias_excluidas': _col(l, 7), 'unidade': unidade})
    return {'resumo': list(resumo.values()), 'cruzamento': cruzamento, 'pacotes': pacotes}


def nomes_da_planilha(d):
    """Cada nome de convênio que aparece na planilha, com o que tem dele."""
    nomes = {}
    for r in d['resumo']:
        nomes.setdefault(r['nome'], {'nome': r['nome'], 'resumo': True, 'pacotes': 0, 'cruzamento': 0})
    for n, itens in d['cruzamento'].items():
        nomes.setdefault(n, {'nome': n, 'resumo': False, 'pacotes': 0, 'cruzamento': 0})['cruzamento'] = len(itens)
    for p in d['pacotes']:
        nomes.setdefault(p['convenio'], {'nome': p['convenio'], 'resumo': False, 'pacotes': 0, 'cruzamento': 0})['pacotes'] += 1
    return sorted(nomes.values(), key=lambda x: normalizar(x['nome']))


def casar_nomes(nomes, convenios):
    """Põe em cada nome os ids dos convênios do Faturale que batem (pelo nome ou pelo apelido)."""
    base = {normalizar(n): cid for cid, n in convenios}
    secoes = []
    for x in nomes:
        alvo = normalizar(x['nome'])
        apelido = APELIDOS.get(alvo)
        if apelido and apelido in base:
            x['convenios'] = [base[apelido]]
        else:
            s = {'titulo': x['nome']}
            casar([s], convenios)
            x['convenios'] = s['convenios'][:3]
        secoes.append(x)
    return secoes


def texto_regra(resumo, cruzamento):
    """Campos da regra "Pacote de consulta" de um convênio."""
    dentro = '\n'.join(resumo['dentro']) if resumo else ''
    fora = '\n'.join(resumo['fora']) if resumo else ''
    linhas = []
    for c in cruzamento or []:
        if c['achado']:
            linhas.append(f"✓ {c['exame']}" + (f" — na tabela: {c['na_tabela']}" if c['na_tabela'] else ''))
        else:
            linhas.append(f"? {c['exame']} — não localizado na tabela de pacotes")
    descricao = ('Conferência dos exames com a tabela de pacotes:\n' + '\n'.join(linhas)) if linhas else ''
    return {'composicao': dentro, 'observacao': f'Fora do pacote: {fora}' if fora else '', 'descricao': descricao}
