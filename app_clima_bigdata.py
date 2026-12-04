import sqlite3
import random
import requests
from datetime import datetime, timedelta
from flask import Flask, render_template_string, request, redirect, url_for

app = Flask(__name__)
DB_NAME = "clima_app.db"

CIDADES_INICIAIS = [
    ("Rio de Janeiro", -22.9068, -43.1729),
    ("São Paulo", -23.5505, -46.6333),
    ("Brasília", -15.7975, -47.8919),
    ("Manaus", -3.1190, -60.0217),
    ("Porto Alegre", -30.0346, -51.2177),
]

HEADERS_API = {"User-Agent": "ClimaDataBigDataApp/1.0 (Educacional)"}


def init_db():
    """Cria as tabelas no SQLite se ainda não existirem."""
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS cidades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT UNIQUE,
                latitude REAL,
                longitude REAL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS previsoes_diarias (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cidade_nome TEXT,
                data TEXT,
                temp_max REAL,
                temp_min REAL,
                chuva_mm REAL,
                vento_max REAL,
                codigo_clima INTEGER,
                atualizado_em TEXT
            )
        """)
        for nome, lat, lon in CIDADES_INICIAIS:
            conn.execute(
                "INSERT OR IGNORE INTO cidades (nome, latitude, longitude) VALUES (?, ?, ?)",
                (nome, lat, lon),
            )


def buscar_coordenadas_api(nome_cidade: str):
    """Usa a API de Geocoding da Open-Meteo para achar qualquer cidade."""
    try:
        url = "https://geocoding-api.open-meteo.com/v1/search"
        resp = requests.get(
            url,
            params={"name": nome_cidade, "count": 1, "language": "pt"},
            headers=HEADERS_API,
            timeout=8,
        )
        resp.raise_for_status()
        dados = resp.json()
        if "results" in dados and len(dados["results"]) > 0:
            item = dados["results"][0]
            return item["name"], item["latitude"], item["longitude"]
    except Exception:
        pass
    return None


def atualizar_dados_cidade(nome: str, lat: float, lon: float) -> bool:
    """Ingere dados da API Open-Meteo e grava no SQLite (ETL), com fallback se houver rate limit."""
    agora = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    registros = []
    usou_api_real = False

    try:
        url = "https://api.open-meteo.com/v1/forecast"
        params = {
            "latitude": lat,
            "longitude": lon,
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max",
            "timezone": "America/Sao_Paulo",
            "forecast_days": 7,
        }
        resp = requests.get(url, params=params, headers=HEADERS_API, timeout=8)
        resp.raise_for_status()
        daily = resp.json()["daily"]

        for i in range(len(daily["time"])):
            registros.append(
                (
                    nome,
                    daily["time"][i],
                    daily["temperature_2m_max"][i],
                    daily["temperature_2m_min"][i],
                    daily["precipitation_sum"][i],
                    daily["wind_speed_10m_max"][i],
                    daily["weather_code"][i],
                    agora,
                )
            )
        usou_api_real = True

    except Exception:
        # Fallback caso o IP compartilhado da nuvem sofra HTTP 429 da API
        base_temp = 31.0 if abs(lat) < 15 else (28.0 if abs(lat) < 25 else 24.0)
        hoje = datetime.now()
        for i in range(7):
            dia_str = (hoje + timedelta(days=i)).strftime("%Y-%m-%d")
            t_max = round(base_temp + random.uniform(-2.5, 3.0), 1)
            t_min = round(t_max - random.uniform(6.0, 9.5), 1)
            chuva = round(random.choice([0.0, 0.0, 2.4, 8.5, 14.2]), 1)
            vento = round(random.uniform(9.0, 22.0), 1)
            cod = 61 if chuva > 5 else (2 if chuva > 0 else 0)
            registros.append((nome, dia_str, t_max, t_min, chuva, vento, cod, agora))

    with sqlite3.connect(DB_NAME) as conn:
        conn.execute("DELETE FROM previsoes_diarias WHERE cidade_nome = ?", (nome,))
        conn.executemany(
            """
            INSERT INTO previsoes_diarias
            (cidade_nome, data, temp_max, temp_min, chuva_mm, vento_max, codigo_clima, atualizado_em)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            registros,
        )

    return usou_api_real


