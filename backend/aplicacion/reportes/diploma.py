"""
Diploma del artillero (opción DIPLOMA).

Contenido:
- Hoja carta horizontal con marco dorado y membrete institucional.
- "La Escuela de Artillería otorga el presente DIPLOMA a <grado nombre>, identificado con
  cédula <cédula>, por haber aprobado el curso <curso>", con fechas e institución del curso.
- Firma del Director, ciudad y fecha de expedición.

Regla: se usa el curso aprobado más reciente (por fecha de finalización). Si el artillero no tiene
ningún curso aprobado se lanza DocumentoNoDisponible (el endpoint responde 409): no se emite un
diploma sin curso que lo respalde.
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
    CursoDocumento,
    DatosDocumento,
    DocumentoNoDisponible,
    GeneradorDocumentoBase,
    cm,
    crear_franja,
    crear_pagina,
    escapar,
    fecha_corta,
    fecha_larga,
    representar_rubrica,
)

TITULO = "Diploma"


def curso_del_diploma(datos: DatosDocumento) -> CursoDocumento:
    """Curso aprobado más reciente; DocumentoNoDisponible si no hay ninguno."""
    aprobados = [curso for curso in datos.cursos if curso.aprobado]
    if not aprobados:
        raise DocumentoNoDisponible("El artillero no tiene cursos aprobados: no se puede expedir un diploma.")
    return max(aprobados, key=lambda curso: curso.fecha_fin or curso.fecha_inicio or datos.fecha_expedicion)


class GeneradorDiploma(GeneradorDocumentoBase):
    """Construye el contenido de diploma."""

    titulo = TITULO
    pagina = crear_pagina(
        formato="CARTA",
        orientacion="horizontal",
        unidad="cm",
        margen_superior=2.8,
        margen_inferior=2.0,
        margen_izquierdo=2.2,
        margen_derecho=2.2,
    )
    autor = ESCUELA
    creador = SISTEMA
    marco = True

    def configurar_estilos(self):
        def base(**opciones):
            parametros = {"fuente": "Helvetica", "tamano": 10.5, "interlineado": 15, "color": "#000000"}
            return self.crear_estilo(**(parametros | opciones))

        return {
            "centro": base(alineacion="centro"),
            "pequeno_centro": base(tamano=7.5, interlineado=10, color="#4B6577", alineacion="centro"),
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
            marcos=((0.8 * cm, 3, "#B08D2E"), (1.05 * cm, 0.8, "#B08D2E")) if self.marco else (),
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
        curso = curso_del_diploma(datos)
        grande = self.crear_estilo(
            fuente="Helvetica-Bold",
            tamano=34,
            interlineado=40,
            color="#B08D2E",
            alineacion="centro",
            espacio_despues=4,
        )
        nombre = self.crear_estilo(
            fuente="Helvetica-Bold",
            tamano=22,
            interlineado=28,
            color="#0B5D7A",
            alineacion="centro",
        )
        texto = self.crear_estilo(tamano=12.5, interlineado=19, alineacion="centro")

        periodo = ""
        if curso.fecha_inicio and curso.fecha_fin:
            periodo = (
                f", realizado entre el {fecha_larga(curso.fecha_inicio)} y el {fecha_larga(curso.fecha_fin)}"
            )
        institucion = f" en {escapar(curso.institucion)}" if curso.institucion else ""
        codigo = f" ({escapar(curso.codigo)})" if curso.codigo else ""

        contenido = [
            self.espacio(1, 0.4 * cm),
            self.parrafo(f"La {ESCUELA_TEXTO} otorga el presente", texto),
            self.parrafo("DIPLOMA", grande),
            self.parrafo("a", texto),
            self.espacio(1, 0.2 * cm),
            self.parrafo(escapar(datos.grado_y_nombre), nombre),
            self.parrafo(f"identificado(a) con cédula de ciudadanía No. {escapar(datos.cedula)}", texto),
            self.espacio(1, 0.4 * cm),
            self.parrafo(
                f"por haber cursado y aprobado satisfactoriamente el curso <b>{escapar(curso.nombre)}</b>"
                f"{codigo}{institucion}{periodo}.",
                texto,
            ),
            self.espacio(1, 0.3 * cm),
            self.parrafo(f"Dado en {CIUDAD}, el {fecha_larga(datos.fecha_expedicion)}.", texto),
            self.firma_visual(datos.firma, e),
        ]
        return contenido


def generar(datos: DatosDocumento) -> bytes:
    """Adaptador para las llamadas existentes."""
    return GeneradorDiploma().generar(datos)
