import csv
import os
import queue
import threading
import random
import unicodedata
from datetime import datetime
from tkinter import messagebox
import customtkinter as ctk
from PIL import Image, ImageDraw, ImageTk
import tkinter as tk
from math import sin, pi
import pygame
import re
from preguntas_respuestas import ModuloPreguntas
import difflib
import json

pygame.mixer.init()

_FONDO_CABECERA = {}


def fondo_cabecera(ancho=1920, alto=170):
    """Degradado celeste con tres olas azules semitransparentes (se dibuja una sola vez)."""
    if (ancho, alto) in _FONDO_CABECERA:
        return _FONDO_CABECERA[(ancho, alto)]
    img = Image.new("RGB", (ancho, alto))
    d = ImageDraw.Draw(img)
    for y in range(alto):                     # degradado vertical
        t = y / alto
        d.line([(0, y), (ancho, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip((216, 236, 253), (126, 185, 240))))
    base = img.convert("RGBA")
    for amp, fase, y0, alpha, color in ((14, 0.0, 0.60, 80, (70, 140, 225)),
                                        (10, 2.2, 0.72, 105, (40, 105, 205)),
                                        (8, 4.0, 0.84, 140, (25, 80, 185))):
        capa = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
        puntos = [(x, alto * y0 + amp * sin(x / ancho * 2 * pi * 1.5 + fase)) for x in range(0, ancho + 1, 8)]
        ImageDraw.Draw(capa).polygon(puntos + [(ancho, alto), (0, alto)], fill=color + (alpha,))
        base = Image.alpha_composite(base, capa)
    _FONDO_CABECERA[(ancho, alto)] = base.convert("RGB")
    return _FONDO_CABECERA[(ancho, alto)]


# Niveles de Flash Cards: cada ronda trae 5 básicos + 5 intermedios + 5 avanzados
TARJETAS_POR_NIVEL = 5
NIVELES = ["basico", "intermedio", "avanzado"]
MAX_TARJETAS = TARJETAS_POR_NIVEL * len(NIVELES)   # 15
NOMBRES_NIVEL = {"basico": "Basic", "intermedio": "Intermediate", "avanzado": "Advanced"}
DIAS = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"]
MESES = ["January","February","March","April","May","June","July","August","September","October","November","December"]
# Color de fondo y de texto de la etiqueta de nivel
NIVEL_COLORES = {
    "basico": ("#58CC02", "white"),
    "intermedio": ("#FFC800", "#4B4B4B"),
    "avanzado": ("#FF4B4B", "white"),
}
EQUIVALENCIAS_NIVEL = {
    "basico": "basico", "basic": "basico", "facil": "basico", "easy": "basico", "1": "basico",
    "intermedio": "intermedio", "intermediate": "intermedio", "medio": "intermedio", "2": "intermedio",
    "avanzado": "avanzado", "advanced": "avanzado", "dificil": "avanzado", "hard": "avanzado", "3": "avanzado",
}
CAMPOS_USUARIOS = [
    "correo",
    "password",
    "nombre",
    "color_favorito",
    "palabra_favorita",
]

# ADMINISTRADOR Y PROGRESO DE LOS USUARIOS
ADMIN_CORREO = "admin@app.com"
ADMIN_PASSWORD = "admin123"
ARCHIVO_PROGRESO = "progreso_usuarios.csv"
# Una fila por usuario con su MEJOR puntaje en cada módulo.
# Para sumar un módulo nuevo (ej. "questions"): agregarlo aquí y llamar a guardar_progreso().
CAMPOS_PROGRESO = ["correo", "nombre", "flashcards", "sentences", "questions", "common_phrases", "ultima_actividad"]
PUNTOS_MAXIMOS = {"flashcards": MAX_TARJETAS, "sentences": 30, "questions": 300, "common_phrases": 100}   # Sentences: 3 niveles x 10


# FUNCIONES AUXILIARES Y ARCHIVOS CSV

ALIAS_COLUMNAS = {"email": "correo", "e-mail": "correo", "usuario": "correo", "user": "correo",
                  "contrasena": "password", "contraseña": "password", "clave": "password", "pass": "password",
                  "name": "nombre"}


def _delimitador(archivo):
    """Excel (configuracion regional en español) guarda los CSV con ';' en vez de ','."""
    with open(archivo, "r", encoding="utf-8-sig") as f:
        cabecera = f.readline()
    return ";" if cabecera.count(";") > cabecera.count(",") else ","


def reparar_y_asegurar_csv():
    archivo = "usuarios.csv"

    if not os.path.exists(archivo) or os.path.getsize(archivo) == 0:
        with open(archivo, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(CAMPOS_USUARIOS)
        return

    try:
        with open(archivo, "r", encoding="utf-8-sig") as f:
            cabecera = [ALIAS_COLUMNAS.get(c.strip().lower(), c.strip().lower())
                        for c in f.readline().replace(";", ",").split(",")]
        # Si la cabecera o el separador no son los esperados, se reescribe CONSERVANDO los usuarios
        if cabecera[:len(CAMPOS_USUARIOS)] != CAMPOS_USUARIOS or _delimitador(archivo) != ",":
            filas = [f for f in leer_csv(archivo) if f.get("correo", "").lower() not in ("", "correo")]
            escribir_csv(archivo, CAMPOS_USUARIOS, filas)
            return
    except Exception as e:
        print("No se pudo revisar usuarios.csv:", e)

    # Si no termina en salto de linea, el siguiente registro se pegaria a la ultima fila
    with open(archivo, "r", encoding="utf-8-sig") as f:
        termina_bien = f.read().endswith("\n")
    if not termina_bien:
        with open(archivo, "a", encoding="utf-8") as f:
            f.write("\n")

def normalizar_nivel(valor):
    """'Básico', 'basico', 'BASIC', '1'... -> 'basico' | 'intermedio' | 'avanzado' ('' si no se reconoce)."""
    v = unicodedata.normalize("NFD", str(valor or "")).encode("ascii", "ignore").decode().strip().lower()
    return EQUIVALENCIAS_NIVEL.get(v, "")

def cargar_verbos_csv(archivo="verbos.csv"):
    """Carga los verbos desde el archivo CSV externo."""
    verbos = []
    with open(archivo, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row and "verbo" in row:
                verbos.append({
                    "verbo": row.get("verbo", "").strip(),
                    "traduccion": row.get("traduccion", "").strip(),
                    "imagen": row.get("imagen", "").strip(),
                    "audio": row.get("audio", "").strip(),
                    # la columna puede llamarse "nivel" o "niveles"
                    "nivel": normalizar_nivel(row.get("nivel") or row.get("niveles") or row.get("Nivel") or row.get("Niveles"))
                })
    return verbos

def leer_csv(archivo):
    if not os.path.exists(archivo):
        return []
    with open(archivo, mode="r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=_delimitador(archivo))
        filas = []
        for row in reader:
            if row:
                # Si una fila tiene más columnas que la cabecera, csv guarda el
                # sobrante en row[None] como lista: se ignora. Si tiene menos,
                # los valores faltantes llegan como None: se convierten en "".
                fila_limpia = {
                    ALIAS_COLUMNAS.get(k.strip().lower(), k.strip().lower() if k.strip().lower() in CAMPOS_USUARIOS else k.strip()): (v.strip() if isinstance(v, str) else "")
                    for k, v in row.items()
                    if k is not None
                }
                filas.append(fila_limpia)
        return filas

def escribir_csv(archivo, campos, filas, append=False):
    modo = "a" if append else "w"
    archivo_existe = os.path.exists(archivo) and os.path.getsize(archivo) > 0
    escribir_encabezado = not append or not archivo_existe

    with open(archivo, modo, newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        if escribir_encabezado:
            writer.writeheader()
        for fila in filas:
            fila_limpia = {k: str(v).strip() for k, v in fila.items()}
            writer.writerow(fila_limpia)
def _entero(valor):
    try:
        return int(valor)
    except (TypeError, ValueError):
        return 0

def guardar_progreso(correo, nombre, modulo, puntos):
    """Guarda en progreso_usuarios.csv el MEJOR puntaje del usuario en un módulo ('flashcards' o 'sentences')."""
    if not correo or correo.strip().lower() == ADMIN_CORREO:
        return
    try:
        filas = leer_csv(ARCHIVO_PROGRESO)
        fila = next((f for f in filas if f.get("correo", "").lower() == correo.lower()), None)
        if fila is None:
            fila = {"correo": correo}
            filas.append(fila)
        fila["nombre"] = nombre
        fila[modulo] = max(_entero(fila.get(modulo)), _entero(puntos))
        fila["ultima_actividad"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        escribir_csv(ARCHIVO_PROGRESO, CAMPOS_PROGRESO, filas)
    except Exception as e:
        # Por ejemplo, si el CSV está abierto en Excel: la app no se cae por esto
        print("Could not save progress:", e)

def crear_campo(parent, txt, is_pwd=False, ancho=320):   # 320 = mismo ancho que los botones LOG IN / CREATE ACCOUNT
    ctk.CTkLabel(
        parent, text=txt, font=("Arial", 12, "bold"), text_color="#4B4B4B"
    ).pack(anchor="w", pady=(5, 0))

    entry = ctk.CTkEntry(
        parent,
        placeholder_text=f"Enter {txt.lower()}",
        show="*" if is_pwd else "",
        width=ancho,
        height=42,                       # misma altura que el boton LOG IN
        corner_radius=8,
        border_width=2,
        font=("Arial", 13, "bold"),
        border_color="#024A6B",
        fg_color="transparent",
        text_color="#1E293B",
        placeholder_text_color="#7A8CA0"
    )
    # borde verde al escribir, vuelve al azul al salir
    entry.bind("<FocusIn>", lambda e: entry.configure(border_color="#1E293B"), add="+")
    entry.bind("<FocusOut>", lambda e: entry.configure(border_color="#024A6B"), add="+")

    entry.pack(pady=(2, 10))             # el formulario queda del mismo ancho que los botones
    return entry

# VENTANAS DE AUTENTICACIÓN


# Estilo claro de las ventanas Create Account / Recover Password
def campo_auth(parent, titulo, placeholder="", is_pwd=False):
    """Etiqueta en negrita arriba + caja blanca de borde gris fino (se pone azul al escribir)."""
    ctk.CTkLabel(parent, text=titulo, font=("Arial", 13, "bold"), text_color="#1B1B1B",
                 anchor="w").pack(fill="x", pady=(9, 3))
    entry = ctk.CTkEntry(
        parent, placeholder_text=placeholder, show="*" if is_pwd else "", height=40, corner_radius=8,
        border_width=1, border_color="#9AA3AF", fg_color="white", text_color="#1B1B1B",
        placeholder_text_color="#9AA3AF", font=("Arial", 13),
    )
    entry.bind("<FocusIn>", lambda e: entry.configure(border_color="#1F5FA8", border_width=2), add="+")
    entry.bind("<FocusOut>", lambda e: entry.configure(border_color="#9AA3AF", border_width=1), add="+")
    entry.pack(fill="x")
    return entry


class VentanaAuth(ctk.CTkToplevel):
    """Base visual: formulario a la izquierda, decoracion (puntos + onda) a la derecha, boton X para cerrar.
    Si con_imagen=True muestra tilcayo.png con un texto debajo. El Canvas permite dibujar sobre fondo real."""

    def __init__(self, parent, titulo, ancho, alto, con_imagen=False, pie="", decorada=True):
        super().__init__(parent)
        self.title(titulo)
        self.configure(fg_color="#FFFFFF")
        self.resizable(False, False)
        # Centrada sobre la ventana de login (o sobre la pantalla si no se puede medir)
        try:
            parent.update_idletasks()
            x = parent.winfo_rootx() + (parent.winfo_width() - ancho) // 2
            y = parent.winfo_rooty() + (parent.winfo_height() - alto) // 2
        except Exception:
            x = (self.winfo_screenwidth() - ancho) // 2
            y = (self.winfo_screenheight() - alto) // 2
        x = max(0, min(x, self.winfo_screenwidth() - ancho))
        y = max(0, min(y, self.winfo_screenheight() - alto - 60))
        self.geometry(f"{ancho}x{alto}+{x}+{y}")

        # Fondo: canvas solo para la columna derecha (Tilcayo + texto), sin puntos ni lineas
        self._foto = None
        if decorada:
            fondo = tk.Canvas(self, bg="#FFFFFF", highlightthickness=0, bd=0)
            fondo.place(x=0, y=0, relwidth=1, relheight=1)
            cx = 440 + (ancho - 440) // 2                  # centro horizontal de la columna derecha
            if con_imagen:
                img = self._cargar_tilcayo(290)
                alto_img = img.size[1] if img is not None else 0
                alto_pie = 44 if pie else 0
                total = alto_img + (18 + alto_pie if pie else 0)
                arriba = (alto - total) // 2               # grupo (gato + texto) centrado en vertical
                if img is not None:
                    self._foto = ImageTk.PhotoImage(img)
                    fondo.create_image(cx, arriba + alto_img // 2, image=self._foto)
                if pie:
                    fondo.create_text(cx, arriba + alto_img + 18, text=pie, anchor="n", width=250,
                                      fill="#4B5563", font=("Arial", 12), justify="center")

        # Formulario (columna izquierda)
        self.form = ctk.CTkFrame(self, fg_color="#FFFFFF", width=380, height=alto - 40)
        self.form.pack_propagate(False)      # respeta el ancho de 380 px aunque los hijos usen pack
        self.form.place(x=40, y=24)
        self.bind("<Escape>", lambda e: self.destroy())

        try:
            self.update_idletasks()
            self.grab_set()
        except Exception:
            pass

    @staticmethod
    def _cargar_tilcayo(maximo):
        """Busca tilcayo.png junto al programa; la reduce sin deformarla. None si no existe."""
        for carpeta in (os.getcwd(), os.path.dirname(os.path.abspath(__file__))):
            for ext in (".png", ".jpg", ".jpeg", ".webp"):
                ruta = os.path.join(carpeta, "tilcayo" + ext)
                if os.path.exists(ruta):
                    try:
                        img = Image.open(ruta).convert("RGBA")
                        img.thumbnail((maximo, maximo), Image.LANCZOS)
                        return img
                    except Exception:
                        return None
        return None

    def titulo_form(self, titulo):
        """Titulo grande del formulario."""
        ctk.CTkLabel(self.form, text=titulo, font=("Arial", 32, "bold"), text_color="#1B1B1B",
                     anchor="w").pack(fill="x", pady=(8, 12))

    def boton(self, texto, comando, color, hover):
        ctk.CTkButton(self.form, text=texto, command=comando, height=44, corner_radius=8,
                      font=("Arial", 14, "bold"), fg_color=color, hover_color=hover).pack(fill="x", pady=(22, 0))


class VentanaRegistro(VentanaAuth):
    def __init__(self, parent):
        super().__init__(parent, "User Registration", 780, 600, con_imagen=True,
                         pie="Tilcayo Speak is a tool to learn and practice English.")
        self.titulo_form("Create Account")
        self.txt_nom = campo_auth(self.form, "Full Name", "Enter your full name")
        self.txt_corr = campo_auth(self.form, "Email", "Enter your email")
        self.txt_pwd = campo_auth(self.form, "Password", "Enter your password", is_pwd=True)
        self.txt_color = campo_auth(self.form, "Favorite Color", "Used to recover your password")
        self.txt_palabra = campo_auth(self.form, "Favorite Word", "Used to recover your password")
        self.boton("Start Learning!", self.guardar, "#58CC02", "#46A302")

    def guardar(self):
        nom = self.txt_nom.get().strip()
        corr = self.txt_corr.get().strip().lower()
        pwd = self.txt_pwd.get().strip()
        color = self.txt_color.get().strip()
        palabra = self.txt_palabra.get().strip()

        if not nom or not corr or not pwd or not color or not palabra:
            return messagebox.showwarning(
                "Incomplete Fields", "Please fill in all fields.", parent=self
            )
        if corr == ADMIN_CORREO:
            return messagebox.showerror(
                "Error", "This email is reserved for the administrator.", parent=self
            )
        
        if any(r.get("correo", "").lower() == corr for r in leer_csv("usuarios.csv")):
            return messagebox.showerror(
                "Error", "This email is already registered.", parent=self
            )

        escribir_csv(
            "usuarios.csv",
            CAMPOS_USUARIOS,
            [{
                "correo": corr,
                "password": pwd,
                "nombre": nom,
                "color_favorito": color,
                "palabra_favorita": palabra,
            }],
            append=True,
        )
        messagebox.showinfo("Success", "Account created successfully!", parent=self)
        self.destroy()

class VentanaRecuperarPassword(VentanaAuth):
    def __init__(self, parent):
        super().__init__(parent, "Recover Password", 460, 500, decorada=False)
        self.titulo_form("Recover Password")
        self.txt_corr = campo_auth(self.form, "Email", "Enter your email")
        self.txt_color = campo_auth(self.form, "Favorite Color", "Enter your favorite color")
        self.txt_palabra = campo_auth(self.form, "Favorite Word", "Enter your favorite word")
        self.txt_nueva_pwd = campo_auth(self.form, "New Password", "Enter your new password", is_pwd=True)
        self.boton("Reset Password", self.procesar_recuperacion, "#024A6B", "#466777")

    def procesar_recuperacion(self):
        corr = self.txt_corr.get().strip().lower()
        color = self.txt_color.get().strip().lower()
        palabra = self.txt_palabra.get().strip().lower()
        nueva_pwd = self.txt_nueva_pwd.get().strip()

        if not corr or not color or not palabra or not nueva_pwd:
            return messagebox.showwarning(
                "Incomplete Fields", "Please complete all fields.", parent=self
            )

        usuarios = leer_csv("usuarios.csv")
        encontrado = False

        for r in usuarios:
            if r.get("correo", "").strip().lower() == corr:
                if (r.get("color_favorito", "").strip().lower() == color and
                    r.get("palabra_favorita", "").strip().lower() == palabra):
                    r["password"] = nueva_pwd
                    encontrado = True
                    break
                else:
                    return messagebox.showerror(
                        "Verification Failed",
                        "The verification data does not match.",
                        parent=self
                    )

        if encontrado:
            escribir_csv("usuarios.csv", CAMPOS_USUARIOS, usuarios)
            messagebox.showinfo(
                "Success", "Password updated successfully!", parent=self
            )
            self.destroy()
        else:
            messagebox.showerror(
                "Error", "The email entered does not exist.", parent=self
            )

class LoginVentana(ctk.CTk):
    def __init__(self, al_ingresar):
        super().__init__()
        self.al_ingresar = al_ingresar
        self.title("English App - Login")
        self.after(10, lambda: self.state("zoomed"))

        bg = ctk.CTkFrame(self, fg_color="#062C3F")
        bg.pack(fill="both", expand=True)

        box = ctk.CTkFrame(
            bg, width=1000, height=530, corner_radius=20, fg_color= "transparent",
            border_color="#E5E5E5", border_width=2
        )
        box.place(relx=0.5, rely=0.5, anchor="center")
        box.pack_propagate(False)

        col_izq = ctk.CTkFrame(box, width=400, height=530, fg_color="transparent", corner_radius=0)
        col_izq.pack(side="left", fill="y")
        col_izq.pack_propagate(False)

        NOMBRE_IMAGEN = "login_izquierdo"
        carpeta_base = os.path.dirname(os.path.abspath(__file__))
        ruta_img = None
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            p = os.path.join(carpeta_base, f"{NOMBRE_IMAGEN}{ext}")
            if os.path.exists(p):
                ruta_img = p
                break

        if ruta_img:
            # Se muestra la imagen COMPLETA: la columna toma la proporción de la imagen y no se recorta nada
            img_pil = Image.open(ruta_img)
            w, h = img_pil.size
            ALTO = 530
            ancho_col = max(300, min(int(ALTO * w / h), 600))
            col_izq.configure(width=ancho_col)
            escala = min(ancho_col / w, ALTO / h)
            tam = (max(1, int(w * escala)), max(1, int(h * escala)))
            self.img_login = ctk.CTkImage(light_image=img_pil, dark_image=img_pil, size=tam)
            ctk.CTkLabel(col_izq, image=self.img_login, text="").pack(expand=True)
        else:
            col_izq.configure(fg_color="#1CB0F6")
            ctk.CTkLabel(
                col_izq, text="\nLEARN \nENGLISH \n FAST!",
                font=("Arial", 28, "bold"), text_color="white"
            ).pack(expand=True)

        col_der = ctk.CTkFrame(box, width=400, height=530, fg_color="white", corner_radius=0)
        col_der.pack(side="right", fill="both", expand=True)
        form = ctk.CTkFrame(col_der, fg_color="transparent")
        form.pack(expand=True, padx=30)

        ctk.CTkLabel(form, text="LOG IN!", font=("Arial", 24, "bold"), text_color="#4B4B4B").pack(pady=(0, 15))
        self.txt_corr = crear_campo(form, "Email")
        self.txt_pwd = crear_campo(form, "Password", is_pwd=True)

        ctk.CTkButton(
            form, text="LOG IN", command=self.validar, height=42,
            font=("Arial", 13, "bold"), fg_color="#58CC02", hover_color="#46A302"
        ).pack(fill="x", pady=(5, 8))

        ctk.CTkButton(
            form, text="CREATE ACCOUNT", command=lambda: VentanaRegistro(self), height=38,
            font=("Arial", 12, "bold"), fg_color="#024A6B", hover_color="#466777"
        ).pack(fill="x", pady=4)

        ctk.CTkButton(
            form, text="Forgot your password?", command=lambda: VentanaRecuperarPassword(self),
            fg_color="transparent", text_color="#777777", hover_color="#F0F0F0",
            font=("Arial", 11, "underline")
        ).pack(fill="x", pady=(4, 0))

        # Enter en los campos también ingresa
        self.txt_corr.bind("<Return>", lambda e: self.validar())
        self.txt_pwd.bind("<Return>", lambda e: self.validar())

    def validar(self):
        u = self.txt_corr.get().strip().lower()
        p = self.txt_pwd.get().strip()

        if not u or not p:
            messagebox.showwarning(
                "Incomplete Fields", "Enter your email and password.", parent=self
            )
            return
        # Cuenta fija del administrador (no está en usuarios.csv)
        if u == ADMIN_CORREO and p == ADMIN_PASSWORD:
            self.al_ingresar(ADMIN_CORREO, "Administrator")
            self.destroy()
            return
        
        # Cualquier error al leer el CSV se muestra en pantalla, no se pierde en la consola
        try:
            usuarios = leer_csv("usuarios.csv")
        except Exception as e:
            messagebox.showerror(
                "Error", f"Could not read usuarios.csv:\n{e}", parent=self
            )
            return

        for r in usuarios:
            if r.get("correo", "").strip().lower() == u and r.get("password", "").strip() == p:
                # Solo se guardan los datos; main() abre la app después de cerrar el login
                self.al_ingresar(r["correo"].strip(), r.get("nombre", u))
                self.destroy()
                return
        print(f"[login] '{u}' no coincide. Usuarios leidos: {len(usuarios)}; "
              f"columnas: {list(usuarios[0].keys()) if usuarios else 'ninguna'}")
        messagebox.showerror("Error", "Incorrect email or password", parent=self)


# AYUDANTE COMPARTIDO (lo usan Flash Cards, Sentences, Songs y Common Phrases)
def en_segundo_plano(widget, trabajo, al_terminar):
    """Ejecuta trabajo() en otro hilo (para que la ventana no se congele: 'No responde')
    y llama a al_terminar(resultado, error) en el hilo principal cuando acaba.
    widget: un boton de la pantalla; si la pantalla ya se cerro, el resultado se descarta."""
    cola = queue.Queue()

    def correr():
        try:
            cola.put((trabajo(), None))
        except BaseException as error:
            cola.put((None, error))

    def revisar():
        try:
            if not widget.winfo_exists():
                return
            resultado, error = cola.get_nowait()
        except queue.Empty:
            try:
                widget.after(120, revisar)
            except Exception:
                pass
            return
        except Exception:
            return
        al_terminar(resultado, error)

    threading.Thread(target=correr, daemon=True).start()
    widget.after(120, revisar)


# APLICACIÓN PRINCIPAL


# INICIO DEL BLOQUE: COMMON PHRASES  


ARCHIVOS_CSV = ("common_phrases.csv", "frases_comunes.csv")
CARPETA_IMAGENES, CARPETA_AUDIOS = "Imagenes", "Audios"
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
ARCHIVO_ESTADOS = "progreso_common_phrases.csv"      # estado y puntaje de cada frase, POR USUARIO
CAMPOS_ESTADOS = ["correo", "id", "nivel", "frase", "estado", "puntaje", "ultima_actividad"]

HOVER_NIVEL = {"basico": "#46A302", "intermedio": "#E5B200", "avanzado": "#E03C3C"}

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
    colores = ["#FF4B4B"] * len(u)
    cmp = difflib.SequenceMatcher(None, [normalizar(t) for t in u], [normalizar(t) for t in correcta.split()], autojunk=False)
    for tag, i1, i2, _j1, _j2 in cmp.get_opcodes():
        if tag == "equal":
            colores[i1:i2] = ["#58CC02"] * (i2 - i1)
    return list(zip(u, colores))


def evaluar_pronunciacion(frase, reconocido, confianza):
    """
    Devuelve (porcentaje 0-100, [(palabra, color)]): verde = reconocida, amarilla = parecida, roja = no se oyo.
    porcentaje = confianza del Speech-to-Text x palabras acertadas (asi no premia decir otra cosa con seguridad).
    """
    esperadas = frase.split()
    e_n, r_n = [normalizar(t) for t in esperadas], normalizar(reconocido).split()
    colores = ["#FF4B4B"] * len(esperadas)
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, e_n, r_n, autojunk=False).get_opcodes():
        if tag == "equal":
            colores[i1:i2] = ["#58CC02"] * (i2 - i1)
        elif tag == "replace":
            for i in range(i1, i2):
                parecido = max((difflib.SequenceMatcher(None, e_n[i], w).ratio() for w in r_n[j1:j2]), default=0)
                colores[i] = "#E0A100" if parecido >= 0.7 else "#FF4B4B"
    peso = sum(1 if c == "#58CC02" else 0.5 if c == "#E0A100" else 0 for c in colores) / max(1, len(colores))
    conf = 1.0 if confianza is None else max(0.0, min(1.0, confianza))
    return round(peso * conf * 100), list(zip(esperadas, colores))


def pintar_palabras(parent, pares, tam=26, ancho_caja=840):
    """Palabras coloreadas [(texto, color)] con salto de linea automatico (Common Phrases y Songs)."""
    fila, usado = None, 0
    for texto, color in pares:
        ancho = len(texto) * tam * 0.62 + 18
        if fila is None or usado + ancho > ancho_caja - 40:
            fila, usado = ctk.CTkFrame(parent, fg_color="transparent"), 0
            fila.pack(pady=1)
        ctk.CTkLabel(fila, text=texto, font=("Arial", tam, "bold"), text_color=color).pack(side="left", padx=5)
        usado += ancho


class ErrorVoz(Exception):
    """mensaje: texto para el usuario. cuenta: si debe descontar un intento."""
    def __init__(self, mensaje, cuenta):
        super().__init__(mensaje)
        self.mensaje, self.cuenta = mensaje, cuenta


_RECONOCEDOR = None      # se crea y se calibra UNA sola vez (calibrar en cada intento captaba tu voz como ruido)


_CERROJO_VOZ = threading.Lock()    # evita calibrar dos veces si el precalentamiento y un boton coinciden


def _reconocedor(sr, fuente):
    with _CERROJO_VOZ:
        if _RECONOCEDOR is None:
            _crear_reconocedor(sr, fuente)
    return _RECONOCEDOR


def _crear_reconocedor(sr, fuente):
    global _RECONOCEDOR
    if _RECONOCEDOR is None:
        r = sr.Recognizer()
        r.pause_threshold = 0.6          # silencio que cierra la frase (por defecto 0.8)
        r.non_speaking_duration = 0.4
        r.dynamic_energy_threshold = False   # umbral fijo: el automatico a veces lo subia y dejaba de oirte
        r.adjust_for_ambient_noise(fuente, duration=0.5)
        r.energy_threshold = max(100, min(r.energy_threshold, 450))   # tope: palabras suaves como "cook" tambien pasan
        _RECONOCEDOR = r


def precalentar_microfono():
    """Abre y calibra el microfono en segundo plano al iniciar el programa (durante el video o el login).
    Asi el primer boton Talk/Sing no se queda pensando. Si falla, no pasa nada: se intentara al pulsar."""
    def trabajo():
        try:
            import speech_recognition as sr
            with sr.Microphone() as fuente:
                _reconocedor(sr, fuente)
        except Exception as error:
            print("Microphone warm-up skipped:", error)
    threading.Thread(target=trabajo, daemon=True).start()


def escuchar_alternativas():
    """Graba del microfono y devuelve [(texto, confianza)] (la mejor primero). Lanza ErrorVoz si falla."""
    try:
        import speech_recognition as sr
    except ImportError:
        raise ErrorVoz("Install the microphone libraries: pip install SpeechRecognition pyaudio", False)
    try:
        with sr.Microphone() as fuente:
            reconocedor = _reconocedor(sr, fuente)
            audio = reconocedor.listen(fuente, timeout=6, phrase_time_limit=10)
        resultado = {}
        for idioma in ("en-US", "en-GB"):    # si en-US no entiende nada, se prueba con en-GB (mas tolerante en palabras sueltas)
            try:
                resultado = reconocedor.recognize_google(audio, language=idioma, show_all=True)
            except sr.RequestError:          # un reintento silencioso si falla la red
                resultado = reconocedor.recognize_google(audio, language=idioma, show_all=True)
            if isinstance(resultado, dict) and resultado.get("alternative"):
                break
    except sr.WaitTimeoutError:
        if _RECONOCEDOR is not None:      # no detecto tu voz: la proxima vez el micro es mas sensible
            _RECONOCEDOR.energy_threshold = max(60, _RECONOCEDOR.energy_threshold * 0.6)
        raise ErrorVoz("I did not hear you. Try again and speak as soon as it says Listening (this did not use an attempt).", False)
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
    lista = [(a["transcript"], a.get("confidence")) for a in alternativas if a.get("transcript")]
    if not lista:
        raise ErrorVoz("I could not understand you. Try again.", True)
    return lista


def coincide_verbo(dicho, verbo):
    """True si lo dicho es el verbo (tambien 'to laugh', 'laughs', 'laughed', 'cooking': misma palabra con terminacion)."""
    finales = ("s", "es", "d", "ed", "ing")
    return any(p == verbo or any(p == verbo + f for f in finales) or (verbo.endswith("e") and p == verbo[:-1] + "ing")
               for p in dicho.split())


def escuchar():
    """Graba del microfono y devuelve (texto, confianza 0-1 o None). Lanza ErrorVoz si falla."""
    return escuchar_alternativas()[0]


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
        # Estado y puntaje de ESTE usuario (cada alumno tiene su propio avance)
        guardados = {}
        for e in leer_csv(os.path.join(self.app.carpeta_base, ARCHIVO_ESTADOS)):
            if e.get("correo", "").lower() == self.app.correo.strip().lower():
                guardados[e.get("id") or normalizar(e.get("frase", ""))] = e
        self.filas = []
        for raw in raws:
            d = {c: raw.get(h, "") for c, h in self.cols.items()}
            e = guardados.get(d.get("id") or normalizar(d["frase"]), {})
            self.filas.append({"raw": raw, **d, "nivel": normalizar_nivel(d["nivel"]),
                               "estado": normalizar_estado(e.get("estado", "")), "puntos_ult": _entero(e.get("puntaje"))})
        return sum(1 for f in self.filas if not f["frase"] or not f["nivel"])

    @property
    def frases(self):
        return [f for f in self.filas if f["frase"] and f["nivel"]]

    def guardar_estados(self):
        """Guarda estado y puntaje de las frases practicadas en progreso_common_phrases.csv (una fila por usuario y frase)."""
        correo = self.app.correo.strip().lower()
        ruta = os.path.join(self.app.carpeta_base, ARCHIVO_ESTADOS)
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M")
        try:
            otros = [e for e in leer_csv(ruta) if e.get("correo", "").lower() != correo]      # filas de los demas usuarios
            propios = [{"correo": correo, "id": f.get("id", ""), "nivel": f["nivel"], "frase": f["frase"],
                        "estado": f["estado"], "puntaje": f.get("puntos_ult", 0), "ultima_actividad": ahora}
                       for f in self.frases if f["estado"] != ESTADO_NUEVA]
            escribir_csv(ruta + ".tmp", CAMPOS_ESTADOS, otros + propios)
            os.replace(ruta + ".tmp", ruta)
        except OSError as error:
            messagebox.showerror("Could not save your progress",
                                 f"{error}\n\nIf the CSV is open in Excel, close it. Your progress was not saved.")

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
        barra = ctk.CTkFrame(c, fg_color="#024A6B", height=50, corner_radius=0)
        barra.pack(fill="x")
        ctk.CTkButton(barra, text=texto_boton, command=comando, fg_color="transparent", width=120,
                      hover_color="#466777", font=("Arial", 13, "bold")).pack(side="left", padx=15, pady=8)
        if titulo:
            ctk.CTkLabel(barra, text=titulo, text_color="white", font=("Arial", 15, "bold")).pack(side="left", padx=10)
        return c

    def menu_niveles(self):
        c = self.pantalla("<- Main Menu", self.app.flash_cards)
        ctk.CTkLabel(c, text="COMMON PHRASES", font=("Arial", 30, "bold"), text_color="#F1F7FF").pack(pady=(40, 6))
        ctk.CTkLabel(c, text="Choose your level", font=("Arial", 19), text_color="#B9D4EE").pack()
        ctk.CTkLabel(c, text="Master every phrase of a level to unlock the next one.",
                     font=("Arial", 14), text_color="#B9D4EE").pack(pady=(4, 14))
        for nivel in NIVELES:
            del_nivel = [f for f in self.frases if f["nivel"] == nivel]
            dominadas = sum(f["estado"] == ESTADO_OK for f in del_nivel)
            nombre = NOMBRES_NIVEL[nivel]
            if not del_nivel:
                texto, abierto = f"{nombre.upper()}   |   no phrases yet", False
            elif not self.nivel_desbloqueado(nivel):
                texto, abierto = f"🔒 {nombre.upper()}   |   finish {NOMBRES_NIVEL[NIVELES[NIVELES.index(nivel) - 1]]} to unlock", False
            else:
                texto, abierto = f"{nombre.upper()}   |   {dominadas}/{len(del_nivel)} mastered", True
            ctk.CTkButton(
                c, text=texto, command=lambda n=nivel: self.nueva_ronda(n), state="normal" if abierto else "disabled",
                fg_color=NIVEL_COLORES[nivel][0] if abierto else "#12394F", hover_color=HOVER_NIVEL[nivel],
                text_color="#4B4B4B" if nivel == "intermedio" else "white", text_color_disabled="#B9D4EE",
                font=("Arial", 18, "bold"), width=460, height=62, corner_radius=15).pack(pady=10)

    def nivel_desbloqueado(self, nivel):
        """Basic siempre abierto; cada nivel se abre cuando TODAS las frases del anterior estan Dominadas."""
        for previo in NIVELES[:NIVELES.index(nivel)]:
            if any(f["estado"] != ESTADO_OK for f in self.frases if f["nivel"] == previo):
                return False
        return True

    def nueva_ronda(self, nivel):
        """5 frases del nivel: 1) Equivocada  2) No practicada  3) Dominada (repaso)."""
        if not self.nivel_desbloqueado(nivel):
            messagebox.showinfo("Locked level", "Master every phrase of the previous level to unlock this one.")
            return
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
        """Barra superior, progreso y marcador. Devuelve el cuerpo; los botones (self.boton) quedan justo debajo del contenido."""
        try:
            pygame.mixer.music.stop()          # el audio de la etapa anterior no sigue sonando
        except Exception:
            pass
        n = len(self.ronda)
        c = self.pantalla("<- Levels", self.salir_ronda, f"COMMON PHRASES  ·  {NOMBRES_NIVEL[self.nivel].upper()}")
        progreso = ctk.CTkProgressBar(c, width=420, height=14, corner_radius=7, fg_color="#E2E8F0", progress_color="#58CC02")
        progreso.pack(pady=(12, 2))
        progreso.set((self.indice * 4 + fase - 1) / (n * 4))
        ctk.CTkLabel(c, text=f"Phrase {self.indice + 1} of {n}   ·   Phase {fase}/4: {nombre_fase}",
                     font=("Arial", 14, "bold"), text_color="#B9D4EE").pack()
        self.lbl_score = ctk.CTkLabel(c, text="", font=("Arial", 26, "bold"), text_color="#58CC02")
        self.lbl_score.place(relx=1.0, x=-30, y=62, anchor="ne")
        self.sumar_a_marcador()
        cuerpo = ctk.CTkFrame(c, fg_color="transparent")
        cuerpo.pack(side="top", padx=40, pady=(6, 0))
        self.barra_botones = ctk.CTkFrame(cuerpo, fg_color="transparent")   # se coloca sola al crear el primer boton
        return cuerpo

    def boton(self, texto, comando, color="#024A6B", hover="#466777", ancho=130, **extra):
        """Boton de la barra inferior (queda pegado debajo del contenido, centrado)."""
        if not self.barra_botones.winfo_manager():
            self.barra_botones.pack(pady=(10, 0))
        b = ctk.CTkButton(self.barra_botones, text=texto, command=comando, width=ancho, height=44, fg_color=color,
                          hover_color=hover, font=("Arial", 14, "bold"), **extra)
        b.pack(side="left", padx=6)
        return b

    def boton_saltar(self, comando):
        """'Skip': se salta la etapa sin nota (0 pts)."""
        return self.boton("Skip", comando, "transparent", "#466777", 100, border_width=2,
                          border_color="#B9D4EE", text_color="#B9D4EE", text_color_disabled="#466777")

    def saltar(self, clave, destino):
        """Salta la etapa: 0 puntos en esa etapa y pasa a la siguiente."""
        if not self.terminado:
            self.puntos[self.indice][clave] = 0
            destino()

    def instruccion(self, parent, texto, tam=15):
        ctk.CTkLabel(parent, text=texto, font=("Arial", tam), text_color="#B9D4EE", wraplength=860).pack(pady=(0, 4))

    def mensaje(self, texto, color):
        self.lbl_msg.configure(text=texto, text_color=color)

    def sumar_a_marcador(self):
        self.lbl_score.configure(text=f"Score: {self.acumulado()} / {MAX_POR_FRASE * len(self.ronda)}")

    def info(self, base, usados, maximo):
        self.lbl_info.configure(text=f"{base}   ·   Attempts: {usados}/{maximo}")

    def tam_imagen(self):
        """Tamano de la imagen (igual en las 4 fases); solo se achica si la ventana es muy baja."""
        try:
            alto = int(self.app.winfo_height())
        except Exception:
            return CP_IMG_TAM
        if alto < 300:
            return CP_IMG_TAM
        h = max(170, min(CP_IMG_TAM[1], alto - 420))
        return (int(h * CP_IMG_TAM[0] / CP_IMG_TAM[1]), h)

    def imagen(self, parent):
        """Imagen de contexto (Imagenes/<id>.png): siempre del mismo tamano, respetando proporcion."""
        f = self.actual()
        caja = self.tam_imagen()
        ruta = (self.ruta(CARPETA_IMAGENES, f.get("imagen"), EXT_IMAGEN) or self.ruta(CARPETA_IMAGENES, f.get("id"), EXT_IMAGEN)
                or self.ruta(CARPETA_IMAGENES, f.get("audio"), EXT_IMAGEN))
        marco = ctk.CTkFrame(parent, fg_color="white", corner_radius=16, border_width=2, border_color="#E2E8F0")
        marco.pack(pady=(0, 4))
        try:
            img = Image.open(ruta)
            esc = min(caja[0] / img.size[0], caja[1] / img.size[1])
            self.img_ref = ctk.CTkImage(light_image=img, dark_image=img,
                                        size=(max(1, int(img.size[0] * esc)), max(1, int(img.size[1] * esc))))
            ctk.CTkLabel(marco, image=self.img_ref, text="").pack(padx=8, pady=4)
        except Exception:
            ctk.CTkLabel(marco, text=f"[ no image: {CARPETA_IMAGENES}/{f.get('id') or '?'} ]", width=caja[0],
                         height=caja[1], text_color="#777777").pack(padx=8, pady=4)

    def palabras(self, parent, pares, tam=26):
        """Palabras coloreadas [(texto, color)] con salto de linea automatico."""
        pintar_palabras(parent, pares, tam, CP_ANCHO_CAJA)

    def reproducir(self, silencioso=False):
        f = self.actual()
        ruta = self.ruta(CARPETA_AUDIOS, f.get("audio"), EXT_AUDIO) or self.ruta(CARPETA_AUDIOS, f.get("id"), EXT_AUDIO)
        if not ruta:
            texto = f"Audio not found: {CARPETA_AUDIOS}/{f.get('id') or f.get('audio') or '?'}.mp3"
            if silencioso:
                self.mensaje(texto, "#FF4B4B")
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

    def zona_fija(self, parent, alto):
        """Zona transparente de tamano fijo: asi los botones no se mueven cuando aparece el feedback."""
        zona = ctk.CTkFrame(parent, fg_color="transparent", width=CP_ANCHO_CAJA, height=alto)
        zona.pack(pady=2)
        zona.pack_propagate(False)
        return zona

    def etiqueta_mensaje(self, parent):
        self.lbl_msg = ctk.CTkLabel(parent, text="", font=("Arial", 15, "bold"), wraplength=860, height=30)
        self.lbl_msg.pack(pady=2)

    # ---- FASE 1: DESCUBRIMIENTO ---------------------------------------------
    def fase1(self):
        cuerpo = self.base(1, "Discovery")
        f = self.actual()
        self.terminado = False
        self.imagen(cuerpo)
        self.instruccion(cuerpo, "Look at the picture and read the meaning. Then tap the yellow box to see the English phrase.")
        ctk.CTkLabel(cuerpo, text=f["traduccion"], font=("Arial", 26, "bold"), text_color="#F1F7FF",
                     wraplength=880).pack(pady=(2, 6))
        self.zona_revelar = self.zona_fija(cuerpo, 66)
        self.lbl_ingles = ctk.CTkLabel(self.zona_revelar, text=f["frase"], font=("Arial", 30, "bold"),
                                       text_color="#58CC02", wraplength=880)
        self.fila_revelar = ctk.CTkFrame(self.zona_revelar, fg_color="transparent")
        self.fila_revelar.pack()
        ctk.CTkLabel(self.fila_revelar, text="➜", font=("Arial", 40, "bold"), text_color="#E5A800").pack(side="left", padx=(0, 10))
        ctk.CTkButton(self.fila_revelar, text="Tap to reveal the English phrase", command=self.revelar,
                      fg_color="#FFC800", hover_color="#E5B200", text_color="#4B4B4B",
                      font=("Arial", 20, "bold"), width=max(320, min(700, len(f["frase"]) * 20)), height=58,
                      corner_radius=14).pack(side="left")
        self.btn_next = self.boton("Next ->", self.fase2, ancho=150, state="disabled")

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

        self.lbl_info = ctk.CTkLabel(cuerpo, text="", font=("Arial", 16, "bold"), text_color="#B9D4EE")
        self.lbl_info.pack()
        self.info_base = "Listen and tap the words in the right order"
        self.info(self.info_base, 0, INTENTOS_ESCUCHA)
        self.zona_elegidas = self.caja_blanca(cuerpo, 80)
        self.zona_banco = self.zona_fija(cuerpo, 52)

        self.boton("🔊 Listen again", lambda: self.reproducir(), ancho=150)
        self.btn_check = self.boton("Check", self.comprobar_escucha, "#58CC02", "#46A302", 120)
        self.btn_skip = self.boton_saltar(lambda: self.saltar("escucha", self.fase3))
        self.btn_next = self.boton("Next ->", self.fase3, ancho=120, state="disabled")
        self.etiqueta_mensaje(cuerpo)                 # el mensaje va DEBAJO de los botones
        self.dibujar_palabras()
        self.reproducir(silencioso=True)      # suena solo al entrar a la fase

    def dibujar_palabras(self):
        estilos = (
            (self.zona_elegidas, self.elegidas, self.quitar, dict(fg_color="#024A6B", hover_color="#466777")),
            (self.zona_banco, self.banco, self.elegir, dict(fg_color="white", hover_color="#E2E8F0", text_color="#4B4B4B",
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
            self.mensaje("Use all the words first.", "#FF4B4B")
            return
        self.intentos += 1
        self.info(self.info_base, self.intentos, INTENTOS_ESCUCHA)
        if normalizar(" ".join(self.elegidas)) == normalizar(f["frase"]):
            pts = puntos_escucha(self.intentos)
            self.terminar_escucha(pts, f"Correct!  +{pts} pts", "#58CC02")
        elif self.intentos >= INTENTOS_ESCUCHA:
            self.terminar_escucha(0, f"The sentence was: {f['frase']}   (+0 pts)", "#FF4B4B")
        else:
            self.mensaje("Not quite. Listen again and fix the order.", "#FF4B4B")

    def terminar_escucha(self, pts, texto, color):
        self.terminado = True
        self.puntos[self.indice]["escucha"] = pts
        self.btn_check.configure(state="disabled", fg_color="#E2E8F0")
        self.btn_skip.configure(state="disabled")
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
        ctk.CTkLabel(cuerpo, text=f["traduccion"], font=("Arial", 22, "bold"), text_color="#F1F7FF",
                     wraplength=880).pack(pady=(0, 2))
        self.instruccion(cuerpo, "Complete the sentence: write the missing words in the empty boxes." if self.modo_huecos
                         else "Write the full phrase in English.")
        zona = ctk.CTkFrame(cuerpo, fg_color="transparent")
        zona.pack(pady=2)
        if self.modo_huecos:
            self.crear_huecos(zona)
        else:
            self.entry = ctk.CTkEntry(zona, width=620, height=48, font=("Arial", 18), border_color="#E2E8F0",
                                      placeholder_text="Write the phrase in English...")
            self.entry.pack()
            self.entry.bind("<Return>", lambda e: self.comprobar_escritura())
            self.entry.focus_set()

        self.boton("🔊 Listen", lambda: self.reproducir(), ancho=120)
        self.btn_check = self.boton("Check", self.comprobar_escritura, "#58CC02", "#46A302", 120)
        self.btn_skip = self.boton_saltar(lambda: self.saltar("escritura", self.fase4))
        self.btn_next = self.boton("Next ->", self.fase4, ancho=120, state="disabled")
        self.zona_feedback = ctk.CTkFrame(cuerpo, fg_color="transparent")   # feedback y mensaje van DEBAJO de los botones
        self.zona_feedback.pack(pady=(6, 0))
        self.etiqueta_mensaje(cuerpo)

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
                caja = ctk.CTkEntry(fila, width=ancho, height=44, font=("Arial", 20), justify="center", border_color="#024A6B")
                caja.pack(side="left", padx=5)
                caja.bind("<Return>", lambda e: self.comprobar_escritura())
                self.huecos[i] = caja
            else:
                ctk.CTkLabel(fila, text=token, font=("Arial", 24, "bold"), text_color="#F1F7FF").pack(side="left", padx=7)
            usado += ancho + 10

    def comprobar_escritura(self):
        if self.terminado:
            return
        f = self.actual()
        if self.modo_huecos:
            if not any(c.get().strip() for c in self.huecos.values()):
                self.mensaje("Fill in the blanks first.", "#FF4B4B")
                return
            respuesta = " ".join(self.huecos[i].get().strip() if i in self.huecos else t for i, t in enumerate(self.tokens))
        else:
            respuesta = self.entry.get().strip()
            if not normalizar(respuesta):
                self.mensaje("Write the phrase first.", "#FF4B4B")
                return
        pts = puntos_escritura(respuesta, f["frase"])
        d = levenshtein(normalizar(respuesta), normalizar(f["frase"]))
        self.terminado = True
        self.puntos[self.indice]["escritura"] = pts
        for caja in list(self.huecos.values()) + ([self.entry] if self.entry else []):
            caja.configure(state="disabled")
        self.btn_check.configure(state="disabled", fg_color="#E2E8F0")
        self.btn_skip.configure(state="disabled")
        self.btn_next.configure(state="normal")

        self.palabras(self.zona_feedback, colorear_escritura(respuesta, f["frase"]), tam=22)
        if d > 0:
            ctk.CTkLabel(self.zona_feedback, text="Correct phrase:", font=("Arial", 13), text_color="#B9D4EE").pack()
            self.palabras(self.zona_feedback, [(t, "#58CC02") for t in f["frase"].split()], tam=22)
        self.mensaje(*(("Perfect!", "#58CC02"), ("Almost! Just one character off.", "#E0A100"),
                       ("Not quite.", "#FF4B4B"))[min(d, 2)])
        self.lbl_msg.configure(text=f"{self.lbl_msg.cget('text')}  +{pts} pts")
        self.sumar_a_marcador()

    # ---- FASE 4: PRONUNCIACION (shadowing) -----
    def fase4(self):
        cuerpo = self.base(4, "Pronunciation")
        f = self.actual()
        self.imagen(cuerpo)
        self.intentos, self.terminado, self.mejor_pct, self.mejor_pts = 0, False, -1, 0
        self.lbl_info = ctk.CTkLabel(cuerpo, text="", font=("Arial", 15), text_color="#B9D4EE")
        self.lbl_info.pack()
        self.info_base = "Listen, then press Record and say the phrase out loud"
        self.info(self.info_base, 0, INTENTOS_VOZ)
        self.zona_frase = self.caja_blanca(cuerpo, 96)
        self.pintar_frase([(t, "#4B4B4B") for t in f["frase"].split()])

        self.boton("🔊 Listen", lambda: self.reproducir(), ancho=120)
        self.btn_grabar = self.boton("🎤 Record", self.grabar, "#FFC800", "#E5B200", 120, text_color="#4B4B4B")
        self.btn_skip = self.boton_saltar(lambda: self.saltar("pron", lambda: self.siguiente(True)))
        self.btn_next = self.boton("Finish" if self.indice == len(self.ronda) - 1 else "Next ->", self.siguiente, ancho=120, state="disabled")
        self.etiqueta_mensaje(cuerpo)                 # el mensaje va DEBAJO de los botones
        self.reproducir(silencioso=True)

    def pintar_frase(self, pares):
        for w in self.zona_frase.winfo_children():
            w.destroy()
        interior = ctk.CTkFrame(self.zona_frase, fg_color="transparent")
        interior.pack(expand=True)
        self.palabras(interior, pares, tam=28)

    def grabar(self):
        if self.terminado or self.btn_grabar.cget("state") == "disabled":
            return
        try:
            pygame.mixer.music.stop()      # que el audio modelo no entre al microfono
        except Exception:
            pass
        self.mensaje("🎤 Listening... say the phrase now.", "#F1F7FF")
        self.btn_grabar.configure(state="disabled")
        en_segundo_plano(self.btn_grabar, escuchar, self._fin_grabar)

    def _fin_grabar(self, resultado, error):
        self.btn_grabar.configure(state="normal")
        if error is not None:
            if not isinstance(error, ErrorVoz):
                error = ErrorVoz("Could not recognize your voice. Try again.", True)
            if error.cuenta:
                self.contar_intento_voz(error.mensaje)
            else:
                self.mensaje(error.mensaje, "#FF4B4B")
            return
        texto, confianza = resultado
        pct, pares = evaluar_pronunciacion(self.actual()["frase"], texto, confianza)
        pts = puntos_pronunciacion(pct)
        self.intentos += 1
        self.info(self.info_base, self.intentos, INTENTOS_VOZ)
        self.pintar_frase(pares)
        if pct > self.mejor_pct:
            self.mejor_pct, self.mejor_pts = pct, pts
        color = "#58CC02" if pts == PUNTOS_VOZ[0] else "#E0A100" if pts == PUNTOS_VOZ[1] else "#FF4B4B"
        resumen = f"Pronunciation: {pct}%  ·  +{pts} pts"
        if pct >= UMBRAL_VERDE or self.intentos >= INTENTOS_VOZ:
            self.terminar_voz(resumen + (f"  (best: +{self.mejor_pts})" if self.mejor_pts != pts else ""), color)
        else:
            self.mensaje(resumen + f"  —  try again ({INTENTOS_VOZ - self.intentos} left)", color)

    def contar_intento_voz(self, mensaje):
        self.intentos += 1
        self.info(self.info_base, self.intentos, INTENTOS_VOZ)
        if self.intentos >= INTENTOS_VOZ:
            self.terminar_voz(mensaje + f"  Attempts used. Points for this step: +{max(0, self.mejor_pts)}", "#FF4B4B")
        else:
            self.mensaje(mensaje + f"  ({INTENTOS_VOZ - self.intentos} left)", "#FF4B4B")

    def terminar_voz(self, texto, color):
        self.terminado = True
        self.puntos[self.indice]["pron"] = max(0, self.mejor_pts)
        self.btn_grabar.configure(state="disabled", fg_color="#E2E8F0")
        self.btn_skip.configure(state="disabled")
        self.btn_next.configure(state="normal")
        self.mensaje(texto, color)
        self.sumar_a_marcador()

    def siguiente(self, forzar=False):
        """Pasa a la siguiente frase (o a los resultados). forzar=True lo usa 'Skip'."""
        if not (self.terminado or forzar):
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
        self.guardar_estados()
        guardar_progreso(self.app.correo, self.app.nombre_usuario, "common_phrases", nota)   # mejor nota de ronda (panel del admin)

        # Nivel completo (todas Dominadas) -> se desbloquea el siguiente nivel que tenga frases
        completo = all(f["estado"] == ESTADO_OK for f in self.frases if f["nivel"] == self.nivel)
        siguiente = next((k for k in NIVELES[NIVELES.index(self.nivel) + 1:] if any(f["nivel"] == k for f in self.frases)), None)

        c = self.pantalla("<- Main Menu", self.app.flash_cards)
        if nota >= 80:
            texto, color = f"Congratulations! You scored {nota}/100!", "#58CC02"
        elif nota >= 50:
            texto, color = f"Well done! You scored {nota}/100.", "#024A6B"
        else:
            texto, color = f"Keep practicing! You scored {nota}/100.", "#FF4B4B"
        cuerpo = ctk.CTkFrame(c, fg_color="transparent")
        cuerpo.pack(expand=True)
        izq = ctk.CTkFrame(cuerpo, fg_color="transparent")
        izq.pack(side="left", padx=30)
        burbuja = ctk.CTkFrame(izq, fg_color="white", corner_radius=20, border_width=3, border_color="#E2E8F0")
        burbuja.pack()
        ctk.CTkLabel(burbuja, text=texto, font=("Arial", 26, "bold"), text_color=color, wraplength=440).pack(padx=28, pady=22)
        ctk.CTkLabel(izq, text="▼", font=("Arial", 22), text_color="#E2E8F0").pack()
        self.img_mascota = self.app.cargar_mascota()          # Tilcayo (la misma del resto del programa)
        if self.img_mascota:
            ctk.CTkLabel(izq, image=self.img_mascota, text="").pack()

        der = ctk.CTkFrame(cuerpo, fg_color="white", corner_radius=20, border_width=2, border_color="#E2E8F0")
        der.pack(side="left", padx=30)
        ctk.CTkLabel(der, text="Round summary", font=("Arial", 18, "bold"), text_color="#4B4B4B").pack(padx=24, pady=(16, 8))
        for i, frase in enumerate(self.ronda, start=1):
            total, dominada = frase["puntos_ult"], frase["puntos_ult"] >= UMBRAL_DOMINADA
            fila = ctk.CTkFrame(der, fg_color="transparent")
            fila.pack(fill="x", padx=24, pady=3)
            corto = frase["frase"] if len(frase["frase"]) <= 34 else frase["frase"][:31] + "..."
            ctk.CTkLabel(fila, text=f"{i}. {corto}", font=("Arial", 14), text_color="#4B4B4B", anchor="w", width=260).pack(side="left")
            ctk.CTkLabel(fila, text=f"{total}/{MAX_POR_FRASE}", font=("Arial", 14, "bold"), text_color="#4B4B4B", width=50).pack(side="left")
            ctk.CTkLabel(fila, text="Mastered ✓" if dominada else "To review ↻", width=100, font=("Arial", 13, "bold"),
                         text_color="#58CC02" if dominada else "#FF4B4B").pack(side="left")
        if completo and siguiente:
            ctk.CTkLabel(der, text=f"🎉 Level complete! {NOMBRES_NIVEL[siguiente]} unlocked.", font=("Arial", 15, "bold"),
                         text_color="#58CC02").pack(pady=(8, 0))
        ctk.CTkLabel(der, text="", height=8).pack()

        # Un solo boton: seguir en el mismo nivel, o pasar al siguiente si ya lo completaste
        destino = siguiente if (completo and siguiente) else self.nivel
        etiqueta = f"Continue to {NOMBRES_NIVEL[destino]}" if destino != self.nivel else f"Keep practicing in {NOMBRES_NIVEL[destino]}"
        ctk.CTkButton(c, text=etiqueta, command=lambda: self.nueva_ronda(destino), width=320, height=50,
                      fg_color="#58CC02", hover_color="#46A302", font=("Arial", 16, "bold")).pack(pady=(0, 36))

#  FIN DEL BLOQUE: COMMON PHRASES 


# INICIO DEL BLOQUE: PROGRESS  

CARPETA_APP = os.path.dirname(os.path.abspath(__file__))
ARCHIVO_FLASH = "progreso_flashcards.csv"
CAMPOS_FLASH = ["correo", "verbo", "nivel", "aciertos", "intentos", "ultima_actividad"]
ARCHIVO_FRASES_USUARIO = "progreso_common_phrases.csv"      # el mismo que escribe Common Phrases
ARCHIVO_ORDERING = "progreso_ordering.csv"
ARCHIVO_CANCIONES = "progreso_canciones.json"
NIVELES_SENTENCES = ("Basic", "Medium", "Advanced")          # columnas basic / medium / advanced


def registrar_flashcard(correo, verbo, nivel, acierto):
    """Suma un intento (y un acierto si acierto=True) del verbo para este usuario. Una fila por usuario y verbo."""
    if not correo or not verbo or correo.strip().lower() == ADMIN_CORREO:
        return
    ruta, clave = os.path.join(CARPETA_APP, ARCHIVO_FLASH), correo.strip().lower()
    try:
        filas = leer_csv(ruta)
        fila = next((f for f in filas if f.get("correo", "").lower() == clave and f.get("verbo", "").lower() == verbo.lower()), None)
        if fila is None:
            fila = {"correo": clave, "verbo": verbo}
            filas.append(fila)
        fila["nivel"] = nivel
        fila["intentos"] = _entero(fila.get("intentos")) + 1
        fila["aciertos"] = _entero(fila.get("aciertos")) + (1 if acierto else 0)
        fila["ultima_actividad"] = datetime.now().strftime("%Y-%m-%d %H:%M")
        escribir_csv(ruta, CAMPOS_FLASH, filas)
    except Exception as error:          # p. ej. el CSV abierto en Excel: la app no se cae por esto
        print("Could not save flash card progress:", error)


def nivel_progreso(nombre, hechos, total, nota, extra=""):
    """Una fila de la pantalla: % completado (hechos/total) y nota 0-100 (None si no hay datos)."""
    return {"nombre": nombre, "pct": min(100, round(hechos * 100 / total)) if total else 0,
            "nota": None if nota is None else round(nota), "extra": extra}


def metricas(resumen):
    """Promedio de notas, avance medio y niveles completados de un usuario (sale de resumen())."""
    niveles = [n for m in resumen for n in m["niveles"]]
    notas = [n["nota"] for n in niveles if n["nota"] is not None]
    pcts = [n["pct"] for n in niveles if n["pct"] is not None]
    return {"promedio": round(sum(notas) / len(notas)) if notas else 0,              # solo los niveles jugados
            "total_score": round(sum(notas) / len(niveles)) if niveles else 0,       # todos los niveles (sin jugar = 0): para el ranking
            "avance": round(sum(pcts) / len(pcts)) if pcts else 0,
            "completos": sum(1 for p in pcts if p == 100), "total": len(pcts)}


class DatosProgreso:
    """Lee UNA vez los archivos de progreso de todos los modulos y arma el resumen de cualquier usuario."""

    def __init__(self, app):
        self.app = app

        def agrupar(filas):
            grupos = {}
            for f in filas:
                grupos.setdefault(f.get("correo", "").lower(), []).append(f)
            return grupos

        self.flash = agrupar(leer_csv(os.path.join(CARPETA_APP, ARCHIVO_FLASH)))
        self.frases = agrupar(leer_csv(os.path.join(CARPETA_APP, ARCHIVO_FRASES_USUARIO)))
        self.ordering = {f.get("correo", "").lower(): f for f in leer_csv(os.path.join(CARPETA_APP, ARCHIVO_ORDERING))}
        self.general = {f.get("correo", "").lower(): f for f in leer_csv(ARCHIVO_PROGRESO)}
        try:
            with open(os.path.join(CARPETA_APP, ARCHIVO_CANCIONES), "r", encoding="utf-8") as archivo:
                self.canciones = json.load(archivo)
        except (OSError, ValueError):
            self.canciones = {}
        self.verbos = {n: sum(1 for v in app.verbos_todos if v.get("nivel") == n) for n in NIVELES}
        self.total_frases = {n: 0 for n in NIVELES}
        try:                                    # solo para contar cuantas frases hay en cada nivel
            modulo = CommonPhrases(app)
            modulo.cargar()
            for f in modulo.frases:
                self.total_frases[f["nivel"]] += 1
        except (OSError, ValueError, NameError):
            pass

    def resumen(self, correo):
        """[{modulo, icono, niveles:[{nombre, pct, nota, extra}]}] en el mismo orden que el menu principal."""
        c = correo.strip().lower()
        return [self.flashcards(c), self.sentences(c), self.questions(c), self.common_phrases(c), self.songs(correo)]

    def flashcards(self, c):
        filas, niveles = self.flash.get(c, []), []
        for n in NIVELES:
            del_nivel = [f for f in filas if normalizar_nivel(f.get("nivel")) == n]
            intentos = sum(_entero(f.get("intentos")) for f in del_nivel)
            aciertos = sum(_entero(f.get("aciertos")) for f in del_nivel)
            dominados = sum(1 for f in del_nivel if _entero(f.get("aciertos")) > 0)
            niveles.append(nivel_progreso(NOMBRES_NIVEL[n], dominados, self.verbos[n], aciertos * 100 / intentos if intentos else None))
        return {"modulo": "Flash Cards", "icono": "🃏", "niveles": niveles}

    def sentences(self, c):
        fila = self.ordering.get(c)
        mejores = [_entero(fila.get(k)) for k in ("basic", "medium", "advanced")] if fila else [0, 0, 0]
        abierto = (_entero(fila.get("nivel_desbloqueado")) or 1) if fila else 1
        niveles = []
        for i, (nombre, mejor) in enumerate(zip(NIVELES_SENTENCES, mejores), start=1):
            completado = i < abierto or mejor > 0          # termino el nivel al menos una vez
            niveles.append(nivel_progreso(nombre, 1 if completado else 0, 1, mejor * 10 if completado else None))
        return {"modulo": "Sentences", "icono": "🧩", "niveles": niveles}

    def questions(self, c):
        # Questions and Answers solo guarda un total (progreso_usuarios.csv): no hay avance por nivel
        valor = (self.general.get(c) or {}).get("questions", "")
        maximo = PUNTOS_MAXIMOS["questions"]
        puntos = _entero(valor) if str(valor).strip() != "" else None
        nivel = {"nombre": "Overall", "pct": None, "extra": "" if puntos is None else f"{puntos}/{maximo} pts",
                 "nota": None if puntos is None else round(min(puntos, maximo) * 100 / maximo)}
        return {"modulo": "Questions and Answers", "icono": "💬", "niveles": [nivel]}

    def common_phrases(self, c):
        filas, niveles = self.frases.get(c, []), []
        for n in NIVELES:
            del_nivel = [f for f in filas if normalizar_nivel(f.get("nivel")) == n]
            dominadas = sum(1 for f in del_nivel if f.get("estado") == "Dominada")
            puntajes = [_entero(f.get("puntaje")) * 100 / 20 for f in del_nivel]     # cada frase vale 20 pts
            niveles.append(nivel_progreso(NOMBRES_NIVEL[n], dominadas, self.total_frases[n],
                                          sum(puntajes) / len(puntajes) if puntajes else None))
        return {"modulo": "Common Phrases", "icono": "🗣", "niveles": niveles}

    def songs(self, correo):
        datos_usuario = self.canciones.get(correo) or next(
            (v for k, v in self.canciones.items() if k.lower() == correo.lower()), {})
        niveles = []
        for cancion in self.app.canciones_configuracion():
            d = datos_usuario.get(cancion["id"], {})
            punt = d.get("puntuaciones", [])
            total = d.get("total_frases") or len(punt)
            pct = 100 if d.get("completada") else (round(len(punt) * 100 / total) if total else 0)
            nota = sum(punt) / total if punt and total else None            # misma formula que puntuacion_nivel()
            niveles.append(nivel_progreso(cancion["nivel"].title(), pct, 100, nota, cancion["nombre"]))
        return {"modulo": "Songs", "icono": "🎵", "niveles": niveles}


class ModuloProgreso:
    """Pantallas: mi progreso (abrir) y ranking de usuarios (ranking)."""

    def __init__(self, app):
        self.app = app

    def abrir(self):
        self.mostrar(self.app.correo, self.app.nombre_usuario, propio=True)

    # ---- piezas ------------------------------------------------------------------
    def cabecera(self, titulo, subtitulo, texto_izq, cmd_izq, texto_der=None, cmd_der=None):
        c = self.app.container
        header = ctk.CTkFrame(c, fg_color="#9DDCF7", height=140, corner_radius=0)
        header.pack(fill="x")
        header.pack_propagate(False)
        top = ctk.CTkFrame(header, fg_color="transparent")
        top.pack(fill="x", padx=30, pady=(14, 0))
        for texto, cmd, lado in ((texto_izq, cmd_izq, "left"), (texto_der, cmd_der, "right")):
            if texto:
                ctk.CTkButton(top, text=texto, command=cmd, fg_color="transparent", border_color="#0B2A4A",
                              border_width=2, hover_color="#7CC8EA", text_color="#0B2A4A",
                              width=150, height=32).pack(side=lado)
        caja = ctk.CTkFrame(header, fg_color="transparent")
        caja.pack(expand=True)
        ctk.CTkLabel(caja, text=titulo, font=("Arial", 32, "bold"), text_color="#0B2A4A").pack()
        ctk.CTkLabel(caja, text=subtitulo, font=("Arial", 14), text_color="#1D4E7A").pack()

    def barra(self, parent, valor, ancho=190):
        b = ctk.CTkProgressBar(parent, width=ancho, height=12, corner_radius=6, fg_color="#1C3D66",
                               progress_color="#58CC02" if valor >= 100 else "#00D4FF")
        b.set(max(0, min(1, valor / 100)))
        return b

    def tarjeta_modulo(self, parent, fila, col, modulo):
        tarjeta = ctk.CTkFrame(parent, fg_color="#12294A", corner_radius=18, border_width=2, border_color="#25456F")
        tarjeta.grid(row=fila, column=col, padx=12, pady=10, sticky="nsew")
        ctk.CTkLabel(tarjeta, text=f"{modulo['icono']}  {modulo['modulo']}", font=("Arial", 19, "bold"),
                     text_color="#F1F7FF").pack(anchor="w", padx=20, pady=(16, 8))
        for n in modulo["niveles"]:
            linea = ctk.CTkFrame(tarjeta, fg_color="transparent")
            linea.pack(fill="x", padx=20, pady=4)
            ctk.CTkLabel(linea, text=n["nombre"], font=("Arial", 14, "bold"), text_color="#F1F7FF", width=95, anchor="w").pack(side="left")
            self.barra(linea, n["pct"] if n["pct"] is not None else (n["nota"] or 0)).pack(side="left", padx=(0, 10))
            ctk.CTkLabel(linea, text=f"{n['pct']}%" if n["pct"] is not None else (n["extra"] or "—"), font=("Arial", 13, "bold"),
                         text_color="#00D4FF", width=70, anchor="w").pack(side="left")
            ctk.CTkLabel(linea, text=f"Score {n['nota']}" if n["nota"] is not None else "Score —", font=("Arial", 13),
                         text_color="#8FB3D9", width=80, anchor="w").pack(side="left")
            if n["extra"] and n["pct"] is not None:
                ctk.CTkLabel(linea, text=n["extra"], font=("Arial", 12), text_color="#8FB3D9", anchor="w").pack(side="left", padx=(6, 0))
        ctk.CTkLabel(tarjeta, text="", height=8).pack()

    # ---- mi progreso (o el de otro usuario, desde el ranking) -------------------------
    def mostrar(self, correo, nombre, propio=True, datos=None):
        app = self.app
        app.limpiar_pantalla()
        app.container.configure(fg_color="#091A2E")
        datos = datos or DatosProgreso(app)
        resumen = datos.resumen(correo)
        m = metricas(resumen)

        if propio:
            self.cabecera(nombre, "Your learning progress", "<- Main Menu", app.flash_cards, "View other users", self.ranking)
        else:
            self.cabecera(nombre, "Learning progress", "<- Ranking", self.ranking)

        fichas = ctk.CTkFrame(app.container, fg_color="transparent")
        fichas.pack(pady=(18, 4))
        for titulo, valor in (("Overall progress", f"{m['avance']}%"), ("Average score", str(m["promedio"])),
                              ("Levels completed", f"{m['completos']}/{m['total']}")):
            ficha = ctk.CTkFrame(fichas, fg_color="#12294A", corner_radius=14, border_width=2, border_color="#25456F")
            ficha.pack(side="left", padx=10)
            ctk.CTkLabel(ficha, text=valor, font=("Arial", 26, "bold"), text_color="#00D4FF").pack(padx=34, pady=(8, 0))
            ctk.CTkLabel(ficha, text=titulo, font=("Arial", 12), text_color="#8FB3D9").pack(pady=(0, 8))

        cuerpo = ctk.CTkScrollableFrame(app.container, fg_color="transparent")
        cuerpo.pack(fill="both", expand=True, padx=40, pady=(6, 16))
        cuerpo.grid_columnconfigure((0, 1), weight=1, uniform="col")
        for i, modulo in enumerate(resumen):
            self.tarjeta_modulo(cuerpo, i // 2, i % 2, modulo)

    # ---- ranking de todos los usuarios ---------------------------------------------------
    def ranking(self):
        app = self.app
        app.limpiar_pantalla()
        app.container.configure(fg_color="#091A2E")
        datos = DatosProgreso(app)
        alumnos = []
        for u in leer_csv("usuarios.csv"):
            correo = u.get("correo", "")
            if correo and correo.strip().lower() != ADMIN_CORREO:
                alumnos.append((u.get("nombre") or correo, correo, metricas(datos.resumen(correo))))
        # mejor nota promedio de TODOS los niveles (sin jugar = 0) primero; si empatan, quien completo mas niveles
        alumnos.sort(key=lambda a: (-a[2]["total_score"], -a[2]["completos"], -a[2]["avance"], a[0].lower()))

        self.cabecera("Ranking", "Score = average of all levels (levels not played count as 0), then levels completed",
                      "<- My progress", self.abrir)
        titulos = ctk.CTkFrame(app.container, fg_color="transparent")
        titulos.pack(fill="x", padx=70, pady=(16, 0))
        for texto, ancho in (("#", 50), ("Student", 260), ("Score", 100), ("Levels done", 110), ("Progress", 230)):
            ctk.CTkLabel(titulos, text=texto, font=("Arial", 13, "bold"), text_color="#8FB3D9", width=ancho, anchor="w").pack(side="left")

        lista = ctk.CTkScrollableFrame(app.container, fg_color="transparent")
        lista.pack(fill="both", expand=True, padx=60, pady=(4, 16))
        if not alumnos:
            ctk.CTkLabel(lista, text="No students registered yet.", font=("Arial", 16), text_color="#8FB3D9").pack(pady=30)
        for puesto, (nombre, correo, m) in enumerate(alumnos, start=1):
            yo = correo.strip().lower() == app.correo.strip().lower()
            fila = ctk.CTkFrame(lista, fg_color="#173A63" if yo else "#12294A", corner_radius=14, border_width=2,
                                border_color="#00D4FF" if yo else "#25456F")
            fila.pack(fill="x", pady=5)
            medalla = {1: "🥇", 2: "🥈", 3: "🥉"}.get(puesto, f"{puesto}")
            ctk.CTkLabel(fila, text=medalla, font=("Arial", 20, "bold"), text_color="#F1F7FF", width=50, anchor="w").pack(side="left", padx=(16, 0), pady=12)
            ctk.CTkLabel(fila, text=nombre + ("  (you)" if yo else ""), font=("Arial", 16, "bold"), text_color="#F1F7FF",
                         width=260, anchor="w").pack(side="left")
            ctk.CTkLabel(fila, text=str(m["total_score"]), font=("Arial", 18, "bold"), text_color="#00D4FF", width=100, anchor="w").pack(side="left")
            ctk.CTkLabel(fila, text=f"{m['completos']}/{m['total']}", font=("Arial", 15), text_color="#F1F7FF", width=110, anchor="w").pack(side="left")
            barra = ctk.CTkFrame(fila, fg_color="transparent", width=230)
            barra.pack(side="left")
            self.barra(barra, m["avance"], 150).pack(side="left")
            ctk.CTkLabel(barra, text=f"{m['avance']}%", font=("Arial", 13, "bold"), text_color="#8FB3D9").pack(side="left", padx=8)
            ctk.CTkButton(fila, text="View", width=80, height=30, fg_color="transparent", border_width=2, border_color="#00D4FF",
                          text_color="#00D4FF", hover_color="#0B6E8F",
                          command=lambda c=correo, n=nombre: self.mostrar(c, n, propio=False, datos=datos)).pack(side="right", padx=16)


#  FIN DEL BLOQUE: PROGRESS  


class AppPrincipal(ctk.CTk):
    def __init__(self, correo, nombre):
        super().__init__()
        self.correo = correo
        self.nombre_usuario = nombre
        self.sesion_cerrada = False

        self.title("English Learning")
        self.after(10, lambda: self.state("zoomed"))

        self.carpeta_base = os.path.dirname(os.path.abspath(__file__))

        self.verbos_todos = cargar_verbos_csv("verbos.csv")   # todos los verbos del CSV
        self.verbos = []                                     # baraja de la ronda actual (máx. MAX_TARJETAS)

        self.indice_actual = 0
        self.max_completado = 0
        self.modo_repaso = False   # True tras pulsar "Repasar": solo se ve el audio
        self.imgs_activas = {}
        
        # VARIABLES DE ESTADO Y PUNTUACIÓN
        self.puntaje = 0
        self.intentos_fallidos_voz = 0
        self.escrito_correcto = False  # Indica si ya superó la prueba escrita
        self.oral_correcto = False     # Indica si ya superó la prueba oral

        self.container = ctk.CTkFrame(self, fg_color="#062C3F")
        self.container.pack(fill="both", expand=True)

        if self.correo.strip().lower() == ADMIN_CORREO:
            self.abrir_panel_admin()      # el administrador entra directo a su panel
        else:
            self.flash_cards()
        
    def cerrar_sesion(self):
        self.sesion_cerrada = True
        self.destroy()


# PANTALLA PRINCIPAL DE MÓDULOS

    def flash_cards(self):
        """Menú principal (oscuro, con tarjetas que brillan en celeste eléctrico)."""
        self.limpiar_pantalla()
        self.container.configure(fg_color="#071C3A")

        hoy = datetime.now()
        fecha = f"{DIAS[hoy.weekday()]}, {MESES[hoy.month - 1]} {hoy.day}"

        # CABECERA: un Canvas con la imagen "header" de fondo. Los textos y el boton se dibujan SOBRE la imagen
        # (create_text / create_polygon), asi son realmente transparentes: no hay cajas de color alrededor.
        header = tk.Canvas(self.container, height=170, highlightthickness=0, bd=0, bg="#9CCBF4")
        header.pack(fill="x")
        ruta_header = next((os.path.join(self.carpeta_base, "header" + e) for e in (".png", ".jpg", ".jpeg", ".webp")
                            if os.path.exists(os.path.join(self.carpeta_base, "header" + e))), None)
        try:
            img_header = Image.open(ruta_header).convert("RGB") if ruta_header else fondo_cabecera(1044, 155)
        except Exception:
            img_header = fondo_cabecera(1044, 155)
        self._ajuste_header = None

        def dibujar():
            """Dibuja imagen + textos + boton. La imagen se escala al ANCHO de la ventana sin deformarse."""
            try:
                ancho = int(header.winfo_width())
                if ancho < 100:
                    return
                escala = ancho / img_header.size[0]
                alto = max(110, round(img_header.size[1] * escala))
                header.configure(height=alto)
                foto = ImageTk.PhotoImage(img_header.resize((ancho, alto), Image.LANCZOS))
                header.foto = foto                                   # referencia: si no, Tk borra la imagen
                f = max(0.85, min(1.6, escala))                      # factor para agrandar textos y boton
                header.delete("all")
                header.create_image(0, 0, image=foto, anchor="nw")

                y = alto * 0.20
                nombre = header.create_text(ancho * 0.027, y, text=f"Hello {self.nombre_usuario}!", anchor="w",
                                            font=("Arial", int(17 * f), "bold"), fill="#0B2A5A")
                x_fin = header.bbox(nombre)[2]
                header.create_line(x_fin + 14, y - 12 * f, x_fin + 14, y + 12 * f, fill="#5C8FC0")
                header.create_text(x_fin + 28, y, text=fecha, anchor="w", font=("Arial", int(13 * f)), fill="#0B2A5A")

                header.create_text(ancho / 2, alto * 0.56, text="LEARN ENGLISH FAST!", anchor="center",
                                   font=("Arial", int(30 * f), "bold"), fill="#022150")
                header.create_text(ancho / 2, alto * 0.80, text="You can do it!", anchor="center",
                                   font=("Arial", int(14 * f)), fill="#02357A")

                # Boton Log out: rectangulo redondeado dibujado en el canvas (con "tags" para el clic y el hover)
                bw, bh = 108 * f, 40 * f
                x2 = ancho - ancho * 0.015
                x1, y1, y2 = x2 - bw, alto * 0.23 - bh / 2, alto * 0.23 + bh / 2
                r = bh / 2
                pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
                       x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
                fondo_btn = header.create_polygon(pts, smooth=True, fill="#00499F", outline="", tags="salir")
                header.create_text((x1 + x2) / 2, (y1 + y2) / 2, text="Log out ➜", fill="white",
                                   font=("Arial", int(13 * f), "bold"), tags="salir")

                def entrar(_e):
                    header.itemconfigure(fondo_btn, fill="#003A80")
                    header.configure(cursor="hand2")

                def salir(_e):
                    header.itemconfigure(fondo_btn, fill="#00499F")
                    header.configure(cursor="")

                header.tag_bind("salir", "<Enter>", entrar)
                header.tag_bind("salir", "<Leave>", salir)
                header.tag_bind("salir", "<Button-1>", lambda e: self.cerrar_sesion())
            except Exception:
                pass

        def al_cambiar(_e=None):
            if self._ajuste_header:
                self.after_cancel(self._ajuste_header)
            self._ajuste_header = self.after(100, dibujar)

        header.bind("<Configure>", al_cambiar)
        self.after(30, dibujar)

        # TITULO DE SECCION con barrita azul a la izquierda
        seccion = ctk.CTkFrame(self.container, fg_color="transparent")
        seccion.pack(anchor="w", padx=70, pady=(24, 0))
        ctk.CTkFrame(seccion, fg_color="#2196F3", width=4, height=24, corner_radius=2).pack(side="left", padx=(0, 10))
        ctk.CTkLabel(seccion, text="Your 6 ways to learn English", font=("Arial", 18, "bold"),
                     text_color="#F1F7FF").pack(side="left")

        # TARJETAS (3 columnas x 2 filas)
        grid = ctk.CTkFrame(self.container, fg_color="transparent")
        grid.pack(expand=True, fill="both", padx=60, pady=(8, 30))
        grid.grid_columnconfigure((0, 1, 2), weight=1, uniform="col")
        grid.grid_rowconfigure((0, 1), weight=1, uniform="row")

        modulos = [
            ("🃏", "Flash Cards",  self.entrar_flashcards),
            ("🧩", "Sentences",  self.ordering_sentences),
            ("💬", "Questions and Answers", self.questions_answers),
            ("🗣", "Common Phrases",  self.common_phrases),
            ("🎵", "Songs", self.open_songs),
            ("📈", "Progress",  self.progress),
        ]
        for i, (icono, titulo, cmd) in enumerate(modulos):
            self._crear_tarjeta(grid, i // 3, i % 3, icono, titulo, cmd)

    def _crear_tarjeta(self, grid, fila, col, icono, titulo, cmd):
        """Tarjeta azul de UN solo frame redondeado (sin marcos anidados, asi no quedan esquinas cuadradas).
        Al pasar el mouse solo cambia el color del borde."""
        tarjeta = ctk.CTkFrame(grid, fg_color="#0E3A73", corner_radius=22, border_width=3, border_color="#2F7FD0")
        tarjeta.grid(row=fila, column=col, padx=14, pady=12, sticky="nsew")
        halo = tarjeta          # (se mantiene el nombre para el codigo de hover de abajo)

        # icono y titulo juntos, centrados en la tarjeta (place con relx/rely = 0.5)
        centro = ctk.CTkFrame(tarjeta, fg_color="transparent")
        centro.place(relx=0.5, rely=0.5, anchor="center")
        # circulo del icono: un solo frame con borde grueso (el borde hace de anillo)
        circulo = ctk.CTkFrame(centro, fg_color="#2A8CF5", corner_radius=34, width=68, height=68,
                               border_width=5, border_color="#1B4F96")
        circulo.pack()
        circulo.pack_propagate(False)
        ctk.CTkLabel(circulo, text=icono, font=("Arial", 26), text_color="white").pack(expand=True)
        ctk.CTkLabel(centro, text=titulo, font=("Arial", 18, "bold"), text_color="#F1F7FF",
                     wraplength=240, justify="center").pack(pady=(10, 0))

        def dentro():
            try:
                w = tarjeta.winfo_containing(*tarjeta.winfo_pointerxy())
                while w is not None:
                    if w == halo:
                        return True
                    w = w.master
            except Exception:
                pass
            return False

        def encender(_e=None):
            tarjeta.configure(border_color="#7CC0FF")       # solo el borde: no se cambia el fondo (evita esquinas raras)

        def apagar(_e=None):
            if not dentro():
                tarjeta.configure(border_color="#2F7FD0")

        def todos(w):
            yield w
            for h in w.winfo_children():
                yield from todos(h)

        for w in todos(halo):
            w.bind("<Enter>", encender, add="+")
            w.bind("<Leave>", lambda e: self.after(30, apagar), add="+")
            w.bind("<Button-1>", lambda e: cmd(), add="+")
            try:
                w.configure(cursor="hand2")
            except Exception:
                pass


# VENTANA DE FLASHCARDS

    def ronda_completa(self):
        total = len(self.verbos)
        return total > 0 and self.max_completado >= total

    def elegir(self, candidatos, cantidad, previos):
        """Elige 'cantidad' verbos al azar, dando prioridad a los que no salieron en la ronda anterior."""
        nuevos = [v for v in candidatos if v["verbo"] not in previos]
        repetidos = [v for v in candidatos if v["verbo"] in previos]
        random.shuffle(nuevos)
        random.shuffle(repetidos)
        return (nuevos + repetidos)[:cantidad]

    def nueva_baraja(self):
        previos = {v["verbo"] for v in self.verbos}
        baraja = []

        # 5 de cada nivel (al azar dentro de cada nivel)
        for nivel in NIVELES:
            grupo = [v for v in self.verbos_todos if v["nivel"] == nivel]
            baraja.extend(self.elegir(grupo, TARJETAS_POR_NIVEL, previos))

        # Si algún nivel tiene menos de 5 verbos (o el CSV aún no tiene niveles), se completa con otros
        total = min(MAX_TARJETAS, len(self.verbos_todos))
        if len(baraja) < total:
            ya = {v["verbo"] for v in baraja}
            resto = [v for v in self.verbos_todos if v["verbo"] not in ya]
            baraja.extend(self.elegir(resto, total - len(baraja), previos))

        # Orden de dificultad: básicos -> intermedios -> avanzados (sin nivel, al final)
        baraja.sort(key=lambda v: NIVELES.index(v["nivel"]) if v["nivel"] in NIVELES else len(NIVELES))

        self.verbos = baraja
        self.indice_actual = 0
        self.max_completado = 0
        self.modo_repaso = False
        self.puntaje = 0

    def entrar_flashcards(self):
        if not self.verbos or self.ronda_completa():
            self.nueva_baraja()
        self.abrir_modulo_flashcards()

    def otra_ronda(self):
        self.nueva_baraja()
        self.abrir_modulo_flashcards()

    def repasar_baraja(self):
        self.indice_actual = 0
        self.modo_repaso = True
        self.abrir_modulo_flashcards()

    def mensaje_final(self):
        """Mensaje de Tilcayo y color según la nota final (sobre 15)."""
        p = self.puntaje
        if p >= 13:
            return "Congratulations! You did great!", "#58CC02"
        if p > 5:
            return "Well done! Keep it up!", "#024A6B"
        return "Study more! You can do it!", "#FF4B4B"

    def cargar_mascota(self):
        """Carga tilcayo.png (carpeta principal) respetando su proporción. Devuelve None si no existe."""
        for ext in (".png", ".webp", ".jpg", ".jpeg"):
            ruta = os.path.join(self.carpeta_base, f"tilcayo{ext}")
            if os.path.exists(ruta):
                try:
                    img = Image.open(ruta)
                    w, h = img.size
                    escala = min(340 / w, 280 / h)
                    tam = (max(1, int(w * escala)), max(1, int(h * escala)))
                    return ctk.CTkImage(light_image=img, dark_image=img, size=tam)
                except Exception:
                    return None
        return None

    def mostrar_resultado(self):
        """Fin de ronda: se oculta el juego y Tilcayo da el mensaje según la nota."""
        guardar_progreso(self.correo, self.nombre_usuario, "flashcards", self.puntaje)       
        self.frame_juego.pack_forget()
        for w in self.frame_resultado.winfo_children():
            w.destroy()

        texto, color = self.mensaje_final()
        burbuja = ctk.CTkFrame(
            self.frame_resultado, fg_color="white", corner_radius=20,
            border_width=3, border_color="#E2E8F0"
        )
        burbuja.pack()
        ctk.CTkLabel(
            burbuja, text=texto, font=("Arial", 26, "bold"), text_color=color, wraplength=520
        ).pack(padx=30, pady=(18, 6))
        ctk.CTkLabel(
            burbuja, text=f"Score: {self.puntaje} / {len(self.verbos)}",
            font=("Arial", 18, "bold"), text_color="#4B4B4B"
        ).pack(padx=30, pady=(0, 18))
        ctk.CTkLabel(self.frame_resultado, text="▼", font=("Arial", 22), text_color="#E2E8F0").pack()

        self.img_mascota = self.cargar_mascota()
        if self.img_mascota:
            ctk.CTkLabel(self.frame_resultado, image=self.img_mascota, text="").pack()

        if not self.frame_fin.winfo_manager():
            self.frame_fin.pack(side="bottom", pady=(0, 30))
        self.frame_resultado.pack(expand=True)

    def actualizar_panel_fin(self):
        if not self.ronda_completa():
            self.frame_fin.pack_forget()
            return
        if self.modo_repaso:
            # Repaso: se queda el carrusel (solo audio) y debajo las opciones
            if not self.frame_fin.winfo_manager():
                self.frame_fin.pack(side="bottom", pady=(0, 30))
        else:
            self.mostrar_resultado()

    def abrir_modulo_flashcards(self):
        self.limpiar_pantalla()

        if not self.verbos:
            messagebox.showwarning("No Data", "The verbos.csv file is empty or invalid.")
            self.flash_cards()
            return

        top_bar = ctk.CTkFrame(self.container, fg_color="#024A6B", height=50, corner_radius=0)
        top_bar.pack(fill="x")

        ctk.CTkButton(
            top_bar, text="<- Principal Menu", command=self.flash_cards,
            fg_color="transparent", hover_color="#466777", font=("Arial", 13, "bold"), width=140
        ).pack(side="left", padx=15, pady=8)

        # Pantalla de juego: barra, contador, nivel, carrusel y controles
        self.frame_juego = ctk.CTkFrame(self.container, fg_color="transparent")
        self.frame_juego.pack(fill="both", expand=True)

        # Barra de progreso
        self.barra_progreso = ctk.CTkProgressBar(
            self.frame_juego, width=420, height=16, corner_radius=8,
            fg_color="#E2E8F0", progress_color="#58CC02"
        )
        self.barra_progreso.pack(pady=(20, 4))
        self.barra_progreso.set(0)

        # Contador de tarjeta
        self.lbl_contador = ctk.CTkLabel(self.frame_juego, text="", font=("Arial", 14, "bold"), text_color="#024A6B")
        self.lbl_contador.pack(pady=(0, 6))

        # Nivel de la tarjeta actual (viene de la columna "nivel" de verbos.csv)
        self.lbl_nivel = ctk.CTkLabel(
            self.frame_juego, text="", width=170, height=32, corner_radius=16,
            font=("Arial", 14, "bold"), fg_color="transparent"
        )
        self.lbl_nivel.pack(pady=(0, 6))

        # CONTENEDOR DEL CARRUSEL
        carousel_frame = ctk.CTkFrame(self.frame_juego, fg_color="transparent")
        carousel_frame.pack(expand=True, fill="both", padx=20)
        carousel_frame.grid_columnconfigure((0, 4), weight=1)
        carousel_frame.grid_columnconfigure((1, 3), weight=2)
        carousel_frame.grid_columnconfigure(2, weight=4)

        # Botón Anterior
        self.btn_prev = ctk.CTkButton(
            carousel_frame, text="<-", width=44, height=44, corner_radius=22,
            fg_color="#024A6B", hover_color="#466777", command=self.prev_card,
            font=("Arial", 14, "bold")
        )
        self.btn_prev.grid(row=0, column=0, padx=5)

        # Contenedor Miniatura Izquierda
        self.card_left = ctk.CTkFrame(carousel_frame, fg_color="#E2E8F0", corner_radius=15, width=185, height=210)
        self.card_left.grid(row=0, column=1, padx=10)
        self.card_left.pack_propagate(False)

        # Contenedor Tarjeta Central Principal
        self.card_center = ctk.CTkFrame(
            carousel_frame, fg_color="white", corner_radius=20,
            border_color="#E2E8F0", border_width=3, width=540, height=340
        )
        self.card_center.grid(row=0, column=2, padx=10, pady=10)
        self.card_center.pack_propagate(False)

        # Contenedor Miniatura Derecha
        self.card_right = ctk.CTkFrame(carousel_frame, fg_color="#E2E8F0", corner_radius=15, width=185, height=210)
        self.card_right.grid(row=0, column=3, padx=10)
        self.card_right.pack_propagate(False)

        # Botón Siguiente (se bloquea inicialmente hasta pasar la prueba oral)
        self.btn_next = ctk.CTkButton(
            carousel_frame, text="->", width=44, height=44, corner_radius=22,
            fg_color="#024A6B", hover_color="#466777", command=self.next_card,
            font=("Arial", 14, "bold")
        )
        self.btn_next.grid(row=0, column=4, padx=5)

        # --- SECCIÓN DE ENTRADA Y BOTONES ---
        bottom_frame = ctk.CTkFrame(self.frame_juego, fg_color="transparent")
        bottom_frame.pack(pady=(0, 25))

        self.entry_answer = ctk.CTkEntry(
            bottom_frame, placeholder_text="Write the verb in English...",
            width=320, height=42, font=("Arial", 13), border_color="#E2E8F0"
        )
        self.entry_answer.pack(pady=(0, 10))
        self.entry_answer.bind("<Return>", lambda e: self.check_answer())

        self.lbl_feedback = ctk.CTkLabel(bottom_frame, text="", font=("Arial", 14, "bold"))
        self.lbl_feedback.pack(pady=(0, 10))

        btn_box = ctk.CTkFrame(bottom_frame, fg_color="transparent")
        btn_box.pack()

        self.btn_audio = ctk.CTkButton(
            btn_box, text="Audio", command=self.play_audio,
            fg_color="#024A6B", hover_color="#466777", width=100, height=40, font=("Arial", 12, "bold")
        )
        self.btn_audio.pack(side="left", padx=5)

        self.btn_comprobar = ctk.CTkButton(
            btn_box, text="Verify", command=self.check_answer,
            fg_color="#58CC02", hover_color="#46A302", width=110, height=40, font=("Arial", 13, "bold")
        )
        self.btn_comprobar.pack(side="left", padx=5)

        # Botón de Micrófono (se activa una vez escrita bien la palabra)
        self.btn_mic = ctk.CTkButton(
            btn_box, text="🎤 Talk", command=self.reconocer_voz,
            fg_color="#FFC800", hover_color="#E5B200", text_color="#4B4B4B",
            width=110, height=40, font=("Arial", 13, "bold")
        )
        self.btn_mic.pack(side="left", padx=5)

        # Pantalla de resultado (Tilcayo): se llena y se muestra al terminar la ronda
        self.frame_resultado = ctk.CTkFrame(self.container, fg_color="transparent")

        # Opciones de fin de ronda
        self.frame_fin = ctk.CTkFrame(self.container, fg_color="transparent")
        ctk.CTkLabel(
            self.frame_fin, text="Round completed! What do you want to do?",
            font=("Arial", 14, "bold"), text_color="#4B4B4B"
        ).pack(pady=(0, 8))
        fila_fin = ctk.CTkFrame(self.frame_fin, fg_color="transparent")
        fila_fin.pack()
        ctk.CTkButton(
            fila_fin, text="New round", command=self.otra_ronda,
            fg_color="#58CC02", hover_color="#46A302", width=140, height=40, font=("Arial", 12, "bold")
        ).pack(side="left", padx=8)
        ctk.CTkButton(
            fila_fin, text="Review", command=self.repasar_baraja,
            fg_color="#FFC800", hover_color="#E5B200", text_color="#4B4B4B",
            width=140, height=40, font=("Arial", 12, "bold")
        ).pack(side="left", padx=8)

        # Score grande, en verde, arriba a la derecha (debajo del header)
        self.lbl_puntaje = ctk.CTkLabel(
            self.container, text=f"Score: {self.puntaje} / {len(self.verbos)}",
            font=("Arial", 30, "bold"), text_color="#58CC02"
        )
        self.lbl_puntaje.place(relx=1.0, x=-30, y=62, anchor="ne")

        if self.modo_repaso:
            self.entry_answer.pack_forget()
            self.lbl_feedback.pack_forget()
            self.btn_comprobar.pack_forget()
            self.btn_mic.pack_forget()

        self.update_carousel()


  # LÓGICA DE CARRUSEL Y VERIFICACIÓN PASO A PASO

    def update_carousel(self):
        total = len(self.verbos)
        self.lbl_contador.configure(text=f"Card {self.indice_actual + 1} of {total}")
        nivel = self.verbos[self.indice_actual].get("nivel", "")
        if nivel in NOMBRES_NIVEL:
            fondo, texto_color = NIVEL_COLORES[nivel]
            self.lbl_nivel.configure(text=NOMBRES_NIVEL[nivel].upper(), fg_color=fondo, text_color=texto_color)
        else:
            self.lbl_nivel.configure(text="", fg_color="transparent")
        self.actualizar_progreso()
        self.actualizar_panel_fin()
        self.entry_answer.delete(0, "end")
        self.lbl_feedback.configure(text="")
        
        # Reiniciar estados por tarjeta
        self.intentos_fallidos_voz = 0
        if self.indice_actual < self.max_completado:
            self.escrito_correcto = True
            self.oral_correcto = True
        else:
            self.escrito_correcto = False
            self.oral_correcto = False

        self.actualizar_audio()

        # Botón Anterior
        if self.indice_actual == 0:
            self.btn_prev.configure(state="disabled", fg_color="#E2E8F0")
        else:
            self.btn_prev.configure(state="normal", fg_color="#024A6B")

        # Botón Siguiente (solo se habilita si ya completó la prueba oral o ya era una tarjeta vista)
        if self.indice_actual < self.max_completado and self.indice_actual < total - 1:
            self.btn_next.configure(state="normal", fg_color="#024A6B")
        else:
            self.btn_next.configure(state="disabled", fg_color="#E2E8F0")

        idx_curr = self.indice_actual

        self.set_card_image(self.card_center, self.verbos[idx_curr]["imagen"], size=(470, 250), key="center", is_center=True)

        if idx_curr > 0:
            self.set_card_image(self.card_left, self.verbos[idx_curr - 1]["imagen"], size=(150, 135), key="left")
            self.card_left.configure(fg_color="#E2E8F0")
        else:
            self.limpiar_contenedor_card(self.card_left)
            self.card_left.configure(fg_color="transparent")

        if idx_curr < total - 1:
            self.set_card_image(self.card_right, self.verbos[idx_curr + 1]["imagen"], size=(150, 135), key="right")
            self.card_right.configure(fg_color="#E2E8F0")
        else:
            self.limpiar_contenedor_card(self.card_right)
            self.card_right.configure(fg_color="transparent")

    def limpiar_contenedor_card(self, frame_padre):
        for widget in frame_padre.winfo_children():
            widget.destroy()

    def texto_verbo(self):
        if self.escrito_correcto or self.indice_actual < self.max_completado:
            v = self.verbos[self.indice_actual]
            texto = f"{v['verbo']}: {v['traduccion']}" if v["traduccion"] else v["verbo"]
            return texto, "#58CC02"
        return "WHAT VERB IS THIS?", "#024A6B"

    def mostrar_verbo(self):
        lbl = getattr(self, "lbl_verbo", None)
        if lbl is not None and lbl.winfo_exists():
            texto, color = self.texto_verbo()
            lbl.configure(text=texto, text_color=color)

    def set_card_image(self, frame_padre, filename, size, key, is_center=False):
        self.limpiar_contenedor_card(frame_padre)
        if is_center:
            self.lbl_verbo = None

        base_name = os.path.splitext(filename)[0]
        ruta = None
        for ext in [".jpeg", ".jpg", ".png", ".webp"]:
            p = os.path.join(self.carpeta_base, "imagenes", f"{base_name}{ext}")
            if os.path.exists(p):
                ruta = p
                break

        if ruta:
            try:
                img_pil = Image.open(ruta)
                w, h = img_pil.size
                escala = min(size[0] / w, size[1] / h)
                tam = (max(1, int(w * escala)), max(1, int(h * escala)))
                img_ctk = ctk.CTkImage(light_image=img_pil, dark_image=img_pil, size=tam)
                self.imgs_activas[key] = img_ctk
                lbl_img = ctk.CTkLabel(frame_padre, image=img_ctk, text="")
                if is_center:
                    lbl_img.pack(expand=True, pady=(10, 0))
                    texto, color = self.texto_verbo()
                    self.lbl_verbo = ctk.CTkLabel(
                        frame_padre, text=texto,
                        font=("Arial", 15, "bold"), text_color=color
                    )
                    self.lbl_verbo.pack(pady=(0, 15))
                else:
                    lbl_img.pack(expand=True)
            except Exception:
                ctk.CTkLabel(frame_padre, text="[ Error ]").pack(expand=True)
        else:
            ctk.CTkLabel(frame_padre, text=f"[ {filename} ]").pack(expand=True)

    def actualizar_progreso(self):
        total = len(self.verbos)
        self.barra_progreso.set(self.max_completado / total if total else 0)

    def audio_permitido(self):
        return self.escrito_correcto or self.indice_actual < self.max_completado

    def actualizar_audio(self):
        if self.audio_permitido():
            self.btn_audio.configure(state="normal", fg_color="#024A6B")
            self.btn_mic.configure(state="normal", fg_color="#FFC800")
        else:
            self.btn_audio.configure(state="disabled", fg_color="#E2E8F0")
            self.btn_mic.configure(state="disabled", fg_color="#E2E8F0")

    # PASO 1: VERIFICACIÓN ESCRITA
    def check_answer(self):
        user_input = self.entry_answer.get().strip().lower()
        correct_verb = self.verbos[self.indice_actual]["verbo"].lower()

        if user_input == correct_verb:
            self.escrito_correcto = True
            self.mostrar_verbo()
            self.actualizar_audio()
            self.play_audio()  # Reproduce el audio inmediatamente al escribir bien
            self.lbl_feedback.configure(
                text="Correct spelling! Now press 🎤 Talk to pronounce the word.",
                text_color="#58CC02"
            )
        else:
            self.lbl_feedback.configure(
                text="Incorrect spelling! Try again.",
                text_color="#FF4B4B"
            )

    # PASO 2: VERIFICACIÓN ORAL (PRUEBA CON MICRÓFONO)
    def reconocer_voz(self):
        if not self.escrito_correcto and self.indice_actual >= self.max_completado:
            self.lbl_feedback.configure(
                text="First you must spell the word correctly.",
                text_color="#FF4B4B"
            )
            return

        if self.btn_mic.cget("state") == "disabled":
            return
        self.lbl_feedback.configure(text="Listening...", text_color="#024A6B")
        self.btn_mic.configure(state="disabled")

        # Mismo reconocimiento que Common Phrases / Songs (calibrado una vez, 6 s para empezar a hablar)
        en_segundo_plano(self.btn_mic, escuchar_alternativas, self._fin_reconocer_voz)

    def _fin_reconocer_voz(self, texto_reconocido, error):
        self.btn_mic.configure(state="normal", fg_color="#FFC800")
        if error is not None:
            if not isinstance(error, ErrorVoz):
                error = ErrorVoz("Could not understand the audio", True)
            if error.cuenta:
                self.procesar_fallo_voz(error.mensaje)
            else:       # sin microfono / sin red / no te oyo: no gasta un intento
                self.lbl_feedback.configure(text=error.mensaje, text_color="#FF4B4B")
            return
        try:
            correct_verb = normalizar(self.verbos[self.indice_actual]["verbo"])
            # Google devuelve varias transcripciones: vale si alguna es el verbo (acepta "Fall.", "to fall")
            candidatas = [normalizar(t) for t, _c in texto_reconocido]
            dicho = next((c for c in candidatas if coincide_verbo(c, correct_verb)), candidatas[0])

            if coincide_verbo(dicho, correct_verb):
                # PRONUNCIACIÓN CORRECTA: SUMA PUNTO Y ACTIVA FLECHA
                self.oral_correcto = True
                if self.indice_actual == self.max_completado:
                    carta = self.verbos[self.indice_actual]
                    registrar_flashcard(self.correo, carta["verbo"], carta["nivel"], True)    # para Progress
                    self.max_completado += 1
                    self.puntaje = min(len(self.verbos), self.puntaje + 1)
                    if hasattr(self, "lbl_puntaje") and self.lbl_puntaje.winfo_exists():
                        self.lbl_puntaje.configure(text=f"Score: {self.puntaje} / {len(self.verbos)}")
                    self.actualizar_progreso()
                
                self.actualizar_panel_fin()

                if self.indice_actual < len(self.verbos) - 1:
                    self.btn_next.configure(state="normal", fg_color="#024A6B")
                    self.lbl_feedback.configure(
                        text="Excellent pronunciation! +1 point. Click the arrow (->) to continue.",
                        text_color="#58CC02"
                    )
                else:
                    self.lbl_feedback.configure(
                        text="Congratulations! You completed the round.",
                        text_color="#FFC800"
                    )
            else:
                self.procesar_fallo_voz(f"You said '{dicho}'")

        except ImportError:
            messagebox.showerror("Missing library", "Install speech_recognition by running: pip install SpeechRecognition")
        except Exception:
            self.procesar_fallo_voz("Could not understand the audio")

    def procesar_fallo_voz(self, motivo):
        self.intentos_fallidos_voz += 1
        intentos_restantes = 3 - self.intentos_fallidos_voz

        if self.intentos_fallidos_voz >= 3:
            # AGOTÓ 3 INTENTOS: DESBLOQUEA FLECHA PERO NO SUMA PUNTO
            if self.indice_actual == self.max_completado:
                carta = self.verbos[self.indice_actual]
                registrar_flashcard(self.correo, carta["verbo"], carta["nivel"], False)       # para Progress
                self.max_completado += 1
                self.actualizar_progreso()
            
            self.actualizar_panel_fin()

            if self.indice_actual < len(self.verbos) - 1:
                self.btn_next.configure(state="normal", fg_color="#024A6B")

            self.lbl_feedback.configure(
                text=f"{motivo}. You used all 3 voice attempts. You can move on with the arrow (->), but without earning a point.",
                text_color="#FF4B4B"
            )
        else:
            self.lbl_feedback.configure(
                text=f"{motivo}. {intentos_restantes} voice attempt(s) left.",
                text_color="#FF4B4B"
            )

    def prev_card(self):
        if self.indice_actual > 0:
            self.indice_actual -= 1
            self.update_carousel()

    def next_card(self):
        if (self.oral_correcto or self.intentos_fallidos_voz >= 3 or self.indice_actual < self.max_completado) and self.indice_actual < len(self.verbos) - 1:
            self.indice_actual += 1
            self.update_carousel()

    def play_audio(self):
        if not self.audio_permitido():
            return
        audio_name = self.verbos[self.indice_actual]["audio"]
        ruta = os.path.join(self.carpeta_base, "audios", audio_name)
        if os.path.exists(ruta):
            try:
                pygame.mixer.music.load(ruta)
                pygame.mixer.music.play()
            except Exception as e:
                print("Error playing audio:", e)

    def limpiar_pantalla(self):
        self.container.configure(fg_color="#062C3F")
        for widget in self.container.winfo_children():
            widget.destroy()
    # PANEL DEL ADMINISTRADOR (misma estética del menú principal)

    def abrir_panel_admin(self):
        """Progreso de todos los usuarios registrados: mejor puntaje en cada módulo."""
        self.limpiar_pantalla()
        self.container.configure(fg_color="#091A2E")

        # --- Datos: todos los usuarios de usuarios.csv + su progreso (si ya practicaron) ---
        def puntaje_o_none(v):
            return _entero(v) if str(v or "").strip() != "" else None

        progreso = {r.get("correo", "").lower(): r for r in leer_csv(ARCHIVO_PROGRESO)}
        alumnos = []
        for u in leer_csv("usuarios.csv"):
            correo = u.get("correo", "")
            p = progreso.get(correo.lower(), {})
            alumnos.append({
                "nombre": u.get("nombre", "") or correo,
                "correo": correo,
                "flashcards": puntaje_o_none(p.get("flashcards")),
                "sentences": puntaje_o_none(p.get("sentences")),
                "questions": puntaje_o_none(p.get("questions")),
                "common_phrases": puntaje_o_none(p.get("common_phrases")),
                "ultima": p.get("ultima_actividad", ""),
            })

        def total(a):
            return (a["flashcards"] or 0) + (a["sentences"] or 0) + (a["questions"] or 0) + (a["common_phrases"] or 0)

        alumnos.sort(key=lambda a: (-total(a), a["nombre"].lower()))   # ranking: más puntos primero
        con_actividad = [a for a in alumnos if any(a[m] is not None for m in ("flashcards", "sentences", "questions", "common_phrases"))]

        # --- Encabezado ---
        header = ctk.CTkFrame(self.container, fg_color="#9DDCF7", height=130, corner_radius=0)
        header.pack(fill="x")
        header.pack_propagate(False)

        top = ctk.CTkFrame(header, fg_color="transparent")
        top.pack(fill="x", padx=30, pady=(14, 0))
        ctk.CTkLabel(top, text="Signed in as Administrator", font=("Arial", 14),
                     text_color="#0B2A4A").pack(side="left")
        ctk.CTkButton(
            top, text="log out ->", command=self.cerrar_sesion, fg_color="transparent",
            border_color="#0B2A4A", border_width=2, hover_color="#7CC8EA",
            text_color="#0B2A4A", width=90, height=30
        ).pack(side="right")
        ctk.CTkButton(
            top, text="Refresh", command=self.abrir_panel_admin, fg_color="transparent",
            border_color="#0B2A4A", border_width=2, hover_color="#7CC8EA",
            text_color="#0B2A4A", width=90, height=30
        ).pack(side="right", padx=10)

        caja = ctk.CTkFrame(header, fg_color="transparent")
        caja.pack(expand=True)
        ctk.CTkLabel(caja, text="ADMIN PANEL", font=("Arial", 30, "bold"), text_color="#0B2A4A").pack()
        ctk.CTkLabel(caja, text="Student progress overview", font=("Arial", 14),
                     text_color="#1D4E7A").pack()

        # --- Tarjetas de resumen ---
        resumen = ctk.CTkFrame(self.container, fg_color="transparent")
        resumen.pack(fill="x", padx=70, pady=(24, 0))
        resumen.grid_columnconfigure((0, 1, 2), weight=1, uniform="stat")

        mejor = alumnos[0] if con_actividad and total(alumnos[0]) > 0 else None
        datos = [
            ("Registered students", str(len(alumnos))),
            ("With activity", str(len(con_actividad))),
            ("Top student", f"{mejor['nombre']}  ({total(mejor)} pts)" if mejor else "—"),
        ]
        for i, (titulo, valor) in enumerate(datos):
            c = ctk.CTkFrame(resumen, fg_color="#12294A", corner_radius=18,
                             border_width=2, border_color="#25456F")
            c.grid(row=0, column=i, padx=8, sticky="ew")
            ctk.CTkLabel(c, text=titulo, font=("Arial", 13), text_color="#8FB3D9"
                         ).pack(anchor="w", padx=20, pady=(14, 0))
            ctk.CTkLabel(c, text=valor, font=("Arial", 24, "bold"), text_color="#00D4FF"
                         ).pack(anchor="w", padx=20, pady=(0, 14))

        # --- Tabla ---
        tabla = ctk.CTkFrame(self.container, fg_color="#12294A", corner_radius=22,
                             border_width=2, border_color="#25456F")
        tabla.pack(expand=True, fill="both", padx=78, pady=(20, 30))

        lista = ctk.CTkScrollableFrame(tabla, fg_color="transparent")
        lista.pack(expand=True, fill="both", padx=14, pady=14)

        PESOS = (3, 3, 2, 2, 2, 2, 2)   # ancho relativo de cada columna

        def configurar_columnas(fila):
            for i, peso in enumerate(PESOS):
                fila.grid_columnconfigure(i, weight=peso, uniform="col")

        cab = ctk.CTkFrame(lista, fg_color="transparent")
        cab.pack(fill="x", pady=(0, 4))
        configurar_columnas(cab)
        for i, t in enumerate(("STUDENT", "EMAIL", "FLASH CARDS", "SENTENCES", "QUESTIONS", "COMMON PHRASES", "LAST ACTIVITY")):
            ctk.CTkLabel(cab, text=t, font=("Arial", 12, "bold"), text_color="#00D4FF",
                         anchor="w").grid(row=0, column=i, sticky="w", padx=14, pady=6)
        ctk.CTkFrame(lista, fg_color="#25456F", height=2).pack(fill="x", pady=(0, 6))

        if not alumnos:
            ctk.CTkLabel(lista, text="No registered users yet.", font=("Arial", 14),
                         text_color="#8FB3D9").pack(pady=40)

        for n, a in enumerate(alumnos):
            fila = ctk.CTkFrame(lista, fg_color="#173A63" if n % 2 == 0 else "#12294A", corner_radius=12)
            fila.pack(fill="x", pady=2)
            configurar_columnas(fila)
            ctk.CTkLabel(fila, text=a["nombre"], font=("Arial", 14, "bold"), text_color="#F1F7FF",
                         anchor="w").grid(row=0, column=0, sticky="w", padx=14, pady=12)
            ctk.CTkLabel(fila, text=a["correo"], font=("Arial", 13), text_color="#8FB3D9",
                         anchor="w").grid(row=0, column=1, sticky="w", padx=14)
            self._celda_puntaje(fila, 2, a["flashcards"], PUNTOS_MAXIMOS["flashcards"])
            self._celda_puntaje(fila, 3, a["sentences"], PUNTOS_MAXIMOS["sentences"])
            self._celda_puntaje(fila, 4, a["questions"], PUNTOS_MAXIMOS["questions"])
            self._celda_puntaje(fila, 5, a["common_phrases"], PUNTOS_MAXIMOS["common_phrases"])
            ctk.CTkLabel(fila, text=a["ultima"] or "—", font=("Arial", 13), text_color="#8FB3D9",
                         anchor="w").grid(row=0, column=6, sticky="w", padx=14)

    def _celda_puntaje(self, fila, columna, valor, maximo):
        """Puntaje 'x / máx' con una barrita; verde si va bien, amarillo regular, rojo bajo."""
        celda = ctk.CTkFrame(fila, fg_color="transparent")
        celda.grid(row=0, column=columna, sticky="w", padx=14)
        if valor is None:
            ctk.CTkLabel(celda, text="—", font=("Arial", 14), text_color="#8FB3D9").pack(anchor="w")
            return
        ratio = valor / maximo if maximo else 0
        color = "#58CC02" if ratio >= 0.8 else "#FFC800" if ratio >= 0.4 else "#FF4B4B"
        ctk.CTkLabel(celda, text=f"{valor} / {maximo}", font=("Arial", 14, "bold"),
                     text_color=color).pack(anchor="w")
        barra = ctk.CTkProgressBar(celda, width=110, height=7, fg_color="#1C3D66", progress_color=color)
        barra.pack(anchor="w", pady=(3, 0))
        barra.set(min(1, ratio))
        
    def questions_answers(self):
        # El módulo se crea una sola vez, así se conservan niveles desbloqueados y puntajes
        if not hasattr(self, "modulo_preguntas"):
            self.modulo_preguntas = ModuloPreguntas(
                self,
                tema={
                    "fondo": "#062C3F", "barra": "#024A6B", "barra_hover": "#466777",
                    "verde": "#58CC02", "verde_hover": "#46A302",
                    "azul": "#024A6B", "azul_hover": "#466777",
                    "amarillo": "#FFC800", "amarillo_hover": "#E5B200",
                    "texto": "#F1F7FF", "texto_suave": "#8FB3D9", "texto_oscuro": "#4B4B4B",
                    "tarjeta": "#12294A", "borde": "#25456F",
                },
                al_guardar=lambda total: guardar_progreso(
                    self.correo, self.nombre_usuario, "questions", total),
            )
        self.modulo_preguntas.abrir()

    # SONGS MODULE - PRONUNCIATION PRACTICE

    def canciones_configuracion(self):
        return [
            {
                "id": "self_control",
                "nombre": "Self Control",
                "artista": "Laura Branigan",
                "nivel": "EASY",
                "archivo": "self_control.csv"
            },
            {
                "id": "died_in_your_arms",
                "nombre": "(I Just) Died in Your Arms",
                "artista": "Cutting Crew",
                "nivel": "NORMAL",
                "archivo": "died_in_your_arms.csv"
            },
            {
                "id": "billie_jean",
                "nombre": "Billie Jean",
                "artista": "Michael Jackson",
                "nivel": "HARD",
                "archivo": "billie_jean.csv"
            }
        ]

    def ruta_progreso_canciones(self):
        return os.path.join(
            self.carpeta_base,
            "progreso_canciones.json"
        )

    def cargar_progreso_canciones(self):
        ruta = self.ruta_progreso_canciones()

        if not os.path.exists(ruta):
            return {}

        try:
            with open(ruta, "r", encoding="utf-8") as archivo:
                return json.load(archivo)
        except (OSError, json.JSONDecodeError):
            return {}

    def guardar_progreso_canciones(self):
        progreso = self.cargar_progreso_canciones()

        progreso[self.correo] = getattr(
            self, "progreso_usuario", {}
        )

        try:
            with open(
                self.ruta_progreso_canciones(),
                "w",
                encoding="utf-8"
            ) as archivo:
                json.dump(
                    progreso,
                    archivo,
                    indent=4,
                    ensure_ascii=False
                )
        except OSError as error:
            messagebox.showerror(
                "Progress Error",
                f"Could not save progress:\n{error}",
                parent=self
            )

    def obtener_progreso(self):
        progreso = self.cargar_progreso_canciones()
        return progreso.get(self.correo, {})

    def cargar_letras_csv(self, cancion):

        ruta = os.path.join(
            self.carpeta_base,
            "Songs",
            "Lyrics",
            cancion["archivo"]
        )

        frases = []

        try:
            with open(
                ruta,
                "r",
                newline="",
                encoding="utf-8-sig"
            ) as archivo:

                lector = csv.DictReader(archivo)

                if not lector.fieldnames or not {
                    "id", "text"
                }.issubset(lector.fieldnames):
                    raise ValueError(
                        "The CSV must contain the columns: id,text"
                    )

                for fila in lector:
                    texto = (fila.get("text") or "").strip()

                    if texto:
                        frases.append(texto)

        except (OSError, csv.Error, ValueError) as error:
            messagebox.showerror(
                "Songs Error",
                f"Could not load {cancion['archivo']}:\n{error}",
                parent=self
            )
            return []

        return frases

    def cargar_letras_tiempos_csv(self, cancion):
        ruta = os.path.join(
            self.carpeta_base,
            "Songs",
            "Lyrics",
            cancion["archivo"]
        )

        segmentos = []

        try:
            with open(
                ruta,
                "r",
                newline="",
                encoding="utf-8-sig"
            ) as archivo:

                lector = csv.DictReader(archivo)

                columnas = {"id", "text", "start", "end"}

                if not lector.fieldnames or not columnas.issubset(lector.fieldnames):
                    raise ValueError(
                        "The CSV must contain: id,text,start,end"
                    )

                for fila in lector:
                    texto = (fila.get("text") or "").strip()

                    if not texto:
                        continue

                    segmentos.append({
                        "id": int(fila["id"]),
                        "text": texto,
                        "start": float(fila["start"]),
                        "end": float(fila["end"])
                    })

            segmentos.sort(key=lambda x: x["start"])

            return segmentos

        except (OSError, csv.Error, ValueError, TypeError) as error:
            messagebox.showerror(
                "Songs Error",
                f"Could not load timed lyrics:\n{error}",
                parent=self
            )

            return []
            
    def puntuacion_nivel(self, identificador):
        datos = self.progreso_usuario.get(
            identificador, {}
        )

        puntuaciones = datos.get("puntuaciones", [])

        if not puntuaciones:
            return 0

        total_frases = datos.get(
            "total_frases", len(puntuaciones)
        )

        if total_frases <= 0:
            return 0

        return round(sum(puntuaciones) / total_frases)

    def nivel_desbloqueado(self, nivel):
        if nivel == "EASY":
            return True

        if nivel == "NORMAL":
            return (
                self.progreso_usuario.get(
                    "self_control", {}
                ).get("completada", False)
                and self.puntuacion_nivel("self_control") > 70
            )

        if nivel == "HARD":
            return (
                self.progreso_usuario.get(
                    "died_in_your_arms", {}
                ).get("completada", False)
                and self.puntuacion_nivel("died_in_your_arms") > 70
            )

        return False

    
    def open_songs(self):
        self.progreso_usuario = self.obtener_progreso()
        self.limpiar_pantalla()

        # HEADER
        header = ctk.CTkFrame(
            self.container,
            fg_color="#024A6B",
            corner_radius=0,
            height=65
        )
        header.pack(fill="x")
        header.pack_propagate(False)

        header.grid_columnconfigure(0, weight=1)
        header.grid_columnconfigure(1, weight=2)
        header.grid_columnconfigure(2, weight=1)

        ctk.CTkButton(
            header,
            text="<- Main Menu",
            command=self.flash_cards,
            fg_color="transparent",
            hover_color="#466777",
            text_color="white",
            font=("Arial", 14, "bold")
        ).grid(row=0, column=0, padx=20, sticky="w")

        ctk.CTkLabel(
            header,
            text="SONGS",
            font=("Arial", 25, "bold"),
            text_color="white"
        ).grid(row=0, column=1)

        # TÍTULO
        ctk.CTkLabel(
            self.container,
            text="Improve Your English with Music!",
            font=("Arial", 26, "bold"),
            text_color="#4B4B4B"
        ).pack(pady=(30, 5))

        ctk.CTkLabel(
            self.container,
            text="Choose a difficulty level and start practicing.",
            font=("Arial", 15),
            text_color="#777777"
        ).pack(pady=(0, 20))

        # TARJETAS
        scroll = ctk.CTkScrollableFrame(
            self.container,
            fg_color="transparent"
        )
        scroll.pack(
            fill="both",
            expand=True,
            padx=65,
            pady=(5, 20)
        )

        colores = {
            "EASY": "#58CC02",
            "NORMAL": "#FFC800",
            "HARD": "#FF7373"
        }

        for cancion in self.canciones_configuracion():

            nivel = cancion["nivel"]
            desbloqueado = self.nivel_desbloqueado(nivel)

            datos = self.progreso_usuario.get(
                cancion["id"], {}
            )

            if datos.get("completada"):
                nota = self.puntuacion_nivel(cancion["id"])
                estado = f"Completed - Score: {nota}/100"
            elif datos.get("puntuaciones"):
                estado = "Continue your progress"
            else:
                estado = "Not started"

            if not desbloqueado:
                estado = "Locked - Complete the previous level"

            tarjeta = ctk.CTkFrame(
                scroll,
                fg_color="white",
                corner_radius=18,
                border_width=2,
                border_color="#DCE7ED"
            )
            tarjeta.pack(
                fill="x",
                padx=10,
                pady=10
            )

            # CONTENIDO DE LA TARJETA
            interior = ctk.CTkFrame(
                tarjeta,
                fg_color="transparent"
            )
            interior.pack(
                fill="x",
                padx=25,
                pady=15
            )

            ctk.CTkLabel(
                interior,
                text=nivel,
                font=("Arial", 13, "bold"),
                text_color=colores[nivel]
            ).pack(anchor="w")

            ctk.CTkLabel(
                interior,
                text=cancion["nombre"],
                font=("Arial", 21, "bold"),
                text_color="#4B4B4B"
            ).pack(anchor="w", pady=(4, 0))

            ctk.CTkLabel(
                interior,
                text=cancion["artista"],
                font=("Arial", 14),
                text_color="#777777"
            ).pack(anchor="w", pady=2)

            fila = ctk.CTkFrame(
                interior,
                fg_color="transparent"
            )
            fila.pack(fill="x", pady=(10, 0))

            ctk.CTkLabel(
                fila,
                text=estado,
                font=("Arial", 13, "bold"),
                text_color=(
                    "#58CC02" if desbloqueado
                    else "#FF7373"
                )
            ).pack(side="left", pady=8)

            ctk.CTkButton(
                fila,
                text="START" if desbloqueado else "LOCKED",
                state="normal" if desbloqueado else "disabled",
                command=lambda c=cancion: self.abrir_cancion_songs(c),
                fg_color=colores[nivel] if desbloqueado else "#B8C2CC",
                hover_color=(
                    "#466777" if desbloqueado
                    else "#B8C2CC"
                ),
                text_color="#4B4B4B",
                font=("Arial", 14, "bold"),
                width=145,
                height=42,
                corner_radius=12
            ).pack(side="right")


    def abrir_cancion_songs(self, cancion):
        frases = self.cargar_letras_csv(cancion)

        if not frases:
            messagebox.showwarning(
                "No Lyrics",
                "No sentences were found in this song.",
                parent=self
            )
            return

        self.cancion_actual = cancion
        self.frases_cancion = frases
        self.segmentos_cancion = self.cargar_letras_tiempos_csv(cancion)


        datos = self.progreso_usuario.get(
            cancion["id"], {}
        )

        if datos.get("completada"):
            respuesta = messagebox.askyesno(
                "Practice Again",
                "This song is already completed. Do you want to practice it again?",
                parent=self
            )

            if not respuesta:
                return

            datos = {}
            self.progreso_usuario[cancion["id"]] = datos

        self.indice_frase = datos.get("indice_frase", 0)
        self.puntuaciones_frases = datos.get(
            "puntuaciones", []
        )

        self.puntuaciones_frases = (
            self.puntuaciones_frases[:self.indice_frase]
        )

        self.intentos_frase = 0
        self.mejor_linea_songs = 0
        self.operacion_activa = False

        datos["total_frases"] = len(frases)

        self.guardar_progreso_canciones()
        self.mostrar_frase_songs()

    def guardar_avance_songs(self):
        datos = self.progreso_usuario.setdefault(
            self.cancion_actual["id"], {}
        )

        datos["indice_frase"] = self.indice_frase
        datos["puntuaciones"] = self.puntuaciones_frases
        datos["total_frases"] = len(self.frases_cancion)
        datos["completada"] = False

        self.guardar_progreso_canciones()

    
    def mostrar_frase_songs(self):
        self.limpiar_pantalla()

        # HEADER
        header = ctk.CTkFrame(
            self.container,
            fg_color="#024A6B",
            corner_radius=0,
            height=65
        )
        header.pack(fill="x")
        header.pack_propagate(False)

        header.grid_columnconfigure(0, weight=1)
        header.grid_columnconfigure(1, weight=2)
        header.grid_columnconfigure(2, weight=1)

        ctk.CTkButton(
            header,
            text="<- Songs",
            command=self.open_songs,
            fg_color="transparent",
            hover_color="#466777",
            text_color="white",
            font=("Arial", 14, "bold")
        ).grid(row=0, column=0, padx=20, sticky="w")

        ctk.CTkLabel(
            header,
            text="PRONUNCIATION PRACTICE",
            font=("Arial", 21, "bold"),
            text_color="white"
        ).grid(row=0, column=1)

        # CONTENIDO
        contenido = ctk.CTkFrame(
            self.container,
            fg_color="transparent"
        )
        contenido.pack(
            fill="both",
            expand=True,
            padx=45,
            pady=20
        )

        ctk.CTkLabel(
            contenido,
            text=self.cancion_actual["nombre"],
            font=("Arial", 25, "bold"),
            text_color="#4B4B4B"
        ).pack(pady=(5, 2))

        total = len(self.frases_cancion)

        ctk.CTkLabel(
            contenido,
            text=f"LINE {self.indice_frase + 1} OF {total}",
            font=("Arial", 15, "bold"),
            text_color="#024A6B"
        ).pack(pady=8)

        # BARRA DE PROGRESO
        self.barra_songs = ctk.CTkProgressBar(
            contenido,
            width=450,
            height=12,
            corner_radius=10,
            progress_color="#58CC02",
            fg_color="#DCE7ED"
        )
        self.barra_songs.pack(pady=8)

        self.barra_songs.set(
            self.indice_frase / total
        )

        # TARJETA DE LA FRASE
        tarjeta = ctk.CTkFrame(
            contenido,
            fg_color="white",
            corner_radius=20,
            border_width=2,
            border_color="#DCE7ED"
        )
        tarjeta.pack(
            fill="x",
            padx=20,
            pady=18
        )

        ctk.CTkLabel(
            tarjeta,
            text="LISTEN AND REPEAT",
            font=("Arial", 14, "bold"),
            text_color="#024A6B"
        ).pack(pady=(22, 12))

        # Palabras de la frase: tras cada intento se pintan en verde / ambar / rojo
        self.zona_frase_songs = ctk.CTkFrame(tarjeta, fg_color="transparent")
        self.zona_frase_songs.pack(padx=30, pady=(18, 10))
        self.pintar_frase_songs(
            [(t, "#4B4B4B") for t in self.frases_cancion[self.indice_frase].split()]
        )

        self.lbl_leyenda_songs = ctk.CTkLabel(
            tarjeta,
            text="",
            font=("Arial", 13, "bold"),
            text_color="#777777",
            wraplength=760
        )
        self.lbl_leyenda_songs.pack(padx=30, pady=(0, 18))

        # INTENTOS
        self.lbl_intentos_songs = ctk.CTkLabel(
            contenido,
            text="Attempts: 0 / 3",
            font=("Arial", 15, "bold"),
            text_color="#4B4B4B"
        )
        self.lbl_intentos_songs.pack(pady=5)

        # ESTADO
        self.lbl_estado_songs = ctk.CTkLabel(
            contenido,
            text="Listen to the sentence before recording.",
            font=("Arial", 14),
            text_color="#777777"
        )
        self.lbl_estado_songs.pack(pady=5)

        self.lbl_resultado_songs = ctk.CTkLabel(
            contenido,
            text="",
            font=("Arial", 14, "bold"),
            text_color="#024A6B",
            wraplength=750
        )
        self.lbl_resultado_songs.pack(pady=8)

        # BOTONES
        botones = ctk.CTkFrame(
            contenido,
            fg_color="transparent"
        )
        botones.pack(pady=18)

        self.btn_escuchar_songs = ctk.CTkButton(
            botones,
            text="▶ LISTEN TO PRONUNCIATION",
            command=self.escuchar_frase_songs,
            fg_color="#024A6B",
            hover_color="#466777",
            text_color="white",
            font=("Arial", 14, "bold"),
            width=240,
            height=48,
            corner_radius=12
        )
        self.btn_escuchar_songs.pack(
            side="left",
            padx=8
        )

        self.btn_grabar_songs = ctk.CTkButton(
            botones,
            text="🎤 RECORD VOICE",
            command=self.grabar_frase_songs,
            fg_color="#58CC02",
            hover_color="#46A302",
            text_color="#4B4B4B",
            font=("Arial", 14, "bold"),
            width=200,
            height=48,
            corner_radius=12
        )
        self.btn_grabar_songs.pack(
            side="left",
            padx=8
        )

    def escuchar_frase_songs(self):
        if self.operacion_activa:
            return

        # Verify that timed lyrics are available
        if not hasattr(self, "segmentos_cancion") or not self.segmentos_cancion:
            messagebox.showerror(
                "Songs Error",
                "Timed lyrics are not available.",
                parent=self
            )
            return

        if self.indice_frase >= len(self.segmentos_cancion):
            messagebox.showerror(
                "Songs Error",
                "There is no timed segment for this sentence.",
                parent=self
            )
            return

        segmento = self.segmentos_cancion[self.indice_frase]

        inicio = segmento["start"]
        fin = segmento["end"]

        if fin <= inicio:
            messagebox.showerror(
                "Songs Error",
                "The audio segment has invalid timestamps.",
                parent=self
            )
            return

        ruta_audio = os.path.join(
            self.carpeta_base,
            "Songs",
            "audio",
            f'{self.cancion_actual["id"]}.mp3'
        )

        if not os.path.exists(ruta_audio):
            messagebox.showerror(
                "Songs Error",
                f"Audio file not found:\n{ruta_audio}",
                parent=self
            )
            return

        self.operacion_activa = True

        self.btn_escuchar_songs.configure(state="disabled")
        self.btn_grabar_songs.configure(state="disabled")

        self.lbl_estado_songs.configure(
            text="Playing song excerpt...",
            text_color="#024A6B"
        )

        try:
            pygame.mixer.music.stop()
            pygame.mixer.music.load(ruta_audio)
            pygame.mixer.music.play(start=inicio)

            self.detener_fragmento_songs = False

            def comprobar_audio():
                if self.detener_fragmento_songs:
                    return

                posicion = pygame.mixer.music.get_pos() / 1000

                if not pygame.mixer.music.get_busy():
                    self.finalizar_escucha_songs()
                    return

                if posicion >= (fin - inicio):
                    pygame.mixer.music.stop()
                    self.finalizar_escucha_songs()
                    return

                self.after(50, comprobar_audio)

            self.after(50, comprobar_audio)

        except Exception as error:
            self.error_songs(str(error))

    def finalizar_escucha_songs(self):
        self.operacion_activa = False

        self.btn_escuchar_songs.configure(state="normal")
        self.btn_grabar_songs.configure(state="normal")

        self.lbl_estado_songs.configure(
            text="Now repeat the sentence using your microphone.",
            text_color="#58CC02"
        )

    def pintar_frase_songs(self, pares):
        for w in self.zona_frase_songs.winfo_children():
            w.destroy()
        interior = ctk.CTkFrame(self.zona_frase_songs, fg_color="transparent")
        interior.pack()
        pintar_palabras(interior, pares, tam=24, ancho_caja=860)

    def grabar_frase_songs(self):
        if self.operacion_activa:
            return

        self.operacion_activa = True

        self.btn_escuchar_songs.configure(state="disabled")
        self.btn_grabar_songs.configure(state="disabled")

        self.lbl_estado_songs.configure(
            text="Recording... Speak clearly.",
            text_color="#024A6B"
        )

        try:
            pygame.mixer.music.stop()      # que el audio de la cancion no entre al microfono
        except Exception:
            pass

        # Mismo reconocimiento y misma evaluacion que Common Phrases
        en_segundo_plano(self.btn_grabar_songs, escuchar, self._fin_grabar_songs)

    def _fin_grabar_songs(self, resultado, error):
        self.operacion_activa = False
        self.btn_escuchar_songs.configure(state="normal")
        self.btn_grabar_songs.configure(state="normal")

        if error is not None:
            if not isinstance(error, ErrorVoz):
                error = ErrorVoz("Could not recognize your voice. Try again.", True)
            self.lbl_estado_songs.configure(text=error.mensaje, text_color="#FF4B4B")
            if error.cuenta:
                self.cerrar_intento_songs(0)
            return

        texto, confianza = resultado
        pct, pares = evaluar_pronunciacion(
            self.frases_cancion[self.indice_frase], texto, confianza
        )
        self.pintar_frase_songs(pares)
        malas = [p for p, c in pares if c == "#FF4B4B"]
        self.lbl_leyenda_songs.configure(
            text=("Red = not heard, yellow = close, green = correct."
                  + (f"  Practice: {', '.join(malas)}" if malas else ""))
        )
        self.cerrar_intento_songs(pct)

    def cerrar_intento_songs(self, puntuacion):
        """Cuenta el intento; se conserva la MEJOR nota de la linea (como en Common Phrases)."""
        self.intentos_frase += 1
        self.mejor_linea_songs = max(getattr(self, "mejor_linea_songs", 0), puntuacion)

        self.lbl_intentos_songs.configure(
            text=f"Attempts: {self.intentos_frase} / 3"
        )
        self.lbl_resultado_songs.configure(
            text=f"Pronunciation: {puntuacion}%   ·   Score: {puntuacion}/100"
        )

        if puntuacion >= 70:
            self.lbl_estado_songs.configure(
                text="Excellent! You passed this line.",
                text_color="#58CC02"
            )
            self.avanzar_linea_songs()
        elif self.intentos_frase >= 3:
            self.lbl_estado_songs.configure(
                text=f"Attempts completed. Best score for this line: {self.mejor_linea_songs}/100.",
                text_color="#FF4B4B"
            )
            self.avanzar_linea_songs()
        else:
            self.lbl_estado_songs.configure(
                text=f"Not quite right. Try again! ({3 - self.intentos_frase} left)",
                text_color="#FF4B4B"
            )

    def avanzar_linea_songs(self):
        self.btn_escuchar_songs.configure(state="disabled")
        self.btn_grabar_songs.configure(state="disabled")
        self.puntuaciones_frases.append(self.mejor_linea_songs)
        self.mejor_linea_songs = 0
        self.indice_frase += 1
        self.guardar_avance_songs()
        self.after(2600, self.siguiente_frase_songs)    # tiempo para ver las palabras en rojo

    def siguiente_frase_songs(self):
        if self.indice_frase >= len(self.frases_cancion):
            self.finalizar_cancion_songs()
        else:
            self.intentos_frase = 0
            self.mejor_linea_songs = 0
            self.mostrar_frase_songs()

    
    def finalizar_cancion_songs(self):
        datos = self.progreso_usuario.setdefault(
            self.cancion_actual["id"], {}
        )

        datos["indice_frase"] = len(self.frases_cancion)
        datos["puntuaciones"] = self.puntuaciones_frases
        datos["total_frases"] = len(self.frases_cancion)
        datos["completada"] = True

        self.guardar_progreso_canciones()

        nota = self.puntuacion_nivel(
            self.cancion_actual["id"]
        )

        self.limpiar_pantalla()

        barra = ctk.CTkFrame(self.container, fg_color="#024A6B", height=50, corner_radius=0)
        barra.pack(fill="x")
        ctk.CTkButton(barra, text="<- Songs", command=self.open_songs, fg_color="transparent", width=120,
                      hover_color="#466777", font=("Arial", 13, "bold")).pack(side="left", padx=15, pady=8)
        ctk.CTkLabel(barra, text="SONG RESULTS", text_color="white",
                     font=("Arial", 15, "bold")).pack(side="left", padx=10)

        siguiente = (
            "NORMAL" if self.cancion_actual["nivel"] == "EASY"
            else "HARD" if self.cancion_actual["nivel"] == "NORMAL"
            else None
        )

        if nota >= 80:
            texto, color = f"Congratulations! You scored {nota}/100!", "#58CC02"
        elif nota >= 50:
            texto, color = f"Well done! You scored {nota}/100.", "#024A6B"
        else:
            texto, color = f"Keep practicing! You scored {nota}/100.", "#FF4B4B"

        if siguiente and nota > 70:
            mensaje, color_mensaje = f"🎉 {siguiente} level unlocked!", "#58CC02"
        elif siguiente:
            mensaje, color_mensaje = f"You need more than 70 points to unlock {siguiente}.", "#FF4B4B"
        else:
            mensaje, color_mensaje = "You completed all difficulty levels!", "#58CC02"

        cuerpo = ctk.CTkFrame(self.container, fg_color="transparent")
        cuerpo.pack(expand=True)

        # Tilcayo con su burbuja (igual que en Common Phrases)
        izq = ctk.CTkFrame(cuerpo, fg_color="transparent")
        izq.pack(side="left", padx=30)
        burbuja = ctk.CTkFrame(izq, fg_color="white", corner_radius=20, border_width=3, border_color="#E2E8F0")
        burbuja.pack()
        ctk.CTkLabel(burbuja, text=texto, font=("Arial", 26, "bold"), text_color=color,
                     wraplength=440).pack(padx=28, pady=22)
        ctk.CTkLabel(izq, text="▼", font=("Arial", 22), text_color="#E2E8F0").pack()
        self.img_mascota = self.cargar_mascota()
        if self.img_mascota:
            ctk.CTkLabel(izq, image=self.img_mascota, text="").pack()

        # Resumen linea por linea
        der = ctk.CTkFrame(cuerpo, fg_color="white", corner_radius=20, border_width=2, border_color="#E2E8F0")
        der.pack(side="left", padx=30)
        ctk.CTkLabel(der, text=f"Song summary · {self.cancion_actual['nombre']}", font=("Arial", 18, "bold"),
                     text_color="#4B4B4B").pack(padx=24, pady=(16, 8))
        lista = ctk.CTkScrollableFrame(der, fg_color="transparent", width=500, height=250)
        lista.pack(padx=14)
        for i, frase in enumerate(self.frases_cancion, start=1):
            pts = self.puntuaciones_frases[i - 1] if i - 1 < len(self.puntuaciones_frases) else 0
            aprobada = pts >= 70
            fila = ctk.CTkFrame(lista, fg_color="transparent")
            fila.pack(fill="x", pady=3)
            corto = frase if len(frase) <= 32 else frase[:29] + "..."
            ctk.CTkLabel(fila, text=f"{i}. {corto}", font=("Arial", 14), text_color="#4B4B4B",
                         anchor="w", width=250).pack(side="left")
            ctk.CTkLabel(fila, text=f"{pts}/100", font=("Arial", 14, "bold"), text_color="#4B4B4B",
                         width=62).pack(side="left")
            ctk.CTkLabel(fila, text="Passed ✓" if aprobada else "To review ↻", width=100, font=("Arial", 13, "bold"),
                         text_color="#58CC02" if aprobada else "#FF4B4B").pack(side="left")
        ctk.CTkLabel(der, text=mensaje, font=("Arial", 15, "bold"), text_color=color_mensaje,
                     wraplength=520).pack(pady=(8, 14), padx=20)

        ctk.CTkButton(
            self.container, text="<- BACK TO SONGS", command=self.open_songs,
            fg_color="#58CC02", hover_color="#46A302", text_color="#4B4B4B",
            font=("Arial", 16, "bold"), width=320, height=50
        ).pack(pady=(0, 36))


    def error_songs(self, error):
        self.operacion_activa = False

        if hasattr(self, "btn_escuchar_songs"):
            self.btn_escuchar_songs.configure(state="normal")

        if hasattr(self, "btn_grabar_songs"):
            self.btn_grabar_songs.configure(state="normal")

        messagebox.showerror(
            "Songs Error",
            f"An error occurred:\n{error}",
            parent=self
        )
    
    

    def progress(self):
        ModuloProgreso(self).abrir()

    def common_phrases(self):
        # El módulo se crea una sola vez
        if not hasattr(self, "modulo_frases"):
            self.modulo_frases = CommonPhrases(self)
        self.modulo_frases.iniciar()

    # MÓDULO "ORDERING SENTENCES" (de mi compañera)

    def cargar_progreso_ordering(self):
    
        ruta = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "progreso_ordering.csv"
        )

        self.mejores_puntajes_niveles = {
            "1": 0,
            "2": 0,
            "3": 0
        }

        self.nivel_max_desbloqueado = 1

        if not os.path.isfile(ruta):
            return None

        try:
            with open(ruta, "r", encoding="utf-8-sig", newline="") as archivo:
                lector = csv.DictReader(archivo)

                for fila in lector:

                    if (fila.get("correo") or "").strip().lower() == self.correo.strip().lower():

                        self.mejores_puntajes_niveles = {
                            "1": int(fila.get("basic") or 0),
                            "2": int(fila.get("medium") or 0),
                            "3": int(fila.get("advanced") or 0)
                        }

                        self.nivel_max_desbloqueado = int(
                            fila.get("nivel_desbloqueado") or 1
                        )

                        if (fila.get("nivel") or "").strip():
                            return fila

        except (OSError, ValueError, csv.Error, KeyError) as error:
            messagebox.showerror(
                "Progress Error",
                f"Could not load progress:\n{error}"
            )

        return None
    def guardar_progreso_ordering(self, partida=None):

        ruta = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "progreso_ordering.csv"
        )

        campos = [
            "correo",
            "nombre",
            "basic",
            "medium",
            "advanced",
            "general",
            "nivel_desbloqueado",
            "nivel",
            "oracion_actual",
            "puntaje_partida",
            "intentos",
            "intentos_voz",
            "orden_correcto",
            "orden_bloqueado",
            "pronunciacion_terminada",
            "punto_sumado",
            "palabras_elegidas",
            "palabras_mezcladas",
            "orden_oraciones"
        ]

        registros = []

        if os.path.isfile(ruta):
            with open(ruta, "r", encoding="utf-8-sig", newline="") as archivo:
                registros = list(csv.DictReader(archivo))

        total = sum(self.mejores_puntajes_niveles.values())

        nuevo = {
            "correo": self.correo.strip().lower(),
            "nombre": self.nombre_usuario,
            "basic": self.mejores_puntajes_niveles["1"],
            "medium": self.mejores_puntajes_niveles["2"],
            "advanced": self.mejores_puntajes_niveles["3"],
            "general": total,
            "nivel_desbloqueado": self.nivel_max_desbloqueado,
            "nivel": "",
            "oracion_actual": "",
            "puntaje_partida": "",
            "intentos": "",
            "intentos_voz": "",
            "orden_correcto": "",
            "orden_bloqueado": "",
            "pronunciacion_terminada": "",
            "punto_sumado": "",
            "palabras_elegidas": "",
            "palabras_mezcladas": "",
            "orden_oraciones": ""
        }

        if partida is not None:
            nuevo.update(partida)

        encontrado = False

        for fila in registros:
            if fila["correo"].strip().lower() == self.correo.strip().lower():
                fila.update(nuevo)
                encontrado = True
                break

        if not encontrado:
            registros.append(nuevo)

        with open(ruta, "w", encoding="utf-8-sig", newline="") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=campos)
            escritor.writeheader()
            escritor.writerows(registros)
    def preguntar_guardar_ordering(self):

        ventana = ctk.CTkToplevel(self)
        ventana.title("Save Progress")
        ventana.geometry("450x220")
        ventana.resizable(False, False)
        ventana.transient(self)
        ventana.grab_set()

        respuesta = {"valor": False}

        ctk.CTkLabel(
            ventana,
            text="Do you want to save your progress and return to levels?\n\n"
                "YES: Save and return to levels.\n"
                "NO: Continue learning.",
            wraplength=400,
            justify="center"
        ).pack(pady=25)

        botones = ctk.CTkFrame(ventana, fg_color="transparent")
        botones.pack(pady=10)

        def aceptar():
            respuesta["valor"] = True
            ventana.destroy()

        def cancelar():
            ventana.destroy()

        ctk.CTkButton(
            botones, text="YES", command=aceptar
        ).pack(side="left", padx=10)

        ctk.CTkButton(
            botones, text="NO", command=cancelar
        ).pack(side="left", padx=10)

        ventana.protocol("WM_DELETE_WINDOW", cancelar)
        self.wait_window(ventana)

        return respuesta["valor"]
    def salir_ordering(self):

        respuesta = self.preguntar_guardar_ordering()
        if respuesta:
            partida = {
                "nivel": self.nivel_actual,
                "oracion_actual": str(self.indice_oracion),
                "puntaje_partida": str(self.puntaje_oraciones),
                "intentos": str(self.intentos_oracion),
                "intentos_voz": str(self.intentos_voz_oracion),
                "orden_correcto": str(self.orden_correcto),
                "orden_bloqueado": str(self.orden_bloqueado),
                "pronunciacion_terminada": str(self.pronunciacion_terminada),
                "punto_sumado": str(self.punto_sumado_oracion),
                "orden_oraciones": ",".join(
                    str(o["id"]) for o in self.oraciones
                ),
                "palabras_elegidas": ",".join(
                    str(p["id"]) for p in self.palabras_elegidas
                ),
                "palabras_mezcladas": ",".join(
                    str(p["id"]) for p in self.palabras_mezcladas
                )
            }

            self.guardar_progreso_ordering(partida)

            self.partida_guardada = partida
            self.mostrar_selector_niveles()
    def preguntar_continuar_ordering(self):
        ventana = ctk.CTkToplevel(self)
        ventana.title("Saved Progress")
        ventana.geometry("400x180")
        ventana.resizable(False, False)
        ventana.grab_set()

        respuesta = {"valor": False}

        ctk.CTkLabel(
            ventana,
            text="You have a saved game.\nDo you want to continue?",
            font=("Arial", 16, "bold")
        ).pack(pady=25)

        botones = ctk.CTkFrame(ventana, fg_color="transparent")
        botones.pack()

        def aceptar():
            respuesta["valor"] = True
            ventana.destroy()

        def rechazar():
            ventana.destroy()

        ctk.CTkButton(
            botones,
            text="YES",
            command=aceptar,
            width=100
        ).pack(side="left", padx=10)

        ctk.CTkButton(
            botones,
            text="NO",
            command=rechazar,
            width=100
        ).pack(side="left", padx=10)

        self.wait_window(ventana)

        return respuesta["valor"]
    def continuar_partida_ordering(self):
    
        partida = self.partida_guardada

        # Recuperar el nivel guardado
        self.nivel_actual = str(partida["nivel"])

        # Recuperar el orden original de las oraciones
        ids_oraciones = [
            int(x) for x in partida.get("orden_oraciones", "").split(",")
            if x.strip()
        ]

        oraciones_por_id = {
            o["id"]: o for o in self.oraciones_todas
        }

        self.oraciones = [
            oraciones_por_id[id_oracion]
            for id_oracion in ids_oraciones
            if id_oracion in oraciones_por_id
            and oraciones_por_id[id_oracion]["nivel"] == self.nivel_actual
        ]

        if not self.oraciones:
            messagebox.showerror(
                "Progress Error",
                "The saved sentences could not be recovered."
            )
            return

        # Recuperar la oración actual y el puntaje
        self.indice_oracion = int(partida.get("oracion_actual") or 0)
        self.puntaje_oraciones = int(partida.get("puntaje_partida") or 0)

        if self.indice_oracion >= len(self.oraciones):
            self.indice_oracion = 0

        # Crear primero la pantalla de la oración
        self.mostrar_oracion()

        # Recuperar los intentos y estados
        self.intentos_oracion = int(partida.get("intentos") or 0)
        self.intentos_voz_oracion = int(partida.get("intentos_voz") or 0)

        self.orden_correcto = partida.get("orden_correcto") == "True"
        self.orden_bloqueado = partida.get("orden_bloqueado") == "True"
        self.pronunciacion_terminada = partida.get("pronunciacion_terminada") == "True"
        self.punto_sumado_oracion = partida.get("punto_sumado") == "True"

        # Recuperar las palabras de la oración actual
        palabras = [
            {"id": i, "texto": palabra}
            for i, palabra in enumerate(
                self.oraciones[self.indice_oracion]["oracion"].split()
            )
        ]

        palabras_por_id = {
            p["id"]: p for p in palabras
        }

        ids_elegidas = [
            int(x) for x in partida.get("palabras_elegidas", "").split(",")
            if x.strip()
        ]

        ids_mezcladas = [
            int(x) for x in partida.get("palabras_mezcladas", "").split(",")
            if x.strip()
        ]

        self.palabras_elegidas = [
            palabras_por_id[i] for i in ids_elegidas
            if i in palabras_por_id
        ]

        self.palabras_mezcladas = [
            palabras_por_id[i] for i in ids_mezcladas
            if i in palabras_por_id
        ]

        # Actualizar las palabras en pantalla
        self.actualizar_palabras()

        # Recuperar los contadores visibles
        self.lbl_intentos_oracion.configure(
            text=f"Ordering attempts: {self.intentos_oracion}/5"
        )

        self.lbl_intentos_voz_oracion.configure(
            text=f"Speaking attempts: {self.intentos_voz_oracion}/5"
        )

        # Recuperar el estado de los botones
        if self.orden_correcto or self.orden_bloqueado:
            self.btn_comprobar_oracion.configure(state="disabled")
            self.btn_audio_oracion.configure(state="normal")
        else:
            self.btn_comprobar_oracion.configure(state="normal")

        if self.orden_correcto and not self.pronunciacion_terminada:
            self.btn_mic_oracion.configure(state="normal")
        else:
            self.btn_mic_oracion.configure(state="disabled")

        if self.orden_bloqueado or self.pronunciacion_terminada:
            self.btn_siguiente_oracion.configure(state="normal")
        else:
            self.btn_siguiente_oracion.configure(state="disabled")

    # MÓDULO "ORDERING SENTENCES" (de mi compañera)


    #Nicol
    def ordering_sentences(self):
        ruta_csv = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "oraciones.csv"
        )

        try:
            with open(ruta_csv, "r", encoding="utf-8-sig", newline="") as archivo:
                lector = csv.DictReader(archivo)
                self.oraciones_todas = []

                for fila in lector:
                    oracion = (fila.get("oracion") or "").strip()

                    if not oracion:
                        continue

                    self.oraciones_todas.append({
                    "id": len(self.oraciones_todas),
                    "nivel": (fila.get("nivel") or "1").strip(),
                    "oracion": oracion,
                    "traduccion": (fila.get("traduccion") or "").strip(),
                    "audio": (fila.get("audio") or "").strip(),
                    "imagen": (fila.get("imagen") or "").strip()
                })

        except (OSError, csv.Error) as error:
            messagebox.showerror(
                "Error",
                f"Could not read oraciones.csv:\n{error}"
            )
            return

        if not self.oraciones_todas:
            messagebox.showwarning(
                "No sentences",
                "The file oraciones.csv does not contain valid sentences."
            )
            return

        self.partida_guardada = self.cargar_progreso_ordering()

        if not hasattr(self, "nivel_max_desbloqueado"):
            self.nivel_max_desbloqueado = 1

        if self.partida_guardada is not None:
            respuesta = self.preguntar_continuar_ordering()

            if respuesta:
                self.continuar_partida_ordering()
                return
            else:
                self.partida_guardada = None
                self.guardar_progreso_ordering()

        self.mostrar_selector_niveles()


    
    # SELECTOR DE NIVELES


    def mostrar_selector_niveles(self):
        self.limpiar_pantalla()

        puntaje_general = sum(
            self.mejores_puntajes_niveles.values()
        )

        barra = ctk.CTkFrame(
            self.container,
            fg_color="#024A6B",
            corner_radius=0
        )
        barra.pack(fill="x")

        ctk.CTkButton(
            barra,
            text="<- Main Menu",
            command=self.flash_cards,
            fg_color="transparent",
            hover_color="#466777"
        ).pack(side="left", padx=15, pady=10)

        ctk.CTkLabel(
            barra,
            text=f"Overall Score: {puntaje_general} / 30",
            text_color="white",
            font=("Arial", 17, "bold")
        ).pack(side="right", padx=20, pady=10)

        ctk.CTkLabel(
            self.container,
            text="ORDERING SENTENCES",
            font=("Arial", 30, "bold"),
            text_color="#F1F7FF"
        ).pack(pady=(40, 10))

        ctk.CTkLabel(
            self.container,
            text="Choose your level",
            font=("Arial", 19),
            text_color="#B9D4EE"
        ).pack(pady=5)

        niveles = [
            ("1", "BASIC", "#58CC02"),
            ("2", "MEDIUM", "#024A6B"),
            ("3", "ADVANCED", "#FFC800")
        ]

        for numero, nombre, color in niveles:
            desbloqueado = int(numero) <= self.nivel_max_desbloqueado
            mejor = self.mejores_puntajes_niveles[numero]

            boton = ctk.CTkButton(
                self.container,
                text=(
                    f"{nombre}  |  Best score: {mejor}/10"
                    if desbloqueado
                    else f"{nombre}  |  LOCKED"
                ),
                command=lambda n=numero: self.iniciar_nivel(n),
                state="normal" if desbloqueado else "disabled",
                fg_color=color if desbloqueado else "#D1D5DB",
                hover_color=(
                    "#46A302" if numero == "1"
                    else "#466777" if numero == "2"
                    else "#E5B200"
                ),
                text_color="#4B4B4B",
                font=("Arial", 18, "bold"),
                width=360,
                height=60,
                corner_radius=15
            )
            boton.pack(pady=12)


    # INICIAR NIVEL
    

    
    def iniciar_nivel(self, nivel):

        nivel = str(nivel)

        # Si existe una partida guardada del mismo nivel
        if (
            self.partida_guardada is not None
            and self.partida_guardada.get("nivel") == nivel
        ):
            respuesta = self.preguntar_continuar_ordering()

            if respuesta:
                self.continuar_partida_ordering()
                return

            else:
                self.partida_guardada = None
                self.guardar_progreso_ordering()

        # Si existe una partida de otro nivel, se reemplaza
        elif self.partida_guardada is not None:
            self.partida_guardada = None
            self.guardar_progreso_ordering()

        # Preparar el nivel seleccionado
        self.nivel_actual = nivel

        self.oraciones = [
            o for o in self.oraciones_todas
            if o["nivel"] == nivel
        ]

        if not self.oraciones:
            messagebox.showwarning(
                "No sentences",
                f"There are no sentences registered for level {nivel}."
            )
            return

        random.shuffle(self.oraciones)

        self.indice_oracion = 0
        self.puntaje_oraciones = 0

        self.mostrar_oracion()
        

    # MOSTRAR CADA ORACIÓN

    def mostrar_oracion(self):
        self.limpiar_pantalla()

        if self.indice_oracion >= len(self.oraciones):
            self.mostrar_resultado_oraciones()
            return

        actual = self.oraciones[self.indice_oracion]

        self.intentos_oracion = 0
        self.intentos_voz_oracion = 0
        self.orden_correcto = False
        self.orden_bloqueado = False
        self.pronunciacion_terminada = False
        self.punto_sumado_oracion = False
        self.palabras_elegidas = []

        self.palabras_mezcladas = [
            {"id": i, "texto": palabra}
            for i, palabra in enumerate(actual["oracion"].split())
        ]

        random.shuffle(self.palabras_mezcladas)

        
        # BARRA SUPERIOR
        
        barra = ctk.CTkFrame(
            self.container,
            fg_color="#024A6B",
            corner_radius=0
        )
        barra.pack(fill="x")

        ctk.CTkButton(
           barra,
           text="<- Levels",
            command=self.salir_ordering,
            fg_color="transparent",
            hover_color="#466777"
        ).pack(side="left", padx=15, pady=10)

        puntaje_general = sum(
            self.mejores_puntajes_niveles.values()
        )
        nombre_nivel = {
            "1" : "Basic",
            "2" : "Medium",
            "3" : "Advanced"
        }
        self.lbl_score_oraciones = ctk.CTkLabel(
            barra,
            text=(
                f"Level: {nombre_nivel[self.nivel_actual]} "
                f"{self.puntaje_oraciones}/ 10    | "
                f"Overrall: {puntaje_general}/30"
            ),
            text_color="white",
            font=("Arial", 15, "bold")
        )
        self.lbl_score_oraciones.pack(side="right", padx=15)

        
        # BARRA INFERIOR FIJA 
        

        self.barra_botones = ctk.CTkFrame(
            self.container,
            fg_color="transparent"
        )
        self.barra_botones.pack(
            side="bottom",
            fill="x",
            pady=(0, 10)
        )

        # BOTONES DE COMPROBACIÓN

        botones = ctk.CTkFrame(
            self.barra_botones,
            fg_color="transparent"
        )
        botones.pack(pady=5)

        self.btn_comprobar_oracion = ctk.CTkButton(
            botones,
            text="Check Answer",
            command=self.comprobar_oracion,
            fg_color="#58CC02",
            hover_color="#46A302",
            width=150,
            height=40
        )
        self.btn_comprobar_oracion.pack(side="left", padx=5)

        self.btn_mic_oracion = ctk.CTkButton(
            botones,
            text="🎤 Speak",
            command=self.reconocer_oracion,
            fg_color="#FFC800",
            hover_color="#E5B200",
            text_color="#4B4B4B",
            width=130,
            height=40,
            state="disabled"
        )
        self.btn_mic_oracion.pack(side="left", padx=5)

        self.btn_siguiente_oracion = ctk.CTkButton(
            botones,
            text="Next →",
            command=self.siguiente_oracion,
            fg_color="#024A6B",
            hover_color="#466777",
            width=120,
            height=40,
            state="disabled"
        )
        self.btn_siguiente_oracion.pack(side="left", padx=5)

        # BOTÓN DE AUDIO

        self.btn_audio_oracion = ctk.CTkButton(
            self.barra_botones,
            text="🔊 Listen to the sentence",
            command=self.reproducir_oracion,
            fg_color="#024A6B",
            hover_color="#466777",
            font=("Arial", 15, "bold"),
            width=260,
            height=40,
            state="disabled"
        )
        self.btn_audio_oracion.pack(pady=5)

        
        # CUERPO INDEPENDIENTE DEL EJERCICIO
        

        cuerpo = ctk.CTkFrame(
            self.container,
            fg_color="transparent"
        )
        cuerpo.pack(
            expand=True,
            fill="both",
            padx=40,
            pady=(2, 4)
        )

        # TÍTULO

        ctk.CTkLabel(
            cuerpo,
            text="Ordering Sentences",
            font=("Arial", 30, "bold"),
            text_color="#F1F7FF"
        ).pack(pady=(6, 0))

        ctk.CTkLabel(
            cuerpo,
            text=f"Sentence {self.indice_oracion + 1} of {len(self.oraciones)}",
            font=("Arial", 18),
            text_color="#B9D4EE"
        ).pack(pady=1)

       
        # CONTADORES
        

        contadores = ctk.CTkFrame(
            cuerpo,
            fg_color="transparent"
        )
        contadores.pack(pady=4, anchor="center")

        self.lbl_intentos_oracion = ctk.CTkLabel(
            contadores,
            text="Ordering attempts: 0/5",
            font=("Arial", 15),
            text_color="#F1F7FF"
        )
        self.lbl_intentos_oracion.pack(side="left", padx=(0, 15))

        self.lbl_intentos_voz_oracion = ctk.CTkLabel(
            contadores,
            text="Speaking attempts: 0/5",
            font=("Arial", 15),
            text_color="#F1F7FF"
        )
        self.lbl_intentos_voz_oracion.pack(side="left", padx=(15, 0))

        # IMAGEN (su alto se ajusta a la ventana para que las palabras no se aplasten)

        try:
            alto_ventana = int(self.winfo_height())
        except Exception:
            alto_ventana = 0
        alto_img = 190 if alto_ventana < 300 else max(110, min(190, alto_ventana - 535))
        ancho_img = int(alto_img * 260 / 190)

        nombre_imagen = actual.get("imagen", "")

        ruta_imagen = os.path.join(
            self.carpeta_base,
            "imagen.oracion",
            nombre_imagen.strip()
        )

        self.img_oracion = None

        if nombre_imagen and os.path.isfile(ruta_imagen):
            try:
                imagen = Image.open(ruta_imagen).convert("RGB")

                self.img_oracion = ctk.CTkImage(
                    light_image=imagen,
                    dark_image=imagen,
                    size=(ancho_img, alto_img)
                )

                self.lbl_imagen_oracion = ctk.CTkLabel(
                    cuerpo,
                    text="",
                    image=self.img_oracion,
                    width=ancho_img,
                    height=alto_img
                )

            except Exception as error:
                print("Error loading image:", error)

                self.lbl_imagen_oracion = ctk.CTkLabel(
                    cuerpo,
                    text="Image not available",
                    width=ancho_img,
                    height=alto_img
                )
        else:
            print("Image not found:", ruta_imagen)

            self.lbl_imagen_oracion = ctk.CTkLabel(
                cuerpo,
                text="Image not available",
                width=ancho_img,
                height=alto_img
            )

        self.lbl_imagen_oracion.pack(pady=6)

        
        # INSTRUCCIÓN

        ctk.CTkLabel(
            cuerpo,
            text="Tap the words to build the sentence",
            font=("Arial", 16),
            text_color="#B9D4EE"
        ).pack(pady=3)

        # CUADRO BLANCO FIJO

        self.linea_oracion = ctk.CTkFrame(
            cuerpo,
            fg_color="white",
            border_width=1,
            border_color="#D1D5DB",
            corner_radius=10,
            height=80,
            width=750
        )
        self.linea_oracion.pack(
            fill="x",
            padx=35,
            pady=6
        )
        self.linea_oracion.pack_propagate(False)
 
        # ZONA DE PALABRAS DISPONIBLES
        self.zona_palabras = ctk.CTkFrame(
            cuerpo,
            fg_color="transparent"
        )
        self.zona_palabras.pack(
            fill="x",
            padx=35,
            pady=4
        )
        # MENSAJE Y TRADUCCIÓN

        self.lbl_mensaje = ctk.CTkLabel(
            cuerpo,
            text="",
            font=("Arial", 15, "bold"),
            wraplength=750,
            height=22
        )
        self.lbl_mensaje.pack(pady=1)

        self.lbl_traduccion = ctk.CTkLabel(
            cuerpo,
            text="",
            font=("Arial", 16, "bold"),
            text_color="#58CC02",
            wraplength=750,
            height=22
        )
        self.lbl_traduccion.pack(pady=1)

        self.actualizar_palabras()

    # ACTUALIZAR PALABRAS
   
    def actualizar_palabras(self):

        # LIMPIAR LAS DOS ZONAS

        for zona in (self.linea_oracion, self.zona_palabras):
            for widget in zona.winfo_children():
                widget.destroy()

        # DIBUJAR PALABRAS EN FILAS COMO TU AMIGO

        def dibujar_palabras(zona, lista, seleccionadas):

            zona.update_idletasks()
            ancho_disponible = zona.winfo_width() - 30

            if ancho_disponible <= 0:
                ancho_disponible = 600

            fila = None
            espacio_usado = 0

            for palabra in lista:

                texto = palabra["texto"]

                if seleccionadas:
                    ancho_boton = max(
                        85,
                        len(texto) * 10 + 30
                    )
                else:
                    ancho_boton = max(95, len(texto) * 10 + 30)

                espacio_boton = ancho_boton + 8

                if (
                    fila is None
                    or espacio_usado + espacio_boton > ancho_disponible
                ):
                    fila = ctk.CTkFrame(
                        zona,
                        fg_color="transparent"
                    )

                    if seleccionadas:
                        fila.pack(anchor="w", pady=2, padx=8)
                    else:
                        fila.pack(pady=2)

                    espacio_usado = 0

                if seleccionadas:

                    boton = ctk.CTkButton(
                        fila,
                        text=texto,
                        width=ancho_boton,
                        height=40,
                        corner_radius=12,
                        font=("Arial", 16),
                        fg_color="#024A6B",
                        hover_color="#466777",
                        command=lambda p=palabra: self.quitar_palabra(p)
                    )

                else:

                    boton = ctk.CTkButton(
                        fila,
                        text=texto,
                        width=ancho_boton,
                        height=42,
                        corner_radius=12,
                        font=("Arial", 16),
                        fg_color="white",
                        hover_color="#E2E8F0",
                        text_color="#4B4B4B",
                        border_width=1,
                        border_color="#D1D5DB",
                        command=lambda p=palabra: self.elegir_palabra(p)
                    )

                boton.pack(
                    side="left",
                    padx=4,
                    pady=3
                )

                espacio_usado += espacio_boton

        # PALABRAS ELEGIDAS

        dibujar_palabras(
            self.linea_oracion,
            self.palabras_elegidas,
            True
        )

        # PALABRAS DISPONIBLES

        dibujar_palabras(
            self.zona_palabras,
            self.palabras_mezcladas,
            False
        )


    # ELEGIR PALABRA

    def elegir_palabra(self, palabra):
        if self.orden_correcto or self.orden_bloqueado:
            return

        self.palabras_mezcladas.remove(palabra)
        self.palabras_elegidas.append(palabra)

        self.actualizar_palabras()


   
    # QUITAR PALABRA

    def quitar_palabra(self, palabra):
        if self.orden_correcto or self.orden_bloqueado:
            return

        self.palabras_elegidas.remove(palabra)
        self.palabras_mezcladas.append(palabra)

        self.actualizar_palabras()


    # PASO 1: COMPROBAR ORACIÓN

    def comprobar_oracion(self):
        if self.orden_correcto or self.orden_bloqueado:
            return

        correcta = self.oraciones[
            self.indice_oracion
        ]["oracion"]

        if len(self.palabras_elegidas) != len(correcta.split()):
            self.lbl_mensaje.configure(
                text="Select all the words first!",
                text_color="#FF4B4B"
            )
            return

        self.intentos_oracion += 1

        self.lbl_intentos_oracion.configure(
            text=f"Ordering attempts: {self.intentos_oracion}/5"
        )

        respuesta = " ".join(
            p["texto"] for p in self.palabras_elegidas
        )

        if respuesta.casefold() == correcta.casefold():
            self.orden_correcto = True

            self.btn_comprobar_oracion.configure(state="disabled")
            self.btn_audio_oracion.configure(state="normal")
            self.btn_mic_oracion.configure(state="normal")

            self.lbl_mensaje.configure(
                text="Correct! Now pronounce the sentence.",
                text_color="#58CC02"
            )

            self.lbl_traduccion.configure(
                text=self.oraciones[
                    self.indice_oracion
                ]["traduccion"]
            )

            self.reproducir_oracion()

        elif self.intentos_oracion >= 5:
            self.orden_bloqueado = True

            self.btn_comprobar_oracion.configure(state="disabled")
            self.btn_audio_oracion.configure(state="normal")
            self.btn_mic_oracion.configure(state="disabled")
            self.btn_siguiente_oracion.configure(state="normal")

            self.lbl_mensaje.configure(
                text=f"Correct sentence: {correcta}. No point this time.",
                text_color="#FF4B4B"
            )

            self.lbl_traduccion.configure(
                text=self.oraciones[
                    self.indice_oracion
                ]["traduccion"]
            )

            self.reproducir_oracion()

        else:
            self.lbl_mensaje.configure(
                text="Incorrect. Try again!",
                text_color="#FF4B4B"
            )


    # PASO 2: RECONOCIMIENTO DE VOZ

    def reconocer_oracion(self):
        if not self.orden_correcto or self.pronunciacion_terminada:
            return
        if self.btn_mic_oracion.cget("state") == "disabled":
            return

        self.lbl_mensaje.configure(text="Listening... Speak now.", text_color="#024A6B")
        self.btn_mic_oracion.configure(state="disabled")

        # Mismo reconocimiento que el resto de la app (calibrado una vez)
        en_segundo_plano(self.btn_mic_oracion, escuchar_alternativas, self._fin_reconocer_oracion)

    def _fin_reconocer_oracion(self, reconocida, error):
        self.btn_mic_oracion.configure(state="normal")
        if error is not None:
            if not isinstance(error, ErrorVoz):
                error = ErrorVoz("Could not recognize your pronunciation. Try again.", True)
            if error.cuenta:
                self.procesar_fallo_voz_oracion(error.mensaje)
            else:       # no te oyo / sin red / sin microfono: no gasta intento
                self.lbl_mensaje.configure(text=error.mensaje, text_color="#FF4B4B")
            return

        correcta = normalizar(self.oraciones[self.indice_oracion]["oracion"])
        # Google devuelve varias transcripciones: vale si alguna es la oracion
        candidatas = [normalizar(t) for t, _c in reconocida]
        reconocida = next((c for c in candidatas if c == correcta), candidatas[0])

        if reconocida == correcta:
            self.pronunciacion_terminada = True

            if not self.punto_sumado_oracion:
                self.puntaje_oraciones += 1
                self.punto_sumado_oracion = True

            anterior = self.mejores_puntajes_niveles[self.nivel_actual]
            self.mejores_puntajes_niveles[self.nivel_actual] = max(anterior, self.puntaje_oraciones)

            self.actualizar_puntaje_visible()

            self.btn_mic_oracion.configure(state="disabled")
            self.btn_siguiente_oracion.configure(state="normal")

            self.lbl_mensaje.configure(text="Excellent pronunciation! +1 point!", text_color="#58CC02")
        else:
            self.procesar_fallo_voz_oracion(f"Not quite. The microphone heard: {reconocida}")
   
    # CONTAR ERRORES DE PRONUNCIACIÓN


    def procesar_fallo_voz_oracion(self, mensaje):
        self.intentos_voz_oracion += 1

        self.lbl_intentos_voz_oracion.configure(
            text=f"Speaking attempts: {self.intentos_voz_oracion}/5"
        )

        if self.intentos_voz_oracion >= 5:
            self.pronunciacion_terminada = True

            self.btn_mic_oracion.configure(state="disabled")
            self.btn_siguiente_oracion.configure(state="normal")

            self.lbl_mensaje.configure(
                text=mensaje + " You used all 5 attempts. Continue without a point.",
                text_color="#FF4B4B"
            )

        else:
            restantes = 5 - self.intentos_voz_oracion

            self.lbl_mensaje.configure(
                text=mensaje + f" {restantes} attempts left.",
                text_color="#FF4B4B"
            )


   # ACTUALIZAR PUNTAJE

    def actualizar_puntaje_visible(self):
        total = sum(
        self.mejores_puntajes_niveles.values()
        )

        nombre_nivel = {
            "1": "Basic",
            "2": "Medium",
            "3": "Advanced"
        }

        self.lbl_score_oraciones.configure(
            text=(
                f"Level {nombre_nivel[self.nivel_actual]}: "
                f"{self.puntaje_oraciones}/10   |   "
                f"Overall: {total}/30"
            )
        )

    
    # REPRODUCIR AUDIO

    def reproducir_oracion(self):
        actual = self.oraciones[self.indice_oracion]

        ruta_audio = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "sentences",
            actual["audio"]
        )

        if not actual["audio"] or not os.path.isfile(ruta_audio):
            messagebox.showwarning(
                "Audio not found",
                f"Check that this file exists:\n{ruta_audio}"
            )
            return

        try:
            pygame.mixer.music.load(ruta_audio)
            pygame.mixer.music.play()

        except pygame.error as error:
            messagebox.showerror(
                "Audio Error",
                f"Could not play audio:\n{error}"
            )


    
    # SIGUIENTE ORACIÓN
    

    def siguiente_oracion(self):
        puede_avanzar = (
            self.orden_bloqueado or self.pronunciacion_terminada
        )

        if not puede_avanzar:
            return

        self.indice_oracion += 1
        self.mostrar_oracion()

    # RESULTADO Y DESBLOQUEO DE NIVELES

    def mostrar_resultado_oraciones(self):
        self.limpiar_pantalla()

        if self.nivel_actual == "1":
            self.nivel_max_desbloqueado = max(
                self.nivel_max_desbloqueado,
                2
            )

        elif self.nivel_actual == "2":
            self.nivel_max_desbloqueado = max(
                self.nivel_max_desbloqueado,
                3
            )

        total = sum(
            self.mejores_puntajes_niveles.values()
        )
        self.guardar_progreso_ordering()          # guarda los mejores puntajes y borra la partida a medias
        guardar_progreso(self.correo, self.nombre_usuario, "sentences", total)   # para el panel del administrador

        ctk.CTkLabel(
            self.container,
            text="LEVEL COMPLETED!",
            font=("Arial", 28, "bold"),
            text_color="#58CC02"
        ).pack(pady=(35, 15))

        ctk.CTkLabel(
            self.container,
            text=f"Your score: {self.puntaje_oraciones}/10",
            font=("Arial", 22, "bold"),
            text_color="#F1F7FF"
        ).pack(pady=8)

        ctk.CTkLabel(
            self.container,
            text=f"Overall best score: {total}/30",
            font=("Arial", 20, "bold"),
            text_color="#00D4FF"
        ).pack(pady=8)

        ctk.CTkButton(
            self.container,
            text="Try Again",
            command=lambda: self.iniciar_nivel(self.nivel_actual),
            fg_color="#58CC02",
            hover_color="#46A302",
            width=220,
            height=48,
            font=("Arial", 17, "bold")
        ).pack(pady=12)

        ctk.CTkButton(
            self.container,
            text="Choose Level",
            command=self.mostrar_selector_niveles,
            fg_color="#024A6B",
            hover_color="#466777",
            width=220,
            height=48,
            font=("Arial", 17, "bold")
        ).pack(pady=8)

        ctk.CTkButton(
            self.container,
            text="Main Menu",
            command=self.flash_cards,
            fg_color="#64748B",
            hover_color="#475569",
            width=220,
            height=48,
            font=("Arial", 17, "bold")
        ).pack(pady=8)

 
# PUNTO DE ENTRADA PRINCIPAL

def reproducir_intro():
    """Muestra un video de introduccion (carpeta del programa: intro.mp4/.avi/.mkv/.mov) y luego sigue al login.
    Se salta con clic, Esc o Enter. Si no hay video o falta opencv, no hace nada."""
    ruta = next((os.path.join(os.getcwd(), "intro" + e) for e in (".mp4", ".avi", ".mkv", ".mov", ".webm")
                 if os.path.exists(os.path.join(os.getcwd(), "intro" + e))), None)
    if not ruta:
        return
    try:
        import cv2                      # pip install opencv-python
    except ImportError:
        print("Para ver el video: pip install opencv-python")
        return
    cap = cv2.VideoCapture(ruta)
    if not cap.isOpened():
        return
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    espera = max(1, int(1000 / fps))

    ventana = ctk.CTk()
    ventana.title("Tilcayo Speak")
    ventana.configure(fg_color="black")
    ventana.attributes("-fullscreen", True)
    pantalla = ctk.CTkLabel(ventana, text="", fg_color="black")
    pantalla.pack(fill="both", expand=True)
    ctk.CTkLabel(ventana, text="Click or press Esc to skip", text_color="#888888",
                 fg_color="black", font=("Arial", 12)).place(relx=0.99, rely=0.99, anchor="se")

    # Audio opcional: si existe intro.mp3 / intro.wav junto al video, suena a la vez
    try:
        audio = next((a for a in ("intro.mp3", "intro.wav", "intro.ogg") if os.path.exists(a)), None)
        if audio:
            pygame.mixer.init()
            pygame.mixer.music.load(audio)
            pygame.mixer.music.play()
    except Exception:
        pass

    estado = {"fin": False}

    def terminar(_e=None):
        if estado["fin"]:
            return
        estado["fin"] = True
        cap.release()
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass
        ventana.destroy()

    def siguiente():
        if estado["fin"]:
            return
        ok, cuadro = cap.read()
        if not ok:
            terminar()
            return
        an, al = ventana.winfo_width(), ventana.winfo_height()
        h, w = cuadro.shape[:2]
        esc = min(an / w, al / h)            # cabe en pantalla sin deformarse
        cuadro = cv2.resize(cuadro, (max(1, int(w * esc)), max(1, int(h * esc))))
        img = Image.fromarray(cv2.cvtColor(cuadro, cv2.COLOR_BGR2RGB))
        foto = ctk.CTkImage(light_image=img, dark_image=img, size=img.size)
        pantalla.configure(image=foto)
        pantalla.image = foto
        ventana.after(espera, siguiente)

    ventana.bind("<Escape>", terminar)
    ventana.bind("<Return>", terminar)
    ventana.bind("<Button-1>", terminar)
    ventana.after(100, siguiente)
    ventana.mainloop()


def main():
    # Trabajar siempre en la carpeta del programa (aunque se ejecute desde otra, p. ej. el Escritorio):
    # asi usuarios.csv, verbos.csv, Imagenes/, Audios/, Songs/... se buscan junto al .py
    os.chdir(os.path.dirname(os.path.abspath(__file__)))
    reparar_y_asegurar_csv()
    precalentar_microfono()     # el micro se prepara mientras se ve el video / el login
    reproducir_intro()          # video de introduccion (opcional) antes del login

    while True:
        sesion = {}

        def guardar_sesion(correo, nombre):
            sesion["correo"] = correo
            sesion["nombre"] = nombre

        LoginVentana(guardar_sesion).mainloop()
        if not sesion:             # cerró el login sin ingresar
            break

        app = AppPrincipal(sesion["correo"], sesion["nombre"])
        app.mainloop()
        if not app.sesion_cerrada:    # cerró la app con la X
            break                    # si pulsó "Salir ->", vuelve al login

if __name__ == "__main__":
    main()
