"""Contratos del coordinador y del núcleo PDF, sin PostgreSQL."""

import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from reportlab import rl_config
from reportlab.lib.pagesizes import A4, LEGAL, LETTER
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Spacer

from aplicacion.reportes import comun
from aplicacion.reportes.certificacion import GeneradorCertificacion
from aplicacion.reportes.comun import ReporteDesconocido, generar_documento
from aplicacion.reportes.diploma import GeneradorDiploma
from aplicacion.reportes.ejemplos import datos_de_ejemplo
from aplicacion.reportes.maestro import (
    ConfiguracionPagina,
    DocumentoNoDisponible,
    ErrorGeneracionDocumento,
    EstiloCeldas,
    FirmaDocumento,
    GeneradorDocumentoBase,
    LienzoDocumento,
    MotorDocumento,
    MotorPDF,
    OpcionesPDF,
    SeccionPDF,
    color_pdf,
    crear_pagina,
    estilo_texto,
    imagen,
    renderizar_paginas,
    renderizar_pdf,
    representar_firma,
    tabla_personalizada,
    texto,
)
from aplicacion.reportes.oficio_remisorio import GeneradorOficioRemisorio


def medidas_pdf(pdf):
    caja = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)", pdf)
    return tuple(float(medida) for medida in caja.groups())


@pytest.mark.parametrize(
    ("clase", "opcion", "medidas"),
    [
        (GeneradorDiploma, "DIPLOMA", (792, 612)),
        (GeneradorCertificacion, "CERTIFICACION", LETTER),
        (GeneradorOficioRemisorio, "OFICIO_REMISORIO", LETTER),
    ],
)
def test_clase_y_coordinador_respetan_el_formato(clase, opcion, medidas):
    datos = datos_de_ejemplo()
    assert medidas_pdf(clase().generar(datos)) == medidas
    assert medidas_pdf(generar_documento(opcion.lower(), datos)[0]) == medidas


def test_formatos_personalizados_y_area_util():
    assert ConfiguracionPagina(formato="OFICIO").dimensiones == LEGAL
    assert ConfiguracionPagina(formato="A4").dimensiones == A4
    pagina = ConfiguracionPagina(
        formato=(100, 200),
        orientacion="horizontal",
        unidad="mm",
        margen_superior=10,
        margen_inferior=10,
        margen_izquierdo=10,
        margen_derecho=10,
    )
    assert pagina.area_util == pytest.approx((180 * mm, 80 * mm))
    with pytest.raises(ValueError, match="área útil"):
        ConfiguracionPagina(formato=(10, 10))


def test_texto_y_estilos_independientes():
    cursiva = estilo_texto(fuente="Times-Italic", alineacion="centro", color="#123456")
    normal = estilo_texto(fuente="Helvetica", alineacion="izquierda", color=(0, 0, 1))
    primero = GeneradorDiploma().texto("A <b>\nB", cursiva)
    segundo = GeneradorOficioRemisorio().texto("A <b>\nB", normal)
    assert primero.getPlainText().replace(" ", "") == "A<b>B"
    assert primero.style.fontName != segundo.style.fontName
    assert primero.style.textColor != segundo.style.textColor
    assert color_pdf((1, 0, 0), opacidad=0.4).alpha == 0.4
    with pytest.raises(ValueError, match="Fuente"):
        estilo_texto(fuente="../fuente.ttf")


def test_imagen_proporcional_y_dibujo_posicionado():
    entrada = BytesIO()
    Image.new("RGB", (400, 100)).save(entrada, format="PNG")
    imagen_pdf = imagen(entrada.getvalue(), ancho=100, alto=100)
    assert imagen_pdf.wrap(100, 100) == (100, 25)
    with pytest.raises(ValueError, match="PNG o JPEG"):
        imagen(b"archivo invalido", ancho=100, alto=100)
    salida = BytesIO()
    canvas = Canvas(salida)
    lienzo = LienzoDocumento(canvas)
    lienzo.rectangulo(5, 10, 100, 40, fondo="#ABCDEF")
    lienzo.circulo(60, 60, 5)
    lienzo.linea(5, 5, 45, 5)
    lienzo.colocar(imagen_pdf, x=5, y=10, ancho=100, alto=30)
    with pytest.raises(ValueError, match="no cabe"):
        lienzo.colocar(texto("Con salto\nde línea", estilo_texto()), x=0, y=0, ancho=100, alto=10)
    canvas.save()
    assert salida.getvalue().startswith(b"%PDF-")


