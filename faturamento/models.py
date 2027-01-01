from django.contrib.auth.models import AbstractUser
import hashlib
import json

from django.db import models
from django.utils import timezone


# BH+ (banco de horas) em teste: só estes logins veem a aba e, no teste, podem aprovar.
# Quando o dono validar, deixe vazio: todos veem a aba e quem aprova é a coordenação.
BH_TESTE = ('fabricio.alves',)


class Usuario(AbstractUser):
    class Perfil(models.TextChoices):
        FATURISTA = 'faturista', 'Faturista / XML'
        SUPERVISORA = 'supervisora', 'Supervisora'
        COORDENADORA = 'coordenadora', 'Coordenadora'
        DIRETOR = 'diretor', 'Diretor'
        TI = 'ti', 'TI'

    perfil = models.CharField(max_length=20, choices=Perfil.choices, default=Perfil.FATURISTA)
    # Para a equipe (perfil faturista): o que a pessoa faz. A coordenação define no cadastro.
    class Funcao(models.TextChoices):
        FATURAMENTO = 'faturamento', 'Faturamento'
        XML = 'xml', 'Envio de XML'
        AMBOS = 'ambos', 'Faturamento e XML'

    funcao = models.CharField('função', max_length=12, choices=Funcao.choices, default=Funcao.FATURAMENTO)

    # Senha inicial (ou redefinida pela gestão): obriga a trocar no próximo acesso
    trocar_senha = models.BooleanField('trocar a senha no próximo acesso', default=True)
    # Cadastro feito pela própria pessoa: só entra depois que a coordenação/supervisão liberar
    aguardando_liberacao = models.BooleanField('aguardando liberação', default=False)
    # Resposta do cadastro "Você é faturista?" (sugere o perfil na hora de liberar)
    diz_faturista = models.BooleanField(null=True, blank=True)
    # Cadastro de quem disse "Sim, sou eu" para um perfil já criado (coordenação, supervisão, diretoria).
    # Só o TI confirma; ao confirmar, essa pessoa assume o perfil reservado.
    reivindica = models.ForeignKey('self', models.SET_NULL, null=True, blank=True, related_name='+')
    # Última mensagem da conversa "Equipe toda" que a pessoa já viu (para contar as não lidas)
    equipe_lida_ate = models.PositiveIntegerField(default=0)

    # Perfis que só enxergam a própria produção
    SO_A_PROPRIA = ('faturista', 'ti')

    # Abas que cada perfil enxerga. A diretoria vê tudo.
    ABAS = {
        'faturista': ['inicio', 'faturamento', 'xml', 'minha', 'calendario', 'convenios', 'remessa', 'regras', 'pm', 'validador'],
        'supervisora': ['inicio', 'faturamento', 'xml', 'minha', 'calendario', 'convenios', 'remessa', 'regras', 'pm', 'validador', 'gestao', 'producao'],
        'coordenadora': ['inicio', 'faturamento', 'xml', 'minha', 'calendario', 'convenios', 'remessa', 'regras', 'pm', 'validador', 'gestao', 'producao', 'coordenacao'],
        'diretor': ['inicio', 'faturamento', 'xml', 'minha', 'calendario', 'convenios', 'remessa', 'regras', 'pm', 'validador', 'gestao', 'producao', 'coordenacao', 'diretoria'],
        # TI: as abas da faturista + Usuários. NÃO vê a produção da equipe (TI também fatura: conflito de interesse)
        'ti': ['inicio', 'faturamento', 'xml', 'minha', 'calendario', 'convenios', 'remessa', 'regras', 'pm', 'validador', 'usuarios'],
    }

    @property
    def nome(self):
        return self.first_name or self.username

    @property
    def faz_faturamento(self):
        return self.perfil not in self.SO_A_PROPRIA or self.funcao in ('faturamento', 'ambos')

    @property
    def faz_xml(self):
        return self.perfil not in self.SO_A_PROPRIA or self.funcao in ('xml', 'ambos')

    @property
    def abas(self):
        abas = list(self.ABAS.get(self.perfil, []))
        if self.perfil in self.SO_A_PROPRIA:  # quem só passa XML não vê Faturamento, e vice-versa
            if not self.faz_faturamento:
                abas.remove('faturamento')
            if not self.faz_xml:
                abas.remove('xml')
        if not BH_TESTE or self.username in BH_TESTE:  # BH+: em teste, só quem está na lista
            abas.append('bh')
        return abas

    def pode(self, aba):
        if aba == 'usuarios':  # cuidar de usuários: gestão (coordenação, supervisão, diretoria) e TI
            return 'usuarios' in self.abas or 'gestao' in self.abas
        return aba in self.abas

    @property
    def ve_todos(self):
        """Faturista e TI veem só o que é deles; os outros perfis veem a equipe."""
        return self.perfil not in self.SO_A_PROPRIA

    def __str__(self):
        return self.nome


