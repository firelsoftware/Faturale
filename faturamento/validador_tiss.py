"""Validador de XML TISS: estrutura (esquema XSD oficial da ANS) e hash.

O arquivo é lido na memória e não é gravado nem registrado em log.
Os esquemas ficam em tiss_xsd/<versão>/ (pacotes "Componente de Comunicação" da ANS).
"""
import hashlib
import re
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

from lxml import etree

PASTA_XSD = Path(__file__).resolve().parent / 'tiss_xsd'
NS = 'http://www.ans.gov.br/padroes/tiss/schemas'
TAMANHO_MAXIMO = 15 * 1024 * 1024
MAX_ERROS = 300


def versoes_disponiveis():
    return sorted(f'{p.name[0:2].lstrip("0") or "0"}.{p.name[2:4]}.{p.name[4:6]}' for p in PASTA_XSD.iterdir() if p.is_dir())


def _pasta(versao):
    partes = versao.split('.')
    if len(partes) != 3 or not all(p.isdigit() for p in partes):
        return None
    return ''.join(p.zfill(2) for p in partes)


@lru_cache(maxsize=6)
def esquema(versao):
    """Esquema da versão (ex.: '4.01.00'), ou None se não houver o pacote dela."""
    pasta = _pasta(versao)
    if not pasta:
        return None
    a, b, c = pasta[0:2], pasta[2:4], pasta[4:6]
    arquivo = PASTA_XSD / pasta / f'tissV{int(a)}_{b}_{c}.xsd'
    if not arquivo.exists():
        return None
    return etree.XMLSchema(etree.parse(str(arquivo)))


# ---------- opções dos campos (lista fechada do esquema) ----------
# Campos que dá para trocar em todo o lote de uma vez
CAMPOS_TROCA = ['codigoTabela', 'tipoAtendimento', 'caraterAtendimento', 'regimeAtendimento', 'indicacaoAcidente',
                'tipoConsulta', 'viaAcesso', 'tecnicaUtilizada', 'conselhoProfissional', 'UF', 'grauPart']
_XS = '{http://www.w3.org/2001/XMLSchema}'
_ROTULO = re.compile(r'^\s*([0-9A-Za-z]{1,6})\s*[-_\t ]\s*(\S.*?)\s*$')


@lru_cache(maxsize=8)
def _tipos(versao):
    """{nome do tipo simples: [(valor, rótulo)]} e {nome do elemento: [tipos]} da versão."""
    pasta = _pasta(versao)
    if not pasta or not (PASTA_XSD / pasta).is_dir():
        return {}, {}
    tipos, elementos = {}, {}
    parser = etree.XMLParser(resolve_entities=False, no_network=True, remove_comments=False)
    for arq in sorted((PASTA_XSD / pasta).glob('tiss*.xsd')):
        doc = etree.parse(str(arq), parser).getroot()
        for st in doc.iter(f'{_XS}simpleType'):
            nome = st.get('name')
            if not nome:
                continue
            valores = [e.get('value') for e in st.iter(f'{_XS}enumeration')]
            if not valores:
                continue
            rotulos = {}
            for c in st.iter(etree.Comment):
                for linha in (c.text or '').splitlines():
                    m = _ROTULO.match(linha)
                    if m and m[1] in valores and m[1] not in rotulos:
                        rotulos[m[1]] = re.sub(r'\s+_\s+', ' – ', m[2])
            tipos[nome] = [(v, rotulos.get(v, '')) for v in valores]
        for el in doc.iter(f'{_XS}element'):
            if el.get('name') and el.get('type'):
                elementos.setdefault(el.get('name'), [])
                t = el.get('type').split(':')[-1]
                if t not in elementos[el.get('name')]:
                    elementos[el.get('name')].append(t)
    return tipos, elementos


# Rótulos que o esquema não traz (tabelas de domínio 50, 76 e 77 da ANS)
ROTULOS = {
    'tipoAtendimento': {'22': 'Telessaúde', '23': 'Exame'},
    'regimeAtendimento': {'01': 'Ambulatorial', '02': 'Domiciliar', '03': 'Internação', '04': 'Pronto-socorro', '05': 'Telessaúde'},
    'saudeOcupacional': {'01': 'Admissional', '02': 'Demissional', '03': 'Periódico', '04': 'Retorno ao trabalho',
                         '05': 'Mudança de função', '06': 'Promoção à saúde'},
}


def opcoes(versao, campo, odonto=False):
    """[{valor, rotulo}] permitidos para o campo nesta versão (vazio se o campo é livre)."""
    tipos, elementos = _tipos(versao)
    vistos, saida = set(), []
    for t in elementos.get(campo, []):
        if 'odonto' in t.lower() and not odonto:
            continue
        for v, rot in tipos.get(t, []):
            if v not in vistos:
                vistos.add(v)
                saida.append({'valor': v, 'rotulo': rot or ROTULOS.get(campo, {}).get(v, '')})
    return saida


# ---------- hash TISS ----------
# MD5 do texto de todos os elementos, na ordem, sem espaços nas pontas, sem o hash e sem a declaração <?xml?>.
_HASH = re.compile(r'<(?:[\w.-]+:)?hash>[\s\S]*?</(?:[\w.-]+:)?hash>')
_DECL = re.compile(r'<\?xml[\s\S]*?\?>')
_COMENT = re.compile(r'<!--[\s\S]*?-->')
_TEXTO = re.compile(r'>([^<]*)<')
_PONTAS = ' \t\n\r\x0b\x0c'


def _texto_junto(texto):
    corpo = _COMENT.sub('', _DECL.sub('', _HASH.sub('', texto)))
    return ''.join(m.group(1).strip(_PONTAS) for m in _TEXTO.finditer(corpo))


def calcular_hash(raw):
    """Hash como a ANS calcula: sobre os bytes do arquivo (1 caractere = 1 byte)."""
    return hashlib.md5(_texto_junto(raw.decode('latin-1')).encode('latin-1')).hexdigest()


