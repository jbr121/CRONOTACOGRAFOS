# Guia de testes do CronoScan (M3), passo a passo

Feito para o código do `master` de 13/11 (front em Angular, validação de placa,
imagem gravada por viagem). Todos os comandos são para o **PowerShell do Windows**.

> Regra de ouro: **toda evidência sai da execução de vocês**. Nada de print editado
> ou copiado: o enunciado dá zero para evidência forjada.

---

## PARTE 0: Montar tudo (faz uma vez só, ~15 min)

1. Descompacte o `testes_cronoscan.zip` **dentro da pasta do projeto**, ao lado do
   `main.py`. Se o Windows perguntar se quer mesclar a pasta `tests`, diga **Sim**
   (os testes do seu parceiro continuam lá, os nossos entram em `tests/unit`,
   `tests/integracao` e `tests/e2e`).
2. Abra a pasta do projeto no Explorador, clique na barra de endereço, digite
   `powershell` e aperte Enter. Abre um terminal já na pasta certa.
3. Instale as dependências (copie e cole uma linha por vez):

   ```powershell
   pip install -r requirements.txt
   pip install -r requirements-testes.txt
   python -m playwright install chromium
   ```

4. Crie a pasta de evidências: `mkdir evidencias`
5. Teste se o sistema liga: `python main.py` → abra `http://127.0.0.1:8081` no
   navegador → deve aparecer a tela do CronoScan. Feche com **Ctrl + C**.

**Precisa de uma foto de disco?** Não. O seu parceiro deixou discos sintéticos em
`tests/fixtures/`. Os testes usam o `disco_reto.png` sozinhos.

### Como tirar print com data e hora (vale para o trabalho todo)

- **Print:** `Windows + PrtScn` tira a tela inteira (com o relógio da barra de tarefas)
  e salva em `Imagens\Capturas de Tela`.
- **Vídeo:** abra a **Ferramenta de Captura** (Snipping Tool), escolha o modo vídeo,
  selecione a tela inteira **incluindo o relógio** e grave.
- Renomeie cada arquivo com o ID do caso: `CT-007_falhou_antes.png`,
  `CT-007_passou_depois.png`…

---

## PARTE 1: Testes unitários + cobertura (5 min, não precisa ligar o servidor)

```powershell
pytest tests/unit --cov=core.analisador --cov-report=term --cov-report=html:evidencias/cobertura
```

**O que vai aparecer:** 21 testes `PASSED` e **1 `FAILED`** (o
`test_ct007_pico_isolado_de_1_minuto`). Isso é esperado: é um **bug real** do
sistema (DEF-01). Embaixo aparece uma tabela com a **% de cobertura** do analisador
(passa bem dos 60% exigidos).

**Evidência:**
- 📸 Print do terminal com o resultado e a cobertura → `01_Unitarios/CT-001_a_022_execucao.png`
- 📸 Abra `evidencias/cobertura/index.html` no navegador e tire um print → `01_Unitarios/cobertura.png`
- 📁 Copie a pasta `evidencias/cobertura` inteira para o Drive também.

**NÃO corrija o bug ainda.** A correção é feita na Parte 8, para gerar o "antes e depois".

---

## PARTE 2: Testes de integração com pytest (2 min, sem servidor)

```powershell
pytest tests/integracao --junitxml=evidencias/integracao_pytest.xml
```

**O que vai aparecer:** a maioria `PASSED` e 2 `FAILED` esperados:
- `ct028` → erro em inglês quando falta a placa (DEF-03)
- `ct031` → arquivo de 21 MB não é recusado (DEF-02)

Esses testes usam um banco temporário: **o seu `tacografos.db` não é mexido**.

**Evidência:** 📸 print do terminal → `02_Integracao/pytest_execucao.png` e o
arquivo `evidencias/integracao_pytest.xml` (é o "relatório de execução").

Rode também os testes do seu parceiro (leitura de imagem) e tire print:

```powershell
pytest tests/test_fixtures_disco.py tests/test_processador_imagem.py
```

---

## PARTE 3: Integração com Postman (10 min, servidor ligado)

O enunciado pede "coleção exportada e relatório de execução". É aqui.

1. Terminal 1: `python main.py` (deixe aberto o tempo todo daqui pra frente).
2. Baixe e abra o **Postman** (postman.com/downloads, grátis).
3. **Import** → escolha `postman/CronoScan.postman_collection.json`.
4. Nas requisições **CT-061, CT-066 e CT-067** (as de upload): aba **Body**, no
   campo `arquivo`, clique em **Select Files** e escolha `tests/fixtures/disco_reto.png`.
