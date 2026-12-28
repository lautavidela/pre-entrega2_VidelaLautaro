import argparse
import asyncio
import logging

from pydantic import ValidationError

from chain import process_text

EJEMPLO = (
    "La API en FastAPI usa Redis como caché y PostgreSQL para persistencia. "
    "El agotamiento de conexiones provocó una caída total del servicio."
)
AMBIGUO = (
    "Hay demoras intermitentes. Podría ser Redis o la red. "
    "El servicio sigue activo y la causa no está confirmada."
)


async def main() -> int:
    parser = argparse.ArgumentParser(description="Extracción validada de entidades técnicas")
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--texto", default=EJEMPLO, help="Párrafo o log para analizar")
    grupo.add_argument("--stress", action="store_true", help="Inyecta dos fallos en modo local")
    args = parser.parse_args()
    try:
        resultado = await process_text(AMBIGUO if args.stress else args.texto, stress=args.stress)
    except ValidationError as error:
        campos = {str(e["loc"][0]) for e in error.errors() if e["loc"]}
        logging.error("Salida inválida. Revisá %s.", ", ".join(sorted(campos)) or "el JSON")
        return 1
    except Exception as error:
        # No mostrar claves, el texto de entrada ni cuerpos de respuestas de la API.
        detalle = str(error) if type(error) is ValueError else type(error).__name__
        logging.error("No se pudo obtener un resultado válido. %s", detalle)
        return 1
    print(resultado.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s | %(message)s")
    logging.getLogger("chain").setLevel(logging.INFO)
    raise SystemExit(asyncio.run(main()))