def _hash_utf8(raw):
    """Variante: arquivo gravado em UTF-8 com o hash calculado sobre o texto em ISO-8859-1."""
    try:
        junto = _texto_junto(raw.decode('utf-8'))
        return hashlib.md5(junto.encode('latin-1')).hexdigest()
    except (UnicodeDecodeError, UnicodeEncodeError):
        return None


# ---------- mensagens em português ----------
def _nome(qn):
    return re.sub(r'\{[^}]*\}', '', qn).strip()


def _lista(txt):
    return ', '.join(_nome(x) for x in re.split(r'\s*,\s*', txt.strip(' ()')) if x) or '—'


TRADUCOES = [
    (re.compile(r"Element '([^']+)': This element is not expected\. Expected is one of \( ?(.+?) ?\)\."),
     lambda m: (_nome(m[1]), f'Neste ponto era esperado um destes campos: {_lista(m[2])}. Ele está faltando, fora de ordem, ou {_nome(m[1])} não existe nesta versão.')),
    (re.compile(r"Element '([^']+)': This element is not expected\. Expected is \( ?(.+?) ?\)\."),
     lambda m: (_nome(m[1]), f'Neste ponto era esperado o campo {_lista(m[2])}. Ele está faltando, fora de ordem, ou {_nome(m[1])} não existe nesta versão.')),
    (re.compile(r"Element '([^']+)': This element is not expected\."),
     lambda m: (_nome(m[1]), 'Campo a mais: não deveria estar aqui (ou já terminou o bloco).')),
    (re.compile(r"Element '([^']+)': Missing child element\(s\)\. Expected is one of \( ?(.+?) ?\)\."),
     lambda m: (_nome(m[1]), f'Falta campo obrigatório dentro de {_nome(m[1])}: um destes: {_lista(m[2])}.')),
    (re.compile(r"Element '([^']+)': Missing child element\(s\)\. Expected is \( ?(.+?) ?\)\."),
     lambda m: (_nome(m[1]), f'Falta campo obrigatório dentro de {_nome(m[1])}: {_lista(m[2])}.')),
    (re.compile(r"Element '([^']+)': \[facet 'enumeration'\] The value '([^']*)' is not an element of the set \{(.*)\}\."),
     lambda m: (_nome(m[1]), f"O valor '{m[2]}' não está entre os permitidos ({m[3].replace(chr(39), '')[:160]}).")),
    (re.compile(r"Element '([^']+)': \[facet 'maxLength'\] The value '([^']*)' has a length of '(\d+)'; this exceeds the allowed maximum length of '(\d+)'\."),
     lambda m: (_nome(m[1]), f'Texto grande demais: tem {m[3]} caracteres e o máximo é {m[4]}.')),
    (re.compile(r"Element '([^']+)': \[facet 'minLength'\] The value '([^']*)' has a length of '(\d+)'; this underruns the allowed minimum length of '(\d+)'\."),
     lambda m: (_nome(m[1]), 'Campo vazio.' if m[3] == '0' else f'Texto curto demais: tem {m[3]} caracteres e o mínimo é {m[4]}.')),
    (re.compile(r"Element '([^']+)': \[facet 'length'\] The value '([^']*)' has a length of '(\d+)'; this differs from the allowed length of '(\d+)'\."),
     lambda m: (_nome(m[1]), f"O valor '{m[2]}' tem {m[3]} caracteres; o campo exige exatamente {m[4]}.")),
    (re.compile(r"Element '([^']+)': \[facet 'pattern'\] The value '([^']*)' is not accepted by the pattern '([^']*)'\."),
     lambda m: (_nome(m[1]), 'Campo vazio.' if m[2] == '' else f"O valor '{m[2]}' não está no formato aceito.")),
    (re.compile(r"Element '([^']+)': \[facet 'totalDigits'\] The value '([^']*)' has more digits than are allowed \('(\d+)'\)\."),
     lambda m: (_nome(m[1]), f"O valor '{m[2]}' tem dígitos demais (máximo {m[3]}).")),
    (re.compile(r"Element '([^']+)': \[facet 'fractionDigits'\] The value '([^']*)' has more fractional digits than are allowed \('(\d+)'\)\."),
     lambda m: (_nome(m[1]), f"O valor '{m[2]}' tem casas decimais demais (máximo {m[3]}).")),
    (re.compile(r"Element '([^']+)': \[facet 'minInclusive'\] The value '([^']*)' is less than the minimum value allowed \('([^']*)'\)\."),
     lambda m: (_nome(m[1]), f"O valor '{m[2]}' é menor que o mínimo permitido ({m[3]}).")),
    (re.compile(r"Element '([^']+)': \[facet 'maxInclusive'\] The value '([^']*)' is greater than the maximum value allowed \('([^']*)'\)\."),
     lambda m: (_nome(m[1]), f"O valor '{m[2]}' é maior que o máximo permitido ({m[3]}).")),
    (re.compile(r"Element '([^']+)': '([^']*)' is not a valid value of the atomic type 'xs:date'\."),
     lambda m: (_nome(m[1]), f"Data inválida: '{m[2]}'. O formato é AAAA-MM-DD.")),
    (re.compile(r"Element '([^']+)': '([^']*)' is not a valid value of the atomic type 'xs:time'\."),
     lambda m: (_nome(m[1]), f"Hora inválida: '{m[2]}'. O formato é HH:MM:SS.")),
    (re.compile(r"Element '([^']+)': '([^']*)' is not a valid value of the atomic type 'xs:(decimal|integer|int|positiveInteger)'\."),
     lambda m: (_nome(m[1]), f"Número inválido: '{m[2]}'. Use ponto como separador decimal, sem milhar.")),
    (re.compile(r"Element '([^']+)': '([^']*)' is not a valid value of the (?:local )?atomic type"),
     lambda m: (_nome(m[1]), _valor_invalido(_nome(m[1]), m[2]))),
    (re.compile(r"Element '([^']+)': No matching global declaration available for the validation root\."),
     lambda m: (_nome(m[1]), 'O arquivo não começa com mensagemTISS: não é uma mensagem TISS.')),
    (re.compile(r"Element '([^']+)': Character content other than whitespace is not allowed"),
     lambda m: (_nome(m[1]), 'Tem texto solto dentro deste bloco (ele só pode ter outros campos).')),
]