class Convenio(models.Model):
    nome = models.CharField(max_length=120)
    codigo = models.CharField('código', max_length=30, unique=True, null=True, blank=True)
    ativo = models.BooleanField(default=True)
    tem_xml = models.BooleanField('tem XML', default=True)
    faturista = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='convenios_faturamento',
                                  verbose_name='quem fatura')
    responsavel_xml = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='convenios_xml',
                                        verbose_name='quem passa o XML')
    # Portal do convênio, como está no calendário: "1 à 7", "até o 5º dia útil"…
    # Prazo do portal. Ver faturamento/prazos.py: "de X a Y", "dias X e Y", "até o Nº dia útil" ou texto livre.
    prazo_tipo = models.CharField(max_length=10, default='livre',
                                  choices=[('intervalo', 'De … a …'), ('dias', 'Dias específicos'),
                                           ('dia_util', 'Até o Nº dia útil'), ('livre', 'Outro (texto)')])
    prazo_inicio = models.PositiveSmallIntegerField('abre no dia', null=True, blank=True)
    prazo_fim = models.PositiveSmallIntegerField('fecha no dia', null=True, blank=True)
    prazo_dias = models.CharField('dias específicos', max_length=80, blank=True)  # "9,27"
    prazo_dia_util = models.PositiveSmallIntegerField('até o Nº dia útil', null=True, blank=True)
    prazo_hora = models.CharField('até que horas', max_length=10, blank=True)  # "17h"
    prazo_texto = models.CharField('prazo do portal', max_length=80, blank=True)  # como aparece na tela
    # Particularidades (aba Convênios). Vazio = ainda não informado.
    pacote = models.BooleanField('trabalha com pacote', null=True, blank=True)
    precisa_autorizacao = models.BooleanField('precisa de autorização', null=True, blank=True)
    precisa_guia = models.BooleanField('precisa de nº da guia', null=True, blank=True)
    precisa_senha = models.BooleanField('precisa de senha', null=True, blank=True)
    particularidades = models.TextField('observações / particularidades', blank=True)
    # Prazo da operadora em dias (tabela "Operadora / Prazo"); "S-venc" = sem vencimento
    prazo_operadora = models.PositiveSmallIntegerField('prazo da operadora (dias)', null=True, blank=True)
    sem_vencimento = models.BooleanField('sem vencimento', default=False)
    # POP da remessa (como finalizar e enviar). Sem senhas: elas ficam fora do Faturale.
    pop = models.TextField('POP da remessa', blank=True)
    pop_etiquetas = models.JSONField('etiquetas do POP', default=list, blank=True)  # ver faturamento/pop.py ETIQUETAS

    class Meta:
        ordering = ['nome']
        verbose_name = 'convênio'

    def __str__(self):
        return self.nome

    @property
    def dias_lista(self):
        from .prazos import ler_dias
        return ler_dias(self.prazo_dias)

    def definir_prazo(self, tipo, inicio=None, fim=None, dias=None, dia_util=None, hora='', livre=''):
        """Grava o prazo e o texto que aparece na tela."""
        from .prazos import descrever, ler_dias
        self.prazo_tipo = tipo if tipo in ('intervalo', 'dias', 'dia_util', 'livre') else 'livre'
        self.prazo_inicio = inicio if self.prazo_tipo == 'intervalo' else None
        self.prazo_fim = fim if self.prazo_tipo == 'intervalo' else None
        lista = ler_dias(dias) if not isinstance(dias, list) else dias
        self.prazo_dias = ','.join(map(str, lista)) if self.prazo_tipo == 'dias' else ''
        self.prazo_dia_util = dia_util if self.prazo_tipo == 'dia_util' else None
        self.prazo_hora = (hora or '').strip() if self.prazo_tipo != 'livre' else ''
        self.prazo_texto = descrever(self.prazo_tipo, self.prazo_inicio, self.prazo_fim, self.dias_lista,
                                     self.prazo_dia_util, self.prazo_hora, livre)[:80]

    def aberto_em(self, dia, feriados=()):
        from .prazos import aberto
        return aberto(self.prazo_tipo, dia, self.prazo_inicio, self.prazo_fim, self.dias_lista, self.prazo_dia_util, feriados)


