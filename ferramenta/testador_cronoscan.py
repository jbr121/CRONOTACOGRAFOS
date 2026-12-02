"""
testador_cronoscan.py: ferramenta própria de testes do CronoScan.

Testa o sistema "de fora", como um usuário faria, falando HTTP com o servidor
já ligado (python main.py). Em uma execução ela faz:

  1. Testes funcionais e negativos da API (CT-101 a CT-111)
  2. Testes de segurança básicos (SQL Injection, XSS, path traversal,
     vazamento de erro, cabeçalhos) (CT-201 a CT-207)
  3. Performance: tempo médio, p95 e throughput das rotas principais (CT-301+)
  4. Carga/estresse: 50, 100 e 200 usuários simultâneos (CT-401+)

e grava as evidências em uma pasta com data e hora:
  resultados.csv, resultados.json, gráficos .png e relatorio.html

Uso (com o servidor rodando em outro terminal):
  python ferramenta/testador_cronoscan.py
  python ferramenta/testador_cronoscan.py --imagem fotos/disco1.jpg
  python ferramenta/testador_cronoscan.py --rapido          # só funcionais + segurança

Por padrão usa tests/fixtures/disco_reto.png (disco sintético do projeto) como foto;
com --imagem dá para trocar por uma foto real. Com a foto ela também testa o upload com sucesso,
o PDF dessa viagem, o XSS armazenado e a carga no upload (o gargalo real).

Dependências: pip install requests matplotlib
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import os
import platform
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:  # gráficos são opcionais
    plt = None

PLACA_TESTE = "TST0A01"
COR_SERIE = "#2563EB"


# =============================================================== registro

class Registro:
    """Guarda cada caso executado com horário, para virar evidência."""

    def __init__(self) -> None:
        self.casos: list[dict] = []

    def add(self, id_, categoria, descricao, esperado, obtido, passou, tempo_ms=None):
        status = "Passou" if passou else "Falhou"
        caso = {
            "id": id_,
            "categoria": categoria,
            "descricao": descricao,
            "esperado": esperado,
            "obtido": obtido,
            "status": status,
            "tempo_ms": round(tempo_ms, 1) if tempo_ms is not None else "",
            "data_hora": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        }
        self.casos.append(caso)
        marca = "OK   " if passou else "FALHA"
        print(f"  [{marca}] {id_} {descricao}  ->  {obtido}")
        return caso


def chamar(metodo, url, **kw):
    """Faz a requisição e devolve (resposta ou None, tempo em ms, erro)."""
    kw.setdefault("timeout", 120)
    inicio = time.perf_counter()
    try:
        r = requests.request(metodo, url, **kw)
        return r, (time.perf_counter() - inicio) * 1000, None
    except requests.RequestException as e:
        return None, (time.perf_counter() - inicio) * 1000, str(e)


def mensagem(r):
    try:
        d = r.json()
        return d.get("mensagem") or d.get("detail")
    except ValueError:
        return r.text[:80]


def png_liso(lado, cor=0):
    """PNG de cor sólida gerado sem dependências (zlib + struct)."""
    import struct
    import zlib

    linha = b"\x00" + bytes([cor, cor, cor]) * lado
    bruto = zlib.compress(linha * lado)

    def bloco(tipo, dados):
        return (struct.pack(">I", len(dados)) + tipo + dados
                + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n"
            + bloco(b"IHDR", struct.pack(">IIBBBBB", lado, lado, 8, 2, 0, 0, 0))
            + bloco(b"IDAT", bruto) + bloco(b"IEND", b""))


def upload(base, placa, nome, dados, tipo="image/png"):
    arquivos = {"arquivo": (nome, dados, tipo)}
    form = {"placa_veiculo": placa} if placa is not None else {}
    return chamar("POST", f"{base}/upload-disco/", data=form, files=arquivos)


# ========================================================= 1. funcionais

def testes_funcionais(base, reg, imagem):
    print("\n== 1. Funcionais e negativos ==")
    contexto = {"viagem_id": None}

    r, t, e = chamar("GET", f"{base}/api/health")
    reg.add("CT-101", "Funcional", "Health check responde 'ok' em menos de 2 s (RNF01)",
            "HTTP 200, status ok, < 2000 ms",
            f"HTTP {r.status_code if r is not None else e}, {t:.0f} ms",
            r is not None and r.status_code == 200 and r.json().get("status") == "ok" and t < 2000, t)

    r, t, e = chamar("GET", f"{base}/")
    reg.add("CT-102", "Funcional", "Página inicial (SPA) carrega",
            "HTTP 200 com HTML", f"HTTP {r.status_code if r is not None else e}",
            r is not None and r.status_code == 200 and "<html" in r.text.lower(), t)

    r, t, e = chamar("GET", f"{base}/api/v1/viagens")
    reg.add("CT-103", "Funcional", "Histórico de viagens lista registros (RF12)",
            "HTTP 200 com 'total' e 'viagens'",
            f"HTTP {r.status_code if r is not None else e}, total={r.json().get('total') if r is not None and r.ok else '-'}",
            r is not None and r.status_code == 200 and "viagens" in r.json(), t)
    if r is not None and r.ok and r.json()["viagens"]:
        contexto["viagem_id"] = r.json()["viagens"][0]["id"]

    r, t, e = chamar("GET", f"{base}/api/v1/viagens/999999")
    reg.add("CT-104", "Negativo", "Detalhe de viagem inexistente",
            "HTTP 404 com mensagem em português",
            f"HTTP {r.status_code if r is not None else e}: {mensagem(r) if r is not None else ''}",
            r is not None and r.status_code == 404 and "não encontrada" in str(mensagem(r)), t)

    r, t, e = upload(base, PLACA_TESTE, "notas.txt", b"isto nao e imagem", "text/plain")
    reg.add("CT-105", "Negativo", "Upload de arquivo .txt é recusado (RF15)",
            "HTTP 400 em português", f"HTTP {r.status_code if r is not None else e}: {mensagem(r) if r is not None else ''}",
            r is not None and r.status_code == 400, t)

    r, t, e = upload(base, "   ", "d.png", png_liso(400))
    reg.add("CT-106", "Negativo", "Placa em branco é recusada (RF02/RN05)",
            "HTTP 400 'Informe a placa'", f"HTTP {r.status_code if r is not None else e}: {mensagem(r) if r is not None else ''}",
            r is not None and r.status_code == 400 and "placa" in str(mensagem(r)).lower(), t)

    r, t, e = upload(base, "AB12", "d.png", png_liso(400))
    reg.add("CT-113", "Valor-limite", "Placa fora do formato é recusada (RN05)",
            "HTTP 400 'Placa inválida'", f"HTTP {r.status_code if r is not None else e}: {str(mensagem(r))[:50] if r is not None else ''}",
            r is not None and r.status_code == 400 and "placa" in str(mensagem(r)).lower(), t)

    r, t, e = upload(base, None, "d.png", png_liso(400))
    corpo = r.json() if r is not None else {}
    reg.add("CT-107", "Negativo", "Envio sem o campo placa responde em português (RNF05)",
            "HTTP 4xx com 'mensagem' em português",
            f"HTTP {r.status_code if r is not None else e}: {str(corpo)[:70]}",
            r is not None and r.status_code in (400, 422) and "mensagem" in corpo, t)

    r, t, e = upload(base, PLACA_TESTE, "pequena.png", png_liso(150))
    reg.add("CT-108", "Valor-limite", "Imagem com 150 px (< 200 px) é recusada",
            "HTTP 400 'muito pequena'", f"HTTP {r.status_code if r is not None else e}: {mensagem(r) if r is not None else ''}",
            r is not None and r.status_code == 400, t)

    r, t, e = upload(base, PLACA_TESTE, "preta.png", png_liso(400))
    reg.add("CT-109", "Negativo", "Imagem sem disco não trava e devolve erro claro (RF15)",
            "HTTP 422 'não foi possível localizar o disco'",
            f"HTTP {r.status_code if r is not None else e}: {str(mensagem(r))[:60] if r is not None else ''}",
            r is not None and r.status_code == 422, t)

    grande = b"\x89PNG" + os.urandom(1024) * (21 * 1024)  # ~21 MB
    r, t, e = upload(base, PLACA_TESTE, "grande.png", grande)
    reg.add("CT-110", "Valor-limite", "Arquivo de 21 MB é recusado com 413 (RNF03)",
            "HTTP 413", f"HTTP {r.status_code if r is not None else e}: {str(mensagem(r))[:50] if r is not None else ''}",
            r is not None and r.status_code == 413, t)

    if imagem:
        dados = Path(imagem).read_bytes()
        r, t, e = upload(base, PLACA_TESTE, Path(imagem).name, dados, "image/jpeg")
        ok = r is not None and r.status_code == 200 and r.json().get("sucesso")
        reg.add("CT-111", "Funcional", "Upload de foto real processa e grava a viagem (UC01)",
                "HTTP 200, sucesso=true, viagem_id",
                f"HTTP {r.status_code if r is not None else e}, viagem_id={r.json().get('viagem_id') if ok else '-'}, {t / 1000:.1f} s",
                ok, t)
        if ok:
            contexto["viagem_id"] = r.json()["viagem_id"]

    if contexto["viagem_id"]:
        vid = contexto["viagem_id"]
        r, t, e = chamar("GET", f"{base}/api/v1/viagens/{vid}/pdf")
        reg.add("CT-112", "Funcional", f"Laudo PDF da viagem {vid} é gerado (UC04)",
                "HTTP 200, application/pdf, começa com %PDF",
                f"HTTP {r.status_code if r is not None else e}, {len(r.content) if r is not None else 0} bytes",
                r is not None and r.status_code == 200 and r.content.startswith(b"%PDF"), t)
    return contexto


# ========================================================== 2. segurança

def testes_seguranca(base, reg, imagem):
    print("\n== 2. Segurança ==")

    r, t, e = chamar("GET", f"{base}/api/v1/viagens")
    total_real = r.json()["total"] if r is not None and r.ok else None
    r, t, e = chamar("GET", f"{base}/api/v1/viagens", params={"placa": "' OR '1'='1"})
    reg.add("CT-201", "Segurança", "SQL Injection no filtro de placa não devolve a tabela toda",
            "HTTP 200 com 0 resultados", f"HTTP {r.status_code if r is not None else e}, total={r.json().get('total') if r is not None and r.ok else '-'} (tabela tem {total_real})",
            r is not None and r.status_code == 200 and r.json()["total"] == 0, t)

    r, t, e = chamar("GET", f"{base}/api/v1/viagens/1%20OR%201=1")
    reg.add("CT-202", "Segurança", "SQL Injection no id da viagem é barrado pela tipagem",
            "HTTP 422 (id não numérico)", f"HTTP {r.status_code if r is not None else e}",
            r is not None and r.status_code == 422, t)

    r, t, e = chamar("GET", f"{base}/temp/..%2fmain.py")
    vazou = r is not None and r.status_code == 200 and "FastAPI" in r.text
    reg.add("CT-203", "Segurança", "Path traversal em /temp não expõe o código-fonte",
            "HTTP 404", f"HTTP {r.status_code if r is not None else e}", not vazou, t)

    r, t, e = upload(base, PLACA_TESTE, "lixo.png", b"\x89PNG" + b"\x00" * 500)
    msg = str(mensagem(r)) if r is not None else ""
    vaza = any(p in msg for p in ("Traceback", "File \"", ".py", "cv2.error"))
    reg.add("CT-204", "Segurança", "Erro de upload não vaza detalhes internos (stack trace)",
            "Mensagem sem caminho de arquivo/stack", f"HTTP {r.status_code if r is not None else e}: {msg[:60]}",
            r is not None and not vaza, t)

    r, t, e = chamar("GET", f"{base}/")
    faltando = []
    if r is not None:
        for cab in ("X-Content-Type-Options", "X-Frame-Options", "Content-Security-Policy"):
            if cab not in r.headers:
                faltando.append(cab)
    reg.add("CT-205", "Segurança", "Cabeçalhos de segurança HTTP presentes (OWASP A05)",
            "X-Content-Type-Options, X-Frame-Options e CSP",
            "faltando: " + (", ".join(faltando) if faltando else "nenhum"), not faltando, t)

    r, t, e = chamar("GET", f"{base}/docs")
    reg.add("CT-206", "Segurança", "Documentação /docs da API exposta (informativo)",
            "Aceitável em uso local; desligar em produção",
            f"HTTP {r.status_code if r is not None else e}", True, t)

    if imagem:
        carga = "<IMG SRC=X ONERROR=CONSOLE.LOG(1)>"
        dados = Path(imagem).read_bytes()
        r, t, e = upload(base, carga, Path(imagem).name, dados, "image/jpeg")
        r2, _, _ = chamar("GET", f"{base}/api/v1/viagens", params={"placa": "<IMG"})
        bruto = r2 is not None and r2.ok and any("<IMG" in v["placa_veiculo"] for v in r2.json()["viagens"])
        reg.add("CT-207", "Segurança", "XSS armazenado: placa com HTML é recusada ou escapada",
                "Placa com '<' recusada (400) ou devolvida escapada",
                "aceita e devolvida crua (vulnerável)" if bruto else f"HTTP {r.status_code if r is not None else e}: {str(mensagem(r))[:50] if r is not None else ''}",
                not bruto, t)


# ======================================================== 3. performance

def medir(metodo, url, n, **kw):
    tempos, erros = [], 0
    for _ in range(n):
        r, t, e = chamar(metodo, url, **kw)
        if r is None or r.status_code >= 500:
            erros += 1
        tempos.append(t)
    return tempos, erros


def estatisticas(tempos, duracao_s, erros, total):
    ordenados = sorted(tempos)
    p95 = ordenados[max(0, int(round(0.95 * len(ordenados))) - 1)] if ordenados else 0
    return {
        "media_ms": round(statistics.mean(tempos), 1) if tempos else 0,
        "p95_ms": round(p95, 1),
        "min_ms": round(min(tempos), 1) if tempos else 0,
        "max_ms": round(max(tempos), 1) if tempos else 0,
        "throughput_rps": round(total / duracao_s, 2) if duracao_s else 0,
        "taxa_erro_pct": round(100 * erros / total, 1) if total else 0,
    }


def testes_performance(base, reg, contexto, imagem, n):
    print(f"\n== 3. Performance ({n} requisições sequenciais por rota) ==")
    rotas = [
        ("CT-301", "GET /api/health", "GET", f"{base}/api/health", {}, 2000),
        ("CT-302", "GET /api/v1/viagens (histórico)", "GET", f"{base}/api/v1/viagens", {}, 3000),
        ("CT-303", "GET / (SPA)", "GET", f"{base}/", {}, 2000),
    ]
    if contexto.get("viagem_id"):
        vid = contexto["viagem_id"]
        rotas.append(("CT-304", "GET /api/v1/viagens/{id} (detalhe)", "GET", f"{base}/api/v1/viagens/{vid}", {}, 2000))
        rotas.append(("CT-305", "GET /api/v1/viagens/{id}/pdf (laudo)", "GET", f"{base}/api/v1/viagens/{vid}/pdf", {}, 5000))
    resultados = []
    for id_, nome, metodo, url, kw, limite in rotas:
        inicio = time.perf_counter()
        tempos, erros = medir(metodo, url, n, **kw)
        est = estatisticas(tempos, time.perf_counter() - inicio, erros, n)
        est["rota"] = nome
        resultados.append(est)
        reg.add(id_, "Performance", f"{nome}: p95 abaixo de {limite} ms",
                f"p95 < {limite} ms, 0% erro",
                f"média {est['media_ms']} ms, p95 {est['p95_ms']} ms, {est['throughput_rps']} req/s",
                est["p95_ms"] < limite and erros == 0, est["media_ms"])

    if imagem:
        dados = Path(imagem).read_bytes()
        n_up = 5
        inicio = time.perf_counter()
        tempos, erros = medir("POST", f"{base}/upload-disco/", n_up,
                              data={"placa_veiculo": PLACA_TESTE},
                              files={"arquivo": (Path(imagem).name, dados, "image/jpeg")})
        est = estatisticas(tempos, time.perf_counter() - inicio, erros, n_up)
        est["rota"] = "POST /upload-disco/ (foto real)"
        resultados.append(est)
        reg.add("CT-306", "Performance", "Upload e processamento de foto real em menos de 30 s",
                "p95 < 30000 ms", f"média {est['media_ms'] / 1000:.1f} s, p95 {est['p95_ms'] / 1000:.1f} s",
                est["p95_ms"] < 30000 and erros == 0, est["media_ms"])
    return resultados


# ====================================================== 4. carga/estresse

def rodada_carga(metodo, url, usuarios, req_por_usuario, **kw):
    def usuario(_):
        res = []
        for _ in range(req_por_usuario):
            r, t, e = chamar(metodo, url, timeout=60, **kw)
            res.append((t, r is None or r.status_code >= 500))
        return res

    inicio = time.perf_counter()
    with ThreadPoolExecutor(max_workers=usuarios) as pool:
        todos = [x for lista in pool.map(usuario, range(usuarios)) for x in lista]
    duracao = time.perf_counter() - inicio
    tempos = [t for t, _ in todos]
    erros = sum(1 for _, falhou in todos if falhou)
    return estatisticas(tempos, duracao, erros, len(todos))


def testes_carga(base, reg, niveis, imagem):
    print(f"\n== 4. Carga/estresse no histórico: {niveis} usuários simultâneos ==")
    resultados = []
    for i, u in enumerate(niveis):
        est = rodada_carga("GET", f"{base}/api/v1/viagens", u, 5)
        est["usuarios"] = u
        resultados.append(est)
        reg.add(f"CT-40{i + 1}", "Carga", f"{u} usuários simultâneos no histórico (5 req cada)",
                "taxa de erro < 5% e p95 < 3000 ms",
                f"p95 {est['p95_ms']} ms, {est['throughput_rps']} req/s, erro {est['taxa_erro_pct']}%",
                est["taxa_erro_pct"] < 5 and est["p95_ms"] < 3000, est["media_ms"])

    carga_upload = []
    if imagem:
        dados = Path(imagem).read_bytes()
        niveis_up = [1, 5, 10, 20]
        print(f"\n== 4b. Estresse no upload (processamento OpenCV): {niveis_up} simultâneos ==")
        for i, u in enumerate(niveis_up):
            est = rodada_carga("POST", f"{base}/upload-disco/", u, 1,
                               data={"placa_veiculo": PLACA_TESTE},
                               files={"arquivo": (Path(imagem).name, dados, "image/jpeg")})
            est["usuarios"] = u
            carga_upload.append(est)
            reg.add(f"CT-41{i + 1}", "Estresse", f"{u} uploads simultâneos de foto real",
                    "sem erros; observar onde o tempo degrada",
                    f"média {est['media_ms'] / 1000:.1f} s, p95 {est['p95_ms'] / 1000:.1f} s, erro {est['taxa_erro_pct']}%",
                    est["taxa_erro_pct"] == 0, est["media_ms"])
        # CT-415: enquanto um upload é processado, o resto do sistema continua respondendo?
        import threading
        fio = threading.Thread(target=chamar, args=("POST", f"{base}/upload-disco/"),
                               kwargs={"data": {"placa_veiculo": PLACA_TESTE},
                                       "files": {"arquivo": (Path(imagem).name, dados, "image/jpeg")}})
        fio.start()
        time.sleep(0.3)  # dá tempo do upload começar a ser processado
        r, t, e = chamar("GET", f"{base}/api/health")
        fio.join()
        reg.add("CT-415", "Estresse", "Health check responde enquanto um upload é processado",
                "resposta em menos de 1000 ms (servidor não trava)",
                f"HTTP {r.status_code if r is not None else e}, {t:.0f} ms",
                r is not None and r.ok and t < 1000, t)
    return resultados, carga_upload


# ============================================================ gráficos

def _estilo(ax, titulo, eixo_y):
    ax.set_title(titulo, loc="left", fontsize=12, fontweight="bold", color="#111827")
    ax.set_ylabel(eixo_y, color="#4B5563")
    ax.grid(axis="y", color="#E5E7EB", linewidth=0.8)
    ax.set_axisbelow(True)
    for lado in ("top", "right", "left"):
        ax.spines[lado].set_visible(False)
    ax.spines["bottom"].set_color("#9CA3AF")
    ax.tick_params(colors="#4B5563")


def grafico_barras(rotulos, valores, titulo, eixo_y, arquivo, sufixo=""):
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=120)
    barras = ax.bar(rotulos, valores, color=COR_SERIE, width=0.55)
    for b, v in zip(barras, valores):
        ax.annotate(f"{v:g}{sufixo}", (b.get_x() + b.get_width() / 2, b.get_height()),
                    ha="center", va="bottom", fontsize=9, color="#111827",
                    xytext=(0, 3), textcoords="offset points")
    _estilo(ax, titulo, eixo_y)
    plt.xticks(rotation=12, ha="right")
    fig.tight_layout()
    fig.savefig(arquivo)
    plt.close(fig)


def grafico_linha(x, y, titulo, eixo_x, eixo_y, arquivo):
    fig, ax = plt.subplots(figsize=(8, 4.2), dpi=120)
    ax.plot(x, y, color=COR_SERIE, linewidth=2, marker="o", markersize=7)
    for xi, yi in zip(x, y):
        ax.annotate(f"{yi:g}", (xi, yi), ha="center", va="bottom", fontsize=9,
                    xytext=(0, 6), textcoords="offset points")
    _estilo(ax, titulo, eixo_y)
    ax.set_xlabel(eixo_x, color="#4B5563")
    ax.set_xticks(x)
    ax.set_ylim(0, max(y) * 1.18 if max(y) > 0 else 1)
    fig.tight_layout()
    fig.savefig(arquivo)
    plt.close(fig)


def gerar_graficos(pasta, perf, carga, carga_up):
    if plt is None:
        print("  (matplotlib não instalado: gráficos não gerados)")
        return []
    arquivos = []
    if perf:
        rapidas = [p for p in perf if "upload" not in p["rota"]]
        rot = [p["rota"].split(" (")[0].replace("GET ", "") for p in rapidas]
        grafico_barras(rot, [p["media_ms"] for p in rapidas], "Tempo médio por rota",
                       "milissegundos", pasta / "perf_tempo_medio.png", " ms")
        grafico_barras(rot, [p["p95_ms"] for p in rapidas], "Tempo p95 por rota",
                       "milissegundos", pasta / "perf_p95.png", " ms")
        grafico_barras(rot, [p["throughput_rps"] for p in rapidas], "Throughput por rota (sequencial)",
                       "requisições por segundo", pasta / "perf_throughput.png")
        arquivos += ["perf_tempo_medio.png", "perf_p95.png", "perf_throughput.png"]
    if carga:
        u = [c["usuarios"] for c in carga]
        grafico_linha(u, [c["p95_ms"] for c in carga], "Histórico sob carga: p95 por usuários",
                      "usuários simultâneos", "p95 (ms)", pasta / "carga_p95.png")
        grafico_linha(u, [c["throughput_rps"] for c in carga], "Histórico sob carga: throughput",
                      "usuários simultâneos", "requisições por segundo", pasta / "carga_throughput.png")
        grafico_linha(u, [c["taxa_erro_pct"] for c in carga], "Histórico sob carga: taxa de erro",
                      "usuários simultâneos", "% de erros", pasta / "carga_erros.png")
        arquivos += ["carga_p95.png", "carga_throughput.png", "carga_erros.png"]
    if carga_up:
        u = [c["usuarios"] for c in carga_up]
        grafico_linha(u, [round(c["media_ms"] / 1000, 1) for c in carga_up],
                      "Upload sob estresse: tempo médio", "uploads simultâneos",
                      "segundos", pasta / "estresse_upload.png")
        arquivos.append("estresse_upload.png")
    return arquivos


# ============================================================ relatório

def ambiente():
    return {
        "Data/hora": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        "Sistema": f"{platform.system()} {platform.release()}",
        "Python": platform.python_version(),
        "CPU (núcleos)": str(os.cpu_count()),
        "Máquina": platform.node(),
    }


def salvar(pasta, reg, perf, carga, carga_up, graficos, url):
    with open(pasta / "resultados.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(reg.casos[0].keys()), delimiter=";")
        w.writeheader()
        w.writerows(reg.casos)
    (pasta / "resultados.json").write_text(json.dumps(
        {"ambiente": ambiente(), "url": url, "casos": reg.casos, "performance": perf,
         "carga_historico": carga, "estresse_upload": carga_up}, ensure_ascii=False, indent=2),
        encoding="utf-8")

    passou = sum(c["status"] == "Passou" for c in reg.casos)
    falhou = len(reg.casos) - passou
    linhas = "".join(
        f"<tr><td>{c['id']}</td><td>{html.escape(c['categoria'])}</td>"
        f"<td>{html.escape(c['descricao'])}</td><td>{html.escape(str(c['esperado']))}</td>"
        f"<td>{html.escape(str(c['obtido']))}</td>"
        f"<td class='{'ok' if c['status'] == 'Passou' else 'falha'}'>"
        f"{'✔' if c['status'] == 'Passou' else '✘'} {c['status']}</td>"
        f"<td>{c['data_hora']}</td></tr>"
        for c in reg.casos)

    def tabela(dados, chave, titulo):
        if not dados:
            return ""
        cab = "".join(f"<th>{k}</th>" for k in dados[0])
        corpo = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in d.values()) + "</tr>" for d in dados)
        return f"<h2>{titulo}</h2><table><tr>{cab}</tr>{corpo}</table>"

    amb = "".join(f"<li><b>{k}:</b> {html.escape(v)}</li>" for k, v in ambiente().items())
    imgs = "".join(f"<img src='{g}' alt='{g}'>" for g in graficos)
    (pasta / "relatorio.html").write_text(f"""<!doctype html><html lang="pt-br"><meta charset="utf-8">