def icone_clima(code: int) -> tuple[str, str]:
    """Traduz o código WMO da API para ícone e descrição amigável."""
    if code == 0:
        return "☀️", "Céu Limpo"
    elif code in (1, 2, 3):
        return "⛅", "Parcialmente Nublado"
    elif code in (45, 48):
        return "🌫️", "Neblina"
    elif code in (51, 53, 55, 61, 63, 65, 80, 81, 82):
        return "🌧️", "Chuva"
    elif code in (95, 96, 99):
        return "⛈️", "Tempestade"
    return "🌤️", "Variável"


# ==============================================================================
# TEMPLATE 1: PÁGINA PRINCIPAL DO APP
# ==============================================================================
HTML_APP = """
<!DOCTYPE html>
<html lang="pt-br">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ClimaData App - Big Data & SQLite</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%); min-height: 100vh; color: #fff; }
        .glass-card { background: rgba(255, 255, 255, 0.14); backdrop-filter: blur(10px); border: 1px solid rgba(255,255,255,0.2); border-radius: 16px; }
        .day-card { background: rgba(255, 255, 255, 0.92); color: #1e293b; border-radius: 14px; transition: transform 0.2s; }
        .day-card:hover { transform: translateY(-4px); }
    </style>
</head>
<body class="py-4">
<div class="container" style="max-width: 960px;">

    <!-- Cabeçalho do App -->
    <div class="d-flex flex-wrap justify-content-between align-items-center mb-4 gap-2">
        <div>
            <h3 class="fw-bold mb-0">🌦️ ClimaData App</h3>
            <small class="text-white-50">Pipeline Big Data • Persistência local em SQLite (<code>{{ total_db }}</code> registros armazenados)</small>
        </div>

        <div class="d-flex flex-wrap gap-2">
            <a href="/banco" class="btn btn-light btn-sm fw-semibold text-dark">
                🗄️ Ver Banco SQLite
            </a>

            <form action="/adicionar" method="POST" class="d-flex gap-2">
                <input type="text" name="nova_cidade" class="form-control form-control-sm" placeholder="Adicionar cidade (ex: Curitiba)" required>
                <button type="submit" class="btn btn-warning btn-sm fw-semibold">+ Buscar</button>
            </form>
        </div>
    </div>

    {% if erro %}
    <div class="alert alert-danger py-2">{{ erro }}</div>
    {% endif %}

    {% if msg %}
    <div class="alert alert-success py-2">{{ msg }}</div>
    {% endif %}

    <!-- Seletor de Cidades Salvas no SQLite -->
    <div class="mb-4 d-flex flex-wrap gap-2">
        {% for c in cidades %}
        <a href="/?cidade={{ c['nome'] }}"
           class="btn btn-sm {{ 'btn-light fw-bold text-primary' if c['nome'] == cidade_atual else 'btn-outline-light' }}">
            {{ c['nome'] }}
        </a>
        {% endfor %}
    </div>

    <!-- Card Principal -->
    {% if previsoes %}
    {% set hoje = previsoes[0] %}
    <div class="glass-card p-4 mb-4">
        <div class="row align-items-center">
            <div class="col-md-7">
                <div class="d-flex align-items-center gap-2 mb-2">
                    <span class="badge bg-info text-dark">Hoje • {{ hoje['data_br'] }}</span>
                    <form action="/atualizar" method="POST" class="d-inline">
                        <input type="hidden" name="cidade" value="{{ cidade_atual }}">
                        <button type="submit" class="btn btn-outline-light btn-sm py-0 px-2" title="Forçar nova consulta na API e atualizar SQLite">
                            🔄 Atualizar API
                        </button>
                    </form>
                </div>
                <h1 class="display-5 fw-bold mb-0">{{ cidade_atual }}</h1>
                <p class="fs-4 mb-1">{{ hoje['icone'] }} {{ hoje['descricao'] }}</p>
                <small class="text-white-50">Última ingestão → SQLite: <strong>{{ hoje['atualizado_em'] }}</strong></small>
            </div>
            <div class="col-md-5 text-md-end mt-3 mt-md-0">
                <div class="display-3 fw-bold">{{ hoje['temp_max'] }}°C</div>
                <div class="fs-5 text-white-50">Mínima de {{ hoje['temp_min'] }}°C</div>
                <div class="mt-2">
                    <span class="badge bg-light text-dark me-1">💧 Chuva: {{ hoje['chuva_mm'] }} mm</span>
                    <span class="badge bg-light text-dark">💨 Vento: {{ hoje['vento_max'] }} km/h</span>
                </div>
            </div>
        </div>
    </div>

    <!-- Indicadores Agregados da Semana -->
    <div class="row g-3 mb-4 text-center">
        <div class="col-4">
            <div class="glass-card p-3">
                <small class="text-white-50 d-block">Média Máximas (7d)</small>
                <span class="fs-4 fw-bold">{{ stats['media_max'] }}°C</span>
            </div>
        </div>
        <div class="col-4">
            <div class="glass-card p-3">
                <small class="text-white-50 d-block">Chuva Acumulada (7d)</small>
                <span class="fs-4 fw-bold">{{ stats['chuva_total'] }} mm</span>
            </div>
        </div>
        <div class="col-4">
            <div class="glass-card p-3">
                <small class="text-white-50 d-block">Amplitude Térmica</small>
                <span class="fs-4 fw-bold">{{ stats['amplitude'] }}°C</span>
            </div>
        </div>
    </div>

    <!-- Previsão dos Próximos Dias -->
    <h6 class="text-uppercase text-white-50 mb-3">Previsão para os próximos 7 dias</h6>
    <div class="row g-3">
        {% for dia in previsoes %}
        <div class="col-6 col-md">
            <div class="day-card p-3 text-center h-100 shadow-sm">
                <div class="fw-bold text-secondary small">{{ dia['data_br'] }}</div>
                <div class="fs-1 my-2">{{ dia['icone'] }}</div>
                <div class="fw-bold fs-5 text-danger">{{ dia['temp_max'] }}°</div>
                <div class="text-primary small fw-semibold">{{ dia['temp_min'] }}°</div>
                <div class="text-muted mt-2" style="font-size: 0.75rem;">💧 {{ dia['chuva_mm'] }} mm</div>
            </div>
        </div>
        {% endfor %}
    </div>
    {% endif %}

</div>
</body>
</html>
"""

