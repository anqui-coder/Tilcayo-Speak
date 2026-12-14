
from faster_whisper import WhisperModel

print("Downloading Whisper model...")

modelo = WhisperModel(
    "small",
    device="cpu",
    compute_type="int8",
    download_root=r"C:\ingles_modelos\whisper"
)

print("Model downloaded and loaded successfully!")

