#   INICIO DEL BLOQUE: COMMON PHRASES  

import difflib
import random
from tkinter import messagebox

ARCHIVOS_CSV ="common_phrases.csv"
CARPETA_IMAGENES, CARPETA_AUDIOS = "imagenes", "audios"
EXT_IMAGEN = (".png", ".jpg", ".jpeg", ".webp")
EXT_AUDIO = (".mp3", ".wav", ".ogg")
CP_IMG_TAM = (440, 270)           # imagen de contexto (igual en las 4 fases)
CP_ANCHO_CAJA = 840               # ancho de las cajas blancas (oracion / frase)

FRASES_POR_RONDA, MAX_POR_FRASE = 5, 20
PUNTOS_ESCUCHA = (6, 3, 0)        # 1er intento, 2do intento, mas
PUNTOS_ESCRITURA = (7, 4, 0)      # identica, 1 caracter de diferencia, mas
PUNTOS_VOZ = (7, 4, 0)            # verde, amarillo, rojo
UMBRAL_VERDE, UMBRAL_AMARILLO = 85, 60
UMBRAL_DOMINADA = 14              # puntos sobre 20
INTENTOS_ESCUCHA = INTENTOS_VOZ = 3
ESTADO_NUEVA, ESTADO_OK, ESTADO_MAL = "No practicada", "Dominada", "Equivocada"

COLOR_ERROR, COLOR_AMBAR, COLOR_GRIS = "#FF4B4B", "#E0A100", "#E2E8F0"
HOVER_NIVEL = {"basico": COLOR_SUCCESS_HOVER, "intermedio": COLOR_ACCENT_HOVER, "avanzado": "#E03C3C"}

# Nombres aceptados para cada columna (se comparan sin tildes, mayusculas, espacios ni guiones)
ALIAS = {
    "id": {"id", "identificador", "codigo", "code", "numero", "num"},
    "frase": {"frase", "frases", "phrase", "phrases", "english", "ingles", "oracion", "sentence"},
    "traduccion": {"traduccion", "translation", "espanol", "spanish"},
    "nivel": {"nivel", "niveles", "level", "levels"},
    "audio": {"audio", "audiomp3", "mp3", "sonido", "sound"},
    "imagen": {"imagen", "image", "img", "nombreimagen"},
    "estado": {"estado", "status", "state"},
    "puntaje": {"puntaje", "puntos", "puntuacion", "score"},
}

def sin_tildes(texto):
    return unicodedata.normalize("NFD", str(texto)).encode("ascii", "ignore").decode()


def clave_columna(nombre):
    return re.sub(r"[\s_\-]+", "", sin_tildes(nombre).lower())


def normalizar(texto):
    """Minusculas, sin puntuacion (se conserva el apostrofe) y sin espacios de mas."""
    t = str(texto).lower().replace("’", "'").replace("‘", "'")
    return " ".join(re.sub(r"[^\w\s']", " ", t).split())


def normalizar_estado(valor):
    v = sin_tildes(valor).strip().lower()
    return ESTADO_OK if v == "dominada" else ESTADO_MAL if v == "equivocada" else ESTADO_NUEVA


def levenshtein(a, b):
    """Minimo de ediciones (insertar, borrar, cambiar un caracter) para pasar de a a b."""
    if len(a) < len(b):
        a, b = b, a
    previa = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        actual = [i]
        for j, cb in enumerate(b, 1):
            actual.append(min(previa[j] + 1, actual[j - 1] + 1, previa[j - 1] + (ca != cb)))
        previa = actual
    return previa[-1]


def puntos_escucha(intento):
    """6 pts al 1er intento, 3 al 2do, 0 despues."""
    return PUNTOS_ESCUCHA[min(intento, 3) - 1]


def puntos_escritura(respuesta, correcta):
    """7 pts identica, 4 pts con un solo caracter de diferencia, 0 en otro caso."""
    return PUNTOS_ESCRITURA[min(levenshtein(normalizar(respuesta), normalizar(correcta)), 2)]


def puntos_pronunciacion(pct):
    return PUNTOS_VOZ[0] if pct >= UMBRAL_VERDE else PUNTOS_VOZ[1] if pct >= UMBRAL_AMARILLO else PUNTOS_VOZ[2]


def colorear_escritura(respuesta, correcta):
    """[(palabra_del_usuario, color)]: verde si esta en su sitio, rojo si sobra o esta mal."""
    u = respuesta.split()
    colores = [COLOR_ERROR] * len(u)
    cmp = difflib.SequenceMatcher(None, [normalizar(t) for t in u], [normalizar(t) for t in correcta.split()], autojunk=False)
    for tag, i1, i2, _j1, _j2 in cmp.get_opcodes():
        if tag == "equal":
            colores[i1:i2] = [COLOR_SUCCESS] * (i2 - i1)
    return list(zip(u, colores))