def test_renderizado_controla_saltos_y_decoracion():
    paginas = []

    def decorar(_canvas, documento):
        paginas.append(documento.page)

    elementos = [
        texto("Primera", estilo_texto()),
        GeneradorDiploma.salto_pagina(),
        texto("Segunda", estilo_texto()),
    ]
    pdf = renderizar_pdf(elementos, ConfiguracionPagina(), decorar=decorar)
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 2
    assert paginas == [1, 2]


def test_concurrencia_y_errores_aislados():
    opciones = ["DIPLOMA", "CERTIFICACION", "INVALIDO", "OFICIO_REMISORIO"] * 4

    def generar(par):
        indice, opcion = par
        datos = replace(datos_de_ejemplo(), cedula=str(indice))
        try:
            pdf, archivo = generar_documento(opcion, datos)
        except ReporteDesconocido:
            return opcion
        assert medidas_pdf(pdf) == ((792, 612) if opcion == "DIPLOMA" else LETTER)
        return archivo

    with ThreadPoolExecutor(max_workers=4) as ejecutor:
        resultados = list(ejecutor.map(generar, enumerate(opciones)))
    assert resultados == [
        opcion if opcion == "INVALIDO" else f"{opcion.lower()}_{indice}.pdf"
        for indice, opcion in enumerate(opciones)
    ]


def test_colores_y_dimensiones_no_comparten_estado_mutable():
    primer_estilo = GeneradorCertificacion().configurar_estilos()
    segundo_estilo = GeneradorCertificacion().configurar_estilos()
    for clave in ("normal", "titulo", "pequeno", "celda_titulo"):
        original = segundo_estilo[clave].textColor.red
        primer_estilo[clave].textColor.red = 0.25
        assert segundo_estilo[clave].textColor.red == original
    dimensiones = [612, 792]
    pagina = ConfiguracionPagina(formato=dimensiones)
    dimensiones[0] = 100
    assert pagina.dimensiones == LETTER


def test_instancia_compartida_distingue_solicitudes_firmadas_concurrentes():
    generador = GeneradorCertificacion()
    datos = datos_de_ejemplo()
    entrada = BytesIO()
    Image.new("RGB", (40, 10)).save(entrada, format="PNG")
    firma = FirmaDocumento(entrada.getvalue(), "Firmante", "Cargo", datetime(2026, 11, 21), "PRUEBA")

    def generar(indice):
        firmado = indice % 2 == 0
        pdf = generador.generar(replace(datos, firma=firma if firmado else None))
        return (b"/Subtype /Image" in pdf) == firmado

    with ThreadPoolExecutor(max_workers=6) as ejecutor:
        assert all(ejecutor.map(generar, range(24)))
    assert datos.firma is None


def test_certificacion_con_una_fila_extensa_conserva_el_final(monkeypatch):
    monkeypatch.setattr(rl_config, "pageCompression", 0)
    monkeypatch.setattr(rl_config, "useA85", 0)
    datos = datos_de_ejemplo()
    criterio = replace(datos.criterios[0], detalle="Detalle extenso " * 1750 + "MARCADORFINAL")
    pdf, _ = generar_documento("CERTIFICACION", replace(datos, criterios=[criterio]))
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) > 1
    assert b"MARCADORFINAL" in pdf


def test_datos_opcionales_vacios_y_pdf_sin_contenido():
    datos = replace(datos_de_ejemplo(), cursos=[], criterios=[], reentrenamientos=[], motivos=[], unidad=None)
    for opcion in ("CERTIFICACION", "OFICIO_REMISORIO"):
        assert generar_documento(opcion, datos)[0].startswith(b"%PDF-")
    with pytest.raises(DocumentoNoDisponible):
        generar_documento("DIPLOMA", datos)
    with pytest.raises(ErrorGeneracionDocumento, match="no contiene elementos"):
        renderizar_pdf([], ConfiguracionPagina())


def test_imagen_ausente_o_truncada_se_rechaza_antes_de_renderizar():
    with pytest.raises(ValueError, match="bytes no vacíos"):
        imagen(b"", ancho=100, alto=100)
    with pytest.raises(ValueError, match="bytes no vacíos"):
        imagen("C:/privado/ausente.png", ancho=100, alto=100)
    entrada = BytesIO()
    Image.new("RGB", (400, 100)).save(entrada, format="JPEG")
    with pytest.raises(ValueError, match="PNG o JPEG inválida") as error:
        imagen(entrada.getvalue()[:-20], ancho=100, alto=100)
    assert error.value.__suppress_context__


def test_error_de_composicion_no_expone_detalles_del_motor():
    with pytest.raises(ErrorGeneracionDocumento, match=r"^No fue posible componer el documento PDF\.$"):
        renderizar_pdf([Spacer(1, 100_000)], ConfiguracionPagina())


