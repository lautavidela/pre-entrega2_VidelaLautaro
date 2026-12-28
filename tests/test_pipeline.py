import asyncio
import json
import os
import unittest
from unittest.mock import Mock, patch

import httpx
from langchain_core.messages import AIMessage
from openai import AuthenticationError
from pydantic import ValidationError

from chain import SalidaIncompleta, process_text, validar_salida
from main import AMBIGUO, EJEMPLO
from schemas import Criticidad, ExtraccionTecnica
from simulador import respuesta_http

VALIDO = {
    "tecnologias": ["Redis"],
    "nivel_de_criticidad": "media",
    "resumen_tecnico": "Demoras intermitentes en Redis.",
}
JSON_VALIDO = json.dumps(VALIDO)


class ContratoTests(unittest.TestCase):
    def test_enum_y_normalizacion(self):
        datos = VALIDO | {"tecnologias": [" Redis ", "Redis"]}
        objeto = ExtraccionTecnica.model_validate(datos)
        self.assertIs(objeto.nivel_de_criticidad, Criticidad.MEDIA)
        self.assertEqual(objeto.model_dump(mode="json"), VALIDO)

    def test_campos_obligatorios(self):
        for campo in VALIDO:
            datos = VALIDO.copy()
            del datos[campo]
            with self.subTest(campo=campo), self.assertRaises(ValidationError):
                ExtraccionTecnica.model_validate(datos)

    def test_datos_invalidos(self):
        for cambio in (
            {"tecnologias": []}, {"tecnologias": ["   "]}, {"tecnologias": [42]},
            {"nivel_de_criticidad": "urgente"}, {"resumen_tecnico": "   "}, {"otro": 1},
        ):
            with self.subTest(cambio=cambio), self.assertRaises(ValidationError):
                ExtraccionTecnica.model_validate(VALIDO | cambio)

    def test_finish_reason_antes_de_aceptar_resultado(self):
        for motivo in ("length", None):
            mensaje = AIMessage(content=JSON_VALIDO, response_metadata={"finish_reason": motivo})
            with self.subTest(motivo=motivo), self.assertRaises(SalidaIncompleta):
                validar_salida({"raw": mensaje, "parsed": ExtraccionTecnica(**VALIDO)})

    def test_error_del_parser_no_se_ignora(self):
        mensaje = AIMessage(content="{", response_metadata={"finish_reason": "stop"})
        with self.assertRaises(SalidaIncompleta):
            validar_salida({"raw": mensaje, "parsed": None, "parsing_error": ValueError()})


class PipelineTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"LLM_PROVIDER": "mock", "OPENAI_API_KEY": ""}))

    def simular(self, *respuestas):
        handler = Mock(side_effect=respuestas)
        self.enterContext(patch("chain.transporte_local", return_value=httpx.MockTransport(handler)))
        return handler

    async def test_ejemplo(self):
        resultado = await process_text(EJEMPLO)
        self.assertIsInstance(resultado, ExtraccionTecnica)
        self.assertEqual(resultado.tecnologias, ["FastAPI", "Redis", "PostgreSQL"])
        self.assertEqual(resultado.nivel_de_criticidad, Criticidad.ALTA)

    async def test_prompt_y_esquema_en_solicitud(self):
        handler = self.simular(respuesta_http(JSON_VALIDO))
        texto = 'Redis devolvió {"error": 500}'
        await process_text(texto)
        peticion = json.loads(handler.call_args.args[0].content)
        self.assertEqual(peticion["messages"][-1]["content"], texto)
        self.assertIn("resumen_tecnico", peticion["messages"][0]["content"])
        self.assertEqual(peticion["response_format"]["type"], "json_schema")
        self.assertTrue(peticion["response_format"]["json_schema"]["strict"])

    async def test_estres_siempre_local(self):
        os.environ["LLM_PROVIDER"] = "openai"
        with self.assertLogs("chain", level="INFO") as logs:
            resultado = await process_text(AMBIGUO, stress=True)
        self.assertEqual(resultado.nivel_de_criticidad, Criticidad.MEDIA)
        registro = " ".join(logs.output)
        self.assertIn("json_invalid", registro)
        self.assertIn("missing", registro)
        self.assertIn("intento 3/3", registro)
        self.assertIn("Validación correcta", registro)
        self.assertNotIn(AMBIGUO, registro)

    async def test_recupera_respuesta_truncada(self):
        handler = self.simular(respuesta_http('{"tec', "length"), respuesta_http(JSON_VALIDO))
        with self.assertLogs("chain", level="WARNING") as logs:
            resultado = await process_text("Redis")
        self.assertEqual(handler.call_count, 2)
        self.assertIn("LengthFinishReasonError", logs.output[0])
        self.assertEqual(resultado.model_dump(mode="json"), VALIDO)

    async def test_enum_invalido_se_reintenta(self):
        invalido = json.dumps(VALIDO | {"nivel_de_criticidad": "grave"})
        handler = self.simular(respuesta_http(invalido), respuesta_http(JSON_VALIDO))
        with self.assertLogs("chain", level="WARNING"):
            await process_text("Redis")
        self.assertEqual(handler.call_count, 2)

    async def test_agota_tres_intentos(self):
        handler = self.simular(*(respuesta_http("{") for _ in range(3)))
        with self.assertLogs("chain", level="WARNING") as logs, self.assertRaises(ValidationError):
            await process_text("Redis")
        self.assertEqual(handler.call_count, 3)
        self.assertIn("intentos agotados", logs.output[-1])

    async def test_sin_tecnologias_no_inventa(self):
        with self.assertLogs("chain", level="WARNING"), self.assertRaises(ValidationError):
            await process_text("El sistema a veces funciona mal.")

    async def test_error_de_red(self):
        handler = self.simular(httpx.ConnectError("simulado"), respuesta_http(JSON_VALIDO))
        with self.assertLogs("chain", level="WARNING"):
            await process_text("Redis")
        self.assertEqual(handler.call_count, 2)

    async def test_autenticacion_no_se_reintenta(self):
        handler = self.simular(httpx.Response(401, json={"error": {"message": "inválida"}}))
        with self.assertRaises(AuthenticationError):
            await process_text("Redis")
        self.assertEqual(handler.call_count, 1)

    async def test_entrada_vacia(self):
        with self.assertRaisesRegex(ValueError, "vacío"):
            await process_text("  ")

    async def test_configuracion_openai_sin_red(self):
        os.environ.update(LLM_PROVIDER="openai", OPENAI_API_KEY="prueba", OPENAI_MODEL="gpt-5-mini")

        async def enviar_localmente(cliente, request, **kwargs):
            self.assertEqual(request.url.host, "api.openai.com")
            self.assertEqual(json.loads(request.content)["model"], "gpt-5-mini")
            respuesta = respuesta_http(JSON_VALIDO)
            respuesta.request = request
            return respuesta

        with patch.object(httpx.AsyncClient, "send", enviar_localmente):
            resultado = await process_text("Redis")
        self.assertEqual(resultado.model_dump(mode="json"), VALIDO)

    async def test_falta_clave(self):
        os.environ["LLM_PROVIDER"] = "openai"
        with self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
            await process_text("Redis")

    async def test_proveedor_invalido(self):
        os.environ["LLM_PROVIDER"] = "otro"
        with self.assertRaisesRegex(ValueError, "LLM_PROVIDER"):
            await process_text("Redis")

    async def test_concurrencia_sin_mezclar_datos(self):
        a, b = await asyncio.gather(process_text("Python con Django"), process_text("Redis"))
        self.assertEqual(a.tecnologias, ["Python", "Django"])
        self.assertEqual(b.tecnologias, ["Redis"])
        self.assertEqual(b.nivel_de_criticidad, Criticidad.BAJA)


if __name__ == "__main__":
    unittest.main()