def _valor_invalido(campo, valor):
    c = campo.lower()
    if c.startswith('data'):
        return f"Data inválida: '{valor}'. O formato é AAAA-MM-DD."
    if c.startswith('hora'):
        return f"Hora inválida: '{valor}'. O formato é HH:MM:SS."
    if c.startswith(('valor', 'quantidade', 'reducao', 'percentual')):
        return f"Número inválido: '{valor}'. Use ponto como separador decimal, sem separador de milhar."
    return f"O valor '{valor}' não é válido para este campo."


def traduzir(msg):
    for rx, fn in TRADUCOES:
        m = rx.search(msg)
        if m:
            return fn(m)
    m = re.search(r"Element '([^']+)'", msg)
    return (_nome(m[1]) if m else ''), msg


# ---------- leitura ----------
def _local(el):
    return etree.QName(el).localname if isinstance(el.tag, str) else ''


def _texto(raiz, nome):
    achado = raiz.find(f'.//{{{NS}}}{nome}')
    return (achado.text or '').strip() if achado is not None else ''


def _guias(raiz):
    """[(linha inicial, tipo, número da guia no prestador)] de cada guia do lote."""
    guias = []
    for bloco in raiz.iter(f'{{{NS}}}guiasTISS'):
        for g in bloco:
            if isinstance(g.tag, str):
                guias.append((g.sourceline or 0, _local(g), _texto(g, 'numeroGuiaPrestador')))
    return sorted(guias)


def _guia_da_linha(guias, linha):
    atual = None
    for ini, tipo, num in guias:
        if ini <= linha:
            atual = (tipo, num)
        else:
            break
    return atual


_PASSO = re.compile(r'^(?:[\w.-]+:)?([\w.-]+)(?:\[(\d{1,6})\])?$')


def achar(raiz, caminho):
    """Elemento do caminho que o libxml dá no erro (/ans:a/ans:b[2]/ans:c). Sem XPath: só nomes e posições."""
    passos = [p for p in (caminho or '').split('/') if p]
    if not passos or len(passos) > 40:
        return None
    m = _PASSO.match(passos[0])
    if not m or m[1] != _local(raiz):
        return None
    el = raiz
    for passo in passos[1:]:
        m = _PASSO.match(passo)
        if not m:
            return None
        filhos = [f for f in el if isinstance(f.tag, str) and _local(f) == m[1]]
        i = int(m[2] or 1) - 1
        if i < 0 or i >= len(filhos):
            return None
        el = filhos[i]
    return el


def _guia_do(el):
    while el is not None:
        pai = el.getparent()
        if pai is not None and _local(pai) == 'guiasTISS':
            return _local(el), _texto(el, 'numeroGuiaPrestador')
        el = pai
    return None


_ESPERADO = re.compile(r"Element '[^']+': (This element is not expected|Missing child element\(s\))\. Expected is (?:one of )?\( ?(.+?) ?\)\.")


def _correcao(msg, el, enumeracao, versao, odonto):
    """Como a tela pode ajudar a corrigir este erro."""
    m = _ESPERADO.search(msg)
    if m:
        campos = [n for n in (_nome(x) for x in re.split(r'\s*,\s*', m[2])) if re.fullmatch(r'[A-Za-z][\w-]*', n)]
        if campos:
            return {'tipo': 'inserir', 'onde': 'antes' if m[1].startswith('This') else 'dentro', 'campos': campos}
        return None
    if el is None or len([f for f in el if isinstance(f.tag, str)]):
        return None
    if 'is not a valid value' in msg or '[facet' in msg:
        ops = enumeracao or opcoes(versao, _local(el), odonto)
        return {'tipo': 'valor', 'opcoes': ops}
    return None


# ---------- itens (procedimentos e despesas) e totais da guia ----------
# Despesa (codigoDespesa) -> campo do bloco valorTotal da guia
TOTAL_DA_DESPESA = {'01': 'valorGasesMedicinais', '02': 'valorMedicamentos', '03': 'valorMateriais',
                    '05': 'valorDiarias', '07': 'valorTaxasAlugueis', '08': 'valorOPME'}
_CENTAVO = Decimal('0.01')


def _dec(txt):
    try:
        return Decimal((txt or '').strip())
    except InvalidOperation:
        return None


def _filho(el, nome):
    for f in el:
        if isinstance(f.tag, str) and _local(f) == nome:
            return f
    return None


def _itens(guia):
    """Elementos que têm quantidadeExecutada e valorTotal: procedimentos e despesas."""
    itens = []
    for q in guia.iter(f'{{{NS}}}quantidadeExecutada'):
        item = q.getparent()
        if _filho(item, 'valorTotal') is not None:
            itens.append(item)
    return itens


def _total_da_categoria(item):
    """Campo do valorTotal da guia em que o item entra."""
    el = item
    while el is not None:
        if _local(el) == 'despesa':
            cod = _filho(el, 'codigoDespesa')
            return TOTAL_DA_DESPESA.get((cod.text or '').strip() if cod is not None else '', '')
        el = el.getparent()
    return 'valorProcedimentos'


def _bloco_total(guia):
    """(bloco valorTotal com valorTotalGeral, ou None; elemento do total geral)."""
    bloco = _filho(guia, 'valorTotal')
    if bloco is not None and _filho(bloco, 'valorTotalGeral') is not None:
        return bloco, _filho(bloco, 'valorTotalGeral')
    honor = _filho(guia, 'valorTotalHonorarios')
    return None, honor


