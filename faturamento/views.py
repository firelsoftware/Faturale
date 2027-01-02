"""API em JSON que as telas (static/faturamento/app.js) usam."""
import base64
import json
import os
import re
import secrets
import time
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
from pathlib import Path

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.core.files import File
from django.db import IntegrityError, transaction
from django.db.models import Count, Exists, F, OuterRef, Q, Sum
from django.db.models.deletion import ProtectedError
from django.db.models.functions import TruncMonth, TruncYear
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import ensure_csrf_cookie

from . import conversor_tiss, validador_tiss
from .extrator import extrair_lote, ler_protocolo_xml
from .seguranca import contar, excedeu, ip_do_cliente, log, senha_temporaria, zerar
from .management.commands.semear import normalizar
from .models import (BH_TESTE, Convenio, DuvidaConvenio, EntregaCalendario, EnvioXml, Feriado, ImportacaoPacotes,
                     LancamentoHora, Lote, Mensagem, PacoteCirurgia, RegistroHora, RegraConvenio, SolicitacaoTitular,
                     Usuario, conferir_registros)


# ---------- Utilidades ----------
def erro(msg, status=400):
    return JsonResponse({'erro': msg}, status=status)


def api(aba=None, metodos=('GET',), com_senha_provisoria=False):
    """Exige login (e a aba, se houver), confere o método e lê o corpo JSON em request.dados.
    Quem está com a senha inicial só usa o que serve para trocá-la."""
    def deco(fn):
        @wraps(fn)
        def inner(request, *a, **kw):
            if request.method not in metodos:
                return erro('Método não permitido.', 405)
            if not request.user.is_authenticated or not request.user.is_active:
                return erro('Faça login.', 401)
            if precisa_trocar(request.user) and not com_senha_provisoria:
                return JsonResponse({'erro': 'Troque sua senha para continuar.', 'trocarSenha': True}, status=428)
            if aba and not request.user.pode(aba):
                return erro('Sem acesso.', 403)
            request.dados = {}
            if request.content_type == 'application/json' and request.body:
                try:
                    request.dados = json.loads(request.body)
                except ValueError:
                    return erro('JSON inválido.')
            return fn(request, *a, **kw)
        return inner
    return deco


def precisa_trocar(u):
    return u.trocar_senha and not settings.FATURALE_MODO_DEMO


def iso(d):
    return d.isoformat() if d else None


def para_data(txt):
    try:
        return date.fromisoformat(txt) if txt else None
    except ValueError:
        return None


def hoje():
    return date.today()


PASTA_PENDENTES = Path(settings.MEDIA_ROOT) / 'pendentes'
EXTENSOES = {'.pdf', '.xml', '.png', '.jpg', '.jpeg'}


def guardar_pendente(arquivo):
    """Guarda o arquivo enviado até a pessoa confirmar os dados. Apaga os abandonados há mais de 2 h."""
    PASTA_PENDENTES.mkdir(parents=True, exist_ok=True)
    for velho in PASTA_PENDENTES.iterdir():
        if time.time() - velho.stat().st_mtime > 7200:
            velho.unlink(missing_ok=True)
    ext = Path(arquivo.name).suffix.lower()
    token = secrets.token_hex(12)
    dados = arquivo.read()
    (PASTA_PENDENTES / f'{token}{ext}').write_bytes(dados)
    return token, dados


TIPOS_EM_TELA = {'.pdf': 'application/pdf', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}


def nome_seguro(nome):
    """Só o nome do arquivo (sem pasta), sem caracteres de controle."""
    return re.sub(r'[^\w.\- ()]', '_', Path(str(nome or '')).name)[:200]


def servir_arquivo(campo, nome=''):
    """O tipo vem da extensão do arquivo guardado. PDF e imagem abrem na tela; o resto (ex.: XML) só baixa,
    para um arquivo enviado não rodar script dentro do sistema."""
    ext = Path(campo.name).suffix.lower()
    nome = nome_seguro(nome) or Path(campo.name).name
    if not nome.lower().endswith(ext):
        nome += ext
    tipo = TIPOS_EM_TELA.get(ext)
    resp = FileResponse(campo.open('rb'), as_attachment=tipo is None, filename=nome,
                        content_type=tipo or 'application/octet-stream')
    resp['Content-Security-Policy'] = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"
    return resp


def senha_fraca(senha, usuario):
    """Política de senha do Django (mínimo 8, não pode ser comum, só números ou parecida com o nome)."""
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError
    try:
        validate_password(senha, usuario)
    except ValidationError as e:
        return ' '.join(e.messages)
    return None


def pegar_pendente(token):
    if not token or not re.fullmatch(r'[0-9a-f]{24}', token):
        return None
    return next(PASTA_PENDENTES.glob(f'{token}.*'), None) if PASTA_PENDENTES.exists() else None


def anexar(campo, nome, caminho):
    with open(caminho, 'rb') as f:
        campo.save(nome, File(f), save=True)
    caminho.unlink(missing_ok=True)


# ---------- Páginas ----------
def versao_estaticos():
    # muda quando app.js/styles.css mudam: o navegador baixa a versão nova em vez de usar a antiga guardada
    pasta = Path(__file__).resolve().parent / 'static' / 'faturamento'
    return int(max((pasta / f).stat().st_mtime for f in ('app.js', 'pm.js', 'styles.css')))


@ensure_csrf_cookie
def inicio(request):
    return render(request, 'faturamento/index.html', {'versao': versao_estaticos()})


VERSAO_POLITICA = '1.0 · 24/11/2026'


def politica_privacidade(request):
    """Página pública. Os dados do controlador vêm das variáveis FATURALE_CONTROLADOR_*; sem elas, aparece [PENDENTE]."""
    if request.method != 'GET':
        return erro('Método não permitido.', 405)
    c = {k: os.environ.get(f'FATURALE_CONTROLADOR_{k.upper()}', '').strip()
         for k in ('nome', 'cnpj', 'endereco', 'encarregado', 'email')}
    return render(request, 'faturamento/privacidade.html', {
        'versao': versao_estaticos(), 'versao_politica': VERSAO_POLITICA, 'c': c,
        'endereco': settings.FATURALE_ENDERECO or request.get_host(), 'usa_fontes_google': True})


def perfil_json(u):
    return {'id': u.id, 'nome': u.nome, 'login': u.username, 'perfil': u.perfil, 'abas': u.abas,
            'modoDemo': settings.FATURALE_MODO_DEMO, 'regraGuias': settings.FATURALE_REGRA_GUIAS,
            'trocarSenha': precisa_trocar(u), 'funcao': u.funcao}


# ---------- Entrar / sair ----------
def entrar(request):
    if request.method != 'POST':
        return erro('Método não permitido.', 405)
    try:
        dados = json.loads(request.body or '{}')
    except ValueError:
        return erro('JSON inválido.')
    nome_login = str(dados.get('login', '')).strip().lower()[:150]
    ip = ip_do_cliente(request)
    k_user, k_ip = f'login-user:{nome_login}', f'login-ip:{ip}'
    if excedeu(k_user, 5) or excedeu(k_ip, 20):
        log.warning('login bloqueado (muitas tentativas) usuario=%s ip=%s', nome_login, ip)
        return erro('Muitas tentativas. Espere 15 minutos e tente de novo.', 429)
    pendente = Usuario.objects.filter(username=nome_login, aguardando_liberacao=True).first()
    if pendente and pendente.check_password(str(dados.get('senha', ''))):
        return erro('Seu cadastro está aguardando liberação (TI, coordenação ou supervisão). Assim que liberarem, você entra com seu usuário e senha.', 403)
    if settings.FATURALE_MODO_DEMO:
        u = Usuario.objects.filter(username=nome_login, is_active=True).first()
    else:
        u = authenticate(request, username=nome_login, password=dados.get('senha', ''))
    if not u:
        contar(k_user, 900)
        contar(k_ip, 900)
        log.warning('login falhou usuario=%s ip=%s', nome_login, ip)
        return erro('Usuário ou senha inválidos.', 401)
    zerar(k_user)
    login(request, u, backend='django.contrib.auth.backends.ModelBackend')
    log.info('login ok usuario=%s ip=%s', u.username, ip)
    return JsonResponse(perfil_json(u))


def cadastrar(request):
    """Cadastro feito pela própria pessoa. Sempre fica aguardando liberação de TI, coordenação ou supervisão.
    A pergunta "Você é faturista?" só sugere o perfil na hora de liberar (Sim: faturista, padrão de produção)."""
    if request.method != 'POST':
        return erro('Método não permitido.', 405)
    ip = ip_do_cliente(request)
    if excedeu(f'cadastro-ip:{ip}', 10):
        log.warning('cadastro bloqueado (muitos cadastros) ip=%s', ip)
        return erro('Muitos cadastros feitos daqui. Tente mais tarde.', 429)
    try:
        d = json.loads(request.body or '{}')
    except ValueError:
        return erro('JSON inválido.')
    nome = str(d.get('nome') or '').strip()[:80]
    login_ = str(d.get('login') or '').strip().lower()
    email = str(d.get('email') or '').strip()[:120]
    senha = str(d.get('senha') or '')
    if len(nome.split()) < 2:
        return erro('Escreva o nome e o sobrenome (ex.: Fabrício Alves).')
    if not re.fullmatch(r'[a-z0-9]+(\.[a-z0-9]+)+', login_) or len(login_) > 30:
        return erro('O usuário deve ser nome.sobrenome, só letras minúsculas sem acento (ex.: fabricio.alves).')
    if email and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
        return erro('E-mail inválido.')
    if senha == settings.FATURALE_SENHA_INICIAL:
        return erro('Essa senha não pode ser usada. Escolha outra.')
    if (msg := senha_fraca(senha, Usuario(username=login_, first_name=nome, email=email))):
        return erro(msg)
    if senha != str(d.get('confirmacao') or ''):
        return erro('A confirmação não é igual à senha.')
    resposta = str(d.get('faturista') or '').strip().lower()
    if resposta not in ('sim', 'nao'):
        return erro('Responda se você é faturista.')
    if not usuario_livre(login_):
        sugestao = sugerir_usuario(nome, login_)
        return erro(f'O usuário {login_} já existe.' + (f' Use {sugestao}.' if sugestao
                    else ' Use outro sobrenome seu (ex.: fabricio.silva).'), 409)
    faturista = resposta == 'sim'
    u = Usuario(username=login_, first_name=nome, email=email, perfil='faturista', funcao='faturamento',
                is_active=False, aguardando_liberacao=True, diz_faturista=faturista, trocar_senha=False,
                reivindica=usuario_reservado(nome) if d.get('reivindica') == 'sim' else None)
    u.set_password(senha)
    try:
        u.save()
    except IntegrityError:
        return erro('Esse usuário já existe. Escolha outro.', 409)
    contar(f'cadastro-ip:{ip}', 3600)
    log.info('cadastro novo usuario=%s faturista=%s ip=%s', login_, faturista, ip)
    return JsonResponse({'ok': True, 'aguardando': True})


LIGACOES_NOME = {'de', 'da', 'do', 'das', 'dos', 'e'}


def partes_do_nome(nome):
    """'Fabrício da Silva Alves' -> ['fabricio', 'silva', 'alves'] (sem acento, sem 'da/de/dos')."""
    import unicodedata
    t = unicodedata.normalize('NFD', nome or '').encode('ascii', 'ignore').decode().lower()
    return [p for p in re.sub(r'[^a-z0-9\s]', ' ', t).split() if p not in LIGACOES_NOME]


def usuario_livre(login_):
    return not Usuario.objects.filter(username__iexact=login_).exists()


def sugerir_usuario(nome, ocupado=''):
    """Primeiro nome + um sobrenome livre (Fabrício Silva Alves: fabricio.alves; se já existe, fabricio.silva).
    Se a pessoa só escreveu um sobrenome, não inventa número: ela digita o usuário com outro sobrenome dela."""
    partes = partes_do_nome(nome)
    if len(partes) < 2:
        return ''
    primeiro, sobrenomes = partes[0], partes[1:]
    candidatos = [f'{primeiro}.{s}' for s in reversed(sobrenomes)]
    return next((c[:30] for c in candidatos if c != ocupado and re.fullmatch(r'[a-z0-9]+(\.[a-z0-9]+)+', c[:30])
                 and usuario_livre(c[:30])), '')


def cadastro_usuario(request):
    """Confere, durante o cadastro, se o usuário está livre e sugere outro (o nome pode repetir; o usuário não)."""
    ip = ip_do_cliente(request)
    if contar(f'checa-ip:{ip}', 600) > 120:
        return erro('Muitas consultas. Espere alguns minutos.', 429)
    login_ = str(request.GET.get('login') or '').strip().lower()[:30]
    nome = str(request.GET.get('nome') or '')[:80]
    livre = bool(login_) and usuario_livre(login_)
    return JsonResponse({'livre': livre, 'sugestao': '' if livre else sugerir_usuario(nome, login_),
                         'reservado': perfil_reservado(nome)})


ROTULO_RESERVADO = {'coordenadora': 'da Coordenação', 'supervisora': 'da Supervisão', 'diretor': 'da Diretoria'}
PERGUNTA_RESERVADO = {'coordenadora': 'a Coordenadora', 'supervisora': 'a Supervisora', 'diretor': 'o Diretor'}


def usuario_reservado(nome):
    digitado = (partes_do_nome(nome) or [''])[0]
    if len(digitado) < 3:
        return None
    achados = [u for u in Usuario.objects.filter(is_active=True, perfil__in=ROTULO_RESERVADO)
               if (partes_do_nome(u.nome) or [''])[0].startswith(digitado)]
    return achados[0] if len(achados) == 1 else None


def perfil_reservado(nome):
    """Coordenação, supervisão e diretoria já têm perfil criado. Se quem está se cadastrando digita o começo
    do primeiro nome de uma dessas pessoas (3 letras ou mais), o cadastro pergunta se é ela.
    Mostra só o primeiro nome e a função — nunca o usuário de login."""
    u = usuario_reservado(nome)
    if not u:
        return None
    return {'nome': u.nome.split()[0], 'funcao': ROTULO_RESERVADO[u.perfil], 'pergunta': PERGUNTA_RESERVADO[u.perfil]}


def sair(request):
    logout(request)
    return JsonResponse({'ok': True})


@api(com_senha_provisoria=True)
def eu(request):
    return JsonResponse(perfil_json(request.user))


@api(None, ('POST',), com_senha_provisoria=True)
def trocar_senha(request):
    """Troca a própria senha. Obrigatório no primeiro acesso (senha inicial)."""
    u, d = request.user, request.dados
    atual, nova = str(d.get('atual') or ''), str(d.get('nova') or '')
    k = f'senha-user:{u.id}'
    if excedeu(k, 5):
        return erro('Muitas tentativas. Espere 15 minutos e tente de novo.', 429)
    if not u.check_password(atual):
        contar(k, 900)
        log.warning('troca de senha com senha atual errada usuario=%s ip=%s', u.username, ip_do_cliente(request))
        return erro('A senha atual não confere.')
    if nova == atual or nova == settings.FATURALE_SENHA_INICIAL:
        return erro('Escolha uma senha diferente da atual.')
    if (msg := senha_fraca(nova, u)):
        return erro(msg)
    if nova != str(d.get('confirmacao') or ''):
        return erro('A confirmação não é igual à senha nova.')
    u.set_password(nova)
    u.trocar_senha = False
    u.save()
    zerar(k)
    update_session_auth_hash(request, u)
    log.info('senha trocada usuario=%s', u.username)
    return JsonResponse(perfil_json(u))


# ---------- Pessoas ----------
@api()
def pessoas(request):
    qs = Usuario.objects.filter(is_active=True).order_by('first_name')
    return JsonResponse([{'id': u.id, 'nome': u.nome, 'perfil': u.perfil, 'funcao': u.funcao,
                          'fatura': u.faz_faturamento, 'xml': u.faz_xml} for u in qs], safe=False)


def usuario_json(u):
    return {'id': u.id, 'nome': u.nome, 'login': u.username, 'perfil': u.perfil, 'ativo': u.is_active,
            'criado_em': u.date_joined.date().isoformat(), 'trocar_senha': u.trocar_senha, 'funcao': u.funcao,
            'email': u.email, 'aguardando': u.aguardando_liberacao, 'diz_faturista': u.diz_faturista,
            'reivindica': {'nome': u.reivindica.nome, 'perfil': u.reivindica.perfil} if u.reivindica_id else None}


def perfis_que_pode_criar(u):
    if u.perfil in ('diretor', 'ti'):
        return [p.value for p in Usuario.Perfil]
    return ['faturista', 'supervisora'] if u.perfil == 'coordenadora' else ['faturista']


@api('usuarios', ('GET', 'POST'))
def usuarios(request):
    if request.method == 'GET':
        return JsonResponse([usuario_json(u) for u in Usuario.objects.order_by('first_name')], safe=False)
    d = request.dados
    if d.get('perfil') not in perfis_que_pode_criar(request.user):
        return erro('Você não pode criar esse perfil.', 403)
    nome, login_ = str(d.get('nome', '')).strip(), str(d.get('login', '')).strip().lower()
    if not nome or not re.fullmatch(r'[a-z0-9._-]{2,30}', login_):
        return erro('Preencha nome e login (letras minúsculas, números, ponto).')
    if Usuario.objects.filter(username=login_).exists():
        return erro('Login já existe.', 409)
    funcao = d.get('funcao') if d.get('funcao') in ('faturamento', 'xml', 'ambos') else 'faturamento'
    u = Usuario(username=login_, first_name=nome, perfil=d['perfil'], trocar_senha=True, funcao=funcao)
    temporaria = senha_temporaria()
    u.set_password(temporaria)  # a pessoa troca no primeiro acesso
    u.save()
    log.info('usuario criado pela gestao usuario=%s por=%s', u.username, request.user.username)
    return JsonResponse({'id': u.id, 'login': u.username, 'senhaTemporaria': temporaria})


