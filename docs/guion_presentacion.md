# Guion de presentación E3 (10 láminas, 8–10 minutos)

| # | Lámina | Contenido | Quién |
|---|---|---|---|
| 1 | Portada | Título, integrantes, "Del ETL a la decisión" | |
| 2 | Problema | Empresa de transporte del Maule: tesorería, flota y estrategia energética | |
| 3 | Usuarios | Tabla de 3 perfiles: Gerente General, Analista de Finanzas, Jefe de Flota | |
| 4 | KPIs | 6 KPIs con meta y responsable (tabla resumida de las fichas) | |
| 5 | Arquitectura | APIs → Airflow → PostgreSQL (raw/staging/dw/mart) → vistas bi → Metabase | |
| 6 | Por qué Metabase | Open source, Docker, conexión directa, filtros, descarga, configuración por API | |
| 7 | DAR | Captura de los tres tableros y cómo se navega entre ellos | |
| 8 | Demo en vivo | (Pasar a la demo) | |
| 9 | Hallazgos | BICE (ROE rojo por patrimonio), cobertura en baja, brecha de Diésel en regiones | |
| 10 | Limitaciones y cierre | Limitaciones y próximos pasos | |

## Secuencia de la demo (ensayarla antes)

**Antes de entrar:** Docker Desktop, PostgreSQL, Airflow (`C:\airflow-docker`) y Metabase arriba;
pestañas abiertas en Airflow (localhost:8080) y Metabase (localhost:3000).

1. Ejecutar `.\scripts\demo_1_vaciar.ps1` → F5 en Metabase: **tableros vacíos**.
2. Ejecutar `.\scripts\demo_2_ejecutar_etl.ps1`, o lanzar en Airflow `etl_cmf_indicadores` y luego
   `etl_cne`. Mientras corre (~4 min), explicar la arquitectura en la vista Graph de Airflow.
3. F5 en Metabase: aparecen los 6 KPIs y la hora de "Última actualización".
4. Cuando el docente elija un KPI (ejemplo: ROE):
   * **Decisión y usuario:** fila del KPI en el semáforo (columna Responsable).
   * **Fórmula y fuente:** clic en el KPI → Analysis muestra su ficha.
   * **Dashboard → Analysis:** el clic ya lleva a la pestaña correcta con el filtro puesto.
   * **Analysis → Reporting:** clic en un banco (o región) → tabla de detalle; mostrar *Descargar resultados*.
   * **Hallazgo y acción:** ver sección 7 del informe.
5. Después: `.\scripts\demo_3_restaurar.ps1` (o `-Modo todo` si algo falló).

## Preguntas individuales probables

* ¿Por qué el ROE del sistema no es el promedio de los bancos? → Ponderado: Σutilidad / Σpatrimonio.
* ¿De dónde sale cada número? → Ficha (tablas de origen) y pestaña Auditoría ETL.
* ¿Cómo se actualiza el BI? → Metabase consulta las vistas en vivo; Airflow recalcula `mart` al cargar `dw`.
* ¿Dónde están las credenciales? → Solo en `.env`; Metabase usa `bi_lector`, de solo lectura.
* ¿Por qué el CV de Diésel está verde pero conviene elegir estación? → CV mide dispersión relativa
  nacional; la brecha máx–mín en una región puede ser 14 %.
* ¿Por qué se vacían los datos y no se borra la base? → Se conservan dimensiones y definiciones;
  los hechos y KPIs se recalculan con el ETL. Hay respaldo para volver atrás.