def _guias_el(raiz):
    return [g for b in raiz.iter(f'{{{NS}}}guiasTISS') for g in b if isinstance(g.tag, str)]


def divergencias(raiz):
    """Guias em que a soma dos itens não bate com o total geral informado."""
    saida = []
    arvore = etree.ElementTree(raiz)
    for g in _guias_el(raiz):
        itens = _itens(g)
        _, geral = _bloco_total(g)
        if not itens or geral is None:
            continue
        soma = sum((_dec(_filho(i, 'valorTotal').text) or Decimal(0)) for i in itens)
        informado = _dec(geral.text)
        if informado is not None and abs(soma - informado) >= _CENTAVO:
            saida.append({'guia': _texto(g, 'numeroGuiaPrestador'), 'tipo': _local(g), 'caminho': arvore.getpath(g),
                          'soma': float(soma), 'informado': float(informado)})
    return saida


# Campos da guia que a tela deixa editar (os que existirem no arquivo), na ordem em que aparecem
CAMPOS_GUIA = [
    ('numeroGuiaOperadora', 'Guia na operadora'), ('guiaPrincipal', 'Guia principal'), ('dataAutorizacao', 'Data da autorização'),
    ('senha', 'Senha'), ('dataValidadeSenha', 'Validade da senha'), ('numeroCarteira', 'Carteirinha'),
    ('validadeCarteira', 'Validade da carteirinha'), ('atendimentoRN', 'Atendimento a RN'), ('nomeBeneficiario', 'Nome do beneficiário'),
    ('dataSolicitacao', 'Data da solicitação'), ('caraterAtendimento', 'Caráter do atendimento'), ('indicacaoClinica', 'Indicação clínica'),
    ('tipoAtendimento', 'Tipo de atendimento'), ('indicacaoAcidente', 'Indicação de acidente'), ('tipoConsulta', 'Tipo de consulta'),
    ('motivoEncerramento', 'Motivo de encerramento'), ('regimeAtendimento', 'Regime de atendimento'), ('saudeOcupacional', 'Saúde ocupacional'),
    ('dataInicioFaturamento', 'Início do faturamento'), ('dataFinalFaturamento', 'Fim do faturamento'), ('dataAtendimento', 'Data do atendimento'),
    ('tipoInternacao', 'Tipo de internação'), ('regimeInternacao', 'Regime de internação'), ('CNES', 'CNES do executante'),
]
CAMPOS_ITEM = ['dataExecucao', 'codigoTabela', 'codigoProcedimento', 'descricaoProcedimento']
_BLOCOS_ITEM = {'procedimentoExecutado', 'procedimentosExecutados', 'outrasDespesas', 'despesa', 'procedimentoRealizado',
                'procedimentosRealizados', 'valorTotal', 'observacao'}


def _dentro_de_item(el, guia):
    el = el.getparent()
    while el is not None and el is not guia:
        if _local(el) in _BLOCOS_ITEM:
            return True
        el = el.getparent()
    return False


def detalhar_guia(raw, numero):
    """Guias cujo número no prestador ou na operadora é este, com os campos e itens para editar."""
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    raiz = etree.fromstring(raw, parser)
    arvore = etree.ElementTree(raiz)
    versao = _texto(raiz, 'Padrao') or _texto(raiz, 'versaoPadrao')
    numero = (numero or '').strip()
    saida = []
    for g in _guias_el(raiz):
        prest, oper = _texto(g, 'numeroGuiaPrestador'), _texto(g, 'numeroGuiaOperadora')
        if numero not in (prest, oper) or not numero:
            continue
        odonto = _local(g) == 'guiaOdonto'
        campos = []
        for nome, rotulo in CAMPOS_GUIA:
            el = next((e for e in g.iter(f'{{{NS}}}{nome}') if not len(e) and not _dentro_de_item(e, g)), None)
            if el is not None:
                campos.append({'campo': nome, 'rotulo': rotulo, 'caminho': arvore.getpath(el), 'valor': (el.text or '').strip(),
                               'opcoes': opcoes(versao, nome, odonto)})
        bloco, geral = _bloco_total(g)
        itens = []
        for i in _itens(g):
            desp = i.getparent() if _local(i.getparent()) == 'despesa' else None
            editaveis = {}
            for nome in CAMPOS_ITEM:
                el = i.find(f'.//{{{NS}}}{nome}')
                if el is not None and not len(el):
                    editaveis[nome] = arvore.getpath(el)
            itens.append({
                'caminho': arvore.getpath(i),
                'tipo': 'despesa' if desp is not None else 'procedimento',
                'sequencial': _texto(desp if desp is not None else i, 'sequencialItem'),
                'data': _texto(i, 'dataExecucao'),
                'tabela': _texto(i, 'codigoTabela'),
                'codigo': _texto(i, 'codigoProcedimento'),
                'descricao': _texto(i, 'descricaoProcedimento'),
                'quantidade': _texto(i, 'quantidadeExecutada'),
                'reducao': _texto(i, 'reducaoAcrescimo'),
                'valorUnitario': _texto(i, 'valorUnitario'),
                'valorTotal': (_filho(i, 'valorTotal').text or '').strip(),
                'categoria': _total_da_categoria(i),
                'caminhos': editaveis,
            })
        saida.append({
            'tipo': _local(g), 'numero': prest, 'guiaOperadora': oper, 'caminho': arvore.getpath(g),
            'achadaPor': 'prestador' if numero == prest else 'operadora',
            'carteira': _texto(g, 'numeroCarteira'), 'senha': _texto(g, 'senha'),
            'campos': campos,
            'opcoesTabela': opcoes(versao, 'codigoTabela', odonto),
            'totais': {_local(f): (f.text or '').strip() for f in bloco} if bloco is not None else
                      ({'valorTotalHonorarios': (geral.text or '').strip()} if geral is not None else {}),
            'itens': itens,
        })
    return saida


