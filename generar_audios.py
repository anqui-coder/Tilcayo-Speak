"""
GENERAR AUDIOS PARA "QUESTIONS AND ANSWERS"

Lee preguntas.csv, crea un mp3 por cada pregunta y por cada respuesta (voz en inglés de
Google, gTTS) y los guarda en la carpeta audios_preguntas. Luego escribe los nombres de los
archivos en las columnas "audio" y "audio_respuesta" del CSV.

Necesita INTERNET. Instalar una sola vez:   pip install gTTS
Ejecutar (en la carpeta del proyecto):      python generar_audios.py
Si cambias textos y quieres rehacerlos:     python generar_audios.py --rehacer
"""
import csv
import os
import sys

CARPETA = os.path.dirname(os.path.abspath(__file__))
ARCHIVO_CSV = os.path.join(CARPETA, "preguntas.csv")
CARPETA_AUDIOS = os.path.join(CARPETA, "audios_preguntas")


def crear_mp3(texto, ruta):
    from gtts import gTTS                     # se importa aquí para dar un mensaje claro si falta
    gTTS(text=texto, lang="en").save(ruta)


def main(rehacer=False, generador=crear_mp3):
    with open(ARCHIVO_CSV, "r", encoding="utf-8-sig", newline="") as f:
        lector = csv.DictReader(f)
        campos = list(lector.fieldnames or [])
        filas = list(lector)
    for extra in ("audio", "audio_respuesta"):
        if extra not in campos:
            campos.append(extra)

    os.makedirs(CARPETA_AUDIOS, exist_ok=True)
    contador = {}
    hechos = fallos = 0
    for fila in filas:
        nivel = (fila.get("nivel") or "").strip()
        contador[nivel] = contador.get(nivel, 0) + 1
        for columna, clave, texto in (("audio", "pregunta", fila.get("pregunta", "")),
                                      ("audio_respuesta", "respuesta", fila.get("respuesta", ""))):
            texto = (texto or "").strip()
            if not texto:
                continue
            nombre = f"n{nivel}_{contador[nivel]:02d}_{clave}.mp3"
            ruta = os.path.join(CARPETA_AUDIOS, nombre)
            if rehacer or not os.path.isfile(ruta):
                try:
                    generador(texto, ruta)
                    hechos += 1
                    print("creado:", nombre, "->", texto)
                except Exception as error:     # sin internet, gTTS sin instalar, etc.
                    fallos += 1
                    print("NO SE PUDO crear", nombre, ":", error)
                    continue
            fila[columna] = nombre

    with open(ARCHIVO_CSV, "w", encoding="utf-8-sig", newline="") as f:
        escritor = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows(filas)
    print(f"\nListo. Audios nuevos: {hechos}. Con error: {fallos}. CSV actualizado.")
    if fallos:
        print("Revisa tu internet y vuelve a ejecutar: solo se repetirán los que faltan.")


if __name__ == "__main__":
    main(rehacer="--rehacer" in sys.argv)