@api('usuarios', ('POST', 'DELETE'))
def liberar_cadastro(request, pk):
    """POST: libera o cadastro com o perfil e a função escolhidos. DELETE: recusa (apaga o cadastro)."""
    alvo = Usuario.objects.filter(pk=pk, aguardando_liberacao=True).first()
    if not alvo:
        return erro('Cadastro não encontrado.', 404)
    if request.method == 'DELETE':
        alvo.delete()
        return JsonResponse({'ok': True})
    d = request.dados
    if alvo.reivindica_id:
        # "Sim, sou eu" para coordenação/supervisão/diretoria: só o TI confirma
        if request.user.perfil != 'ti':
            return erro('Só o TI confirma quem assume um perfil de coordenação, supervisão ou diretoria.', 403)
        reservado = alvo.reivindica
        with transaction.atomic():
            login_, senha, email, nome = alvo.username, alvo.password, alvo.email, alvo.first_name
            alvo.delete()  # o cadastro novo vira a conta reservada: uma conta só, com o histórico dela
            reservado.username, reservado.password, reservado.first_name = login_, senha, nome
            reservado.email = email or reservado.email
            reservado.is_active, reservado.trocar_senha, reservado.aguardando_liberacao = True, False, False
            reservado.save()
        log.info('perfil reservado assumido usuario=%s perfil=%s por=%s', login_, reservado.perfil, request.user.username)
        return JsonResponse(usuario_json(reservado))
    perfil = d.get('perfil') or 'faturista'
    if perfil not in perfis_que_pode_criar(request.user):
        return erro('Você não pode liberar esse perfil.', 403)
    alvo.perfil = perfil
    alvo.funcao = d.get('funcao') if d.get('funcao') in ('faturamento', 'xml', 'ambos') else alvo.funcao
    alvo.is_active, alvo.aguardando_liberacao = True, False
    alvo.save()
    return JsonResponse(usuario_json(alvo))


@api('usuarios', ('PUT', 'DELETE'))
def usuario(request, pk):
    alvo = Usuario.objects.filter(pk=pk).first()
    if not alvo:
        return erro('Não encontrado.', 404)
    d = request.dados
    permitidos = perfis_que_pode_criar(request.user)
    # Conta de TI: ninguém altera, exclui ou redefine a senha (nem a diretoria). A própria pessoa só muda o nome.
    if alvo.perfil == 'ti' and alvo != request.user:
        return erro('Essa conta não pode ser alterada.', 403)
    if alvo.perfil == 'ti' and request.method == 'PUT':
        if d.get('perfil', 'ti') != 'ti' or not d.get('ativo', True):
            return erro('O perfil dessa conta não pode ser alterado.', 403)
        permitidos = list(permitidos) + ['ti']
    if request.method == 'DELETE':
        # TI, coordenação (Thalita), supervisão (Larissa) e diretoria excluem cadastros
        if request.user.perfil not in ('coordenadora', 'supervisora', 'diretor', 'ti'):
            return erro('Só TI, coordenação, supervisão ou diretoria excluem usuários.', 403)
        if alvo == request.user:
            return erro('Você não pode excluir o seu próprio usuário.')
        if alvo.perfil not in permitidos:
            return erro('Você não pode excluir esse usuário.', 403)
        nome = alvo.nome
        try:
            alvo.delete()
        except ProtectedError:
            return erro(f'{nome} já tem produção (lotes ou XML) e não pode ser excluído(a), para não apagar os relatórios. '
                        'Desative o acesso em vez de excluir (Editar → desmarcar "Usuário ativo").', 409)
        return JsonResponse({'ok': True})
    if alvo.perfil not in permitidos or d.get('perfil') not in permitidos:
        return erro('Você não pode alterar esse usuário.', 403)
    if alvo == request.user and not d.get('ativo'):
        return erro('Você não pode desativar a si mesmo.')
    alvo.first_name = str(d.get('nome', alvo.first_name)).strip()
    alvo.perfil = d['perfil']
    if d.get('funcao') in ('faturamento', 'xml', 'ambos'):
        alvo.funcao = d['funcao']
    alvo.is_active = bool(d.get('ativo'))
    temporaria = None
    if d.get('redefinir'):
        temporaria = senha_temporaria()
        alvo.set_password(temporaria)
        alvo.trocar_senha = True
        log.info('senha redefinida usuario=%s por=%s', alvo.username, request.user.username)
    alvo.save()
    if d.get('redefinir') and alvo != request.user:
        from django.contrib.sessions.models import Session
        for sess in Session.objects.all():  # derruba o acesso aberto dessa pessoa
            if str(sess.get_decoded().get('_auth_user_id')) == str(alvo.id):
                sess.delete()
    return JsonResponse({'ok': True, 'login': alvo.username, 'senhaTemporaria': temporaria})


# ---------- Convênios ----------
def feriados_do_mes(dia=None):
    dia = dia or hoje()
    return set(Feriado.objects.filter(data__year=dia.year, data__month=dia.month).values_list('data', flat=True))


def aberto_hoje(c, feriados=None):
    return c.aberto_em(hoje(), feriados_do_mes() if feriados is None else feriados)


def convenio_json(c, feriados=None):
    return {
        'id': c.id, 'nome': c.nome, 'codigo': c.codigo, 'ativo': c.ativo, 'tem_xml': c.tem_xml,
        'faturista_id': c.faturista_id, 'faturista': c.faturista.nome if c.faturista else None,
        'xml_id': c.responsavel_xml_id, 'responsavel_xml': c.responsavel_xml.nome if c.responsavel_xml else None,
        'prazo_texto': c.prazo_texto, 'prazo_tipo': c.prazo_tipo, 'prazo_inicio': c.prazo_inicio, 'prazo_fim': c.prazo_fim,
        'prazo_dias': c.dias_lista, 'prazo_dia_util': c.prazo_dia_util, 'prazo_hora': c.prazo_hora,
        'aberto_hoje': aberto_hoje(c, feriados),
        'pacote': c.pacote, 'precisa_autorizacao': c.precisa_autorizacao, 'precisa_guia': c.precisa_guia,
        'precisa_senha': c.precisa_senha, 'particularidades': c.particularidades,
        'prazo_operadora': c.prazo_operadora, 'sem_vencimento': c.sem_vencimento,
        'pop': c.pop, 'pop_etiquetas': c.pop_etiquetas or [],
        'pop_passos': [passo_json(p) for p in c.passos.all()],
        'faq': [{'pergunta': d.texto, 'resposta': d.resposta} for d in sorted(
            (d for d in (c.duvidas.all() if hasattr(c, '_prefetched_objects_cache') and 'duvidas' in c._prefetched_objects_cache
                         else c.duvidas.exclude(resposta='')) if d.resposta), key=lambda d: d.id)],
        'duvidas_abertas': getattr(c, 'n_duvidas_abertas', None) if hasattr(c, 'n_duvidas_abertas') else c.duvidas.filter(resposta='').count(),
        'duvidas_total': getattr(c, 'n_duvidas', 0),
    }


def aplicar_prazo(c, p):
    """p = {tipo, inicio, fim, dias, dia_util, hora, livre}, vindo da janela "Editar prazo"."""
    from .prazos import ler_dias
    tipo = p.get('tipo')
    dia = lambda v: int(v) if str(v or '').isdigit() and 1 <= int(v) <= 31 else None
    if tipo == 'intervalo':
        ini, fim = dia(p.get('inicio')), dia(p.get('fim'))
        if not ini or not fim or ini > fim:
            raise ValueError('Informe "de" e "até" (dias de 1 a 31, o primeiro menor).')
        c.definir_prazo('intervalo', inicio=ini, fim=fim, hora=p.get('hora', ''))
    elif tipo == 'dias':
        dias = ler_dias(p.get('dias'))
        if not dias:
            raise ValueError('Informe os dias (ex.: 9 e 27).')
        c.definir_prazo('dias', dias=dias, hora=p.get('hora', ''))
    elif tipo == 'dia_util':
        n = dia(p.get('dia_util'))
        if not n or n > 23:
            raise ValueError('Informe até qual dia útil (1 a 23).')
        c.definir_prazo('dia_util', dia_util=n, hora=p.get('hora', ''))
    else:
        c.definir_prazo('livre', livre=str(p.get('livre') or '')[:80])


def aplicar_convenio(c, d):
    """Atualiza só os campos que vieram (a tela de distribuição manda um campo por vez)."""
    if 'nome' in d:
        if not str(d['nome']).strip():
            raise ValueError('Informe o nome.')
        c.nome = str(d['nome']).strip()
    if 'codigo' in d:
        c.codigo = str(d['codigo'] or '').strip() or None
    for campo in ('ativo', 'tem_xml'):
        if campo in d:
            setattr(c, campo, bool(d[campo]))
    if 'faturista_id' in d:
        c.faturista_id = d['faturista_id'] or None
    if 'xml_id' in d:
        c.responsavel_xml_id = d['xml_id'] or None
    if isinstance(d.get('prazo'), dict):
        aplicar_prazo(c, d['prazo'])
    if isinstance(d.get('particularidades'), dict):
        p = d['particularidades']
        sim_nao = lambda v: None if v in (None, '', 'nd') else (v is True or str(v).lower() in ('1', 'true', 'sim'))
        for campo in ('pacote', 'precisa_autorizacao', 'precisa_guia', 'precisa_senha'):
            if campo in p:
                setattr(c, campo, sim_nao(p[campo]))
        if 'texto' in p:
            c.particularidades = str(p['texto'] or '').strip()[:4000]
        if 'pop' in p:
            from .pop import limpar_texto
            c.pop = limpar_texto(str(p['pop'] or ''))[:20000]
        if 'pop_etiquetas' in p:
            from .pop import CHAVES
            c.pop_etiquetas = sorted({str(k) for k in (p['pop_etiquetas'] or []) if str(k) in CHAVES})
        if 'sem_vencimento' in p:
            c.sem_vencimento = bool(p['sem_vencimento'])
        if 'prazo_operadora' in p:
            v = str(p['prazo_operadora'] or '').strip()
            if v and (not v.isdigit() or not 1 <= int(v) <= 999):
                raise ValueError('Prazo em dias: um número de 1 a 999.')
            c.prazo_operadora = int(v) if v and not c.sem_vencimento else None


@api(None, ('GET', 'POST'))
def convenios(request):
    if request.method == 'GET':
        qs = sorted(Convenio.objects.select_related('faturista', 'responsavel_xml')
                    .annotate(n_duvidas_abertas=Count('duvidas', filter=Q(duvidas__resposta='')), n_duvidas=Count('duvidas'))
                    .prefetch_related('duvidas', 'passos'),
                    key=lambda c: normalizar(c.nome))
        feriados = feriados_do_mes()
        return JsonResponse([convenio_json(c, feriados) for c in qs], safe=False)
    if not request.user.pode('coordenacao'):
        return erro('Sem acesso.', 403)
    c = Convenio()
    try:
        aplicar_convenio(c, {'nome': '', **request.dados})
        c.save()
    except ValueError as e:
        return erro(str(e))
    except IntegrityError:
        return erro('Já existe convênio com esse código.', 409)
    return JsonResponse(convenio_json(c))


@api('gestao', ('PUT', 'DELETE'))
def convenio(request, pk):
    c = Convenio.objects.filter(pk=pk).first()
    if not c:
        return erro('Não encontrado.', 404)
    # Supervisão e coordenação mudam o prazo do portal; o resto do convênio é com a coordenação.
    # Supervisão também pode mudar o prazo do portal e as particularidades
    so_prazo = request.method == 'PUT' and set(request.dados) <= {'prazo', 'particularidades'}
    if not so_prazo and not request.user.pode('coordenacao'):
        return erro('Só a coordenação muda isso. A supervisão pode mudar o prazo e as particularidades.', 403)
    if request.method == 'DELETE':
        try:
            c.delete()
        except ProtectedError:
            return erro('Esse convênio já tem lotes ou envios. Desative em vez de excluir.', 409)
        return JsonResponse({'ok': True})
    try:
        aplicar_convenio(c, request.dados)
        c.save()
    except ValueError as e:
        return erro(str(e))
    except IntegrityError:
        return erro('Já existe convênio com esse código.', 409)
    c.refresh_from_db()
    return JsonResponse(convenio_json(Convenio.objects.select_related('faturista', 'responsavel_xml').get(pk=c.pk)))


# ---------- Lotes ----------
def com_envio():
    return Exists(EnvioXml.objects.filter(lote=OuterRef('pk')))


def filtro_lotes(request):
    q, u = request.GET, request.user
    qs = Lote.objects.select_related('convenio', 'faturista', 'lancado_por')
    if not u.ve_todos:
        # A faturista vê a própria produção; ?meus=1 inclui o que ela lançou para outra pessoa
        qs = qs.filter(faturista=u)  # só a própria produção
    elif q.get('faturista'):
        qs = qs.filter(faturista_id=q['faturista'])
    if q.get('convenio'):
        qs = qs.filter(convenio_id=q['convenio'])
    if q.get('competencia'):
        qs = qs.filter(competencia=q['competencia'])
    if para_data(q.get('inicio')):
        qs = qs.filter(data_lancamento__gte=q['inicio'])
    if para_data(q.get('fim')):
        qs = qs.filter(data_lancamento__lte=q['fim'])
    if q.get('status'):
        qs = qs.filter(status=q['status'])
    if q.get('busca'):
        qs = qs.filter(numero_lote__icontains=q['busca'])
    xml = q.get('xml')
    if xml == 'na':
        qs = qs.filter(convenio__tem_xml=False)
    elif xml == 'enviado':
        qs = qs.filter(com_envio(), convenio__tem_xml=True)
    elif xml == 'pendente':
        qs = qs.filter(~com_envio(), convenio__tem_xml=True)
    return qs


def divergencia(lote):
    """Valor do protocolo do convênio quando é diferente do valor do lote (último envio com valor). Senão None."""
    envios = [e for e in lote.envios_xml.all() if e.valor_protocolo is not None]
    if not envios:
        return None
    e = max(envios, key=lambda x: (x.data_envio, x.id))
    return e.valor_protocolo if abs(e.valor_protocolo - lote.valor_total) >= Decimal('0.01') else None


def lote_json(l):
    if not l.convenio.tem_xml:
        xml = 'na'
    else:
        xml = 'enviado' if getattr(l, 'tem_envio', False) else 'pendente'
    return {
        'id': l.id, 'numero_lote': l.numero_lote, 'convenio_id': l.convenio_id, 'convenio': l.convenio.nome,
        'faturista_id': l.faturista_id, 'faturista': l.faturista.nome, 'qtd_guias': l.qtd_guias,
        'guias_texto': l.guias_texto, 'valor_total': float(l.valor_total), 'competencia': l.competencia,
        'periodo_inicio': iso(l.periodo_inicio), 'periodo_fim': iso(l.periodo_fim), 'tipo': l.tipo,
        'prestador': l.prestador, 'unidade': l.unidade, 'contas_separadas': l.contas_separadas, 'situacao': l.situacao, 'status': l.status, 'observacao': l.observacao, 'arquivo': bool(l.arquivo),
        'data_lancamento': iso(l.data_lancamento), 'demo': l.demo, 'xml': xml,
        'gerado_por': l.gerado_por, 'lancado_por': l.lancado_por.nome if l.lancado_por else None,
        'valor_convenio': float(v) if (v := divergencia(l)) is not None else None,
    }


def achar_pessoa(texto):
    """'emmily.trindade' → Emmily; 'Larissa' → Larissa. Compara com nome e login de quem está ativo."""
    chaves = {normalizar(texto), normalizar(str(texto).split('.')[0])} - {''}
    for u in Usuario.objects.filter(is_active=True):
        if chaves & {normalizar(u.first_name), normalizar(u.username), normalizar(u.username.split('.')[0])}:
            return u
    return None


def quem_gerou(d):
    """Regra: vale o login do rodapé, a não ser que haja um nome colado no protocolo lá em cima
    ("365118Larissa"). "361843-BRADESCO" é o convênio, não pessoa.
    Devolve (texto lido, de onde veio, usuário da equipe ou None)."""
    sufixo, rodape = d.get('sufixoProtocolo') or '', d.get('usuarioRodape') or ''
    if sufixo:
        pessoa = achar_pessoa(sufixo)
        parece_convenio = d.get('sufixoComHifen') or achar_convenio(sufixo, None) or \
            normalizar(sufixo) in normalizar(d.get('convenioNome'))
        if pessoa or not parece_convenio:
            return sufixo, 'topo', pessoa
    if rodape:
        return rodape, 'rodapé', achar_pessoa(rodape)
    return '', '', None


@api(None, ('POST',))
def lotes_extrair(request):
    arquivo = request.FILES.get('pdf')
    if not arquivo:
        return erro('Envie o PDF ou a foto do protocolo.')
    if Path(arquivo.name).suffix.lower() not in {'.pdf', '.png', '.jpg', '.jpeg'}:
        return erro('Envie PDF ou foto (PNG/JPG).')
    token, dados = guardar_pendente(arquivo)
    try:
        d = extrair_lote(dados, arquivo.name)
    except Exception:
        return erro('Não consegui ler esse arquivo. Preencha os dados à mão.', 422)
    if d['leitura'] == 'ocr':
        d['avisos'].insert(0, 'Lido por OCR (arquivo escaneado ou foto). Confira os números antes de salvar.')
    gerado, origem, pessoa = quem_gerou(d)
    d.update(geradoPor=gerado, geradoPorOrigem=origem, faturistaId=pessoa.id if pessoa else None,
             faturistaNome=pessoa.nome if pessoa else None)
    if gerado and not pessoa:
        d['avisos'].append(f'"{gerado}" (quem gerou, no {origem}) não está cadastrado na equipe. Escolha o faturista.')
    c = achar_convenio(d['convenioNome'], d['convenioCodigo'])
    if c and Lote.objects.filter(numero_lote=d['numeroLote'], convenio=c).exists():
        d['avisos'].append('Este lote já foi lançado para este convênio.')
    if c and EnvioXml.objects.filter(numero_lote=d['numeroLote'], convenio=c, lote__isnull=True).exists():
        d['avisos'].append('O XML deste lote já foi enviado: o protocolo será amarrado ao salvar.')
    return JsonResponse({**d, 'arquivoId': token, 'convenioId': c.id if c else None, 'nomeArquivo': arquivo.name})


def achar_convenio(nome, codigo):
    if codigo:
        c = Convenio.objects.filter(codigo=codigo).first()
        if c:
            return c
    alvo = normalizar(nome)
    return next((c for c in Convenio.objects.all() if alvo and normalizar(c.nome) == alvo), None)


