"""Lista colecciones y tableros de Metabase con su cantidad de tarjetas (diagnóstico)."""
import setup_metabase as s

s.iniciar_sesion()
for c in s.api("GET", "/api/collection"):
    if "E3" in str(c.get("name")):
        print("COLECCION", c["id"], c["name"], "archivada=", c.get("archived"))
for d in s.api("GET", "/api/dashboard/"):
    detalle = s.api("GET", f"/api/dashboard/{d['id']}")
    print(d["id"], d["name"], "archivado=", d.get("archived"), "tarjetas=", len(detalle.get("dashcards", [])),
          "coleccion=", d.get("collection_id"))
