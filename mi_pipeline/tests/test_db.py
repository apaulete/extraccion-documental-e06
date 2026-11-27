import sqlite3
from mi_pipeline.documento import Documento
from mi_pipeline.almacenamiento import db

def test_upsert_conserva_fecha_creacion(tmp_path):
    ruta = tmp_path / "t.sqlite"
    db.init_db(ruta)
    db.upsert(Documento(ubicacion_relativa="a.pdf", texto_crudo="hola", estado="cargado"), ruta)
    with sqlite3.connect(ruta) as con:
        con.execute("UPDATE resoluciones SET fecha_creacion='2000-01-01T00:00:00+00:00'")
    db.actualizar(ruta, "a.pdf", estado="extraido", antecedentes="x")
    f = db.obtener(ruta, "a.pdf")
    assert f["fecha_creacion"] == "2000-01-01T00:00:00+00:00"
    assert f["estado"] == "extraido"