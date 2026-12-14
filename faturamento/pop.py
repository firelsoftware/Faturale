"""POP (procedimento operacional padrão) da remessa: lê o .odt, separa por convênio e classifica.

Senhas e logins NÃO entram no Faturale: são tirados do texto (ficam no Tasy / grupo de senhas).
"""
import re
import unicodedata
import zipfile
from io import BytesIO

from lxml import etree

MAX_ARQUIVO = 15 * 1024 * 1024
MAX_CONTEUDO = 40 * 1024 * 1024  # content.xml descompactado

# Etiquetas que o POP pode dar a um convênio (chave, rótulo)
ETIQUETAS = [
    ('portal', 'Portal'), ('sei', 'Portal SEI'), ('motoboy', 'Motoboy'), ('correios', 'Correios'), ('email', 'E-mail'),
    ('escaneado', 'Escaneado'), ('guia_fisica', 'Guia física'),
    ('nf_protocolo', 'NF por protocolo/lote'), ('nf_total', 'NF valor total'), ('nf_pos', 'NF pós (CSI)'), ('sem_nf', 'Sem NF'),
    ('faturista', 'Faturista finaliza'), ('so_arquiva', 'Remessa só arquiva'), ('periodico', 'Periódico'), ('suspenso', 'Contrato suspenso'),
]
CHAVES = {k for k, _ in ETIQUETAS}

_T = 'urn:oasis:names:tc:opendocument:xmlns:text:1.0'
_TAB = 'urn:oasis:names:tc:opendocument:xmlns:table:1.0'
_OFFICE = 'urn:oasis:names:tc:opendocument:xmlns:office:1.0'


def ler_odt(dados):
    """Linhas de texto do .odt, na ordem (parágrafos e linhas de tabela)."""
    if len(dados) > MAX_ARQUIVO:
        raise ValueError('Arquivo grande demais (máx. 15 MB).')
    try:
        z = zipfile.ZipFile(BytesIO(dados))
        info = z.getinfo('content.xml')
    except (zipfile.BadZipFile, KeyError):
        raise ValueError('Não é um arquivo .odt (documento do LibreOffice/Writer).')
    if info.file_size > MAX_CONTEUDO:
        raise ValueError('Documento grande demais.')
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    raiz = etree.fromstring(z.read(info), parser)
    corpo = raiz.find(f'.//{{{_OFFICE}}}text')
    linhas = []

    def texto(el):
        return ' '.join(''.join(el.itertext()).split())

    def andar(el):
        nome = etree.QName(el).localname
        if nome in ('p', 'h'):
            t = texto(el)
            if t:
                linhas.append(t)
        elif nome == 'table-row':
            celulas = [' '.join(texto(p) for p in c.iter(f'{{{_T}}}p')).strip() for c in el.findall(f'{{{_TAB}}}table-cell')]
            t = ' | '.join(c for c in celulas if c)
            if t:
                linhas.append(t)
        else:
            for f in el:
                if isinstance(f.tag, str):
                    andar(f)

    if corpo is not None:
        andar(corpo)
    return linhas


# ---------- Senhas fora ----------
_ROTULO = re.compile(r'\b(senhas?|login|logins|usu[aá]rio|user)\b\s*[:：]?\s*', re.I)
_EMAIL = re.compile(r'^[\w.+-]+@[\w-]+(\.[\w-]+)+$')
OCULTO = '[acesso fora do Faturale]'


def _parece_senha(tok):
    """Palavra com letra e número/símbolo que não é e-mail nem link (ex.: Opty@2024, Hob2903@)."""
    t = tok.strip('.,;()')
    if len(t) < 5 or t.lower().startswith(('http', 'www.')) or _EMAIL.match(t):
        return False
    tem_letra = re.search(r'[A-Za-z]', t)
    tem_num = re.search(r'\d', t)
    tem_simb = re.search(r'[@#!$%&*]', t)
    return bool(tem_letra and tem_simb and (tem_num or t.count('@') > 1 or t.endswith('@')))


def limpar(linha):
    """Tira senhas e logins da linha. Devolve '' se a linha só tinha isso."""
    original = linha
    # "Senha: X", "Login: X", "USUÁRIO: X", "SENHAS ... SÃO AS MESMAS: X"
    m = re.search(r'senhas?\b[^:：]{0,60}[:：]', linha, re.I)
    if m:
        linha = linha[:m.start()] + OCULTO
    linha = re.sub(r'\b(login|logins|usu[aá]rio)\s*[:：]\s*\S+', OCULTO, linha, flags=re.I)
    # link com login/senha grudados no fim: ".../Account/Loginfulano@empresa.com.brSenha123@"
    linha = re.sub(r'(https?://[^\s@]*?/)(?:log ?in)?[\w.+-]*@\S*', rf'\1 {OCULTO}', linha, flags=re.I)
    linha = ' '.join(OCULTO if _parece_senha(t) else t for t in linha.split())
    linha = re.sub(rf'(?:{re.escape(OCULTO)}\s*)+', OCULTO + ' ', linha).strip()
    if linha == OCULTO or (linha.startswith(OCULTO) and len(linha) <= len(OCULTO) + 2):
        return '' if original.strip() else ''
    return linha


