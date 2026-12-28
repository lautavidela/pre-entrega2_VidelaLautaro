# Extracción de entidades técnicas con LCEL

**Pre-entrega 2 · AI Engineering · Lautaro Videla**

El pipeline recibe un párrafo sobre arquitectura o un incidente y devuelve un objeto
`ExtraccionTecnica` validado por Pydantic. Por defecto funciona en modo local, sin
clave de API. El mismo código permite usar OpenAI desde un archivo `.env`.

## Ejecutar con Python 3.12

En PowerShell, desde la carpeta donde querés guardar el proyecto, ejecutá estos comandos.
Si ya descargaste el ZIP, abrí la carpeta descomprimida y empezá en la tercera línea.

```powershell
git clone https://github.com/lautavidela/pre-entrega2_VidelaLautaro.git
cd pre-entrega2_VidelaLautaro
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python main.py
```

En macOS o Linux, desde la raíz del repositorio, usá estos comandos.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python main.py
```

Copiá la plantilla solo la primera vez para conservar tu configuración. Si PowerShell
bloquea la activación, podés usar `.\.venv\Scripts\python.exe` en lugar de `python`
sin activar el entorno.

## Ejemplo

El ejemplo predeterminado describe una API en FastAPI con caché en Redis y persistencia
en PostgreSQL. Una caída total determina la criticidad alta. En modo local se obtiene
el siguiente JSON.

```json
{
  "tecnologias": ["FastAPI", "Redis", "PostgreSQL"],
  "nivel_de_criticidad": "alta",
  "resumen_tecnico": "La API en FastAPI usa Redis como caché y PostgreSQL para persistencia. El agotamiento de conexiones provocó una caída total del servicio."
}
```

Para procesar otro texto, pasalo como argumento.

```bash
python main.py --texto "Redis presenta latencia intermitente. La API en FastAPI sigue activa."
```

El JSON va a la salida estándar y los logs a la salida de error. Si la cadena agota
los intentos, el programa termina con código 1 sin imprimir un objeto parcial.

## Prueba de estrés reproducible

```bash
python main.py --stress
```

Este comando siempre usa el simulador, incluso cuando el proveedor configurado es
OpenAI. El texto menciona demoras y plantea que el origen podría estar en Redis o
en la red. La causa sigue sin confirmarse.

| Intento | Respuesta simulada | Resultado |
| --- | --- | --- |
| 1 | JSON cortado en medio de una lista | Pydantic detecta `json_invalid` y la cadena se vuelve a ejecutar. |
| 2 | Objeto con solo `tecnologias` | Faltan dos campos obligatorios y aparece `missing`. |
| 3 | Objeto completo con Redis y criticidad media | La validación termina correctamente. |

Para comprobar el caso sin recuperación, en modo local ejecutá
`python main.py --texto "El sistema a veces funciona mal."`. Como el texto no
identifica tecnologías, el simulador devuelve una lista vacía. La validación la
rechaza y el programa informa el error al finalizar el tercer intento.

## Proveedores y configuración

| Variable | Valor inicial | Uso |
| --- | --- | --- |
| `LLM_PROVIDER` | `mock` | Selecciona `mock` u `openai`. |
| `OPENAI_API_KEY` | Vacío | Clave personal requerida únicamente para OpenAI. |
| `OPENAI_MODEL` | `gpt-5-mini` | Modelo de OpenAI con Chat Completions y salida estructurada. |

La configuración conserva las variables del módulo 1. Las variables del sistema
tienen prioridad sobre el archivo `.env`, que está excluido de Git.

- **Mock** usa `httpx.MockTransport` para simular la respuesta HTTP de Chat Completions.
  Ejecuta el prompt, el SDK, el parser y los validadores. Reconoce los nombres del
  catálogo de `simulador.py`, estima el impacto por palabras clave y toma un extracto
  del texto como resumen. Es una prueba del procesamiento y sus errores, con las
  limitaciones propias de esas reglas.
- **OpenAI** se activa con `LLM_PROVIDER=openai` y una clave en `OPENAI_API_KEY`.
  Ejecutá `python main.py` para consultar el modelo. El texto se envía al proveedor
  y cada intento puede consumir créditos. Quitá secretos de los logs antes de enviarlos.

## Diseño de la cadena

`schemas.py` define los tres campos obligatorios y rechaza claves adicionales.
Elimina espacios exteriores y nombres repetidos, exige al menos una tecnología
y un resumen con contenido. El enum `Criticidad` acepta `baja`, `media` y `alta`.

En `chain.py`, el prompt separa las instrucciones de formato del párrafo de entrada.
La cadena usa el parser que incorpora LangChain con la salida estructurada.

```python
chain = (
    PROMPT
    | model.with_structured_output(ExtraccionTecnica, include_raw=True, strict=True)
    | RunnableLambda(validar_salida)
)
```

La función asíncrona `process_text(text)` usa `ainvoke()` y devuelve una instancia
de `ExtraccionTecnica`. Con `include_raw=True` se conservan los metadatos. El SDK puede
detectar un corte por longitud antes del parseo mediante `LengthFinishReasonError`.
La última etapa revisa `finish_reason`, los rechazos y los errores del parser antes
de aceptar el objeto. Solo acepta una finalización normal (`stop`).

`with_retry()` envuelve una ejecución completa para solicitar una nueva respuesta
ante JSON inválido, campos faltantes, cortes, errores de conexión o fallos del servidor.
El máximo es de tres intentos en total. Los reintentos internos del SDK están
desactivados. Con OpenAI se usa espera exponencial con variación aleatoria. En la
simulación se omiten las esperas. Los errores de autenticación y rechazos del
proveedor se propagan sin reintento.

## Pruebas automatizadas

```bash
python -m unittest discover -s tests -v
```

Las pruebas de `tests/test_pipeline.py` cubren el contrato, la composición del
prompt, errores y recuperación, respuestas truncadas, configuración de proveedores
y llamadas concurrentes. Todas usan respuestas locales, incluida la prueba de
configuración de OpenAI. No requieren saldo ni verifican una cuenta real.