def _mudar_item(item, quantidade, unitario):
    """Muda quantidade (e/ou valor unitário) do item e acerta o total do item e os da guia.
    O total novo segue a mesma conta do arquivo: total antigo × quantidade nova ÷ quantidade antiga."""
    q_el, t_el, u_el = _filho(item, 'quantidadeExecutada'), _filho(item, 'valorTotal'), _filho(item, 'valorUnitario')
    q_velha, t_velho = _dec(q_el.text), _dec(t_el.text)
    if q_velha is None or t_velho is None:
        raise ValueError('Item com quantidade ou valor ilegível.')
    q_nova = _dec(quantidade) if quantidade not in (None, '') else q_velha
    u_velho = _dec(u_el.text) if u_el is not None else None
    u_novo = _dec(unitario) if unitario not in (None, '') else u_velho
    if q_nova is None or q_nova <= 0 or (unitario not in (None, '') and (u_novo is None or u_novo < 0)):
        raise ValueError('Quantidade ou valor inválido.')
    if q_velha > 0 and u_novo == u_velho:
        t_novo = t_velho * q_nova / q_velha
    else:
        red = _dec(_texto(item, 'reducaoAcrescimo')) or Decimal(1)
        t_novo = q_nova * (u_novo or Decimal(0)) * red
    t_novo = t_novo.quantize(_CENTAVO, ROUND_HALF_UP)
    casas = len(q_el.text.strip().split('.')[1]) if '.' in (q_el.text or '') else 0
    q_el.text = f'{q_nova:.{casas}f}' if casas else (str(int(q_nova)) if q_nova == q_nova.to_integral() else str(q_nova))
    if u_el is not None and u_novo != u_velho:
        u_el.text = f'{u_novo.quantize(_CENTAVO, ROUND_HALF_UP):.2f}'
    t_el.text = f'{t_novo:.2f}'
    guia = _guia_el(item)
    if guia is not None:
        recalcular_totais(guia)


ORDEM_TOTAIS = ['valorProcedimentos', 'valorDiarias', 'valorTaxasAlugueis', 'valorMateriais', 'valorMedicamentos',
                'valorOPME', 'valorGasesMedicinais', 'valorTotalGeral']


def _guia_el(el):
    while el is not None and (el.getparent() is None or _local(el.getparent()) != 'guiasTISS'):
        el = el.getparent()
    return el


def recalcular_totais(guia):
    """Refaz os totais da guia pela soma dos itens (procedimentos e cada tipo de despesa). Devolve se mudou."""
    itens = _itens(guia)
    if not itens:
        return False
    somas = Counter()
    for i in itens:
        somas[_total_da_categoria(i) or 'valorProcedimentos'] += _dec(_filho(i, 'valorTotal').text) or Decimal(0)
    geral = sum(somas.values(), Decimal(0))
    fmt = lambda d: f'{d.quantize(_CENTAVO, ROUND_HALF_UP):.2f}'
    bloco, el_geral = _bloco_total(guia)
    antes = etree.tostring(guia)
    if bloco is not None:
        for nome in ORDEM_TOTAIS[:-1]:
            el = _filho(bloco, nome)
            if el is not None:
                el.text = fmt(somas.get(nome, Decimal(0)))
            elif somas.get(nome):
                novo = bloco.makeelement(f'{{{NS}}}{nome}')
                novo.text = fmt(somas[nome])
                seguinte = next((_filho(bloco, n) for n in ORDEM_TOTAIS[ORDEM_TOTAIS.index(nome) + 1:] if _filho(bloco, n) is not None), None)
                novo.tail = seguinte.getprevious().tail if seguinte is not None and seguinte.getprevious() is not None else bloco.text
                seguinte.addprevious(novo)
    if el_geral is not None:
        el_geral.text = fmt(geral)
    return etree.tostring(guia) != antes


def _decimal(v):
    try:
        return round(float(v), 2)
    except (TypeError, ValueError):
        return 0.0


