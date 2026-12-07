"""
Configura Metabase por su API REST para la E3 (estructura DAR):

  1. Crea la cuenta administradora la primera vez (datos del .env).
  2. Registra PostgreSQL con el usuario de SOLO LECTURA (solo ve el esquema bi).
  3. Crea la colección "E3 · Observatorio DAR" con las preguntas SQL y tres tableros:
       1 · Dashboard (ejecutivo)  ->  2 · Analysis (exploración)  ->  3 · Reporting (detalle y descarga)

Es reproducible: si la colección ya existe, la manda a la papelera y la vuelve a crear.
Solo usa la librería estándar de Python. Las credenciales se leen de variables de entorno.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

MB_URL = os.environ.get("MB_URL", "http://localhost:3000").rstrip("/")
COLECCION = "E3 · Observatorio DAR"
NOMBRE_BD = "PostgreSQL E2 · esquema bi"
SESION = None

# Colores del semáforo
VERDE, AMARILLO, ROJO = "#84BB4C", "#F9CF48", "#ED6E6E"


# ------------------------------------------------------------------------------ API
def api(metodo, ruta, cuerpo=None, ok_404=False):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(MB_URL + ruta, data=datos, method=metodo)
    req.add_header("Content-Type", "application/json")
    if SESION:
        req.add_header("X-Metabase-Session", SESION)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            texto = r.read().decode()
            return json.loads(texto) if texto else None
    except urllib.error.HTTPError as e:
        if ok_404 and e.code == 404:
            return None
        detalle = e.read().decode()[:1500]
        sys.exit(f"Error {e.code} en {metodo} {ruta}: {detalle}")


def esperar_metabase():
    for _ in range(60):
        try:
            with urllib.request.urlopen(MB_URL + "/api/health", timeout=5) as r:
                if json.loads(r.read().decode()).get("status") == "ok":
                    return
        except Exception:
            pass
        time.sleep(5)
    sys.exit("Metabase no respondió en /api/health.")


def iniciar_sesion():
    global SESION
    email, clave = os.environ["MB_ADMIN_EMAIL"], os.environ["MB_ADMIN_PASSWORD"]
    props = api("GET", "/api/session/properties")
    if not props.get("has-user-setup"):
        print("Primera vez: creando la cuenta administradora de Metabase.")
        api("POST", "/api/setup", {
            "token": props["setup-token"],
            "user": {"email": email, "password": clave, "first_name": "Admin", "last_name": "E3",
                     "site_name": "E3 · Observatorio DAR"},
            "prefs": {"site_name": "E3 · Observatorio DAR", "site_locale": "es", "allow_tracking": False},
        })
    SESION = api("POST", "/api/session", {"username": email, "password": clave})["id"]


def registrar_bd():
    detalles = {
        "host": os.environ["PG_HOST"], "port": int(os.environ.get("PG_PORT", 5432)),
        "dbname": os.environ["PG_DB"], "user": os.environ["BI_DB_USER"],
        "password": os.environ["BI_DB_PASSWORD"], "ssl": False,
        "schema-filters-type": "inclusion", "schema-filters-patterns": "bi",
        "tunnel-enabled": False, "advanced-options": False,
    }
    existentes = api("GET", "/api/database")
    existentes = existentes.get("data", existentes) if isinstance(existentes, dict) else existentes
    for bd in existentes:
        if bd["name"] == NOMBRE_BD:
            api("PUT", f"/api/database/{bd['id']}", {"details": detalles})
            print(f"Conexión actualizada (id {bd['id']}).")
            return bd["id"]
    bd = api("POST", "/api/database", {"engine": "postgres", "name": NOMBRE_BD, "details": detalles,
                                       "is_full_sync": True, "auto_run_queries": True})
    print(f"Conexión creada (id {bd['id']}).")
    return bd["id"]


def consultar(bd, sql):
    r = api("POST", "/api/dataset", {"database": bd, "type": "native", "native": {"query": sql}})
    return [fila[0] for fila in r["data"]["rows"]]


def nueva_coleccion():
    for c in api("GET", "/api/collection"):
        if c.get("name") == COLECCION and not c.get("archived") and isinstance(c.get("id"), int):
            api("PUT", f"/api/collection/{c['id']}", {"archived": True})
            print("Colección anterior enviada a la papelera.")
    return api("POST", "/api/collection", {"name": COLECCION,
                                           "description": "Solución BI de la E3: Dashboard, Analysis y Reporting"})["id"]


# ------------------------------------------------------------------------------ Preguntas
ETIQUETAS = {  # variables que aceptan las preguntas SQL
    "indicador": ("Indicador", "text"), "banco": ("Banco", "text"), "anio": ("Año de corte", "number"),
    "anio_desde": ("Desde el año", "number"), "region": ("Región", "text"),
    "combustible": ("Combustible", "text"),
}


def tags(*nombres, requeridos=None):
    requeridos = requeridos or {}
    salida = {}
    for n in nombres:
        nombre_vis, tipo = ETIQUETAS[n]
        t = {"id": str(uuid.uuid4()), "name": n, "display-name": nombre_vis, "type": tipo}
        if n in requeridos:
            t.update(required=True, default=requeridos[n])
        salida[n] = t
    return salida


def pregunta(bd, col, nombre, sql, display="table", vis=None, tags_=None, descripcion=None):
    card = api("POST", "/api/card", {
        "name": nombre, "description": descripcion, "display": display, "collection_id": col,
        "visualization_settings": vis or {},
        "dataset_query": {"type": "native", "database": bd,
                          "native": {"query": sql.strip(), "template-tags": tags_ or {}}},
    })
    card["_tags"] = list((tags_ or {}).keys())
    return card


def linea(x, metricas, serie=None, meta=None, titulo_y=None, extra=None):
    v = {"graph.dimensions": [x] + ([serie] if serie else []), "graph.metrics": metricas,
         "graph.x_axis.title_text": "", "graph.y_axis.title_text": titulo_y or "",
         "graph.y_axis.auto_split": False}
    if x != "fecha":
        v["graph.x_axis.scale"] = "ordinal"
    if meta is not None:
        v.update({"graph.show_goal": True, "graph.goal_value": float(meta), "graph.goal_label": "Meta"})
    v.update(extra or {})
    return v


def formato_semaforo(columna, por_contenido=False):
    op = "contains" if por_contenido else "="
    valores = (("En meta", VERDE), ("Alerta", AMARILLO), ("Fuera", ROJO)) if por_contenido else \
              (("verde", VERDE), ("amarillo", AMARILLO), ("rojo", ROJO))
    return [{"id": i, "columns": [columna], "type": "single", "operator": op, "value": val,
             "color": color, "highlight_row": False} for i, (val, color) in enumerate(valores)]


# ------------------------------------------------------------------------------ Tableros
class Tablero:
    """Acumula tarjetas en una grilla de 24 columnas y las guarda de una vez."""

    def __init__(self, dash_id, parametros, pestanas=None):
        self.id, self.parametros = dash_id, parametros
        self.pestanas = [{"id": -(i + 1), "name": n} for i, n in enumerate(pestanas or [])]
        self.tarjetas, self.fila, self.col, self.alto_fila = [], {}, {}, {}
        self.pestana = -1 if pestanas else None

    def en(self, nombre_pestana):
        self.pestana = next(p["id"] for p in self.pestanas if p["name"] == nombre_pestana)
        return self

    def _posicion(self, ancho, alto):
        p = self.pestana
        fila, col = self.fila.get(p, 0), self.col.get(p, 0)
        if col + ancho > 24:
            fila, col = fila + self.alto_fila.get(p, 0), 0
            self.alto_fila[p] = 0
        self.fila[p], self.col[p] = fila, col + ancho
        self.alto_fila[p] = max(self.alto_fila.get(p, 0), alto)
        return fila, col

    def salto(self):
        p = self.pestana
        self.fila[p] = self.fila.get(p, 0) + self.alto_fila.get(p, 0)
        self.col[p], self.alto_fila[p] = 0, 0
        return self

    def agregar(self, card, ancho, alto, mapeo=None, vis=None):
        fila, col = self._posicion(ancho, alto)
        mapeo = mapeo if mapeo is not None else {t: t for t in card["_tags"]}
        t = {"id": -(len(self.tarjetas) + 1), "card_id": card["id"], "row": fila, "col": col,
             "size_x": ancho, "size_y": alto, "visualization_settings": vis or {},
             "parameter_mappings": [{"parameter_id": p, "card_id": card["id"],
                                     "target": ["variable", ["template-tag", tag]]}
                                    for tag, p in mapeo.items() if p in {x["id"] for x in self.parametros}]}
        if self.pestana is not None:
            t["dashboard_tab_id"] = self.pestana
        self.tarjetas.append(t)
        return self

    def texto(self, md, ancho=24, alto=2):
        fila, col = self._posicion(ancho, alto)
        t = {"id": -(len(self.tarjetas) + 1), "card_id": None, "row": fila, "col": col,
             "size_x": ancho, "size_y": alto, "parameter_mappings": [],
             "visualization_settings": {"virtual_card": {"name": None, "display": "text", "archived": False,
                                                         "visualization_settings": {}, "dataset_query": {}},
                                        "text": md, "text.align_vertical": "middle"}}
        if self.pestana is not None:
            t["dashboard_tab_id"] = self.pestana
        self.tarjetas.append(t)
        return self

    def guardar(self):
        cuerpo = {"dashcards": self.tarjetas, "parameters": self.parametros, "width": "full"}
        if self.pestanas:
            cuerpo["tabs"] = self.pestanas
        api("PUT", f"/api/dashboard/{self.id}", cuerpo)


def parametro(id_, nombre, tipo, valores=None, default=None, requerido=False):
    p = {"id": id_, "name": nombre, "slug": id_, "type": "string/=" if tipo == "text" else "number/=",
         "sectionId": "string" if tipo == "text" else "number", "isMultiSelect": False}
    if valores is not None:
        p.update(values_source_type="static-list", values_query_type="list",
                 values_source_config={"values": valores})
    if default is not None:
        p["default"] = [default]
    if requerido:
        p["required"] = True
    return p


def navegacion(ids, actual, descripcion):
    nombres = {"dash": "🏠 1 · Dashboard ejecutivo", "ana": "🔎 2 · Analysis", "rep": "📄 3 · Reporting"}
    enlaces = " · ".join(f"**{n}**" if k == actual else f"[{n}](/dashboard/{ids[k]})" for k, n in nombres.items())
    return f"{enlaces}\n\n{descripcion}"


# ------------------------------------------------------------------------------ Construcción
def construir(bd, col):
    ids = {k: api("POST", "/api/dashboard", {"name": n, "collection_id": col, "description": d})["id"]
           for k, n, d in (
               ("dash", "1 · Dashboard ejecutivo", "Estado general de los 6 KPIs: valor actual, meta, tendencia y semáforo."),
               ("ana", "2 · Analysis", "Exploración con filtros por indicador, banco, año, región y combustible."),
               ("rep", "3 · Reporting", "Detalle que respalda cada KPI, con descarga CSV/XLSX en cada tabla."))}

    # Listas de los filtros (las dimensiones se conservan aunque la demo parta con los hechos vacíos)
    indicadores = [["ROA", "ROA · Rentabilidad sobre activos"], ["ROE", "ROE · Rentabilidad sobre patrimonio"],
                   ["APALANCAMIENTO", "Apalancamiento"], ["PCT_ERNC_CAPACIDAD", "% ERNC capacidad"],
                   ["COBERTURA_EXPORTADORA", "Cobertura exportadora"],
                   ["CV_PRECIO_COMBUSTIBLE", "CV precio combustible"]]
    bancos = consultar(bd, "SELECT DISTINCT banco FROM bi.v_kpi_banco_anual ORDER BY 1") or \
        ["BANCO BICE", "BANCO DE CHILE", "BANCO DE CRÉDITO E INVERSIONES", "BANCO DEL ESTADO DE CHILE",
         "BANCO SANTANDER-CHILE"]
    regiones = ["NACIONAL"] + (consultar(bd, "SELECT DISTINCT region FROM bi.v_capacidad_tecnologia "
                                             "UNION SELECT DISTINCT region FROM bi.v_precio_estacion ORDER BY 1") or [])
    combustibles = consultar(bd, "SELECT DISTINCT combustible FROM bi.v_precio_estacion ORDER BY 1") or \
        ["93", "95", "97", "A93", "A95", "A97", "ADI", "AKE", "DI", "GLP", "GNC", "KE"]

    def pestanas(dash_id):
        return {t["name"]: f"{t['id']}" for t in api("GET", f"/api/dashboard/{dash_id}").get("tabs", [])}

    # ======================================================================= 3 · REPORTING
    p_rep = [
        parametro("indicador", "Indicador", "text", indicadores),
        parametro("banco", "Banco", "text", bancos),
        parametro("anio_desde", "Desde el año", "number"),
        parametro("region", "Región", "text", regiones),
        parametro("combustible", "Combustible", "text", combustibles),
    ]
    r_fichas = pregunta(bd, col, "Fichas de los KPIs", """
        SELECT orden AS "N°", kpi AS "KPI", objetivo AS "Objetivo", formula AS "Fórmula", fuente AS "Fuente",
               tabla_origen AS "Tablas", periodicidad AS "Periodicidad", unidad AS "Unidad",
               regla_semaforo AS "Meta / umbrales", usuario_responsable AS "Responsable",
               decision AS "Decisión que apoya"
        FROM bi.v_kpi_ficha WHERE 1=1 [[AND indicador = {{indicador}}]] ORDER BY orden""",
        tags_=tags("indicador"))
    r_serie = pregunta(bd, col, "Serie de los KPIs a nivel sistema/nacional", """
        SELECT kpi AS "KPI", periodo AS "Periodo", valor AS "Valor", unidad AS "Unidad", meta AS "Meta",
               umbral_rojo AS "Umbral rojo", semaforo AS "Semáforo"
        FROM bi.v_kpi_serie WHERE 1=1 [[AND indicador = {{indicador}}]] [[AND anio >= {{anio_desde}}]]
        ORDER BY orden, fecha DESC""", "table", {"table.column_formatting": formato_semaforo("Semáforo")},
        tags_=tags("indicador", "anio_desde"))
    r_banco_kpi = pregunta(bd, col, "KPIs por banco y año", """
        SELECT kpi AS "KPI", banco AS "Banco", anio::TEXT AS "Año", valor AS "Valor", variacion_anual AS "Variación",
               semaforo AS "Semáforo", fecha_calculo AS "Calculado"
        FROM bi.v_kpi_banco_anual
        WHERE 1=1 [[AND indicador = {{indicador}}]] [[AND banco = {{banco}}]] [[AND anio >= {{anio_desde}}]]
        ORDER BY 1, 2, 3""", "table", {"table.column_formatting": formato_semaforo("Semáforo")},
        tags_=tags("indicador", "banco", "anio_desde"))
    r_finanzas = pregunta(bd, col, "Cuentas por banco que respaldan ROA, ROE y apalancamiento", """
        SELECT anio::TEXT AS "Año", banco AS "Banco", activos AS "Activos", pasivos AS "Pasivos", patrimonio AS "Patrimonio",
               utilidad AS "Utilidad", roa_pct AS "ROA %", roe_pct AS "ROE %", apalancamiento_veces AS "Apalancamiento"
        FROM bi.v_finanzas_banco WHERE 1=1 [[AND banco = {{banco}}]] [[AND anio >= {{anio_desde}}]]
        ORDER BY 2, 1""", tags_=tags("banco", "anio_desde"))
    r_capacidad = pregunta(bd, col, "Capacidad instalada por año, tecnología y región", """
        SELECT anio_servicio::TEXT AS "Año de servicio", tecnologia AS "Tecnología", clasificacion AS "Clasificación",
               region AS "Región", potencia_neta_mw AS "MW", unidades AS "Unidades"
        FROM bi.v_capacidad_tecnologia
        WHERE 1=1 [[AND anio_servicio >= {{anio_desde}}]] [[AND ({{region}} = 'NACIONAL' OR region = {{region}})]]
        ORDER BY 1 DESC, 5 DESC""", tags_=tags("anio_desde", "region"))
    r_comercio = pregunta(bd, col, "Comercio exterior de combustibles por mes", """
        SELECT cierre_mes AS "Cierre de mes", flujo AS "Flujo", producto AS "Producto",
               cantidad_kn AS "Cantidad (KN)", cif AS "CIF"
        FROM bi.v_comercio_mensual WHERE 1=1 [[AND anio >= {{anio_desde}}]]
        ORDER BY 1 DESC, 2, 4 DESC""", tags_=tags("anio_desde"))
    r_estaciones = pregunta(bd, col, "Precios por estación (última fecha), del más barato al más caro", """
        SELECT fecha AS "Fecha", region AS "Región", distribuidor AS "Distribuidor", codigo_estacion AS "Estación",
               combustible AS "Combustible", unidad AS "Unidad", precio AS "Precio",
               dif_vs_promedio_region_pct AS "Dif. vs promedio región %", fecha_actualizacion AS "Actualizado"
        FROM bi.v_precio_estacion
        WHERE fecha = (SELECT MAX(fecha) FROM bi.v_precio_estacion)
          [[AND ({{region}} = 'NACIONAL' OR region = {{region}})]] [[AND combustible = {{combustible}}]]
        ORDER BY combustible, precio""", "table",
        {"table.column_formatting": [
            {"id": 0, "columns": ["Dif. vs promedio región %"], "type": "range",
             "colors": [VERDE, "#FFFFFF", ROJO], "min_type": None, "max_type": None}]},
        tags_=tags("region", "combustible"))
    r_precio_resumen = pregunta(bd, col, "Resumen diario de precios por combustible y región", """
        SELECT fecha AS "Fecha", combustible AS "Combustible", region AS "Región", n_estaciones AS "Estaciones",
               precio_promedio AS "Promedio", precio_mediana AS "Mediana", precio_min AS "Mínimo",
               precio_max AS "Máximo", cv_pct AS "CV %", brecha_pct AS "Brecha %", semaforo AS "Semáforo"
        FROM bi.v_precio_resumen
        WHERE 1=1 [[AND region = {{region}}]] [[AND combustible = {{combustible}}]]
        ORDER BY 1 DESC, 2, 3""", "table", {"table.column_formatting": formato_semaforo("Semáforo")},
        tags_=tags("region", "combustible"))
    r_auditoria = pregunta(bd, col, "Auditoría del ETL (cada tarea de Airflow)", """
        SELECT inicio_chile AS "Inicio", dag_id AS "DAG", task_id AS "Tarea", fuente AS "Fuente", capa AS "Capa",
               estado AS "Estado", intento AS "Intento", filas_leidas AS "Leídas", filas_cargadas AS "Cargadas",
               filas_rechazadas AS "Rechazadas", pct_nulos AS "% nulos", duracion_s AS "Duración s",
               mensaje AS "Mensaje", run_id AS "Run"
        FROM bi.v_auditoria_etl ORDER BY inicio_chile DESC LIMIT 2000""", "table",
        {"table.column_formatting": [
            {"id": 0, "columns": ["Estado"], "type": "single", "operator": "=", "value": "success",
             "color": VERDE, "highlight_row": False},
            {"id": 1, "columns": ["Estado"], "type": "single", "operator": "=", "value": "failed",
             "color": ROJO, "highlight_row": True}]})

    r = Tablero(ids["rep"], p_rep, ["KPIs y fichas", "Banca", "Energía", "Combustibles", "Auditoría ETL"])
    for pest in ("KPIs y fichas", "Banca", "Energía", "Combustibles", "Auditoría ETL"):
        r.en(pest).texto(navegacion(ids, "rep", f"Pestaña **{pest}**. Cada tabla se descarga en CSV, XLSX o JSON "
                                    "desde su menú (⋯ → Descargar resultados)."), alto=2)
    r.en("KPIs y fichas").agregar(r_fichas, 24, 6).salto().agregar(r_serie, 24, 7)
    r.en("Banca").agregar(r_banco_kpi, 24, 7).salto().agregar(r_finanzas, 24, 7)
    r.en("Energía").agregar(r_capacidad, 24, 7).salto().agregar(r_comercio, 24, 7)
    r.en("Combustibles").agregar(r_estaciones, 24, 8).salto().agregar(r_precio_resumen, 24, 7)
    r.en("Auditoría ETL").agregar(r_auditoria, 24, 10)
    r.guardar()
    tab_rep = pestanas(ids['rep'])


    # ======================================================================= 2 · ANALYSIS
    p_ana = [
        parametro("indicador", "Indicador", "text", indicadores, "ROE", requerido=True),
        parametro("banco", "Banco", "text", bancos),
        parametro("anio", "Año de corte", "number"),
        parametro("anio_desde", "Desde el año", "number", default=2010),
        parametro("region", "Región", "text", regiones, "NACIONAL", requerido=True),
        parametro("combustible", "Combustible", "text", combustibles, "DI", requerido=True),
    ]
    ficha = pregunta(bd, col, "Ficha del KPI seleccionado", """
        SELECT kpi AS "KPI", objetivo AS "Objetivo", formula AS "Fórmula", fuente AS "Fuente",
               tabla_origen AS "Tablas", periodicidad AS "Periodicidad", regla_semaforo AS "Meta / umbrales",
               usuario_responsable AS "Responsable", decision AS "Decisión que apoya"
        FROM bi.v_kpi_ficha WHERE indicador = {{indicador}}""", "object",
        tags_=tags("indicador", requeridos={"indicador": "ROE"}))

    def fichas_tema(*inds):
        lista = ", ".join(f"'{i}'" for i in inds)
        return pregunta(bd, col, "Ficha de los KPIs de esta pestaña", f"""
            SELECT kpi AS "KPI", formula AS "Fórmula", fuente AS "Fuente", regla_semaforo AS "Meta / umbrales",
                   usuario_responsable AS "Responsable", decision AS "Decisión que apoya"
            FROM bi.v_kpi_ficha WHERE indicador IN ({lista}) ORDER BY orden""")

    filtro_ind = ("CASE WHEN {{indicador}} IN ('ROA','ROE','APALANCAMIENTO') THEN {{indicador}} ELSE 'ROE' END")
    banca_linea = pregunta(bd, col, "KPI bancario por banco vs meta", f"""
        WITH k AS (SELECT * FROM bi.v_kpi_banco_anual WHERE indicador = {filtro_ind})
        SELECT anio::TEXT AS anio, banco AS serie, valor FROM k WHERE 1=1 [[AND banco = {{{{banco}}}}]]
        UNION ALL SELECT DISTINCT anio::TEXT, 'Meta', meta FROM k
        UNION ALL SELECT DISTINCT anio::TEXT, 'Umbral rojo', umbral_rojo FROM k
        ORDER BY 1, 2""", "line",
        linea("anio", ["valor"], serie="serie", extra={
            "series_settings": {"Meta": {"color": VERDE, "line.style": "dashed"},
                                "Umbral rojo": {"color": ROJO, "line.style": "dashed"}}}),
        tags_=tags("indicador", "banco", requeridos={"indicador": "ROE"}))
    banca_barras = pregunta(bd, col, "Comparación entre bancos (año de corte)", f"""
        SELECT banco, valor, semaforo FROM bi.v_kpi_banco_anual
        WHERE indicador = {filtro_ind}
          AND anio = (SELECT MAX(anio) FROM bi.v_kpi_banco_anual WHERE 1=1 [[AND anio <= {{{{anio}}}}]])
        ORDER BY valor DESC""", "row",
        {"graph.dimensions": ["banco"], "graph.metrics": ["valor"], "graph.show_values": True,
         "click_behavior": {"type": "link", "linkType": "url",
                            "linkTemplate": f"/dashboard/{ids['rep']}?banco={{{{banco}}}}&tab={tab_rep['Banca']}"}},
        tags_=tags("indicador", "anio", requeridos={"indicador": "ROE"}),
        descripcion="Clic en un banco para ver sus cuentas en Reporting.")
    banca_tabla = pregunta(bd, col, "Variación anual por banco", f"""
        SELECT banco AS "Banco", anio::TEXT AS "Año", valor AS "Valor", variacion_anual AS "Variación anual",
               semaforo AS "Semáforo"
        FROM bi.v_kpi_banco_anual WHERE indicador = {filtro_ind} [[AND banco = {{{{banco}}}}]]
        ORDER BY 1, 2""", "table", {"table.column_formatting": formato_semaforo("Semáforo")},
        tags_=tags("indicador", "banco", requeridos={"indicador": "ROE"}))

    ernc = pregunta(bd, col, "Capacidad acumulada (MW) y % ERNC", """
        SELECT anio::TEXT AS anio, mw_total_acumulado AS "MW acumulados", pct_ernc AS "% ERNC"
        FROM bi.v_ernc_anual WHERE 1=1 [[AND anio >= {{anio_desde}}]] ORDER BY 1""", "combo",
        {"graph.dimensions": ["anio"], "graph.metrics": ["MW acumulados", "% ERNC"],
         "series_settings": {"MW acumulados": {"display": "bar"},
                             "% ERNC": {"display": "line", "axis": "right", "color": VERDE}}},
        tags_=tags("anio_desde"))
    capacidad_nueva = pregunta(bd, col, "MW que entran en servicio por año y tipo", """
        SELECT anio_servicio::TEXT AS anio, clasificacion, SUM(potencia_neta_mw) AS mw
        FROM bi.v_capacidad_tecnologia
        WHERE 1=1 [[AND anio_servicio >= {{anio_desde}}]] [[AND ({{region}} = 'NACIONAL' OR region = {{region}})]]
        GROUP BY 1, 2 ORDER BY 1""", "bar",
        {"graph.dimensions": ["anio", "clasificacion"], "graph.metrics": ["mw"], "stackable.stack_type": "stacked"},
        tags_=tags("anio_desde", "region"))
    capacidad_tec = pregunta(bd, col, "Capacidad instalada por tecnología (MW)", """
        SELECT tecnologia, SUM(potencia_neta_mw) AS mw FROM bi.v_capacidad_tecnologia
        WHERE 1=1 [[AND ({{region}} = 'NACIONAL' OR region = {{region}})]]
        GROUP BY 1 ORDER BY 2 DESC""", "row",
        {"graph.dimensions": ["tecnologia"], "graph.metrics": ["mw"]}, tags_=tags("region"))
    comercio = pregunta(bd, col, "Importaciones vs exportaciones (KN) y cobertura", """
        SELECT anio::TEXT AS anio, importaciones_kn AS "Importaciones", exportaciones_kn AS "Exportaciones",
               cobertura_pct AS "Cobertura %"
        FROM bi.v_comercio_anual WHERE cobertura_pct IS NOT NULL [[AND anio >= {{anio_desde}}]] ORDER BY 1""", "combo",
        {"graph.dimensions": ["anio"], "graph.metrics": ["Importaciones", "Exportaciones", "Cobertura %"],
         "series_settings": {"Importaciones": {"display": "bar"}, "Exportaciones": {"display": "bar"},
                             "Cobertura %": {"display": "line", "axis": "right", "color": ROJO}}},
        tags_=tags("anio_desde"))
    productos = pregunta(bd, col, "Productos más importados (último año completo, KN)", """
        SELECT producto, SUM(cantidad_kn) AS kn FROM bi.v_comercio_mensual
        WHERE flujo = 'Importación'
          AND anio = (SELECT MAX(anio) FROM bi.v_comercio_anual WHERE cobertura_pct IS NOT NULL)
        GROUP BY 1 ORDER BY 2 DESC LIMIT 10""", "row",
        {"graph.dimensions": ["producto"], "graph.metrics": ["kn"]})

    cv_comb = pregunta(bd, col, "Dispersión (CV %) por combustible, última fecha", """
        SELECT combustible, cv_pct AS "CV %", semaforo FROM bi.v_precio_resumen
        WHERE region = {{region}} AND fecha = (SELECT MAX(fecha) FROM bi.v_precio_resumen)
        ORDER BY 2 DESC""", "bar",
        {"graph.dimensions": ["combustible"], "graph.metrics": ["CV %"], "graph.show_values": True,
         "graph.show_goal": True, "graph.goal_value": 5.0, "graph.goal_label": "Meta 5%"},
        tags_=tags("region", requeridos={"region": "NACIONAL"}))
    cv_tiempo = pregunta(bd, col, "Evolución del CV del combustible seleccionado", """
        SELECT fecha, cv_pct AS "CV %", brecha_pct AS "Brecha máx-mín %" FROM bi.v_precio_resumen
        WHERE region = {{region}} AND combustible = {{combustible}} ORDER BY 1""", "line",
        linea("fecha", ["CV %", "Brecha máx-mín %"], meta=5),
        tags_=tags("region", "combustible", requeridos={"region": "NACIONAL", "combustible": "DI"}))
    precio_region = pregunta(bd, col, "Precio promedio por región (última fecha)", """
        SELECT region, precio_promedio AS "Precio promedio", cv_pct AS "CV %" FROM bi.v_precio_resumen
        WHERE region <> 'NACIONAL' AND combustible = {{combustible}}
          AND fecha = (SELECT MAX(fecha) FROM bi.v_precio_resumen)
        ORDER BY 2""", "row",
        {"graph.dimensions": ["region"], "graph.metrics": ["Precio promedio"], "graph.show_values": True,
         "click_behavior": {"type": "link", "linkType": "url",
                            "linkTemplate": f"/dashboard/{ids['rep']}?region={{{{region}}}}&tab={tab_rep['Combustibles']}"}},
        tags_=tags("combustible", requeridos={"combustible": "DI"}),
        descripcion="Clic en una región para ver sus estaciones en Reporting.")
    marcas = pregunta(bd, col, "Participación de distribuidores (% de estaciones)", """
        SELECT distribuidor, participacion_pct AS "% estaciones" FROM bi.v_participacion_distribuidor
        WHERE fecha = (SELECT MAX(fecha) FROM bi.v_participacion_distribuidor)
        ORDER BY 2 DESC LIMIT 10""", "row",
        {"graph.dimensions": ["distribuidor"], "graph.metrics": ["% estaciones"], "graph.show_values": True})

    a = Tablero(ids["ana"], p_ana, ["Banca", "Energía", "Combustibles"])
    m_ind = {"indicador": "indicador"}
    for pest in ("Banca", "Energía", "Combustibles"):
        a.en(pest).texto(navegacion(ids, "ana", f"Pestaña **{pest}**. Cambie los filtros de arriba para comparar "
                                    "y buscar la causa de las desviaciones del Dashboard."), alto=2)
    a.en("Banca").agregar(ficha, 24, 4, mapeo=m_ind)
    a.en("Energía").agregar(fichas_tema("PCT_ERNC_CAPACIDAD", "COBERTURA_EXPORTADORA"), 24, 3)
    a.en("Combustibles").agregar(fichas_tema("CV_PRECIO_COMBUSTIBLE"), 24, 3)
    a.en("Banca").agregar(banca_linea, 14, 6).agregar(banca_barras, 10, 6).salto().agregar(banca_tabla, 24, 6)
    a.en("Energía").agregar(ernc, 12, 6).agregar(capacidad_nueva, 12, 6).salto() \
        .agregar(comercio, 12, 6).agregar(productos, 12, 6).salto().agregar(capacidad_tec, 24, 6)
    a.en("Combustibles").agregar(cv_comb, 12, 6).agregar(cv_tiempo, 12, 6).salto() \
        .agregar(precio_region, 12, 7).agregar(marcas, 12, 7)
    a.guardar()

    tab_ana = pestanas(ids['ana'])
    tema = {'ROA': 'Banca', 'ROE': 'Banca', 'APALANCAMIENTO': 'Banca', 'PCT_ERNC_CAPACIDAD': 'Energía',
            'COBERTURA_EXPORTADORA': 'Energía', 'CV_PRECIO_COMBUSTIBLE': 'Combustibles'}
    tab_de = {k: tab_ana[v] for k, v in tema.items()}
    caso_tab = 'CASE indicador ' + ' '.join(f"WHEN '{k}' THEN '{v}'" for k, v in tab_de.items()) + ' END'


    # ======================================================================= 1 · DASHBOARD
    series = {
        "ROA": ("ROA del sistema bancario (%)", "%", 1),
        "ROE": ("ROE del sistema bancario (%)", "%", 12),
        "APALANCAMIENTO": ("Apalancamiento del sistema (veces)", "veces", 11),
        "PCT_ERNC_CAPACIDAD": ("% ERNC en la capacidad instalada", "%", 50),
        "COBERTURA_EXPORTADORA": ("Cobertura exportadora de combustibles (%)", "%", 5),
        "CV_PRECIO_COMBUSTIBLE": ("Dispersión del precio del Diésel · CV (%)", "%", 5),
    }
    desde = {"PCT_ERNC_CAPACIDAD": 2005}
    escalares, tendencias = {}, {}
    for ind, (titulo, unidad, meta) in series.items():
        filtro = f" AND anio >= {desde[ind]}" if ind in desde else ""
        sql = f"SELECT fecha, valor FROM bi.v_kpi_serie WHERE indicador = '{ind}'{filtro} ORDER BY fecha"
        menor_mejor = ind in ("APALANCAMIENTO", "CV_PRECIO_COMBUSTIBLE")
        corto = {"ROA": "ROA sistema", "ROE": "ROE sistema", "APALANCAMIENTO": "Apalancamiento",
                 "PCT_ERNC_CAPACIDAD": "% ERNC", "COBERTURA_EXPORTADORA": "Cobertura export.",
                 "CV_PRECIO_COMBUSTIBLE": "CV Diésel"}[ind]
        signo = "≤" if menor_mejor else "≥"
        escalares[ind] = pregunta(bd, col, f"{corto} · meta {signo} {meta}", sql, "smartscalar",
                                  {"scalar.field": "valor", "scalar.switch_positive_negative": menor_mejor},
                                  descripcion=f"Último valor y variación contra el periodo anterior. Meta: {meta} {unidad}.")
        sql_t = (f"SELECT periodo AS \"Periodo\", valor AS \"{titulo}\", meta AS \"Meta\", umbral_rojo AS \"Umbral rojo\" "
                 f"FROM bi.v_kpi_serie WHERE indicador = '{ind}'{filtro} ORDER BY fecha")
        tendencias[ind] = pregunta(bd, col, f"Tendencia · {titulo}", sql_t, "line",
                                   linea("Periodo", [titulo, "Meta", "Umbral rojo"], extra={
                                       "series_settings": {"Meta": {"color": VERDE, "line.style": "dashed"},
                                                           "Umbral rojo": {"color": ROJO, "line.style": "dashed"}},
                                       "graph.show_values": False}))

    estado = pregunta(bd, col, "Semáforo de KPIs (estado actual)", f"""
        SELECT kpi AS "KPI", estado AS "Estado", periodo AS "Periodo", valor AS "Valor", unidad AS "Unidad",
               meta AS "Meta", umbral_rojo AS "Umbral rojo", valor_anterior AS "Valor anterior",
               variacion AS "Variación", usuario_responsable AS "Responsable", indicador, {caso_tab} AS tab
        FROM bi.v_kpi_estado ORDER BY orden""", "table",
        {"table.column_formatting": formato_semaforo("Estado", por_contenido=True),
         "column_settings": {'["name","KPI"]': {"click_behavior": {
             "type": "link", "linkType": "url",
             "linkTemplate": f"/dashboard/{ids['ana']}?indicador={{{{indicador}}}}&tab={{{{tab}}}}"}}}},
        descripcion="Clic en el nombre de un KPI para abrir su análisis.")

    actualizado = pregunta(bd, col, "Última actualización de los KPIs", """
        SELECT to_char(ultima_actualizacion_kpis, 'DD-MM-YYYY HH24:MI') AS "Última actualización"
        FROM bi.v_ultima_carga""", "scalar")

    d = Tablero(ids["dash"], [])
    d.texto(navegacion(ids, "dash", "Estado general de la gestión. 🟢 en meta · 🟡 alerta · 🔴 fuera de umbral. "
                       "Clic en un KPI del semáforo para ir a su análisis."), ancho=18, alto=3)
    d.agregar(actualizado, 6, 3).salto()
    link_ana = {"click_behavior": {"type": "link", "linkType": "url",
                                   "linkTemplate": f"/dashboard/{ids['ana']}"}}
    for ind in series:
        vis = {"click_behavior": {"type": "link", "linkType": "url",
                                  "linkTemplate": f"/dashboard/{ids['ana']}?indicador={ind}&tab={tab_de[ind]}"}}
        d.agregar(escalares[ind], 4, 3, vis=vis)
    d.salto().agregar(estado, 24, 5).salto()
    for ind in series:
        d.agregar(tendencias[ind], 8, 5, vis=link_ana)
    d.guardar()

    return ids


def main():
    esperar_metabase()
    iniciar_sesion()
    bd = registrar_bd()
    col = nueva_coleccion()
    ids = construir(bd, col)
    api("PUT", "/api/setting/custom-homepage", {"value": True}, ok_404=True)
    api("PUT", "/api/setting/custom-homepage-dashboard", {"value": ids["dash"]}, ok_404=True)
    print("Listo. Tableros:")
    for k, n in (("dash", "Dashboard"), ("ana", "Analysis"), ("rep", "Reporting")):
        print(f"  {n}: http://localhost:{os.environ.get('MB_PORT', '3000')}/dashboard/{ids[k]}")


if __name__ == "__main__":
    main()