def resolver_convenio(d):
    if d.get('convenioId'):
        return Convenio.objects.filter(pk=d['convenioId']).first()
    nome = str(d.get('convenioNome') or '').strip()
    if not nome:
        return None
    return achar_convenio(nome, d.get('convenioCodigo')) or Convenio.objects.create(nome=nome, codigo=d.get('convenioCodigo') or None)


def validar_lote(d):
    if not str(d.get('numeroLote', '')).strip():
        return 'Informe o número do lote.'
    try:
        if int(d.get('qtdGuias') or 0) < 0:
            return 'Quantidade de guias inválida.'
        if Decimal(str(d.get('valorTotal') or 0)) < 0:
            return 'Valor inválido.'
    except (ValueError, InvalidOperation):
        return 'Número inválido.'
    if not re.fullmatch(r'\d{4}-\d{2}', d.get('competencia') or ''):
        return 'Competência inválida (use mês/ano).'
    if not para_data(d.get('dataLancamento')):
        return 'Data de lançamento inválida.'
    return None


def preencher_lote(l, d):
    l.numero_lote = str(d['numeroLote']).strip()
    l.qtd_guias = int(d.get('qtdGuias') or 0)
    l.valor_total = Decimal(str(d.get('valorTotal') or 0)).quantize(Decimal('0.01'))
    if 'unidade' in d:
        l.unidade = str(d.get('unidade') or '').strip()[:80]
    if 'contasSeparadas' in d:
        l.contas_separadas = max(0, int(d.get('contasSeparadas') or 0))
    if 'situacao' in d:
        l.situacao = str(d.get('situacao') or '').strip()[:60]
    l.competencia = d['competencia']
    l.data_lancamento = para_data(d['dataLancamento'])
    l.periodo_inicio = para_data(d.get('periodoInicio'))
    l.periodo_fim = para_data(d.get('periodoFim'))
    l.tipo = d.get('tipo') or ''
    l.observacao = d.get('observacao') or ''


@api(None, ('GET', 'POST'))
def lotes(request):
    if request.method == 'GET':
        qs = filtro_lotes(request).annotate(tem_envio=com_envio()).prefetch_related('envios_xml').order_by('-data_lancamento', '-id')[:1000]
        return JsonResponse([lote_json(l) for l in qs], safe=False)
    d, u = request.dados, request.user
    if msg := validar_lote(d):
        return erro(msg)
    c = resolver_convenio(d)
    if not c:
        return erro('Informe o convênio.')
    if Lote.objects.filter(numero_lote=str(d['numeroLote']).strip(), convenio=c).exists():
        return erro('Este lote já foi lançado para este convênio.', 409)
    # A produção vai para quem gerou o protocolo (vem do PDF); sem isso, para quem está lançando.
    faturista_id = d.get('faturistaId') if d.get('faturistaId') and Usuario.objects.filter(pk=d['faturistaId'], is_active=True).exists() else u.id
    l = Lote(convenio=c, guias_texto=d.get('guiasTexto') or '', prestador=d.get('prestador') or '',
             faturista_id=faturista_id, gerado_por=str(d.get('geradoPor') or '')[:80], lancado_por=u)
    preencher_lote(l, d)
    with transaction.atomic():
        l.save()
        amarrados = l.amarrar_envios()
    if caminho := pegar_pendente(d.get('arquivoId')):
        anexar(l.arquivo, f'lote-{l.id}.pdf', caminho)
    return JsonResponse({'id': l.id, 'xmlAmarrados': amarrados})


def lote_do_usuario(request, pk):
    l = Lote.objects.select_related('convenio').filter(pk=pk).first()
    if not l:
        return None, erro('Lote não encontrado.', 404)
    if not request.user.ve_todos and l.faturista_id != request.user.id:
        return None, erro('Sem acesso.', 403)
    return l, None


@api(None, ('PUT', 'DELETE'))
def lote(request, pk):
    l, resp = lote_do_usuario(request, pk)
    if resp:
        return resp
    u = request.user
    if not u.ve_todos and l.status == 'conferido':
        return erro('Lote já conferido. Peça à gestão para alterar.', 403)
    if request.method == 'DELETE':
        if l.arquivo:
            l.arquivo.delete(save=False)
        l.delete()
        return JsonResponse({'ok': True})
    d = request.dados
    if msg := validar_lote(d):
        return erro(msg)
    l.convenio = resolver_convenio(d) or l.convenio
    if d.get('faturistaId') and Usuario.objects.filter(pk=d['faturistaId'], is_active=True).exists():
        l.faturista_id = d['faturistaId']
    preencher_lote(l, d)
    if not u.ve_todos and l.status == 'devolvido':
        l.status = 'lancado'  # faturista corrigiu: volta para a fila de conferência
    try:
        with transaction.atomic():
            l.save()
            amarrados = l.amarrar_envios()
    except IntegrityError:
        return erro('Já existe esse lote para esse convênio.', 409)
    return JsonResponse({'ok': True, 'xmlAmarrados': amarrados})


@api('gestao', ('PATCH',))
def lote_status(request, pk):
    d = request.dados
    if d.get('status') not in Lote.Status.values:
        return erro('Status inválido.')
    l = Lote.objects.filter(pk=pk).first()
    if not l:
        return erro('Lote não encontrado.', 404)
    l.status = d['status']
    if d.get('observacao') is not None:
        l.observacao = d['observacao']
    l.save()
    return JsonResponse({'ok': True})


@api()
def lote_pdf(request, pk):
    l, resp = lote_do_usuario(request, pk)
    if resp:
        return resp
    if not l.arquivo:
        return erro('Lote sem PDF.', 404)
    return servir_arquivo(l.arquivo, f'lote-{l.numero_lote}')


@api('gestao', ('DELETE',))
def apagar_demonstracao(request):
    with transaction.atomic():
        envios = EnvioXml.objects.filter(demo=True).delete()[0]
        apagados = Lote.objects.filter(demo=True).delete()[0]
    return JsonResponse({'apagados': apagados, 'envios': envios})


# ---------- XML ----------
def ve_producao(u, lote):
    """Guias e valor de um lote: só a própria faturista, a gestão e a coordenação veem.
    Quem passa o XML de um convênio enxerga o número do lote, mas não a produção de outra pessoa."""
    return bool(lote) and (u.ve_todos or lote.faturista_id == u.id)


def envio_json(e, u):
    mostra = ve_producao(u, e.lote)
    return {
        'id': e.id, 'numero_lote': e.numero_lote, 'convenio_id': e.convenio_id, 'convenio': e.convenio.nome,
        'lote_id': e.lote_id, 'lote_guias': e.lote.qtd_guias if mostra else None,
        'lote_valor': float(e.lote.valor_total) if mostra else None,
        'faturista': e.lote.faturista.nome if e.lote else None,
        'responsavel_id': e.responsavel_id, 'responsavel': e.responsavel.nome, 'protocolo': e.protocolo,
        'data_envio': iso(e.data_envio), 'arquivo': bool(e.arquivo), 'nome_arquivo': e.nome_arquivo,
        'observacao': e.observacao, 'demo': e.demo,
        'valor_protocolo': float(e.valor_protocolo) if e.valor_protocolo is not None else None,
        'qtd_guias': e.qtd_guias,
        'divergente': bool(e.lote and e.valor_protocolo is not None and abs(e.valor_protocolo - e.lote.valor_total) >= Decimal('0.01')),
    }


def lotes_sem_xml(request):
    """Lotes já lançados, de convênio com XML, que ainda não têm protocolo de envio."""
    qs = (Lote.objects.select_related('convenio', 'faturista', 'convenio__responsavel_xml')
          .filter(~com_envio(), convenio__tem_xml=True))
    if not request.user.ve_todos:
        qs = qs.filter(convenio__responsavel_xml=request.user)
    elif request.GET.get('responsavel'):
        qs = qs.filter(convenio__responsavel_xml_id=request.GET['responsavel'])
    if request.GET.get('convenio'):
        qs = qs.filter(convenio_id=request.GET['convenio'])
    return qs


def candidato_json(l, u):
    mostra = ve_producao(u, l)
    return {'id': l.id, 'numero_lote': l.numero_lote, 'convenio_id': l.convenio_id, 'convenio': l.convenio.nome,
            'faturista': l.faturista.nome, 'qtd_guias': l.qtd_guias if mostra else None,
            'valor_total': float(l.valor_total) if mostra else None,
            'data_lancamento': iso(l.data_lancamento), 'competencia': l.competencia}


@api(None, ('POST',))
def xml_ler(request):
    arquivo = request.FILES.get('arquivo')
    if not arquivo:
        return erro('Anexe o protocolo.')
    if Path(arquivo.name).suffix.lower() not in EXTENSOES:
        return erro('Envie PDF, XML ou imagem (PNG/JPG).')
    token, dados = guardar_pendente(arquivo)
    try:
        achado = ler_protocolo_xml(dados, arquivo.name)
    except Exception:
        achado = {'tipo': 'outro', 'numeroLote': '', 'convenioNome': '', 'convenioCodigo': '', 'protocolo': '', 'numeros': []}
    avisos = []
    c = achar_convenio(achado['convenioNome'], achado['convenioCodigo'])
    base = Lote.objects.select_related('convenio', 'faturista')
    # Faturista anexando no Faturamento: só procura entre os lotes dela
    do_faturamento = request.GET.get('contexto') == 'faturamento' and not request.user.ve_todos
    if do_faturamento:
        base = base.filter(faturista=request.user)
    candidatos = []
    if achado['numeroLote']:
        qs = base.filter(numero_lote=achado['numeroLote'])
        candidatos = list(qs.filter(convenio=c) if c and qs.filter(convenio=c).exists() else qs)
    if not candidatos and achado['numeros']:
        # Procura no texto algum número de lote que ainda espera XML
        sem_protocolo = (base.filter(~com_envio(), convenio__tem_xml=True) if do_faturamento else lotes_sem_xml(request))
        candidatos = list(sem_protocolo.filter(numero_lote__in=achado['numeros'][:500])[:10])
    # Tudo o que foi lido do arquivo, para mostrar na tela (e lançar o lote, se ainda não existir)
    extraidos = None
    if achado.get('numeroLote'):
        gerado, origem, pessoa = quem_gerou(achado)
        extraidos = {k: achado.get(k) for k in ('numeroLote', 'convenioNome', 'convenioCodigo', 'qtdGuias', 'guiasTexto', 'competencia',
                                                'periodoInicio', 'periodoFim', 'prestador')}
        extraidos.update(tipo=achado.get('tipoProtocolo'), valorTotal=achado.get('valor'), geradoPor=gerado, geradoPorOrigem=origem,
                         faturistaId=pessoa.id if pessoa else None, faturistaNome=pessoa.nome if pessoa else None,
                         convenioId=c.id if c else None)
    nao_lancado = False
    lote_ = candidatos[0] if len(candidatos) == 1 else None
    if lote_:
        c = lote_.convenio
        ja = EnvioXml.objects.filter(lote=lote_).select_related('responsavel').first()
        if ja:
            avisos.append(f'Este lote já tem XML registrado em {ja.data_envio:%d/%m/%Y} por {ja.responsavel.nome}. '
                          'Salvar registra mais um envio.')
    elif achado['numeroLote'] and not candidatos and do_faturamento:
        avisos.append(f'O lote {achado["numeroLote"]} não está entre os seus lançamentos. Lance o lote primeiro '
                      '(ou confira o número). Se salvar assim, o protocolo fica esperando o lote.')
    elif achado['numeroLote'] and not candidatos:
        nao_lancado = True  # não é erro: a tela mostra os dados lidos e oferece lançar o lote
    elif not candidatos:
        avisos.append('Não achei o número do lote no arquivo. Escolha o lote na lista ou digite o número.')
    return JsonResponse({
        'arquivoId': token, 'nomeArquivo': arquivo.name, 'tipo': achado['tipo'],
        'numeroLote': lote_.numero_lote if lote_ else achado['numeroLote'],
        'convenioId': c.id if c else None, 'convenioNome': achado['convenioNome'],
        'protocolo': achado['protocolo'], 'loteId': lote_.id if lote_ else None, 'valorProtocolo': achado.get('valor'),
        'extraidos': extraidos, 'loteNaoLancado': nao_lancado, 'podeLancar': request.user.faz_faturamento,
        'candidatos': [candidato_json(l, request.user) for l in candidatos[:10]], 'avisos': avisos,
    })


@api('validador', ('POST',))
def validador_xml(request):
    """Confere estrutura (esquema da ANS) e hash. O arquivo é lido na memória: não é gravado nem vai para o log."""
    arquivo = request.FILES.get('arquivo')
    if not arquivo:
        return erro('Anexe o XML.')
    if Path(arquivo.name).suffix.lower() != '.xml':
        return erro('Envie um arquivo .xml.')
    if arquivo.size > validador_tiss.TAMANHO_MAXIMO:
        return erro('Arquivo grande demais (máximo 15 MB).')
    return JsonResponse(validador_tiss.validar(arquivo.read(), arquivo.name))


@api('validador', ('POST',))
def validador_guia(request):
    """Dados, procedimentos e despesas de uma guia (pelo número no prestador ou na operadora), para editar."""
    arquivo = request.FILES.get('arquivo')
    if not arquivo: return erro('Anexe o XML.')
    if arquivo.size > validador_tiss.TAMANHO_MAXIMO: return erro('Arquivo grande demais (máximo 15 MB).')
    numero = str(request.POST.get('numero') or '').strip()[:30]
    if not numero: return erro('Informe o número da guia (no prestador ou na operadora).')
    try:
        guias = validador_tiss.detalhar_guia(arquivo.read(), numero)
    except Exception:
        return erro('O XML não abre: corrija a sintaxe antes.')
    if not guias: return erro(f'Não achei a guia {numero} neste lote (procurei no número do prestador e no da operadora).', 404)
    return JsonResponse({'guias': guias})


@api('validador', ('POST',))
def validador_corrigir(request):
    """Aplica as correções feitas na tela, recalcula o hash e valida de novo. Nada é gravado."""
    arquivo = request.FILES.get('arquivo')
    if not arquivo: return erro('Anexe o XML.')
    if arquivo.size > validador_tiss.TAMANHO_MAXIMO: return erro('Arquivo grande demais (máximo 15 MB).')
    try:
        alteracoes = json.loads(request.POST.get('alteracoes') or '[]')
        novo, aplicadas, avisos = validador_tiss.corrigir(arquivo.read(), alteracoes)
    except ValueError as e:
        return erro(str(e))
    return JsonResponse({'xml': base64.b64encode(novo).decode('ascii'), 'aplicadas': aplicadas, 'avisos': avisos,
                         'resultado': validador_tiss.validar(novo, arquivo.name)})


@api('validador', ('POST',))
def validador_converter(request):
    """Passa o lote para outra versão do TISS. Devolve o arquivo e a lista do que muda; nada é gravado."""
    arquivo = request.FILES.get('arquivo')
    if not arquivo: return erro('Anexe o XML.')
    if arquivo.size > validador_tiss.TAMANHO_MAXIMO: return erro('Arquivo grande demais (máximo 15 MB).')
    try:
        escolhas = json.loads(request.POST.get('escolhas') or '{}')
        novo, relato = conversor_tiss.converter(arquivo.read(), str(request.POST.get('para') or ''), escolhas)
    except ValueError as e:
        return erro(str(e))
    return JsonResponse({'xml': base64.b64encode(novo).decode('ascii'), **relato,
                         'resultado': validador_tiss.validar(novo, arquivo.name)})


def filtro_envios(request):
    q, u = request.GET, request.user
    qs = EnvioXml.objects.select_related('convenio', 'responsavel', 'lote', 'lote__faturista')
    if not u.ve_todos:
        qs = qs.filter(responsavel=u)
    elif q.get('responsavel'):
        qs = qs.filter(responsavel_id=q['responsavel'])
    if q.get('convenio'):
        qs = qs.filter(convenio_id=q['convenio'])
    if q.get('situacao') == 'amarrado':
        qs = qs.filter(lote__isnull=False)
    elif q.get('situacao') == 'aguardando':
        qs = qs.filter(lote__isnull=True)
    if para_data(q.get('inicio')):
        qs = qs.filter(data_envio__gte=q['inicio'])
    if para_data(q.get('fim')):
        qs = qs.filter(data_envio__lte=q['fim'])
    if q.get('busca'):
        qs = qs.filter(Q(numero_lote__icontains=q['busca']) | Q(protocolo__icontains=q['busca']))
    return qs



def ler_valor(v):
    """'2.327,79' / '2327.79' / 2327.79 → Decimal; vazio → None."""
    if v in (None, ''):
        return None
    t = str(v).strip()
    if ',' in t:
        t = t.replace('.', '').replace(',', '.')
    try:
        return Decimal(t).quantize(Decimal('0.01'))
    except InvalidOperation:
        raise ValueError('Valor do protocolo inválido.')


@api(None, ('GET', 'POST'))
def envios_xml(request):
    if request.method == 'GET':
        return JsonResponse([envio_json(e, request.user) for e in filtro_envios(request)[:1000]], safe=False)
    d, u = request.dados, request.user
    data_envio = para_data(d.get('dataEnvio'))
    if not data_envio:
        return erro('Informe a data do envio.')
    if d.get('loteId'):
        lote_ = Lote.objects.filter(pk=d['loteId']).select_related('convenio').first()
        if not lote_:
            return erro('Lote não encontrado.', 404)
        numero, conv = lote_.numero_lote, lote_.convenio
    else:
        numero = str(d.get('numeroLote') or '').strip()
        conv = Convenio.objects.filter(pk=d.get('convenioId') or 0).first()
        if not numero or not conv:
            return erro('Informe o número do lote e o convênio.')
        lote_ = Lote.objects.filter(numero_lote=numero, convenio=conv).first()
    if not conv.tem_xml:
        return erro(f'{conv.nome} está marcado como convênio sem XML. Peça à coordenação para mudar.')
    try:
        valor_protocolo = ler_valor(d.get('valorProtocolo'))
    except ValueError as ex:
        return erro(str(ex))
    e = EnvioXml.objects.create(
        numero_lote=numero, convenio=conv, lote=lote_,
        responsavel_id=d.get('responsavelId') if u.ve_todos and d.get('responsavelId') else u.id,
        protocolo=str(d.get('protocolo') or '').strip(), data_envio=data_envio,
        observacao=d.get('observacao') or '', nome_arquivo=nome_seguro(d.get('nomeArquivo')),
        valor_protocolo=valor_protocolo, qtd_guias=int(d['qtdGuias']) if str(d.get('qtdGuias') or '').isdigit() else None)
    if caminho := pegar_pendente(d.get('arquivoId')):
        anexar(e.arquivo, f'xml-{e.id}{caminho.suffix}', caminho)
    diverge = bool(lote_ and valor_protocolo is not None and abs(valor_protocolo - lote_.valor_total) >= Decimal('0.01'))
    return JsonResponse({'id': e.id, 'amarrado': bool(lote_), 'numeroLote': numero, 'divergente': diverge,
                         'faturista': lote_.faturista.nome if diverge else None})