def test_un_tipo_nuevo_solo_requiere_su_generador_y_el_registro(monkeypatch):
    class GeneradorConstancia(GeneradorDocumentoBase):
        titulo = "Constancia"
        pagina = ConfiguracionPagina(formato="A4")

        def construir_contenido(self, datos, estilos_documento):
            assert estilos_documento == {}
            return [self.texto(datos.grado_y_nombre, estilo_texto(fuente="Times-Roman"))]

    registro = {
        **comun.REPORTES,
        "CONSTANCIA": comun.Reporte("Constancia", "constancia", GeneradorConstancia().generar),
    }
    monkeypatch.setattr(comun, "REPORTES", registro)
    pdf, nombre = generar_documento("CONSTANCIA", datos_de_ejemplo())
    assert medidas_pdf(pdf) == pytest.approx(A4, abs=0.001)
    assert b"EJ\xc9RCITO" not in pdf
    assert nombre.startswith("constancia_")


def test_importar_el_nucleo_no_carga_el_coordinador_ni_generadores():
    subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-c",
            "import sys; import aplicacion.reportes.maestro; "
            "assert all(f'aplicacion.reportes.{m}' not in sys.modules for m in "
            "('comun', 'diploma', 'certificacion', 'oficio_remisorio', 'diseno_esart', 'paletas'))",
        ],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
    )


def test_modelos_y_contrato_del_motor_no_cargan_reportlab():
    subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-c",
            "import sys; from aplicacion.reportes.nucleo import colores, contratos, "
            "geometria, imagenes, pagina, texto; from aplicacion.reportes.motores import base; "
            "assert 'reportlab' not in sys.modules",
        ],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
    )


def test_motor_pdf_y_fachada_son_equivalentes(monkeypatch):
    monkeypatch.setattr(rl_config, "invariant", 1)
    motor: MotorDocumento = MotorPDF()
    pagina = ConfiguracionPagina(formato="A4")
    opciones = OpcionesPDF(pagina=pagina, titulo="Constancia")
    pdf_motor = motor.renderizar([texto("Contenido", estilo_texto())], opciones)
    pdf_fachada = renderizar_pdf([texto("Contenido", estilo_texto())], pagina, titulo="Constancia")
    assert pdf_motor == pdf_fachada
    assert medidas_pdf(pdf_motor) == pytest.approx(A4, abs=0.001)


def test_paginas_libres_y_flujo_con_zonas_reservadas(monkeypatch):
    monkeypatch.setattr(rl_config, "pageCompression", 0)
    monkeypatch.setattr(rl_config, "useA85", 0)
    portada = crear_pagina(ancho=220, alto=170, color_fondo="#FFFFFF")
    interior = crear_pagina(formato="CARTA", margen_superior=40, margen_inferior=30)

    def dibujar(lienzo, pagina):
        assert pagina == 1
        lienzo.agregar_rectangulo(x=5, y=5, ancho=210, alto=160, radio=4, color_borde="#123456")
        lienzo.agregar_texto("PORTADA", x=10, y=20, ancho=200, alto=30, alineacion="centro")
        primera, segunda = lienzo.distribuir(columnas=2, separacion=10)
        assert primera.region.ancho == 105
        assert segunda.region.x == 115

    def encabezado(lienzo, pagina):
        lienzo.agregar_texto(f"CABECERA {pagina}", x=10, y=5, ancho=140, alto=25)

    def pie(lienzo, pagina):
        lienzo.agregar_texto(f"PIE {pagina}", x=10, y=1, ancho=140, alto=25)

    pdf = renderizar_paginas(
        [
            SeccionPDF(portada, libre=dibujar),
            SeccionPDF(
                interior,
                encabezado=encabezado,
                pie=pie,
                contenido=[
                    texto("CUERPO", estilo_texto()),
                    GeneradorDiploma.salto_pagina(),
                    texto("FIN", estilo_texto()),
                ],
            ),
        ]
    )
    assert b"/MediaBox [ 0 0 220 170 ]" in pdf
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 3
    for marca in (b"PORTADA", b"CABECERA 2", b"PIE 2", b"CABECERA 3", b"PIE 3", b"CUERPO", b"FIN"):
        assert marca in pdf
    assert b"ESART" not in pdf


def test_posiciones_fuera_de_region_y_archivos_no_autorizados(tmp_path):
    pagina = crear_pagina(formato="CARTA", margen_superior=20)
    origen = tmp_path / "autorizadas"
    origen.mkdir()
    (tmp_path / "externa.png").write_bytes(b"privado")

    def fuera(lienzo, _):
        lienzo.agregar_texto("fuera", x=0, y=19, ancho=150, alto=10)

    def externa(lienzo, _):
        lienzo.agregar_imagen(archivo="../externa.png", raiz=origen, x=0, y=0, ancho=10, alto=10)

    with pytest.raises(ValueError, match="fuera de su región"):
        renderizar_paginas([SeccionPDF(pagina, encabezado=fuera)])
    with pytest.raises(ValueError, match="fuera del directorio"):
        renderizar_paginas([SeccionPDF(pagina, libre=externa)])


