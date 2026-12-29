"""Conversor de versão do TISS (3.02.00 em diante), guiado pelo esquema oficial da versão de destino.

Percorre o lote junto com o esquema de destino: tira o que não existe lá, põe o que passou a ser
obrigatório e troca os códigos que mudaram. Guia, item e valor nunca saem: no fim tudo é conferido.
O que o arquivo não diz (ex.: regime de atendimento) vira pergunta para o faturista, nunca um chute.
O arquivo é lido na memória e não é gravado nem registrado em log.
"""
import re
from collections import Counter
from functools import lru_cache

from lxml import etree

from .validador_tiss import (_XS, NS, PASTA_XSD, _fechar, _filho, _guia_do, _guias_el, _limpo, _local, _pasta,
                             _texto, opcoes, versoes_disponiveis)

_Q = f'{{{NS}}}'
# Regime (tabela 76) e saúde ocupacional (tabela 77) que antes vinham dentro do tipo de atendimento (tabela 50)
REGIME_DO_TIPO = {'06': '02', '07': '03', '11': '04', '22': '05'}
OCUPACIONAL_DO_TIPO = {'14': '01', '15': '02', '16': '03', '17': '04', '18': '05', '19': '06'}
NOMES = {
    'nomeBeneficiario': 'Nome do beneficiário', 'nomeContratado': 'Nome do prestador', 'numeroCNS': 'Cartão SUS (CNS)',
    'nomeContratadoExecutante': 'Nome do prestador executante', 'nomeContratadoSolicitante': 'Nome do prestador solicitante',
    'templateBiometrico': 'Biometria', 'sequencialItem': 'Número sequencial do item', 'itemVinculado': 'Item vinculado',
    'regimeAtendimento': 'Regime de atendimento', 'saudeOcupacional': 'Saúde ocupacional', 'coberturaEspecial': 'Cobertura especial',
    'indCobEspecial': 'Cobertura especial', 'tipoIdent': 'Tipo de identificação do beneficiário', 'codValidacao': 'Código de validação',
    'ausenciaCodValidacao': 'Motivo sem código de validação', 'centroConsumo': 'Centro de consumo',
    'caraterAtendimento': 'Caráter do atendimento', 'tipoAtendimento': 'Tipo de atendimento', 'nomeProfExec': 'Nome do profissional executante',
    'conselho': 'Conselho profissional', 'conselhoProfissional': 'Conselho profissional', 'nomeTitular': 'Nome do titular',
    'numeroTelefone': 'Telefone', 'assinaturaDigital': 'Assinatura digital', 'assinaturaDigitalGuia': 'Assinatura digital da guia',
}
# Códigos que podem aparecer no relato (o resto pode ser dado pessoal: mostra só a quantidade)
_COM_VALOR = {'regimeAtendimento', 'saudeOcupacional', 'coberturaEspecial', 'indCobEspecial', 'centroConsumo', 'tipoIdent', 'ausenciaCodValidacao'}


@lru_cache(maxsize=6)
def _modelo(versao):
    """(tipos complexos, elemento mensagemTISS) do esquema da versão."""
    tipos, raiz = {}, None
    for arq in sorted((PASTA_XSD / _pasta(versao)).glob('tiss*.xsd')):
        doc = etree.parse(str(arq), etree.XMLParser(resolve_entities=False, no_network=True, remove_comments=True)).getroot()
        for el in doc:
            if el.tag == f'{_XS}complexType':
                tipos[el.get('name')] = el
            elif el.tag == f'{_XS}element' and el.get('name') == 'mensagemTISS':
                raiz = el
    return tipos, raiz


def _campos(no, tipos):
    """[(nome, declaração)] dos filhos permitidos, na ordem do esquema."""
    saida = []
    for p in no:
        if p.tag == f'{_XS}element':
            nome = p.get('name')
            if nome and nome not in (n for n, _ in saida):
                saida.append((nome, p))
        elif p.tag == f'{_XS}extension':
            base = tipos.get(p.get('base').split(':')[-1])
            if base is not None:
                saida += _campos(base, tipos)
            saida += _campos(p, tipos)
        elif p.tag in (f'{_XS}sequence', f'{_XS}choice', f'{_XS}all', f'{_XS}complexContent'):
            saida += _campos(p, tipos)
    return saida