def validar(raw, nome=''):
    r = {
        'arquivo': nome, 'tamanho': len(raw), 'bemFormado': False, 'versao': '', 'temEsquema': False,
        'estruturaOk': None, 'erros': [], 'errosTotal': 0, 'hash': None, 'resumo': {}, 'encoding': '',
        'versoes': versoes_disponiveis(), 'avisos': [],
    }
    if len(raw) > TAMANHO_MAXIMO:
        r['avisos'].append(f'Arquivo grande demais (máximo {TAMANHO_MAXIMO // 1024 // 1024} MB).')
        return r
    m = re.match(rb'\s*<\?xml[^>]*encoding=["\']([^"\']+)', raw)
    r['encoding'] = m.group(1).decode('ascii', 'replace').upper() if m else 'UTF-8 (sem declaração)'

    # Sem entidades externas, sem rede, sem DTD: o XML não pode buscar nada fora
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False, remove_comments=False)
    try:
        raiz = etree.fromstring(raw, parser)
    except etree.XMLSyntaxError as e:
        linha = e.position[0] if e.position else 0
        r['erros'].append({'linha': linha, 'campo': '', 'guia': None,
                           'mensagem': 'O arquivo não é um XML válido (tag sem fechar, caractere inválido ou acento fora do encoding).',
                           'tecnico': str(e)})
        r['errosTotal'] = 1
        return r
    r['bemFormado'] = True

    if etree.QName(raiz).namespace != NS or _local(raiz) != 'mensagemTISS':
        r['avisos'].append('O arquivo é XML, mas não é uma mensagem TISS da ANS (não começa com ans:mensagemTISS).')
        return r

    versao = _texto(raiz, 'Padrao') or _texto(raiz, 'versaoPadrao')
    r['versao'] = versao
    guias = _guias(raiz)
    odonto = any(t == 'guiaOdonto' for _, t, _ in guias)
    valores = [_decimal(e.text) for e in raiz.iter(f'{{{NS}}}valorTotalGeral')]
    origem = raiz.find(f'.//{{{NS}}}origem')
    r['resumo'] = {
        'tipoTransacao': _texto(raiz, 'tipoTransacao'),
        'sequencial': _texto(raiz, 'sequencialTransacao'),
        'dataRegistro': _texto(raiz, 'dataRegistroTransacao'),
        'numeroLote': _texto(raiz, 'numeroLote'),
        'registroANS': _texto(raiz, 'registroANS'),
        'prestador': (_texto(origem, 'CNPJ') or _texto(origem, 'cnpjContratado') or _texto(origem, 'codigoPrestadorNaOperadora')
                      or _texto(origem, 'CPF')) if origem is not None else '',
        'guias': len(guias),
        'numerosGuia': sorted({n for _, _, n in guias if n}),
        'comSenha': sum(1 for g in _guias_el(raiz) if any(not len(e) for e in g.iter(f'{{{NS}}}senha'))),
        'tiposGuia': sorted({t for _, t, _ in guias}),
        'valorTotal': round(sum(valores), 2),
    }
    campos = {}
    for c in CAMPOS_TROCA:
        cont = Counter((e.text or '').strip() for e in raiz.iter(f'{{{NS}}}{c}'))
        if cont:
            campos[c] = {'valores': [{'valor': v, 'qtd': n} for v, n in cont.most_common()],
                         'opcoes': opcoes(versao, c, odonto)}
    r['campos'] = campos
    r['divergencias'] = divergencias(raiz)
    r['regras'] = regras_do_lote(raiz, r['resumo'].get('registroANS', ''))

    # Hash
    informado = _texto(raiz, 'hash')
    calculado = calcular_hash(raw)
    h = {'informado': informado, 'calculado': calculado, 'confere': bool(informado) and informado.lower() == calculado, 'variante': ''}
    if informado and not h['confere'] and _hash_utf8(raw) == informado.lower():
        h['variante'] = 'utf8'
    r['hash'] = h

    # Estrutura
    xsd = esquema(versao) if versao else None
    if not xsd:
        r['avisos'].append(f'Não tenho o esquema da versão {versao or "(não informada)"}. '
                           f'Tenho da {r["versoes"][0]} até a {r["versoes"][-1]}. A estrutura não foi conferida.')
        return r
    r['temEsquema'] = True
    xsd.validate(etree.ElementTree(raiz))
    vistos = set()
    erros = []
    for e in xsd.error_log:
        campo, msg = traduzir(e.message)
        # O libxml repete o mesmo problema como "valor inválido para o tipo" logo depois da regra que falhou
        chave = (e.line, campo)
        if 'is not a valid value of the' in e.message and chave in vistos:
            continue
        vistos.add(chave)
        el = achar(raiz, e.path)
        g = _guia_do(el) if el is not None else _guia_da_linha(guias, e.line)
        enum = re.search(r"\[facet 'enumeration'\].*?set \{(.*)\}", e.message)
        enumeracao = None
        if enum:
            todas = {o['valor']: o['rotulo'] for o in opcoes(versao, _local(el) if el is not None else campo, True)}
            enumeracao = [{'valor': v, 'rotulo': todas.get(v, '')} for v in re.findall(r"'([^']*)'", enum[1])]
        erros.append({'linha': e.line, 'campo': campo, 'mensagem': msg, 'tecnico': e.message,
                      'guia': {'tipo': g[0], 'numero': g[1]} if g else None,
                      'caminho': e.path if el is not None else '',
                      'valor': (el.text or '').strip() if el is not None and not len(el) else None,
                      'correcao': _correcao(e.message, el, enumeracao, versao, odonto) if el is not None else None})
    r['errosTotal'] = len(erros)
    r['erros'] = erros[:MAX_ERROS]
    r['estruturaOk'] = not erros
    return r


# ---------- correções feitas na tela ----------
_NOME_CAMPO = re.compile(r'^[A-Za-z][\w-]{0,60}$')
_CONTROLE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')
MAX_ALTERACOES = 500


def _limpo(v):
    return _CONTROLE.sub('', str(v if v is not None else '')).strip()[:500]


def _recuo(el):
    """Espaço em branco antes de el (para o campo novo ficar alinhado)."""
    ant = el.getprevious()
    return (ant.tail if ant is not None else el.getparent().text) or None


