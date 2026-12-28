from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Criticidad(StrEnum):
    BAJA = "baja"
    MEDIA = "media"
    ALTA = "alta"


class ExtraccionTecnica(BaseModel):
    """Información técnica extraída de un único texto."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    tecnologias: list[str] = Field(description="Tecnologías mencionadas explícitamente.")
    nivel_de_criticidad: Criticidad = Field(description="Impacto observado en el servicio.")
    resumen_tecnico: str = Field(description="Síntesis breve en español, sin inventar causas.")

    @field_validator("tecnologias")
    @classmethod
    def validar_tecnologias(cls, nombres: list[str]) -> list[str]:
        if not nombres or any(not nombre for nombre in nombres):
            raise ValueError("Se requiere al menos una tecnología y ningún nombre vacío.")
        return list(dict.fromkeys(nombres))

    @field_validator("resumen_tecnico")
    @classmethod
    def validar_resumen(cls, texto: str) -> str:
        if not texto:
            raise ValueError("El resumen técnico no puede estar vacío.")
        return texto