def limpar_texto(texto):
    saida, anterior_oculto = [], False
    for l in (texto or '').split('\n'):
        c = limpar(l) if l.strip() else ''
        if not c:
            if l.strip():
                if not anterior_oculto:
                    saida.append(OCULTO)
                anterior_oculto = True
            else:
                saida.append('')
            continue
        anterior_oculto = c.startswith(OCULTO) and c.endswith(OCULTO)
        saida.append(c)
    return re.sub(r'\n{3,}', '\n\n', '\n'.join(saida)).strip()


# ---------- Seções por convênio ----------
_TIPOS = r'(?i:Motoboy|Correios?|Portal(?: SEI)?|E-?mail|Faturista|Site|Digital)'
_SEP = r'\s*[–—-]\s*'
_NAO = re.compile(r'^(nota|nf\b|sem nota|\d|novo envio|remessa|faturista|envio|obs|ambulat|cirurg|portal|o faturista|antigo|link|site)', re.I)
_INICIO = re.compile(rf'^\s*([A-ZÀ-Ý][\wÀ-ÿ ./&ºª()–-]{{1,55}}?){_SEP}({_TIPOS})(?![a-zà-ÿ])')
_MEIO = re.compile(rf'(?:(?<=[a-zà-ÿ.)0-9])|(?<=[a-zà-ÿ.)0-9] ))([A-ZÀ-Ý][A-ZÀ-Ý0-9 /&-]{{2,40}}?){_SEP}({_TIPOS})(?![a-zà-ÿ])')


def _titulo(linha):
    m = _INICIO.match(linha)
    if not m:
        return None
    nome = m.group(1).strip()
    # título é nome curto, não frase ("Escanear todas as faturas. CAPESESP – Portal" não é título)
    frase = '. ' in nome and re.search(r'[a-zà-ÿ]', nome.split('. ')[0])  # 'anexar no site. CAPESESP' é frase; 'ALLIANZ W. CARE' não
    if _NAO.match(nome) or frase or (len(nome.split()) > 6 and nome != nome.upper()):
        return None
    return m


def _quebrar(linha):
    """Separa títulos de convênio grudados no meio da linha (ex.: '... protocolo. CAPESESP – Portal')."""
    m0 = _titulo(linha)
    depois = m0.end() if m0 else 0
    nome0 = m0.group(1).strip().upper() if m0 else ''
    cortes = []
    for m in _MEIO.finditer(linha, depois):
        nome = m.group(1).strip()
        if nome.upper() == nome and not _NAO.match(nome) and nome != nome0 and m.start() > 0:
            cortes.append(m.start())
    partes, ini = [], 0
    for c in cortes:
        partes.append(linha[ini:c].strip())
        ini = c
    partes.append(linha[ini:].strip())
    return [p for p in partes if p]


def normalizar(nome):
    s = unicodedata.normalize('NFKD', nome or '').encode('ascii', 'ignore').decode().upper()
    return ' '.join(re.sub(r'[^A-Z0-9]+', ' ', s).split())


