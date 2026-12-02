"""
Testes de integração entre camadas do CronoScan.

- API <-> banco: o que a API grava aparece no histórico/detalhe (SQLite temporário).
- API <-> analisador <-> banco: upload com leitor de imagem simulado (stub) grava
  viagem e infrações calculadas pelo AnalisadorDisco real.
- API <-> gerador de PDF: o laudo de uma viagem gravada é um PDF válido.
- Fluxos de erro do upload (RF15 / RNF03 / RNF05).

Usa um banco SQLite novo em pasta temporária: o tacografos.db de vocês não é tocado.

Rodar:  pytest tests/integracao -v
"""

import time
from datetime import datetime
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import main
from core.database import Base, Infracao, LeituraViagem, get_db


# ------------------------------------------------------------------ fixtures

@pytest.fixture
def banco(tmp_path):
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'teste.db').as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def cliente(banco):
    def get_db_teste():
        db = banco()
        try:
            yield db
        finally:
            db.close()

    main.app.dependency_overrides[get_db] = get_db_teste
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def png(largura, altura, cor=0):
    ok, buf = cv2.imencode(".png", np.full((altura, largura, 3), cor, np.uint8))
    assert ok
    return buf.tobytes()


def inserir_viagem(banco, placa="ABC1D23", infracoes=()):
    db = banco()
    v = LeituraViagem(
        placa_veiculo=placa,
        data_processamento=datetime.now(),
        distancia_total_km=120.5,
        velocidade_maxima=92.0,
    )
    db.add(v)
    db.flush()
    for tipo, ini, fim, vel in infracoes:
        db.add(Infracao(viagem_id=v.id, tipo_infracao=tipo, hora_inicio=ini,
                        hora_fim=fim, velocidade_registrada=vel))
    db.commit()
    vid = v.id
    db.close()
    return vid


@pytest.fixture
def leitor_simulado(monkeypatch, tmp_path):
    """Troca só a visão computacional por uma curva conhecida.

    Curva: 0-9h parado, 9h-10h a 60 km/h, 10h00-10h04 a 95 km/h, resto parado.
    """
    velocidades = [0.0] * 540 + [60.0] * 60 + [95.0] * 5 + [0.0] * 835
    curva = [{"hora": f"{i // 60:02d}:{i % 60:02d}", "velocidade_kmh": v}
             for i, v in enumerate(velocidades)]
    imagem = tmp_path / "desdobrada.png"
    cv2.imwrite(str(imagem), np.zeros((50, 200, 3), np.uint8))

    resultado = SimpleNamespace(
        imagem_desdobrada=np.zeros((50, 200, 3), np.uint8),
        circulo=SimpleNamespace(centro_x=500, centro_y=500, raio=400),
        largura_px=200, altura_px=50, avisos=[], nota_aneis=0.9, escala_radial=1.0,
    )
    monkeypatch.setattr(main.leitor, "processar", lambda dados: resultado)
    monkeypatch.setattr(main.leitor, "salvar_imagem_desdobrada",
                        lambda img, nome_base=None: imagem)
    monkeypatch.setattr(main.leitor, "extrair_curva_velocidade", lambda r: curva)
    # zigue-zague "ilegível": a API cai na distância calculada pela velocidade
    monkeypatch.setattr(main.leitor, "medir_distancia_zigue_zague",
                        lambda r: SimpleNamespace(km=None))


# ---------------------------------------------------------- saúde e interface

def test_ct023_health_responde_ok_em_menos_de_2s(cliente):
    inicio = time.perf_counter()
    r = cliente.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert time.perf_counter() - inicio < 2.0  # RNF01


def test_ct024_raiz_entrega_a_spa(cliente):
    r = cliente.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]


# ------------------------------------------------- upload: fluxos de erro

def test_ct025_upload_de_arquivo_que_nao_e_imagem_retorna_400(cliente):
    r = cliente.post("/upload-disco/", data={"placa_veiculo": "ABC1D23"},
                     files={"arquivo": ("notas.txt", b"ola", "text/plain")})
    assert r.status_code == 400
    assert "imagem" in r.json()["mensagem"].lower()


def test_ct026_upload_de_arquivo_vazio_retorna_400(cliente):
    r = cliente.post("/upload-disco/", data={"placa_veiculo": "ABC1D23"},
                     files={"arquivo": ("vazio.png", b"", "image/png")})
    assert r.status_code == 400
    assert "vazio" in r.json()["mensagem"].lower()


def test_ct027_placa_em_branco_retorna_400(cliente):
    r = cliente.post("/upload-disco/", data={"placa_veiculo": "   "},
                     files={"arquivo": ("d.png", png(400, 400), "image/png")})
    assert r.status_code == 400
    assert "placa" in r.json()["mensagem"].lower()


