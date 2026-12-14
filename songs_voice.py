
import re
import sounddevice as sd
import pyttsx3
import threading
from difflib import SequenceMatcher
from faster_whisper import WhisperModel

FRECUENCIA = 16000
DURACION_GRABACION = 5
PUNTUACION_MINIMA = 70
RUTA_MODELO = r"C:\ingles_modelos\whisper"

modelo = None
voz = None

# Un solo hilo controla todas las reproducciones.
cola_voz = []
condicion_voz = threading.Condition()




def trabajador_voz():
    while True:
        with condicion_voz:
            while not cola_voz:
                condicion_voz.wait()

            frase, terminado = cola_voz.pop(0)

        motor = None

        try:
            # Crear un motor nuevo para esta frase.
            motor = pyttsx3.init()
            motor.setProperty("rate", 145)
            motor.setProperty("volume", 1.0)

            motor.say(frase)
            motor.runAndWait()
            motor.stop()

        except Exception as error:
            print("Error al reproducir voz:", error)

        finally:
            if motor is not None:
                try:
                    motor.stop()
                except Exception:
                    pass

                del motor

            terminado.set()
hilo_voz = threading.Thread(
    target=trabajador_voz,
    daemon=True
)
hilo_voz.start()


def inicializar_motor():
    global modelo

    if modelo is None:
        modelo = WhisperModel(
            "small",
            device="cpu",
            compute_type="int8",
            download_root=RUTA_MODELO
        )



def reproducir_frase(frase):
    terminado = threading.Event()

    with condicion_voz:
        cola_voz.append((frase, terminado))
        condicion_voz.notify()

    terminado.wait()

def grabar_y_reconocer():
    global modelo

    if modelo is None:
        inicializar_motor()

    audio = sd.rec(
        int(DURACION_GRABACION * FRECUENCIA),
        samplerate=FRECUENCIA,
        channels=1,
        dtype="float32"
    )
    sd.wait()

    segmentos, informacion = modelo.transcribe(
        audio.flatten(),
        language="en",
        beam_size=5,
        vad_filter=True
    )

    reconocido = " ".join(
        segmento.text for segmento in segmentos
    ).strip()

    return reconocido


def normalizar_texto(texto):
    texto = texto.lower().replace("’", "'")
    return re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", texto)


def calcular_puntuacion(original, reconocido):
    palabras_originales = normalizar_texto(original)
    palabras_reconocidas = normalizar_texto(reconocido)

    if not palabras_reconocidas:
        return None

    similitud = SequenceMatcher(
        None,
        palabras_originales,
        palabras_reconocidas,
        autojunk=False
    ).ratio()

    return round(similitud * 100)
