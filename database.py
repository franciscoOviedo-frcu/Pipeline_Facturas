import os
import re
from datetime import date
from decimal import Decimal
from typing import List, Optional
from sqlalchemy import (
    BigInteger,
    Date,
    ForeignKey,
    Numeric,
    String,
    Unicode,
    UniqueConstraint,
    create_engine,
    select,
    text,
)
from sqlalchemy.engine import Engine, URL
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship
from schemas import FacturaExtraida

DEFAULT_SERVIDOR = r"(localdb)\mssqllocaldb"
DEFAULT_BASE_DATOS = "Facturas"
DEFAULT_DRIVER = "ODBC Driver 17 for SQL Server"


class Base(DeclarativeBase):
    pass


class Dim_Proveedores(Base):
    __tablename__ = "Dim_Proveedores"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    razon_social: Mapped[str] = mapped_column(Unicode(150), nullable=False)
    cuit: Mapped[str] = mapped_column(String(13), unique=True, nullable=False)
    categoria: Mapped[str] = mapped_column(Unicode(50), nullable=False, default="General")

    facturas: Mapped[List["Fact_Factura"]] = relationship(back_populates="proveedor")


class Fact_Factura(Base):
    __tablename__ = "Fact_Factura"
    __table_args__ = (
        UniqueConstraint(
            "id_proveedor",
            "tipo_comprobante",
            "numero_comprobante",
            name="uq_factura_proveedor_tipo_numero",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    numero_comprobante: Mapped[str] = mapped_column(String(20), nullable=False)
    tipo_comprobante: Mapped[str] = mapped_column(String(10), nullable=False)
    id_proveedor: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("Dim_Proveedores.id"), nullable=False
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)
    iva: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False, default=Decimal("0.00"))
    otros_impuestos: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), nullable=False, default=Decimal("0.00")
    )
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    proveedor: Mapped["Dim_Proveedores"] = relationship(back_populates="facturas")
    detalles: Mapped[List["Fact_DetalleFactura"]] = relationship(
        back_populates="factura", cascade="all, delete-orphan"
    )


class Fact_DetalleFactura(Base):
    __tablename__ = "Fact_DetalleFactura"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    id_factura: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("Fact_Factura.id"), nullable=False
    )
    descripcion: Mapped[str] = mapped_column(Unicode(500), nullable=False)
    cantidad: Mapped[Decimal] = mapped_column(Numeric(18, 3), nullable=False)
    precio_unitario: Mapped[Decimal] = mapped_column(Numeric(18, 2), nullable=False)

    factura: Mapped["Fact_Factura"] = relationship(back_populates="detalles")


def _a_decimal(valor: float, decimales: int = 2) -> Decimal:
    return Decimal(f"{valor:.{decimales}f}")


def crear_engine_sqlserver(
    servidor: str = DEFAULT_SERVIDOR,
    base_datos: str = DEFAULT_BASE_DATOS,
    driver: str = DEFAULT_DRIVER,
) -> Engine:
    url_env = os.getenv("DATABASE_URL")
    if url_env:
        return create_engine(url_env)

    url = URL.create(
        "mssql+pyodbc",
        host=servidor,
        database=base_datos,
        query={
            "driver": driver,
            "Trusted_Connection": "yes",
            "TrustServerCertificate": "yes",
        },
    )
    return create_engine(url)


def asegurar_base_datos(
    servidor: str = DEFAULT_SERVIDOR,
    base_datos: str = DEFAULT_BASE_DATOS,
    driver: str = DEFAULT_DRIVER,
) -> None:
    if os.getenv("DATABASE_URL"):
        return
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", base_datos):
        raise ValueError(f"Nombre de base de datos inválido: {base_datos!r}")

    engine_master = crear_engine_sqlserver(servidor=servidor, base_datos="master", driver=driver)
    try:
        with engine_master.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(
                text(f"IF DB_ID('{base_datos}') IS NULL CREATE DATABASE [{base_datos}]")
            )
    finally:
        engine_master.dispose()


def inicializar_bd(engine: Engine) -> None:
    Base.metadata.create_all(engine)


def guardar_factura(session: Session, factura: FacturaExtraida) -> bool:
    """Guarda proveedor (RN03), cabecera y detalles en una transacción atómica.

    Retorna True si se insertó, o False si ya existía (RN02 + RN06).
    """
    proveedor: Optional[Dim_Proveedores] = session.scalar(
        select(Dim_Proveedores).where(Dim_Proveedores.cuit == factura.cuit)
    )
    if proveedor is None:
        proveedor = Dim_Proveedores(
            razon_social=factura.razon_social,
            cuit=factura.cuit,
            categoria=factura.categoria_proveedor,
        )
        session.add(proveedor)
        session.flush()

    existe = session.scalar(
        select(Fact_Factura.id).where(
            Fact_Factura.id_proveedor == proveedor.id,
            Fact_Factura.tipo_comprobante == factura.tipo_comprobante,
            Fact_Factura.numero_comprobante == factura.numero_comprobante,
        )
    )
    if existe is not None:
        return False

    nueva_factura = Fact_Factura(
        fecha=factura.fecha,
        numero_comprobante=factura.numero_comprobante,
        tipo_comprobante=factura.tipo_comprobante,
        id_proveedor=proveedor.id,
        subtotal=_a_decimal(factura.subtotal, 2),
        iva=_a_decimal(factura.iva, 2),
        otros_impuestos=_a_decimal(factura.otros_impuestos, 2),
        total=_a_decimal(factura.total, 2),
        detalles=[
            Fact_DetalleFactura(
                descripcion=item.descripcion,
                cantidad=_a_decimal(item.cantidad, 3),
                precio_unitario=_a_decimal(item.precio_unitario, 2),
            )
            for item in factura.items
        ],
    )
    session.add(nueva_factura)
    session.commit()
    return True
