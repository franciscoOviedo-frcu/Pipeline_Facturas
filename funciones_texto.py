import json
import re
from pathlib import Path
from typing import Optional
import ollama
import pdfplumber
from schemas import FacturaExtraida

CODIGOS_ARCA = {
    1: "FC-A", 2: "ND-A", 3: "NC-A",
    6: "FC-B", 7: "ND-B", 8: "NC-B",
    11: "FC-C", 12: "ND-C", 13: "NC-C",
    19: "FC-E", 20: "ND-E", 21: "NC-E",
    195: "FC-T", 196: "ND-T", 197: "NC-T",
}

SYSTEM_PROMPT = """Eres un asistente especializado en extracción de datos de comprobantes fiscales argentinos (ARCA/AFIP).
Extrae únicamente la información presente en el texto del comprobante y devuélvela respetando exactamente el esquema JSON solicitado.
Reglas estrictas:
- Razón social y CUIT (`razon_social` y `cuit`): deben corresponder SIEMPRE al EMISOR (proveedor), nunca al receptor/cliente.
- Tipo de comprobante (`tipo_comprobante`): utiliza el código exacto del esquema según el código oficial de ARCA/AFIP:
  001=FC-A, 002=ND-A, 003=NC-A, 006=FC-B, 007=ND-B, 008=NC-B, 011=FC-C, 012=ND-C, 013=NC-C, 019=FC-E, 020=ND-E, 021=NC-E, 195=FC-T, 196=ND-T, 197=NC-T.
- Número de comprobante (`numero_comprobante`): combina SIEMPRE el Punto de Venta (5 dígitos) y el Comp. Nº / Número Correlativo (8 dígitos) separados por un guion (ej.: 00002-00453744). Nunca omitas el Punto de Venta.
- Formato numérico: convierte importes en formato argentino (ej.: 12.500,50) a formato decimal estándar (12500.50). Copia los importes tal como figuran en el comprobante sin hacer restas ni cálculos mentales.
- IVA e impuestos (Ley 27.743 - Régimen de Transparencia Fiscal al Consumidor): si el comprobante informa "IVA Contenido", extrae ese monto en `iva` (y "Otros Impuestos Nacionales Indirectos" en `otros_impuestos`). Si el comprobante no discrimina IVA ni informa "IVA Contenido", asigna `0.0` a `iva` y establece `subtotal` igual a `total`.
- No inventes datos ni ítems que no figuren en el comprobante."""


def extraer_texto(ruta_archivo) -> str:
    ruta = Path(ruta_archivo)
    if not ruta.exists():
        raise FileNotFoundError(f"El archivo no existe: {ruta}")

    paginas_texto = []
    with pdfplumber.open(ruta) as pdf:
        for pagina in pdf.pages:
            texto_pagina = pagina.extract_text(layout=True)
            if texto_pagina:
                paginas_texto.append(texto_pagina)

    return "\n".join(paginas_texto)


def limpiar_texto(texto: str) -> str:
    lineas_limpias = []
    for linea in texto.splitlines():
        limpia = re.sub(r"[ \t]{2,}", "  ", linea.strip())
        if limpia:
            lineas_limpias.append(limpia)
    return "\n".join(lineas_limpias)


def detectar_tipo_comprobante(texto_limpio: str) -> Optional[str]:
    encabezado = "\n".join(texto_limpio.splitlines()[:12])

    match_cod = re.search(r"\bC[ÓO]D(?:IGO)?\.?\s*0*(\d{1,3})\b", encabezado, re.IGNORECASE)
    if match_cod:
        codigo = int(match_cod.group(1))
        if codigo in CODIGOS_ARCA:
            return CODIGOS_ARCA[codigo]

    patrones_texto = [
        (r"\bNOTA\s+DE\s+CR[ÉE]DITO\s+([ABCET])\b", "NC"),
        (r"\bNOTA\s+DE\s+D[ÉE]BITO\s+([ABCET])\b", "ND"),
        (r"\bFACTURAS?\s+([ABCET])\b", "FC"),
        (r"\b([ABCET])\s+FACTURAS?\b", "FC"),
    ]
    for patron, prefijo in patrones_texto:
        match = re.search(patron, encabezado, re.IGNORECASE)
        if match:
            return f"{prefijo}-{match.group(1).upper()}"

    match_codigo_suelto = re.search(
        r"(?<![-\d])(0(?:0[123678]|1[1239]|2[01])|19[567])(?![-\d])",
        encabezado,
    )
    if match_codigo_suelto:
        return CODIGOS_ARCA[int(match_codigo_suelto.group(1))]

    return None


def estructurar_texto(texto_no_estructurado: str, modelo: str = "qwen2.5") -> FacturaExtraida:
    if not texto_no_estructurado or not texto_no_estructurado.strip():
        raise ValueError("El texto extraído del PDF está vacío.")

    texto_limpio = limpiar_texto(texto_no_estructurado)
    tipo_detectado = detectar_tipo_comprobante(texto_limpio)

    response = ollama.chat(
        model=modelo,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Extrae los datos del siguiente comprobante:\n\n{texto_limpio}"},
        ],
        format=FacturaExtraida.model_json_schema(),
        options={"temperature": 0},
    )

    datos = json.loads(response.message.content)
    if tipo_detectado is not None:
        datos["tipo_comprobante"] = tipo_detectado

    return FacturaExtraida.model_validate(datos)