def _tipo_de(decl, tipos):
    """Tipo complexo da declaração, ou None se for um campo de valor (ou de outro esquema, como a assinatura)."""
    dentro = decl.find(f'{_XS}complexType')
    return dentro if dentro is not None else tipos.get((decl.get('type') or '').split(':')[-1])


def _tirar(el):
    pai, antes = el.getparent(), el.getprevious()
    if el.getnext() is None and antes is not None:
        antes.tail = el.tail  # mantém o recuo do fechamento
    pai.remove(el)


class _Conversao:
    def __init__(self, raiz, para, escolhas):
        self.raiz, self.para, self.escolhas = raiz, para, escolhas
        self.tipos, self.decl_raiz = _modelo(para)
        self.sai, self.entra, self.muda, self.valores = Counter(), Counter(), Counter(), {}
        self.perguntas = {}
        self._memo = {}

    def campos(self, tipo):
        """_campos com memória: o lote repete os mesmos blocos milhares de vezes."""
        if tipo not in self._memo:
            lista = _campos(tipo, self.tipos)
            self._memo[tipo] = ([n for n, _ in lista], dict(lista))
        return self._memo[tipo]

    def perguntar(self, chave, pergunta, opcoes_=None):
        """Resposta do faturista, ou '' se ainda não respondeu (o relato leva a pergunta)."""
        p = self.perguntas.setdefault(chave, {'chave': chave, 'pergunta': pergunta, 'opcoes': opcoes_ or [], 'qtd': 0, 'resposta': ''})
        p['qtd'] += 1
        r = _limpo(self.escolhas.get(chave))[:70]
        if r and opcoes_ and r not in {o['valor'] for o in opcoes_}:
            r = ''
        p['resposta'] = r
        return r

    def por(self, pai, campo, valor, ordem):
        """Põe o campo no lugar em que o esquema de destino espera."""
        pos = ordem.index(campo)
        seguinte = next((f for f in pai if isinstance(f.tag, str) and _local(f) in ordem and ordem.index(_local(f)) > pos), None)
        novo = pai.makeelement(_Q + campo)
        novo.text = valor
        if seguinte is not None:
            antes = seguinte.getprevious()
            novo.tail = antes.tail if antes is not None else pai.text
            seguinte.addprevious(novo)
        else:
            if len(pai):
                novo.tail, pai[-1].tail = pai[-1].tail, pai.text
            pai.append(novo)
        self.entra[campo] += 1

    def trocar(self, el, valor):
        campo, antes = _local(el), (el.text or '').strip()
        if antes != valor:
            self.muda[(campo, antes, valor)] += 1
            el.text = valor

    # ---------- o que muda de significado ----------
    def atendimento(self, el, ordem):
        """Tipo e regime de atendimento (SP/SADT e consulta)."""
        tipo = _filho(el, 'tipoAtendimento')
        antigo = (tipo.text or '').strip() if tipo is not None else ''
        if 'regimeAtendimento' in ordem and _filho(el, 'regimeAtendimento') is None:
            guia = _guia_do(el)
            consulta = bool(guia) and guia[0] == 'guiaConsulta'
            regime = REGIME_DO_TIPO.get(antigo) or self.perguntar(
                'regime:consulta' if consulta else 'regime:sadt',
                f"Regime de atendimento das guias de {'consulta' if consulta else 'SP/SADT'}", opcoes(self.para, 'regimeAtendimento'))
            if regime:
                self.por(el, 'regimeAtendimento', regime, ordem)
        if antigo in OCUPACIONAL_DO_TIPO and 'saudeOcupacional' in ordem and _filho(el, 'saudeOcupacional') is None:
            self.por(el, 'saudeOcupacional', OCUPACIONAL_DO_TIPO[antigo], ordem)
        if not antigo:
            return
        validos = opcoes(self.para, 'tipoAtendimento')
        codigos = {o['valor'] for o in validos}
        if antigo in codigos:
            return
        novo = {'05': '23', '23': '05'}.get(antigo)  # Exame mudou de código na 4.01.00
        if novo not in codigos:
            rotulo = next((o['rotulo'] for o in opcoes('3.05.00', 'tipoAtendimento') if o['valor'] == antigo), '')
            novo = self.perguntar(f'tipo:{antigo}', f"Tipo de atendimento {antigo}{f' ({rotulo})' if rotulo else ''} não existe na {self.para}. Trocar por", validos)
        if novo:
            self.trocar(tipo, novo)

    def nome_do_prestador(self, el, campo, ordem):
        cod = next(((f.text or '').strip() for f in el if isinstance(f.tag, str) and not len(f)), '')
        nome = self.perguntar(f'prestador:{cod}', f'Nome do prestador {cod}'.strip())
        if nome:
            self.por(el, campo, nome, ordem)

    # ---------- percurso ----------
    def andar(self, el, tipo):
        ordem, decl = self.campos(tipo)
        nome = _local(el)

        # O nome do solicitante mudou de lugar na 4.00.00 (saiu de dentro do contratado)
        if nome == 'dadosSolicitante':
            contratado, fora = _filho(el, 'contratadoSolicitante'), _filho(el, 'nomeContratadoSolicitante')
            dentro = _filho(contratado, 'nomeContratado') if contratado is not None else None
            if 'nomeContratadoSolicitante' in decl and fora is None and dentro is not None:
                self.por(el, 'nomeContratadoSolicitante', dentro.text, ordem)
                _tirar(dentro)
                self.entra['nomeContratadoSolicitante'] -= 1
                self.muda[('nomeContratadoSolicitante', '', '')] += 1
            elif 'nomeContratadoSolicitante' not in decl and fora is not None and contratado is not None and dentro is None:
                dono = self.campos(_tipo_de(decl['contratadoSolicitante'], self.tipos))[0]
                self.por(contratado, 'nomeContratado', fora.text, dono)
                _tirar(fora)
                self.entra['nomeContratado'] -= 1
                self.muda[('nomeContratadoSolicitante', '', '')] += 1

        if nome == 'dadosAtendimento':
            self.atendimento(el, ordem)
        if nome == 'dadosInternacao' and 'caraterAtendimento' in decl and _filho(el, 'caraterAtendimento') is None:
            v = self.perguntar('carater', 'Caráter do atendimento da internação', opcoes(self.para, 'caraterAtendimento'))
            if v:
                self.por(el, 'caraterAtendimento', v, ordem)
        for campo in ('nomeContratado', 'nomeContratadoExecutante'):
            if campo in decl and decl[campo].get('minOccurs') != '0' and _filho(el, campo) is None:
                self.nome_do_prestador(el, campo, ordem)

        for f in list(el):
            if not isinstance(f.tag, str):
                continue
            n = _local(f)
            if etree.QName(f).namespace != NS or n not in decl:
                self.sai[n] += 1
                if n in _COM_VALOR:
                    self.valores.setdefault(n, Counter())[(f.text or '').strip()] += 1
                _tirar(f)
                continue
            if n in ('assinaturaDigital', 'assinaturaDigitalGuia'):
                self.sai[n] += 1  # assinava o arquivo antigo: não vale mais
                _tirar(f)
                continue
            dentro = _tipo_de(decl[n], self.tipos)
            if dentro is not None:
                self.andar(f, dentro)
            elif n in ('conselho', 'conselhoProfissional'):
                v = (f.text or '').strip()  # até a 3.02: '1'; depois: '01'
                codigos = {o['valor'] for o in opcoes(self.para, n)}
                if v not in codigos:
                    for t in (v.zfill(2), v.lstrip('0')):
                        if t in codigos:
                            self.trocar(f, t)
                            break

    def numerar_itens(self):
        """sequencialItem (obrigatório desde a 3.04.00): segue a ordem dos itens dentro da guia."""
        for guia in _guias_el(self.raiz):
            tipo = self._tipo_no_caminho(guia)
            if tipo is None:
                continue
            faltam, maior = [], 0
            for el, ordem in self._blocos(guia, tipo):
                if 'sequencialItem' not in ordem:
                    continue
                seq = _filho(el, 'sequencialItem')
                if seq is None:
                    faltam.append((el, ordem))
                elif (seq.text or '').strip().isdigit():
                    maior = max(maior, int(seq.text))
            for el, ordem in faltam:
                maior += 1
                self.por(el, 'sequencialItem', str(maior), ordem)

    def _blocos(self, el, tipo):
        ordem, decl = self.campos(tipo)
        yield el, ordem
        for f in el:
            if isinstance(f.tag, str) and _local(f) in decl:
                dentro = _tipo_de(decl[_local(f)], self.tipos)
                if dentro is not None:
                    yield from self._blocos(f, dentro)

    def _tipo_no_caminho(self, el):
        tipo = _tipo_de(self.decl_raiz, self.tipos)
        for passo in [a for a in reversed(list(el.iterancestors()))][1:] + [el]:
            decl = self.campos(tipo)[1].get(_local(passo))
            tipo = _tipo_de(decl, self.tipos) if decl is not None else None
            if tipo is None:
                return None
        return tipo


