"""
Certificación de habilitación (opción CERTIFICACION).

"El Director de la Escuela de Artillería CERTIFICA que <grado nombre> ... se encuentra APTO /
NO APTO" con el soporte de la verificación:
- Datos del artillero (cédula, categoría, unidad, estado del servicio).
- Resultado destacado (verde APTO / rojo NO APTO) y, si es NO APTO, sus motivos.
- Tabla de criterios evaluados (obligatorios y alternativos) con Cumple / No cumple.
- Tabla de cursos registrados y tabla de reentrenamientos con su estado.
- S2-17: historial académico de los cursos con notas en la plataforma (materias, nota, si fue
  habilitada, instructor, nota final y puesto); el curso en curso aparece como parcial.
- Leyenda de validez: el resultado corresponde a la fecha de expedición.

Siempre se puede generar.
"""

from reportlab.platypus import Paragraph, Spacer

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
    EstiloCeldas,
    GeneradorDocumentoBase,
    cm,
    crear_franja,
    crear_pagina,
    escapar,
    fecha_corta,
    fecha_larga,
    representar_rubrica,
    tabla_con_texto,
)

TITULO = "Certificación de habilitación"


class GeneradorCertificacion(GeneradorDocumentoBase):
    """Construye el contenido de certificacion."""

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
            "justificado": base(alineacion="justificado"),
            "pequeno": base(tamano=8.5, interlineado=11, color="#4B6577"),
            "titulo": base(
                fuente="Helvetica-Bold",
                tamano=16,
                interlineado=20,
                alineacion="centro",
                color="#7A1C0B",
                espacio_despues=6,
            ),
            "subtitulo": base(
                fuente="Helvetica-Bold",
                tamano=11,
                interlineado=14,
                color="#0B5D7A",
                espacio_antes=8,
                espacio_despues=4,
            ),
            "celda": base(tamano=9, interlineado=11.5),
            "celda_titulo": base(fuente="Helvetica-Bold", tamano=9, interlineado=11.5, color="#FFFFFF"),
        }

    def decorar_paginas(self, datos):
        return crear_franja(
            alto_franja=2.1 * cm,
            color_franja="#340606",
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

    def tabla_detalle(self, filas, anchos, estilos_documento):
        return tabla_con_texto(
            filas,
            anchos=anchos,
            dividir_filas=True,
            estilo_cuerpo=estilos_documento["celda"],
            estilo_encabezado=estilos_documento["celda_titulo"],
            estilos_celdas=(
                ((0, 0), (-1, 0), EstiloCeldas(fondo="#0B5D7A")),
                ((0, 1), (-1, -1), EstiloCeldas(fondos_alternos=("#FFFFFF", "#E6F4FA"))),
                (
                    (0, 0),
                    (-1, -1),
                    EstiloCeldas(
                        borde="#CBDDE5",
                        grosor_borde=0.4,
                        alineacion_vertical="medio",
                        relleno_superior=4,
                        relleno_inferior=4,
                    ),
                ),
            ),
        )

    def construir_contenido(self, datos: DatosDocumento, e):
        apto = datos.resultado == "APTO"
        color = "#15803D" if apto else "#B91C1C"
        texto_resultado = "APTO" if apto else "NO APTO"

        ficha = self.tabla_personalizada(
            [
                ["Cédula", datos.cedula],
                ["Grado y nombre", datos.grado_y_nombre],
                ["Categoría", datos.categoria],
                ["Unidad", datos.unidad or "Sin unidad asignada"],
                ["Servicio", "Activo" if datos.activo else "Inactivo"],
            ],
            anchos=[4 * cm, 12.6 * cm],
            estilos_celdas=(
                ((0, 0), (0, -1), EstiloCeldas(fuente="Helvetica-Bold", fondo="#E6F4FA")),
                ((0, 0), (-1, -1), EstiloCeldas(tamano=9.5, relleno_inferior=4)),
            ),
        )
        sello = self.tabla_personalizada(
            [[texto_resultado]],
            anchos=[16.6 * cm],
            alturas=[1.1 * cm],
            estilos_celdas=(
                (
                    (0, 0),
                    (-1, -1),
                    EstiloCeldas(
                        fuente="Helvetica-Bold",
                        tamano=18,
                        color="#FFFFFF",
                        fondo=color,
                        alineacion="centro",
                        alineacion_vertical="medio",
                    ),
                ),
            ),
        )

        contenido = [
            self.parrafo("CERTIFICACIÓN DE HABILITACIÓN", e["titulo"]),
            self.parrafo(f"No. {escapar(datos.numero)}", e["centro"]),
            self.espacio(1, 0.3 * cm),
            self.parrafo(
                f"El Director de la {ESCUELA_TEXTO} <b>CERTIFICA</b> que, según los registros del sistema "
                f"ESART verificados el {fecha_larga(datos.fecha_expedicion)}, "
                "el siguiente personal artillero se encuentra:",
                e["justificado"],
            ),
            self.espacio(1, 0.3 * cm),
            sello,
            self.espacio(1, 0.4 * cm),
            ficha,
        ]
        if not apto and datos.motivos:
            contenido += [
                self.parrafo("Motivos del resultado", e["subtitulo"]),
                self.lista(datos.motivos, e["normal"]),
            ]
        if datos.criterios:
            contenido += [
                self.parrafo("Criterios evaluados", e["subtitulo"]),
                self.tabla_detalle(
                    [["Criterio", "Tipo", "Resultado", "Detalle"]]
                    + [
                        [
                            c.descripcion,
                            c.tipo.capitalize(),
                            "Cumple" if c.cumple else "No cumple",
                            c.detalle or "—",
                        ]
                        for c in datos.criterios
                    ],
                    [6 * cm, 2.4 * cm, 2.2 * cm, 6 * cm],
                    e,
                ),
            ]
        contenido.append(self.parrafo("Cursos registrados", e["subtitulo"]))
        if datos.cursos:
            contenido.append(
                self.tabla_detalle(
                    [["Curso", "Institución", "Inicio", "Fin", "Estado"]]
                    + [
                        [
                            f"{c.nombre} ({c.codigo})" if c.codigo else c.nombre,
                            c.institucion or "—",
                            fecha_corta(c.fecha_inicio),
                            fecha_corta(c.fecha_fin),
                            "Aprobado" if c.aprobado else "En curso / no aprobado",
                        ]
                        for c in datos.cursos
                    ],
                    [5.6 * cm, 3.6 * cm, 2.2 * cm, 2.2 * cm, 3 * cm],
                    e,
                )
            )
        else:
            contenido.append(self.parrafo("No registra cursos.", e["normal"]))
        if datos.historial:
            contenido += historial_academico(
                datos, e, lambda filas, anchos: self.tabla_detalle(filas, anchos, e)
            )
        contenido.append(self.parrafo("Reentrenamientos", e["subtitulo"]))
        if datos.reentrenamientos:
            contenido.append(
                self.tabla_detalle(
                    [["Certificado", "Tipo / calibre", "Expedición", "Vencimiento", "Estado"]]
                    + [
                        [
                            r.numero_certificado,
                            " · ".join(filter(None, [r.tipo, r.calibre])) or "—",
                            fecha_corta(r.fecha_expedicion),
                            fecha_corta(r.fecha_vencimiento),
                            r.estado.replace("_", " ").capitalize(),
                        ]
                        for r in datos.reentrenamientos
                    ],
                    [3.6 * cm, 4.2 * cm, 2.6 * cm, 2.6 * cm, 3.6 * cm],
                    e,
                )
            )
        else:
            contenido.append(self.parrafo("No registra reentrenamientos.", e["normal"]))
        contenido += [
            self.espacio(1, 0.3 * cm),
            self.parrafo(
                f"La presente se expide en {CIUDAD}, el {fecha_larga(datos.fecha_expedicion)}, "
                "a solicitud del interesado. El resultado corresponde a la fecha de expedición "
                "y puede cambiar si se actualizan los cursos o reentrenamientos del artillero.",
                e["pequeno"],
            ),
            self.firma_visual(datos.firma, e),
        ]
        return contenido


def generar(datos: DatosDocumento) -> bytes:
    """Adaptador para las llamadas existentes."""
    return GeneradorCertificacion().generar(datos)


ESTADOS_MATERIA = {
    "HABILITADA": "Habilitada",
    "APROBADA_POR_CONSEJO": "Aprobada por el Consejo",
    "HABILITACION_PERDIDA": "Habilitación perdida",
}


def _nota(valor: float | None) -> str:
    return f"{valor:.2f}".replace(".", ",") if valor is not None else "—"


def historial_academico(datos: DatosDocumento, e: dict, construir_tabla=None) -> list:
    """S2-17: un bloque por curso con sus materias, la nota final y el puesto.

    `construir_tabla(filas, anchos)` permite al generador usar su propio estilo de tabla; sin él se usa
    la tabla institucional de diseno_esart."""
    if construir_tabla is None:
        from aplicacion.reportes.diseno_esart import tabla

        def construir_tabla(filas, anchos):
            return tabla(filas, anchos, e)

    contenido = [Paragraph("Historial académico", e["subtitulo"])]
    for curso in datos.historial:
        if curso.cerrado:
            puesto = (
                f"puesto {curso.puesto} de {curso.aprobados_del_curso}"
                if curso.puesto is not None
                else "sin puesto"
            )
            resumen = (
                f"Nota final <b>{_nota(curso.nota_final)}</b> · "
                f"{'Aprobado' if curso.resultado == 'APROBADO' else 'Reprobado'} · {puesto}"
            )
        else:
            resumen = "<b>En curso:</b> notas parciales aprobadas hasta la fecha de expedición"
        contenido += [
            Paragraph(
                f"<b>{escapar(curso.nombre)} ({escapar(curso.codigo)})</b> · "
                f"{fecha_corta(curso.fecha_inicio)} – {fecha_corta(curso.fecha_fin)} · {resumen}",
                e["normal"],
            ),
            Spacer(1, 0.15 * cm),
            construir_tabla(
                [["Materia", "Nota", "Observación", "Instructor"]]
                + [
                    [
                        m.materia,
                        _nota(m.nota),
                        ESTADOS_MATERIA.get(m.estado or "", "—"),
                        m.instructor or "—",
                    ]
                    for m in curso.materias
                ],
                [7 * cm, 1.6 * cm, 3.6 * cm, 4.4 * cm],
            ),
            Spacer(1, 0.3 * cm),
        ]
    return contenido