class Lote(models.Model):
    class Status(models.TextChoices):
        LANCADO = 'lancado', 'Lançado'
        CONFERIDO = 'conferido', 'Conferido'
        DEVOLVIDO = 'devolvido', 'Devolvido'

    numero_lote = models.CharField('nº do lote', max_length=40)
    convenio = models.ForeignKey(Convenio, models.PROTECT, related_name='lotes')
    # A produção conta para quem gerou o protocolo no sistema do hospital (lido do PDF);
    # lancado_por é quem subiu o arquivo no Faturale.
    faturista = models.ForeignKey(Usuario, models.PROTECT, related_name='lotes')
    gerado_por = models.CharField('gerado por (no PDF)', max_length=80, blank=True)
    lancado_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='lotes_lancados')
    qtd_guias = models.PositiveIntegerField('guias')
    guias_texto = models.CharField(max_length=20, blank=True)
    valor_total = models.DecimalField('valor', max_digits=14, decimal_places=2)
    competencia = models.CharField('competência', max_length=7)  # AAAA-MM
    periodo_inicio = models.DateField(null=True, blank=True)
    periodo_fim = models.DateField(null=True, blank=True)
    tipo = models.CharField(max_length=60, blank=True)
    prestador = models.CharField(max_length=160, blank=True)
    unidade = models.CharField(max_length=80, blank=True)  # hospital/unidade (ex.: DF Star)
    # Planilha de produção: contas analisadas = qtd_guias; contas separadas e status da análise
    contas_separadas = models.PositiveIntegerField(default=0)
    situacao = models.CharField(max_length=60, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.LANCADO)
    observacao = models.TextField(blank=True)
    arquivo = models.FileField(upload_to='lotes/', blank=True)
    data_lancamento = models.DateField('lançado em')  # dia da produção do faturista
    demo = models.BooleanField(default=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-data_lancamento', '-id']
        constraints = [models.UniqueConstraint(fields=['numero_lote', 'convenio'], name='lote_unico_por_convenio')]

    def __str__(self):
        return f'{self.numero_lote} · {self.convenio}'

    def amarrar_envios(self):
        """Liga ao lote os protocolos de XML que chegaram antes dele ser lançado."""
        return EnvioXml.objects.filter(lote__isnull=True, numero_lote=self.numero_lote, convenio=self.convenio).update(lote=self)


class EnvioXml(models.Model):
    """Protocolo de envio de XML anexado por quem passa o XML do convênio.
    Sem lote = o protocolo chegou antes e espera o faturista lançar o lote."""
    numero_lote = models.CharField('nº do lote', max_length=40)
    convenio = models.ForeignKey(Convenio, models.PROTECT, related_name='envios_xml')
    lote = models.ForeignKey(Lote, models.SET_NULL, null=True, blank=True, related_name='envios_xml')
    responsavel = models.ForeignKey(Usuario, models.PROTECT, related_name='envios_xml')
    protocolo = models.CharField('protocolo do portal', max_length=60, blank=True)
    data_envio = models.DateField()
    arquivo = models.FileField(upload_to='xml/', blank=True)
    nome_arquivo = models.CharField(max_length=200, blank=True)
    # Valor que está no protocolo do convênio. Se for diferente do valor do lote, o faturista é avisado.
    valor_protocolo = models.DecimalField('valor no protocolo do convênio', max_digits=14, decimal_places=2, null=True, blank=True)
    # Guias digitadas no lançamento à mão (quando o lote ainda não está na Fatura)
    qtd_guias = models.PositiveIntegerField('guias', null=True, blank=True)
    observacao = models.TextField(blank=True)
    demo = models.BooleanField(default=False)
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-data_envio', '-id']
        verbose_name = 'envio de XML'
        verbose_name_plural = 'envios de XML'

    def __str__(self):
        return f'XML {self.numero_lote} · {self.convenio}'


class EntregaCalendario(models.Model):
    """Um convênio a entregar num dia do calendário de faturamento.
    A fatura vai para o setor pelo menos 1 dia antes (regra 2 do calendário)."""
    data = models.DateField()
    convenio = models.ForeignKey(Convenio, models.CASCADE, related_name='entregas')
    observacao = models.CharField('observação', max_length=80, blank=True)  # "até as 10h", "Periódico"…
    concluido = models.BooleanField('entregue', default=False)
    concluido_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')
    concluido_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['data', 'id']
        verbose_name = 'entrega do calendário'
        verbose_name_plural = 'calendário de entregas'
        constraints = [models.UniqueConstraint(fields=['data', 'convenio', 'observacao'], name='entrega_unica_no_dia')]

    def __str__(self):
        return f'{self.data:%d/%m} · {self.convenio}'


class Feriado(models.Model):
    data = models.DateField(unique=True)
    descricao = models.CharField('descrição', max_length=80, default='Feriado')

    class Meta:
        ordering = ['data']

    def __str__(self):
        return f'{self.data:%d/%m} · {self.descricao}'


class Mensagem(models.Model):
    """Conversa entre a equipe. Sem destinatário = "Equipe toda"."""
    autor = models.ForeignKey(Usuario, models.CASCADE, related_name='mensagens_enviadas')
    destinatario = models.ForeignKey(Usuario, models.CASCADE, null=True, blank=True, related_name='mensagens_recebidas')
    texto = models.TextField(max_length=2000, blank=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    lida_em = models.DateTimeField(null=True, blank=True)  # só nas conversas individuais
    # Arquivo anexado (só quem participa da conversa baixa)
    arquivo = models.FileField(upload_to='mensagens/', blank=True)
    nome_arquivo = models.CharField(max_length=200, blank=True)
    tamanho_arquivo = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['id']
        indexes = [models.Index(fields=['destinatario', 'lida_em'])]

    def __str__(self):
        return f'{self.autor} → {self.destinatario or "equipe"}: {self.texto[:40]}'


class DuvidaConvenio(models.Model):
    """Dúvida sobre um convênio (aba Convênios). Supervisão/coordenação/diretoria respondem."""
    convenio = models.ForeignKey(Convenio, models.CASCADE, related_name='duvidas')
    autor = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='duvidas')
    autor_nome = models.CharField('nome (consulta sem login)', max_length=80, blank=True)
    texto = models.TextField(max_length=2000)
    criado_em = models.DateTimeField(auto_now_add=True)
    resposta = models.TextField(blank=True)
    respondida_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')
    respondida_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-id']
        verbose_name = 'dúvida sobre convênio'
        verbose_name_plural = 'dúvidas sobre convênios'

    def __str__(self):
        return f'{self.convenio}: {self.texto[:40]}'


class RegraConvenio(models.Model):
    """Regra de faturamento de um convênio, por unidade (ex.: Cassi · ISOB: pacote, código na autorização).
    Unidade em branco = vale para todas. Todos consultam; TI, coordenação, supervisão e diretoria editam."""
    convenio = models.ForeignKey(Convenio, models.CASCADE, related_name='regras')
    unidade = models.CharField(max_length=80, blank=True)
    titulo = models.CharField('título', max_length=120, blank=True)  # ex.: Novo pacote
    codigo_envio = models.CharField('código de envio para o convênio', max_length=40, blank=True)
    descricao = models.TextField('descrição', blank=True)
    composicao = models.TextField('composição do pacote', blank=True)
    codigo_autorizacao = models.CharField('código na autorização', max_length=40, blank=True)
    precisa_autorizacao = models.BooleanField(null=True, blank=True)
    observacao = models.TextField('observação', blank=True)
    imagem = models.FileField(upload_to='regras/', blank=True)
    atualizado_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['convenio__nome', 'unidade', 'id']
        verbose_name = 'regra do convênio'
        verbose_name_plural = 'regras dos convênios'

    def __str__(self):
        return f'{self.convenio} · {self.unidade or "todas"}: {self.titulo or self.codigo_envio}'



class PacoteCirurgia(models.Model):
    """Composição dos pacotes de cirurgia (planilha "POP convênios", aba Detalhamento dos Pacotes).
    Só os estabelecimentos do HOB. A importação troca a tabela inteira."""
    convenio = models.ForeignKey(Convenio, models.SET_NULL, null=True, blank=True, related_name='pacotes_cirurgia')
    convenio_nome = models.CharField('convênio na planilha', max_length=120)
    numero = models.CharField('nº do pacote', max_length=30, blank=True)
    codigo = models.CharField('código do procedimento', max_length=30, blank=True)
    procedimento = models.CharField(max_length=300)
    itens_incluidos = models.TextField(blank=True)
    categorias_incluidas = models.TextField(blank=True)
    itens_excluidos = models.TextField(blank=True)
    categorias_excluidas = models.TextField(blank=True)
    unidade = models.CharField('estabelecimento', max_length=120, blank=True)

    class Meta:
        ordering = ['convenio_nome', 'procedimento', 'unidade']
        verbose_name = 'pacote de cirurgia'
        verbose_name_plural = 'pacotes de cirurgia'

    def __str__(self):
        return f'{self.convenio_nome} · {self.procedimento}'


class ImportacaoPacotes(models.Model):
    """Quando a planilha de pacotes foi importada e por quem."""
    arquivo = models.CharField(max_length=200, blank=True)
    importado_em = models.DateTimeField(auto_now_add=True)
    importado_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')
    resumo = models.JSONField(default=dict, blank=True)  # contagens

    class Meta:
        ordering = ['-id']

class SolicitacaoTitular(models.Model):
    """Pedido de direito do titular (LGPD, art. 18) feito pela própria pessoa em "Meus dados".
    O TI responde. Fica guardado como registro de que o pedido foi atendido."""
    class Tipo(models.TextChoices):
        ACESSO = 'acesso', 'Confirmar e acessar meus dados'
        CORRECAO = 'correcao', 'Corrigir dados'
        ANONIMIZACAO = 'anonimizacao', 'Anonimizar ou bloquear dados'
        ELIMINACAO = 'eliminacao', 'Eliminar dados'
        PORTABILIDADE = 'portabilidade', 'Portabilidade'
        COMPARTILHAMENTO = 'compartilhamento', 'Com quem meus dados são compartilhados'
        CONSENTIMENTO = 'consentimento', 'Informação ou revogação de consentimento'
        OUTRO = 'outro', 'Outro pedido'

    class Situacao(models.TextChoices):
        ABERTA = 'aberta', 'Aberta'
        ANDAMENTO = 'andamento', 'Em andamento'
        ATENDIDA = 'atendida', 'Atendida'
        RECUSADA = 'recusada', 'Não atendida (com motivo)'

    usuario = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='solicitacoes_titular')
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    descricao = models.TextField(max_length=2000, blank=True)
    situacao = models.CharField(max_length=12, choices=Situacao.choices, default=Situacao.ABERTA)
    resposta = models.TextField(max_length=4000, blank=True)
    criada_em = models.DateTimeField(auto_now_add=True)
    respondida_em = models.DateTimeField(null=True, blank=True)
    respondida_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        ordering = ['-id']
        verbose_name = 'pedido do titular (LGPD)'
        verbose_name_plural = 'pedidos dos titulares (LGPD)'

    def __str__(self):
        return f'{self.get_tipo_display()} #{self.id}'