def _medida(raiz):
    """O que não pode mudar numa conversão: guias, códigos, quantidades e valores."""
    campos = ('numeroGuiaPrestador', 'numeroGuiaOperadora', 'numeroCarteira', 'senha', 'codigoProcedimento', 'quantidadeExecutada',
              'valorUnitario', 'valorTotal', 'valorProcedimento', 'valorTotalGeral', 'valorProc', 'dataExecucao')
    return len(_guias_el(raiz)), {c: [(e.text or '').strip() for e in raiz.iter(_Q + c) if not len(e)] for c in campos}


def converter(raw, para, escolhas=None):
    """Passa o lote para a versão `para`. Devolve (bytes novos, relato)."""
    escolhas = escolhas if isinstance(escolhas, dict) else {}
    if para not in versoes_disponiveis():
        raise ValueError('Não tenho o esquema dessa versão.')
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False, remove_comments=False)
    try:
        raiz = etree.fromstring(raw, parser)
    except etree.XMLSyntaxError:
        raise ValueError('O XML não abre: corrija a sintaxe antes.')
    if etree.QName(raiz).namespace != NS or _local(raiz) != 'mensagemTISS':
        raise ValueError('Não é uma mensagem TISS.')
    if not _guias_el(raiz):
        raise ValueError('Só converto lote de guias (ENVIO_LOTE_GUIAS).')
    de = _texto(raiz, 'Padrao') or _texto(raiz, 'versaoPadrao')
    if not re.fullmatch(r'\d{1,2}\.\d{2}\.\d{2}', de) or int(de.split('.')[0]) < 3:
        raise ValueError(f'Não converto a partir da versão {de or "(não informada)"}: só da 3.00.00 em diante.')
    if de == para:
        raise ValueError(f'O arquivo já está na versão {para}.')

    antes = _medida(raiz)
    c = _Conversao(raiz, para, escolhas)
    cabecalho = _filho(raiz, 'cabecalho')
    campo = next((_filho(cabecalho, n) for n in ('Padrao', 'versaoPadrao') if _filho(cabecalho, n) is not None), None) if cabecalho is not None else None
    if campo is None:
        raise ValueError('O cabeçalho não informa a versão.')
    campo.tag = _Q + ('versaoPadrao' if para in ('3.02.00', '3.02.01') else 'Padrao')
    campo.text = para
    for k, v in raiz.attrib.items():  # schemaLocation apontando para o esquema antigo
        raiz.set(k, re.sub(r'(tissV)\d+_\d+_\d+', rf"\g<1>{para.replace('.', '_')}", v))
    c.andar(raiz, _tipo_de(c.decl_raiz, c.tipos))
    c.numerar_itens()
    if _medida(raiz) != antes:
        raise ValueError('A conversão mexeria em guia, item ou valor. Parei e não mudei nada.')

    nome = lambda n: NOMES.get(n, n)
    relato = {
        'de': de, 'para': para,
        'sai': [{'campo': n, 'nome': nome(n), 'qtd': q,
                 'valores': ', '.join(f"{v} ×{x}" for v, x in c.valores[n].most_common()) if n in c.valores else ''} for n, q in c.sai.most_common()],
        'entra': [{'campo': n, 'nome': nome(n), 'qtd': q} for n, q in c.entra.most_common() if q > 0],
        'muda': [{'campo': n, 'nome': nome(n), 'de': a, 'para': b, 'qtd': q} for (n, a, b), q in c.muda.most_common()],
        'perguntas': list(c.perguntas.values()),
    }
    relato['pendentes'] = sum(1 for p in relato['perguntas'] if not p['resposta'])
    return _fechar(raiz, raw), relato