5. Clique com o botão direito na coleção → **Run collection** → **Run**.
6. Deve dar tudo verde (10 requisições, 23 verificações).

**Evidência:**
- 📸 Print da tela de resultado do Runner → `02_Integracao/postman_runner.png`
- No Runner, clique em **Export Results** → salve o `.json` → `02_Integracao/`
- Na coleção: **⋯ → Export** → salve o `.json` → `02_Integracao/` (a "coleção exportada")

---

## PARTE 4: E2E com Playwright, o navegador sozinho (5 min, servidor ligado)

Terminal 2 (abra outro PowerShell na mesma pasta):

```powershell
$env:E2E_VISIVEL="1"
pytest tests/e2e
```

Com `E2E_VISIVEL=1` o Chrome **abre na sua frente** e clica sozinho, devagar,
como um usuário. São 6 testes:

| Teste | O que faz |
|---|---|
| CT-041 | placa + foto → analisa → resultado → histórico → PDF |
| CT-042 | foto sem disco → mostra o erro → troca a foto e continua |
| CT-043 | filtra o histórico, filtra placa inexistente, limpa, abre detalhes |
| CT-044 | placa inválida e `<B>XSS</B>` bloqueiam o botão Analisar |
| CT-050 | abre o sistema como um **iPhone** (teste mobile) |
| CT-051 | aperta F5 no histórico e continua funcionando |

**Evidência:** **já é gerada sozinha** em `evidencias/e2e/<nome do teste>/`:
um vídeo `.webm` e prints com data e hora no nome. Copie tudo para
`03_E2E/`. Se quiser, grave a tela enquanto roda (fica ótimo como plano B).

---

## PARTE 5: Ferramenta própria: performance, carga e segurança (10 min, servidor ligado)

```powershell
python ferramenta/testador_cronoscan.py
```

Ela faz uns 34 testes sozinha, em 4 blocos, e no fim mostra o caminho do relatório.
Leva uns 3 a 5 minutos (o estresse com 20 uploads é a parte demorada).

**O que esperar:**
- Funcionais e segurança: quase tudo OK. Falhas esperadas: CT-107 (DEF-03),
  CT-110 (DEF-02) e CT-205 (DEF-06).
- Performance: tudo rápido (milissegundos).
- Carga no histórico com 50/100/200 usuários: aguenta, 0% de erro.
- **Estresse no upload:** o tempo sobe quase em linha reta (1 → 5 → 10 → 20 uploads).
  **CT-415 falha:** enquanto uma foto é processada, o servidor inteiro fica travado
  (DEF-08). Este é o **gargalo** que o enunciado pede para analisar.

**Evidência:** a pasta `evidencias/execucao_<data>_<hora>/` tem `relatorio.html`, os
gráficos `.png` e o `resultados.csv`. Copie:
- `perf_*.png` + `relatorio.html` → `04_Performance/`
- `carga_*.png` + `estresse_upload.png` → `05_Carga_Estresse/`
- 📸 print do `relatorio.html` aberto na parte de segurança → `06_Seguranca/`

---

## PARTE 6: Segurança com OWASP ZAP (20 min, servidor ligado)

1. Instale o ZAP em **zaproxy.org/download** (precisa do Java; o instalador avisa).
2. Abra → **Automated Scan** → URL `http://127.0.0.1:8081` → **Attack**.
3. Espere terminar (barra de progresso embaixo).
4. **Report → Generate Report → formato HTML** → salve em `06_Seguranca/zap_relatorio.html`.
5. 📸 Print da aba **Alerts** com o relógio aparecendo.

Para as **dependências** (bibliotecas com falhas conhecidas):

```powershell
pip install pip-audit
pip-audit -r requirements.txt
```

📸 Print → `06_Seguranca/pip_audit.png`. E no front: `cd frontend` → `npm audit` → print.

**Os 4 itens que a professora exige:**

| Item exigido | Como foi testado | Resultado |
|---|---|---|
| SQL Injection (OWASP A03) | CT-039, CT-068, CT-069, CT-201, CT-202 + ZAP | Protegido (o SQLAlchemy parametriza) |
| XSS (OWASP A03) | CT-044, CT-048, CT-067, CT-207 + ZAP | **Corrigido pela equipe** (DEF-05: regex da placa + Angular escapa o texto) |
| Autenticação/sessão (A07) | Não se aplica | **Não se aplica:** o sistema não tem login (fora do escopo, M1 seção 1.6) |
| Controle de acesso (A01) | Não se aplica | **Não se aplica:** sem perfis; o servidor só escuta em 127.0.0.1 |

