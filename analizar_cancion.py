
import os
import csv
from faster_whisper import WhisperModel

# Project paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

AUDIO_PATH = os.path.join(
    BASE_DIR, "Songs", "Audio", "self_control.mp3"
)

MODEL_PATH = (
    r"C:\ingles_modelos\whisper\models--Systran--faster-whisper-small"
    r"\snapshots\536b0662742c02347bc0e980a01041f333bce120"
)

OUTPUT_PATH = os.path.join(
    BASE_DIR, "Songs", "Lyrics", "self_control_palabras.csv"
)

def main():
    print("=== SONG AUDIO ANALYZER ===")

    # Check audio file
    if not os.path.isfile(AUDIO_PATH):
        print("Error: Audio file not found:")
        print(AUDIO_PATH)
        return

    # Check local Whisper model
    if not os.path.isdir(MODEL_PATH):
        print("Error: Whisper model not found:")
        print(MODEL_PATH)
        return

    print("\nLoading local Whisper model...")
    model = WhisperModel(
        MODEL_PATH,
        device="cpu",
        compute_type="int8"
    )

    print("Analyzing your audio file...")
    print("Please wait. This may take a while.\n")

    segments, info = model.transcribe(
        AUDIO_PATH,
        language="en",
        beam_size=5,
        word_timestamps=True,
        vad_filter=False,
        condition_on_previous_text=False
    )

    words_data = []

    for segment in segments:
        if segment.words:
            for word in segment.words:
                words_data.append({
                    "word": word.word.strip(),
                    "start": round(word.start, 3),
                    "end": round(word.end, 3),
                    "probability": round(word.probability, 3)
                })

    if not words_data:
        print("No words were detected.")
        return

    # Save detected words and timestamps
    with open(OUTPUT_PATH, "w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["word", "start", "end", "probability"]
        )
        writer.writeheader()
        writer.writerows(words_data)

    print("Analysis completed!")
    print("Detected words:", len(words_data))
    print("Language:", info.language)
    print("\nResults saved to:")
    print(OUTPUT_PATH)

    print("\nFirst detected words:")
    for item in words_data[:15]:
        print(
            f'{item["start"]:7.2f}s - '
            f'{item["end"]:7.2f}s | {item["word"]}'
        )


if __name__ == "__main__":
    main()
