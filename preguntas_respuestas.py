
import csv
import difflib
import json
import os
import random
import re
import unicodedata
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image

try:                                 
    import pygame
except ImportError:                   
    pygame = None

CARPETA_AUDIOS = "audios_preguntas"
ARCHIVO_PROGRESO = "progreso_preguntas.json"

# ---- Puntaje (cada pregunta vale hasta MAX_POR_PREGUNTA) ----
PUNTOS_ORDEN = (3, 2, 1)          # 1er, 2do y 3er intento al contestar/ordenar
PUNTOS_VOZ = (7, 4, 0)            # verde, amarillo, rojo
UMBRAL_VERDE, UMBRAL_AMARILLO = 85, 60     # % de pronunciación
MAX_POR_PREGUNTA = PUNTOS_ORDEN[0] + PUNTOS_VOZ[0]     # 10
UMBRAL_DOMINADA = 7               # puntos (de 10) para considerar la pregunta "Dominada"
ESTADO_NUEVA, ESTADO_OK, ESTADO_MAL = "No practicada", "Dominada", "Equivocada"

# ---- Audio ----
AUDIO_AL_ENTRAR = True            # la pregunta suena sola al aparecer
AUDIO_ANTES_DE_ACERTAR = True     # False = en los niveles 2 y 3 el audio se bloquea hasta ordenar bien

# Colores por defecto (programa_1.py manda los suyos para que todo cambie junto)
TEMA_POR_DEFECTO = {
    "fondo": "#062C3F", "barra": "#024A6B", "barra_hover": "#466777",
    "verde": "#58CC02", "verde_hover": "#46A302",
    "azul": "#024A6B", "azul_hover": "#466777",
    "amarillo": "#FFC800", "amarillo_hover": "#E5B200",
    "rojo": "#FF4B4B", "ambar": "#E0A100",
    "texto": "#F1F7FF", "texto_suave": "#8FB3D9", "texto_oscuro": "#4B4B4B",
    "tarjeta": "#12294A", "borde": "#25456F",
}

NOMBRES_NIVEL = {"1": "BASIC", "2": "MEDIUM", "3": "ADVANCED"}
DESCRIPCION_NIVEL = {
    "1": "Choose the right answer, then say ONLY the question",
    "2": "Put the question in order, then repeat EVERYTHING (question + answer)",
    "3": "Put the question in order, then repeat EVERYTHING (question + answer)",
}
EQUIVALENCIAS_NIVEL = {
    "1": "1", "basico": "1", "basic": "1", "facil": "1", "easy": "1",
    "2": "2", "intermedio": "2", "medio": "2", "intermediate": "2", "medium": "2",
    "3": "3", "avanzado": "3", "advanced": "3", "dificil": "3", "hard": "3",
}


CONTRACCIONES = {
    "i'm": "i am", "you're": "you are", "he's": "he is", "she's": "she is", "it's": "it is",
    "we're": "we are", "they're": "they are", "don't": "do not", "doesn't": "does not",
    "didn't": "did not", "isn't": "is not", "aren't": "are not", "can't": "cannot",
    "won't": "will not", "i'll": "i will", "i've": "i have", "what's": "what is",
    "where's": "where is", "who's": "who is", "that's": "that is", "there's": "there is",
}
NUMEROS = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five",
           "6": "six", "7": "seven", "8": "eight", "9": "nine", "10": "ten"}


def normalizar(texto):
    """Minúsculas, sin puntuación, contracciones expandidas y números 0-10 en palabras."""
    t = str(texto or "").lower().replace("’", "'")
    t = re.sub(r"[^\w\s']", " ", t)
    palabras = []
    for p in t.split():
        p = CONTRACCIONES.get(p, p)
        palabras.extend(NUMEROS.get(x, x) for x in p.split())
    return " ".join(palabras)


def _nivel(valor):
    v = unicodedata.normalize("NFD", str(valor or "")).encode("ascii", "ignore").decode().strip().lower()
    return EQUIVALENCIAS_NIVEL.get(v, "")


def evaluar_pronunciacion(frase, reconocido, confianza):
    """
    Devuelve (porcentaje 0-100, [(palabra, nivel)]) con nivel 2 = bien, 1 = parecida, 0 = no se oyó.
    porcentaje = palabras acertadas x confianza del reconocimiento (así no premia decir otra cosa con seguridad).
    """
    esperadas = frase.split()
    partes, dueno = [], []
    for i, palabra in enumerate(esperadas):
        for p in normalizar(palabra).split():
            partes.append(p)
            dueno.append(i)
    dicho = normalizar(reconocido).split()
    estado = [0] * len(partes)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, partes, dicho, autojunk=False).get_opcodes():
        if tag == "equal":
            for k in range(i1, i2):
                estado[k] = 2
        elif tag == "replace":
            for k in range(i1, i2):
                parecido = max((difflib.SequenceMatcher(None, partes[k], w).ratio() for w in dicho[j1:j2]), default=0)
                estado[k] = 1 if parecido >= 0.7 else 0
    por_palabra = [2] * len(esperadas)              # palabras sin letras (signos) cuentan como bien
    for k, i in enumerate(dueno):
        por_palabra[i] = min(por_palabra[i], estado[k])
    peso = sum(1 if e == 2 else 0.5 if e == 1 else 0 for e in por_palabra) / max(1, len(por_palabra))
    conf = 1.0 if confianza is None else max(0.0, min(1.0, float(confianza)))
    return round(peso * conf * 100), list(zip(esperadas, por_palabra))


def puntos_pronunciacion(pct):
    return PUNTOS_VOZ[0] if pct >= UMBRAL_VERDE else PUNTOS_VOZ[1] if pct >= UMBRAL_AMARILLO else PUNTOS_VOZ[2]


