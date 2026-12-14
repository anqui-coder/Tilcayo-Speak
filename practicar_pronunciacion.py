import sounddevice as sd
from faster_whisper import WhisperModel
import pyttsx3
import re
from difflib import SequenceMatcher


# CONFIGURACION
FRASE = "Hello, how are you? My name is Meg."
PUNTUACION_MINIMA = 70
MAX_INTENTOS = 3
DURACION_GRABACION = 5
FRECUENCIA = 16000


# CARGAR VOZ
voz = pyttsx3.init()
voz.setProperty("rate", 145)
voz.setProperty("volume", 1.0)


# CARGAR WHISPER
print("Loading speech recognition model...")

modelo = WhisperModel(
    "small",
    device="cpu",
    compute_type="int8",
    download_root=r"C:\ingles_modelos\whisper"
)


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


def reproducir_frase():
    print("\nListen carefully...")
    voz.say(FRASE)
    voz.runAndWait()


def grabar_y_reconocer():
    print("\nSpeak now! Recording for 5 seconds...")

    audio = sd.rec(
        int(DURACION_GRABACION * FRECUENCIA),
        samplerate=FRECUENCIA,
        channels=1,
        dtype="float32"
    )

    sd.wait()

    print("Recording finished. Recognizing...")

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


def practicar():
    print("\n================================")
    print("       PRONUNCIATION TEST")
    print("================================")

    print("\nCorrect sentence:")
    print(FRASE)

    for intento in range(1, MAX_INTENTOS + 1):

        print(f"\nAttempt {intento} of {MAX_INTENTOS}")

        reproducir_frase()

        input("\nPress ENTER when you are ready to speak...")

        reconocido = grabar_y_reconocer()

        print("\nRecognized text:")
        print(reconocido if reconocido else "No speech detected.")

        puntuacion = calcular_puntuacion(FRASE, reconocido)

        if puntuacion is None:
            print("No speech detected. This attempt will not count.")
            continue

        print(f"\nScore: {puntuacion} / 100")

        if puntuacion >= PUNTUACION_MINIMA:
            print("\nExcellent! You passed this line.")
            return True

        print("\nYou did not reach 70 points.")

    print("\nMaximum attempts completed.")
    print("Moving to the next line.")

    return False


if __name__ == "__main__":
    practicar()
