"""
Testes funcionais de ponta a ponta (E2E) com Playwright, no navegador de verdade.
Versão para o front em Angular (static/app).

Pré-requisitos (uma vez):
    pip install pytest playwright
    python -m playwright install chromium

Rodar (com o servidor ligado em outro terminal: python main.py):
    pytest tests/e2e -v

Para ver o navegador abrindo na tela (bom para gravar o vídeo):
    PowerShell:  $env:E2E_VISIVEL="1"
    CMD:         set E2E_VISIVEL=1

Por padrão a "foto" enviada é tests/fixtures/disco_reto.png (disco sintético do
próprio projeto). Para usar uma foto real: $env:CRONOSCAN_IMAGEM="C:\\caminho\\foto.jpg"

Cada teste grava vídeo (.webm) e prints com data/hora em evidencias/e2e/<teste>/.
Se o servidor não estiver ligado, os testes são pulados (não quebram o pytest).
"""

import os
import struct
import zlib
from datetime import datetime
from pathlib import Path

import pytest
import requests
from playwright.sync_api import expect, sync_playwright

RAIZ = Path(__file__).resolve().parents[2]
URL = os.getenv("CRONOSCAN_URL", "http://127.0.0.1:8081").rstrip("/")
IMAGEM = os.getenv("CRONOSCAN_IMAGEM") or str(RAIZ / "tests" / "fixtures" / "disco_reto.png")
PASTA = RAIZ / "evidencias" / "e2e"
TEMPO_UPLOAD_MS = 120_000
LENTO_MS = int(os.getenv("E2E_LENTO", "400" if os.getenv("E2E_VISIVEL") else "0"))


def _servidor_ligado():
    try:
        return requests.get(f"{URL}/api/health", timeout=3).ok
    except requests.RequestException:
        return False


pytestmark = pytest.mark.skipif(not _servidor_ligado(),
                                reason=f"servidor não está ligado em {URL} (rode: python main.py)")


def png_preto(caminho: Path, lado=400):
    """Imagem preta: não tem disco nenhum (para o teste de erro)."""
    linha = b"\x00" + b"\x00\x00\x00" * lado

    def bloco(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    caminho.write_bytes(b"\x89PNG\r\n\x1a\n"
                        + bloco(b"IHDR", struct.pack(">IIBBBBB", lado, lado, 8, 2, 0, 0, 0))
                        + bloco(b"IDAT", zlib.compress(linha * lado)) + bloco(b"IEND", b""))
    return caminho


@pytest.fixture(scope="session")
def navegador():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=not os.getenv("E2E_VISIVEL"), slow_mo=LENTO_MS)
        yield b
        b.close()


def _nova_pagina(navegador, request, **opcoes_contexto):
    pasta = PASTA / request.node.name
    pasta.mkdir(parents=True, exist_ok=True)
    opcoes_contexto.setdefault("viewport", {"width": 1366, "height": 900})
    ctx = navegador.new_context(record_video_dir=str(pasta), **opcoes_contexto)
    page = ctx.new_page()

    def print_(nome):
        carimbo = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        page.screenshot(path=str(pasta / f"{carimbo}_{nome}.png"), full_page=True)

    page.print_ = print_
    page.goto(URL)
    return ctx, page


@pytest.fixture
def pagina(navegador, request):
    ctx, page = _nova_pagina(navegador, request)
    yield page
    page.print_("final")
    ctx.close()  # fecha e salva o vídeo .webm


def escanear(pagina, placa, arquivo):
    pagina.fill("#placa", placa)
    pagina.set_input_files("input[type=file]", arquivo)
    pagina.click("button[type=submit]")


# ------------------------------------------------------------------- fluxos

def test_ct041_e2e_escanear_disco_ver_resultado_historico_e_pdf(pagina):
    """UC01 + UC02 + UC04: placa + foto -> resultado -> histórico -> laudo PDF."""
    pagina.fill("#placa", "EEE1A01")
    pagina.set_input_files("input[type=file]", IMAGEM)
    expect(pagina.locator(".previa")).to_be_visible()          # prévia da foto escolhida
    pagina.print_("1_formulario_preenchido")
    pagina.click("button[type=submit]")

    expect(pagina.get_by_text("Disco processado e salvo no histórico.")).to_be_visible(timeout=TEMPO_UPLOAD_MS)
    expect(pagina.locator(".resultado-titulo")).to_contain_text("EEE1A01")
    expect(pagina.locator(".metric-card").first).to_contain_text("km")
    pagina.print_("2_resultado")

    pagina.get_by_role("link", name="Ver histórico").click()
    linha = pagina.locator(".tabela-historico tbody tr", has_text="EEE1A01").first
    expect(linha).to_be_visible()
    pagina.print_("3_historico")

    # o PDF abre em outra aba; conferimos a resposta do servidor para ela
    with pagina.context.expect_event("response", lambda r: "/pdf" in r.url) as resposta:
        linha.get_by_role("button", name="PDF").click()
    assert resposta.value.status == 200
    assert "application/pdf" in resposta.value.headers.get("content-type", "")
    pagina.print_("4_pdf_solicitado")


