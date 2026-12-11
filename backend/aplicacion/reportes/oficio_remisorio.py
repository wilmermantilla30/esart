"""
Oficio remisorio (opción OFICIO_REMISORIO).

Carta formal de la Escuela de Artillería al Comandante de la unidad del artillero que remite el
resultado de la verificación de habilitación. Contenido:
- Número de oficio, ciudad y fecha.
- Destinatario: "Señor Comandante <unidad>" (o "Señor Comandante de la unidad" si no tiene unidad).
- Asunto: "Remisión de resultado de verificación de habilitación — <grado nombre>".
- Cuerpo: identificación del artillero, resultado APTO / NO APTO y, si es NO APTO, sus motivos.
- Relación de anexos (certificación de habilitación y, si aplica, diploma).
- Firma del Director.

Siempre se puede generar (no exige curso aprobado ni resultado APTO).
"""

from aplicacion.reportes.maestro import (
    CIUDAD,
    ESCUELA,
    ESCUELA_TEXTO,
    FIRMANTE_CARGO,
    FIRMANTE_NOMBRE,
    INSTITUCION,
    LEMA,
    SISTEMA,
    DatosDocumento,
    GeneradorDocumentoBase,
    cm,
    crear_franja,
    crear_pagina,
    escapar,
    fecha_corta,
    fecha_larga,
    representar_rubrica,
)

TITULO = "Oficio remisorio"


class GeneradorOficioRemisorio(GeneradorDocumentoBase):
    """Construye el contenido de oficio remisorio."""

    titulo = TITULO
    pagina = crear_pagina(
        formato="CARTA",
        orientacion="vertical",
        unidad="cm",
        margen_superior=3.0,
        margen_inferior=2.0,
        margen_izquierdo=2.2,
        margen_derecho=2.2,
    )
    autor = ESCUELA
    creador = SISTEMA

    def configurar_estilos(self):
        def base(**opciones):
            parametros = {"fuente": "Helvetica", "tamano": 10.5, "interlineado": 15, "color": "#000000"}
            return self.crear_estilo(**(parametros | opciones))

        return {
            "centro": base(alineacion="centro"),
            "pequeno_centro": base(tamano=7.5, interlineado=10, color="#4B6577", alineacion="centro"),
            "normal": base(),
            "izquierda": base(),
            "justificado": base(alineacion="justificado"),
        }

    def decorar_paginas(self, datos):
        return crear_franja(
            alto_franja=2.1 * cm,
            color_franja="#0B5D7A",
            margen=2 * cm,
            cabecera=(
                (INSTITUCION, 1.05 * cm, "Helvetica-Bold", 12, "#FFFFFF"),
                (f"{ESCUELA} · {LEMA}", 1.55 * cm, "Helvetica", 9.5, "#FFFFFF"),
            ),
            derecha=(self.titulo.upper(), 1.3 * cm),
            pie_izquierdo=(
                f"{SISTEMA} · Documento No. {datos.numero} · Generado por {datos.expedido_por} "
                f"el {fecha_corta(datos.fecha_expedicion)}"
            ),
            pie_derecho=lambda pagina: f"Página {pagina}",
            base_pie=1.2 * cm,
            estilo_pie=("Helvetica", 7.5, "#4B6577"),
        )

    def firma_visual(self, firma, estilos_documento):
        return representar_rubrica(
            firma,
            nombre=FIRMANTE_NOMBRE,
            cargo=FIRMANTE_CARGO,
            estilo_nombre=estilos_documento["centro"],
            estilo_cargo=estilos_documento["centro"],
            dimensiones_rubrica=(6 * cm, 2.2 * cm),
            linea="_______________________________________",
            formatear_detalle=lambda rubrica: (
                f"Firmado electrónicamente el {rubrica.firmado_en:%d/%m/%Y %H:%M} · "
                f"Código {rubrica.codigo_verificacion}"
            ),
            estilo_detalle=estilos_documento["pequeno_centro"],
            espacio_sin_firma=1.3 * cm,
            espacio_con_firma=0.2 * cm,
            nombre_negrita=True,
        )

    def construir_contenido(self, datos: DatosDocumento, e):
        unidad = escapar(datos.unidad) if datos.unidad else "de la unidad"
        resultado = "APTO" if datos.resultado == "APTO" else "NO APTO"
        anexos = ["Certificación de habilitación del artillero."]
        if any(curso.aprobado for curso in datos.cursos):
            anexos.append("Diploma del último curso aprobado.")

        contenido = [
            self.parrafo(f"<b>Oficio No. {escapar(datos.numero)}</b>", e["izquierda"]),
            self.parrafo(f"{CIUDAD}, {fecha_larga(datos.fecha_expedicion)}", e["izquierda"]),
            self.espacio(1, 0.7 * cm),
            self.parrafo("Señor", e["izquierda"]),
            self.parrafo(f"<b>Comandante {unidad}</b>", e["izquierda"]),
            self.parrafo("Ejército Nacional de Colombia", e["izquierda"]),
            self.espacio(1, 0.6 * cm),
            self.parrafo(
                f"<b>Asunto:</b> Remisión de resultado de verificación de habilitación — "
                f"{escapar(datos.grado_y_nombre)}.",
                e["izquierda"],
            ),
            self.espacio(1, 0.5 * cm),
            self.parrafo(
                "Respetuosamente me permito remitir a ese Comando el resultado de la verificación "
                "de habilitación del siguiente personal artillero:",
                e["justificado"],
            ),  # fmt: skip
            self.espacio(1, 0.3 * cm),
            self.parrafo(
                f"<b>{escapar(datos.grado_y_nombre)}</b>, cédula No. {escapar(datos.cedula)}, categoría "
                f"{escapar(datos.categoria)}, en servicio {'activo' if datos.activo else 'inactivo'}.",
                e["justificado"],
            ),
            self.espacio(1, 0.3 * cm),
            self.parrafo(
                f"Una vez verificados los requisitos vigentes en la {ESCUELA_TEXTO}, el resultado es: "
                f"<b>{resultado}</b>.",
                e["justificado"],
            ),
        ]
        if datos.resultado != "APTO" and datos.motivos:
            contenido += [
                self.espacio(1, 0.2 * cm),
                self.parrafo("Motivos:", e["izquierda"]),
                self.lista(datos.motivos, e["normal"]),
            ]
        contenido += [
            self.espacio(1, 0.4 * cm),
            self.parrafo("Lo anterior para su conocimiento y fines pertinentes.", e["justificado"]),
            self.espacio(1, 0.4 * cm),
            self.parrafo("<b>Anexos:</b>", e["izquierda"]),
            self.lista(anexos, e["normal"], numerada=True),
            self.espacio(1, 0.4 * cm),
            self.parrafo("Atentamente,", e["izquierda"]),
            self.firma_visual(datos.firma, e),
        ]
        return contenido


def generar(datos: DatosDocumento) -> bytes:
    """Adaptador para las llamadas existentes."""
    return GeneradorOficioRemisorio().generar(datos)