def evaluar_pronunciacion(frase, reconocido, confianza):
    """
    Devuelve (porcentaje 0-100, [(palabra, color)]): verde = reconocida, amarilla = parecida, roja = no se oyo.
    porcentaje = confianza del Speech-to-Text x palabras acertadas (asi no premia decir otra cosa con seguridad).
    """
    esperadas = frase.split()
    e_n, r_n = [normalizar(t) for t in esperadas], normalizar(reconocido).split()
    colores = [COLOR_ERROR] * len(esperadas)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, e_n, r_n, autojunk=False).get_opcodes():
        if tag == "equal":
            colores[i1:i2] = [COLOR_SUCCESS] * (i2 - i1)
        elif tag == "replace":
            for i in range(i1, i2):
                parecido = max((difflib.SequenceMatcher(None, e_n[i], w).ratio() for w in r_n[j1:j2]), default=0)
                colores[i] = COLOR_AMBAR if parecido >= 0.7 else COLOR_ERROR
    peso = sum(1 if c == COLOR_SUCCESS else 0.5 if c == COLOR_AMBAR else 0 for c in colores) / max(1, len(colores))
    conf = 1.0 if confianza is None else max(0.0, min(1.0, confianza))
    return round(peso * conf * 100), list(zip(esperadas, colores))


class ErrorVoz(Exception):
    """mensaje: texto para el usuario. cuenta: si debe descontar un intento."""
    def __init__(self, mensaje, cuenta):
        super().__init__(mensaje)
        self.mensaje, self.cuenta = mensaje, cuenta


def escuchar():
    """Graba del microfono y devuelve (texto, confianza 0-1 o None). Lanza ErrorVoz si falla."""
    try:
        import speech_recognition as sr
    except ImportError:
        raise ErrorVoz("Install the microphone libraries: pip install SpeechRecognition pyaudio", False)
    try:
        reconocedor = sr.Recognizer()
        with sr.Microphone() as fuente:
            reconocedor.adjust_for_ambient_noise(fuente, duration=0.4)
            audio = reconocedor.listen(fuente, timeout=5, phrase_time_limit=10)
        resultado = reconocedor.recognize_google(audio, language="en-US", show_all=True)
    except sr.WaitTimeoutError:
        raise ErrorVoz("No speech was detected. Try speaking louder.", True)
    except sr.UnknownValueError:
        raise ErrorVoz("I could not understand you. Try again.", True)
    except sr.RequestError:
        raise ErrorVoz("Could not reach the speech service. Check your internet connection.", False)
    except (OSError, AttributeError) as error:
        print("Microphone error:", error)
        raise ErrorVoz("The microphone is not available. Check it and that pyaudio is installed.", False)
    except Exception as error:
        print("Speech error:", error)
        raise ErrorVoz("Could not recognize your voice. Try again.", True)
    alternativas = resultado.get("alternative", []) if isinstance(resultado, dict) else []
    if not alternativas or not alternativas[0].get("transcript"):
        raise ErrorVoz("I could not understand you. Try again.", True)
    return alternativas[0]["transcript"], alternativas[0].get("confidence")


# MODULO