def test_ct042_e2e_foto_sem_disco_mostra_erro_e_nao_trava(pagina, tmp_path):
    """RF15 / RNF09: imagem sem disco mostra erro em português e a tela continua usável."""
    escanear(pagina, "EEE2B02", str(png_preto(tmp_path / "sem_disco.png")))

    alerta = pagina.locator(".alerta-erro")
    expect(alerta).to_be_visible(timeout=TEMPO_UPLOAD_MS)
    expect(alerta).to_contain_text("Não foi possível analisar")
    expect(pagina.locator(".overlay")).to_have_count(0)        # sem tela de carregamento travada
    pagina.print_("1_erro_exibido")

    # a tela continua usável: troca a foto e consegue enviar de novo
    pagina.get_by_role("button", name="Trocar foto").click()
    pagina.set_input_files("input[type=file]", IMAGEM)
    expect(pagina.locator("button[type=submit]")).to_be_enabled()
    pagina.print_("2_pronto_para_reenviar")


def test_ct043_e2e_historico_filtrar_e_abrir_detalhe(pagina):
    """UC02 + UC03: filtrar o histórico por placa, limpar o filtro e abrir uma viagem."""
    escanear(pagina, "FLT3C03", IMAGEM)  # garante ao menos uma viagem conhecida
    expect(pagina.get_by_text("Disco processado e salvo no histórico.")).to_be_visible(timeout=TEMPO_UPLOAD_MS)

    pagina.get_by_role("link", name="Histórico").first.click()
    tabela = pagina.locator(".tabela-historico tbody tr")
    expect(tabela.first).to_be_visible()

    filtro = pagina.get_by_placeholder("Filtrar por placa")
    filtro.fill("FLT")
    pagina.get_by_role("button", name="Filtrar").click()
    expect(tabela.first).to_contain_text("FLT3C03")
    pagina.print_("1_filtrado")

    filtro.fill("ZZZ9Z99")
    pagina.get_by_role("button", name="Filtrar").click()
    expect(pagina.get_by_text("Nenhuma leitura para essa placa.")).to_be_visible()
    pagina.print_("2_filtro_sem_resultado")

    pagina.get_by_role("button", name="Limpar").click()
    expect(tabela.first).to_be_visible()

    pagina.locator(".tabela-historico tbody tr", has_text="FLT3C03").first \
        .get_by_role("link", name="Detalhes").click()
    expect(pagina.locator(".resultado-titulo")).to_contain_text("FLT3C03", timeout=10_000)
    assert "/viagens/" in pagina.url
    pagina.print_("3_detalhe_aberto")


def test_ct044_e2e_placa_invalida_ou_com_html_nao_deixa_enviar(pagina):
    """RN05 + Segurança (XSS): placa fora do formato bloqueia o botão Analisar."""
    pagina.set_input_files("input[type=file]", IMAGEM)
    botao = pagina.locator("button[type=submit]")

    for placa in ["AB12", "<B>XSS</B>"]:
        pagina.fill("#placa", placa)
        pagina.locator("#placa").blur()
        expect(botao).to_be_disabled()
        expect(pagina.locator("#placa-ajuda")).to_have_class("texto-erro")
        pagina.print_(f"placa_invalida_{len(placa)}")

    pagina.fill("#placa", "ABC1D23")
    expect(botao).to_be_enabled()
    pagina.print_("placa_valida")


def test_ct050_e2e_celular_iphone(navegador, request):
    """Mobile (emulação de iPhone 13): telas abrem e o histórico é usável no celular."""
    iphone = {
        "viewport": {"width": 390, "height": 844},
        "device_scale_factor": 3,
        "is_mobile": True,
        "has_touch": True,
        "user_agent": ("Mozilla/5.0 (iPhone; CPU iPhone OS 15_0 like Mac OS X) AppleWebKit/605.1.15 "
                       "(KHTML, like Gecko) Version/15.0 Mobile/15E148 Safari/604.1"),
    }
    ctx, page = _nova_pagina(navegador, request, **iphone)
    try:
        expect(page.locator("#placa")).to_be_visible()
        largura = page.evaluate("document.documentElement.scrollWidth")
        page.print_("1_escanear_no_celular")
        assert largura <= 390 + 1, f"página mais larga que a tela do celular ({largura}px)"
        page.get_by_role("link", name="Histórico").first.click()
        expect(page.get_by_role("heading", name="Histórico de leituras")).to_be_visible()
        page.print_("2_historico_no_celular")
    finally:
        page.print_("final")
        ctx.close()


def test_ct051_e2e_atualizar_pagina_do_historico_f5(pagina):
    """Recarregar (F5) a página do histórico continua mostrando o histórico (rotas com #)."""
    pagina.get_by_role("link", name="Histórico").first.click()
    expect(pagina.get_by_role("heading", name="Histórico de leituras")).to_be_visible()
    resposta = pagina.reload()
    pagina.print_("1_depois_do_f5")
    assert resposta.status == 200, f"F5 em /historico respondeu HTTP {resposta.status}"
    expect(pagina.get_by_role("heading", name="Histórico de leituras")).to_be_visible()