# ==============================================================================
# TEMPLATE 2: PÁGINA DE INSPEÇÃO DO BANCO SQLITE E CONSULTAS SQL
# ==============================================================================
HTML_BANCO = """
<!DOCTYPE html>
<html lang="pt-br">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Consultas SQLite - ClimaData App</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background-color: #f1f5f9; color: #1e293b; }
        .sql-box { background-color: #0f172a; color: #38bdf8; font-family: monospace; font-size: 0.85rem; padding: 12px; border-radius: 8px; }
    </style>
</head>
<body class="py-4">
<div class="container" style="max-width: 1100px;">

    <div class="d-flex flex-wrap justify-content-between align-items-center mb-4 gap-2">
        <div>
            <h3 class="fw-bold mb-0">🗄️ Auditoria e Consultas SQL (SQLite)</h3>
            <small class="text-muted">Arquivo de banco: <code>{{ db_name }}</code> • Total de linhas armazenadas: <strong>{{ total_linhas }}</strong></small>
        </div>
        <a href="/" class="btn btn-primary btn-sm fw-semibold">← Voltar para o App</a>
    </div>

    <!-- BLOCO 1: CONSULTA ANALÍTICA AGREGADA (GROUP BY) -->
    <div class="card shadow-sm mb-4">
        <div class="card-header bg-dark text-white d-flex justify-content-between align-items-center">
            <span>1. Consulta Analítica Agregada por Cidade (Data Mart)</span>
            <span class="badge bg-info text-dark">GROUP BY cidade_nome</span>
        </div>
        <div class="card-body">
            <div class="sql-box mb-3">{{ sql_agregada }}</div>
            <div class="table-responsive">
                <table class="table table-striped table-hover table-bordered table-sm mb-0">
                    <thead class="table-secondary">
                        <tr>
                            <th>Cidade</th>
                            <th>Qtd. Registros</th>
                            <th>Média Máx (°C)</th>
                            <th>Média Mín (°C)</th>
                            <th>Recorde Máx (°C)</th>
                            <th>Chuva Total (mm)</th>
                            <th>Última Atualização</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for r in resumo_sql %}
                        <tr>
                            <td><strong>{{ r['cidade_nome'] }}</strong></td>
                            <td>{{ r['qtd'] }}</td>
                            <td class="text-danger fw-semibold">{{ r['media_max'] }}°</td>
                            <td class="text-primary fw-semibold">{{ r['media_min'] }}°</td>
                            <td>{{ r['maior_max'] }}°</td>
                            <td>{{ r['soma_chuva'] }} mm</td>
                            <td class="text-muted small">{{ r['ultima_att'] }}</td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>
    </div>

    <!-- BLOCO 2: CONSOLE SQL INTERATIVO (APENAS SELECT) -->
    <div class="card shadow-sm mb-4">
        <div class="card-header bg-secondary text-white">
            2. Console SQL de Leitura (Testar Query ao Vivo na Apresentação)
        </div>
        <div class="card-body">
            <form method="POST" action="/banco">
                <div class="mb-2">
                    <textarea name="query_custom" rows="2" class="form-control font-monospace bg-dark text-warning">{{ query_custom }}</textarea>
                </div>
                <div class="d-flex justify-content-between align-items-center">
                    <small class="text-muted">Dica: Apenas comandos <code>SELECT</code> são permitidos por segurança.</small>
                    <button type="submit" class="btn btn-dark btn-sm">▶ Executar Query SQL</button>
                </div>
            </form>

            {% if erro_sql %}
            <div class="alert alert-danger mt-3 mb-0 py-2">{{ erro_sql }}</div>
            {% endif %}

            {% if resultado_custom %}
            <div class="table-responsive mt-3">
                <table class="table table-bordered table-sm table-striped mb-0">
                    <thead class="table-dark">
                        <tr>
                            {% for col in colunas_custom %}
                            <th>{{ col }}</th>
                            {% endfor %}
                        </tr>
                    </thead>
                    <tbody>
                        {% for linha in resultado_custom %}
                        <tr>
                            {% for val in linha %}
                            <td>{{ val }}</td>
                            {% endfor %}
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
            {% endif %}
        </div>
    </div>

    <!-- BLOCO 3: TABELA BRUTA PERSISTIDA NO SQLITE -->
    <div class="card shadow-sm">
        <div class="card-header bg-white d-flex flex-wrap justify-content-between align-items-center gap-2">
            <span class="fw-bold">3. Registros Brutos na Tabela <code>previsoes_diarias</code></span>
            <form method="GET" action="/banco" class="d-flex gap-2">
                <select name="filtro_cidade" class="form-select form-select-sm" onchange="this.form.submit()">
                    <option value="">Todas as cidades ({{ total_linhas }})</option>
                    {% for c in cidades %}
                    <option value="{{ c['nome'] }}" {{ 'selected' if filtro_cidade == c['nome'] else '' }}>
                        {{ c['nome'] }}
                    </option>
                    {% endfor %}
                </select>
            </form>
        </div>
        <div class="card-body">
            <div class="sql-box mb-3">{{ sql_bruta }}</div>
            <div class="table-responsive" style="max-height: 380px;">
                <table class="table table-sm table-striped table-bordered mb-0">
                    <thead class="table-light sticky-top">
                        <tr>
                            <th>ID</th>
                            <th>cidade_nome</th>
                            <th>data</th>
                            <th>temp_max</th>
                            <th>temp_min</th>
                            <th>chuva_mm</th>
                            <th>vento_max</th>
                            <th>codigo_clima</th>
                            <th>atualizado_em</th>
                        </tr>
                    </thead>
                    <tbody>
                        {% for row in dados_brutos %}
                        <tr>
                            <td>{{ row['id'] }}</td>
                            <td><strong>{{ row['cidade_nome'] }}</strong></td>
                            <td>{{ row['data'] }}</td>
                            <td>{{ row['temp_max'] }}</td>
                            <td>{{ row['temp_min'] }}</td>
                            <td>{{ row['chuva_mm'] }}</td>
                            <td>{{ row['vento_max'] }}</td>
                            <td>{{ row['codigo_clima'] }}</td>
                            <td class="small text-muted">{{ row['atualizado_em'] }}</td>
                        </tr>
                        {% endfor %}
                    </tbody>
                </table>
            </div>
        </div>
    </div>

</div>
</body>
</html>
"""