def envio_do_usuario(request, pk):
    e = EnvioXml.objects.filter(pk=pk).first()
    if not e:
        return None, erro('Envio não encontrado.', 404)
    if not request.user.ve_todos and e.responsavel_id != request.user.id:
        return None, erro('Sem acesso.', 403)
    return e, None


@api(None, ('PUT', 'DELETE'))
def envio_xml(request, pk):
    e, resp = envio_do_usuario(request, pk)
    if resp:
        return resp
    if request.method == 'DELETE':
        if e.arquivo:
            e.arquivo.delete(save=False)
        e.delete()
        return JsonResponse({'ok': True})
    d = request.dados
    numero = str(d.get('numeroLote') or e.numero_lote).strip()
    conv = Convenio.objects.filter(pk=d.get('convenioId') or e.convenio_id).first()
    data_envio = para_data(d.get('dataEnvio'))
    if not numero or not conv or not data_envio:
        return erro('Preencha lote, convênio e data do envio.')
    e.numero_lote, e.convenio, e.data_envio = numero, conv, data_envio
    e.protocolo = str(d.get('protocolo') or '').strip()
    if 'valorProtocolo' in d:
        try:
            e.valor_protocolo = ler_valor(d.get('valorProtocolo'))
        except ValueError as ex:
            return erro(str(ex))
    e.observacao = d.get('observacao') or ''
    if 'qtdGuias' in d:
        e.qtd_guias = int(d['qtdGuias']) if str(d.get('qtdGuias') or '').isdigit() and int(d['qtdGuias']) > 0 else None
    e.lote = Lote.objects.filter(numero_lote=numero, convenio=conv).first()  # reamarra se o lote mudou
    e.save()
    return JsonResponse({'ok': True, 'amarrado': bool(e.lote)})


@api()
def envio_arquivo(request, pk):
    e, resp = envio_do_usuario(request, pk)
    if resp:
        return resp
    if not e.arquivo:
        return erro('Envio sem arquivo.', 404)
    return servir_arquivo(e.arquivo, e.nome_arquivo)


@api()
def xml_pendentes(request):
    qs = lotes_sem_xml(request).order_by('data_lancamento', 'id')
    feriados = feriados_do_mes()
    return JsonResponse([{**candidato_json(l, request.user), 'prazo_texto': l.convenio.prazo_texto,
                          'aberto_hoje': aberto_hoje(l.convenio, feriados),
                          'responsavel_xml': l.convenio.responsavel_xml.nome if l.convenio.responsavel_xml else None}
                         for l in qs[:500]], safe=False)


@api()
def xml_resumo(request):
    envios = filtro_envios(request)
    mes = hoje().replace(day=1)
    pend = lotes_sem_xml(request).aggregate(n=Count('id'), valor=Sum('valor_total'))
    return JsonResponse({
        'pendentes': pend['n'], 'pendentesValor': float(pend['valor'] or 0) if request.user.ve_todos else None,
        'enviadosMes': envios.filter(data_envio__gte=mes).count(),
        'aguardandoLote': envios.filter(lote__isnull=True).count(),
    })


# ---------- Relatórios ----------
def agrupador(chave):
    return {
        'dia': F('data_lancamento'), 'mes': TruncMonth('data_lancamento'), 'ano': TruncYear('data_lancamento'),
        'competencia': F('competencia'), 'convenio': F('convenio__nome'), 'faturista': F('faturista__first_name'),
    }.get(chave, TruncMonth('data_lancamento'))


def rotulo(chave, valor):
    if isinstance(valor, date):
        return valor.isoformat()[:7] if chave == 'mes' else valor.isoformat()[:4] if chave == 'ano' else valor.isoformat()
    return valor


def somas(qs):
    return qs.annotate(lotes=Count('id'), guias=Sum('qtd_guias'), valor=Sum('valor_total'))


def linha(chave, r):
    return {'grupo': rotulo(chave, r['grupo']), 'lotes': r['lotes'], 'guias': r['guias'] or 0, 'valor': round(float(r['valor'] or 0), 2)}


def totais(qs):
    t = qs.aggregate(lotes=Count('id'), guias=Sum('qtd_guias'), valor=Sum('valor_total'))
    return {'lotes': t['lotes'], 'guias': t['guias'] or 0, 'valor': round(float(t['valor'] or 0), 2)}


@api()
def relatorios(request):
    por = request.GET.get('por', 'mes')
    qs = filtro_lotes(request)
    linhas = [linha(por, r) for r in somas(qs.values(grupo=agrupador(por)).order_by()).order_by('grupo')]
    if por in ('convenio', 'faturista'):
        linhas.sort(key=lambda r: -r['valor'])
    return JsonResponse({'por': por, 'totais': totais(qs), 'linhas': linhas})


@api('gestao')
def producao(request):
    """Produção de cada faturista por dia, mês ou ano (uma linha por período e pessoa)."""
    por = request.GET.get('por', 'dia')
    qs = filtro_lotes(request).values(grupo=agrupador(por), faturista_nome=F('faturista__first_name'))
    dados = [{**linha(por, r), 'faturista': r['faturista_nome']} for r in somas(qs.order_by())]
    dados.sort(key=lambda r: -r['valor'])
    dados.sort(key=lambda r: r['grupo'], reverse=True)
    return JsonResponse(dados, safe=False)


@api()
def relatorio_csv(request):
    qs = filtro_lotes(request).annotate(tem_envio=com_envio()).order_by('data_lancamento', 'id')
    xml = {'na': 'sem XML', 'enviado': 'enviado', 'pendente': 'pendente'}
    cab = ['Lote', 'Convênio', 'Faturista', 'Competência', 'Data lançamento', 'Guias', 'Valor', 'Status', 'XML', 'Tipo']
    esc = lambda v: '"' + str(v if v is not None else '').replace('"', '""') + '"'
    linhas = [';'.join(map(esc, cab))]
    for l in qs:
        j = lote_json(l)
        linhas.append(';'.join(map(esc, [l.numero_lote, l.convenio.nome, l.faturista.nome, l.competencia,
                                         l.data_lancamento.strftime('%d/%m/%Y'), l.qtd_guias,
                                         f'{l.valor_total:.2f}'.replace('.', ','), l.get_status_display(),
                                         xml[j['xml']], l.tipo])))
    resp = HttpResponse('﻿' + '\r\n'.join(linhas), content_type='text/csv; charset=utf-8')
    resp['Content-Disposition'] = 'attachment; filename="faturale-relatorio.csv"'
    return resp


@api('diretoria')
def painel(request):
    agora = hoje()
    atual = agora.replace(day=1)
    anterior = date(atual.year - (atual.month == 1), (atual.month - 2) % 12 + 1, 1)

    def do_mes(inicio, ate_dia=31):
        qs = Lote.objects.filter(data_lancamento__year=inicio.year, data_lancamento__month=inicio.month,
                                 data_lancamento__day__lte=ate_dia)
        return totais(qs)

    base = Lote.objects.all()
    evolucao = [linha('mes', r) for r in somas(base.values(grupo=TruncMonth('data_lancamento')).order_by())
                .order_by('-grupo')[:12]][::-1]
    convenios_ano = sorted((linha('convenio', r) for r in somas(
        base.filter(data_lancamento__year=agora.year).values(grupo=agrupador('convenio')).order_by())), key=lambda r: -r['valor'])
    equipe = sorted((linha('faturista', r) for r in somas(
        base.filter(data_lancamento__gte=atual).values(grupo=agrupador('faturista')).order_by())), key=lambda r: -r['valor'])
    status = [{'grupo': r['status'], 'lotes': r['n']} for r in base.values('status').annotate(n=Count('id')).order_by('status')]
    pend = Lote.objects.filter(~com_envio(), convenio__tem_xml=True).aggregate(n=Count('id'), valor=Sum('valor_total'))
    return JsonResponse({
        'atual': atual.isoformat()[:7], 'anterior': anterior.isoformat()[:7], 'diaHoje': agora.day,
        'mesAtual': do_mes(atual), 'mesAnterior': do_mes(anterior), 'mesAnteriorAteHoje': do_mes(anterior, agora.day),
        'evolucao': evolucao, 'convenios': convenios_ano, 'equipe': equipe, 'status': status,
        'xmlPendentes': {'lotes': pend['n'], 'valor': float(pend['valor'] or 0)},
    })


# ---------- Calendário de entregas ----------
def entrega_json(e, u):
    c = e.convenio
    meu = u.id in (c.faturista_id, c.responsavel_xml_id)
    return {
        'id': e.id, 'data': iso(e.data), 'convenio_id': c.id, 'convenio': c.nome, 'observacao': e.observacao,
        'concluido': e.concluido, 'concluido_por': e.concluido_por.nome if e.concluido_por else None,
        'faturista_id': c.faturista_id, 'faturista': c.faturista.nome if c.faturista else None,
        'xml_id': c.responsavel_xml_id, 'responsavel_xml': c.responsavel_xml.nome if c.responsavel_xml else None,
        'tem_xml': c.tem_xml, 'meu': meu, 'pode_concluir': meu or u.ve_todos,
    }


def entregas_qs():
    return EntregaCalendario.objects.select_related('convenio', 'convenio__faturista', 'convenio__responsavel_xml', 'concluido_por')