def test_ct028_sem_campo_placa_responde_em_portugues(cliente):
    """RNF05: toda mensagem de erro em português.

    FALHA na versão atual (DEF-03): a validação automática do FastAPI devolve
    {"detail": [{"msg": "Field required", ...}]} em inglês.
    """
    r = cliente.post("/upload-disco/",
                     files={"arquivo": ("d.png", png(400, 400), "image/png")})
    assert r.status_code == 422
    assert "mensagem" in r.json(), r.json()


def test_ct029_imagem_menor_que_200px_retorna_400(cliente):
    r = cliente.post("/upload-disco/", data={"placa_veiculo": "ABC1D23"},
                     files={"arquivo": ("p.png", png(150, 150), "image/png")})
    assert r.status_code == 400
    assert "pequena" in r.json()["mensagem"].lower()


def test_ct030_imagem_sem_disco_retorna_422_e_nao_grava(cliente, banco):
    r = cliente.post("/upload-disco/", data={"placa_veiculo": "ABC1D23"},
                     files={"arquivo": ("preta.png", png(400, 400), "image/png")})
    assert r.status_code == 422
    assert r.json()["sucesso"] is False
    assert "disco" in r.json()["mensagem"].lower()
    db = banco()
    assert db.execute(select(LeituraViagem)).first() is None
    db.close()


def test_ct031_arquivo_maior_que_20mb_retorna_413(cliente):
    """RNF03: acima de 20 MB deve recusar com HTTP 413.

    FALHA na versão atual (DEF-02): main.py não verifica o tamanho do arquivo.
    """
    grande = b"\x89PNG" + b"0" * (21 * 1024 * 1024)
    r = cliente.post("/upload-disco/", data={"placa_veiculo": "ABC1D23"},
                     files={"arquivo": ("grande.png", grande, "image/png")})
    assert r.status_code == 413


# --------------------------- upload com sucesso: API <-> analisador <-> banco

def test_ct032_upload_valido_grava_viagem_e_infracoes(cliente, banco, leitor_simulado):
    r = cliente.post("/upload-disco/", data={"placa_veiculo": "abc1d23"},
                     files={"arquivo": ("disco.jpg", png(400, 400), "image/jpeg")})
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["sucesso"] is True
    assert corpo["placa_veiculo"] == "ABC1D23"  # placa normalizada
    assert corpo["resumo_viagem"]["distancia_estimada_km"] == pytest.approx(67.92, abs=0.01)
    assert corpo["resumo_viagem"]["distancia_metodo"] == "velocidade"
    assert any("zigue-zague" in a for a in corpo["avisos"])  # usuário é avisado
    tipos = sorted(i["tipo"] for i in corpo["infracoes"])
    assert tipos == ["excesso_velocidade", "parada_prolongada", "parada_prolongada"]

    db = banco()
    viagem = db.get(LeituraViagem, corpo["viagem_id"])
    assert viagem is not None
    assert len(viagem.infracoes) == 3
    assert viagem.caminho_imagem == "desdobrada.png"  # imagem ligada a ESTA viagem
    db.close()


def test_ct033_viagem_enviada_aparece_no_historico(cliente, leitor_simulado):
    cliente.post("/upload-disco/", data={"placa_veiculo": "XYZ9K88"},
                 files={"arquivo": ("disco.jpg", png(400, 400), "image/jpeg")})
    r = cliente.get("/api/v1/viagens")
    assert r.status_code == 200
    assert r.json()["total"] == 1
    assert r.json()["viagens"][0]["placa_veiculo"] == "XYZ9K88"
    assert r.json()["viagens"][0]["total_infracoes"] == 3


# ------------------------------------------------- histórico e detalhe (UC02/03)

def test_ct034_filtro_por_placa_parcial_e_sem_maiusculas(cliente, banco):
    inserir_viagem(banco, "ABC1D23")
    inserir_viagem(banco, "QWE4R56")
    r = cliente.get("/api/v1/viagens", params={"placa": "abc"})
    assert r.json()["total"] == 1
    assert r.json()["viagens"][0]["placa_veiculo"] == "ABC1D23"


def test_ct035_detalhe_da_viagem_traz_infracoes(cliente, banco):
    vid = inserir_viagem(banco, infracoes=[("excesso_velocidade", "10:00", "10:04", 95.0)])
    r = cliente.get(f"/api/v1/viagens/{vid}")
    assert r.status_code == 200
    assert r.json()["total_infracoes"] == 1
    assert r.json()["infracoes"][0]["hora_inicio"] == "10:00"


