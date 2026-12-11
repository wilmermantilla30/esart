"""Composición PDF base sin estilos, decoración ni página preseleccionados."""

from abc import ABC, abstractmethod

from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Flowable, PageBreak, Paragraph, Spacer

from aplicacion.reportes.motores.pdf.decoracion import crear_decoracion
from aplicacion.reportes.motores.pdf.motor_pdf import renderizar_pdf
from aplicacion.reportes.motores.pdf.recursos import imagen, tabla_personalizada
from aplicacion.reportes.motores.pdf.texto import estilo_texto, lista, texto
from aplicacion.reportes.nucleo.colores import normalizar_color
from aplicacion.reportes.nucleo.contratos import DatosDocumento
from aplicacion.reportes.nucleo.pagina import ConfiguracionPagina


class GeneradorDocumentoBase(ABC):
    """Orquesta cada generación con estilos, contenido y lienzo locales a la llamada."""

    titulo: str
    pagina: ConfiguracionPagina
    autor = ""
    creador = ""
    marco = False
    texto = staticmethod(texto)
    imagen = staticmethod(imagen)
    lista = staticmethod(lista)
    tabla_personalizada = staticmethod(tabla_personalizada)
    crear_estilo = staticmethod(estilo_texto)
    crear_color = staticmethod(normalizar_color)
    crear_decoracion = staticmethod(crear_decoracion)
    salto_pagina = PageBreak
    espacio = Spacer

    @staticmethod
    def parrafo(marcado: str, estilo: ParagraphStyle) -> Paragraph:
        """Párrafo para marcado interno. Escapar los datos interpolados con escapar()."""
        return Paragraph(marcado, estilo)

    def configurar_estilos(self) -> dict[str, ParagraphStyle]:
        """Devuelve estilos nuevos para que cada generador pueda personalizarlos."""
        return {}

    def decorar_paginas(self, datos: DatosDocumento):
        """Devuelve un decorador si el documento lo necesita."""
        return None

    @abstractmethod
    def construir_contenido(self, datos: DatosDocumento, estilos_documento) -> list[Flowable]:
        """Devuelve los elementos de contenido en el orden de lectura."""

    def generar(self, datos: DatosDocumento) -> bytes:
        contenido = self.construir_contenido(datos, self.configurar_estilos())
        return renderizar_pdf(
            contenido,
            self.pagina,
            titulo=f"{self.titulo} — {datos.grado_y_nombre}",
            autor=self.autor,
            asunto=self.titulo,
            creador=self.creador,
            decorar=self.decorar_paginas(datos),
        )
