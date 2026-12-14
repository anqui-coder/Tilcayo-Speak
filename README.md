# Tilcayo Speak

Aplicación de escritorio para **aprender y practicar inglés hablando**. El sistema escucha la pronunciación del usuario, la compara con la palabra o frase correcta y le da una calificación sobre 100, marcando en rojo las palabras mal pronunciadas. Cuenta con una mascota, **Tilcayo**, que acompaña el aprendizaje.

Proyecto de la materia **Taller de Programación**.

> Interfaz en inglés (el público objetivo está aprendiendo el idioma). Código y comentarios en español.

---

## Funcionalidades

- **Flash Cards**: Muestra un verbo con su imagen. El usuario lo escribe, escucha el audio y lo pronuncia. Rondas de 15 tarjetas (5 básicas, 5 intermedias, 5 avanzadas) con puntaje.
- **Sentences**: El usuario ordena palabras desordenadas para formar la oración y luego la dice en voz alta. Tres niveles.
- **Questions and Answers**: Práctica de preguntas y respuestas en inglés, con niveles que se desbloquean.
- **Common Phrases**: Frases de uso diario practicadas por etapas, con nota sobre 100, palabras mal dichas en rojo y resumen final con Tilcayo. El estado de cada frase se guarda por usuario.
- **Songs**: Se escucha un fragmento de una canción y el usuario lo repite (hasta 3 intentos por línea). Se aprueba con 70 puntos o más y se muestra un resumen final.
- **Progress**: Muestra el avance del usuario en cada módulo.

Además incluye: registro e inicio de sesión, recuperación de contraseña (con color y palabra favoritos), un **panel de administración** y un video de introducción opcional.

---

## Tecnologías empleadas

- **Python 3.10 o superior**
- **customtkinter** y **tkinter**: interfaz gráfica
- **Pillow (PIL)**: manejo de imágenes
- **pygame**: reproducción de audio
- **SpeechRecognition + PyAudio**: captura del micrófono y reconocimiento de voz (servicio de Google)
- **opencv-python** *(opcional)*: reproducir el video de introducción
- **CSV / JSON**: almacenamiento de usuarios, contenido y progreso

---

## Requisitos previos

- Python 3.10+ instalado y agregado al PATH
- **Micrófono** funcionando
- **Conexión a internet** (el reconocimiento de voz la necesita)
- Windows 10/11 (probado en este sistema)

---

## Instalación y ejecución

### Requisitos

- **Python 3.10 o superior** (con `pip`)
- **Git** (opcional, solo para clonar; también puedes descargar el ZIP desde GitHub)
- Las dependencias del proyecto, listadas en `requirements.txt`
- Micrófono, conexión a internet y Windows 10/11

### Instalación

1. **Descargar o clonar el repositorio**

   ```bash
   git clone <URL-DEL-REPOSITORIO>
   ```

2. **Abrir la carpeta del proyecto**

   ```bash
   cd <carpeta-del-repositorio>
   ```

3. **(Recomendado) Crear un entorno virtual**

   ```bash
   python -m venv venv
   venv\Scripts\activate
   ```

4. **Instalar las dependencias**

   ```bash
   pip install -r requirements.txt
   ```

   Si `pyaudio` falla al instalarse en Windows, prueba:

   ```bash
   pip install pipwin
   pipwin install pyaudio
   ```

### Ejecución

Desde la terminal, dentro de la carpeta del proyecto:

```bash
python Tilcayo_Speak.py
```

El programa se puede ejecutar desde cualquier carpeta: siempre trabaja en la carpeta donde está el archivo.

Al abrirse, si existe `intro.mp4` se reproduce el video de introducción y luego aparece el login. Para empezar, pulsa **CREATE ACCOUNT**, completa los datos e inicia sesión.

---

## Estructura del proyecto

```
Tilcayo_Speak.py          Programa principal (interfaz y módulos)
requirements.txt          Dependencias de Python
preguntas_respuestas.py   Módulo Questions and Answers
verbos.csv                Verbos de Flash Cards (con nivel, imagen y audio)
oraciones.csv             Oraciones del módulo Sentences
common_phrases.csv        Frases del módulo Common Phrases
usuarios.csv              Usuarios registrados (se crea solo si no existe)
header.png                Imagen de la cabecera del menú
tilcayo.png               Mascota Tilcayo
intro.mp4                 Video de introducción (opcional)
imagenes/                 Imágenes de los verbos (Flash Cards)
audios/                   Audios de los verbos (Flash Cards)
Imagenes/, Audios/        Imágenes y audios de Common Phrases
Songs/
  Lyrics/                 Letras con tiempos (un CSV por canción)
  audio/                  Audio de cada canción (<id>.mp3)
```

Los archivos de progreso (`progreso_usuarios.csv`, `progreso_common_phrases.csv`, `progreso_ordering.csv`, `progreso_canciones.json`, etc.) se generan automáticamente al usar la aplicación.

---

## Solución de problemas

- *"I did not hear you"*
  Habla justo cuando aparece "Listening…", acércate al micrófono y evita música de fondo.
- *"Could not reach the speech service"*
  Revisa tu conexión a internet.
- *"The microphone is not available"*
  Comprueba que el micrófono esté conectado y que `pyaudio` esté instalado.
- La ventana tarda en responder la primera vez
  Es la preparación del micrófono; cierra otras aplicaciones que lo usen (Teams, OBS, Zoom).
- No se ve el video de introducción
  Instala `opencv-python` y guarda el video como `intro.mp4` junto a `Tilcayo_Speak.py`. Es opcional.
- *FileNotFoundError* de algún `.csv`
  Verifica que los archivos de datos estén en la misma carpeta que `Tilcayo_Speak.py`.

---

## Limitaciones conocidas

- El reconocimiento de voz depende de internet y de la calidad del micrófono.
- La evaluación compara el **texto transcrito** con el esperado; no analiza fonemas ni entonación.
- Los datos se guardan en archivos CSV/JSON (no en una base de datos) y las contraseñas están en texto plano.

Estas limitaciones y las mejoras previstas se detallan en el informe final.

---

## Autores

- Jimenez Catorceno Angel Alejandro
- Cossio Zelada Aracelli Camila
- Escobar Calahuaylla Diego
- Huaycho Berduguez Miguel Augusto
- Tintaya Chambilla Nicol

Docente: Valentin Laime Zapata · Materia: Taller de Programación · Universidad Mayor de San Simón, 2026