def test_composicion_libre_incluye_imagen_figuras_y_tabla(tmp_path, monkeypatch):
    monkeypatch.setattr(rl_config, "pageCompression", 0)
    monkeypatch.setattr(rl_config, "useA85", 0)
    Image.new("RGB", (40, 10), "red").save(tmp_path / "logo.png")
    pagina = crear_pagina(ancho=200, alto=160)

    def dibujar(lienzo, _):
        lienzo.agregar_imagen(
            archivo="logo.png",
            raiz=tmp_path,
            x=10,
            y=5,
            ancho=40,
            alto=30,
            opacidad=0.5,
        )
        lienzo.agregar_tabla(
            [["CELDA", "VALOR"]],
            x=10,
            y=50,
            anchos=[60, 60],
            alto=30,
            alturas=[20],
            reglas=[("GRID", (0, 0), (-1, -1), 0.5, "#003355")],
        )
        lienzo.agregar_circulo(x=145, y=40, radio=10, color_fondo="#E8F0F8")
        lienzo.agregar_linea(x1=10, y1=85, x2=190, y2=85, grosor=2)
        lienzo.agregar_texto(
            "TEXTO",
            x=10,
            y=95,
            ancho=90,
            alto=45,
            fuente="Times-Roman",
            rotacion=5,
            alineacion_vertical="medio",
            color=(0, 0, 0.5),
        )

    pdf = renderizar_paginas([SeccionPDF(pagina, libre=dibujar)])
    assert b"/Subtype /Image" in pdf
    assert b"CELDA" in pdf and b"TEXTO" in pdf
    assert b"/ca .5" in pdf


def test_generador_con_estilos_decoracion_tablas_y_firma_propios(monkeypatch):
    monkeypatch.setattr(rl_config, "pageCompression", 0)
    monkeypatch.setattr(rl_config, "useA85", 0)
    archivo = BytesIO()
    Image.new("RGB", (40, 10), "red").save(archivo, format="PNG")
    logo = archivo.getvalue()

    class GeneradorPersonalizado(GeneradorDocumentoBase):
        titulo = "Personalizado"
        pagina = crear_pagina(ancho=220, alto=200, margen_superior=55)

        def configurar_estilos(self):
            return {"firma": self.crear_estilo(fuente="Times-Italic", tamano=11, color="#1729AC")}

        def decorar_paginas(self, datos):
            def dibujar(lienzo, numero):
                for x in (10, 165):
                    lienzo.agregar_imagen(datos=logo, x=x, y=5, ancho=40, alto=20)
                lienzo.agregar_texto(
                    f"ENCABEZADO {numero}", x=52, y=12, ancho=110, alto=20, color=self.crear_color("#034456")
                )
                lienzo.agregar_linea(x1=10, y1=28, x2=205, y2=28, color="#94718E")

            return self.crear_decoracion(dibujar)

        def construir_contenido(self, datos, estilos_documento):
            estilo = estilos_documento["firma"]
            return [
                tabla_personalizada(
                    [["PRIMERA"]],
                    anchos=[100],
                    alturas=[23],
                    estilos_celdas=(
                        (
                            (0, 0),
                            (0, 0),
                            EstiloCeldas(
                                fuente="Times-Bold",
                                tamano=13,
                                fondo="#FF0000",
                                color="#FFFFFF",
                                borde="#476050",
                                grosor_borde=0.5,
                                alineacion="centro",
                                relleno=3,
                            ),
                        ),
                    ),
                ),
                tabla_personalizada(
                    [["SEGUNDA"]],
                    anchos=[110],
                    estilos_celdas=(((0, 0), (0, 0), EstiloCeldas(fondo="#00FF00", alineacion="derecha")),),
                ),
                representar_firma(
                    nombre="CR Ana Pérez",
                    cargo="Cargo personalizado",
                    estilo_nombre=estilo,
                    estilo_cargo=estilo,
                    linea="----",
                    espacio=8,
                ),
            ]

    pdf = GeneradorPersonalizado().generar(datos_de_ejemplo())
    for marca in (
        b"ENCABEZADO 1",
        b"PRIMERA",
        b"SEGUNDA",
        b"Cargo personalizado",
        b"Times-Bold",
        b"Times-Italic",
    ):
        assert marca in pdf
    assert b"ESART" not in pdf
    assert b"1 0 0 rg" in pdf and b"0 1 0 rg" in pdf
