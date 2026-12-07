# Informe E3 · Del ETL a la decisión: solución BI con estructura DAR

INF-522 · Universidad Católica del Maule · Entrega: 8 de diciembre, 23:59
Integrantes: _completar_

> Borrador listo para pasar a PDF. Las cifras son las del 6 de diciembre de 2026 (datos de la E2);
> si se vuelve a correr el ETL, actualizar los números de la sección 7 con lo que muestre el tablero.

## 1. Problema de gestión

Una empresa regional de transporte y logística del Maule necesita decidir con datos públicos tres cosas
que hoy resuelve por intuición:

1. **Tesorería:** en qué bancos mantener su caja y depósitos (riesgo de contraparte).
2. **Operación de flota:** dónde y con qué distribuidor cargar combustible (el Diésel es su principal costo variable).
3. **Estrategia:** cuán expuesta está al precio de combustibles importados y cuándo conviene avanzar
   en contratos de energía renovable y electromovilidad.

La E2 dejó un pipeline en Airflow que extrae de la **CMF** (balances y resultados de 5 bancos) y de la
**CNE** (precios por estación, capacidad eléctrica, comercio exterior) hacia PostgreSQL. La E3 convierte
esos datos en un producto BI con tres niveles: Dashboard, Analysis y Reporting.

## 2. Usuarios y necesidades

| | Gerente General | Analista de Finanzas / Tesorería | Jefe de Flota / Compras |
|---|---|---|---|
| **Tipo de consumo** | Ejecutivo (consumidor pasivo) | Power User | Usuario operativo |
| **Decisiones** | Plan de contratos de energía y electromovilidad; nivel de cobertura ante precio de combustibles; aprobar política de bancos | Qué bancos mantener o reducir; poner bancos en vigilancia | Dónde cargar, con qué distribuidor, convenios por región |
| **Preguntas** | ¿Estamos en meta? ¿Qué KPI se desvió y desde cuándo? | ¿Qué banco explica la caída del sistema? ¿Es por utilidad o por patrimonio? | ¿Qué estaciones están bajo el promedio de mi región hoy? ¿Qué tan disperso está el precio? |
| **Frecuencia** | Mensual (comité) | Mensual, al publicar la CMF | Diaria / semanal |
| **Detalle** | Agregado: 6 números, semáforo y tendencia | Por banco, año y cuenta; comparaciones | Registro por estación, exportable |
| **Vista principal** | 1 · Dashboard | 2 · Analysis | 3 · Reporting |
| **KPIs a cargo** | % ERNC, Cobertura exportadora | ROA, ROE, Apalancamiento | CV del precio |

## 3. Fichas de KPIs

Todos se calculan en SQL sobre el modelo dimensional de la E2 (`sql/mart_kpis.sql`) y se exponen en
`bi.v_kpi_ficha`, que el tablero muestra al elegir un KPI. Semáforo: verde = en meta, amarillo = alerta,
rojo = fuera de umbral.

| # | KPI | Objetivo | Fórmula | Fuente / tablas | Periodicidad | Meta / umbral | Responsable | Decisión que apoya |
|---|---|---|---|---|---|---|---|---|
| 1 | ROA | Eficiencia con que el banco usa sus activos | Utilidad / Activos × 100 | CMF balances y resultados → `dw.fact_finanzas_banco` → `mart.kpi_anual` | Anual (cierre del último mes) | Verde ≥ 1 % · Rojo < 0,5 % | Analista de Finanzas | Mantener o reducir depósitos en cada banco |
| 2 | ROE | Retorno sobre el capital del banco | Utilidad / Patrimonio × 100 | Ídem | Anual | Verde ≥ 12 % · Rojo < 8 % | Analista de Finanzas | Revisar bancos con caída fuerte |
| 3 | Apalancamiento | Solvencia: deuda por peso de capital | Pasivos / Patrimonio | CMF balances | Anual | Verde ≤ 11 · Rojo > 14 veces | Analista de Finanzas | Poner en vigilancia y limitar montos |
| 4 | % ERNC capacidad | Avance de la transición energética | MW ERNC acumulados / MW totales × 100 | CNE capacidad → `dw.fact_capacidad` | Anual | Verde ≥ 50 % · Rojo < 30 % | Gerente General | Contratos PPA renovables y electromovilidad |
| 5 | Cobertura exportadora | Dependencia de combustibles importados | Exportaciones KN / Importaciones KN × 100 (solo años con 12 meses) | CNE importación/exportación → `dw.fact_comercio_exterior` | Anual | Verde ≥ 5 % · Rojo < 2 % | Gerente General | Coberturas de precio o stock de seguridad |
| 6 | CV precio combustible | Dispersión del precio entre estaciones | Desv. estándar / Promedio × 100, por combustible y región (el Dashboard muestra Diésel nacional) | CNE estaciones → `dw.fact_precio_combustible` → `mart.kpi_precio_combustible` | Diaria | Verde ≤ 5 % · Rojo > 10 % | Jefe de Flota | Dónde y con quién cargar |

