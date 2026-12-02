"""
Testes unitários das regras de negócio (core/analisador.py).

Cobrem RN01 (limite 80 km/h), RN02 (parada > 10 min com v <= 0,5 km/h),
RN03 (excesso só conta com 2 min ou mais) e o cálculo de distância.
Cada teste traz no nome o ID do caso de teste da planilha (CT-xxx).

Rodar:  pytest tests/unit -v
"""

import pytest

from core.analisador import AnalisadorDisco


def curva(velocidades):
    """Monta uma curva no formato do LeitorDisco: 1 ponto por minuto."""
    return [
        {"hora": f"{i // 60:02d}:{i % 60:02d}", "velocidade_kmh": v}
        for i, v in enumerate(velocidades)
    ]


@pytest.fixture
def analisador():
    return AnalisadorDisco()


def excessos(resultado):
    return [i for i in resultado["infracoes"] if i["tipo"] == "excesso_velocidade"]


def paradas(resultado):
    return [i for i in resultado["infracoes"] if i["tipo"] == "parada_prolongada"]


# ---------------------------------------------------------------- RN01 limite

def test_ct001_velocidade_abaixo_do_limite_nao_gera_excesso(analisador):
    r = analisador.analisar_infracoes(curva([50] * 5 + [79.9] * 5 + [50] * 5))
    assert excessos(r) == []


def test_ct002_velocidade_exatamente_no_limite_nao_gera_excesso(analisador):
    # Código usa "> limite": 80,0 é permitido. (O slide diz ">= 80": divergência
    # documentada no relatório de defeitos como DEF-04.)
    r = analisador.analisar_infracoes(curva([50] * 5 + [80.0] * 5 + [50] * 5))
    assert excessos(r) == []


def test_ct003_velocidade_acima_do_limite_por_3_min_gera_excesso(analisador):
    r = analisador.analisar_infracoes(curva([50] * 5 + [80.1, 95.0, 85.0] + [50] * 5))
    ex = excessos(r)
    assert len(ex) == 1
    assert ex[0]["hora_inicio"] == "00:05"
    assert ex[0]["hora_fim"] == "00:07"
    assert ex[0]["velocidade_maxima_kmh"] == 95.0
    assert ex[0]["duracao_minutos"] == 3


def test_ct004_dois_trechos_de_excesso_separados_geram_duas_infracoes(analisador):
    r = analisador.analisar_infracoes(curva([90] * 3 + [60] * 5 + [100] * 4))
    assert len(excessos(r)) == 2


def test_ct005_excesso_ate_o_fim_da_curva_e_fechado(analisador):
    r = analisador.analisar_infracoes(curva([60] * 5 + [90] * 3))
    ex = excessos(r)
    assert len(ex) == 1
    assert ex[0]["hora_fim"] == "00:07"


def test_ct006_limite_personalizado_e_respeitado(analisador):
    r = analisador.analisar_infracoes(curva([70] * 5), limite_velocidade=60)
    assert len(excessos(r)) == 1


# ------------------------------------------------------- RN03 pico de 1 minuto

def test_ct007_pico_isolado_de_1_minuto_nao_gera_excesso(analisador):
    """RN03: pico de 1 minuto acima do limite NÃO pode gerar infração.

    Este teste FALHA na versão atual do código (DEF-01): _detectar_excessos
    não verifica a duração mínima de 2 minutos.
    """
    r = analisador.analisar_infracoes(curva([50] * 5 + [120] + [50] * 5))
    assert excessos(r) == []


def test_ct008_excesso_de_exatamente_2_minutos_gera_infracao(analisador):
    r = analisador.analisar_infracoes(curva([50] * 5 + [90, 90] + [50] * 5))
    assert len(excessos(r)) == 1


# ------------------------------------------------------------- RN02 paradas

def test_ct009_parada_de_10_minutos_nao_gera_infracao(analisador):
    r = analisador.analisar_infracoes(curva([40] + [0] * 10 + [40]))
    assert paradas(r) == []


def test_ct010_parada_de_11_minutos_gera_infracao(analisador):
    r = analisador.analisar_infracoes(curva([40] + [0] * 11 + [40]))
    p = paradas(r)
    assert len(p) == 1
    assert p[0]["duracao_minutos"] == 11
    assert p[0]["hora_inicio"] == "00:01"


def test_ct011_velocidade_05_conta_como_parado(analisador):
    r = analisador.analisar_infracoes(curva([40] + [0.5] * 11 + [40]))
    assert len(paradas(r)) == 1


def test_ct012_velocidade_06_nao_conta_como_parado(analisador):
    r = analisador.analisar_infracoes(curva([40] + [0.6] * 11 + [40]))
    assert paradas(r) == []


def test_ct013_parada_ate_o_fim_da_curva_e_detectada(analisador):
    r = analisador.analisar_infracoes(curva([60] * 3 + [0] * 20))
    assert len(paradas(r)) == 1


def test_ct014_minutos_de_parada_configuravel():
    a = AnalisadorDisco(minutos_parada_prolongada=5)
    r = a.analisar_infracoes(curva([40] + [0] * 6 + [40]))
    assert len(paradas(r)) == 1


# --------------------------------------------------------- resumo / distância

def test_ct015_distancia_60kmh_por_60min_e_60km(analisador):
    r = analisador.analisar_infracoes(curva([60] * 60))
    assert r["resumo"]["distancia_estimada_km"] == pytest.approx(60.0)


def test_ct016_resumo_tem_maxima_media_e_totais(analisador):
    r = analisador.analisar_infracoes(curva([0] * 12 + [100] * 3 + [50] * 5))
    res = r["resumo"]
    assert res["velocidade_maxima_kmh"] == 100.0
    assert res["velocidade_media_kmh"] == pytest.approx(27.5, abs=0.1)
    assert res["total_pontos"] == 20
    assert res["total_excessos"] == 1
    assert res["total_paradas_prolongadas"] == 1
    assert res["total_infracoes"] == 2


def test_ct017_curva_vazia_devolve_resumo_zerado(analisador):
    r = analisador.analisar_infracoes([])
    assert r["infracoes"] == []
    assert r["resumo"]["distancia_estimada_km"] == 0.0
    assert r["resumo"]["total_pontos"] == 0


def test_ct018_jornada_de_24h_completa(analisador):
    # madrugada parada, viagem de 8h a 60 km/h, tarde parada
    v = [0] * 480 + [60] * 480 + [0] * 480
    r = analisador.analisar_infracoes(curva(v))
    assert r["resumo"]["total_pontos"] == 1440
    assert r["resumo"]["distancia_estimada_km"] == pytest.approx(480.0)
    assert len(paradas(r)) == 2


# ------------------------------------------------------ entradas inválidas

def test_ct019_limite_zero_ou_negativo_e_rejeitado(analisador):
    with pytest.raises(ValueError):
        analisador.analisar_infracoes(curva([50]), limite_velocidade=0)


def test_ct020_ponto_sem_hora_e_rejeitado(analisador):
    with pytest.raises(TypeError):
        analisador.analisar_infracoes([{"velocidade_kmh": 50}])


def test_ct021_velocidade_texto_e_rejeitada(analisador):
    with pytest.raises(TypeError):
        analisador.analisar_infracoes([{"hora": "00:00", "velocidade_kmh": "50"}])


def test_ct022_construtor_rejeita_parametros_invalidos():
    with pytest.raises(ValueError):
        AnalisadorDisco(minutos_parada_prolongada=0)
    with pytest.raises(ValueError):
        AnalisadorDisco(tolerancia_parado_kmh=-1)
