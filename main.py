from pathlib import Path
from sqlalchemy.orm import Session
import database
import funciones_texto


def main() -> None:
    database.asegurar_base_datos()
    engine = database.crear_engine_sqlserver()
    database.inicializar_bd(engine)

    for ruta_factura in sorted(Path("./Facturas").glob("*.pdf")):
        print(f"Procesando factura: {ruta_factura}")
        try:
            texto_factura_no_estructurado = funciones_texto.extraer_texto(ruta_factura)
            factura_ext = funciones_texto.estructurar_texto(texto_factura_no_estructurado)
            with Session(engine) as session:
                guardada = database.guardar_factura(session, factura_ext)
            if guardada:
                print(
                    f"Factura guardada: {factura_ext.tipo_comprobante} "
                    f"{factura_ext.numero_comprobante} | {factura_ext.razon_social} | "
                    f"Total: {factura_ext.total:.2f}"
                )
            else:
                print(
                    f"Factura omitida por duplicado (RN02): {factura_ext.tipo_comprobante} "
                    f"{factura_ext.numero_comprobante} | {factura_ext.razon_social}"
                )
        except Exception as exc:
            print(f"Error al procesar {ruta_factura}: {exc}")


if __name__ == "__main__":
    main()
