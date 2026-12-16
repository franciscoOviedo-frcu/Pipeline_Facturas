import re
from datetime import date, datetime
from typing import List, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TipoComprobante = Literal[
    "FC-A", "FC-B", "FC-C", "FC-E", "FC-T",
    "NC-A", "NC-B", "NC-C", "NC-E", "NC-T",
    "ND-A", "ND-B", "ND-C", "ND-E", "ND-T",
]


class ItemFactura(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    descripcion: str = Field(..., min_length=1, description="Descripción del producto o servicio")
    cantidad: float = Field(..., gt=0, description="Cantidad de unidades o medida")
    precio_unitario: float = Field(..., description="Precio unitario neto del ítem")


class FacturaExtraida(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    razon_social: str = Field(
        ...,
        min_length=1,
        max_length=150,
        description="Razón social o nombre del proveedor EMISOR",
    )
    cuit: str = Field(
        ...,
        max_length=13,
        description="CUIT del proveedor EMISOR en formato xx-xxxxxxxx-x",
    )
    categoria_proveedor: str = Field(
        default="General",
        max_length=50,
        description="Rubro del proveedor (ej: Servicios, Insumos, Logística, Tecnología)",
    )
    tipo_comprobante: TipoComprobante = Field(
        ...,
        description="Código de tipo de comprobante (ej: FC-A, FC-B, FC-C, NC-A, ND-A)",
    )
    numero_comprobante: str = Field(
        ...,
        min_length=1,
        max_length=20,
        description="Punto de venta (5 dígitos) y número (8 dígitos), ej: 00001-00000125",
    )
    fecha: date = Field(..., description="Fecha de emisión en formato YYYY-MM-DD")
    subtotal: float = Field(..., description="Importe neto gravado o subtotal antes de impuestos")
    iva: float = Field(default=0.0, description="Monto total de IVA (0.0 si no discrimina)")
    otros_impuestos: float = Field(
        default=0.0,
        description="Percepciones de IIBB, impuestos internos u otros tributos (0.0 si no hay)",
    )
    total: float = Field(..., description="Importe total final de la factura")
    items: List[ItemFactura] = Field(
        ...,
        min_length=1,
        description="Detalle de líneas o ítems de la factura",
    )

    @field_validator("cuit", mode="before")
    @classmethod
    def formatear_cuit(cls, valor: str) -> str:
        if not isinstance(valor, str):
            raise ValueError("El CUIT debe ser una cadena de texto")
        digitos = re.sub(r"\D", "", valor)
        if len(digitos) != 11:
            raise ValueError(f"CUIT inválido (se esperaban 11 dígitos): {valor!r}")
        return f"{digitos[:2]}-{digitos[2:10]}-{digitos[10:]}"

    @field_validator("numero_comprobante", mode="before")
    @classmethod
    def formatear_numero_comprobante(cls, valor: str) -> str:
        if not isinstance(valor, str):
            raise ValueError("El número de comprobante debe ser una cadena de texto")
        limpio = valor.strip()
        partes = re.split(r"[-\s/]+", limpio)
        if len(partes) == 2 and partes[0].isdigit() and partes[1].isdigit():
            return f"{partes[0].zfill(5)}-{partes[1].zfill(8)}"
        if limpio.isdigit() and len(limpio) == 13:
            return f"{limpio[:5]}-{limpio[5:]}"
        if not limpio:
            raise ValueError("El número de comprobante no puede estar vacío")
        return limpio

    @field_validator("fecha", mode="before")
    @classmethod
    def parsear_fecha(cls, valor):
        if isinstance(valor, str):
            limpio = valor.strip()
            for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
                try:
                    return datetime.strptime(limpio, fmt).date()
                except ValueError:
                    continue
        return valor

    @model_validator(mode="after")
    def validar_totales(self) -> "FacturaExtraida":
        impuestos = self.iva + self.otros_impuestos
        if (
            self.tipo_comprobante.endswith("-B")
            and impuestos > 0
            and abs(self.subtotal - self.total) <= 0.05
        ):
            self.subtotal = round(self.total - impuestos, 2)

        esperado = self.subtotal + impuestos
        diferencia = abs(esperado - self.total)
        if diferencia > 0.05:
            raise ValueError(
                f"RN01 incumplida: subtotal ({self.subtotal}) + iva ({self.iva}) "
                f"+ otros_impuestos ({self.otros_impuestos}) = {esperado:.2f}, "
                f"difiere del total ({self.total:.2f}) en {diferencia:.2f}"
            )
        return self
