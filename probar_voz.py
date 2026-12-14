import pyttsx3

print("Loading voice...")

voz = pyttsx3.init()

voz.setProperty("rate", 145)
voz.setProperty("volume", 1.0)

frase = "Hello, how are you? My name is Meg."

print("Speaking...")
voz.say(frase)
voz.runAndWait()

print("Voice test completed.")