class ModuloPreguntas:
    PREGUNTAS_POR_NIVEL = 10
    INTENTOS_ORDEN = 3      # intentos para elegir la opción / ordenar las palabras
    INTENTOS_VOZ = 5        # intentos para decirlo con el micrófono
    OPCIONES_NIVEL1 = 2     # opciones de respuesta en el nivel 1 (la correcta + las demás son falsas). Pon 4 para volver a 4.
    # La imagen se agranda sola según el alto de la ventana: ocupa lo que sobra
    # después de poner el resto de la pantalla (estos números son el espacio que ocupa lo demás).
    ESPACIO_OTROS_N1 = 400
    ESPACIO_OTROS_N23 = 450

    def __init__(self, app, tema=None, al_guardar=None, archivo="preguntas.csv"):
        """
        app         : la ventana principal (AppPrincipal). Se usan app.container,
                      app.limpiar_pantalla(), app.flash_cards() y app.carpeta_base.
        tema        : diccionario de colores (ver TEMA_POR_DEFECTO).
        al_guardar  : función(total) que se llama al terminar un nivel con el puntaje total.
        """
        self.app = app
        self.t = {**TEMA_POR_DEFECTO, **(tema or {})}
        self.al_guardar = al_guardar
        self.archivo = archivo

        # Se conservan mientras la aplicación siga abierta (igual que Sentences)
        self.mejores = {"1": 0, "2": 0, "3": 0}
        self.nivel_max = 1

        self.todas = []
        self.maximos = {"1": 0, "2": 0, "3": 0}
        self.imagenes = {}          # guarda las imágenes para que Python no las borre
        self.nivel = "1"
        self.preguntas = []
        self.indice = 0
        self.puntos = 0
        self.resumen = []           # una entrada por pregunta del nivel actual
        self.estados = {}           # "nivel|pregunta" -> {"estado": ..., "puntos": ...}
        self.lbl_img = None
        self.alto_img = 0
        self.ronda_guardada = None  # ronda a medias (se retoma al volver a entrar al nivel)

    # ------------------------------------------------------------------ DATOS

    def abrir(self):
        if self._cargar():
            self._cargar_progreso()
            self.mostrar_niveles()

    # ---- progreso guardado por usuario ----

    def _usuario(self):
        return str(getattr(self.app, "correo", "") or "").strip().lower()

    def _ruta_progreso(self):
        return os.path.join(self.app.carpeta_base, ARCHIVO_PROGRESO)

    def _leer_json(self):
        try:
            with open(self._ruta_progreso(), "r", encoding="utf-8") as f:
                datos = json.load(f)
            return datos if isinstance(datos, dict) else {}
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _entero(valor, defecto=0):
        try:
            return int(valor)
        except (TypeError, ValueError):
            return defecto

    def _cargar_progreso(self):
        mio = self._leer_json().get(self._usuario(), {})
        if not isinstance(mio, dict):
            mio = {}
        self.nivel_max = min(3, max(1, self._entero(mio.get("nivel_max"), 1)))
        guardados = mio.get("mejores", {}) if isinstance(mio.get("mejores"), dict) else {}
        self.mejores = {n: max(0, self._entero(guardados.get(n), 0)) for n in ("1", "2", "3")}
        estados = mio.get("preguntas", {})
        self.estados = estados if isinstance(estados, dict) else {}
        ronda = mio.get("ronda")
        self.ronda_guardada = ronda if isinstance(ronda, dict) else None

    def _guardar_progreso(self):
        usuario = self._usuario()
        if not usuario:
            return
        datos = self._leer_json()
        datos[usuario] = {"nivel_max": self.nivel_max, "mejores": self.mejores, "preguntas": self.estados,
                          "ronda": self.ronda_guardada}
        try:
            ruta = self._ruta_progreso()
            with open(ruta + ".tmp", "w", encoding="utf-8") as f:
                json.dump(datos, f, ensure_ascii=False, indent=1)
            os.replace(ruta + ".tmp", ruta)
        except OSError as error:
            print("Could not save the questions progress:", error)

    @staticmethod
    def _clave(q):
        return f"{q['nivel']}|{q['pregunta']}|{q['respuesta']}"      # hay preguntas con el mismo texto

    def _estado(self, q):
        e = self.estados.get(self._clave(q), {})
        v = e.get("estado") if isinstance(e, dict) else None
        return v if v in (ESTADO_OK, ESTADO_MAL) else ESTADO_NUEVA

    def _cargar(self):
        ruta = os.path.join(self.app.carpeta_base, self.archivo)
        todas, avisos = [], []
        try:
            with open(ruta, "r", encoding="utf-8-sig", newline="") as f:
                for n, fila in enumerate(csv.DictReader(f), start=2):
                    fila = {(k or "").strip().lower(): (v or "").strip()
                            for k, v in fila.items() if k and not isinstance(v, list)}
                    if not any(fila.values()):
                        continue                      # línea vacía
                    nivel = _nivel(fila.get("nivel"))
                    pregunta, respuesta = fila.get("pregunta", ""), fila.get("respuesta", "")
                    if not nivel or not pregunta or not respuesta:
                        avisos.append(f"Row {n}: it needs nivel, pregunta and respuesta.")
                        continue
                    falsas = [fila[k] for k in ("falsa_1", "falsa_2", "falsa_3")
                              if fila.get(k) and fila[k] != respuesta]
                    if nivel == "1" and not falsas:
                        avisos.append(f"Row {n}: level 1 needs at least one wrong option (falsa_1).")
                        continue
                    todas.append({
                        "nivel": nivel, "pregunta": pregunta, "respuesta": respuesta,
                        "falsas": falsas, "imagen": fila.get("imagen", ""),
                        "trad_pregunta": fila.get("trad_pregunta", ""),
                        "trad_respuesta": fila.get("trad_respuesta", ""),
                        "audio": fila.get("audio", ""),
                        "audio_respuesta": fila.get("audio_respuesta", ""),
                    })
        except (OSError, csv.Error) as error:
            messagebox.showerror("Error", f"Could not read {self.archivo}:\n{error}")
            return False

        if avisos:
            messagebox.showwarning(
                "Some questions were ignored",
                "\n".join(avisos[:6]) + ("\n..." if len(avisos) > 6 else "")
            )
        if not todas:
            messagebox.showwarning("No questions", f"{self.archivo} does not contain valid questions.")
            return False

        self.todas = todas
        for n in NOMBRES_NIVEL:
            cuantas = sum(1 for q in todas if q["nivel"] == n)
            self.maximos[n] = min(self.PREGUNTAS_POR_NIVEL, cuantas) * MAX_POR_PREGUNTA
        return True

    def _total(self):
        return sum(self.mejores.values())

    def _total_maximo(self):
        return sum(self.maximos.values())

    # -------------------------------------------------------------- PANTALLAS

    def _barra_superior(self, texto_volver, comando_volver):
        t = self.t
        barra = ctk.CTkFrame(self.app.container, fg_color=t["barra"], corner_radius=0)
        barra.pack(fill="x")
        ctk.CTkButton(
            barra, text=texto_volver, command=comando_volver,
            fg_color="transparent", hover_color=t["barra_hover"]
        ).pack(side="left", padx=15, pady=10)
        etiqueta = ctk.CTkLabel(barra, text="", text_color="white", font=("Arial", 15, "bold"))
        etiqueta.pack(side="right", padx=20, pady=10)
        return etiqueta

    # ---- selector de niveles ----

    def mostrar_niveles(self):
        app, t = self.app, self.t
        self._parar_audio()
        app.limpiar_pantalla()
        c = app.container

        lbl = self._barra_superior("<- Main Menu", app.flash_cards)
        lbl.configure(text=f"Overall Score: {self._total()} / {self._total_maximo()}")

        ctk.CTkLabel(c, text="QUESTIONS AND ANSWERS", font=("Arial", 30, "bold"),
                     text_color=t["texto"]).pack(pady=(40, 6))
        ctk.CTkLabel(c, text="Choose your level", font=("Arial", 19),
                     text_color=t["texto_suave"]).pack(pady=(0, 14))

        # Mismos botones que Common Phrases: 420 x 62, esquinas 15, verde / amarillo / rojo
        niveles = [("1", t["verde"], t["verde_hover"], "white"),
                   ("2", t["amarillo"], t["amarillo_hover"], t["texto_oscuro"]),
                   ("3", t["rojo"], "#E03C3C", "white")]
        for n, color, hover, color_texto in niveles:
            hay = self.maximos[n] > 0
            desbloqueado = int(n) <= self.nivel_max and hay
            del_nivel = [q for q in self.todas if q["nivel"] == n]
            if not hay:
                texto = f"{NOMBRES_NIVEL[n]}   |   no questions yet"
            elif desbloqueado:
                dominadas = sum(self._estado(q) == ESTADO_OK for q in del_nivel)
                texto = f"{NOMBRES_NIVEL[n]}   |   {dominadas}/{len(del_nivel)} mastered"
                if self.ronda_guardada and str(self.ronda_guardada.get("nivel")) == n:
                    texto += "   ·   in progress"
            else:
                texto = f"{NOMBRES_NIVEL[n]}   |   🔒 Locked"
            ctk.CTkButton(
                c, text=texto, command=lambda x=n: self.iniciar_nivel(x),
                state="normal" if desbloqueado else "disabled",
                fg_color=color if desbloqueado else "#D1D5DB",
                hover_color=hover, text_color=color_texto, text_color_disabled="#9CA3AF",
                font=("Arial", 18, "bold"), width=420, height=62, corner_radius=15
            ).pack(pady=10)

    # ---- empezar un nivel ----

    def iniciar_nivel(self, nivel):
        pool = [q for q in self.todas if q["nivel"] == nivel]
        if not pool:
            messagebox.showwarning("No questions", f"There are no questions for level {nivel}.")
            return
        r = self.ronda_guardada
        if r and str(r.get("nivel")) == nivel and self._reanudar(r, pool):
            return
        self.nivel = nivel
        # Primero las equivocadas, luego las nuevas y al final las dominadas (al azar dentro de cada grupo)
        prioridad = {ESTADO_MAL: 0, ESTADO_NUEVA: 1, ESTADO_OK: 2}
        random.shuffle(pool)
        pool.sort(key=lambda q: prioridad[self._estado(q)])
        self.preguntas = pool[:self.PREGUNTAS_POR_NIVEL]
        self.indice = 0
        self.puntos = 0
        self.resumen = []
        self.mostrar_pregunta()

    def _reanudar(self, r, pool):
        """Si hay una ronda a medias de este nivel, pregunta si se quiere continuar. True = se retomó."""
        claves = r.get("claves") if isinstance(r.get("claves"), list) else []
        por_clave = {self._clave(q): q for q in pool}
        preguntas = [por_clave[k] for k in claves if k in por_clave]
        indice = self._entero(r.get("indice"))
        resumen = r.get("resumen") if isinstance(r.get("resumen"), list) else []
        if not preguntas or len(preguntas) != len(claves) or not 0 < indice < len(preguntas)                 or len(resumen) != indice:
            self.ronda_guardada = None               # datos que ya no sirven (el CSV cambió, etc.)
            self._guardar_progreso()
            return False
        puntos = sum(self._entero(x.get("pts")) for x in resumen if isinstance(x, dict))
        sigue = messagebox.askyesno(
            "Unfinished round",
            f"You left this level at question {indice + 1} of {len(preguntas)} "
            f"(score {puntos} / {len(preguntas) * MAX_POR_PREGUNTA}).\n\n"
            "Continue where you left off?\n(No = start a new round)")
        if not sigue:
            self.ronda_guardada = None
            self._guardar_progreso()
            return False
        self.nivel = r["nivel"]
        self.preguntas, self.indice, self.puntos = preguntas, indice, puntos
        self.resumen = [x for x in resumen if isinstance(x, dict)]
        self.mostrar_pregunta()
        return True

    # ---- una pregunta ----

    def mostrar_pregunta(self):
        app, t = self.app, self.t
        if self.indice >= len(self.preguntas):
            self.mostrar_resultado()
            return
        self._parar_audio()
        app.limpiar_pantalla()
        c = app.container
        q = self.preguntas[self.indice]
        self.q = q
        nivel = self.nivel

        # Estado de esta pregunta
        self.intentos_orden = 0
        self.intentos_voz = 0
        self.pts_orden = 0
        self.pts_voz = 0
        self.mejor_pct = -1
        self.resuelta = False
        self.fase = {"1": "opcion", "2": "orden", "3": "pregunta"}[nivel]
        self.elegidas, self.mezcladas = [], []

        self._barra_superior("<- Levels", self.mostrar_niveles)
        self.lbl_puntaje = ctk.CTkLabel(c, text="", font=("Arial", 26, "bold"), text_color=t["verde"])
        self.lbl_puntaje.place(relx=1.0, x=-30, y=62, anchor="ne")
        self._actualizar_puntaje()

        ctk.CTkLabel(
            c, text=f"{NOMBRES_NIVEL[nivel]}   ·   Question {self.indice + 1} of {len(self.preguntas)}",
            font=("Arial", 20, "bold"), text_color=t["texto"]
        ).pack(pady=(10, 0))
        barra = ctk.CTkProgressBar(c, width=420, height=10, corner_radius=5,
                                   fg_color=t["borde"], progress_color=t["verde"])
        barra.pack(pady=(4, 0))
        barra.set(self.indice / max(1, len(self.preguntas)))

        # --- Parte de abajo (se empaqueta primero para que los botones siempre se vean) ---
        pie = ctk.CTkFrame(c, fg_color="transparent")
        pie.pack(side="bottom", pady=(4, 14))
        self.btn_comprobar = None
        if nivel != "1":
            self.btn_comprobar = ctk.CTkButton(
                pie, text="Check Answer", command=self._comprobar, width=150, height=44,
                fg_color=t["verde"], hover_color=t["verde_hover"], text_color=t["texto_oscuro"],
                font=("Arial", 14, "bold"))
            self.btn_comprobar.pack(side="left", padx=4)

        self.btn_audio = None
        if q["audio"] or q["audio_respuesta"]:
            self.btn_audio = ctk.CTkButton(
                pie, text="🔊 Listen", command=self._boton_audio, width=140, height=44,
                state="disabled", fg_color=t["azul"], hover_color=t["azul_hover"], text_color="white",
                font=("Arial", 14, "bold"))
            self.btn_audio.pack(side="left", padx=4)

        self.btn_hablar = ctk.CTkButton(
            pie, text="🎤 Speak", command=self._hablar, width=140, height=44, state="disabled",
            fg_color=t["amarillo"], hover_color=t["amarillo_hover"], text_color=t["texto_oscuro"],
            font=("Arial", 14, "bold"))
        self.btn_hablar.pack(side="left", padx=4)
        self.btn_omitir = ctk.CTkButton(
            pie, text="Skip »", command=self._omitir, width=110, height=44,
            fg_color="transparent", border_width=2, border_color=t["texto_suave"],
            hover_color=t["tarjeta"], text_color=t["texto_suave"], font=("Arial", 14, "bold"))
        self.btn_omitir.pack(side="left", padx=4)
        self.btn_siguiente = ctk.CTkButton(
            pie, text="Next →", command=self._siguiente, width=130, height=44, state="disabled",
            fg_color=t["azul"], hover_color=t["azul_hover"], text_color="white",
            font=("Arial", 14, "bold"))
        self.btn_siguiente.pack(side="left", padx=4)

        self.lbl_trad = ctk.CTkLabel(c, text="", font=("Arial", 16, "bold"),
                                     text_color=t["verde"], wraplength=900)
        self.lbl_trad.pack(side="bottom", pady=(0, 2))
        self.lbl_mensaje = ctk.CTkLabel(c, text="", font=("Arial", 16, "bold"),
                                        text_color=t["texto"], wraplength=900)
        self.lbl_mensaje.pack(side="bottom", pady=(2, 2))
        self.lbl_estado = ctk.CTkLabel(c, text="", font=("Arial", 14), text_color=t["texto_suave"])
        self.lbl_estado.pack(side="bottom", pady=(2, 0))

        # --- Tarjeta con imagen grande y centrada + enunciado ---
        tarjeta = ctk.CTkFrame(c, fg_color=t["tarjeta"], corner_radius=20,
                               border_width=2, border_color=t["borde"])
        tarjeta.pack(fill="x", padx=40, pady=(8, 6))
        interior = ctk.CTkFrame(tarjeta, fg_color="transparent")
        interior.pack(padx=20, pady=10)

        self.lbl_img, self.alto_img = None, 0
        if q["imagen"]:
            tam = self._tam_imagen()
            self.alto_img = tam[1]
            img = self._imagen(q["imagen"], tam)
            if img is not None:
                marco = ctk.CTkFrame(interior, fg_color="white", corner_radius=16,
                                     border_width=2, border_color="#E2E8F0")
                marco.pack(pady=(0, 6))
                self.lbl_img = ctk.CTkLabel(marco, image=img, text="")
                self.lbl_img.pack(padx=8, pady=5)
            else:
                ctk.CTkLabel(interior, text=f"[ {q['imagen']} not found ]", font=("Arial", 12),
                             text_color=t["texto_suave"]).pack(pady=(0, 8))

        # self.lbl_instruccion = ctk.CTkLabel(interior, text="", font=("Arial", 14),
        #                                   text_color=t["texto_suave"], wraplength=900, justify="center")
        #self.lbl_instruccion.pack()
        self.lbl_enunciado = ctk.CTkLabel(interior, text="", font=("Arial", 24, "bold"),
                                          text_color=t["texto"], wraplength=900, justify="center")
        self.lbl_enunciado.pack(pady=(4, 0))
        # Indicación de lo que hay que hacer en este nivel (cambia al llegar a la parte de hablar)
        self.lbl_instruccion = ctk.CTkLabel(interior, text=self._texto_instruccion(), font=("Arial", 14, "bold"),
                                            text_color=t["amarillo"], wraplength=900, justify="center")
        self.lbl_instruccion.pack(before=self.lbl_enunciado)
        # Aquí aparece, al hablar, el texto esperado con las palabras pintadas (verde / ámbar / rojo)
        self.zona_voz = ctk.CTkFrame(interior, fg_color="transparent")

        # --- Botón de audio (solo aparece si la pregunta tiene audio en el CSV) ---
        #self.btn_audio = None
        #if q["audio"] or q["audio_respuesta"]:
        #    self.btn_audio = ctk.CTkButton(
        #       interior, text="🔊 Listen again", width=200, height=34, state="disabled",
        #       command=self._boton_audio,
        #        fg_color=t["azul"], hover_color=t["azul_hover"], text_color="white",
        #        font=("Arial", 13, "bold"))
        #    self.btn_audio.pack(pady=(8, 0))

        if nivel == "1":
            #self.lbl_instruccion.configure(text="Choose the correct answer")
            self.lbl_enunciado.configure(text=q["pregunta"])
            self._crear_opciones(c, q)
        else:
            # Para Nivel 2 y Nivel 3: muestra la respuesta y ordena la pregunta
            self.lbl_enunciado.configure(text=f"Answer:  {q['respuesta']}")

            # Recuadro único para ordenar la pregunta
            self.linea = ctk.CTkFrame(c, fg_color="white", border_width=2, border_color="#D1D5DB",
                                      corner_radius=15, height=75)
            self.linea.pack(fill="x", padx=40, pady=(4, 4))
            self.linea.pack_propagate(False)

            # Banco de palabras
            self.banco = ctk.CTkFrame(c, fg_color="transparent")
            self.banco.pack(fill="x", padx=36, pady=2)
            self._preparar_fichas(self._objetivo_orden())

        self._actualizar_estado()
        self.app.after(60, self._ajustar_imagen)
        if AUDIO_AL_ENTRAR and (q["audio"] or q["audio_respuesta"]):
            token = self._token_audio
            self.app.after(350, lambda: self._audio_inicial(q, token))

    # ---- nivel 1: opciones ----

    def _crear_opciones(self, c, q):
        t = self.t
        falsas = random.sample(q["falsas"], min(len(q["falsas"]), max(1, self.OPCIONES_NIVEL1 - 1)))
        opciones = [q["respuesta"]] + falsas
        random.shuffle(opciones)
        zona = ctk.CTkFrame(c, fg_color="transparent")
        zona.pack(pady=(8, 4))
        self.botones_opcion = []
        for i, texto in enumerate(opciones):
            b = ctk.CTkButton(
                zona, text=texto, width=430, height=56, corner_radius=14,
                fg_color="white", hover_color="#E2E8F0", text_color=t["texto_oscuro"],
                text_color_disabled=t["texto_oscuro"], border_width=1, border_color="#D1D5DB",
                font=("Arial", 16, "bold"), command=lambda i=i: self._elegir_opcion(i))
            b.grid(row=i // 2, column=i % 2, padx=8, pady=6)
            self.botones_opcion.append((b, texto))

    def _marcar_opcion(self, boton, color):
        boton.configure(fg_color=color, hover_color=color, text_color="white",
                        text_color_disabled="white", state="disabled")

    def _bloquear_opciones(self, mostrar_correcta=False):
        for b, texto in self.botones_opcion:
            if mostrar_correcta and texto == self.q["respuesta"]:
                self._marcar_opcion(b, self.t["verde"])
            elif b.cget("state") != "disabled":
                b.configure(state="disabled")

    def _limite_orden(self):
        if self.nivel == "1":
            return max(1, min(self.INTENTOS_ORDEN, len(self.botones_opcion) - 1))
        return self.INTENTOS_ORDEN

    def _elegir_opcion(self, i):
        if self.fase != "opcion" or self.resuelta:
            return
        boton, texto = self.botones_opcion[i]
        self.intentos_orden += 1
        if texto == self.q["respuesta"]:
            self._marcar_opcion(boton, self.t["verde"])
            self._bloquear_opciones()
            self._acierto()
        else:
            self._marcar_opcion(boton, self.t["rojo"])
            if self.intentos_orden >= self._limite_orden():
                self._fallo_total()
                self._bloquear_opciones(mostrar_correcta=True)
            else:
                self._mensaje("Not quite. Try again!", self.t["rojo"])
        self._actualizar_estado()

    # ---- niveles 2 y 3: fichas de palabras ----

    def _objetivo_orden(self):
        return self.q["pregunta"]

    def _preparar_fichas(self, texto):
        palabras = texto.split()
        fichas = [{"id": i, "texto": p} for i, p in enumerate(palabras)]
        for _ in range(8):                       # evita que salgan ya en orden
            random.shuffle(fichas)
            if [f["texto"] for f in fichas] != palabras or len(set(palabras)) < 2:
                break
        self.mezcladas, self.elegidas = fichas, []
        self._dibujar_fichas()

    def _dibujar_fichas(self):
        for w in self.linea.winfo_children():
            w.destroy()
        for w in self.banco.winfo_children():
            w.destroy()
        self.app.update_idletasks()
        ancho_total = max(600, self.app.winfo_width() - 150)
        self._flujo(self.linea, self.elegidas, ancho_total, self._quitar, elegida=True)
        self._flujo(self.banco, self.mezcladas, ancho_total, self._elegir, elegida=False)

    def _flujo(self, contenedor, fichas, ancho_total, comando, elegida):
        t = self.t
        fila, usado = None, 0
        for f in fichas:
            ancho = max(85, len(f["texto"]) * 9 + 30)
            if fila is None or usado + ancho + 8 > ancho_total:
                fila = ctk.CTkFrame(contenedor, fg_color="transparent")
                fila.pack(anchor="w", padx=4, pady=2)
                usado = 0
            if elegida:
                estilo = dict(fg_color=t["azul"], hover_color=t["azul_hover"], text_color="white")
            else:
                estilo = dict(fg_color="white", hover_color="#E2E8F0", text_color=t["texto_oscuro"],
                              border_width=1, border_color="#D1D5DB")
            ctk.CTkButton(fila, text=f["texto"], width=ancho, height=42, corner_radius=12,
                          command=lambda f=f: comando(f), **estilo).pack(side="left", padx=4)
            usado += ancho + 8

    def _elegir(self, ficha):
        if self.resuelta or self.fase not in ("orden", "pregunta", "respuesta"):
            return
        self.mezcladas.remove(ficha)
        self.elegidas.append(ficha)
        self._dibujar_fichas()

    def _quitar(self, ficha):
        if self.resuelta or self.fase not in ("orden", "pregunta", "respuesta"):
            return
        self.elegidas.remove(ficha)
        self.mezcladas.append(ficha)
        self._dibujar_fichas()

    def _comprobar(self):
        if self.resuelta or self.fase not in ("orden", "pregunta", "respuesta"):
            return
        objetivo = self._objetivo_orden()
        palabras_esperadas = objetivo.split()

        if len(self.elegidas) != len(palabras_esperadas):
            self._mensaje("Select all the words first!", self.t["rojo"])
            return

        self.intentos_orden += 1
        construido = " ".join(f["texto"] for f in self.elegidas)

        if construido.casefold() == objetivo.casefold():
            # Al acertar la pregunta, pasa a la fase de voz y audio
            self._acierto()
        elif self.intentos_orden >= self.INTENTOS_ORDEN:
            self._fallo_total()
        else:
            self._mensaje("Incorrect. Try again!", self.t["rojo"])
        self._actualizar_estado()

    # ---- resultado de la parte escrita/elegida ----

    def _mensaje(self, texto, color=None):
        self.lbl_mensaje.configure(text=texto, text_color=color or self.t["texto"])

    def _actualizar_estado(self):
        etiqueta = "Answer attempts" if self.nivel == "1" else "Ordering attempts"
        self.lbl_estado.configure(
            text=f"{etiqueta}: {self.intentos_orden}/{self._limite_orden()}"
                 f"     |     Speaking attempts: {self.intentos_voz}/{self.INTENTOS_VOZ}")
        self._actualizar_audio()

    def _actualizar_puntaje(self):
        self.lbl_puntaje.configure(text=f"Score: {self.puntos} / {len(self.preguntas) * MAX_POR_PREGUNTA}")

    def _mostrar_traduccion(self):
        q = self.q
        texto = "  →  ".join(x for x in (q["trad_pregunta"], q["trad_respuesta"]) if x)
        self.lbl_trad.configure(text=texto)

    def _acierto(self):
        self.pts_orden = PUNTOS_ORDEN[min(max(self.intentos_orden, 1), len(PUNTOS_ORDEN)) - 1]
        self.fase = "voz"
        self.btn_hablar.configure(state="normal")
        if self.btn_comprobar:
            self.btn_comprobar.configure(state="disabled")
        frase = "the question" if self.nivel == "1" else "the question and the answer"
        self._mensaje(f"Correct! +{self.pts_orden} pts.  Now say {frase} out loud.", self.t["verde"])
        self._mostrar_traduccion()
        self._mostrar_texto_voz()
        self.lbl_instruccion.configure(text=self._texto_instruccion_voz())
        self.app.after(60, self._ajustar_imagen)          # por si el texto nuevo ocupa más espacio
        self._reproducir(["audio", "audio_respuesta"])     # pregunta y respuesta de corrido

    def _revelar(self):
        q = self.q
        if self.nivel == "1":
            return f"The correct answer: {q['respuesta']}"
        if self.nivel == "2":
            return f"The correct question: {q['pregunta']}"
        if self.fase == "pregunta":
            return f"The correct question: {q['pregunta']}  /  {q['respuesta']}"
        return f"The correct answer: {q['respuesta']}"

    def _fallo_total(self):
        revelado = self._revelar()
        self._terminar_pregunta()
        self._cerrar_pregunta("Missed")
        self._mensaje(f"{revelado}.  +0 pts.", self.t["rojo"])
        self._mostrar_traduccion()

    def _terminar_pregunta(self):
        self.resuelta = True
        self.fase = "fin"
        self.btn_hablar.configure(state="disabled")
        self.btn_omitir.configure(state="disabled")
        if self.btn_comprobar:
            self.btn_comprobar.configure(state="disabled")
        self.btn_siguiente.configure(state="normal")

    def _cerrar_pregunta(self, motivo=""):
        """Suma los puntos de la pregunta, la marca Dominada/Equivocada y guarda el progreso."""
        q = self.q
        total = self.pts_orden + self.pts_voz
        self.puntos += total
        self.mejores[self.nivel] = max(self.mejores[self.nivel], self.puntos)
        self.resumen.append({"pregunta": q["pregunta"], "respuesta": q["respuesta"],
                             "pts": total, "motivo": motivo})
        self.estados[self._clave(q)] = {"estado": ESTADO_OK if total >= UMBRAL_DOMINADA else ESTADO_MAL,
                                        "puntos": total}
        self._actualizar_puntaje()
        # Ronda a medias: si sales ahora, al volver puedes seguir desde la siguiente pregunta
        if self.indice + 1 < len(self.preguntas):
            self.ronda_guardada = {"nivel": self.nivel, "indice": self.indice + 1, "puntos": self.puntos,
                                   "claves": [self._clave(x) for x in self.preguntas],
                                   "resumen": self.resumen}
        else:
            self.ronda_guardada = None
        self._guardar_progreso()

    # ---- audio ----

    def _audio_disponible(self):
        """¿Se puede usar ya el botón de audio?"""
        if AUDIO_ANTES_DE_ACERTAR or self.fase in ("voz", "fin") or getattr(self, "resuelta", False):
            return True
        return self.nivel == "1"                   # (con el bloqueo activado, en 2 y 3 solo tras ordenar bien)

    def _actualizar_audio(self):
        boton = getattr(self, "btn_audio", None)
        if boton is None:
            return
        listo = self.fase in ("voz", "fin") or getattr(self, "resuelta", False)
        boton.configure(state="normal" if self._audio_disponible() else "disabled",
                        text="🔊 Listen again" if listo else "🔊 Listen")

    def _boton_audio(self):
        listo = self.fase in ("voz", "fin") or self.resuelta
        self._reproducir(["audio", "audio_respuesta"] if listo else ["audio"])

    def _audio_inicial(self, q, token):
        """La pregunta suena sola al aparecer (si no cambió de pantalla ni de pregunta)."""
        if q is self.q and token == self._token_audio and not self.resuelta and self.fase != "voz":
            self._reproducir(["audio"])

    def _parar_audio(self):
        self._token_audio = getattr(self, "_token_audio", 0) + 1     # cancela lo que estaba en cola
        try:
            if pygame is not None and pygame.mixer.get_init():
                pygame.mixer.music.stop()
        except Exception:
            pass

    def _reproducir(self, claves):
        """Reproduce uno o varios audios DE CORRIDO (por ejemplo: la pregunta y luego la respuesta)."""
        if isinstance(claves, str):
            claves = [claves]
        archivos = [self.q.get(k, "") for k in claves]
        archivos = [a for a in archivos if a]
        if not archivos:
            return
        if pygame is None:
            messagebox.showwarning("Audio", "pygame is not installed, so audio cannot be played.")
            return
        faltan = [a for a in archivos
                  if not os.path.isfile(os.path.join(self.app.carpeta_base, CARPETA_AUDIOS, a))]
        if faltan:
            messagebox.showwarning(
                "Audio not found",
                "Could not find the audio file:\n" + os.path.join(self.app.carpeta_base, CARPETA_AUDIOS, faltan[0]))
        rutas = [os.path.join(self.app.carpeta_base, CARPETA_AUDIOS, a) for a in archivos if a not in faltan]
        self._parar_audio()
        self._reproducir_cola(self._token_audio, rutas)

    def _reproducir_cola(self, token, rutas):
        if token != self._token_audio or not rutas:
            return
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.load(rutas[0])
            pygame.mixer.music.play()
        except pygame.error as error:
            messagebox.showwarning("Audio error", f"Could not play the audio:\n{error}")
            return
        if len(rutas) > 1:
            self.app.after(200, self._esperar_audio, token, rutas[1:])

    def _esperar_audio(self, token, resto):
        if token != self._token_audio:
            return                                 # cambió de pregunta o pulsó otro audio
        try:
            ocupado = pygame.mixer.music.get_busy()
        except pygame.error:
            return
        if ocupado:
            self.app.after(150, self._esperar_audio, token, resto)
        else:
            self._reproducir_cola(token, resto)

    # ---- voz ----

    def _texto_instruccion(self):
        """Indicación mientras se contesta/ordena (incluye lo que se dirá después)."""
        if self.nivel == "1":
            return "Step 1: choose the correct answer.\nStep 2: say ONLY the question out loud."
        return "Step 1: put the question in order.\nStep 2: repeat EVERYTHING out loud: the question AND the answer."

    def _texto_instruccion_voz(self):
        """Indicación al llegar a la parte de hablar."""
        if self.nivel == "1":
            return "🎤 Now press Speak and say ONLY the question."
        return "🎤 Now press Speak and repeat EVERYTHING: the question AND the answer."

    def _texto_esperado(self):
        q = self.q
        if self.nivel == "1":
            return q["pregunta"]                       # básico: solo la pregunta
        return f"{q['pregunta']} {q['respuesta']}"     # intermedio y avanzado: pregunta + respuesta

    def _color_nivel(self, nivel):
        return {2: self.t["verde"], 1: self.t["ambar"], 0: self.t["rojo"]}[nivel]

    def _pintar_palabras(self, pares):
        """Muestra el texto esperado palabra por palabra: [(palabra, nivel 0-2 o None)]."""
        for w in self.zona_voz.winfo_children():
            w.destroy()
        fila, usado = None, 0
        for palabra, nivel in pares:
            color = self.t["texto"] if nivel is None else self._color_nivel(nivel)
            ancho = len(palabra) * 22 * 0.62 + 18
            if fila is None or usado + ancho > 880:
                fila, usado = ctk.CTkFrame(self.zona_voz, fg_color="transparent"), 0
                fila.pack()
            ctk.CTkLabel(fila, text=palabra, font=("Arial", 22, "bold"), text_color=color).pack(side="left", padx=5)
            usado += ancho

    def _mostrar_texto_voz(self):
        """Cambia el enunciado por el texto que hay que decir (las palabras se pintan al hablar)."""
        if self.nivel == "1":
            self.lbl_enunciado.pack_forget()
        self.zona_voz.pack(pady=(6, 0))
        self._pintar_palabras([(p, None) for p in self._texto_esperado().split()])

    def _hablar(self):
        if self.fase != "voz" or self.resuelta:
            return
        try:
            import speech_recognition as sr
        except ImportError:
            messagebox.showerror(
                "Missing library",
                "Install the microphone library with:\npip install SpeechRecognition pyaudio")
            return

        self._parar_audio()                              # que el audio modelo no entre al micrófono
        self.btn_hablar.configure(state="disabled")      # evita doble clic mientras escucha
        self._mensaje("🎤 Listening... Speak now.", self.t["amarillo"])
        self.app.update_idletasks()
        try:
            reconocedor = sr.Recognizer()
            with sr.Microphone() as fuente:
                reconocedor.adjust_for_ambient_noise(fuente, duration=0.4)
                audio = reconocedor.listen(
                    fuente, timeout=5, phrase_time_limit=8 if self.nivel == "1" else 14)
            resultado = reconocedor.recognize_google(audio, language="en-US", show_all=True)
        except sr.WaitTimeoutError:
            self._fallo_voz("No speech was detected. Try speaking louder.", True)
            return
        except sr.UnknownValueError:
            self._fallo_voz("Could not understand your pronunciation.", True)
            return
        except sr.RequestError:
            self._fallo_voz("Could not reach the speech service. Check your internet connection.", False)
            return
        except (AttributeError, OSError):
            self._fallo_voz("Microphone not available. Check PyAudio and the Windows microphone permission.", False)
            return
        except Exception:
            self._fallo_voz("Could not recognize your pronunciation.", True)
            return

        alternativas = resultado.get("alternative", []) if isinstance(resultado, dict) else []
        if not alternativas or not alternativas[0].get("transcript"):
            self._fallo_voz("Could not understand your pronunciation.", True)
            return
        dicho, confianza = alternativas[0]["transcript"], alternativas[0].get("confidence")

        pct, pares = evaluar_pronunciacion(self._texto_esperado(), dicho, confianza)
        pts = puntos_pronunciacion(pct)
        self.intentos_voz += 1
        self._pintar_palabras(pares)
        if pct > self.mejor_pct:
            self.mejor_pct, self.pts_voz = pct, pts
        color = self.t["verde"] if pts == PUNTOS_VOZ[0] else self.t["ambar"] if pts == PUNTOS_VOZ[1] else self.t["rojo"]
        resumen = f"Pronunciation: {pct}%  ·  +{pts} pts"
        if pct >= UMBRAL_VERDE or self.intentos_voz >= self.INTENTOS_VOZ:
            if pts != self.pts_voz:
                resumen += f"  (best: +{self.pts_voz})"
            self._terminar_voz(resumen, color)
        else:
            self.btn_hablar.configure(state="normal")
            self._mensaje(resumen + f"  —  try again ({self.INTENTOS_VOZ - self.intentos_voz} left)", color)
        self._actualizar_estado()

    def _terminar_voz(self, texto, color):
        self._terminar_pregunta()
        self._cerrar_pregunta("" if self.pts_voz > 0 else "Speaking")
        self._mensaje(texto, color)

    def _fallo_voz(self, mensaje, cuenta=True):
        """Error al grabar. Si es un fallo de voz cuenta como intento; si es de internet o micrófono, no."""
        if not cuenta:
            self.btn_hablar.configure(state="normal")
            self._mensaje(mensaje, self.t["rojo"])
            return
        self.intentos_voz += 1
        self._actualizar_estado()
        if self.intentos_voz >= self.INTENTOS_VOZ:
            self._terminar_voz(f"{mensaje}  {self.INTENTOS_VOZ} attempts used. "
                               f"Points for this step: +{max(0, self.pts_voz)}", self.t["rojo"])
        else:
            self.btn_hablar.configure(state="normal")
            self._mensaje(f"{mensaje}  Attempt {self.intentos_voz}/{self.INTENTOS_VOZ}.", self.t["rojo"])

    # ---- avanzar ----

    def _omitir(self):
        if self.resuelta:
            return
        self._cerrar_pregunta("Skipped")
        self.indice += 1
        self.mostrar_pregunta()

    def _siguiente(self):
        if not self.resuelta:
            return
        self.indice += 1
        self.mostrar_pregunta()

    # ---- resultado del nivel ----

    def _mascota(self, alto_max):
        """Tilcayo (tilcayo.png en la carpeta principal), del tamaño que quepa. None si no existe."""
        for ext in (".png", ".webp", ".jpg", ".jpeg"):
            ruta = os.path.join(self.app.carpeta_base, f"tilcayo{ext}")
            if os.path.isfile(ruta):
                try:
                    img = Image.open(ruta)
                    w, h = img.size
                    esc = min(300 / w, alto_max / h)
                    self.img_mascota = ctk.CTkImage(light_image=img, dark_image=img,
                                                    size=(max(1, int(w * esc)), max(1, int(h * esc))))
                    return self.img_mascota
                except Exception:
                    return None
        return None

    def mostrar_resultado(self):
        app, t = self.app, self.t
        self._parar_audio()
        app.limpiar_pantalla()
        c = app.container

        # Terminar un nivel desbloquea el siguiente, aunque el puntaje sea bajo
        if int(self.nivel) < 3:
            self.nivel_max = max(self.nivel_max, int(self.nivel) + 1)
        self.ronda_guardada = None                   # la ronda terminó: ya no hay nada que retomar
        self._guardar_progreso()
        total = self._total()
        if self.al_guardar:
            try:
                self.al_guardar(total)
            except Exception as error:
                print("Could not save progress:", error)

        lbl = self._barra_superior("<- Levels", self.mostrar_niveles)
        lbl.configure(text=f"Overall Score: {total} / {self._total_maximo()}")

        maximo = max(1, len(self.preguntas) * MAX_POR_PREGUNTA)
        nota = round(self.puntos / maximo * 100)
        if nota >= 80:
            mensaje, color = f"Congratulations! You scored {self.puntos}/{maximo}!", t["verde"]
        elif nota >= 50:
            mensaje, color = f"Well done! You scored {self.puntos}/{maximo}.", t["amarillo"]
        else:
            mensaje, color = f"Keep practicing! You scored {self.puntos}/{maximo}.", t["rojo"]

        # Botones (abajo, siempre visibles)
        botones = ctk.CTkFrame(c, fg_color="transparent")
        botones.pack(side="bottom", pady=(8, 22))
        ctk.CTkButton(botones, text="Try Again", command=lambda: self.iniciar_nivel(self.nivel),
                      fg_color=t["verde"], hover_color=t["verde_hover"], text_color=t["texto_oscuro"],
                      width=160, height=46, font=("Arial", 15, "bold")).pack(side="left", padx=6)
        siguiente = str(int(self.nivel) + 1)
        if siguiente in NOMBRES_NIVEL and self.maximos[siguiente] > 0:
            ctk.CTkButton(botones, text=f"Next Level ({NOMBRES_NIVEL[siguiente]})",
                          command=lambda: self.iniciar_nivel(siguiente),
                          fg_color=t["amarillo"], hover_color=t["amarillo_hover"], text_color=t["texto_oscuro"],
                          width=230, height=46, font=("Arial", 15, "bold")).pack(side="left", padx=6)
        ctk.CTkButton(botones, text="Choose Level", command=self.mostrar_niveles,
                      fg_color=t["azul"], hover_color=t["azul_hover"], text_color="white",
                      width=160, height=46, font=("Arial", 15, "bold")).pack(side="left", padx=6)
        ctk.CTkButton(botones, text="Main Menu", command=app.flash_cards,
                      fg_color="#64748B", hover_color="#475569", text_color="white",
                      width=160, height=46, font=("Arial", 15, "bold")).pack(side="left", padx=6)

        cuerpo = ctk.CTkFrame(c, fg_color="transparent")
        cuerpo.pack(expand=True)

        # Izquierda: globo con el mensaje y Tilcayo
        izq = ctk.CTkFrame(cuerpo, fg_color="transparent")
        izq.pack(side="left", padx=30)
        globo = ctk.CTkFrame(izq, fg_color=t["tarjeta"], corner_radius=20, border_width=3, border_color=t["borde"])
        globo.pack()
        ctk.CTkLabel(globo, text=mensaje, font=("Arial", 24, "bold"), text_color=color,
                     wraplength=380).pack(padx=26, pady=18)
        ctk.CTkLabel(izq, text="▼", font=("Arial", 22), text_color=t["borde"]).pack()
        try:
            self.app.update_idletasks()
            alto_ventana = self.app.winfo_height() / self._escala()
        except Exception:
            alto_ventana = 728
        mascota = self._mascota(max(90, min(260, int(alto_ventana - 430))))
        if mascota:
            ctk.CTkLabel(izq, image=mascota, text="").pack()

        # Derecha: resumen por pregunta
        der = ctk.CTkFrame(cuerpo, fg_color=t["tarjeta"], corner_radius=20, border_width=2, border_color=t["borde"])
        der.pack(side="left", padx=30)
        ctk.CTkLabel(der, text="Round summary", font=("Arial", 18, "bold"),
                     text_color=t["texto"]).pack(padx=24, pady=(14, 6))
        for i, item in enumerate(self.resumen, start=1):
            dominada = item["pts"] >= UMBRAL_DOMINADA
            fila = ctk.CTkFrame(der, fg_color="transparent")
            fila.pack(fill="x", padx=24, pady=2)
            corto = item["pregunta"] if len(item["pregunta"]) <= 34 else item["pregunta"][:31] + "..."
            ctk.CTkLabel(fila, text=f"{i}. {corto}", font=("Arial", 14), text_color=t["texto"],
                         anchor="w", width=270).pack(side="left")
            ctk.CTkLabel(fila, text=f"{item['pts']}/{MAX_POR_PREGUNTA}", font=("Arial", 14, "bold"),
                         text_color=t["texto"], width=50).pack(side="left")
            if item["motivo"] == "Skipped":
                estado, color_e = "Skipped", t["amarillo"]
            elif dominada:
                estado, color_e = "Mastered ✓", t["verde"]
            else:
                estado, color_e = "To review ↻", t["rojo"]
            ctk.CTkLabel(fila, text=estado, width=100, font=("Arial", 13, "bold"),
                         text_color=color_e).pack(side="left")
        ctk.CTkLabel(der, text="", height=6).pack()

    # ---------------------------------------------------------------- IMÁGENES

    def _escala(self):
        """Zoom de Windows (100 %, 125 %, 150 %...): los widgets crecen con él, así que hay que contarlo."""
        try:
            return max(0.5, float(self.app._get_window_scaling()))
        except Exception:
            return 1.0

    def _tam_imagen(self):
        """Tamaño máximo (ancho, alto) de la imagen: lo más grande que quepa sin tapar los botones."""
        try:
            self.app.update_idletasks()
            alto_ventana = self.app.winfo_height() / self._escala()
        except Exception:
            alto_ventana = 0
        if alto_ventana < 300:
            alto_ventana = 728
        otros = self.ESPACIO_OTROS_N1 if self.nivel == "1" else self.ESPACIO_OTROS_N23
        alto = max(110, min(230, int(alto_ventana - otros)))
        return (int(alto * 1.5), alto)

    def _ajustar_imagen(self, intento=0):
        """Red de seguridad: si algo queda cortado (fichas, opciones, botones...), encoge la imagen."""
        try:
            c = self.app.container
            c.update_idletasks()
            sobra = (c.winfo_reqheight() - c.winfo_height()) / self._escala()
            if sobra > 1 and self.lbl_img is not None and self.alto_img > 60 and intento < 3:
                self.alto_img = max(60, int(self.alto_img - sobra - 4))
                img = self._imagen(self.q["imagen"], (int(self.alto_img * 1.5), self.alto_img))
                if img is not None:
                    self.lbl_img.configure(image=img)
                self.app.after(40, self._ajustar_imagen, intento + 1)
        except Exception:
            pass

    def _imagen(self, nombre, tam_max):
        """Busca nombre.jpeg/.jpg/.png/.webp en la carpeta Imagenes (da igual la extensión que tenga el CSV)."""
        base = os.path.splitext(nombre)[0]
        for carpeta in ("Imagenes_preguntas", "Imagenes", "imagenes"):
            for ext in (".jpeg", ".jpg", ".png", ".webp"):
                ruta = os.path.join(self.app.carpeta_base, carpeta, base + ext)
                if not os.path.isfile(ruta):
                    continue
                clave = (ruta, tuple(tam_max))
                if clave not in self.imagenes:
                    try:
                        img = Image.open(ruta)
                        w, h = img.size
                        escala = min(tam_max[0] / w, tam_max[1] / h)
                        tam = (max(1, int(w * escala)), max(1, int(h * escala)))
                        self.imagenes[clave] = ctk.CTkImage(light_image=img, dark_image=img, size=tam)
                    except Exception:
                        return None
                return self.imagenes[clave]
        return None