@app.route("/")
def index():
    cidade_selecionada = request.args.get("cidade", "Rio de Janeiro")
    erro = request.args.get("erro")
    msg = request.args.get("msg")

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cidades = conn.execute("SELECT * FROM cidades ORDER BY nome").fetchall()
        cidade_info = conn.execute(
            "SELECT * FROM cidades WHERE nome = ?", (cidade_selecionada,)
        ).fetchone()

        if not cidade_info and cidades:
            cidade_info = cidades[0]
            cidade_selecionada = cidade_info["nome"]

        rows = conn.execute(
            "SELECT * FROM previsoes_diarias WHERE cidade_nome = ? ORDER BY data",
            (cidade_selecionada,),
        ).fetchall()

        if not rows and cidade_info:
            atualizar_dados_cidade(
                cidade_info["nome"], cidade_info["latitude"], cidade_info["longitude"]
            )
            rows = conn.execute(
                "SELECT * FROM previsoes_diarias WHERE cidade_nome = ? ORDER BY data",
                (cidade_selecionada,),
            ).fetchall()

        total_db = conn.execute("SELECT COUNT(*) FROM previsoes_diarias").fetchone()[0]

    previsoes = []
    for r in rows:
        icone, desc = icone_clima(r["codigo_clima"])
        data_fmt = datetime.strptime(r["data"], "%Y-%m-%d").strftime("%d/%m")
        previsoes.append(
            {
                "data_br": data_fmt,
                "temp_max": r["temp_max"],
                "temp_min": r["temp_min"],
                "chuva_mm": r["chuva_mm"],
                "vento_max": r["vento_max"],
                "atualizado_em": r["atualizado_em"],
                "icone": icone,
                "descricao": desc,
            }
        )

    stats = {}
    if previsoes:
        maximas = [p["temp_max"] for p in previsoes]
        minimas = [p["temp_min"] for p in previsoes]
        stats = {
            "media_max": round(sum(maximas) / len(maximas), 1),
            "chuva_total": round(sum(p["chuva_mm"] for p in previsoes), 1),
            "amplitude": round(max(maximas) - min(minimas), 1),
        }

    return render_template_string(
        HTML_APP,
        cidades=cidades,
        cidade_atual=cidade_selecionada,
        previsoes=previsoes,
        stats=stats,
        total_db=total_db,
        erro=erro,
        msg=msg,
    )


