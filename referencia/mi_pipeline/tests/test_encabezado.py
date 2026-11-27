from mi_pipeline.extraccion.encabezado import datos_encabezado

def test_metadata():
    enc = ("RESOLUCIÓN N° 1234-2024/INDECOPI\nLima, 15 de marzo de 2024\n"
           "DENUNCIANTE: JUAN PEREZ\nDENUNCIADO: BANCO XYZ S.A.")
    d = datos_encabezado(enc)
    assert d["nro_resolucion"] == "1234-2024/INDECOPI"
    assert d["fecha_resolucion"] == "2024-03-15"
    assert d["denunciante"] == "JUAN PEREZ"
    assert d["denunciado"] == "BANCO XYZ S.A."