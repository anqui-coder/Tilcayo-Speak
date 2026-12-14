
import pyttsx3

motor = pyttsx3.init()

# Mostrar las voces disponibles
voces = motor.getProperty("voices")

print("VOCES DISPONIBLES:")
for i, voz in enumerate(voces):
    print(i, voz.name, voz.id)

# Buscar una voz inglesa
for voz in voces:
    datos = str(voz.id).lower() + " " + str(voz.name).lower()

    if "english" in datos or "en-us" in datos or "en-gb" in datos:
        motor.setProperty("voice", voz.id)
        break

# Configurar velocidad y volumen
motor.setProperty("rate", 145)
motor.setProperty("volume", 1.0)

# Prueba de pronunciación
motor.say("Hello! Welcome to the Songs learning module.")
motor.say("She was more like a beauty queen from a movie scene.")

motor.runAndWait()
