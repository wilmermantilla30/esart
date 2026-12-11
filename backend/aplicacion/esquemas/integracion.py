"""Esquemas de la API de integración (docs/contrato_integracion_vulcano.md). Rechazan campos de más."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EsquemaEstricto(BaseModel):
    """Un campo que no está en el contrato responde 422 (datos mínimos: nada operacional de más)."""

    model_config = ConfigDict(extra="forbid")


class SistemaArma(EsquemaEstricto):
    """Contemplado para la verificación por sistema de armas (§4.3); hoy responde 409."""

    tipo: str = Field(min_length=1, max_length=60)
    calibre: str = Field(min_length=1, max_length=30)


class PeticionVerificar(EsquemaEstricto):
    cedula: str = Field(max_length=30)
    sistema: SistemaArma | None = None


class PeticionLote(EsquemaEstricto):
    # El máximo (500) lo revisa el servicio para responder 413 LOTE_DEMASIADO_GRANDE.
    cedulas: list[str] = Field(min_length=1)
    sistema: SistemaArma | None = None


class PeticionRevisar(EsquemaEstricto):
    cedulas: list[str] = Field(min_length=1)


class PeticionBuscar(EsquemaEstricto):
    texto: str = Field(min_length=1, max_length=60)


class SistemaDisparo(EsquemaEstricto):
    tipo: str = Field(min_length=1, max_length=60)
    modelo: str | None = Field(default=None, min_length=1, max_length=100)
    calibre: str = Field(min_length=1, max_length=30)
    numero_serie: str = Field(min_length=1, max_length=60)


class UnidadDisparo(EsquemaEstricto):
    sigla: str = Field(min_length=1, max_length=30)
    nombre: str = Field(min_length=1, max_length=200)


class PeticionDisparo(EsquemaEstricto):
    version: int = Field(ge=1)
    cedula_comandante: str = Field(max_length=30)
    sistema: SistemaDisparo
    fecha: date
    cantidad: int = Field(ge=1, le=100_000)
    naturaleza: Literal["ENTRENAMIENTO", "OPERACION"]
    unidad: UnidadDisparo


class PeticionAnular(EsquemaEstricto):
    version: int = Field(ge=1)
    motivo: str = Field(min_length=5, max_length=300)
