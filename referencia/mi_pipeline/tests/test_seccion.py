from mi_pipeline.extraccion.seccion import cortar_antecedentes, obtener_encabezado

def test_corte_basico():
    texto = "RESOLUCIÓN N° 1-2024\nDenunciante: A\nI. ANTECEDENTES\nEl usuario reclamó cobros.\nII. ANÁLISIS\nSe evalúa.\n"
    assert cortar_antecedentes(texto) == "El usuario reclamó cobros."
    assert "Denunciante" in obtener_encabezado(texto)

def test_sin_tilde():
    assert cortar_antecedentes("ANTECEDENTES:\nHechos.\nANALISIS DEL CASO\nFin.") == "Hechos."

def test_sin_seccion():
    assert cortar_antecedentes("solo texto") is None