Escreva a justificativa dos dois "não se aplica" no **Plano de Testes**: o enunciado aceita.

---

## PARTE 7: Usabilidade e acessibilidade (30 min)

1. **Lighthouse:** no Chrome, abra o sistema → **F12** → aba **Lighthouse** → marque
   Performance, Accessibility e Best practices → **Analyze**. Faça em **Desktop** e
   em **Mobile**. 📸 print das notas + botão ⋯ → **Save as HTML** → `07_Usabilidade/`.
2. **3 usuários:** peça para 3 colegas (ou familiares) usarem o sistema sem ajuda:
   escanear o `disco_reto.png` e achar a viagem no histórico. Depois, um Google Forms
   curto com:
   - nota de 1 a 5 para "foi fácil de usar?", "as mensagens eram claras?" e "o tempo de espera foi ok?";
   - "O que você mudaria?".

   📸 Print das respostas → `07_Usabilidade/`. No relatório, liste 2 ou 3 melhorias propostas.

---

## PARTE 8: Corrigir bugs e mostrar o "antes e depois" (regressão)

Os patches estão em `correcoes/`. Faça **um por vez**, sempre neste ritmo:
**rodar → falha (print) → aplicar → rodar → passa (print).**

### DEF-01: pico de 1 minuto vira multa

```powershell
pytest tests/unit                                   # 📸 1 failed  → 08_Regressao/DEF-01_antes.png
git apply correcoes/DEF-01_pico_de_1_minuto.patch
pytest tests/unit                                   # 📸 22 passed → 08_Regressao/DEF-01_depois.png
```

### DEF-08: o upload trava o servidor

O "antes" é a execução da Parte 5 (CT-415 falhou, ~2000 ms): 📸 print dessa linha.

```powershell
git apply correcoes/DEF-08_upload_trava_servidor.patch
# reinicie o servidor: Ctrl+C no terminal 1 e python main.py de novo
python ferramenta/testador_cronoscan.py      # CT-415 passa (~3 ms em vez de ~2000 ms) → 📸 print
```

Compare também o gráfico `estresse_upload.png` antes e depois.

### DEF-02: arquivo acima de 20 MB

```powershell
git apply correcoes/DEF-02_limite_20MB.patch
pytest tests/integracao -k ct031                    # passa → print
```

Se o `git apply` reclamar ("does not apply"), tente
`git apply --ignore-whitespace <arquivo>`. Se ainda assim não for, abra o `.patch` no
Bloco de Notas: as linhas com `+` são as que entram e as com `-` as que saem. Dá para
copiar na mão.

**Depois de corrigir, faça commit e push.** Se vocês colocarem a pasta `.github/` no
repositório, o GitHub roda os testes sozinho a cada push (aba **Actions**). 📸 Print
de uma execução vermelha (antes) e uma verde (depois) → `08_Regressao/` (é o bônus).

---

## PARTE 9: Pastas no Drive

```
CronoScan/
├── 01_Unitarios/        prints do pytest + pasta cobertura
├── 02_Integracao/       print do pytest, integracao_pytest.xml, coleção e resultado do Postman
├── 03_E2E/              pastas test_ct041... com vídeos e prints
├── 04_Performance/      perf_*.png + relatorio.html
├── 05_Carga_Estresse/   carga_*.png + estresse_upload.png
├── 06_Seguranca/        zap_relatorio.html, pip_audit.png, print dos CT-2xx
├── 07_Usabilidade/      Lighthouse + respostas do formulário
└── 08_Regressao/        prints antes/depois de cada DEF + GitHub Actions
```

Depois, na planilha de casos de teste, preencha "Resultado obtido", "Status" e o
**link do Drive** de cada evidência na coluna "Evidência".

---

## PARTE 10: Roteiro da apresentação (parte de testes, ~6 min)

Deixe **tudo aberto antes**: servidor ligado, 2 terminais, `relatorio.html` e
`cobertura/index.html` em abas do navegador.

