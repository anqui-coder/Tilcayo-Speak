import re
from difflib import SequenceMatcher


def normalizar_texto(texto):
    """
    Convierte el texto a minúsculas y elimina
    los signos de puntuación.
    """
    texto = texto.lower().replace("’", "'")
    palabras = re.findall(r"[a-z0-9]+(?:'[a-z0-9]+)?", texto)

    return palabras


def calcular_puntuacion(original, reconocido):
    """
    Compara la frase original con la reconocida
    y devuelve una puntuación de 0 a 100.
    """

    palabras_originales = normalizar_texto(original)
    palabras_reconocidas = normalizar_texto(reconocido)

    # Si no se detectó ninguna palabra, no hay puntuación.
    if not palabras_reconocidas:
        return None

    similitud = SequenceMatcher(
        None,
        palabras_originales,
        palabras_reconocidas,
        autojunk=False
    ).ratio()

    return round(similitud * 100)


# Prueba del evaluador
if __name__ == "__main__":

    frase_original = "Hello, how are you? My name is Meg."

    frase_reconocida = "Hello, how are you? My name is Meg."

    puntuacion = calcular_puntuacion(
        frase_original,
        frase_reconocida
    )

    print("Original:", frase_original)
    print("Recognized:", frase_reconocida)
    print("Score:", puntuacion, "/ 100")

    if puntuacion is None:
        print("No speech detected.")
    elif puntuacion >= 70:
        print("Excellent! You passed this line.")
    else:
        print("Try again!")