**Justificación de metas.** ROA ≥ 1 % y ROE ≥ 12 % son referencias habituales de rentabilidad bancaria
sana; apalancamiento sobre 14 veces equivale a capital bajo el 7 % de los activos. La meta de 50 % ERNC
toma como referencia la trayectoria de la política energética nacional. Un CV bajo 5 % indica un
mercado donde elegir estación no cambia mucho el costo; sobre 10 % elegir bien sí ahorra.
_(Revisar y ajustar el texto de justificación con lo visto en clases.)_

**Nivel sistema.** Para el Dashboard, ROA, ROE y apalancamiento del "sistema" se calculan ponderados
(Σ utilidad / Σ activos de los 5 bancos), no como promedio simple, para que un banco grande pese lo que
corresponde (`bi.v_kpi_serie`).

## 4. Herramienta seleccionada: Metabase

| Criterio | Metabase |
|---|---|
| Costo y licencia | Open source (AGPL), gratuito |
| Despliegue | Contenedor Docker, junto al Airflow de la E2 |
| Conexión | Directa a PostgreSQL, consulta en vivo (sin extractos) |
| DAR | Tableros con pestañas, filtros, clic para navegar entre tableros, tablas con formato condicional |
| Exportación | Cada tabla descarga CSV, XLSX o JSON |
| Reproducibilidad | Toda la configuración se crea por su API REST con un script |

Se descartó Power BI por pauta, y Tableau/Qlik por licencia y porque no se ejecutan en Docker.
Superset era viable, pero Metabase es más simple de configurar por API y de usar para perfiles no técnicos.

## 5. Arquitectura e integración de datos

```
APIs CMF y CNE ─► Airflow (Docker) ─► PostgreSQL 18
   etl_cmf_indicadores (mensual)        raw → staging → dw (modelo estrella) → mart (KPIs)
   etl_cne (diario) ─ asset dw_cne ─►   indicadores_gestion (recalcula mart)
                                                       │
                                         esquema bi: 14 vistas (capa semántica)
                                                       │  rol bi_lector (solo lectura, solo esquema bi)
                                         Metabase v0.65.8 (Docker) ─► 3 tableros DAR
```

* **Conexión directa y reproducible:** Metabase lee las vistas `bi.*` en cada consulta; no hay archivos
  exportados. `scripts/iniciar.ps1` crea vistas, rol y tableros desde cero.
* **Trazabilidad:** cada ficha indica la tabla de origen; la pestaña *Auditoría ETL* de Reporting muestra
  cada tarea de Airflow con filas leídas, cargadas, rechazadas, % de nulos y estado
  (`audit.etl_audit`); el Dashboard muestra la hora de la última actualización de los KPIs.
* **Seguridad:** credenciales solo en `.env` (excluido del repositorio); Metabase no puede leer `raw`,
  `staging`, `dw` ni `mart` directamente, solo las vistas.
* **Demo con tableros vacíos:** `sql/90_reset_demo.sql` respalda y vacía las tablas; al correr el ETL los
  tableros se llenan solos.

## 6. Diseño DAR

**Dashboard (ejecutivo).** Fila de 6 tarjetas con el último valor y la variación contra el periodo
anterior (flecha verde/roja según el sentido del KPI); tabla "Semáforo de KPIs" con meta, umbral,
variación, estado (🟢🟡🔴) y responsable; 6 gráficos de tendencia con línea de meta y de umbral rojo.
Clic en un KPI → abre su pestaña en Analysis con el KPI ya filtrado.