| # | O que você faz | O que você fala |
|---|---|---|
| 1 | `pytest tests/unit tests/integracao` | "Temos N testes unitários e de integração; cobertura de X% nas regras de negócio." |
| 2 | `$env:E2E_VISIVEL="1"; pytest tests/e2e -k ct041` | "Este é um teste E2E: o Playwright abre o navegador e faz o fluxo completo." |
| 3 | Mostrar `relatorio.html` (gráficos) | "Com 200 usuários o histórico não deu erro. O gargalo é o upload: o OpenCV processa uma foto por vez." |
| 4 | Mostrar o ZAP + tabela de segurança | "SQL Injection protegido; o XSS foi encontrado e corrigido validando a placa." |
| 5 | Mostrar DEF-01: print antes (vermelho) → patch → `pytest tests/unit` verde | "O teste achou um bug: um pico de 1 minuto gerava multa, contra a regra RN03." |

**Plano B (obrigatório):** grave em vídeo a Parte 10 inteira um dia antes. Se algo
der errado ao vivo, você mostra o vídeo.

---

## Kit de ferramentas por categoria (atividade da Aula 12)

| Categoria | Ferramenta usada | Por quê (critérios da aula) |
|---|---|---|
| Unidade | **pytest** + coverage.py | Mesma linguagem do backend (Python), sintaxe simples, grátis, roda no CI |
| API / integração | **Postman** + pytest (TestClient) | Postman é visual e exporta a coleção; o TestClient testa sem subir o servidor |
| Web (E2E) | **Playwright** (Python) | Espera automática, grava vídeo sozinho, mesma linguagem do projeto |
| Mobile | **Playwright com emulação de iPhone** | O sistema é web responsivo, não app nativo; Appium não se aplica |
| Desempenho / carga | **Ferramenta própria** (`testador_cronoscan.py`) | Feita para o sistema; mede média, p95 e throughput e gera gráficos (alternativas: JMeter, Locust) |
| Segurança | **OWASP ZAP** + pip-audit / npm audit | Grátis, varredura automática e relatório pronto |
| Acessibilidade | **Lighthouse** | Já vem no Chrome, avalia desktop e mobile |
| CI/CD | **GitHub Actions** | O repositório já está no GitHub; grátis |

---

## Defeitos encontrados (relatório de defeitos)

| ID | Severidade | Achado por | Defeito | Situação |
|---|---|---|---|---|
| DEF-01 | Alta | CT-007 | Pico de 1 min acima de 80 km/h gera infração; a RN03 exige pelo menos 2 min | Aberto, patch pronto |
| DEF-02 | Média | CT-031, CT-110 | Arquivo acima de 20 MB não é recusado com 413 (RNF03) | Aberto, patch pronto |
| DEF-03 | Baixa | CT-028, CT-107 | Envio sem o campo placa responde em inglês ("Field required"), contra o RNF05 | Aberto |
| DEF-04 | Baixa | CT-002 | Slides dizem "≥ 80 km/h"; código e RF07 usam "> 80" | Alinhar documentação |
| DEF-05 | Alta | CT-044, CT-048, CT-207 | XSS armazenado pela placa | **Corrigido** (validação da placa + Angular) |
| DEF-06 | Baixa | CT-205 | Faltam cabeçalhos de segurança HTTP (OWASP A05) | Aberto |
| DEF-07 | Média | CT-049 | Laudo usava a imagem de outra viagem depois de reiniciar a API | **Corrigido** (imagem gravada por viagem) |
| DEF-08 | Alta | CT-415 | Enquanto uma foto é processada, o servidor inteiro trava (~2 s sem responder ninguém) | Aberto, patch pronto (cai para ~3 ms) |

Correções manuais (se não quiserem usar os patches):

**DEF-03**: no `main.py`, junto dos outros `exception_handler`:

```python
from fastapi.exceptions import RequestValidationError

@app.exception_handler(RequestValidationError)
async def tratar_validacao(_request: Request, exc: RequestValidationError) -> JSONResponse:
    campos = ", ".join(str(e["loc"][-1]) for e in exc.errors())
    return _json_erro(422, f"Campo obrigatório ausente ou inválido: {campos}.", "validacao")
```

**DEF-06**: no `main.py`, logo depois de criar o `app`:

```python
@app.middleware("http")
async def cabecalhos_seguranca(request: Request, call_next):
    resposta = await call_next(request)
    resposta.headers["X-Content-Type-Options"] = "nosniff"
    resposta.headers["X-Frame-Options"] = "DENY"
    return resposta
```

---

## Uso de IA (para o Relatório Final)

Declarar: os testes automatizados, a ferramenta `testador_cronoscan.py`, a coleção
do Postman, os patches de correção e este guia foram gerados com o Claude
(Anthropic), a partir da leitura do repositório e do enunciado. Foram executados
e revisados pela equipe.