class PopGeral(models.Model):
    """Regras gerais do POP da remessa (o começo do documento). Um registro só."""
    texto = models.TextField(blank=True)
    arquivo = models.CharField(max_length=200, blank=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    atualizado_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        verbose_name = 'POP geral'


class PopPasso(models.Model):
    """Passo a passo com imagens do POP de um convênio (ex.: como anexar no portal).
    Fica separado do texto do POP: importar o POP de novo não apaga os passos."""
    convenio = models.ForeignKey(Convenio, models.CASCADE, related_name='passos')
    ordem = models.PositiveIntegerField(default=0)
    titulo = models.CharField('título', max_length=120, blank=True)
    texto = models.TextField(blank=True)
    imagem = models.FileField(upload_to='pop/', blank=True)
    atualizado_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['ordem', 'id']
        verbose_name = 'passo do POP'
        verbose_name_plural = 'passos do POP'


class Caixa(models.Model):
    """Remessa: caixa do arquivo morto. O número é dado pelo sistema, começa em 2500 e nunca se repete:
    caixa finalizada não se apaga nem se cancela (as canceladas antigas continuam donas do número).
    Para editar uma finalizada é preciso autorização da coordenação (ver PedidoEdicaoCaixa).
    Quem abre uma caixa fica com ela (dono). Ao sair ela é liberada, a não ser que a pessoa marque "segurar".
    Caixa aberta que nunca foi finalizada (nem teve etiqueta) some ao ser liberada, e o número volta para a fila."""
    PRIMEIRO_NUMERO = 2500
    MAX_ITENS = 96  # a etiqueta tem 6 colunas x 16 linhas

    numero = models.PositiveIntegerField('número', unique=True, editable=False)
    unidade = models.CharField(max_length=120, default='HOB')  # mais de uma: separadas por ' / '
    convenios = models.ManyToManyField(Convenio, through='CaixaConvenio', related_name='caixas')
    competencia = models.DateField('competência')  # sempre dia 1
    itens = models.TextField('lotes e protocolos', blank=True)  # um por linha
    cancelada = models.BooleanField(default=False)
    aberta = models.BooleanField('ainda não finalizada', default=False)
    dono = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')  # quem está mexendo
    segurar = models.BooleanField(default=False)
    fechada_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')  # quem finalizou (editar depois não muda)
    fechada_em = models.DateTimeField(null=True, blank=True)
    criado_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')
    criado_em = models.DateTimeField(default=timezone.now)
    atualizado_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-numero']
        verbose_name = 'caixa do arquivo'
        verbose_name_plural = 'caixas do arquivo'

    def delete(self, *args, **kwargs):
        if self.aberta:
            return super().delete(*args, **kwargs)
        raise ValueError('Caixa finalizada não se apaga. O número não pode ser usado de novo.')

    def __str__(self):
        return f'Caixa {self.numero:04d}'


class CaixaConvenio(models.Model):
    """Convênios que estão na caixa, na ordem em que foram escolhidos. PROTECT: convênio com caixa não se exclui."""
    caixa = models.ForeignKey(Caixa, models.CASCADE, related_name='ligacoes')
    convenio = models.ForeignKey(Convenio, models.PROTECT, related_name='+')

    class Meta:
        ordering = ['id']
        constraints = [models.UniqueConstraint(fields=['caixa', 'convenio'], name='caixa_convenio_unico')]


class PedidoEdicaoCaixa(models.Model):
    """Pedido para editar uma caixa finalizada. A coordenação autoriza ou recusa.
    A autorização vale para quem pediu, só nessa caixa e para uma edição: ao salvar, vira "usado"."""
    class Situacao(models.TextChoices):
        PENDENTE = 'pendente', 'Aguardando autorização'
        AUTORIZADO = 'autorizado', 'Autorizado'
        RECUSADO = 'recusado', 'Recusado'
        USADO = 'usado', 'Edição feita'

    ABERTOS = ('pendente', 'autorizado')

    caixa = models.ForeignKey(Caixa, models.CASCADE, related_name='pedidos_edicao')
    usuario = models.ForeignKey(Usuario, models.CASCADE, related_name='+')
    motivo = models.CharField(max_length=300)
    situacao = models.CharField('situação', max_length=10, choices=Situacao.choices, default=Situacao.PENDENTE)
    criado_em = models.DateTimeField(default=timezone.now)
    decidido_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')
    decidido_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['id']
        verbose_name = 'pedido de edição de caixa'
        verbose_name_plural = 'pedidos de edição de caixa'
        constraints = [models.UniqueConstraint(fields=['caixa', 'usuario'], condition=models.Q(situacao__in=['pendente', 'autorizado']),
                                               name='um_pedido_aberto_por_pessoa')]


class RetiradaCaixa(models.Model):
    """Lotes que a coordenação retirou de uma caixa (ex.: a pessoa foi desligada e outra vai refazer em caixa nova).
    Fica registrado quem retirou e quando, e o lote retirado não volta para a mesma caixa sem a coordenação."""
    caixa = models.ForeignKey(Caixa, models.CASCADE, related_name='retiradas')
    itens = models.TextField('lotes e protocolos')  # um por linha
    por = models.ForeignKey(Usuario, models.SET_NULL, null=True, related_name='+')
    em = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['id']
        verbose_name = 'retirada de lotes da caixa'
        verbose_name_plural = 'retiradas de lotes da caixa'


class LancamentoHora(models.Model):
    """BH+: pedido de lançamento de horas (ex.: 14/12, das 18:00 às 21:00), já combinado com a coordenação.
    Depois de enviado não se edita nem se apaga: só muda a situação (aprovado, recusado,
    cancelado pela própria pessoa enquanto pendente). Cada passo fica em RegistroHora."""
    class Situacao(models.TextChoices):
        PENDENTE = 'pendente', 'Aguardando aprovação'
        APROVADO = 'aprovado', 'Aprovado'
        RECUSADO = 'recusado', 'Recusado'
        CANCELADO = 'cancelado', 'Cancelado'

    usuario = models.ForeignKey(Usuario, models.SET_NULL, null=True, related_name='lancamentos_hora')
    usuario_nome = models.CharField(max_length=150)  # fica mesmo se a conta for excluída
    data = models.DateField()
    inicio = models.TimeField('das')
    fim = models.TimeField('às')
    minutos = models.PositiveIntegerField()
    motivo = models.TextField(max_length=500, blank=True)  # não é pedido: a coordenação já combinou antes
    situacao = models.CharField(max_length=10, choices=Situacao.choices, default=Situacao.PENDENTE)
    criado_em = models.DateTimeField(default=timezone.now)
    decidido_por = models.ForeignKey(Usuario, models.SET_NULL, null=True, blank=True, related_name='+')
    decidido_por_nome = models.CharField(max_length=150, blank=True)
    decidido_em = models.DateTimeField(null=True, blank=True)
    resposta = models.TextField(max_length=500, blank=True)

    MUDAVEIS = {'situacao', 'decidido_por', 'decidido_por_nome', 'decidido_em', 'resposta'}

    class Meta:
        ordering = ['-data', '-inicio', '-id']
        verbose_name = 'lançamento de horas (BH+)'
        verbose_name_plural = 'lançamentos de horas (BH+)'

    def save(self, *args, **kwargs):
        campos = kwargs.get('update_fields')
        if self.pk and (not campos or not set(campos) <= self.MUDAVEIS):
            raise ValueError('Lançamento de horas não se edita: só muda a situação.')
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError('Lançamento de horas não se apaga.')

    def __str__(self):
        return f'{self.usuario_nome} {self.data} {self.inicio:%H:%M}-{self.fim:%H:%M}'


class RegistroHora(models.Model):
    """Histórico do BH+, só de acréscimo. Cada linha guarda o hash da anterior:
    se alguém mexer no banco por fora, a conferência (conferir_registros) acusa."""
    class Acao(models.TextChoices):
        SOLICITOU = 'solicitou', 'Solicitou'
        APROVOU = 'aprovou', 'Aprovou'
        RECUSOU = 'recusou', 'Recusou'
        CANCELOU = 'cancelou', 'Cancelou'

    lancamento = models.ForeignKey(LancamentoHora, models.PROTECT, related_name='registros')
    acao = models.CharField(max_length=10, choices=Acao.choices)
    usuario = models.ForeignKey(Usuario, models.SET_NULL, null=True, related_name='+')
    usuario_nome = models.CharField(max_length=150)
    quando = models.DateTimeField(default=timezone.now)
    ip = models.CharField(max_length=64, blank=True)
    dados = models.JSONField(default=dict)  # retrato do lançamento naquele momento
    hash_anterior = models.CharField(max_length=64, blank=True)
    hash = models.CharField(max_length=64)

    class Meta:
        ordering = ['id']
        verbose_name = 'registro do BH+'
        verbose_name_plural = 'registros do BH+'

    def calcular_hash(self):
        corpo = json.dumps({
            'lancamento': self.lancamento_id, 'acao': self.acao, 'usuario': self.usuario_nome,
            'quando': self.quando.isoformat(), 'ip': self.ip, 'dados': self.dados, 'anterior': self.hash_anterior,
        }, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(corpo.encode('utf-8')).hexdigest()

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValueError('Registro do BH+ não se altera.')
        self.quando = self.quando.replace(microsecond=0)
        ultimo = RegistroHora.objects.select_for_update().order_by('-id').first()
        self.hash_anterior = ultimo.hash if ultimo else ''
        self.hash = self.calcular_hash()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError('Registro do BH+ não se apaga.')


def conferir_registros():
    """Refaz a corrente de hashes. Devolve (quantos, problemas)."""
    problemas, anterior, n = [], '', 0
    for r in RegistroHora.objects.order_by('id').iterator():
        n += 1
        if r.hash_anterior != anterior:
            problemas.append(f'Registro {r.id}: falta um registro antes dele (ou foi apagado).')
        elif r.calcular_hash() != r.hash:
            problemas.append(f'Registro {r.id}: o conteúdo foi alterado depois de gravado.')
        anterior = r.hash
    vistos = set(RegistroHora.objects.values_list('lancamento_id', flat=True))
    for l in LancamentoHora.objects.exclude(id__in=vistos).values_list('id', flat=True):
        problemas.append(f'Lançamento {l}: sem registro (foi criado por fora do sistema).')
    for l in LancamentoHora.objects.all():
        ultimo = l.registros.order_by('-id').first()
        if ultimo and (ultimo.dados.get('situacao') != l.situacao or ultimo.dados.get('inicio') != l.inicio.strftime('%H:%M')
                       or ultimo.dados.get('fim') != l.fim.strftime('%H:%M') or ultimo.dados.get('data') != l.data.isoformat()
                       or ultimo.dados.get('minutos') != l.minutos):
            problemas.append(f'Lançamento {l.id}: diferente do que está no registro (alterado por fora).')
    return n, problemas
