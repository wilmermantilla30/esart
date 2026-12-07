"""Datos documentales, serialización y errores compartidos."""

from dataclasses import asdict, dataclass, field
from datetime import date, datetime


@dataclass(frozen=True)
class CursoDocumento:
    nombre: str
    codigo: str | None
    institucion: str | None
    fecha_inicio: date | None
    fecha_fin: date | None
    aprobado: bool


@dataclass(frozen=True)
class ReentrenamientoDocumento:
    numero_certificado: str
    tipo: str | None
    calibre: str | None
    fecha_expedicion: date
    fecha_vencimiento: date
    estado: str


@dataclass(frozen=True)
class CriterioDocumento:
    descripcion: str
    tipo: str  # OBLIGATORIO | ALTERNATIVO
    cumple: bool
    detalle: str | None


@dataclass(frozen=True)
class MateriaDocumento:
    """S2-17: materia del historial académico con la nota que cuenta."""

    materia: str
    nota: float | None
    estado: str | None  # HABILITADA | APROBADA_POR_CONSEJO | HABILITACION_PERDIDA | None
    instructor: str | None


@dataclass(frozen=True)
class HistorialCursoDocumento:
    """S2-17: curso con notas en la plataforma (cerrado o, si no, parcial)."""

    nombre: str
    codigo: str
    fecha_inicio: date | None
    fecha_fin: date | None
    cerrado: bool
    nota_final: float | None
    resultado: str | None
    puesto: int | None
    aprobados_del_curso: int | None
    materias: list[MateriaDocumento] = field(default_factory=list)


@dataclass(frozen=True)
class FirmaDocumento:
    """Rúbrica electrónica que se estampa en la línea de firma (firma desde el celular)."""

    rubrica_png: bytes  # PNG ya validado y sin metadatos (servicios/firma_movil.py)
    firmante: str  # grado y nombre del firmante autorizado
    cargo: str
    firmado_en: datetime
    codigo_verificacion: str  # referencia corta de la firma (aparece bajo la rúbrica)


@dataclass(frozen=True)
class DatosDocumento:
    """Todo lo que un documento necesita del artillero; lo arma el servicio a partir de la verificación."""

    cedula: str  # completa o enmascarada, según el permiso VER_DOCUMENTO_COMPLETO de quien la pide
    grado: str
    nombres: str
    apellidos: str
    categoria: str
    unidad: str | None
    activo: bool
    resultado: str  # APTO | NO_APTO
    fecha_expedicion: date
    numero: str  # consecutivo del documento (trazabilidad)
    expedido_por: str  # usuario de ESART que lo generó
    motivos: list[str] = field(default_factory=list)
    criterios: list[CriterioDocumento] = field(default_factory=list)
    cursos: list[CursoDocumento] = field(default_factory=list)
    reentrenamientos: list[ReentrenamientoDocumento] = field(default_factory=list)
    historial: list[HistorialCursoDocumento] = field(default_factory=list)
    # Sin firma: línea en blanco para el Director. Con firma: la rúbrica, el firmante y la fecha.
    firma: FirmaDocumento | None = None

    @property
    def nombre_completo(self) -> str:
        return f"{self.nombres} {self.apellidos}".strip()

    @property
    def grado_y_nombre(self) -> str:
        return f"{self.grado} {self.nombre_completo}".strip()


def datos_a_json(datos: DatosDocumento) -> dict:
    """DatosDocumento → dict JSON (sin la firma). Se guarda en documentos.datos_emitidos para poder
    regenerar exactamente el mismo documento al firmarlo."""
    salida = asdict(datos)
    salida.pop("firma", None)

    def convertir(valor):
        if isinstance(valor, dict):
            return {k: convertir(v) for k, v in valor.items()}
        if isinstance(valor, list):
            return [convertir(v) for v in valor]
        if isinstance(valor, date):
            return valor.isoformat()
        return valor

    return convertir(salida)


def datos_desde_json(datos: dict, firma: FirmaDocumento | None = None) -> DatosDocumento:
    """Inverso de datos_a_json; agrega la firma si se indica."""

    def fecha(valor):
        return date.fromisoformat(valor) if valor else None

    return DatosDocumento(
        **{
            k: v
            for k, v in datos.items()
            if k not in ("fecha_expedicion", "criterios", "cursos", "reentrenamientos", "historial")
        },
        fecha_expedicion=fecha(datos["fecha_expedicion"]),
        criterios=[CriterioDocumento(**c) for c in datos.get("criterios", [])],
        cursos=[
            CursoDocumento(
                **{**c, "fecha_inicio": fecha(c["fecha_inicio"]), "fecha_fin": fecha(c["fecha_fin"])}
            )
            for c in datos.get("cursos", [])
        ],
        reentrenamientos=[
            ReentrenamientoDocumento(
                **{
                    **r,
                    "fecha_expedicion": fecha(r["fecha_expedicion"]),
                    "fecha_vencimiento": fecha(r["fecha_vencimiento"]),
                }
            )
            for r in datos.get("reentrenamientos", [])
        ],
        historial=[
            HistorialCursoDocumento(
                **{
                    **h,
                    "fecha_inicio": fecha(h["fecha_inicio"]),
                    "fecha_fin": fecha(h["fecha_fin"]),
                    "materias": [MateriaDocumento(**m) for m in h.get("materias", [])],
                }
            )
            for h in datos.get("historial", [])
        ],
        firma=firma,
    )


class DocumentoNoDisponible(ValueError):
    """El documento no aplica a este artillero (por ejemplo, diploma sin curso aprobado)."""


class ErrorGeneracionDocumento(ValueError):
    """El contenido no puede renderizarse con la configuración seleccionada."""