@api(None, ('GET', 'POST'))
def calendario(request):
    u = request.user
    if request.method == 'GET':
        try:
            ano, mes = map(int, (request.GET.get('mes') or hoje().strftime('%Y-%m')).split('-'))
            inicio = date(ano, mes, 1)
        except ValueError:
            return erro('Mês inválido (use AAAA-MM).')
        fim = date(ano + mes // 12, mes % 12 + 1, 1)
        return JsonResponse({
            'mes': inicio.isoformat()[:7], 'hoje': iso(hoje()),
            'entregas': [entrega_json(e, u) for e in entregas_qs().filter(data__gte=inicio, data__lt=fim)],
            'feriados': [{'data': iso(f.data), 'descricao': f.descricao} for f in Feriado.objects.filter(data__gte=inicio, data__lt=fim)],
        })
    if not u.pode('gestao'):
        return erro('Só a supervisão e a coordenação mudam o calendário.', 403)
    d = request.dados
    dia = para_data(d.get('data'))
    c = resolver_convenio(d)
    if not dia or not c:
        return erro('Informe o dia e o convênio.')
    e, criado = EntregaCalendario.objects.get_or_create(data=dia, convenio=c, observacao=str(d.get('observacao') or '').strip()[:80])
    if not criado:
        return erro(f'{c.nome} já está nesse dia.', 409)
    return JsonResponse(entrega_json(entregas_qs().get(pk=e.pk), u))


@api(None, ('PATCH', 'DELETE'))
def entrega(request, pk):
    e = entregas_qs().filter(pk=pk).first()
    if not e:
        return erro('Entrega não encontrada.', 404)
    u = request.user
    if request.method == 'DELETE':
        if not u.pode('gestao'):
            return erro('Só a supervisão e a coordenação mudam o calendário.', 403)
        e.delete()
        return JsonResponse({'ok': True})
    if not entrega_json(e, u)['pode_concluir']:
        return erro('Só quem fatura ou passa o XML desse convênio (ou a gestão) marca como entregue.', 403)
    e.concluido = bool(request.dados.get('concluido'))
    e.concluido_por = u if e.concluido else None
    e.concluido_em = timezone.now() if e.concluido else None
    e.save()
    return JsonResponse(entrega_json(e, u))


@api(None, ('GET',))
def calendario_proximos(request):
    """Próximos 3 dias com entrega, a partir de hoje (regra: entregar ao setor 1 dia antes)."""
    dias = list(EntregaCalendario.objects.filter(data__gte=hoje()).values_list('data', flat=True).distinct().order_by('data')[:3])
    qs = entregas_qs().filter(data__in=dias)
    return JsonResponse({'hoje': iso(hoje()), 'entregas': [entrega_json(e, request.user) for e in qs]})


@api('gestao', ('POST',))
def feriado(request):
    d = request.dados
    dia = para_data(d.get('data'))
    if not dia:
        return erro('Data inválida.')
    if d.get('feriado'):
        Feriado.objects.update_or_create(data=dia, defaults={'descricao': str(d.get('descricao') or 'Feriado')[:80]})
    else:
        Feriado.objects.filter(data=dia).delete()
    return JsonResponse({'ok': True})


# ---------- Alertas (topo de todas as telas) ----------
def dias_abertos_no_mes(c, ano, mes, feriados):
    d = date(ano, mes, 1)
    while d.month == mes:
        if c.aberto_em(d, feriados):
            yield d
        d += timedelta(days=1)


def proximo_dia_util(d, feriados):
    d += timedelta(days=1)
    while d.weekday() >= 5 or d in feriados:
        d += timedelta(days=1)
    return d


DIAS_SEMANA = ['seg', 'ter', 'qua', 'qui', 'sex', 'sáb', 'dom']


@api()
def alertas(request):
    """Último dia do portal (hoje / próximo dia útil) e próximo envio do calendário.
    Faturista: só os convênios dela (fatura ou passa XML). Gestão e coordenação: todos."""
    u, agora = request.user, hoje()
    feriados = feriados_do_mes(agora) | feriados_do_mes(agora.replace(day=28) + timedelta(days=4))
    convs = Convenio.objects.filter(ativo=True).exclude(prazo_tipo='livre')
    if not u.ve_todos:
        convs = convs.filter(Q(faturista=u) | Q(responsavel_xml=u))
    util = proximo_dia_util(agora, feriados)
    hoje_ultimo, logo_ultimo = [], []
    for c in convs:
        abertos = list(dias_abertos_no_mes(c, agora.year, agora.month, feriados))
        if not abertos:
            continue
        ultimo = abertos[-1]
        if ultimo == agora:
            hoje_ultimo.append(c.nome)
        elif agora < ultimo <= util:
            logo_ultimo.append(c.nome)
    lista = []
    if hoje_ultimo:
        lista.append({'nivel': 'urgente', 'titulo': 'Último dia do portal hoje', 'itens': sorted(hoje_ultimo)})
    if logo_ultimo:
        quando = 'amanhã' if util == agora + timedelta(days=1) else f'{DIAS_SEMANA[util.weekday()]} {util:%d/%m}'
        lista.append({'nivel': 'atencao', 'titulo': f'Último dia do portal: {quando}', 'itens': sorted(logo_ultimo)})

    # Próximo envio do calendário ainda não entregue
    ents = EntregaCalendario.objects.select_related('convenio').filter(data__gte=agora, concluido=False)
    if not u.ve_todos:
        ents = ents.filter(Q(convenio__faturista=u) | Q(convenio__responsavel_xml=u))
    primeira = ents.order_by('data').first()
    if primeira:
        dia = primeira.data
        nomes = sorted({e.convenio.nome for e in ents.filter(data=dia)})
        if dia == agora:
            titulo, nivel = 'Envio de hoje (calendário)', 'urgente'
        elif dia == proximo_dia_util(agora, feriados):
            titulo, nivel = f'Próximo envio: {"amanhã" if dia == agora + timedelta(days=1) else f"{DIAS_SEMANA[dia.weekday()]} {dia:%d/%m}"} — entregue hoje ao setor', 'atencao'
        else:
            titulo, nivel = f'Próximo envio: {DIAS_SEMANA[dia.weekday()]} {dia:%d/%m}', 'info'
        lista.append({'nivel': nivel, 'titulo': titulo, 'itens': nomes, 'aba': 'calendario'})
    # Valor do lote diferente do protocolo do convênio: o faturista corrige
    lotes = Lote.objects.filter(envios_xml__valor_protocolo__isnull=False).distinct().select_related('convenio').prefetch_related('envios_xml')
    if not u.ve_todos:
        lotes = lotes.filter(faturista=u)
    itens = [f'lote {l.numero_lote} ({l.convenio.nome}): sistema {moeda_br(l.valor_total)} · convênio {moeda_br(v)}'
             for l in lotes if (v := divergencia(l)) is not None]
    if itens:
        lista.insert(0, {'nivel': 'urgente', 'aba': 'faturamento' if not u.ve_todos else 'gestao',
                         'titulo': 'Valor diferente do protocolo do convênio — corrija o lote' if not u.ve_todos
                         else 'Lotes com valor diferente do protocolo do convênio', 'itens': itens})
    if u.pode('usuarios'):
        novos = list(Usuario.objects.filter(aguardando_liberacao=True).order_by('date_joined').values_list('first_name', flat=True))
        if novos:
            lista.insert(0, {'nivel': 'urgente', 'aba': 'gestao' if u.pode('gestao') else 'usuarios',
                             'titulo': f'{len(novos)} cadastro(s) aguardando liberação', 'itens': novos})
    if u.pode('gestao'):
        abertas = list(DuvidaConvenio.objects.filter(resposta='').select_related('convenio').order_by('id')[:30])
        if abertas:
            lista.insert(0, {'nivel': 'atencao', 'aba': 'convenios', 'titulo': f'{len(abertas)} dúvida(s) sobre convênios para responder',
                             'itens': sorted({d.convenio.nome for d in abertas})})
    from .models import PedidoEdicaoCaixa
    pedidos = PedidoEdicaoCaixa.objects.select_related('caixa', 'usuario')
    if autoriza_edicao_caixa(u):
        pend = [f'caixa {p.caixa.numero:04d} ({p.usuario.nome})' for p in pedidos.filter(situacao='pendente')]
        if pend:
            lista.insert(0, {'nivel': 'atencao', 'aba': 'remessa', 'titulo': f'{len(pend)} pedido(s) para editar caixa', 'itens': pend})
    liberadas = [f'caixa {p.caixa.numero:04d}' for p in pedidos.filter(usuario=u, situacao='autorizado')]
    if liberadas:
        lista.insert(0, {'nivel': 'info', 'aba': 'remessa', 'titulo': 'Edição de caixa autorizada', 'itens': liberadas})
    return JsonResponse({'hoje': iso(agora), 'alertas': lista})


def moeda_br(v):
    return 'R$ ' + f'{v:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


# ---------- Tempo real ----------
@api()
def versao(request):
    """Muda sempre que alguém lança, altera, confere ou apaga lote, envia XML ou marca entrega.
    As telas perguntam isto a cada 10 s e se atualizam quando muda."""
    from django.db.models import Max
    l = Lote.objects.aggregate(n=Count('id'), m=Max('atualizado_em'))
    e = EnvioXml.objects.aggregate(n=Count('id'), m=Max('atualizado_em'))
    c = EntregaCalendario.objects.aggregate(n=Count('id'), m=Max('concluido_em'))
    marca = lambda d: f"{d['n']}-{d['m'].timestamp() if d['m'] else 0}"
    dv = DuvidaConvenio.objects.aggregate(n=Count('id'), r=Count('id', filter=~Q(resposta='')))
    pend = Usuario.objects.filter(aguardando_liberacao=True).count()
    from .models import PedidoEdicaoCaixa
    pc = PedidoEdicaoCaixa.objects.aggregate(n=Count('id'), r=Count('decidido_em'))
    return JsonResponse({'versao': f"{marca(l)}|{marca(e)}|{marca(c)}|{dv['n']}-{dv['r']}|{pend}|{pc['n']}-{pc['r']}"})


# ---------- Mensagens entre a equipe ----------
def mensagem_json(m, u):
    return {'id': m.id, 'autor': m.autor.nome, 'autor_id': m.autor_id, 'minha': m.autor_id == u.id,
            'texto': m.texto, 'criado_em': timezone.localtime(m.criado_em).isoformat(timespec='seconds'),
            'arquivo': {'nome': m.nome_arquivo, 'tamanho': m.tamanho_arquivo} if m.arquivo else None}


# Anexos do chat: tipos de trabalho do dia a dia (nada que rode no navegador, como .html ou .js)
EXTENSOES_CHAT = {'.pdf', '.xml', '.png', '.jpg', '.jpeg', '.xlsx', '.xls', '.csv', '.docx', '.doc', '.txt', '.zip'}


@api()
def mensagem_arquivo(request, pk):
    """Baixa o anexo: só quem participa da conversa (as duas pessoas, ou qualquer um na Equipe toda)."""
    u = request.user
    m = Mensagem.objects.filter(pk=pk).filter(Q(destinatario__isnull=True) | Q(autor=u) | Q(destinatario=u)).first()
    if not m or not m.arquivo:
        return erro('Arquivo não encontrado.', 404)
    return servir_arquivo(m.arquivo, m.nome_arquivo)


def conversa_qs(u, com):
    """'equipe' = conversa de todos; senão o id da outra pessoa."""
    if com == 'equipe':
        return Mensagem.objects.filter(destinatario__isnull=True)
    outro = int(com)
    return Mensagem.objects.filter(Q(autor=u, destinatario_id=outro) | Q(autor_id=outro, destinatario=u))


def nao_lidas(u):
    equipe = Mensagem.objects.filter(destinatario__isnull=True, id__gt=u.equipe_lida_ate).exclude(autor=u).count()
    por_pessoa = dict(Mensagem.objects.filter(destinatario=u, lida_em__isnull=True)
                      .values_list('autor_id').annotate(n=Count('id')))
    return equipe, por_pessoa


@api()
def mensagens_resumo(request):
    """Total de não lidas (para o número vermelho do botão)."""
    u = request.user
    equipe, por_pessoa = nao_lidas(u)
    # Última mensagem que a pessoa ainda não leu (para o aviso do Windows)
    ultima = (Mensagem.objects.select_related('autor')
              .filter(Q(destinatario=u, lida_em__isnull=True) | Q(destinatario__isnull=True, id__gt=u.equipe_lida_ate))
              .exclude(autor=u).order_by('-id').first())
    return JsonResponse({'naoLidas': equipe + sum(por_pessoa.values()),
                         'ultima': {**mensagem_json(ultima, u), 'conversa': 'equipe' if ultima.destinatario_id is None else str(ultima.autor_id),
                                    'equipe': ultima.destinatario_id is None} if ultima else None})


@api()
def mensagens_conversas(request):
    u = request.user
    equipe, por_pessoa = nao_lidas(u)
    ultima = lambda qs: (lambda m: mensagem_json(m, u) if m else None)(qs.select_related('autor').order_by('-id').first())
    lista = [{'chave': 'equipe', 'nome': 'Equipe toda', 'naoLidas': equipe, 'ultima': ultima(conversa_qs(u, 'equipe'))}]
    # Só aparece no chat quem já entrou no sistema pelo menos uma vez
    for p in Usuario.objects.filter(is_active=True, last_login__isnull=False).exclude(id=u.id).order_by('first_name'):
        lista.append({'chave': str(p.id), 'nome': p.nome, 'perfil': p.perfil, 'naoLidas': por_pessoa.get(p.id, 0),
                      'ultima': ultima(conversa_qs(u, str(p.id)))})
    # Equipe toda primeiro; depois quem tem mensagem mais recente
    lista[1:] = sorted(lista[1:], key=lambda c: (c['ultima'] or {}).get('id', 0), reverse=True)
    return JsonResponse(lista, safe=False)


@api(None, ('GET', 'POST'))
def mensagens(request):
    u, com = request.user, (request.GET.get('com') or request.dados.get('com') or request.POST.get('com') or 'equipe')
    if com != 'equipe' and not (str(com).isdigit() and Usuario.objects.filter(id=int(com), is_active=True).exclude(id=u.id).exists()):
        return erro('Conversa não encontrada.', 404)
    if request.method == 'POST':
        texto = str(request.dados.get('texto') or request.POST.get('texto') or '').strip()
        anexo = request.FILES.get('arquivo')
        if not texto and not anexo:
            return erro('Escreva a mensagem.')
        m = Mensagem(autor=u, destinatario=None if com == 'equipe' else Usuario.objects.get(id=int(com)), texto=texto[:2000])
        if anexo:
            ext = Path(anexo.name).suffix.lower()
            if ext not in EXTENSOES_CHAT:
                return erro('Tipo de arquivo não aceito. Envie PDF, XML, imagem, planilha, Word, CSV, TXT ou ZIP.')
            if anexo.size > 20 * 1024 * 1024:
                return erro('Arquivo grande demais (máximo 20 MB).')
            m.nome_arquivo, m.tamanho_arquivo = nome_seguro(anexo.name), anexo.size
            m.arquivo.save(f'msg{ext}', anexo, save=False)
        m.save()
        return JsonResponse(mensagem_json(m, u))
    qs = conversa_qs(u, com).select_related('autor')
    depois = request.GET.get('depois')
    lista = list(qs.filter(id__gt=int(depois)) if str(depois or '').isdigit() else qs.order_by('-id')[:100])
    lista.sort(key=lambda m: m.id)
    # Ao abrir a conversa, marca como lida
    if com == 'equipe':
        ultimo = qs.order_by('-id').values_list('id', flat=True).first() or 0
        if ultimo > u.equipe_lida_ate:
            Usuario.objects.filter(id=u.id).update(equipe_lida_ate=ultimo)
    else:
        Mensagem.objects.filter(autor_id=int(com), destinatario=u, lida_em__isnull=True).update(lida_em=timezone.now())
    return JsonResponse([mensagem_json(m, u) for m in lista], safe=False)


# ---------- Minha produção (faturista vê rapidamente o que produziu) ----------
@api()
def minha_producao(request):
    """Produção da pessoa no período que ela escolher (padrão: mês atual).
    Fatura: lotes lançados na produção dela. XML: lotes que ela anexou na aba XML."""
    u, agora = request.user, hoje()
    inicio = para_data(request.GET.get('inicio'))
    fim = para_data(request.GET.get('fim')) or agora
    lotes_qs = Lote.objects.filter(faturista=u, data_lancamento__lte=fim).select_related('convenio')
    envios_qs = EnvioXml.objects.filter(responsavel=u, data_envio__lte=fim).select_related('convenio', 'lote')
    if inicio:
        lotes_qs = lotes_qs.filter(data_lancamento__gte=inicio)
        envios_qs = envios_qs.filter(data_envio__gte=inicio)
    lotes = list(lotes_qs.order_by('-data_lancamento', '-id'))
    envios = list(envios_qs.order_by('-data_envio', '-id'))
    valor_envio = lambda e: float(e.lote.valor_total) if e.lote else float(e.valor_protocolo or 0)
    guias_envio = lambda e: e.lote.qtd_guias if e.lote else (e.qtd_guias or 0)

    # Gráfico: por dia até ~2 meses; acima disso, por mês
    primeiro = inicio or min([l.data_lancamento for l in lotes] + [e.data_envio for e in envios] + [fim])
    por_mes = (fim - primeiro).days > 62
    chave = (lambda d: d.isoformat()[:7]) if por_mes else (lambda d: d.isoformat())
    serie = {}
    d = primeiro.replace(day=1) if por_mes else primeiro
    while d <= fim:
        serie[chave(d)] = {'periodo': chave(d), 'lotes': 0.0, 'lotesQtd': 0, 'xmls': 0}
        d = (d.replace(day=28) + timedelta(days=4)).replace(day=1) if por_mes else d + timedelta(days=1)
    for l in lotes:
        g = serie.setdefault(chave(l.data_lancamento), {'periodo': chave(l.data_lancamento), 'lotes': 0.0, 'lotesQtd': 0, 'xmls': 0})
        g['lotes'] = round(g['lotes'] + float(l.valor_total), 2)
        g['lotesQtd'] += 1
    for e in envios:
        g = serie.setdefault(chave(e.data_envio), {'periodo': chave(e.data_envio), 'lotes': 0.0, 'lotesQtd': 0, 'xmls': 0})
        g['xmls'] += 1

    def por_convenio(itens, nome, valor):
        grupos = {}
        for i in itens:
            g = grupos.setdefault(nome(i), {'grupo': nome(i), 'qtd': 0, 'valor': 0.0})
            g['qtd'] += 1
            g['valor'] = round(g['valor'] + valor(i), 2)
        return sorted(grupos.values(), key=lambda g: -g['valor'])

    return JsonResponse({
        'fatura': u.faz_faturamento, 'xml': u.faz_xml, 'hoje': iso(agora), 'inicio': iso(inicio), 'fim': iso(fim),
        'porMes': por_mes,
        'lotes': {'qtd': len(lotes), 'guias': sum(l.qtd_guias for l in lotes), 'valor': round(sum(float(l.valor_total) for l in lotes), 2)},
        'xmls': {'qtd': len(envios), 'guias': sum(guias_envio(e) for e in envios), 'valor': round(sum(valor_envio(e) for e in envios), 2)},
        'serie': [serie[k] for k in sorted(serie)],
        'convenios': por_convenio(lotes, lambda l: l.convenio.nome, lambda l: float(l.valor_total)),
        'conveniosXml': por_convenio(envios, lambda e: e.convenio.nome, valor_envio),
        'listaLotes': [{'numero_lote': l.numero_lote, 'convenio': l.convenio.nome, 'data': iso(l.data_lancamento),
                        'guias': l.qtd_guias, 'valor': float(l.valor_total), 'status': l.status} for l in lotes[:100]],
        'listaXmls': [{'numero_lote': e.numero_lote, 'convenio': e.convenio.nome, 'data': iso(e.data_envio),
                       'guias': guias_envio(e), 'valor': valor_envio(e), 'amarrado': bool(e.lote)} for e in envios[:100]],
    })

# ---------- Consulta sem login ("Todos", na entrada do portal) ----------
# Só leitura: convênios (particularidades, prazos, responsáveis) e calendário de entregas.
# Nada de produção, valores, lotes ou mensagens.
def _so_get(fn):
    @wraps(fn)
    def inner(request, *a, **kw):
        if request.method != 'GET':
            return erro('Só consulta.', 405)
        return fn(request, *a, **kw)
    return inner


@_so_get
def publico_convenios(request):
    qs = sorted(Convenio.objects.filter(ativo=True).select_related('faturista', 'responsavel_xml')
                .annotate(n_duvidas_abertas=Count('duvidas', filter=Q(duvidas__resposta='')), n_duvidas=Count('duvidas'))
                    .prefetch_related('duvidas', 'passos'),
                key=lambda c: normalizar(c.nome))
    feriados = feriados_do_mes()
    return JsonResponse([sem_pessoas(convenio_json(c, feriados)) for c in qs], safe=False)


def sem_pessoas(d):
    """Consulta sem login não mostra quem da equipe cuida de cada convênio (LGPD: necessidade)."""
    for k in ('faturista', 'faturista_id', 'xml_id', 'responsavel_xml', 'concluido_por'):
        if k in d:
            d[k] = None
    if 'pop' in d:  # POP é procedimento interno da remessa
        d['pop'] = ''
        d['pop_passos'] = []
    return d


@_so_get
def publico_pessoas(request):
    return JsonResponse([], safe=False)  # a consulta sem login não lista a equipe


def _entrega_publica(e):
    c = e.convenio
    return {'id': e.id, 'data': iso(e.data), 'convenio_id': c.id, 'convenio': c.nome, 'observacao': e.observacao,
            'concluido': e.concluido, 'concluido_por': None,
            'faturista_id': None, 'faturista': None, 'xml_id': None, 'responsavel_xml': None,
            'tem_xml': c.tem_xml, 'meu': False, 'pode_concluir': False}


@_so_get
def publico_calendario(request):
    try:
        ano, mes = map(int, (request.GET.get('mes') or hoje().strftime('%Y-%m')).split('-'))
        inicio = date(ano, mes, 1)
    except ValueError:
        return erro('Mês inválido (use AAAA-MM).')
    fim = date(ano + mes // 12, mes % 12 + 1, 1)
    return JsonResponse({
        'mes': inicio.isoformat()[:7], 'hoje': iso(hoje()),
        'entregas': [_entrega_publica(e) for e in entregas_qs().filter(data__gte=inicio, data__lt=fim)],
        'feriados': [{'data': iso(f.data), 'descricao': f.descricao} for f in Feriado.objects.filter(data__gte=inicio, data__lt=fim)],
    })


@_so_get
def publico_calendario_proximos(request):
    dias = list(EntregaCalendario.objects.filter(data__gte=hoje()).values_list('data', flat=True).distinct().order_by('data')[:3])
    return JsonResponse({'hoje': iso(hoje()), 'entregas': [_entrega_publica(e) for e in entregas_qs().filter(data__in=dias)]})


# ---------- Dúvidas sobre convênios ----------
def duvida_json(d):
    return {'id': d.id, 'convenio_id': d.convenio_id, 'convenio': d.convenio.nome, 'texto': d.texto,
            'autor': d.autor.nome if d.autor else (d.autor_nome or 'Consulta sem login'),
            'criado_em': timezone.localtime(d.criado_em).isoformat(timespec='minutes'),
            'resposta': d.resposta, 'respondida_por': d.respondida_por.nome if d.respondida_por else None,
            'respondida_em': timezone.localtime(d.respondida_em).isoformat(timespec='minutes') if d.respondida_em else None}


def duvida_publica(d):
    """Na consulta sem login, dúvidas e respostas aparecem sem o nome de quem perguntou ou respondeu."""
    j = duvida_json(d)
    j['autor'] = 'Equipe Faturale' if d.autor_id else 'Consulta sem login'
    j['respondida_por'] = 'Equipe Faturale' if d.respondida_por_id else None
    return j


def _duvidas_qs():
    return DuvidaConvenio.objects.select_related('convenio', 'autor', 'respondida_por')


def _criar_duvida(request, autor):
    d = request.dados if hasattr(request, 'dados') else json.loads(request.body or '{}')
    c = Convenio.objects.filter(pk=d.get('convenioId') or 0).first()
    texto = str(d.get('texto') or '').strip()
    if not c or not texto:
        return erro('Escolha o convênio e escreva a dúvida.')
    nome = '' if autor else str(d.get('nome') or '').strip()[:80]
    if not autor and not nome:
        return erro('Informe o seu nome.')
    duv = DuvidaConvenio.objects.create(convenio=c, autor=autor, autor_nome=nome, texto=texto[:2000])
    return JsonResponse(duvida_json(_duvidas_qs().get(pk=duv.pk)))


@api(None, ('GET', 'POST'))
def duvidas(request):
    """GET ?convenio=ID: dúvidas daquele convênio (todos veem, como perguntas e respostas).
    GET ?abertas=1: as que ainda não têm resposta (supervisão, coordenação e diretoria)."""
    if request.method == 'POST':
        return _criar_duvida(request, request.user)
    qs = _duvidas_qs()
    if request.GET.get('abertas'):
        if not request.user.pode('gestao'):
            return erro('Sem acesso.', 403)
        qs = qs.filter(resposta='').order_by('id')
    elif request.GET.get('convenio'):
        qs = qs.filter(convenio_id=request.GET['convenio'])
    else:
        return erro('Informe o convênio.')
    return JsonResponse([duvida_json(d) for d in qs[:200]], safe=False)


@api('gestao', ('PATCH', 'DELETE'))
def duvida(request, pk):
    d = _duvidas_qs().filter(pk=pk).first()
    if not d:
        return erro('Dúvida não encontrada.', 404)
    if request.method == 'DELETE':
        d.delete()
        return JsonResponse({'ok': True})
    resposta = str(request.dados.get('resposta') or '').strip()
    if not resposta:
        return erro('Escreva a resposta.')
    d.resposta, d.respondida_por, d.respondida_em = resposta[:4000], request.user, timezone.now()
    d.save()
    return JsonResponse(duvida_json(d))


def publico_duvidas(request):
    """Consulta sem login: vê as dúvidas de um convênio e pode mandar uma (com o nome)."""
    if request.method == 'POST':
        return _criar_duvida(request, None)
    if request.method != 'GET' or not request.GET.get('convenio'):
        return erro('Informe o convênio.')
    return JsonResponse([duvida_publica(d) for d in _duvidas_qs().filter(convenio_id=request.GET['convenio'])[:200]], safe=False)


# ---------- Relatórios: produção de cada pessoa (inclusive quem ainda não produziu) ----------
@api('gestao')
def producao_equipe(request):
    inicio, fim = para_data(request.GET.get('inicio')), para_data(request.GET.get('fim'))
    lotes = Lote.objects.all()
    envios = EnvioXml.objects.select_related('lote')
    if inicio:
        lotes, envios = lotes.filter(data_lancamento__gte=inicio), envios.filter(data_envio__gte=inicio)
    if fim:
        lotes, envios = lotes.filter(data_lancamento__lte=fim), envios.filter(data_envio__lte=fim)
    fat = {r['faturista_id']: r for r in lotes.values('faturista_id').annotate(lotes=Count('id'), guias=Sum('qtd_guias'), valor=Sum('valor_total'))}
    xml = {}
    for e in envios:
        x = xml.setdefault(e.responsavel_id, {'lotes': 0, 'guias': 0, 'valor': 0.0})
        x['lotes'] += 1
        x['guias'] += e.lote.qtd_guias if e.lote else (e.qtd_guias or 0)
        x['valor'] += float(e.lote.valor_total) if e.lote else float(e.valor_protocolo or 0)
    linhas = []
    for u in Usuario.objects.filter(is_active=True).order_by('first_name'):
        f, x = fat.get(u.id), xml.get(u.id)
        if u.perfil not in Usuario.SO_A_PROPRIA and not f and not x:
            continue  # gestão só aparece se tiver produção
        linhas.append({
            'id': u.id, 'nome': u.nome, 'funcao': u.funcao if u.perfil in Usuario.SO_A_PROPRIA else None,
            'fatura': {'lotes': f['lotes'], 'guias': f['guias'] or 0, 'valor': round(float(f['valor'] or 0), 2)} if f else {'lotes': 0, 'guias': 0, 'valor': 0},
            'xml': {'lotes': x['lotes'], 'guias': x['guias'], 'valor': round(x['valor'], 2)} if x else {'lotes': 0, 'guias': 0, 'valor': 0},
        })
    linhas.sort(key=lambda r: -(r['fatura']['valor'] + r['xml']['valor']))
    return JsonResponse(linhas, safe=False)



# ---------- Regras dos convênios (por unidade) ----------
EDITAM_REGRAS = ('coordenadora', 'supervisora', 'diretor', 'ti')
TIPOS_IMAGEM = {'.png', '.jpg', '.jpeg'}


def regra_json(r):
    return {'id': r.id, 'convenio_id': r.convenio_id, 'convenio': r.convenio.nome, 'unidade': r.unidade,
            'titulo': r.titulo, 'codigo_envio': r.codigo_envio, 'descricao': r.descricao, 'composicao': r.composicao,
            'codigo_autorizacao': r.codigo_autorizacao, 'precisa_autorizacao': r.precisa_autorizacao,
            'observacao': r.observacao, 'imagem': bool(r.imagem),
            'atualizado_em': r.atualizado_em.isoformat() if r.atualizado_em else None,
            'atualizado_por': r.atualizado_por.nome if r.atualizado_por else None}


def aplicar_regra(r, d, arquivo, u):
    """Campos vindos do formulário (multipart). Imagem: só PNG/JPG até 5 MB."""
    conv = Convenio.objects.filter(pk=d.get('convenioId') or r.convenio_id).first()
    if not conv:
        raise ValueError('Escolha o convênio.')
    r.convenio = conv
    corta = lambda k, n: str(d.get(k) or '').strip()[:n]
    r.unidade, r.titulo = corta('unidade', 80), corta('titulo', 120)
    r.codigo_envio, r.codigo_autorizacao = corta('codigoEnvio', 40), corta('codigoAutorizacao', 40)
    r.descricao, r.composicao, r.observacao = corta('descricao', 4000), corta('composicao', 4000), corta('observacao', 4000)
    r.precisa_autorizacao = {'sim': True, 'nao': False}.get(str(d.get('precisaAutorizacao') or ''))
    if not (r.titulo or r.codigo_envio or r.descricao or r.composicao or r.codigo_autorizacao or r.observacao or arquivo or r.imagem):
        raise ValueError('Preencha pelo menos uma informação da regra.')
    r.atualizado_por = u
    if d.get('tirarImagem') == '1' and r.imagem:
        r.imagem.delete(save=False)
    if arquivo:
        ext = Path(arquivo.name).suffix.lower()
        if ext not in TIPOS_IMAGEM or arquivo.size > 5 * 1024 * 1024:
            raise ValueError('Imagem: envie PNG ou JPG de até 5 MB.')
        if r.imagem:
            r.imagem.delete(save=False)
        r.imagem.save(f'regra-{conv.id}{ext}', arquivo, save=False)


@api('regras', ('GET', 'POST'))
def regras(request):
    if request.method == 'GET':
        q = request.GET
        qs = RegraConvenio.objects.select_related('convenio', 'atualizado_por')
        if q.get('convenio'):
            qs = qs.filter(convenio_id=q['convenio']) if str(q['convenio']).isdigit() else qs.filter(convenio__nome__iexact=q['convenio'].strip())
        if q.get('unidade'):
            qs = qs.filter(Q(unidade='') | Q(unidade__iexact=q['unidade'].strip()))
        return JsonResponse([regra_json(r) for r in qs[:300]], safe=False)
    if request.user.perfil not in EDITAM_REGRAS:
        return erro('Só TI, coordenação, supervisão ou diretoria editam as regras.', 403)
    r = RegraConvenio()
    try:
        aplicar_regra(r, request.POST, request.FILES.get('imagem'), request.user)
    except ValueError as e:
        return erro(str(e))
    r.save()
    return JsonResponse(regra_json(r))


@api('regras', ('POST', 'DELETE'))
def regra(request, pk):
    """POST = salvar alterações (multipart, por causa da imagem); DELETE = apagar."""
    r = RegraConvenio.objects.select_related('convenio').filter(pk=pk).first()
    if not r:
        return erro('Regra não encontrada.', 404)
    if request.user.perfil not in EDITAM_REGRAS:
        return erro('Só TI, coordenação, supervisão ou diretoria editam as regras.', 403)
    if request.method == 'DELETE':
        if r.imagem:
            r.imagem.delete(save=False)
        r.delete()
        return JsonResponse({'ok': True})
    try:
        aplicar_regra(r, request.POST, request.FILES.get('imagem'), request.user)
    except ValueError as e:
        return erro(str(e))
    r.save()
    return JsonResponse(regra_json(r))


@api('regras')
def regra_imagem(request, pk):
    r = RegraConvenio.objects.filter(pk=pk).first()
    if not r or not r.imagem:
        return erro('Sem imagem.', 404)
    return servir_arquivo(r.imagem, f'regra-{r.id}')



# ---------- Planilha de pacotes ("POP convênios.xlsx") ----------
# Resumo (dentro/fora do pacote de consulta) + cruzamento → regra "Pacote de consulta" de cada convênio.
# Pacotes de cirurgia (só HOB) → tabela PacoteCirurgia, trocada inteira a cada importação.
def _planilha_pacotes(request):
    from .pacotes import ler_planilha
    f = request.FILES.get('arquivo')
    if not f or not f.name.lower().endswith('.xlsx'):
        raise ValueError('Envie a planilha .xlsx.')
    if f.size > 15 * 1024 * 1024:
        raise ValueError('Planilha muito grande (máximo 15 MB).')
    return f.name[:200], ler_planilha(f.read())


@api('regras', ('POST',))
def pacotes_ler(request):
    from .pacotes import casar_nomes, nomes_da_planilha
    if request.user.perfil not in EDITAM_REGRAS:
        return erro('Só TI, coordenação, supervisão ou diretoria importam a planilha.', 403)
    try:
        nome, d = _planilha_pacotes(request)
    except ValueError as e:
        return erro(str(e))
    convs = list(Convenio.objects.filter(ativo=True).values_list('id', 'nome'))
    return JsonResponse({'arquivo': nome, 'nomes': casar_nomes(nomes_da_planilha(d), convs),
                         'totais': {'resumo': len(d['resumo']), 'cruzamento': len(d['cruzamento']), 'pacotes': len(d['pacotes'])}})


@api('regras', ('POST',))
def pacotes_gravar(request):
    from .pacotes import TITULO_REGRA, texto_regra
    u = request.user
    if u.perfil not in EDITAM_REGRAS:
        return erro('Só TI, coordenação, supervisão ou diretoria importam a planilha.', 403)
    try:
        nome, d = _planilha_pacotes(request)
        mapa = json.loads(request.POST.get('mapa') or '{}')
    except ValueError as e:
        return erro(str(e) if not isinstance(e, json.JSONDecodeError) else 'Conferência inválida.')
    validos = set(Convenio.objects.values_list('id', flat=True))
    ids = {str(k): [int(i) for i in v if str(i).isdigit() and int(i) in validos] for k, v in mapa.items() if isinstance(v, list)}
    por_conv = {}
    for r in d['resumo']:
        for cid in ids.get(r['nome'], []):
            x = por_conv.setdefault(cid, {'dentro': [], 'fora': [], 'cruz': []})
            x['dentro'] += [t for t in r['dentro'] if t not in x['dentro']]
            x['fora'] += [t for t in r['fora'] if t not in x['fora']]
    for n, itens in d['cruzamento'].items():
        for cid in ids.get(n, []):
            x = por_conv.setdefault(cid, {'dentro': [], 'fora': [], 'cruz': []})
            x['cruz'] += [c for c in itens if c not in x['cruz']]
    with transaction.atomic():
        regras = 0
        for cid, x in por_conv.items():
            campos = texto_regra({'dentro': x['dentro'], 'fora': x['fora']}, x['cruz'])
            r = RegraConvenio.objects.filter(convenio_id=cid, unidade='', titulo=TITULO_REGRA).first() or \
                RegraConvenio(convenio_id=cid, unidade='', titulo=TITULO_REGRA)
            r.composicao, r.observacao, r.descricao, r.atualizado_por = campos['composicao'], campos['observacao'], campos['descricao'], u
            r.save()
            regras += 1
        PacoteCirurgia.objects.all().delete()
        novos = []
        for p in d['pacotes']:
            alvo = ids.get(p['convenio'], [])
            novos.append(PacoteCirurgia(convenio_id=alvo[0] if alvo else None, convenio_nome=p['convenio'][:120],
                                        numero=p['numero'][:30], codigo=p['codigo'][:30], procedimento=p['procedimento'][:300],
                                        itens_incluidos=p['itens_incluidos'], categorias_incluidas=p['categorias_incluidas'],
                                        itens_excluidos=p['itens_excluidos'], categorias_excluidas=p['categorias_excluidas'],
                                        unidade=p['unidade'][:120]))
        PacoteCirurgia.objects.bulk_create(novos, batch_size=500)
        resumo = {'regras': regras, 'pacotes': len(novos), 'pacotesComConvenio': sum(1 for n in novos if n.convenio_id)}
        ImportacaoPacotes.objects.create(arquivo=nome, importado_por=u, resumo=resumo)
    return JsonResponse(resumo)


def pacote_json(p):
    return {'id': p.id, 'convenio': p.convenio.nome if p.convenio else p.convenio_nome, 'convenioPlanilha': p.convenio_nome,
            'numero': p.numero, 'codigo': p.codigo, 'procedimento': p.procedimento,
            'itensIncluidos': p.itens_incluidos, 'categoriasIncluidas': p.categorias_incluidas,
            'itensExcluidos': p.itens_excluidos, 'categoriasExcluidas': p.categorias_excluidas, 'unidade': p.unidade}


@api('regras')
def pacotes_cirurgia(request):
    q = request.GET
    qs = PacoteCirurgia.objects.select_related('convenio')
    conv = str(q.get('convenio') or '').strip()
    if conv:
        qs = qs.filter(convenio_id=conv) if conv.isdigit() else qs.filter(Q(convenio__nome__iexact=conv) | Q(convenio_nome__iexact=conv))
    busca = str(q.get('busca') or '').strip()[:80]
    if busca:
        qs = qs.filter(Q(procedimento__icontains=busca) | Q(codigo__startswith=busca) | Q(numero=busca))
    if q.get('unidade'):
        qs = qs.filter(unidade=q['unidade'])
    ultima = ImportacaoPacotes.objects.select_related('importado_por').first()
    info = {'importadoEm': iso(ultima.importado_em), 'arquivo': ultima.arquivo,
            'importadoPor': ultima.importado_por.nome if ultima.importado_por else None} if ultima else None
    if not conv and len(busca) < 3:
        return JsonResponse({'total': PacoteCirurgia.objects.count(), 'itens': [], 'unidades': [], 'importacao': info})
    unidades = sorted(set(qs.values_list('unidade', flat=True)))
    return JsonResponse({'total': qs.count(), 'itens': [pacote_json(p) for p in qs[:200]], 'unidades': unidades, 'importacao': info})



# ---------- LGPD: Meus dados e pedidos do titular ----------
def _confere_senha(request, u):
    """Antes de baixar dados ou registrar pedido, a pessoa digita a senha de novo (confirma que é ela)."""
    k = f'meusdados-user:{u.id}'
    if excedeu(k, 5):
        return erro('Muitas tentativas. Espere 15 minutos e tente de novo.', 429)
    if not u.check_password(str(request.dados.get('senha') or '')):
        contar(k, 900)
        log.warning('meus dados: senha errada usuario_id=%s', u.id)
        return erro('A senha não confere.', 403)
    zerar(k)
    return None


def _dt(x):
    return timezone.localtime(x).isoformat(timespec='minutes') if x else None


def solicitacao_json(s, com_titular=False):
    j = {'id': s.id, 'tipo': s.tipo, 'tipo_nome': s.get_tipo_display(), 'descricao': s.descricao,
         'situacao': s.situacao, 'situacao_nome': s.get_situacao_display(), 'resposta': s.resposta,
         'criada_em': _dt(s.criada_em), 'respondida_em': _dt(s.respondida_em)}
    if com_titular:
        j['titular'] = s.usuario.nome if s.usuario else '(conta removida)'
        j['titular_id'] = s.usuario_id
        j['titular_login'] = s.usuario.username if s.usuario else ''
        j['titular_anonimizado'] = bool(s.usuario and s.usuario.username.startswith('removido.'))
    return j


def meus_dados_json(u):
    return {
        'conta': {'nome': u.nome, 'usuario': u.username, 'email': u.email,
                  'perfil': 'Faturista / Dev' if u.perfil == 'ti' else u.get_perfil_display(),
                  'funcao': u.get_funcao_display(), 'cadastro_em': _dt(u.date_joined), 'ultimo_acesso': _dt(u.last_login)},
        'contagem': {'lotes': Lote.objects.filter(faturista=u).count(),
                     'envios_xml': EnvioXml.objects.filter(responsavel=u).count(),
                     'mensagens_enviadas': Mensagem.objects.filter(autor=u).count(),
                     'duvidas': DuvidaConvenio.objects.filter(autor=u).count()},
        'solicitacoes': [solicitacao_json(s) for s in SolicitacaoTitular.objects.filter(usuario=u)[:50]],
        'tipos': [{'valor': k, 'nome': n} for k, n in SolicitacaoTitular.Tipo.choices],
    }


@api(None, ('GET', 'POST'))
def meus_dados(request):
    """GET: o que o sistema guarda sobre a pessoa. POST: corrige nome e e-mail (o usuário de login não muda)."""
    u = request.user
    if request.method == 'POST':
        d = request.dados
        nome = ' '.join(str(d.get('nome') or '').split())[:80]
        email = str(d.get('email') or '').strip()[:120]
        if len(partes_do_nome(nome)) < 2:
            return erro('Escreva nome e sobrenome.')
        if email and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            return erro('E-mail inválido.')
        u.first_name, u.email = nome, email
        u.save(update_fields=['first_name', 'email'])
        log.info('meus dados corrigidos usuario_id=%s', u.id)
    return JsonResponse(meus_dados_json(u))


@api(None, ('POST',))
def meus_dados_exportar(request):
    """Portabilidade/acesso: baixa em JSON os dados da própria pessoa (não traz arquivos nem dados de colegas)."""
    u = request.user
    if (r := _confere_senha(request, u)):
        return r
    campos_lote = ['numero_lote', 'convenio__nome', 'competencia', 'qtd_guias', 'valor_total', 'unidade', 'prestador',
                   'status', 'data_lancamento', 'criado_em']
    dados = {
        'gerado_em': _dt(timezone.now()),
        'sistema': 'Faturale',
        'conta': meus_dados_json(u)['conta'],
        'lotes_lancados': list(Lote.objects.filter(faturista=u, demo=False).values(*campos_lote)),
        'envios_xml': list(EnvioXml.objects.filter(responsavel=u, demo=False).values(
            'numero_lote', 'convenio__nome', 'protocolo', 'data_envio', 'qtd_guias', 'valor_protocolo', 'nome_arquivo', 'criado_em')),
        'mensagens_enviadas': [{'para': m.destinatario.nome if m.destinatario else 'Equipe toda', 'texto': m.texto,
                                'anexo': m.nome_arquivo or None, 'em': _dt(m.criado_em)}
                               for m in Mensagem.objects.filter(autor=u).select_related('destinatario')],
        'duvidas': list(DuvidaConvenio.objects.filter(autor=u).values('convenio__nome', 'texto', 'criado_em', 'resposta')),
        'pedidos_lgpd': [solicitacao_json(s) for s in SolicitacaoTitular.objects.filter(usuario=u)],
    }
    log.info('meus dados exportados usuario_id=%s', u.id)
    r = HttpResponse(json.dumps(dados, cls=DjangoJSONEncoder, ensure_ascii=False, indent=2),
                     content_type='application/json; charset=utf-8')
    r['Content-Disposition'] = f'attachment; filename="meus-dados-faturale-{u.username}.json"'
    return r


@api(None, ('GET', 'POST'))
def solicitacoes(request):
    """GET: o TI vê todos os pedidos; os demais veem os seus. POST: a pessoa registra um pedido (com a senha)."""
    u = request.user
    if request.method == 'POST':
        if (r := _confere_senha(request, u)):
            return r
        tipo = str(request.dados.get('tipo') or '')
        if tipo not in SolicitacaoTitular.Tipo.values:
            return erro('Escolha o tipo de pedido.')
        s = SolicitacaoTitular.objects.create(usuario=u, tipo=tipo, descricao=str(request.dados.get('descricao') or '').strip()[:2000])
        log.info('pedido LGPD registrado id=%s tipo=%s', s.id, tipo)  # sem o texto do pedido
        return JsonResponse(solicitacao_json(s))
    if u.perfil == 'ti':
        return JsonResponse([solicitacao_json(s, True) for s in SolicitacaoTitular.objects.select_related('usuario')[:300]], safe=False)
    return JsonResponse([solicitacao_json(s) for s in SolicitacaoTitular.objects.filter(usuario=u)], safe=False)


@api(None, ('POST',))
def solicitacao(request, pk):
    """O TI responde o pedido (situação + resposta)."""
    if request.user.perfil != 'ti':
        return erro('Só o TI responde pedidos de privacidade.', 403)
    s = SolicitacaoTitular.objects.filter(pk=pk).first()
    if not s:
        return erro('Pedido não encontrado.', 404)
    situacao = str(request.dados.get('situacao') or '')
    if situacao not in SolicitacaoTitular.Situacao.values:
        return erro('Situação inválida.')
    resposta = str(request.dados.get('resposta') or '').strip()[:4000]
    if situacao in ('atendida', 'recusada') and not resposta:
        return erro('Escreva a resposta para a pessoa (e o motivo, se não foi atendido).')
    s.situacao, s.resposta = situacao, resposta
    if situacao in ('atendida', 'recusada'):
        s.respondida_em, s.respondida_por = timezone.now(), request.user
    s.save()
    log.info('pedido LGPD respondido id=%s situacao=%s', s.id, situacao)
    return JsonResponse(solicitacao_json(s, True))


def anonimizar_usuario(alvo):
    """Tira os dados pessoais da conta e mantém a produção (lotes, envios) para a conferência do faturamento.
    Irreversível. A conta fica desativada e sem senha."""
    alvo.username = f'removido.{alvo.id}'
    alvo.first_name, alvo.last_name, alvo.email = f'Pessoa removida {alvo.id}', '', ''
    alvo.set_unusable_password()
    alvo.is_active, alvo.aguardando_liberacao, alvo.reivindica = False, False, None
    alvo.save()
    DuvidaConvenio.objects.filter(autor=alvo).update(autor_nome='')


@api(None, ('POST',))
def usuario_anonimizar(request, pk):
    """Só o TI. Exige digitar ANONIMIZAR. Não apaga a produção nem as mensagens (podem ser necessárias à empresa)."""
    if request.user.perfil != 'ti':
        return erro('Só o TI anonimiza contas.', 403)
    if str(request.dados.get('confirmacao') or '') != 'ANONIMIZAR':
        return erro('Digite ANONIMIZAR para confirmar.')
    alvo = Usuario.objects.filter(pk=pk).first()
    if not alvo:
        return erro('Usuário não encontrado.', 404)
    if alvo.id == request.user.id:
        return erro('Você não pode anonimizar a própria conta.')
    if alvo.username.startswith('removido.'):
        return erro('Essa conta já foi anonimizada.')
    if alvo.perfil == 'ti':
        return erro('Essa conta não pode ser alterada.', 403)
    anonimizar_usuario(alvo)
    log.info('conta anonimizada usuario_id=%s por_id=%s', alvo.id, request.user.id)
    return JsonResponse({'ok': True})


# ---------- POP da remessa ----------
def pode_importar_pop(u):
    """Importar o POP: gestão (supervisão, coordenação, diretoria) e TI."""
    return u.pode('gestao') or u.perfil == 'ti'


@api(None, ('GET',))
def pop_geral(request):
    from .models import PopGeral
    from .pop import ETIQUETAS
    g = PopGeral.objects.select_related('atualizado_por').first()
    return JsonResponse({'texto': g.texto if g else '', 'arquivo': g.arquivo if g else '',
                         'atualizadoEm': g.atualizado_em.isoformat() if g else None,
                         'atualizadoPor': g.atualizado_por.nome if g and g.atualizado_por else None,
                         'etiquetas': ETIQUETAS})


@api(None, ('POST',))
def pop_ler(request):
    if not pode_importar_pop(request.user):
        return erro('Sem acesso.', 403)
    """Lê o .odt do POP e devolve as seções já casadas com os convênios (nada é gravado)."""
    from .pop import ETIQUETAS, ler_pop
    arquivo = request.FILES.get('arquivo')
    if not arquivo:
        return erro('Anexe o POP (.odt).')
    try:
        geral, secoes = ler_pop(arquivo.read(), list(Convenio.objects.filter(ativo=True).values_list('id', 'nome')))
    except ValueError as e:
        return erro(str(e))
    except Exception:
        return erro('Não consegui ler esse documento. Salve como .odt no LibreOffice e tente de novo.')
    return JsonResponse({'geral': geral, 'secoes': secoes, 'etiquetas': ETIQUETAS, 'arquivo': arquivo.name[:200]})


@api(None, ('POST',))
def pop_gravar(request):
    if not pode_importar_pop(request.user):
        return erro('Sem acesso.', 403)
    """Grava o POP: regras gerais e, para cada convênio enviado, o texto e as etiquetas."""
    from django.db import transaction
    from .models import PopGeral
    from .pop import CHAVES, limpar_texto
    d = request.dados
    itens = d.get('convenios') or []
    if not isinstance(itens, list) or len(itens) > 2000:
        return erro('Lista inválida.')
    ids = {int(i['id']) for i in itens if isinstance(i, dict) and str(i.get('id', '')).isdigit()}
    convs = {c.id: c for c in Convenio.objects.filter(id__in=ids)}
    with transaction.atomic():
        n = 0
        for i in itens:
            c = convs.get(int(i['id'])) if isinstance(i, dict) and str(i.get('id', '')).isdigit() else None
            if not c:
                continue
            c.pop = limpar_texto(str(i.get('pop') or ''))[:20000]
            c.pop_etiquetas = sorted({str(k) for k in (i.get('etiquetas') or []) if str(k) in CHAVES})
            c.save(update_fields=['pop', 'pop_etiquetas'])
            n += 1
        if 'geral' in d:
            g = PopGeral.objects.first() or PopGeral()
            g.texto = limpar_texto(str(d.get('geral') or ''))[:30000]
            g.arquivo = str(d.get('arquivo') or '')[:200]
            g.atualizado_por = request.user
            g.save()
    return JsonResponse({'ok': True, 'convenios': n})


# ---------- Passo a passo com imagens do POP ----------
MAX_PASSOS = 40


def passo_json(p):
    return {'id': p.id, 'titulo': p.titulo, 'texto': p.texto, 'imagem': bool(p.imagem)}


def aplicar_passo(p, d, arquivo, u):
    """Título e texto passam pela mesma limpeza de senhas do POP. Imagem: só PNG/JPG até 5 MB."""
    from .pop import limpar_texto
    if 'titulo' in d:
        p.titulo = limpar_texto(str(d.get('titulo') or '').replace('\n', ' '))[:120]
    if 'texto' in d:
        p.texto = limpar_texto(str(d.get('texto') or ''))[:2000]
    if not (p.titulo or p.texto or arquivo or p.imagem):
        raise ValueError('Preencha o passo ou envie uma imagem.')
    p.atualizado_por = u
    if arquivo:
        ext = Path(arquivo.name).suffix.lower()
        if ext not in TIPOS_IMAGEM or arquivo.size > 5 * 1024 * 1024:
            raise ValueError('Imagem: envie PNG ou JPG de até 5 MB.')
        if p.imagem:
            p.imagem.delete(save=False)
        p.imagem.save(f'passo-{p.convenio_id}{ext}', arquivo, save=False)


@api(None, ('POST', 'PUT'))
def pop_passos(request, pk):
    """POST = novo passo no fim (multipart, por causa da imagem); PUT = nova ordem ({ids: [...]})."""
    from django.db import transaction
    from .models import PopPasso
    if not pode_importar_pop(request.user):
        return erro('Sem acesso.', 403)
    c = Convenio.objects.filter(pk=pk).first()
    if not c:
        return erro('Convênio não encontrado.', 404)
    atuais = list(c.passos.all())
    if request.method == 'PUT':
        ids = request.dados.get('ids')
        if not isinstance(ids, list) or len(ids) != len(atuais) or set(map(str, ids)) != {str(p.id) for p in atuais}:
            return erro('A lista de passos mudou. Abra de novo.', 409)
        with transaction.atomic():
            for n, i in enumerate(ids, 1):
                PopPasso.objects.filter(pk=i, convenio=c).update(ordem=n)
        return JsonResponse({'ok': True})
    if len(atuais) >= MAX_PASSOS:
        return erro(f'Cada convênio pode ter até {MAX_PASSOS} passos.')
    p = PopPasso(convenio=c, ordem=max((x.ordem for x in atuais), default=0) + 1)
    try:
        aplicar_passo(p, request.POST, request.FILES.get('imagem'), request.user)
    except ValueError as e:
        return erro(str(e))
    p.save()
    return JsonResponse(passo_json(p))


@api(None)
def pop_passos_pdf(request, pk):
    import io
    from .passo_pdf import passo_a_passo_pdf
    c = Convenio.objects.filter(pk=pk).first()
    passos = list(c.passos.all()) if c else []
    if not passos:
        return erro('Este convênio ainda não tem passo a passo.', 404)
    dados = passo_a_passo_pdf(c, passos, timezone.localdate())
    return FileResponse(io.BytesIO(dados), as_attachment=True, filename=nome_seguro(re.sub(r'[/\\]', '-', f'Passo a passo - {c.nome}.pdf')), content_type='application/pdf')


@api(None, ('POST', 'DELETE'))
def pop_passo(request, pk):
    from .models import PopPasso
    if not pode_importar_pop(request.user):
        return erro('Sem acesso.', 403)
    p = PopPasso.objects.filter(pk=pk).first()
    if not p:
        return erro('Passo não encontrado.', 404)
    if request.method == 'DELETE':
        if p.imagem:
            p.imagem.delete(save=False)
        p.delete()
        return JsonResponse({'ok': True})
    try:
        aplicar_passo(p, request.POST, request.FILES.get('imagem'), request.user)
    except ValueError as e:
        return erro(str(e))
    p.save()
    return JsonResponse(passo_json(p))


@api(None)
def pop_passo_imagem(request, pk):
    from .models import PopPasso
    p = PopPasso.objects.filter(pk=pk).first()
    if not p or not p.imagem:
        return erro('Sem imagem.', 404)
    return servir_arquivo(p.imagem, f'passo-{p.id}')


# ---------- Remessa: caixas do arquivo morto ----------
CAIXA_MINUTOS = 30  # sem sinal da tela por esse tempo (computador desligado, por exemplo), a não segurada é liberada


def autoriza_edicao_caixa(u):
    """A coordenação e o Dev (TI) autorizam a edição de caixa finalizada, editam sem pedir e retiram lotes."""
    return u.perfil in ('ti', 'coordenadora')


def ve_quem_fechou_caixa(u):
    """Só o Dev (TI) e a coordenação sabem de quem é cada caixa. Os outros veem só o que é deles."""
    return u.perfil in ('ti', 'coordenadora')


def caixas_de(u):
    """As caixas que a pessoa pode ver: todas para Dev e coordenação; para os outros, só as que abriu, fechou, está mexendo ou pediu para editar."""
    from .models import Caixa, PedidoEdicaoCaixa
    if ve_quem_fechou_caixa(u):
        return Caixa.objects.all()
    return Caixa.objects.filter(Q(criado_por=u) | Q(fechada_por=u) | Q(dono=u) | Q(pk__in=PedidoEdicaoCaixa.objects.filter(usuario=u).values('caixa')))


def filtrar_caixas(qs, q, u):
    """Filtros da lista: período (dia em que a caixa foi criada), convênio, unidade, situação e, só para quem vê todas, a pessoa."""
    from .models import CaixaConvenio, PedidoEdicaoCaixa
    de, ate = para_data(q.get('de')), para_data(q.get('ate'))
    numero = lambda k: int(q[k]) if re.fullmatch(r'[0-9]{1,9}', q.get(k, '')) else None
    if de:
        qs = qs.filter(criado_em__date__gte=de)
    if ate:
        qs = qs.filter(criado_em__date__lte=ate)
    if numero('convenio'):
        qs = qs.filter(pk__in=CaixaConvenio.objects.filter(convenio=numero('convenio')).values('caixa'))
    if q.get('unidade'):  # pelo nome inteiro: "HOB" não traz "ISOB"
        qs = qs.filter(unidade__iregex=r'(^|/)\s*' + re.escape(q['unidade'][:20]) + r'[\s,;.]*(/|$)')
    if q.get('situacao') in ('aberta', 'finalizada'):
        qs = qs.filter(aberta=q['situacao'] == 'aberta', cancelada=False)
    elif q.get('situacao') == 'pedido' and autoriza_edicao_caixa(u):
        qs = qs.filter(pk__in=PedidoEdicaoCaixa.objects.filter(situacao='pendente').values('caixa'))
    if numero('pessoa') and ve_quem_fechou_caixa(u):  # de quem é a caixa: quem fechou ou, se ainda aberta, quem abriu
        qs = qs.filter(Q(fechada_por=numero('pessoa')) | Q(fechada_por=None, criado_por=numero('pessoa')))
    return qs


def opcoes_filtro_caixas(u):
    todas = caixas_de(u)
    unidades = {n.strip(' ,;.') for t in todas.values_list('unidade', flat=True).distinct() for n in t.split('/')} - {''}
    pessoas = set()
    if ve_quem_fechou_caixa(u):
        pessoas = {f or c for f, c in todas.values_list('fechada_por', 'criado_por').distinct()} - {None}
    return {'unidades': sorted(unidades), 'pessoas': sorted(({'id': p.id, 'nome': p.nome} for p in Usuario.objects.filter(pk__in=pessoas)), key=lambda x: x['nome'].lower())}


def pode_editar_caixa(c, u):
    return c.aberta or autoriza_edicao_caixa(u) or c.pedidos_edicao.filter(usuario=u, situacao='autorizado').exists()


def caixa_json(c, u):
    pedidos = list(c.pedidos_edicao.all())  # em ordem: o último é o mais novo
    meu = next((p for p in reversed(pedidos) if p.usuario_id == u.id), None)
    autoriza = autoriza_edicao_caixa(u)
    pode = c.aberta or autoriza or bool(meu and meu.situacao == 'autorizado')
    ve = ve_quem_fechou_caixa(u)
    nome = lambda p: None if not p else p.nome if ve else 'Você' if p.id == u.id else None
    return {'id': c.id, 'numero': c.numero, 'unidade': c.unidade, 'unidades': re.split(r'\s*/\s*', c.unidade),
            'convenios': [{'id': l.convenio_id, 'nome': l.convenio.nome} for l in c.ligacoes.all()],
            'competencia': c.competencia.strftime('%Y-%m'), 'itens': c.itens.split('\n') if c.itens else [],
            'cancelada': c.cancelada, 'aberta': c.aberta, 'segurar': c.segurar, 'minha': bool(c.dono_id) and c.dono_id == u.id,
            'dono': c.dono and (nome(c.dono) or 'outra pessoa'),
            'podeEditar': pode, 'podeRetirar': autoriza and bool(c.itens) and not c.cancelada, 'meuPedido': meu.situacao if meu else None,
            'pedidos': [{'id': p.id, 'quem': p.usuario.nome, 'motivo': p.motivo, 'em': iso(p.criado_em)} for p in pedidos if p.situacao == 'pendente'] if autoriza else [],
            'criadoPor': nome(c.criado_por), 'criadoEm': iso(c.criado_em),
            'fechadaPor': nome(c.fechada_por), 'fechadaEm': iso(c.fechada_em) if ve and c.fechada_em else None}


def aplicar_caixa(c, d, rascunho=False):
    """Convênios, competência e lotes/protocolos. O número nunca vem da tela.
    Devolve os convênios escolhidos (None = não mexer); quem chama grava com gravar_convenios."""
    from .models import Caixa
    convs = None
    if 'convenioIds' in d or not c.pk:
        ids = d.get('convenioIds')
        ids = list(dict.fromkeys(int(i) for i in ids if str(i).isdecimal())) if isinstance(ids, list) else []
        achados = Convenio.objects.in_bulk(ids)
        if (not ids and not rascunho) or len(achados) != len(ids):
            raise ValueError('Escolha pelo menos um convênio.')
        convs = [achados[i] for i in ids]
    if 'competencia' in d or not c.competencia:
        m = re.fullmatch(r'(20\d\d)-(0[1-9]|1[0-2])', str(d.get('competencia') or ''))
        if not m:
            raise ValueError('Informe o mês e o ano.')
        c.competencia = date(int(m[1]), int(m[2]), 1)
    if 'unidades' in d or 'unidade' in d:  # 'unidade' (texto) vem de tela aberta antes dos campos com +
        lista = d['unidades'] if isinstance(d.get('unidades'), list) else [d.get('unidade')]
        partes = (p for x in lista for p in re.split(r'[/,;]+', str(x or '').upper()))
        nomes = list(dict.fromkeys(n for n in (re.sub(r'\s+', ' ', p).strip(' .-')[:20] for p in partes) if n))  # "HOB," vira "HOB"
        if len(' / '.join(nomes)) > 120:
            raise ValueError('Unidades demais para a etiqueta. Use nomes mais curtos.')
        c.unidade = ' / '.join(nomes) or 'HOB'
    if 'itens' in d:
        itens = list(dict.fromkeys(x for x in re.split(r'[\s,;]+', str(d['itens'] or '')) if x))
        for x in itens:  # só número de lote ou protocolo: nome de paciente não entra na etiqueta
            if not re.fullmatch(r'[\w./-]{1,20}', x) or not re.search(r'\d', x):
                raise ValueError(f'"{x[:30]}" não parece número de lote ou protocolo. Não coloque nome de paciente.')
        if len(itens) > Caixa.MAX_ITENS:
            raise ValueError(f'A etiqueta tem {Caixa.MAX_ITENS} espaços e você colocou {len(itens)}. Use mais uma caixa.')
        c.itens = '\n'.join(itens)
    return convs


def gravar_convenios(c, convs):
    from .models import CaixaConvenio
    if convs is None:
        return
    c.ligacoes.all().delete()
    CaixaConvenio.objects.bulk_create([CaixaConvenio(caixa=c, convenio=v) for v in convs])


def itens_em_outras_caixas(c):
    """Avisa (sem bloquear) quando o lote ou protocolo já está em outra caixa."""
    from .models import Caixa
    meus = set(c.itens.split('\n')) if c.itens else set()
    if not meus:
        return []
    return [{'item': i, 'caixa': n} for n, t in Caixa.objects.filter(cancelada=False).exclude(pk=c.pk).exclude(itens='')
            .values_list('numero', 'itens') for i in t.split('\n') if i in meus][:20]


def liberar_caixas_paradas():
    """Não segurada e sem sinal da tela: a que não foi finalizada some (o número volta), a finalizada só fica livre."""
    from .models import Caixa
    paradas = Caixa.objects.filter(dono__isnull=False, segurar=False, atualizado_em__lt=timezone.now() - timedelta(minutes=CAIXA_MINUTOS))
    paradas.filter(aberta=True).delete()
    paradas.filter(aberta=False).update(dono=None)


def proximo_numero_caixa():
    """O menor número livre a partir de 2500. Só fica livre o que nunca foi finalizado."""
    from .models import Caixa
    usados = set(Caixa.objects.values_list('numero', flat=True))
    n = Caixa.PRIMEIRO_NUMERO
    while n in usados:
        n += 1
    return n


@api('remessa', ('GET', 'POST'))
def caixas(request):
    """GET = lista; POST = abre uma caixa nova, já com número e no login de quem abriu."""
    from .models import Caixa, CaixaConvenio
    u = request.user
    liberar_caixas_paradas()
    if request.method == 'GET':
        qs = base = caixas_de(u).select_related('criado_por', 'dono', 'fechada_por').prefetch_related('ligacoes__convenio', 'pedidos_edicao__usuario')
        busca = request.GET.get('busca', '').strip()[:60]
        if busca:
            filtro = Q(pk__in=CaixaConvenio.objects.filter(convenio__nome__icontains=busca).values('caixa')) | Q(itens__icontains=busca)
            if busca.isdecimal() and len(busca) <= 9:
                filtro |= Q(numero=int(busca))
            m = re.fullmatch(r'(0?[1-9]|1[0-2])[-/](20\d\d)', busca)
            if m:
                filtro |= Q(competencia=date(int(m[2]), int(m[1]), 1))
            qs = qs.filter(filtro)
        com_pedido = []  # o quadro de pedidos mostra todos, mesmo com a lista filtrada
        if autoriza_edicao_caixa(u):
            com_pedido = list(base.filter(pedidos_edicao__situacao='pendente').distinct())
        qs = filtrar_caixas(qs, request.GET, u)
        filtrada = bool(busca) or any(request.GET.get(k) for k in ('de', 'ate', 'convenio', 'unidade', 'situacao', 'pessoa'))
        minhas = [] if filtrada else list(qs.filter(dono=u))
        if not filtrada:
            minhas += [c for c in com_pedido if c not in minhas]
        itens = list(qs.values_list('itens', flat=True))
        return JsonResponse({'caixas': [caixa_json(c, u) for c in minhas + [c for c in qs[:200] if c not in minhas]], 'total': len(itens),
                             'lotes': sum(len(t.split('\n')) for t in itens if t), 'comPedido': [caixa_json(c, u) for c in com_pedido], 'opcoes': opcoes_filtro_caixas(u)})
    c = Caixa(criado_por=u, atualizado_por=u, dono=u, aberta=True, competencia=timezone.localdate().replace(day=1))
    for _ in range(8):  # duas pessoas ao mesmo tempo: o banco recusa o número repetido e tenta o seguinte
        c.numero = proximo_numero_caixa()
        try:
            with transaction.atomic():
                c.save(force_insert=True)
            break
        except IntegrityError:
            c.pk = None
    else:
        return erro('Muita gente abrindo caixa agora. Tente de novo.', 409)
    return JsonResponse(caixa_json(c, u), status=201)


@api('remessa', ('PUT',))
def caixa(request, pk):
    """acao: abrir (pegar para mim), manter (sinal da tela), guardar, finalizar, soltar,
    pedir (autorização para editar a finalizada), autorizar, recusar e retirar lotes (coordenação). Ninguém assume a caixa de outra pessoa: só quem está com ela libera."""
    from .models import Caixa, PedidoEdicaoCaixa, RetiradaCaixa
    d, u = request.dados, request.user
    acao = d.get('acao')
    if acao not in ('abrir', 'manter', 'guardar', 'finalizar', 'soltar', 'pedir', 'autorizar', 'recusar', 'retirar'):
        return erro('Ação inválida.')
    if acao != 'manter':
        liberar_caixas_paradas()
    with transaction.atomic():
        c = Caixa.objects.select_for_update().filter(pk=pk).first()
        if not c:  # foi liberada por ficar parada: a tela leva os dados para outro número
            return JsonResponse({'perdida': True}) if acao in ('manter', 'guardar', 'finalizar', 'soltar') else erro('Essa caixa foi liberada. Atualize a lista.', 404)
        if c.cancelada:
            return erro('Esta caixa foi cancelada e não muda mais.')
        if acao not in ('autorizar', 'recusar', 'retirar') and not caixas_de(u).filter(pk=c.pk).exists():  # essas três já são só da coordenação
            return erro('Esta caixa não é sua. Fale com a coordenação.', 409 if c.dono_id else 403)
        if acao == 'pedir':
            motivo = ' '.join(str(d.get('motivo') or '').split())[:300]
            if c.aberta:
                return erro('Esta caixa ainda não foi finalizada: não precisa de autorização.')
            if pode_editar_caixa(c, u):
                return erro('Você já pode editar esta caixa. Atualize a lista.')
            if len(motivo) < 3:
                return erro('Diga o que precisa mudar na caixa.')
            if c.pedidos_edicao.filter(usuario=u, situacao='pendente').exists():
                return erro('Seu pedido já foi enviado. Aguarde a autorização.')
            PedidoEdicaoCaixa.objects.create(caixa=c, usuario=u, motivo=motivo)
            return JsonResponse(caixa_json(c, u))
        if acao in ('autorizar', 'recusar'):
            if not autoriza_edicao_caixa(u):
                return erro('Só a coordenação autoriza a edição.', 403)
            p = c.pedidos_edicao.filter(pk=d.get('pedido') if isinstance(d.get('pedido'), int) else 0, situacao='pendente').first()
            if not p:
                return erro('Este pedido já foi respondido. Atualize a lista.', 409)
            p.situacao = 'autorizado' if acao == 'autorizar' else 'recusado'
            p.decidido_por, p.decidido_em = u, timezone.now()
            p.save()
            return JsonResponse(caixa_json(c, u))
        if acao == 'retirar':  # vale para a caixa de qualquer pessoa; ela continua com quem está
            if not autoriza_edicao_caixa(u):
                return erro('Só a coordenação retira lotes da caixa.', 403)
            pedidos = d.get('itens') if isinstance(d.get('itens'), list) else []
            atuais = c.itens.split('\n') if c.itens else []
            sai = [i for i in atuais if i in pedidos]
            if not sai:
                return erro('Escolha pelo menos um lote que esteja na caixa.')
            c.itens = '\n'.join(i for i in atuais if i not in sai)
            c.save(update_fields=['itens'])  # não conta como sinal da tela de quem está com a caixa
            RetiradaCaixa.objects.create(caixa=c, itens='\n'.join(sai), por=u)
            return JsonResponse(caixa_json(c, u))
        # Finalizada: quem ainda não está com ela só entra com autorização (o botão some na tela, mas a trava é aqui)
        if acao != 'soltar' and c.dono_id != u.id and not c.dono_id and not pode_editar_caixa(c, u):
            return erro('Esta caixa já foi finalizada. Peça autorização à coordenação para editar.', 403)
        if c.dono_id and c.dono_id != u.id:
            return erro(f'A caixa {c.numero} está com {c.dono.nome if ve_quem_fechou_caixa(u) else "outra pessoa"}.', 409)
        repetidos = []
        if acao == 'soltar':
            if c.aberta:
                c.delete()
                return JsonResponse({'ok': True, 'liberada': True})
            c.dono, c.segurar = None, False
        else:
            c.dono = u
            if acao in ('guardar', 'finalizar'):
                try:
                    antes = set(c.itens.split('\n'))
                    gravar_convenios(c, aplicar_caixa(c, d, rascunho=c.aberta and acao == 'guardar'))
                    if not autoriza_edicao_caixa(u):  # tela aberta com os dados antigos não devolve o que foi retirado
                        fora = {i for r in c.retiradas.all() for i in r.itens.split('\n')} & (set(c.itens.split('\n')) - antes)
                        if fora:
                            raise ValueError(f'A coordenação retirou desta caixa: {", ".join(sorted(fora)[:5])}. Apague da lista para salvar.')
                    if acao == 'finalizar' and not c.ligacoes.exists():
                        raise ValueError('Escolha pelo menos um convênio.')
                except ValueError as e:
                    transaction.set_rollback(True)
                    return erro(str(e))
                if acao == 'guardar':
                    c.segurar = d.get('segurar') is True
                else:
                    if c.aberta:
                        c.fechada_por, c.fechada_em = u, timezone.now()
                    c.aberta, c.dono, c.segurar = False, None, False
                    c.pedidos_edicao.filter(usuario=u, situacao='autorizado').update(situacao='usado')  # vale uma edição
                    repetidos = itens_em_outras_caixas(c)
        if acao != 'manter':
            c.atualizado_por = u
        c.save()
    return JsonResponse({**caixa_json(c, u), 'repetidos': repetidos})


# ---------- BH+ (banco de horas) ----------
# A pessoa pede "dia X, das 18:00 às 21:00" (já combinado com a coordenação). Quem aprova: a coordenação (a coordenação
# não aprova o próprio pedido: esse vai para a diretoria). Em teste (BH_TESTE), quem testa aprova.
# Nada se edita nem se apaga; cada passo vira um RegistroHora encadeado por hash.
BH_DIAS_ATRAS = 90
BH_MAX_MIN = 12 * 60


def bh_em_teste():
    return bool(BH_TESTE)


def bh_pode_aprovar(u, lanc=None):
    if bh_em_teste():
        return u.username in BH_TESTE
    if lanc is not None and lanc.usuario_id == u.id:
        return False
    if u.perfil == 'coordenadora':
        return lanc is None or getattr(lanc.usuario, 'perfil', '') != 'coordenadora'
    if u.perfil == 'diretor':  # aprova os pedidos da coordenação
        return lanc is None or getattr(lanc.usuario, 'perfil', '') == 'coordenadora'
    return False


def bh_ve_equipe(u):
    return bh_pode_aprovar(u) or u.perfil in ('coordenadora', 'diretor')


def bh_retrato(l):
    return {'usuario': l.usuario_nome, 'data': l.data.isoformat(), 'inicio': l.inicio.strftime('%H:%M'),
            'fim': l.fim.strftime('%H:%M'), 'minutos': l.minutos, 'motivo': l.motivo, 'situacao': l.situacao,
            'resposta': l.resposta}


def bh_registrar(request, l, acao):
    RegistroHora.objects.create(lancamento=l, acao=acao, usuario=request.user, usuario_nome=request.user.nome,
                                ip=ip_do_cliente(request)[:64], dados=bh_retrato(l))


def bh_json(l, u):
    return {**bh_retrato(l), 'id': l.id, 'usuarioId': l.usuario_id, 'rotulo': l.get_situacao_display(),
            'criadoEm': iso(l.criado_em), 'decididoPor': l.decidido_por_nome, 'decididoEm': iso(l.decidido_em),
            'podeAprovar': l.situacao == 'pendente' and bh_pode_aprovar(u, l),
            'podeCancelar': l.situacao == 'pendente' and l.usuario_id == u.id}


def bh_hora(txt):
    m = re.fullmatch(r'([01]?\d|2[0-3]):([0-5]\d)', str(txt or '').strip())
    return (int(m[1]), int(m[2])) if m else None


@api('bh', ('GET', 'POST'))
def bh(request):
    u = request.user
    if request.method == 'POST':
        d = request.dados
        try:
            dia = date.fromisoformat(str(d.get('data') or ''))
        except ValueError:
            return erro('Informe o dia.')
        hoje = timezone.localdate()
        if dia > hoje:
            return erro('Não dá para lançar horas de um dia que ainda não chegou.')
        if dia < hoje - timedelta(days=BH_DIAS_ATRAS):
            return erro(f'Só dá para lançar horas dos últimos {BH_DIAS_ATRAS} dias.')
        a, b = bh_hora(d.get('inicio')), bh_hora(d.get('fim'))
        if not a or not b:
            return erro('Informe o horário de início e de fim (ex.: 18:00 e 21:00).')
        minutos = (b[0] * 60 + b[1]) - (a[0] * 60 + a[1])
        if minutos <= 0:
            return erro('O fim tem que ser depois do início. Se passou da meia-noite, lance em dois dias.')
        if minutos > BH_MAX_MIN:
            return erro('Mais de 12 horas num lançamento só: confira os horários.')
        from datetime import time as hora
        ini, fim = hora(*a), hora(*b)
        with transaction.atomic():
            choca = LancamentoHora.objects.select_for_update().filter(
                usuario=u, data=dia, situacao__in=('pendente', 'aprovado'), inicio__lt=fim, fim__gt=ini).first()
            if choca:
                return erro(f'Já tem um lançamento seu nesse dia das {choca.inicio:%H:%M} às {choca.fim:%H:%M}.')
            l = LancamentoHora.objects.create(usuario=u, usuario_nome=u.nome, data=dia, inicio=ini, fim=fim,
                                              minutos=minutos)
            bh_registrar(request, l, 'solicitou')
        return JsonResponse(bh_json(l, u), status=201)

    meus = LancamentoHora.objects.filter(usuario=u)
    saldo = meus.filter(situacao='aprovado').aggregate(t=Sum('minutos'))['t'] or 0
    mes = timezone.localdate().replace(day=1)
    por_mes = list(meus.filter(situacao='aprovado').annotate(m=TruncMonth('data')).values('m')
                   .annotate(minutos=Sum('minutos')).order_by('-m')[:12])
    resp = {'meus': [bh_json(l, u) for l in meus[:300]], 'saldoMinutos': saldo,
            'mesMinutos': meus.filter(situacao='aprovado', data__gte=mes).aggregate(t=Sum('minutos'))['t'] or 0,
            'porMes': [{'mes': x['m'].strftime('%Y-%m'), 'minutos': x['minutos']} for x in por_mes],
            'pendentesMinutos': meus.filter(situacao='pendente').aggregate(t=Sum('minutos'))['t'] or 0,
            'emTeste': bh_em_teste(), 'aprova': bh_pode_aprovar(u), 'veEquipe': bh_ve_equipe(u),
            'diasAtras': BH_DIAS_ATRAS}
    if bh_ve_equipe(u):
        todos = LancamentoHora.objects.select_related('usuario')
        resp['paraAprovar'] = [bh_json(l, u) for l in todos.filter(situacao='pendente') if bh_pode_aprovar(u, l)]
        resp['equipe'] = [bh_json(l, u) for l in todos[:500]]
        resp['saldos'] = list(todos.filter(situacao='aprovado').values('usuario_nome')
                              .annotate(minutos=Sum('minutos')).order_by('usuario_nome'))
    return JsonResponse(resp)


@api('bh', ('POST',))
def bh_decidir(request, id):
    u, d = request.user, request.dados
    aprovar = d.get('aprovar')
    if aprovar not in (True, False):
        return erro('Diga se aprova ou recusa.')
    resposta = str(d.get('resposta') or '').strip()[:500]
    if not aprovar and len(resposta) < 3:
        return erro('Ao recusar, diga o motivo.')
    with transaction.atomic():
        l = LancamentoHora.objects.select_for_update().select_related('usuario').filter(id=id).first()
        if not l:
            return erro('Lançamento não encontrado.', 404)
        if not bh_pode_aprovar(u, l):
            return erro('Você não pode decidir este lançamento.', 403)
        if l.situacao != 'pendente':
            return erro(f'Este lançamento já está {l.get_situacao_display().lower()}.')
        l.situacao = 'aprovado' if aprovar else 'recusado'
        l.resposta, l.decidido_por, l.decidido_por_nome, l.decidido_em = resposta, u, u.nome, timezone.now()
        l.save(update_fields=['situacao', 'resposta', 'decidido_por', 'decidido_por_nome', 'decidido_em'])
        bh_registrar(request, l, 'aprovou' if aprovar else 'recusou')
    return JsonResponse(bh_json(l, u))


@api('bh', ('POST',))
def bh_cancelar(request, id):
    u = request.user
    with transaction.atomic():
        l = LancamentoHora.objects.select_for_update().filter(id=id, usuario=u).first()
        if not l:
            return erro('Lançamento não encontrado.', 404)
        if l.situacao != 'pendente':
            return erro('Só dá para cancelar enquanto aguarda aprovação.')
        l.situacao = 'cancelado'
        l.save(update_fields=['situacao'])
        bh_registrar(request, l, 'cancelou')
    return JsonResponse(bh_json(l, u))


@api('bh')
def bh_registro(request, id):
    u = request.user
    l = LancamentoHora.objects.filter(id=id).first()
    if not l or (l.usuario_id != u.id and not bh_ve_equipe(u)):
        return erro('Lançamento não encontrado.', 404)
    return JsonResponse({'registros': [{'acao': r.get_acao_display(), 'quem': r.usuario_nome, 'quando': iso(r.quando),
                                        'ip': r.ip if bh_ve_equipe(u) else '', 'hash': r.hash[:12]}
                                       for r in l.registros.all()]})


@api('bh')
def bh_conferir(request):
    if not bh_ve_equipe(request.user):
        return erro('Sem acesso.', 403)
    n, problemas = conferir_registros()
    return JsonResponse({'registros': n, 'ok': not problemas, 'problemas': problemas[:50]})
