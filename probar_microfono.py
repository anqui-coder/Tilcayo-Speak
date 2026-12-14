
import sounddevice as sd
import numpy as np
from faster_whisper import WhisperModel

print("Loading Whisper model...")

modelo = WhisperModel(
    "small",
    device="cpu",
    compute_type="int8",
    download_root=r"C:\ingles_modelos\whisper"
)

print("\nMicrophone test")
print("Speak in English for 5 seconds...")

try:
    audio = sd.rec(
        int(5 * 16000),
        samplerate=16000,
        channels=1,
        dtype="float32"
    )

    sd.wait()

    print("\nRecording finished.")
    print("Recognizing your voice...")

    segmentos, informacion = modelo.transcribe(
        audio.flatten(),
        language="en",
        beam_size=5,
        vad_filter=True
    )

    texto = " ".join(segmento.text for segmento in segmentos)

    print("\nRecognized text:")
    print(texto if texto else "No speech detected.")

except Exception as error:
    print("\nAn error occurred:")
    print(error)