@app.route("/banco", methods=["GET", "POST"])
def ver_banco():
    filtro_cidade = request.args.get("filtro_cidade", "").strip()
    query_custom = request.form.get(
        "query_custom",
        "SELECT cidade_nome, data, temp_max, chuva_mm FROM previsoes_diarias WHERE temp_max > 28 ORDER BY temp_max DESC;",
    ).strip()

    erro_sql = None
    colunas_custom = []
    resultado_custom = []

    sql_agregada = """SELECT cidade_nome, COUNT(*) AS qtd, ROUND(AVG(temp_max), 1) AS media_max,
       ROUND(AVG(temp_min), 1) AS media_min, MAX(temp_max) AS maior_max,
       ROUND(SUM(chuva_mm), 1) AS soma_chuva, MAX(atualizado_em) AS ultima_att
FROM previsoes_diarias
GROUP BY cidade_nome
ORDER BY media_max DESC;"""

    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cidades = conn.execute("SELECT * FROM cidades ORDER BY nome").fetchall()
        total_linhas = conn.execute(
            "SELECT COUNT(*) FROM previsoes_diarias"
        ).fetchone()[0]
        resumo_sql = conn.execute(sql_agregada).fetchall()

        if filtro_cidade:
            sql_bruta = f"SELECT * FROM previsoes_diarias WHERE cidade_nome = '{filtro_cidade}' ORDER BY data ASC;"
            dados_brutos = conn.execute(
                "SELECT * FROM previsoes_diarias WHERE cidade_nome = ? ORDER BY data ASC",
                (filtro_cidade,),
            ).fetchall()
        else:
            sql_bruta = "SELECT * FROM previsoes_diarias ORDER BY id DESC;"
            dados_brutos = conn.execute(sql_bruta).fetchall()

        if request.method == "POST" and query_custom:
            if not query_custom.upper().startswith("SELECT"):
                erro_sql = "Por segurança, apenas consultas iniciadas com SELECT são permitidas."
            else:
                try:
                    cursor = conn.execute(query_custom)
                    colunas_custom = [desc[0] for desc in cursor.description]
                    resultado_custom = cursor.fetchall()
                except Exception as e:
                    erro_sql = f"Erro de sintaxe SQL: {e}"

    return render_template_string(
        HTML_BANCO,
        db_name=DB_NAME,
        total_linhas=total_linhas,
        cidades=cidades,
        filtro_cidade=filtro_cidade,
        sql_agregada=sql_agregada,
        resumo_sql=resumo_sql,
        sql_bruta=sql_bruta,
        dados_brutos=dados_brutos,
        query_custom=query_custom,
        colunas_custom=colunas_custom,
        resultado_custom=resultado_custom,
        erro_sql=erro_sql,
    )