def corrigir(raw, alteracoes):
    """Aplica as alterações e recalcula o hash. Devolve (bytes novos, aplicadas, avisos).

    alteracoes: [{tipo: 'valor', caminho, valor}
                 {tipo: 'inserir', caminho, onde: 'antes'|'dentro', campo, valor}
                 {tipo: 'trocar', campo, de, para, guia?}
                 {tipo: 'tirar_guia', caminho da guia}: tira o atendimento inteiro do lote
                 {tipo: 'regra', regra: chave de REGRAS_TEMPORARIAS}]
    """
    if not isinstance(alteracoes, list) or not alteracoes:
        raise ValueError('Nenhuma alteração.')
    if len(alteracoes) > MAX_ALTERACOES:
        raise ValueError('Alterações demais de uma vez.')
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False, remove_comments=False)
    try:
        raiz = etree.fromstring(raw, parser)
    except etree.XMLSyntaxError:
        raise ValueError('O XML não abre: corrija a sintaxe antes.')
    if etree.QName(raiz).namespace != NS:
        raise ValueError('Não é uma mensagem TISS.')

    # Tudo é localizado antes de mexer: inserir um campo muda as posições do caminho
    planos, avisos = [], []
    for a in alteracoes:
        if not isinstance(a, dict):
            continue
        tipo = a.get('tipo')
        if tipo == 'trocar':
            campo, de, para = str(a.get('campo') or ''), _limpo(a.get('de')), _limpo(a.get('para'))
            if not _NOME_CAMPO.match(campo) or not para:
                avisos.append('Troca sem campo ou sem valor novo.')
                continue
            alvos = [e for e in raiz.iter(f'{{{NS}}}{campo}') if not len(e) and (e.text or '').strip() == de]
            guia = _limpo(a.get('guia'))
            if guia:
                alvos = [e for e in alvos if (_guia_do(e) or ('', ''))[1] == guia]
            planos.append(('valor', alvos, para))
            continue
        if tipo in ('remover', 'senha'):
            guia = _limpo(a.get('guia'))
            guias = [g for g in _guias_el(raiz) if not guia or _texto(g, 'numeroGuiaPrestador') == guia]
            if guia and not guias:
                avisos.append(f'Não achei a guia {guia}.')
                continue
            if tipo == 'remover':
                campo = str(a.get('campo') or '')
                if campo not in CAMPOS_REMOVIVEIS:
                    avisos.append('Este campo não pode ser removido por aqui.')
                    continue
                alvos = [e for g in guias for e in g.iter(f'{{{NS}}}{campo}') if not len(e)]
                planos.append(('remover', alvos, None))
            else:
                valor = _limpo(a.get('valor'))
                if not guia or not valor:
                    avisos.append('Para colocar senha, informe a guia e a senha.')
                    continue
                for g in guias:
                    planos.append(('senha', g, valor))
            continue
        if tipo == 'regra':
            if str(a.get('regra') or '') not in REGRAS_TEMPORARIAS:
                avisos.append('Regra desconhecida.')
                continue
            planos.append(('regra', a['regra'], None))
            continue
        if tipo == 'tirar_guia':
            el = achar(raiz, a.get('caminho'))
            if el is None or _guia_el(el) is not el:
                avisos.append('Não achei essa guia no lote.')
                continue
            if any(p[0] == 'tirar_guia' and p[1] is el for p in planos):
                continue
            restantes = [g for g in el.getparent() if isinstance(g.tag, str)
                         and not any(p[0] == 'tirar_guia' and p[1] is g for p in planos) and g is not el]
            if not restantes:
                avisos.append('O lote precisa ter pelo menos uma guia: esta é a última e não foi tirada.')
                continue
            planos.append(('tirar_guia', el, None))
            continue
        el = achar(raiz, a.get('caminho'))
        if el is not None and tipo == 'totais':
            if _guia_el(el) is not el:
                avisos.append('Isto não é uma guia.')
                continue
            planos.append(('totais', el, None))
            continue
        if el is not None and tipo == 'item':
            if _filho(el, 'quantidadeExecutada') is None or _filho(el, 'valorTotal') is None:
                avisos.append('Isto não é um procedimento ou despesa.')
                continue
            planos.append(('item', el, (_limpo(a.get('quantidade')), _limpo(a.get('valorUnitario')))))
            continue
        if el is None:
            avisos.append(f"Não achei o campo {a.get('caminho', '')}.")
            continue
        if tipo == 'valor':
            if len(el):
                avisos.append(f'{_local(el)} é um bloco, não um campo de valor.')
                continue
            planos.append(('valor', [el], _limpo(a.get('valor'))))
        elif tipo == 'inserir':
            campo = str(a.get('campo') or '')
            if not _NOME_CAMPO.match(campo):
                avisos.append('Nome de campo inválido.')
                continue
            planos.append(('inserir', el, (a.get('onde') == 'antes', campo, _limpo(a.get('valor')))))

    # A guia sai por último: assim os caminhos das outras alterações continuam valendo
    planos.sort(key=lambda p: {'regra': 1, 'tirar_guia': 2}.get(p[0], 0))
    aplicadas = 0
    for tipo, alvo, dado in planos:
        if tipo == 'regra':
            n, av = aplicar_regra(raiz, alvo)
            aplicadas += n
            avisos.extend(av)
        elif tipo == 'tirar_guia':
            pai = alvo.getparent()
            anterior = alvo.getprevious()
            if anterior is not None and alvo.getnext() is None:
                anterior.tail = alvo.tail  # mantém o recuo antes de </guiasTISS>
            pai.remove(alvo)
            aplicadas += 1
        elif tipo == 'remover':
            for el in alvo:
                el.getparent().remove(el)
                aplicadas += 1
        elif tipo == 'senha':
            r = _colocar_senha(alvo, dado)
            if r is None:
                avisos.append(f"A guia {_texto(alvo, 'numeroGuiaPrestador')} não tem dados de autorização: não há onde colocar a senha.")
            else:
                aplicadas += r
        elif tipo == 'totais':
            aplicadas += recalcular_totais(alvo)
        elif tipo == 'item':
            antes = etree.tostring(alvo)
            _mudar_item(alvo, *dado)
            aplicadas += etree.tostring(alvo) != antes
        elif tipo == 'valor':
            for el in alvo:
                if el.text != dado:
                    el.text = dado
                    aplicadas += 1
        else:
            antes, campo, valor = dado
            novo = alvo.makeelement(f'{{{NS}}}{campo}')
            novo.text = valor
            if antes:
                novo.tail = _recuo(alvo)
                alvo.addprevious(novo)
            else:
                filhos = [f for f in alvo]
                if filhos:
                    ultimo = filhos[-1]
                    novo.tail = ultimo.tail
                    ultimo.tail = (filhos[-2].tail if len(filhos) > 1 else alvo.text) or ultimo.tail
                alvo.append(novo)
            aplicadas += 1

    return _fechar(raiz, raw), aplicadas, avisos


def _fechar(raiz, original):
    """Bytes do arquivo com o hash recalculado (maiúsculo ou minúsculo, como veio)."""
    novo = _serializar(raiz, original)
    h = raiz.find(f'.//{{{NS}}}hash')
    if h is not None:
        informado = (h.text or '').strip()
        calc = calcular_hash(novo)
        h.text = calc.upper() if informado and informado.isupper() else calc
        novo = _serializar(raiz, original)
    return novo


CAMPOS_REMOVIVEIS = {'senha', 'dataValidadeSenha'}