def classificar(titulo, tipo, texto):
    """Etiquetas pelo título (forma de envio) e pelo texto da seção."""
    cab = normalizar(f'{titulo} {tipo}')
    tudo = normalizar(f'{titulo} {tipo}\n{texto}')
    linha_tit = normalizar(texto.split('\n', 1)[0]) if texto else ''
    tags = set()
    envio = f'{normalizar(tipo)} {linha_tit}'
    if re.search(r'\bSEI\b', envio):
        tags.add('sei')
    if re.search(r'\b(PORTAL|SITE|DIGITAL)\b', envio):
        tags.add('portal')
    if 'MOTOBOY' in envio:
        tags.add('motoboy')
    if re.search(r'\bCORREIOS?\b', envio):
        tags.add('correios')
    if re.search(r'\bE ?MAIL\b', envio):
        tags.add('email')
    if re.search(r'\b(ESCANE|ESCANA|SCANE|DIGITALIZ)', tudo):
        tags.add('escaneado')
    if re.search(r'\b(NAO (TEM|POSSUI|EMITE|PRECISA DE) (NOTA|NF)|SEM (NOTA|NF)\b)', tudo):
        tags.add('sem_nf')
    if re.search(r'\b(NOTA|NF)\b[^.\n]{0,30}\b(POS|POSTERIOR)\b|\bNOTA POS\b|EMITIDA PELO CSI|NF CSI|NOTA POSTERIOR', tudo):
        tags.add('nf_pos')
    if re.search(r'\b(NOTA|NF)\b[^.\n]{0,25}\b(POR PROTOCOLOS?|POR LOTE|PARA CADA LOTE|CADA LOTE)\b', tudo):
        tags.add('nf_protocolo')
    if re.search(r'\b(NOTA|NF)\b[^.\n]{0,25}\bVALOR TOTAL\b', tudo):
        tags.add('nf_total')
    if 'FATURISTA' in cab or re.search(r'FINALIZADO PELO FATURISTA|FATURISTA (QUE )?FINALIZA', tudo):
        tags.add('faturista')
    if re.search(r'REMESSA (SO|SOMENTE|APENAS) ARQUIVA|REMESSA APENAS ARQUIVA|REMESSA SO ESCANE', tudo):
        tags.add('so_arquiva')
    if re.search(r'\bPERIODICOS?\b', cab):
        tags.add('periodico')
    if 'CONTRATO SUSPENSO' in tudo:
        tags.add('suspenso')
    return sorted(tags)


def _mesmo_nome(nome, titulo):
    """'CARE PLUS' x 'CAREPLUS', 'EMBRATEL TELOS' x 'EMBRATEL/PAME/TELOS', 'NOTRE DAME' x 'INTERMEDICA/NOTRE DAME'."""
    junto = lambda x: x.replace(' ', '')
    partes = {normalizar(p) for p in re.split(r'[/]', titulo) if normalizar(p)} | {normalizar(titulo)}
    n = normalizar(nome)
    return any(junto(n) == junto(p) for p in partes) or n.split()[0] in {w for p in partes for w in p.split()} and len(n.split()[0]) >= 6


def separar(linhas):
    """(texto geral, [seções]) — cada seção: {titulo, tipo, texto, etiquetas}."""
    geral, secoes, atual = [], [], None
    guia_fisica = []
    for linha in linhas:
        m = re.search(r'exigem o envio da guia f[ií]sica\s*\((.*)\)', linha, re.I)
        if m:
            guia_fisica = [normalizar(n) for n in m.group(1).split(',') if normalizar(n)]
        for parte in _quebrar(linha):
            mt = _titulo(parte)
            if mt:
                titulo = mt.group(1).strip()
                if atual and normalizar(atual['titulo']) == normalizar(titulo) and not atual['linhas'][1:]:
                    atual['linhas'].append(parte)
                    continue
                atual = {'titulo': titulo, 'tipo': mt.group(2), 'linhas': [parte]}
                secoes.append(atual)
            elif atual:
                atual['linhas'].append(parte)
            else:
                geral.append(parte)
    saida = []
    for s in secoes:
        texto = limpar_texto('\n'.join(s['linhas']))
        tags = classificar(s['titulo'], s['tipo'], texto)
        if any(_mesmo_nome(g, s['titulo']) for g in guia_fisica):
            tags = sorted(set(tags) | {'guia_fisica'})
        saida.append({'titulo': s['titulo'], 'tipo': s['tipo'], 'texto': texto, 'etiquetas': tags})
    # O índice (lista de nomes) do começo não é regra: fica só o que tem frase
    geral_txt = limpar_texto('\n'.join(l for l in geral if len(l) > 25 or l.startswith('-')))
    return geral_txt, saida


def casar(secoes, convenios):
    """Para cada seção, os ids dos convênios que batem pelo nome. convenios = [(id, nome)]."""
    base = [(cid, normalizar(nome)) for cid, nome in convenios]
    for s in secoes:
        partes = [normalizar(p) for p in re.split(r'[/]|\s[–-]\s', s['titulo']) if normalizar(p)]
        alvo = normalizar(s['titulo'])
        ids = []
        for cid, n in base:
            if not n:
                continue
            if n == alvo or n in partes:
                ids.append(cid)
        if not ids:  # nome do Faturale contido no do POP, ou o contrário (mín. 3 letras)
            for cid, n in base:
                if len(n) >= 3 and any(p.startswith(n + ' ') or n.startswith(p + ' ') or p == n for p in partes + [alvo]):
                    ids.append(cid)
        s['convenios'] = ids
    return secoes


def ler_pop(dados, convenios):
    geral, secoes = separar(ler_odt(dados))
    return geral, casar(secoes, convenios)