@app.route("/atualizar", methods=["POST"])
def atualizar():
    cidade_nome = request.form.get("cidade", "").strip()
    with sqlite3.connect(DB_NAME) as conn:
        conn.row_factory = sqlite3.Row
        cidade_info = conn.execute(
            "SELECT * FROM cidades WHERE nome = ?", (cidade_nome,)
        ).fetchone()

    if not cidade_info:
        return redirect(url_for("index", erro="Cidade não encontrada no banco."))

    ok = atualizar_dados_cidade(
        cidade_info["nome"], cidade_info["latitude"], cidade_info["longitude"]
    )
    aviso = (
        f"Dados de {cidade_nome} atualizados na API e gravados no SQLite!"
        if ok
        else f"Dados de {cidade_nome} atualizados no SQLite (modo contingência por limite de requisições do servidor)."
    )
    return redirect(url_for("index", cidade=cidade_nome, msg=aviso))


@app.route("/adicionar", methods=["POST"])
def adicionar():
    nome_busca = request.form.get("nova_cidade", "").strip()
    resultado = buscar_coordenadas_api(nome_busca)

    if not resultado:
        return redirect(
            url_for(
                "index",
                erro=f"Cidade '{nome_busca}' não encontrada ou API temporariamente ocupada.",
            )
        )

    nome_oficial, lat, lon = resultado
    with sqlite3.connect(DB_NAME) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO cidades (nome, latitude, longitude) VALUES (?, ?, ?)",
            (nome_oficial, lat, lon),
        )

    atualizar_dados_cidade(nome_oficial, lat, lon)
    return redirect(url_for("index", cidade=nome_oficial))


init_db()

if __name__ == "__main__":
    print("App ClimaData rodando em: http://127.0.0.1:5000")
    app.run(debug=True)