**Analysis (exploración).** Filtros: indicador, banco, año de corte, desde el año, región y combustible.
* *Banca:* ficha del KPI, serie por banco contra meta y umbral, comparación entre bancos en el año de
  corte (clic → cuentas del banco en Reporting), tabla de variación anual con semáforo.
* *Energía:* capacidad acumulada y % ERNC, MW nuevos por año (ERNC vs convencional) filtrable por
  región, importaciones vs exportaciones con la cobertura, productos más importados, capacidad por tecnología.
* *Combustibles:* CV por combustible con línea de meta, evolución del CV y de la brecha, precio promedio
  por región (clic → estaciones de esa región en Reporting), participación de distribuidores.

**Reporting (detalle).** Pestañas con fichas completas, serie de KPIs, KPIs y cuentas por banco,
capacidad y comercio exterior, precios por estación ordenados del más barato al más caro con la diferencia
contra el promedio regional, resumen diario de precios y auditoría del ETL. Todas las tablas se descargan
(⋯ → Descargar resultados → CSV/XLSX/JSON).

_(Insertar aquí capturas de los tres tableros.)_

## 7. Hallazgos

**Hallazgo 1 · El ROE de Banco BICE cayó a rojo, pero no por pérdidas.**
Su ROE pasó de 15,29 % (2024) a 7,61 % (2025), bajo el umbral de 8 %, y su ROA de 1,27 % a 0,70 %. En
Reporting se ve la causa: la utilidad subió levemente (≈ +3 %), mientras el patrimonio se duplicó
(+108 %). El sistema en conjunto sigue en verde (ROE 16,13 %).
*Acción sugerida:* no retirar fondos automáticamente; dejar a BICE "en revisión" y confirmar con sus
estados financieros si es un aumento de capital (que mejora la solvencia: su apalancamiento bajó a 9,94)
o un cambio contable. *Limitación:* son 5 bancos y datos anuales; el semáforo no distingue la causa.

**Hallazgo 2 · La dependencia de combustibles importados vuelve a crecer.**
La cobertura exportadora bajó de 6,38 % (2023) a 4,23 % (2024) y 3,14 % (2025), en alerta amarilla;
las importaciones subieron cerca de 4 % en 2025.
*Acción sugerida:* evaluar contratos de precio fijo o coberturas para el Diésel de la flota.
*Limitación:* el indicador es nacional y solo usa años con los 12 meses informados.

**Hallazgo 3 · Elegir bien la estación sí importa en regiones.**
El Diésel tiene un CV nacional de 3,3 % (verde), pero la brecha entre estaciones es alta: en el Maule el
promedio es $1.481/L con mínimo $1.450 y máximo $1.658. Cargar en estaciones cercanas al mínimo ahorra
≈ $31 por litro frente al promedio (≈ $31.000 cada 1.000 L). El GLP está en rojo (CV 11,35 %).
*Acción sugerida:* usar el reporte de estaciones ordenado por precio para definir estaciones preferentes
por ruta y renegociar convenios. *Limitación:* la API entrega solo el precio vigente; el historial
depende de que el ETL corra a diario.

**Hallazgo 4 · La capacidad ERNC superó la meta.** Pasó de 48,1 % (2024) a 51,1 % (2025) y 53,1 % en 2026.
*Acción sugerida:* buen momento para cotizar contratos PPA renovables para bodegas y carga eléctrica.

## 8. Limitaciones

* CMF: 5 bancos y 2020–2025; 2020–2021 vienen en otra escala de montos (los ratios no cambian).
* La CNE entrega solo el precio del día: el historial existe solo desde que el ETL corre a diario.
* Metabase usa su base interna H2 en un volumen Docker (suficiente para uso local, no para producción).
* El año de capacidad ERNC 2026 está en curso.

## 9. Conclusiones

_(Completar: qué aprendió el grupo, qué decisiones habilita el tablero, mejoras futuras como alertas
por correo de Metabase cuando un KPI pase a rojo o agregar más bancos.)_