def test_ct036_detalhe_de_viagem_inexistente_retorna_404(cliente):
    r = cliente.get("/api/v1/viagens/99999")
    assert r.status_code == 404
    assert "não encontrada" in r.json()["mensagem"]


# ----------------------------------------------------------- laudo PDF (UC04)

def test_ct037_pdf_de_viagem_gravada_e_um_pdf_valido(cliente, banco):
    vid = inserir_viagem(banco, infracoes=[("parada_prolongada", "00:00", "07:58", 0.0)])
    r = cliente.get(f"/api/v1/viagens/{vid}/pdf")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")


def test_ct038_pdf_de_viagem_inexistente_retorna_404(cliente):
    r = cliente.get("/api/v1/viagens/99999/pdf")
    assert r.status_code == 404


# --------------------------------------------------------------- segurança

def test_ct039_sql_injection_no_filtro_de_placa_nao_vaza_dados(cliente, banco):
    inserir_viagem(banco, "ABC1D23")
    r = cliente.get("/api/v1/viagens", params={"placa": "' OR 1=1 --"})
    assert r.status_code == 200
    assert r.json()["total"] == 0  # o ORM parametriza a consulta
    assert cliente.get("/api/v1/viagens").json()["total"] == 1  # tabela intacta


# -------------------------------------------------------------- banco (RN09)

def test_ct040_excluir_viagem_remove_infracoes_em_cascata(banco):
    vid = inserir_viagem(banco, infracoes=[("excesso_velocidade", "10:00", "10:04", 95.0),
                                           ("parada_prolongada", "11:00", "11:30", 0.0)])
    db = banco()
    db.delete(db.get(LeituraViagem, vid))
    db.commit()
    assert db.execute(select(Infracao)).first() is None
    db.close()


# ------------------------------------------------------------- RNF02 volume

def test_ct045_historico_com_500_registros_responde_em_menos_de_3s(cliente, banco):
    db = banco()
    db.add_all([LeituraViagem(placa_veiculo=f"VOL{i:04d}", data_processamento=datetime.now(),
                              distancia_total_km=100.0, velocidade_maxima=80.0)
                for i in range(500)])
    db.commit()
    db.close()
    inicio = time.perf_counter()
    r = cliente.get("/api/v1/viagens")
    duracao = time.perf_counter() - inicio
    assert r.status_code == 200
    assert r.json()["total"] == 500
    assert duracao < 3.0, f"levou {duracao:.2f} s"


# --------------------------------------- validação da placa (RN05 / DEF-05)

@pytest.mark.parametrize("placa", ["ABC-1234", "ABC1234", "ABC1D23", "abc1d23"])
def test_ct046_placas_validas_sao_aceitas(cliente, leitor_simulado, placa):
    r = cliente.post("/upload-disco/", data={"placa_veiculo": placa},
                     files={"arquivo": ("disco.png", png(400, 400), "image/png")})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("placa", ["AB1234", "ABCD1234", "1234ABC", "ABC-12345"])
def test_ct047_placas_fora_do_formato_sao_recusadas(cliente, leitor_simulado, placa):
    r = cliente.post("/upload-disco/", data={"placa_veiculo": placa},
                     files={"arquivo": ("disco.png", png(400, 400), "image/png")})
    assert r.status_code == 400
    assert "placa inválida" in r.json()["mensagem"].lower()


def test_ct048_placa_com_html_e_recusada_xss(cliente, banco, leitor_simulado):
    """Regressão do DEF-05: antes a placa <B>XSS</B> era gravada; agora a API recusa."""
    r = cliente.post("/upload-disco/", data={"placa_veiculo": "<B>XSS</B>"},
                     files={"arquivo": ("disco.png", png(400, 400), "image/png")})
    assert r.status_code == 400
    db = banco()
    assert db.execute(select(LeituraViagem)).first() is None
    db.close()


def test_ct049_viagem_sem_imagem_nao_usa_imagem_de_outra(cliente, banco, tmp_path, monkeypatch):
    """Regressão do DEF-07: o laudo/detalhe só usa a imagem gravada para a própria viagem."""
    pasta = tmp_path / "temp"
    pasta.mkdir()
    cv2.imwrite(str(pasta / "outra_viagem.png"), np.zeros((50, 200, 3), np.uint8))
    monkeypatch.setattr(main, "PASTA_TEMP", pasta)
    vid = inserir_viagem(banco)  # gravada sem caminho_imagem
    assert cliente.get(f"/api/v1/viagens/{vid}").json()["imagem_desdobrada"] is None
    r = cliente.get(f"/api/v1/viagens/{vid}/pdf")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
