"""Slides e roteiro para o video do Projeto Integrador 1 (prazo 01/12/2026)."""

from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

DOCS = Path(__file__).resolve().parent
RAIZ = DOCS.parent
INTERFACE = RAIZ / "laudos" / "fotos" / "interface.png"
DASHBOARD = RAIZ / "laudos" / "fotos" / "dashboard.png"

NAVY = RGBColor(0x1B, 0x4F, 0x72)
INK = RGBColor(0x1C, 0x28, 0x33)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)


def _run(p, texto, tamanho, bold=False, cor=INK):
    p.clear()
    r = p.add_run()
    r.text = texto
    r.font.name = "Calibri"
    r.font.size = Pt(tamanho)
    r.font.bold = bold
    r.font.color.rgb = cor


def gerar_slides(destino: Path) -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    prs.core_properties.title = "Vídeo PGI 1 - CronotaScan"
    prs.core_properties.author = "José Eduardo, Márcio Fossa e Erick Franzmann Bortoloti"

    def nova():
        return prs.slides.add_slide(prs.slide_layouts[6])

    def barra(slide):
        shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(7.15), prs.slide_width, Inches(0.35))
        shape.fill.solid()
        shape.fill.fore_color.rgb = NAVY
        shape.line.fill.background()
        box = slide.shapes.add_textbox(Inches(0.4), Inches(7.18), Inches(12.4), Inches(0.28))
        _run(box.text_frame.paragraphs[0], "CronotaScan  |  Projeto Integrador 1  |  José Eduardo, Márcio Fossa e Erick Franzmann Bortoloti", 12, cor=WHITE)

    def titulo(slide, texto):
        box = slide.shapes.add_textbox(Inches(0.45), Inches(0.28), Inches(12.4), Inches(0.7))
        _run(box.text_frame.paragraphs[0], texto, 32, bold=True, cor=NAVY)

    def fala(slide, linhas, top=1.2, tamanho=26):
        box = slide.shapes.add_textbox(Inches(0.55), Inches(top), Inches(12.2), Inches(5.6))
        tf = box.text_frame
        tf.word_wrap = True
        for i, linha in enumerate(linhas):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = PP_ALIGN.LEFT
            p.space_after = Pt(14)
            _run(p, linha, tamanho, cor=INK)

    # 1
    s = nova()
    fundo = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, prs.slide_height)
    fundo.fill.solid()
    fundo.fill.fore_color.rgb = NAVY
    fundo.line.fill.background()
    box = s.shapes.add_textbox(Inches(0.7), Inches(1.5), Inches(12), Inches(1.2))
    _run(box.text_frame.paragraphs[0], "CronotaScan", 48, bold=True, cor=WHITE)
    box = s.shapes.add_textbox(Inches(0.7), Inches(2.8), Inches(12), Inches(1.2))
    tf = box.text_frame
    tf.word_wrap = True
    _run(tf.paragraphs[0], "Leitor de discos de cronotacógrafo analógico", 26, cor=WHITE)
    box = s.shapes.add_textbox(Inches(0.7), Inches(4.4), Inches(12), Inches(2))
    tf = box.text_frame
    _run(tf.paragraphs[0], "Projeto Integrador 1", 22, cor=RGBColor(0xF4, 0xD0, 0x80))
    for nome in ("José Eduardo", "Márcio Fossa", "Erick Franzmann Bortoloti"):
        p = tf.add_paragraph()
        _run(p, nome, 22, cor=WHITE)

    # 2
    s = nova(); barra(s); titulo(s, "1. O problema")
    fala(s, [
        "O disco de papel do cronotacógrafo registra 24 horas de velocidade.",
        "A conferência ainda é visual: lenta, subjetiva e difícil de arquivar.",
        "O CronotaScan lê a foto desse disco e gera histórico e laudo.",
    ])

    # 3
    s = nova(); barra(s); titulo(s, "2. O que o PGI entregou")
    fala(s, [
        "Sprint 1: a foto entra e o disco é desdobrado em uma curva de 24 horas.",
        "Sprint 2: excesso acima de 80 km/h, parada acima de 10 minutos, banco e tela.",
        "Sprint 3: histórico por placa, sem precisar enviar a foto de novo.",
        "Sprint 4: laudo em PDF para auditoria.",
        "Sprint 5: leitura da foto inclinada, com aviso quando a foto é ruim.",
    ], tamanho=24)

    # 4
    s = nova(); barra(s); titulo(s, "3. A tela de entrada")
    if INTERFACE.exists():
        s.shapes.add_picture(str(INTERFACE), Inches(0.4), Inches(1.15), Inches(7.6), Inches(5.2))
    box = s.shapes.add_textbox(Inches(8.2), Inches(1.6), Inches(4.6), Inches(4.5))
    tf = box.text_frame
    tf.word_wrap = True
    _run(tf.paragraphs[0], "O operador informa a placa e envia a foto PNG ou JPG.", 22, cor=INK)
    p = tf.add_paragraph()
    p.space_before = Pt(16)
    _run(p, "Em seguida consulta o historico e abre o PDF de uma viagem antiga.", 22, cor=INK)

    # 5
    s = nova(); barra(s); titulo(s, "4. O resultado da leitura")
    if DASHBOARD.exists():
        s.shapes.add_picture(str(DASHBOARD), Inches(0.35), Inches(1.15), Inches(8.2), Inches(4.9))
    box = s.shapes.add_textbox(Inches(8.7), Inches(1.4), Inches(4.2), Inches(5))
    tf = box.text_frame
    tf.word_wrap = True
    linhas = [
        "Distância estimada.",
        "Velocidade máxima e média.",
        "Gráfico das 24 horas.",
        "Disco aberto no tempo.",
        "Tabela de infrações.",
        "Botao do laudo PDF.",
    ]
    for i, linha in enumerate(linhas):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(8)
        _run(p, linha, 20, cor=INK)

    # 6
    s = nova(); barra(s); titulo(s, "5. Como a foto e lida")
    fala(s, [
        "A foto de celular deixa o disco oval.",
        "O programa acha a borda do papel e endireita a imagem.",
        "O arco verde, das 12h as 24h, marca a meia-noite.",
        "A escala vai de 0 a 125 km/h.",
        "Se a foto não alinha, a tela e o PDF avisam.",
    ], tamanho=26)

    # 7
    s = nova(); barra(s); titulo(s, "6. Fechamento")
    fala(s, [
        "O protótipo roda no computador local, sem nuvem.",
        "Python, FastAPI, OpenCV e SQLite.",
        "Repositorio: github.com/jbr121/CRONOTACOGRAFOS",
        "Obrigado.",
    ], tamanho=28)

    destino.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(destino))