<title>Relatório de testes CronoScan</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;margin:24px;color:#111827;background:#fff}}
h1{{margin-bottom:4px}} h2{{margin-top:32px;border-bottom:2px solid #E5E7EB;padding-bottom:4px}}
table{{border-collapse:collapse;width:100%;font-size:13px}}
td,th{{border:1px solid #E5E7EB;padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#F3F4F6}} .ok{{color:#047857;font-weight:600}} .falha{{color:#B91C1C;font-weight:600}}
.resumo span{{display:inline-block;margin-right:24px;font-size:18px}}
img{{max-width:48%;margin:8px 1% 8px 0;border:1px solid #E5E7EB}}
</style>
<h1>Relatório de testes do CronoScan</h1>
<p>Gerado pela ferramenta própria <code>testador_cronoscan.py</code> contra <code>{html.escape(url)}</code></p>
<ul>{amb}</ul>
<div class="resumo"><span>Total: <b>{len(reg.casos)}</b></span>
<span class="ok">✔ Passaram: {passou}</span><span class="falha">✘ Falharam: {falhou}</span></div>
<h2>Casos executados</h2>
<table><tr><th>ID</th><th>Tipo</th><th>Descrição</th><th>Esperado</th><th>Obtido</th><th>Status</th><th>Data/hora</th></tr>{linhas}</table>
{tabela(perf, 'rota', 'Performance (requisições sequenciais)')}
{tabela(carga, 'usuarios', 'Carga no histórico (usuários simultâneos)')}
{tabela(carga_up, 'usuarios', 'Estresse no upload (uploads simultâneos)')}
<h2>Gráficos</h2>{imgs or '<p>Sem gráficos.</p>'}
</html>""", encoding="utf-8")
    return passou, falhou


# ================================================================= main

def main():
    ap = argparse.ArgumentParser(description="Ferramenta de testes do CronoScan")
    ap.add_argument("--url", default="http://127.0.0.1:8081")
    padrao = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "disco_reto.png"
    ap.add_argument("--imagem", default=str(padrao) if padrao.is_file() else None,
                    help="foto de um disco para testar o upload com sucesso "
                         "(padrão: tests/fixtures/disco_reto.png)")
    ap.add_argument("--saida", default="evidencias")
    ap.add_argument("--carga", default="50,100,200", help="níveis de usuários simultâneos")
    ap.add_argument("--repeticoes", type=int, default=50, help="requisições por rota na performance")
    ap.add_argument("--rapido", action="store_true", help="pula performance e carga")
    args = ap.parse_args()
    base = args.url.rstrip("/")

    r, _, e = chamar("GET", f"{base}/api/health", timeout=5)
    if r is None:
        print(f"Servidor não respondeu em {base}. Ligue com 'python main.py' antes. ({e})")
        sys.exit(2)
    if args.imagem and not Path(args.imagem).is_file():
        print(f"Imagem não encontrada: {args.imagem}")
        sys.exit(2)

    pasta = Path(args.saida) / datetime.now().strftime("execucao_%Y-%m-%d_%H-%M-%S")
    pasta.mkdir(parents=True, exist_ok=True)
    print(f"Testando {base}  ->  evidências em {pasta}")

    reg = Registro()
    contexto = testes_funcionais(base, reg, args.imagem)
    testes_seguranca(base, reg, args.imagem)
    perf, carga, carga_up = [], [], []
    if not args.rapido:
        perf = testes_performance(base, reg, contexto, args.imagem, args.repeticoes)
        niveis = [int(x) for x in args.carga.split(",") if x.strip()]
        carga, carga_up = testes_carga(base, reg, niveis, args.imagem)

    graficos = gerar_graficos(pasta, perf, carga, carga_up)
    passou, falhou = salvar(pasta, reg, perf, carga, carga_up, graficos, base)
    print(f"\nTotal {passou + falhou} | Passaram {passou} | Falharam {falhou}")
    print(f"Abra o relatório: {pasta / 'relatorio.html'}")
    sys.exit(1 if falhou else 0)


if __name__ == "__main__":
    main()
