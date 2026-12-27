"""Quem entra por firelsoft.com.br vê a página da Firelsoft, que mora no app da Líndice (lindice-firel).

O endereço ainda aponta para este app. Em vez de redirecionar, respondemos com o cabeçalho fly-replay, e o
próprio Fly refaz o pedido no outro app: o visitante continua em firelsoft.com.br e nada do Faturale aparece.
Antes de desligar o Faturale, leve o DNS e o certificado de firelsoft.com.br para o app lindice-firel.
"""
from django.conf import settings
from django.http import HttpResponse


class EncaminharDominio:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.get_host().split(':')[0].lower()
        if settings.FATURALE_ENCAMINHAR_PARA and host in settings.FATURALE_ENCAMINHAR:
            resposta = HttpResponse(status=204)
            resposta['fly-replay'] = f'app={settings.FATURALE_ENCAMINHAR_PARA}'
            resposta['Cache-Control'] = 'no-store'
            return resposta
        return self.get_response(request)
