"""PDF do passo a passo do POP de um convênio, para baixar, imprimir ou mandar para alguém da equipe."""
import io
import re
from pathlib import Path
from xml.sax.saxutils import escape

LADO_MAX = 1800  # pixels: a letra da tela continua legível e o arquivo não fica pesado
LOGO = Path(__file__).parent / 'static' / 'faturamento' / 'logo-faturale.png'
TROCAS = {'→': '->', '←': '<-', '➜': '->', '✓': 'v', '≥': '>=', '≤': '<='}


def _texto(t):
    """Texto seguro para o PDF: sem marcação, só com letras que a fonte tem, e com link clicável."""
    for a, b in TROCAS.items():
        t = t.replace(a, b)
    t = t.replace('[acesso fora do Faturale]', '(acesso no Tasy / grupo de senhas)')
    t = escape(t.encode('cp1252', 'ignore').decode('cp1252'), {'"': '&quot;'})
    t = re.sub(r'(https?://[^\s<]+)', r'<link href="\1" color="#1f6bff">\1</link>', t)
    return t.replace('\r', '').replace('\n', '<br/>')


def _imagem(campo, largura, altura):
    """A imagem do passo no tamanho da página. Devolve None se o arquivo sumiu ou está estragado."""
    from PIL import Image as Pil, ImageOps
    from reportlab.platypus import Image
    try:
        with campo.open('rb') as f, Pil.open(f) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode != 'RGB':  # transparente vira fundo branco, não preto
                im = im.convert('RGBA')
                fundo = Pil.new('RGB', im.size, 'white')
                fundo.paste(im, mask=im.getchannel('A'))
                im = fundo
            im.thumbnail((LADO_MAX, LADO_MAX))
            b = io.BytesIO()
            im.save(b, 'JPEG', quality=88)
            w, h = im.size
    except Exception:
        return None
    b.seek(0)
    escala = min(largura / w, altura / h, 1)  # imagem pequena não estica
    return Image(b, w * escala, h * escala, hAlign='LEFT')


def passo_a_passo_pdf(convenio, passos, hoje):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer

    azul, cinza = HexColor('#0b1736'), HexColor('#5b6785')
    h1 = ParagraphStyle('h1', fontName='Helvetica-Bold', fontSize=17, leading=21, textColor=azul)
    sub = ParagraphStyle('sub', fontName='Helvetica', fontSize=9.5, leading=13, textColor=cinza)
    tit = ParagraphStyle('tit', fontName='Helvetica-Bold', fontSize=12, leading=15.5, textColor=azul)
    txt = ParagraphStyle('txt', fontName='Helvetica', fontSize=10.5, leading=14.5, textColor=HexColor('#1c2540'))

    class Numerado(Canvas):
        """Rodapé com "página X de Y" (o total só se sabe no fim)."""
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.paginas = []

        def showPage(self):
            self.paginas.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            for p in self.paginas:
                self.__dict__.update(p)
                self.setFont('Helvetica', 8)
                self.setFillColor(cinza)
                self.drawString(18 * mm, 10 * mm, 'Faturale - uso interno')
                self.drawRightString(A4[0] - 18 * mm, 10 * mm, f'Página {self._pageNumber} de {len(self.paginas)}')
                super().showPage()
            super().save()

    saida = io.BytesIO()
    doc = SimpleDocTemplate(saida, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
                            title=f'Passo a passo - {convenio.nome}', author='Faturale')
    largura = doc.width - 12
    corpo = []
    if LOGO.exists():
        from PIL import Image as Pil
        from reportlab.platypus import Image
        with Pil.open(LOGO) as im:
            w, h = im.size
        corpo += [Image(str(LOGO), 34 * mm, 34 * mm * h / w, hAlign='LEFT', mask='auto'), Spacer(1, 4 * mm)]
    corpo += [Paragraph(f'Passo a passo · {_texto(convenio.nome)}', h1),
              Paragraph(f'POP da remessa · {len(passos)} etapa(s) · gerado em {hoje:%d/%m/%Y}', sub), Spacer(1, 6 * mm)]
    for n, p in enumerate(passos, 1):
        bloco = [Paragraph(f'{n}. {_texto(p.titulo)}' if p.titulo else f'Passo {n}', tit)]
        if p.texto:
            bloco.append(Paragraph(_texto(p.texto), txt))
        if p.imagem:
            img = _imagem(p.imagem, largura, 185 * mm)
            bloco += [Spacer(1, 2.5 * mm), img or Paragraph('(imagem indisponível)', sub)]
        corpo += [KeepTogether(bloco), Spacer(1, 7 * mm)]  # o texto não se separa da imagem dele
    doc.build(corpo, canvasmaker=Numerado)
    return saida.getvalue()