def _colocar_senha(guia, valor):
    """Põe (ou troca) a senha da guia no lugar certo do esquema. Devolve 1/0 (mudou ou não) ou None se não há onde pôr."""
    existente = next((e for e in guia.iter(f'{{{NS}}}senha') if not len(e)), None)
    if existente is not None:
        if (existente.text or '').strip() == valor:
            return 0
        existente.text = valor
        return 1
    aut = _filho(guia, 'dadosAutorizacao')
    if aut is not None:
        depois = _filho(aut, 'dataAutorizacao')
        if depois is None:
            depois = _filho(aut, 'numeroGuiaOperadora')
        pai = aut
    else:
        depois = _filho(guia, 'guiaSolicInternacao')  # honorários: senha vem logo depois
        pai = guia
    if depois is None:
        return None
    novo = pai.makeelement(f'{{{NS}}}senha')
    novo.text = valor
    novo.tail = depois.tail
    depois.addnext(novo)
    return 1


def _serializar(raiz, original):
    """Grava no mesmo encoding e com o mesmo começo (declaração <?xml?>) do arquivo original."""
    m = re.match(rb'\s*<\?xml[^>]*encoding=["\']([^"\']+)', original)
    encoding = m.group(1).decode('ascii') if m else 'UTF-8'
    inicio = re.match(rb'(?:\s*(?:<\?[\s\S]*?\?>|<!--[\s\S]*?-->))*\s*', original).group(0)
    fim = original[len(original.rstrip()):]
    corpo = etree.tostring(raiz, encoding=encoding, xml_declaration=False)
    return inicio + corpo + fim


# ---------- Regras temporárias por convênio ----------
# Cada regra volta um reajuste nos procedimentos das guias atendidas até uma data.
# Para desligar uma regra, basta tirá-la daqui.
REGRAS_TEMPORARIAS = {
    'cassi_3': {
        'nome': 'CASSI: voltar o reajuste de 3%',
        'descricao': 'Procedimentos das guias atendidas até 10/11/2026: valor ÷ 1,03. Materiais, medicamentos, taxas e OPME ficam como estão.',
        'registroANS': '346659',
        'fator': Decimal('1.03'),
        'ate': '2026-11-10',
    },
}

_DATAS_ATENDIMENTO = ('dataAutorizacao', 'dataSolicitacao', 'dataInicioFaturamento', 'dataEmissaoGuia')


def data_atendimento(guia):
    """Data do atendimento da guia: a primeira data de execução; sem ela, autorização, solicitação..."""
    datas = sorted((e.text or '').strip()[:10] for e in guia.iter(f'{{{NS}}}dataExecucao') if (e.text or '').strip())
    if datas:
        return datas[0]
    for nome in _DATAS_ATENDIMENTO:
        el = next(guia.iter(f'{{{NS}}}{nome}'), None)
        if el is not None and (el.text or '').strip():
            return el.text.strip()[:10]
    return ''


def _voltar_reajuste(item, fator):
    """Divide o valor do procedimento pelo fator. Devolve se mudou."""
    t_el, u_el = _filho(item, 'valorTotal'), _filho(item, 'valorUnitario')
    t_velho = _dec(t_el.text)
    if t_velho is None:
        return False
    u_velho = _dec(u_el.text) if u_el is not None else None
    q = _dec(_texto(item, 'quantidadeExecutada'))
    red = _dec(_texto(item, 'reducaoAcrescimo')) or Decimal(1)
    if u_velho is not None:
        u_novo = (u_velho / fator).quantize(_CENTAVO, ROUND_HALF_UP)
        u_el.text = f'{u_novo:.2f}'
        # se o total do arquivo é quantidade × unitário × redução, segue a mesma conta; senão, divide o total
        if q is not None and (q * u_velho * red).quantize(_CENTAVO, ROUND_HALF_UP) == t_velho:
            t_novo = q * u_novo * red
        else:
            t_novo = t_velho / fator
    else:
        t_novo = t_velho / fator
    t_el.text = f'{t_novo.quantize(_CENTAVO, ROUND_HALF_UP):.2f}'
    return t_el.text != f'{t_velho:.2f}' or (u_velho is not None and u_el.text != f'{u_velho:.2f}')


def aplicar_regra(raiz, chave):
    """Aplica uma regra temporária no lote. Devolve (itens mudados, avisos)."""
    regra = REGRAS_TEMPORARIAS.get(chave)
    if not regra:
        return 0, ['Regra desconhecida.']
    mudados, guias_mudadas, depois, sem_data = 0, 0, 0, []
    for g in _guias_el(raiz):
        data = data_atendimento(g)
        if not data:
            sem_data.append(_texto(g, 'numeroGuiaPrestador') or 's/ número')
            continue
        if data > regra['ate']:
            depois += 1
            continue
        n = sum(_voltar_reajuste(i, regra['fator']) for i in _itens(g) if _total_da_categoria(i) == 'valorProcedimentos')
        if n:
            recalcular_totais(g)
            mudados += n
            guias_mudadas += 1
    avisos = []
    if depois:
        avisos.append(f'{depois} guia{"s" if depois > 1 else ""} atendida{"s" if depois > 1 else ""} depois de {regra["ate"][8:10]}/{regra["ate"][5:7]}/{regra["ate"][:4]} ficou como estava.')
    if sem_data:
        avisos.append(f'Sem data de atendimento (não mexi): guia {", ".join(sem_data[:20])}.')
    return mudados, avisos


def regras_do_lote(raiz, registro_ans):
    """Regras temporárias que podem valer para o lote, com quantas guias entram no período."""
    saida = []
    guias = _guias_el(raiz)
    for chave, regra in REGRAS_TEMPORARIAS.items():
        datas = [data_atendimento(g) for g in guias]
        saida.append({
            'chave': chave, 'nome': regra['nome'], 'descricao': regra['descricao'],
            'doConvenio': registro_ans == regra['registroANS'],
            'noPeriodo': sum(1 for d in datas if d and d <= regra['ate']),
            'depois': sum(1 for d in datas if d and d > regra['ate']),
            'semData': sum(1 for d in datas if not d),
        })
    return saida