def gerar_roteiro(destino: Path) -> None:
    estilo = ParagraphStyle("b", fontName="Times-Roman", fontSize=13, leading=18, spaceAfter=10)
    titulo = ParagraphStyle("t", fontName="Times-Bold", fontSize=16, leading=20, spaceAfter=12)
    doc = SimpleDocTemplate(str(destino), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm)
    falas = [
        "Como gravar: abra o PowerPoint, clique em Apresentação de Slides e leia o texto de cada slide em voz alta. Grave a tela com Win + G, botão gravar, ou com o celular filmando o monitor. Fale devagar. O vídeo fica em torno de 4 minutos.",
        "Slide 1. Bom dia. Somos o grupo do CronotaScan, do Projeto Integrador 1. Eu sou o José Eduardo. Comigo estão o Márcio Fossa e o Erick Franzmann Bortoloti. O sistema lê o disco de papel do cronotacógrafo a partir de uma foto.",
        "Slide 2. Esse disco registra 24 horas. Hoje a conferência é feita no olho. É lenta e difícil de guardar. O CronotaScan transforma a foto em curva, alertas, histórico e laudo.",
        "Slide 3. Ao longo da disciplina entregamos cinco blocos. Primeiro, a foto vira uma curva de 24 horas. Depois, o sistema aponta excesso acima de 80 km/h e parada acima de 10 minutos, e grava no banco. Em seguida veio o histórico por placa. Depois, o laudo em PDF. Por último, a leitura da foto inclinada, com aviso quando a imagem é ruim.",
        "Slide 4. Nesta tela o operador digita a placa, envia a imagem e consulta leituras antigas.",
        "Slide 5. Depois da leitura aparecem a distância, as velocidades, o gráfico, o disco aberto e a tabela de infrações. O botão gera o PDF.",
        "Slide 6. A foto do celular deixa o disco oval. O programa acha a borda do papel, endireita, usa o arco verde para achar a meia-noite e lê a escala de 0 a 125 km/h. Esse leitor foi integrado pelo Erick.",
        "Slide 7. O programa roda no computador, com Python, FastAPI, OpenCV e SQLite. O repositório é github.com/jbr121/CRONOTACOGRAFOS. Obrigado.",
    ]
    story = [Paragraph("Roteiro do vídeo — Projeto Integrador 1 — CronotaScan", titulo), Paragraph("Prazo no AVA: 1 de dezembro de 2026. Grupo: José Eduardo, Márcio Fossa e Erick Franzmann Bortoloti.", estilo)]
    for fala in falas:
        story.append(Paragraph(fala, estilo))
        story.append(Spacer(1, 0.15 * cm))
    doc.build(story)


if __name__ == "__main__":
    pptx = DOCS / "PGI1_Video_Apresentacao.pptx"
    pdf = DOCS / "PGI1_Roteiro_Video.pdf"
    gerar_slides(pptx)
    gerar_roteiro(pdf)
    print(pptx)
    print(pdf)