class CommonPhrases:
    def __init__(self, app):
        self.app = app
        self.filas, self.campos, self.cols, self.ruta_csv = [], [], {}, None
        self.nivel, self.ronda, self.indice, self.puntos = None, [], 0, []
        self.img_ref = self.img_mascota = None

    def ruta(self, carpeta, nombre, exts):
        """Archivo por nombre (con o sin extension) dentro de <carpeta del programa>/<carpeta>/."""
        stem = os.path.splitext(str(nombre or "").strip())[0]
        for ext in exts if stem else ():
            r = os.path.join(self.app.carpeta_base, carpeta, stem + ext)
            if os.path.exists(r):
                return r
        return None

    def encontrar_csv(self):
        base = self.app.carpeta_base
        for nombre in ARCHIVOS_CSV:
            if os.path.isfile(os.path.join(base, nombre)):
                return os.path.join(base, nombre)
        ignorar = {"usuarios.csv", "verbos.csv", "oraciones.csv", "phrasal_verbs.csv"}
        for nombre in sorted(os.listdir(base)):
            if nombre.lower().endswith(".csv") and nombre.lower() not in ignorar:
                filas = leer_csv(os.path.join(base, nombre))
                claves = {clave_columna(k) for k in (filas[0] if filas else {})}
                if claves & ALIAS["frase"] and claves & ALIAS["nivel"]:
                    return os.path.join(base, nombre)
        return None

    def cargar(self):
        """Lee el CSV (con leer_csv). Devuelve cuantas filas se omitieron."""
        self.ruta_csv = self.encontrar_csv()
        if not self.ruta_csv:
            raise FileNotFoundError(
                "No CSV with the phrases was found in the project folder.\n"
                "Expected frases_comunes.csv with the columns: id, frase, traduccion, nivel, estado")
        raws = leer_csv(self.ruta_csv)
        self.campos = list(raws[0]) if raws else []
        self.cols = {}
        for canonico, alias in ALIAS.items():
            for h in self.campos:
                if clave_columna(h) in alias:
                    self.cols.setdefault(canonico, h)
        faltan = [c for c in ("frase", "traduccion", "nivel") if c not in self.cols]
        if faltan:
            raise ValueError(f"{os.path.basename(self.ruta_csv)} is missing the column(s): {', '.join(faltan)}")
        self.filas = []
        for raw in raws:
            d = {c: raw.get(h, "") for c, h in self.cols.items()}
            self.filas.append({"raw": raw, **d, "nivel": normalizar_nivel(d["nivel"]),
                               "estado": normalizar_estado(d.get("estado", ""))})
        return sum(1 for f in self.filas if not f["frase"] or not f["nivel"])

    @property
    def frases(self):
        return [f for f in self.filas if f["frase"] and f["nivel"]]

    def guardar_csv(self):
        """Escribe el CSV completo (todas las filas y columnas) con estado y puntaje nuevos."""
        self.cols.setdefault("estado", "estado")
        campos = self.campos + ([self.cols["estado"]] if self.cols["estado"] not in self.campos else [])
        for f in self.filas:
            f["raw"][self.cols["estado"]] = f["estado"]
            if "puntaje" in self.cols and "puntos_ult" in f:
                f["raw"][self.cols["puntaje"]] = f["puntos_ult"]
        try:
            escribir_csv(self.ruta_csv + ".tmp", campos, [f["raw"] for f in self.filas])
            os.replace(self.ruta_csv + ".tmp", self.ruta_csv)
        except OSError as error:
            messagebox.showerror("Could not save your progress",
                                 f"{error}\n\nIf the CSV is open in Excel, close it. The phrase states were not saved.")

    # --- NIVELES Y RONDAS ------
    def iniciar(self):
        """Punto de entrada: lo llama el menu principal."""
        try:
            omitidas = self.cargar()
        except (OSError, ValueError) as error:
            messagebox.showerror("Common Phrases", str(error))
            return
        if not self.frases:
            messagebox.showwarning("Common Phrases", "The CSV has no valid rows (a phrase and a level are required).")
            return
        if omitidas:
            messagebox.showwarning("Rows skipped", f"{omitidas} row(s) were skipped (empty phrase or unknown level).")
        self.menu_niveles()

    def pantalla(self, texto_boton, comando, titulo=""):
        """Limpia la pantalla y dibuja la barra azul superior. Devuelve el container."""
        self.app.limpiar_pantalla()
        c = self.app.container
        barra = ctk.CTkFrame(c, fg_color=COLOR_HEADER, height=50, corner_radius=0)
        barra.pack(fill="x")
        ctk.CTkButton(barra, text=texto_boton, command=comando, fg_color="transparent", width=120,
                      hover_color=COLOR_HEADER_HOVER, font=("Arial", 13, "bold")).pack(side="left", padx=15, pady=8)
        if titulo:
            ctk.CTkLabel(barra, text=titulo, text_color="white", font=("Arial", 15, "bold")).pack(side="left", padx=10)
        return c

    def menu_niveles(self):
        c = self.pantalla("<- Main Menu", self.app.flash_cards)
        ctk.CTkLabel(c, text="COMMON PHRASES", font=("Arial", 30, "bold"), text_color=COLOR_TEXT_MAIN).pack(pady=(40, 6))
        ctk.CTkLabel(c, text="Choose your level", font=("Arial", 19), text_color=COLOR_TEXT_MUTED).pack()
        ctk.CTkLabel(c, text="Each round has 5 phrases: first the ones you missed, then the new ones.",
                     font=("Arial", 14), text_color=COLOR_TEXT_MUTED).pack(pady=(4, 14))
        for nivel in NIVELES:
            del_nivel = [f for f in self.frases if f["nivel"] == nivel]
            dominadas = sum(f["estado"] == ESTADO_OK for f in del_nivel)
            texto = f"{NOMBRES_NIVEL[nivel].upper()}   |   " + (f"{dominadas}/{len(del_nivel)} mastered" if del_nivel else "no phrases yet")
            ctk.CTkButton(
                c, text=texto, command=lambda n=nivel: self.nueva_ronda(n), state="normal" if del_nivel else "disabled",
                fg_color=NIVEL_COLORES[nivel][0] if del_nivel else "#D1D5DB", hover_color=HOVER_NIVEL[nivel],
                text_color=COLOR_TEXT_MAIN if nivel == "intermedio" else "white", font=("Arial", 18, "bold"),
                width=420, height=62, corner_radius=15).pack(pady=10)

    def nueva_ronda(self, nivel):
        """5 frases del nivel: 1) Equivocada  2) No practicada  3) Dominada (repaso)."""
        self.nivel = nivel
        elegidas = []
        for estado in (ESTADO_MAL, ESTADO_NUEVA, ESTADO_OK):
            grupo = [f for f in self.frases if f["nivel"] == nivel and f["estado"] == estado]
            random.shuffle(grupo)
            elegidas += grupo
        self.ronda = elegidas[:FRASES_POR_RONDA]
        if not self.ronda:
            messagebox.showwarning("Common Phrases", "There are no phrases in this level.")
            return
        self.indice = 0
        self.puntos = [{"escucha": 0, "escritura": 0, "pron": 0} for _ in self.ronda]
        self.fase1()

    # ---- PIEZAS COMUNES ------
    def actual(self):
        return self.ronda[self.indice]

    def acumulado(self):
        return sum(sum(p.values()) for p in self.puntos)

    def salir_ronda(self):
        if messagebox.askyesno("Leave round", "Your progress in this round will be lost. Leave?"):
            self.menu_niveles()

    def base(self, fase, nombre_fase):
        """Barra superior, progreso y marcador. Devuelve el cuerpo; los botones van en self.barra_botones."""
        n = len(self.ronda)
        c = self.pantalla("<- Levels", self.salir_ronda, f"COMMON PHRASES  ·  {NOMBRES_NIVEL[self.nivel].upper()}")
        progreso = ctk.CTkProgressBar(c, width=420, height=14, corner_radius=7, fg_color=COLOR_GRIS, progress_color=COLOR_SUCCESS)
        progreso.pack(pady=(12, 2))
        progreso.set((self.indice * 4 + fase - 1) / (n * 4))
        ctk.CTkLabel(c, text=f"Phrase {self.indice + 1} of {n}   ·   Phase {fase}/4: {nombre_fase}",
                     font=("Arial", 14, "bold"), text_color=COLOR_HEADER).pack()
        self.lbl_score = ctk.CTkLabel(c, text="", font=("Arial", 26, "bold"), text_color=COLOR_SUCCESS)
        self.lbl_score.place(relx=1.0, x=-30, y=62, anchor="ne")
        self.sumar_a_marcador()
        self.barra_botones = ctk.CTkFrame(c, fg_color="transparent")
        self.barra_botones.pack(side="bottom", pady=(0, 14))
        cuerpo = ctk.CTkFrame(c, fg_color="transparent")
        cuerpo.pack(expand=True, fill="both", padx=40, pady=(2, 4))
        return cuerpo

    def boton(self, texto, comando, color=COLOR_HEADER, hover=COLOR_HEADER_HOVER, ancho=130, **extra):
        """Boton de la barra inferior."""
        b = ctk.CTkButton(self.barra_botones, text=texto, command=comando, width=ancho, height=44, fg_color=color,
                          hover_color=hover, font=("Arial", 14, "bold"), **extra)
        b.pack(side="left", padx=6)
        return b

    def mensaje(self, texto, color):
        self.lbl_msg.configure(text=texto, text_color=color)

    def sumar_a_marcador(self):
        self.lbl_score.configure(text=f"Score: {self.acumulado()} / {MAX_POR_FRASE * len(self.ronda)}")

    def info(self, base, usados, maximo):
        self.lbl_info.configure(text=f"{base}   ·   Attempts: {usados}/{maximo}")

    def imagen(self, parent):
        """Imagen de contexto (imagenes/<id>.png): siempre del mismo tamano, respetando proporcion."""
        f = self.actual()
        ruta = (self.ruta(CARPETA_IMAGENES, f.get("imagen"), EXT_IMAGEN) or self.ruta(CARPETA_IMAGENES, f.get("id"), EXT_IMAGEN)
                or self.ruta(CARPETA_IMAGENES, f.get("audio"), EXT_IMAGEN))
        marco = ctk.CTkFrame(parent, fg_color="white", corner_radius=16, border_width=2, border_color=COLOR_GRIS)
        marco.pack(pady=(0, 4))
        try:
            img = Image.open(ruta)
            esc = min(CP_IMG_TAM[0] / img.size[0], CP_IMG_TAM[1] / img.size[1])
            self.img_ref = ctk.CTkImage(light_image=img, dark_image=img,
                                        size=(max(1, int(img.size[0] * esc)), max(1, int(img.size[1] * esc))))
            ctk.CTkLabel(marco, image=self.img_ref, text="").pack(padx=8, pady=4)
        except Exception:
            ctk.CTkLabel(marco, text=f"[ no image: {CARPETA_IMAGENES}/{f.get('id') or '?'} ]", width=CP_IMG_TAM[0],
                         height=CP_IMG_TAM[1], text_color=COLOR_TEXT_MUTED).pack(padx=8, pady=4)

    def palabras(self, parent, pares, tam=26):
        """Palabras coloreadas [(texto, color)] con salto de linea automatico."""
        fila, usado = None, 0
        for texto, color in pares:
            ancho = len(texto) * tam * 0.62 + 18
            if fila is None or usado + ancho > CP_ANCHO_CAJA - 40:
                fila, usado = ctk.CTkFrame(parent, fg_color="transparent"), 0
                fila.pack(pady=1)
            ctk.CTkLabel(fila, text=texto, font=("Arial", tam, "bold"), text_color=color).pack(side="left", padx=5)
            usado += ancho

    def reproducir(self, silencioso=False):
        f = self.actual()
        ruta = self.ruta(CARPETA_AUDIOS, f.get("audio"), EXT_AUDIO) or self.ruta(CARPETA_AUDIOS, f.get("id"), EXT_AUDIO)
        if not ruta:
            texto = f"Audio not found: {CARPETA_AUDIOS}/{f.get('id') or f.get('audio') or '?'}.mp3"
            if silencioso:
                self.mensaje(texto, COLOR_ERROR)
            else:
                messagebox.showwarning("Audio not found", texto)
            return
        try:
            pygame.mixer.music.load(ruta)
            pygame.mixer.music.play()
        except pygame.error as error:
            messagebox.showerror("Audio Error", f"Could not play audio:\n{error}")

    def caja_blanca(self, parent, alto):
        """Caja blanca de ancho fijo (la misma en Listening y Pronunciation)."""
        caja = ctk.CTkFrame(parent, fg_color="white", border_width=2, border_color="#D1D5DB", corner_radius=15,
                            width=CP_ANCHO_CAJA, height=alto)
        caja.pack(pady=4)
        caja.pack_propagate(False)
        return caja

    # ---- FASE 1: DESCUBRIMIENTO ---------------------------------------------
    def fase1(self):
        cuerpo = self.base(1, "Discovery")
        f = self.actual()
        self.imagen(cuerpo)
        ctk.CTkLabel(cuerpo, text=f["traduccion"], font=("Arial", 26, "bold"), text_color=COLOR_HEADER,
                     wraplength=880).pack(pady=(6, 6))
        self.zona_revelar = ctk.CTkFrame(cuerpo, fg_color="transparent")
        self.zona_revelar.pack()
        self.lbl_ingles = ctk.CTkLabel(self.zona_revelar, text=f["frase"], font=("Arial", 30, "bold"),
                                       text_color=COLOR_SUCCESS, wraplength=880)
        self.fila_revelar = ctk.CTkFrame(self.zona_revelar, fg_color="transparent")
        self.fila_revelar.pack()
        ctk.CTkLabel(self.fila_revelar, text="➜", font=("Arial", 40, "bold"), text_color="#E5A800").pack(side="left", padx=(0, 10))
        ctk.CTkButton(self.fila_revelar, text="Tap to reveal the English phrase", command=self.revelar,
                      fg_color=COLOR_ACCENT_YELLOW, hover_color=COLOR_ACCENT_HOVER, text_color=COLOR_TEXT_MAIN,
                      font=("Arial", 20, "bold"), width=max(320, min(700, len(f["frase"]) * 20)), height=58,
                      corner_radius=14).pack(side="left")
        self.btn_next = self.boton("Next ->", self.fase2, ancho=170, state="disabled")

    def revelar(self):
        self.fila_revelar.pack_forget()
        self.lbl_ingles.pack(pady=4)
        self.btn_next.configure(state="normal")

    # ---- FASE 2: LISTENING  ----
    def fase2(self):
        cuerpo = self.base(2, "Listening")
        f = self.actual()
        self.imagen(cuerpo)
        self.intentos, self.terminado = 0, False
        self.elegidas, self.banco = [], f["frase"].split()
        random.shuffle(self.banco)

        self.lbl_info = ctk.CTkLabel(cuerpo, text="", font=("Arial", 16, "bold"), text_color=COLOR_TEXT_MAIN)
        self.lbl_info.pack()
        self.info_base = "Listen and rebuild the sentence"
        self.info(self.info_base, 0, INTENTOS_ESCUCHA)
        self.zona_elegidas = self.caja_blanca(cuerpo, 80)
        self.zona_banco = ctk.CTkFrame(cuerpo, fg_color="transparent")
        self.zona_banco.pack(pady=2)
        self.lbl_msg = ctk.CTkLabel(cuerpo, text="", font=("Arial", 15, "bold"), wraplength=860)
        self.lbl_msg.pack(pady=2)

        self.boton("🔊 Listen again", lambda: self.reproducir(), ancho=150)
        self.btn_check = self.boton("Check", self.comprobar_escucha, COLOR_SUCCESS, COLOR_SUCCESS_HOVER, 150)
        self.btn_next = self.boton("Next ->", self.fase3, ancho=150, state="disabled")
        self.dibujar_palabras()
        self.reproducir(silencioso=True)      # suena solo al entrar a la fase

    def dibujar_palabras(self):
        estilos = (
            (self.zona_elegidas, self.elegidas, self.quitar, dict(fg_color=COLOR_HEADER, hover_color=COLOR_HEADER_HOVER)),
            (self.zona_banco, self.banco, self.elegir, dict(fg_color="white", hover_color=COLOR_GRIS, text_color=COLOR_TEXT_MAIN,
                                                            border_width=1, border_color="#D1D5DB")),
        )
        for zona, lista, accion, estilo in estilos:
            for w in zona.winfo_children():
                w.destroy()
            fila, usado = None, 0
            for p in lista:
                ancho = max(70, len(p) * 13 + 30)
                if fila is None or usado + ancho + 10 > CP_ANCHO_CAJA - 40:
                    fila, usado = ctk.CTkFrame(zona, fg_color="transparent"), 0
                    fila.pack(pady=2)
                ctk.CTkButton(fila, text=p, width=ancho, height=42, corner_radius=12, font=("Arial", 16),
                              command=lambda p=p, a=accion: a(p), **estilo).pack(side="left", padx=4)
                usado += ancho + 10

    def elegir(self, palabra):
        if not self.terminado:
            self.banco.remove(palabra)
            self.elegidas.append(palabra)
            self.dibujar_palabras()

    def quitar(self, palabra):
        if not self.terminado:
            self.elegidas.remove(palabra)
            self.banco.append(palabra)
            self.dibujar_palabras()

    def comprobar_escucha(self):
        f = self.actual()
        if self.terminado:
            return
        if len(self.elegidas) != len(f["frase"].split()):
            self.mensaje("Use all the words first.", COLOR_ERROR)
            return
        self.intentos += 1
        self.info(self.info_base, self.intentos, INTENTOS_ESCUCHA)
        if normalizar(" ".join(self.elegidas)) == normalizar(f["frase"]):
            pts = puntos_escucha(self.intentos)
            self.terminar_escucha(pts, f"Correct!  +{pts} pts", COLOR_SUCCESS)
        elif self.intentos >= INTENTOS_ESCUCHA:
            self.terminar_escucha(0, f"The sentence was: {f['frase']}   (+0 pts)", COLOR_ERROR)
        else:
            self.mensaje("Not quite. Listen again and fix the order.", COLOR_ERROR)

    def terminar_escucha(self, pts, texto, color):
        self.terminado = True
        self.puntos[self.indice]["escucha"] = pts
        self.btn_check.configure(state="disabled", fg_color=COLOR_GRIS)
        self.btn_next.configure(state="normal")
        self.mensaje(texto, color)
        self.sumar_a_marcador()

    # ---- FASE 3: ESCRITURA  ------
    def fase3(self):
        cuerpo = self.base(3, "Writing")
        f = self.actual()
        self.imagen(cuerpo)
        self.terminado, self.huecos, self.entry = False, {}, None
        self.tokens = f["frase"].split()
        self.modo_huecos = f["nivel"] == "basico"
        ctk.CTkLabel(cuerpo, text=f["traduccion"], font=("Arial", 22, "bold"), text_color=COLOR_HEADER,
                     wraplength=880).pack(pady=(0, 4))
        zona = ctk.CTkFrame(cuerpo, fg_color="transparent")
        zona.pack(pady=2)
        if self.modo_huecos:
            self.crear_huecos(zona)
        else:
            self.entry = ctk.CTkEntry(zona, width=620, height=48, font=("Arial", 18), border_color=COLOR_GRIS,
                                      placeholder_text="Write the phrase in English...")
            self.entry.pack()
            self.entry.bind("<Return>", lambda e: self.comprobar_escritura())
            self.entry.focus_set()
        self.zona_feedback = ctk.CTkFrame(cuerpo, fg_color="transparent")
        self.zona_feedback.pack(pady=2)
        self.lbl_msg = ctk.CTkLabel(cuerpo, text="", font=("Arial", 15, "bold"), wraplength=860)
        self.lbl_msg.pack(pady=2)

        self.boton("🔊 Listen", lambda: self.reproducir())
        self.btn_check = self.boton("Check", self.comprobar_escritura, COLOR_SUCCESS, COLOR_SUCCESS_HOVER)
        self.btn_next = self.boton("Next ->", self.fase4, state="disabled")

    def crear_huecos(self, zona):
        """Frase con ~40% de las palabras como cuadros de texto (fill-in-the-blanks)."""
        candidatos = [i for i, t in enumerate(self.tokens) if len(normalizar(t)) >= 3] or list(range(len(self.tokens)))
        huecos = set(random.sample(candidatos, max(1, min(len(candidatos), round(len(self.tokens) * 0.4)))))
        fila, usado = None, 0
        for i, token in enumerate(self.tokens):
            ancho = max(80, len(token) * 14 + 24)
            if fila is None or usado + ancho + 10 > CP_ANCHO_CAJA:
                fila, usado = ctk.CTkFrame(zona, fg_color="transparent"), 0
                fila.pack(pady=3)
            if i in huecos:
                caja = ctk.CTkEntry(fila, width=ancho, height=44, font=("Arial", 20), justify="center", border_color=COLOR_HEADER)
                caja.pack(side="left", padx=5)
                caja.bind("<Return>", lambda e: self.comprobar_escritura())
                self.huecos[i] = caja
            else:
                ctk.CTkLabel(fila, text=token, font=("Arial", 24, "bold"), text_color=COLOR_TEXT_MAIN).pack(side="left", padx=7)
            usado += ancho + 10

    def comprobar_escritura(self):
        if self.terminado:
            return
        f = self.actual()
        if self.modo_huecos:
            if not any(c.get().strip() for c in self.huecos.values()):
                self.mensaje("Fill in the blanks first.", COLOR_ERROR)
                return
            respuesta = " ".join(self.huecos[i].get().strip() if i in self.huecos else t for i, t in enumerate(self.tokens))
        else:
            respuesta = self.entry.get().strip()
            if not normalizar(respuesta):
                self.mensaje("Write the phrase first.", COLOR_ERROR)
                return
        pts = puntos_escritura(respuesta, f["frase"])
        d = levenshtein(normalizar(respuesta), normalizar(f["frase"]))
        self.terminado = True
        self.puntos[self.indice]["escritura"] = pts
        for caja in list(self.huecos.values()) + ([self.entry] if self.entry else []):
            caja.configure(state="disabled")
        self.btn_check.configure(state="disabled", fg_color=COLOR_GRIS)
        self.btn_next.configure(state="normal")

        self.palabras(self.zona_feedback, colorear_escritura(respuesta, f["frase"]), tam=22)
        if d > 0:
            ctk.CTkLabel(self.zona_feedback, text="Correct phrase:", font=("Arial", 13), text_color=COLOR_TEXT_MUTED).pack()
            self.palabras(self.zona_feedback, [(t, COLOR_SUCCESS) for t in f["frase"].split()], tam=22)
        self.mensaje(*(("Perfect!", COLOR_SUCCESS), ("Almost! Just one character off.", COLOR_AMBAR),
                       ("Not quite.", COLOR_ERROR))[min(d, 2)])
        self.lbl_msg.configure(text=f"{self.lbl_msg.cget('text')}  +{pts} pts")
        self.sumar_a_marcador()

    # ---- FASE 4: PRONUNCIACION (shadowing) -----
    def fase4(self):
        cuerpo = self.base(4, "Pronunciation")
        f = self.actual()
        self.imagen(cuerpo)
        self.intentos, self.terminado, self.mejor_pct, self.mejor_pts = 0, False, -1, 0
        self.lbl_info = ctk.CTkLabel(cuerpo, text="", font=("Arial", 15), text_color=COLOR_TEXT_MUTED)
        self.lbl_info.pack()
        self.info_base = "Listen, then say the phrase out loud"
        self.info(self.info_base, 0, INTENTOS_VOZ)
        self.zona_frase = self.caja_blanca(cuerpo, 96)
        self.pintar_frase([(t, COLOR_TEXT_MAIN) for t in f["frase"].split()])
        self.lbl_msg = ctk.CTkLabel(cuerpo, text="", font=("Arial", 15, "bold"), wraplength=860)
        self.lbl_msg.pack(pady=2)
        ctk.CTkButton(cuerpo, text="Skip this step (0 pts)", command=self.omitir_voz, width=170, height=24,
                      fg_color="transparent", hover_color=COLOR_GRIS, text_color=COLOR_TEXT_MUTED,
                      font=("Arial", 12, "underline")).pack()

        self.boton("🔊 Listen", lambda: self.reproducir())
        self.btn_grabar = self.boton("🎤 Record", self.grabar, COLOR_ACCENT_YELLOW, COLOR_ACCENT_HOVER, text_color=COLOR_TEXT_MAIN)
        self.btn_next = self.boton("Finish" if self.indice == len(self.ronda) - 1 else "Next ->", self.siguiente, state="disabled")
        self.reproducir(silencioso=True)

    def pintar_frase(self, pares):
        for w in self.zona_frase.winfo_children():
            w.destroy()
        interior = ctk.CTkFrame(self.zona_frase, fg_color="transparent")
        interior.pack(expand=True)
        self.palabras(interior, pares, tam=28)

    def grabar(self):
        if self.terminado:
            return
        try:
            pygame.mixer.music.stop()      # que el audio modelo no entre al microfono
        except Exception:
            pass
        self.mensaje("🎤 Listening... say the phrase now.", COLOR_HEADER)
        self.app.update_idletasks()
        try:
            texto, confianza = escuchar()
        except ErrorVoz as error:
            if error.cuenta:
                self.contar_intento_voz(error.mensaje)
            else:
                self.mensaje(error.mensaje, COLOR_ERROR)
            return
        pct, pares = evaluar_pronunciacion(self.actual()["frase"], texto, confianza)
        pts = puntos_pronunciacion(pct)
        self.intentos += 1
        self.info(self.info_base, self.intentos, INTENTOS_VOZ)
        self.pintar_frase(pares)
        if pct > self.mejor_pct:
            self.mejor_pct, self.mejor_pts = pct, pts
        color = COLOR_SUCCESS if pts == PUNTOS_VOZ[0] else COLOR_AMBAR if pts == PUNTOS_VOZ[1] else COLOR_ERROR
        resumen = f"Pronunciation: {pct}%  ·  +{pts} pts"
        if pct >= UMBRAL_VERDE or self.intentos >= INTENTOS_VOZ:
            self.terminar_voz(resumen + (f"  (best: +{self.mejor_pts})" if self.mejor_pts != pts else ""), color)
        else:
            self.mensaje(resumen + f"  —  try again ({INTENTOS_VOZ - self.intentos} left)", color)

    def contar_intento_voz(self, mensaje):
        self.intentos += 1
        self.info(self.info_base, self.intentos, INTENTOS_VOZ)
        if self.intentos >= INTENTOS_VOZ:
            self.terminar_voz(mensaje + f"  Attempts used. Points for this step: +{max(0, self.mejor_pts)}", COLOR_ERROR)
        else:
            self.mensaje(mensaje + f"  ({INTENTOS_VOZ - self.intentos} left)", COLOR_ERROR)

    def terminar_voz(self, texto, color):
        self.terminado = True
        self.puntos[self.indice]["pron"] = max(0, self.mejor_pts)
        self.btn_grabar.configure(state="disabled", fg_color=COLOR_GRIS)
        self.btn_next.configure(state="normal")
        self.mensaje(texto, color)
        self.sumar_a_marcador()

    def omitir_voz(self):
        if not self.terminado:
            self.terminar_voz("Step skipped.", COLOR_TEXT_MUTED)

    def siguiente(self):
        if not self.terminado:
            return
        if self.indice + 1 < len(self.ronda):
            self.indice += 1
            self.fase1()
        else:
            self.resultados()

    # ---- RESULTADOS Y BUCLE DE JUEGO -----------------------------------------
    def resultados(self):
        n = len(self.ronda)
        nota = round(self.acumulado() / (MAX_POR_FRASE * n) * 100)
        # Actualizar la base de datos: >= 14/20 -> Dominada, si no -> Equivocada
        for frase, pts in zip(self.ronda, self.puntos):
            frase["puntos_ult"] = sum(pts.values())
            frase["estado"] = ESTADO_OK if frase["puntos_ult"] >= UMBRAL_DOMINADA else ESTADO_MAL
        self.guardar_csv()

        c = self.pantalla("<- Main Menu", self.app.flash_cards)
        if nota >= 80:
            texto, color = f"Congratulations! You scored {nota}/100!", COLOR_SUCCESS
        elif nota >= 50:
            texto, color = f"Well done! You scored {nota}/100.", COLOR_HEADER
        else:
            texto, color = f"Keep practicing! You scored {nota}/100.", COLOR_ERROR
        cuerpo = ctk.CTkFrame(c, fg_color="transparent")
        cuerpo.pack(expand=True)
        izq = ctk.CTkFrame(cuerpo, fg_color="transparent")
        izq.pack(side="left", padx=30)
        burbuja = ctk.CTkFrame(izq, fg_color="white", corner_radius=20, border_width=3, border_color=COLOR_GRIS)
        burbuja.pack()
        ctk.CTkLabel(burbuja, text=texto, font=("Arial", 26, "bold"), text_color=color, wraplength=440).pack(padx=28, pady=22)
        ctk.CTkLabel(izq, text="▼", font=("Arial", 22), text_color=COLOR_GRIS).pack()
        self.img_mascota = self.app.cargar_mascota()          # Tilcayo (la misma del resto del programa)
        if self.img_mascota:
            ctk.CTkLabel(izq, image=self.img_mascota, text="").pack()

        der = ctk.CTkFrame(cuerpo, fg_color="white", corner_radius=20, border_width=2, border_color=COLOR_GRIS)
        der.pack(side="left", padx=30)
        ctk.CTkLabel(der, text="Round summary", font=("Arial", 18, "bold"), text_color=COLOR_TEXT_MAIN).pack(padx=24, pady=(16, 8))
        for i, frase in enumerate(self.ronda, start=1):
            total, dominada = frase["puntos_ult"], frase["puntos_ult"] >= UMBRAL_DOMINADA
            fila = ctk.CTkFrame(der, fg_color="transparent")
            fila.pack(fill="x", padx=24, pady=3)
            corto = frase["frase"] if len(frase["frase"]) <= 34 else frase["frase"][:31] + "..."
            ctk.CTkLabel(fila, text=f"{i}. {corto}", font=("Arial", 14), text_color=COLOR_TEXT_MAIN, anchor="w", width=260).pack(side="left")
            ctk.CTkLabel(fila, text=f"{total}/{MAX_POR_FRASE}", font=("Arial", 14, "bold"), text_color=COLOR_TEXT_MAIN, width=50).pack(side="left")
            ctk.CTkLabel(fila, text="Mastered ✓" if dominada else "To review ↻", width=100, font=("Arial", 13, "bold"),
                         text_color=COLOR_SUCCESS if dominada else COLOR_ERROR).pack(side="left")
        ctk.CTkLabel(der, text="", height=8).pack()

        acciones = ctk.CTkFrame(c, fg_color="transparent")
        acciones.pack(pady=(0, 36))
        ctk.CTkButton(acciones, text=f"Keep practicing in {NOMBRES_NIVEL[self.nivel]}", command=lambda: self.nueva_ronda(self.nivel),
                      width=300, height=50, fg_color=COLOR_SUCCESS, hover_color=COLOR_SUCCESS_HOVER,
                      font=("Arial", 16, "bold")).pack(side="left", padx=10)
        ctk.CTkButton(acciones, text="Exit / Change level", command=self.menu_niveles, width=240, height=50,
                      fg_color=COLOR_HEADER, hover_color=COLOR_HEADER_HOVER, font=("Arial", 16, "bold")).pack(side="left", padx=10)

