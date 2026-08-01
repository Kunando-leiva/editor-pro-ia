import customtkinter as ctk
from tkinter import ttk, messagebox, filedialog, Canvas, Toplevel
from PIL import Image, ImageDraw, ImageFont, ImageTk
import numpy as np
import whisper
import textwrap
from moviepy import concatenate_videoclips, AudioFileClip, CompositeVideoClip
from moviepy.video.VideoClip import VideoClip
from moviepy.video.io.VideoFileClip import VideoFileClip
import scipy.ndimage
import threading
import json
import os
from datetime import datetime
import io
import time
import re
from collections import defaultdict
import difflib
import shutil
import tempfile
import subprocess
import sys

# Configurar tema oscuro por defecto
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")

class EditorApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("🎬 Editor Pro - IA Generativa")
        self.geometry("1400x1100")
        self.imagenes_rutas = []
        self.audio_ruta = ""
        self.datos_edicion = [] 
        self.default_font = r"C:\Windows\Fonts\comic.ttf"
        self.ruta_proyecto = ""
        self.video_temp = None
        self.texto_original = ""
        self.preview_ruta_temp = None
        self.preview_proceso = None
        self.preview_proceso_activo = False
        self.procesando = False
        
        # Variables para portada
        self.portada_ruta = ""
        self.portada_duracion = 0.1
        self.portada_texto = ""
        
        # Variables para IA
        self.carpeta_imagenes_generadas = "imagenes_generadas"
        os.makedirs(self.carpeta_imagenes_generadas, exist_ok=True)
        self.usar_ia_para_imagenes = ctk.BooleanVar(value=True)
        self.prompts_generados = []
        
        # Configuración de agrupación
        self.grupo_frases = ctk.IntVar(value=4)
        self.usar_agrupacion = ctk.BooleanVar(value=True)
        
        # Configuración de subtítulos (ON/OFF)
        self.mostrar_subtitulos = ctk.BooleanVar(value=True)
        
        # Cargar configuraciones guardadas
        self.cargar_configuracion()
        
        # CREAR INTERFAZ AL FINAL
        self.crear_interfaz()

    # ==================== CONFIGURACIÓN ====================
    
    def cargar_configuracion(self):
        """Carga configuración guardada"""
        config_file = "editor_config.json"
        if os.path.exists(config_file):
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                    self.default_font = config.get('font', self.default_font)
                    self.mostrar_subtitulos.set(config.get('mostrar_subtitulos', True))
            except:
                pass

    # ==================== FUNCIONES DE DIVISIÓN DE TEXTO ====================
    
    def dividir_texto_en_frases(self, texto, max_palabras=5):
        """Divide el texto en frases para subtítulos"""
        palabras = texto.split()
        frases = []
        for i in range(0, len(palabras), max_palabras):
            frases.append(" ".join(palabras[i:i + max_palabras]))
        return frases

    # ==================== RECORTE DE VIDEO ====================
    
    def recortar_video(self):
        """Abre un video y lo recorta a las medidas especificadas"""
        if self.procesando:
            messagebox.showwarning("Espera", "Ya hay un proceso en curso.")
            return

        archivo = filedialog.askopenfilename(
            title="Selecciona el video a recortar",
            filetypes=[("Videos", "*.mp4 *.avi *.mov *.mkv *.webm")]
        )

        if not archivo:
            return

        win = ctk.CTkToplevel(self)
        win.title("✂️ Recortar Video")
        win.geometry("450x450")
        win.transient(self)
        win.grab_set()
        win.configure(fg_color="#1a1a1a")

        ctk.CTkLabel(win, text="✂️ RECORTAR VIDEO", font=("Arial", 16, "bold"), text_color="#ecf0f1").pack(pady=10)
        ctk.CTkLabel(win, text=f"Archivo: {os.path.basename(archivo)}", font=("Arial", 10), text_color="#bdc3c7").pack()

        ctk.CTkLabel(win, text="Medidas de recorte:", font=("Arial", 12, "bold"), text_color="#ecf0f1").pack(pady=10)

        frame_medidas = ctk.CTkFrame(win, fg_color="#2d2d2d")
        frame_medidas.pack(pady=5)

        ctk.CTkLabel(frame_medidas, text="Ancho:", text_color="#ecf0f1").pack(side="left", padx=5)
        ancho_entry = ctk.CTkEntry(frame_medidas, width=80, fg_color="#3d3d3d", text_color="white")
        ancho_entry.insert(0, "720")
        ancho_entry.pack(side="left", padx=5)

        ctk.CTkLabel(frame_medidas, text="Alto:", text_color="#ecf0f1").pack(side="left", padx=5)
        alto_entry = ctk.CTkEntry(frame_medidas, width=80, fg_color="#3d3d3d", text_color="white")
        alto_entry.insert(0, "1230")
        alto_entry.pack(side="left", padx=5)

        ctk.CTkLabel(win, text="Posición del recorte:", font=("Arial", 11, "bold"), text_color="#ecf0f1").pack(pady=10)

        posicion_var = ctk.StringVar(value="abajo")
        frame_posicion = ctk.CTkFrame(win, fg_color="#2d2d2d")
        frame_posicion.pack(pady=5)

        ctk.CTkRadioButton(frame_posicion, text="Centrado", variable=posicion_var, value="centrado", text_color="#ecf0f1").pack(side="left", padx=10)
        ctk.CTkRadioButton(frame_posicion, text="Arriba", variable=posicion_var, value="arriba", text_color="#ecf0f1").pack(side="left", padx=10)
        ctk.CTkRadioButton(frame_posicion, text="Abajo", variable=posicion_var, value="abajo", text_color="#ecf0f1").pack(side="left", padx=10)

        ctk.CTkLabel(win, text="Modo:", text_color="#ecf0f1").pack(pady=5)
        modo_var = ctk.StringVar(value="recortar")
        ctk.CTkOptionMenu(win, values=["recortar", "redimensionar"], variable=modo_var, width=150).pack()

        def procesar_recorte():
            try:
                ancho = int(ancho_entry.get())
                alto = int(alto_entry.get())
                modo = modo_var.get()
                posicion = posicion_var.get()

                if ancho < 1 or alto < 1:
                    messagebox.showerror("Error", "Las medidas deben ser números positivos.")
                    return

                win.destroy()

                def tarea_recorte():
                    self.procesando = True
                    try:
                        self.actualizar_progreso(0.1, "🔄 Cargando video...")
                        video = VideoFileClip(archivo)

                        self.actualizar_progreso(0.3, f"📐 {modo} video a {ancho}x{alto}...")

                        if modo == "recortar":
                            # Método CORRECTO para MoviePy
                            # Primero redimensionamos al alto deseado
                            video_redim = video.resize(height=alto)
                            
                            # Calculamos posición X (centrado)
                            x_inicio = (video_redim.w - ancho) / 2
                            
                            # Calculamos posición Y según la opción
                            if posicion == "abajo":
                                y_inicio = 0
                            elif posicion == "arriba":
                                y_inicio = video_redim.h - alto
                            else:  # centrado
                                y_inicio = (video_redim.h - alto) / 2
                            
                            # Recortar con los valores calculados
                            video_recortado = video_redim.crop(
                                x1=x_inicio,
                                y1=y_inicio,
                                x2=x_inicio + ancho,
                                y2=y_inicio + alto
                            )
                        else:
                            # Redimensionar forzando medidas
                            video_recortado = video.resize(newsize=(ancho, alto))

                        ruta_salida = filedialog.asksaveasfilename(
                            defaultextension=".mp4",
                            filetypes=[("Video MP4", "*.mp4")],
                            initialfile="video_recortado.mp4"
                        )

                        if ruta_salida:
                            self.actualizar_progreso(0.7, "💾 Guardando video recortado...")
                            video_recortado.write_videofile(ruta_salida, fps=24, codec="libx264", audio_codec="aac")
                            video.close()
                            video_recortado.close()
                            self.actualizar_progreso(1.0, "✅ Video recortado!")
                            messagebox.showinfo("✅ Éxito", f"Video recortado guardado en:\n{ruta_salida}")

                            respuesta = messagebox.askyesno("📹 Extraer frames", "¿Quieres extraer frames del video recortado para usarlos como imágenes?")
                            if respuesta:
                                self.convertir_video_a_imagenes(ruta_salida)
                        else:
                            video.close()
                            video_recortado.close()
                            self.actualizar_progreso(0, "Proceso cancelado")
                    except Exception as e:
                        self.actualizar_progreso(0, f"❌ Error: {str(e)}")
                        import traceback
                        traceback.print_exc()
                        messagebox.showerror("Error", f"Error al recortar video:\n{str(e)}")
                    finally:
                        self.procesando = False

                threading.Thread(target=tarea_recorte, daemon=True).start()

            except ValueError:
                messagebox.showerror("Error", "Ingresa números válidos para ancho y alto.")

        ctk.CTkButton(win, text="✂️ RECORTAR", command=procesar_recorte, fg_color="#27ae60", height=35, font=("Arial", 12, "bold")).pack(pady=15)
        ctk.CTkButton(win, text="Cancelar", command=win.destroy, fg_color="#7f8c8d", height=30).pack(pady=5)

    # ==================== CONVERTIR VIDEO A IMÁGENES ====================
    
    def convertir_video_a_imagenes(self, ruta_video=None):
        """Convierte un video en imágenes (frames) cada 2 segundos"""
        if not ruta_video:
            ruta_video = filedialog.askopenfilename(
                title="Selecciona el video",
                filetypes=[("Videos", "*.mp4 *.avi *.mov *.mkv *.webm")]
            )
            
            if not ruta_video:
                return
        
        win = ctk.CTkToplevel(self)
        win.title("📹 Extraer Frames")
        win.geometry("350x200")
        win.transient(self)
        win.grab_set()
        win.configure(fg_color="#1a1a1a")
        
        ctk.CTkLabel(win, text="📹 EXTRAER FRAMES", font=("Arial", 14, "bold"), text_color="#ecf0f1").pack(pady=10)
        ctk.CTkLabel(win, text=f"Video: {os.path.basename(ruta_video)}", font=("Arial", 10), text_color="#bdc3c7").pack()
        
        ctk.CTkLabel(win, text="Intervalo (segundos):", text_color="#ecf0f1").pack(pady=5)
        intervalo_entry = ctk.CTkEntry(win, width=80, fg_color="#3d3d3d", text_color="white")
        intervalo_entry.insert(0, "2.0")
        intervalo_entry.pack()
        
        def procesar_extraccion():
            try:
                intervalo = float(intervalo_entry.get())
                if intervalo < 0.5:
                    intervalo = 0.5
                win.destroy()
                
                def tarea_extraer():
                    self.procesando = True
                    try:
                        self.actualizar_progreso(0.1, "🔄 Cargando video...")
                        video = VideoFileClip(ruta_video)
                        
                        duracion = video.duration
                        
                        # Limpiar carpeta
                        imagenes = [f for f in os.listdir(self.carpeta_imagenes_generadas) 
                                   if f.endswith(('.png', '.jpg', '.jpeg', '.webp'))]
                        for img in imagenes:
                            try:
                                os.remove(os.path.join(self.carpeta_imagenes_generadas, img))
                            except:
                                pass
                        
                        self.actualizar_progreso(0.2, "📷 Extrayendo frames...")
                        
                        tiempos = []
                        t = 0
                        while t < duracion:
                            tiempos.append(t)
                            t += intervalo
                        
                        total = len(tiempos)
                        if total == 0:
                            messagebox.showerror("Error", "El video es demasiado corto.")
                            return
                        
                        for i, t in enumerate(tiempos):
                            frame = video.get_frame(t)
                            img = Image.fromarray(frame)
                            img = self.recortar_para_video(img)
                            
                            nombre = f"imagen_{i+1:03d}.png"
                            ruta_guardado = os.path.join(self.carpeta_imagenes_generadas, nombre)
                            img.save(ruta_guardado)
                            
                            self.actualizar_progreso(0.2 + (i / total) * 0.7, f"📷 Frame {i+1}/{total}")
                        
                        video.close()
                        
                        self.imagenes_rutas = sorted([os.path.join(self.carpeta_imagenes_generadas, f) 
                                                     for f in os.listdir(self.carpeta_imagenes_generadas) 
                                                     if f.endswith(('.png', '.jpg', '.jpeg', '.webp'))])
                        
                        self.label_estado_ia.configure(text=f"📷 {len(self.imagenes_rutas)} frames extraídos")
                        self.actualizar_progreso(1.0, f"✅ {total} frames extraídos")
                        
                        messagebox.showinfo(
                            "✅ Éxito", 
                            f"{total} frames extraídos del video.\n\n"
                            "Ahora usa 'ASIGNAR IMÁGENES AUTOMÁTICO' para asignarlos a los clips."
                        )
                        
                    except Exception as e:
                        self.actualizar_progreso(0, f"❌ Error: {str(e)}")
                        import traceback
                        traceback.print_exc()
                        messagebox.showerror("Error", f"Error al extraer frames:\n{str(e)}")
                    finally:
                        self.procesando = False
                
                threading.Thread(target=tarea_extraer, daemon=True).start()
                
            except ValueError:
                messagebox.showerror("Error", "Ingresa un número válido para el intervalo.")
        
        ctk.CTkButton(win, text="📹 EXTRAER", command=procesar_extraccion, fg_color="#27ae60", height=35, font=("Arial", 12, "bold")).pack(pady=15)
        ctk.CTkButton(win, text="Cancelar", command=win.destroy, fg_color="#7f8c8d", height=30).pack(pady=5)

    # ==================== GENERACIÓN DE PROMPTS PARA IA ====================
    
    def extraer_tema_principal(self, texto):
        """Extrae el tema principal del texto para generar prompts coherentes"""
        temas = {
            'naturaleza': ['bosque', 'montaña', 'río', 'mar', 'flor', 'árbol', 'jardín', 'paisaje', 'naturaleza', 'verde'],
            'magia': ['magia', 'mágico', 'hechizo', 'poder', 'energía', 'luz', 'brillo', 'destello', 'hechicero'],
            'guerra': ['guerra', 'batalla', 'ejército', 'héroe', 'espada', 'escudo', 'combate', 'guerrero', 'lucha'],
            'amor': ['amor', 'corazón', 'beso', 'abrazo', 'sentimiento', 'romance', 'pasión'],
            'aventura': ['aventura', 'viaje', 'explorar', 'descubrir', 'camino', 'exploración', 'descubrimiento'],
            'fantasía': ['reino', 'dragón', 'elfo', 'trono', 'corona', 'castillo', 'mítico', 'leyenda'],
            'futuro': ['futuro', 'tecnología', 'robot', 'espacio', 'nave', 'cibernético', 'digital'],
            'histórico': ['antiguo', 'reino', 'imperio', 'gladiador', 'medieval', 'épico', 'clásico'],
            'misterio': ['misterio', 'secreto', 'oculto', 'sombra', 'misterioso', 'enigma'],
            'belleza': ['belleza', 'hermoso', 'bello', 'bonito', 'precioso', 'esplendor'],
            'familia': ['familia', 'hogar', 'padre', 'madre', 'hermano', 'hijo', 'amor'],
            'amistad': ['amigo', 'amistad', 'compañero', 'juntos', 'hermandad'],
            'tristeza': ['triste', 'llorar', 'dolor', 'soledad', 'melancolía', 'tristeza'],
            'alegría': ['alegría', 'feliz', 'celebración', 'fiesta', 'risa', 'disfrutar'],
        }
        
        texto_lower = texto.lower()
        temas_encontrados = []
        
        for tema, palabras in temas.items():
            for palabra in palabras:
                if palabra in texto_lower:
                    temas_encontrados.append(tema)
                    break
        
        if temas_encontrados:
            from collections import Counter
            tema_comun = Counter(temas_encontrados).most_common(1)[0][0]
            return tema_comun
        else:
            palabras = texto.split()
            if len(palabras) >= 3:
                return " ".join(palabras[:3])
            return texto if texto else "escena"

    def generar_prompt_contextual(self, frases, tema, contexto_general=""):
        """Genera un prompt detallado y contextual para la IA"""
        
        frases_completas = " ".join(frases)
        
        estilos = [
            "cinematográfico",
            "alta calidad",
            "4K",
            "detallado",
            "iluminación profesional",
            "composición cinematográfica",
            "colores vibrantes"
        ]
        
        elementos_tema = {
            'naturaleza': 'paisaje natural, vegetación exuberante, colores verdes y azules, luz natural',
            'magia': 'efectos mágicos, brillos, energía luminosa, colores vibrantes, atmósfera mística',
            'guerra': 'escena épica de batalla, armaduras, banderas, dramático, acción intensa',
            'amor': 'ambiente romántico, atardecer, colores cálidos, suave, emocional',
            'aventura': 'paisaje épico, horizonte, camino, exploración, espíritu de descubrimiento',
            'fantasía': 'reino mágico, criaturas fantásticas, castillo, misterioso, legendario',
            'futuro': 'tecnología avanzada, neón, futurista, urbano, elegante',
            'histórico': 'ambientación antigua, épica, estilo medieval, detallado',
            'misterio': 'atmósfera misteriosa, sombras, intriga, oscuro, enigmático',
            'belleza': 'escena hermosa, armonía, elegancia, esplendor visual',
            'familia': 'ambiente cálido, hogareño, unión, amor familiar',
            'amistad': 'camaradería, juntos, compañerismo, confianza',
            'tristeza': 'atmósfera melancólica, emotiva, profunda, reflexiva',
            'alegría': 'ambiente festivo, alegre, luminoso, vibrante'
        }
        
        prompt_parts = [
            f"[CONTEXTO: {contexto_general[:100] if contexto_general else tema.upper()}]",
            f'"{frases_completas}"',
            "",
            f"TEMA PRINCIPAL: {tema}",
            "",
            "DESCRIPCIÓN VISUAL:",
        ]
        
        if tema in elementos_tema:
            prompt_parts.append(f"• {elementos_tema[tema]}")
        else:
            prompt_parts.append("• Escena narrativa que representa el momento descrito")
        
        if contexto_general and len(contexto_general) > 10:
            prompt_parts.append(f"• Contexto narrativo: {contexto_general[:150]}...")
        
        prompt_parts.extend([
            "",
            "ESTILO: " + ", ".join(estilos),
            "FORMATO: 768x1230 píxeles (vertical)",
            "--ar 9:16 --no filtros, dibujos, arte, ilustración, texto, letras"
        ])
        
        return "\n".join(prompt_parts)

    def generar_todos_los_prompts(self):
        """Genera prompts para todos los grupos de frases"""
        if not self.datos_edicion:
            messagebox.showwarning("Aviso", "Primero analiza la narrativa.")
            return []
        
        grupos = {}
        for idx, data in enumerate(self.datos_edicion):
            grupo_id = data.get('grupo', idx + 1)
            if grupo_id not in grupos:
                grupos[grupo_id] = {
                    'indices': [],
                    'frases': [],
                    'contexto': data.get('contexto_grupo', ''),
                    'tiempo_inicio': data['start'],
                    'tiempo_fin': data['end']
                }
            grupos[grupo_id]['indices'].append(idx)
            grupos[grupo_id]['frases'].append(data['text'])
            if data.get('contexto_grupo') and not grupos[grupo_id]['contexto']:
                grupos[grupo_id]['contexto'] = data['contexto_grupo']
        
        prompts = []
        for grupo_id, grupo in grupos.items():
            frases_unidas = " ".join(grupo['frases'])
            tema = self.extraer_tema_principal(frases_unidas)
            
            prompt = self.generar_prompt_contextual(
                frases=grupo['frases'],
                tema=tema,
                contexto_general=grupo['contexto'] or self.texto_original[:200] if self.texto_original else ""
            )
            
            prompt_data = {
                'grupo_id': grupo_id,
                'indices': grupo['indices'],
                'frases': grupo['frases'],
                'prompt': prompt,
                'tema': tema,
                'tiempo_inicio': grupo['tiempo_inicio'],
                'tiempo_fin': grupo['tiempo_fin']
            }
            prompts.append(prompt_data)
            
            for idx in grupo['indices']:
                self.datos_edicion[idx]['prompt_ia'] = prompt
                self.datos_edicion[idx]['tema_ia'] = tema
        
        self.prompts_generados = prompts
        self.actualizar_tabla()
        self.label_estado_ia.configure(text=f"🤖 {len(prompts)} prompts generados")
        return prompts

    # ==================== CREAR INTERFAZ ====================
    
    def crear_interfaz(self):
        """Crea toda la interfaz de usuario"""
        # Frame principal con fondo oscuro
        self.frame_principal = ctk.CTkFrame(self, fg_color="#1a1a1a")
        self.frame_principal.pack(fill="both", expand=True, padx=10, pady=10)
        
        # --- BARRA DE HERRAMIENTAS SUPERIOR ---
        self.frame_toolbar = ctk.CTkFrame(self.frame_principal, fg_color="#2d2d2d")
        self.frame_toolbar.pack(fill="x", pady=5)
        
        ctk.CTkButton(self.frame_toolbar, text="📂 Guardar Proyecto", command=self.guardar_proyecto, fg_color="#6c3483", width=120).pack(side="left", padx=5)
        ctk.CTkButton(self.frame_toolbar, text="📁 Cargar Proyecto", command=self.cargar_proyecto, fg_color="#d35400", width=120).pack(side="left", padx=5)
        ctk.CTkButton(self.frame_toolbar, text="🔄 NUEVO PROYECTO", command=self.nuevo_proyecto, fg_color="#c0392b", text_color="white", width=120).pack(side="left", padx=5)
        ctk.CTkButton(self.frame_toolbar, text="🗑️ Limpiar Imágenes", command=self.limpiar_imagenes, fg_color="#c0392b", width=120).pack(side="left", padx=5)
        
        # --- SECCIÓN DE CARGA ---
        self.frame_carga = ctk.CTkFrame(self.frame_principal, fg_color="#2d2d2d")
        self.frame_carga.pack(fill="x", pady=5)
        
        ctk.CTkButton(
            self.frame_carga, 
            text="📷 1. Cargar Imágenes (Manual)", 
            command=self.cargar_imagenes_automatico, 
            fg_color="#27ae60",
            width=200
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(self.frame_carga, text="🎵 2. Cargar Audio", command=self.cargar_audio, fg_color="#2980b9", width=150).pack(side="left", padx=5)
        ctk.CTkButton(self.frame_carga, text="📝 2b. Pegar Texto Original", command=self.pegar_texto_original, fg_color="#2980b9", width=200).pack(side="left", padx=5)
        
        ctk.CTkButton(
            self.frame_carga,
            text="🚀 3. PROCESO COMPLETO",
            command=self.proceso_completo_automatico,
            fg_color="#f1c40f",
            text_color="black",
            width=200,
            font=("Arial", 14, "bold")
        ).pack(side="left", padx=5)
        
        # --- SECCIÓN IA ---
        self.frame_ia = ctk.CTkFrame(self.frame_principal, fg_color="#2d2d2d")
        self.frame_ia.pack(fill="x", padx=20, pady=5)
        
        ctk.CTkLabel(self.frame_ia, text="🤖 GENERACIÓN DE PROMPTS:", font=("Arial", 12, "bold"), text_color="#ecf0f1").pack(side="left", padx=5)
        
        ctk.CTkButton(
            self.frame_ia,
            text="📝 GENERAR PROMPTS",
            command=self.generar_y_mostrar_prompts,
            fg_color="#9b59b6",
            width=180
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            self.frame_ia,
            text="📤 EXPORTAR GUÍA IA",
            command=self.exportar_guia_para_ia,
            fg_color="#3498db",
            width=180
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            self.frame_ia,
            text="🎨 ASIGNAR IMÁGENES AUTOMÁTICO",
            command=self.asignar_imagenes_segun_narrativa,
            fg_color="#e67e22",
            width=220
        ).pack(side="left", padx=5)
        
        self.label_estado_ia = ctk.CTkLabel(self.frame_ia, text="🤖 IA: Inactiva", font=("Arial", 10), text_color="#bdc3c7")
        self.label_estado_ia.pack(side="left", padx=10)
        
        # --- SECCIÓN VIDEO ---
        self.frame_video = ctk.CTkFrame(self.frame_principal, fg_color="#2d2d2d")
        self.frame_video.pack(fill="x", padx=20, pady=5)
        
        ctk.CTkLabel(self.frame_video, text="🎬 RECORTE DE VIDEO:", font=("Arial", 12, "bold"), text_color="#ecf0f1").pack(side="left", padx=5)
        
        ctk.CTkButton(
            self.frame_video,
            text="✂️ RECORTAR VIDEO",
            command=self.recortar_video,
            fg_color="#8e44ad",
            width=180
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            self.frame_video,
            text="📹 VIDEO → IMÁGENES",
            command=self.convertir_video_a_imagenes,
            fg_color="#2ecc71",
            width=180
        ).pack(side="left", padx=5)
        
        ctk.CTkCheckBox(
            self.frame_video,
            text="📝 Mostrar Subtítulos",
            variable=self.mostrar_subtitulos,
            text_color="#ecf0f1"
        ).pack(side="left", padx=10)
        
        # --- SECCIÓN CORRECCIÓN DE TEXTO ---
        self.frame_correccion = ctk.CTkFrame(self.frame_principal, fg_color="#2d2d2d")
        self.frame_correccion.pack(fill="x", padx=20, pady=5)
        
        ctk.CTkLabel(self.frame_correccion, text="✏️ CORRECCIÓN DE SUBTÍTULOS:", font=("Arial", 12, "bold"), text_color="#ecf0f1").pack(side="left", padx=5)
        
        ctk.CTkButton(
            self.frame_correccion,
            text="🔍 CORREGIR ORTOGRAFÍA",
            command=self.corregir_ortografia,
            fg_color="#8e44ad",
            width=180
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            self.frame_correccion,
            text="✏️ EDITAR MANUALMENTE",
            command=self.editar_subtitulos_masivo,
            fg_color="#e67e22",
            width=150
        ).pack(side="left", padx=5)
        
        self.label_texto_original = ctk.CTkLabel(self.frame_correccion, text="📄 Texto original: No cargado", font=("Arial", 10), text_color="#bdc3c7")
        self.label_texto_original.pack(side="left", padx=10)
        
        # --- SECCIÓN CONFIGURACIÓN DE AGRUPACIÓN ---
        self.frame_agrupacion = ctk.CTkFrame(self.frame_principal, fg_color="#2d2d2d")
        self.frame_agrupacion.pack(fill="x", padx=20, pady=5)
        
        ctk.CTkLabel(self.frame_agrupacion, text="📊 AGRUPACIÓN DE FRASES:", font=("Arial", 12, "bold"), text_color="#ecf0f1").pack(side="left", padx=5)
        
        ctk.CTkCheckBox(
            self.frame_agrupacion, 
            text="Agrupar frases similares", 
            variable=self.usar_agrupacion,
            text_color="#ecf0f1"
        ).pack(side="left", padx=5)
        
        ctk.CTkLabel(self.frame_agrupacion, text="Frases por grupo:", text_color="#ecf0f1").pack(side="left", padx=(10, 2))
        self.grupo_frases_spinbox = ctk.CTkEntry(self.frame_agrupacion, width=40, fg_color="#3d3d3d", text_color="white")
        self.grupo_frases_spinbox.insert(0, "4")
        self.grupo_frases_spinbox.pack(side="left", padx=2)
        
        ctk.CTkButton(
            self.frame_agrupacion, 
            text="🔄 Agrupar Ahora", 
            command=self.agrupar_frases_similares,
            fg_color="#1abc9c",
            width=120
        ).pack(side="left", padx=5)
        
        # --- SECCIÓN PORTADA ---
        self.frame_portada = ctk.CTkFrame(self.frame_principal, fg_color="#2d2d2d")
        self.frame_portada.pack(fill="x", padx=20, pady=5)
        
        ctk.CTkLabel(self.frame_portada, text="🎬 PORTADA:", font=("Arial", 12, "bold"), text_color="#ecf0f1").pack(side="left", padx=5)
        
        ctk.CTkButton(self.frame_portada, text="🖼️ Seleccionar imagen", command=self.seleccionar_portada, fg_color="#8e44ad", width=140).pack(side="left", padx=5)
        
        ctk.CTkLabel(self.frame_portada, text="Duración:", text_color="#ecf0f1").pack(side="left", padx=(10, 2))
        self.portada_duracion_entry = ctk.CTkEntry(self.frame_portada, width=50, fg_color="#3d3d3d", text_color="white")
        self.portada_duracion_entry.insert(0, "1.0")
        self.portada_duracion_entry.pack(side="left", padx=2)
        ctk.CTkLabel(self.frame_portada, text="seg", text_color="#ecf0f1").pack(side="left", padx=2)
        
        ctk.CTkLabel(self.frame_portada, text="Texto:", text_color="#ecf0f1").pack(side="left", padx=(10, 2))
        self.portada_texto_entry = ctk.CTkEntry(self.frame_portada, width=120, fg_color="#3d3d3d", text_color="white")
        self.portada_texto_entry.insert(0, "Video")
        self.portada_texto_entry.pack(side="left", padx=2)
        
        self.portada_label = ctk.CTkLabel(self.frame_portada, text="📷 Ninguna", font=("Arial", 10), text_color="#bdc3c7")
        self.portada_label.pack(side="left", padx=10)
        
        # --- SECCIÓN ESTILO DE SUBTÍTULOS ---
        self.frame_subtitulos = ctk.CTkFrame(self.frame_principal, fg_color="#2d2d2d")
        self.frame_subtitulos.pack(fill="x", padx=20, pady=5)
        
        ctk.CTkLabel(self.frame_subtitulos, text="📝 SUBTÍTULOS:", font=("Arial", 12, "bold"), text_color="#ecf0f1").pack(side="left", padx=5)
        
        ctk.CTkLabel(self.frame_subtitulos, text="Palabras:", text_color="#ecf0f1").pack(side="left", padx=(10, 2))
        self.palabras_por_linea_var = ctk.StringVar(value="5")
        ctk.CTkEntry(self.frame_subtitulos, textvariable=self.palabras_por_linea_var, width=35, fg_color="#3d3d3d", text_color="white").pack(side="left", padx=2)
        
        ctk.CTkLabel(self.frame_subtitulos, text="Estilo:", text_color="#ecf0f1").pack(side="left", padx=(10, 2))
        self.estilo_sub_var = ctk.StringVar(value="CapCut")
        ctk.CTkOptionMenu(self.frame_subtitulos, values=["CapCut", "YouTube", "TikTok", "Personalizado"], variable=self.estilo_sub_var, width=100, fg_color="#3d3d3d", text_color="white").pack(side="left", padx=2)
        
        ctk.CTkButton(self.frame_subtitulos, text="⚡ Aplicar", command=self.aplicar_estilo_subtitulos, fg_color="#1abc9c", width=80).pack(side="left", padx=5)
        
        # --- BARRA DE PROGRESO ---
        self.frame_progreso = ctk.CTkFrame(self.frame_principal, fg_color="#2d2d2d")
        self.frame_progreso.pack(fill="x", padx=20, pady=5)
        
        self.label_progreso = ctk.CTkLabel(self.frame_progreso, text="Esperando acción...", font=("Arial", 11), text_color="#ecf0f1")
        self.label_progreso.pack(pady=2)
        
        self.progressbar = ctk.CTkProgressBar(self.frame_progreso, width=400, height=15, fg_color="#3d3d3d", progress_color="#3498db")
        self.progressbar.pack(pady=2)
        self.progressbar.set(0)
        
        # --- FRAME PRINCIPAL: TABLA + VISTA PREVIA ---
        self.frame_tabla_preview = ctk.CTkFrame(self.frame_principal, fg_color="#1a1a1a")
        self.frame_tabla_preview.pack(fill="both", expand=True, pady=5)
        
        # Tabla
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", 
                       background="#2d2d2d", 
                       foreground="white", 
                       fieldbackground="#2d2d2d",
                       selectbackground="#3d3d3d")
        style.configure("Treeview.Heading", 
                       background="#1a1a1a", 
                       foreground="white",
                       fieldbackground="#1a1a1a")
        
        self.tree = ttk.Treeview(self.frame_tabla_preview, columns=("Texto", "Start", "End", "Imagen", "Grupo", "Tema"), show="headings")
        self.tree.heading("Texto", text="Texto")
        self.tree.heading("Start", text="Inicio")
        self.tree.heading("End", text="Fin")
        self.tree.heading("Imagen", text="Imagen")
        self.tree.heading("Grupo", text="Grupo")
        self.tree.heading("Tema", text="Tema")
        self.tree.column("Texto", width=180)
        self.tree.column("Start", width=70)
        self.tree.column("End", width=70)
        self.tree.column("Imagen", width=150)
        self.tree.column("Grupo", width=60)
        self.tree.column("Tema", width=150)
        self.tree.bind("<Double-1>", self.editar_fila)
        self.tree.pack(side="left", fill="both", expand=True, pady=5, padx=5)
        
        # Frame para vista previa
        self.frame_preview = ctk.CTkFrame(self.frame_tabla_preview, width=300, fg_color="#1a1a1a")
        self.frame_preview.pack(side="right", fill="both", expand=True, padx=5, pady=5)
        
        self.label_preview = ctk.CTkLabel(self.frame_preview, text="Vista Previa\n(selecciona un clip)", font=("Arial", 12), text_color="#ecf0f1")
        self.label_preview.pack(expand=True, fill="both")
        
        self.canvas_preview = Canvas(self.frame_preview, width=280, height=400, bg="#1a1a1a", highlightthickness=0)
        self.canvas_preview.pack(expand=True, fill="both", padx=10, pady=5)
        
        # --- BOTONES DE CONTROL ---
        self.frame_controles = ctk.CTkFrame(self.frame_principal, fg_color="#2d2d2d")
        self.frame_controles.pack(fill="x", pady=5)
        
        ctk.CTkButton(self.frame_controles, text="👁️ VISTA PREVIA", fg_color="#1abc9c", command=self.vista_previa, width=120).pack(side="left", padx=5)
        ctk.CTkButton(self.frame_controles, text="⏹️ Detener Vista", fg_color="#7f8c8d", command=self.detener_vista_previa, width=120).pack(side="left", padx=5)
        ctk.CTkButton(self.frame_controles, text="🎬 PREVIEW VIDEO", fg_color="#e67e22", command=self.preview_video_completo, width=120).pack(side="left", padx=5)
        ctk.CTkButton(self.frame_controles, text="⏹️ Detener Preview", fg_color="#7f8c8d", command=self.detener_preview_video, width=120).pack(side="left", padx=5)
        
        self.zoom_inteligente_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(self.frame_controles, text="Zoom inteligente", variable=self.zoom_inteligente_var, text_color="#ecf0f1").pack(side="left", padx=(10, 5))
        
        # --- BOTÓN GENERAR VIDEO ---
        self.frame_generar = ctk.CTkFrame(self.frame_principal, fg_color="#2d2d2d")
        self.frame_generar.pack(fill="x", pady=5)
        
        ctk.CTkButton(
            self.frame_generar, 
            text="🎬 GENERAR VIDEO FINAL", 
            fg_color="#27ae60", 
            command=self.generar_video, 
            height=40, 
            font=("Arial", 14, "bold")
        ).pack(pady=5, fill="x", padx=50)

    # ==================== FUNCIONES DEL EDITOR ====================
    
    def limpiar_imagenes(self):
        """Elimina todas las imágenes de la carpeta imagenes_generadas/"""
        respuesta = messagebox.askyesno(
            "🗑️ Limpiar Imágenes",
            "¿Estás seguro de que quieres eliminar TODAS las imágenes\n"
            "de la carpeta 'imagenes_generadas/'?\n\n"
            "⚠️ Esta acción no se puede deshacer."
        )
        
        if not respuesta:
            return
        
        imagenes = [f for f in os.listdir(self.carpeta_imagenes_generadas) 
                   if f.endswith(('.png', '.jpg', '.jpeg', '.webp'))]
        
        if not imagenes:
            messagebox.showinfo("Info", "No hay imágenes para limpiar.")
            return
        
        eliminadas = 0
        for img in imagenes:
            try:
                os.remove(os.path.join(self.carpeta_imagenes_generadas, img))
                eliminadas += 1
            except Exception as e:
                print(f"❌ Error eliminando {img}: {e}")
        
        self.imagenes_rutas = []
        self.prompts_generados = []
        
        messagebox.showinfo(
            "✅ Limpieza Completada",
            f"Se eliminaron {eliminadas} imágenes.\n\n"
            f"📁 Carpeta: {self.carpeta_imagenes_generadas}/\n"
            f"💡 Ahora puedes cargar nuevas imágenes empezando desde imagen_001.png"
        )

    def cargar_imagenes_automatico(self):
        """Carga imágenes y las guarda automáticamente con nombres imagen_001.png, etc."""
        archivos = filedialog.askopenfilenames(
            title="Selecciona tus imágenes (en orden)",
            filetypes=[("Imágenes", "*.jpg *.png *.jpeg *.webp")]
        )
        
        if not archivos:
            return
        
        archivos = list(archivos)  # Mantener orden de selección
        
        existentes = [f for f in os.listdir(self.carpeta_imagenes_generadas) 
                     if f.startswith('imagen_') and f.endswith(('.png', '.jpg', '.jpeg'))]
        
        if existentes:
            respuesta = messagebox.askyesno(
                "Imágenes existentes",
                f"Hay {len(existentes)} imágenes en la carpeta.\n\n"
                "¿Quieres eliminarlas y empezar desde imagen_001.png?"
            )
            if respuesta:
                for f in existentes:
                    try:
                        os.remove(os.path.join(self.carpeta_imagenes_generadas, f))
                    except:
                        pass
                siguiente_numero = 1
            else:
                numeros = []
                for f in existentes:
                    try:
                        num = int(f.split('_')[1].split('.')[0])
                        numeros.append(num)
                    except:
                        continue
                siguiente_numero = max(numeros) + 1 if numeros else 1
        else:
            siguiente_numero = 1
        
        copiadas = 0
        for i, archivo in enumerate(archivos):
            num = siguiente_numero + i
            extension = os.path.splitext(archivo)[1]
            nuevo_nombre = f"imagen_{num:03d}{extension}"
            ruta_destino = os.path.join(self.carpeta_imagenes_generadas, nuevo_nombre)
            
            try:
                shutil.copy2(archivo, ruta_destino)
                copiadas += 1
                print(f"✅ {os.path.basename(archivo)} → {nuevo_nombre}")
            except Exception as e:
                print(f"❌ Error copiando {archivo}: {e}")
        
        self.actualizar_progreso(0, f"✅ {copiadas} imágenes copiadas")
        
        self.imagenes_rutas = sorted([os.path.join(self.carpeta_imagenes_generadas, f) 
                                     for f in os.listdir(self.carpeta_imagenes_generadas) 
                                     if f.endswith(('.png', '.jpg', '.jpeg'))])
        
        messagebox.showinfo(
            "Éxito",
            f"✅ {copiadas} imágenes cargadas\n\n"
            f"📁 Carpeta: {self.carpeta_imagenes_generadas}/\n"
            f"📝 Nombres: imagen_{siguiente_numero:03d}.png al imagen_{siguiente_numero+copiadas-1:03d}.png"
        )

    def pegar_texto_original(self):
        """Abre una ventana para pegar el texto original directamente"""
        win = ctk.CTkToplevel(self)
        win.title("📝 Pegar Texto Original")
        win.geometry("700x500")
        win.transient(self)
        win.grab_set()
        win.configure(fg_color="#1a1a1a")
        
        ctk.CTkLabel(win, text="Pega aquí el texto CORRECTO de la narrativa:", font=("Arial", 12, "bold"), text_color="#ecf0f1").pack(pady=10)
        ctk.CTkLabel(win, text="(El programa usará este texto para corregir los subtítulos y generar prompts)", font=("Arial", 10), text_color="#bdc3c7").pack()
        
        text_area = ctk.CTkTextbox(win, width=650, height=350, font=("Arial", 12), fg_color="#2d2d2d", text_color="white")
        text_area.pack(padx=20, pady=10, fill="both", expand=True)
        
        if self.texto_original:
            text_area.insert("1.0", self.texto_original)
        
        frame_botones = ctk.CTkFrame(win, fg_color="#1a1a1a")
        frame_botones.pack(pady=10)
        
        def guardar_texto():
            texto = text_area.get("1.0", "end").strip()
            if not texto:
                messagebox.showwarning("Aviso", "El texto no puede estar vacío.")
                return
            
            self.texto_original = texto
            self.label_texto_original.configure(text=f"📄 Texto original: {len(texto)} caracteres")
            messagebox.showinfo("Éxito", f"✅ Texto original guardado.\n\n📊 Caracteres: {len(texto)}\n💡 Ahora usa 'PROCESO COMPLETO' o 'GENERAR PROMPTS'")
            win.destroy()
        
        ctk.CTkButton(frame_botones, text="✅ Guardar Texto", command=guardar_texto, fg_color="#27ae60", width=150).pack(side="left", padx=10)
        ctk.CTkButton(frame_botones, text="❌ Cancelar", command=win.destroy, fg_color="#7f8c8d", width=150).pack(side="left", padx=10)

    def corregir_ortografia(self):
        """Corrige SOLO palabras mal escritas, mantiene la estructura y tiempos"""
        if not self.datos_edicion:
            messagebox.showwarning("Aviso", "Primero analiza la narrativa.")
            return
        
        if not self.texto_original:
            messagebox.showwarning("Aviso", "Primero pega el texto original.")
            return
        
        import re
        from difflib import get_close_matches
        
        texto_original_limpio = self.texto_original.replace('\n', ' ').replace('\r', ' ')
        
        palabras_originales = re.findall(r'\b[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ]+\b', texto_original_limpio.lower())
        palabras_correctas = set(palabras_originales)
        print(f"📝 Palabras correctas: {len(palabras_correctas)}")
        
        def corregir_palabra(palabra):
            palabra_limpia = palabra.lower().strip('.,;:!?()"\'')
            
            if palabra_limpia in palabras_correctas:
                return palabra
            
            coincidencias = get_close_matches(palabra_limpia, palabras_correctas, n=1, cutoff=0.7)
            
            if coincidencias:
                palabra_corregida = coincidencias[0]
                if palabra[0].isupper():
                    palabra_corregida = palabra_corregida.capitalize()
                if palabra[-1] in '.,;:!?':
                    palabra_corregida = palabra_corregida + palabra[-1]
                return palabra_corregida
            
            return palabra
        
        def corregir_texto(texto):
            palabras = texto.split()
            palabras_corregidas = []
            
            for palabra in palabras:
                puntuacion = ''
                palabra_base = palabra
                if palabra and palabra[-1] in '.,;:!?':
                    puntuacion = palabra[-1]
                    palabra_base = palabra[:-1]
                
                palabra_corregida = corregir_palabra(palabra_base)
                
                if palabra_corregida == palabra_base:
                    palabras_corregidas.append(palabra)
                else:
                    palabras_corregidas.append(palabra_corregida + puntuacion)
            
            return ' '.join(palabras_corregidas)
        
        corregidos = 0
        sin_cambios = 0
        
        for data in self.datos_edicion:
            texto_original_sub = data['text']
            texto_corregido = corregir_texto(texto_original_sub)
            
            if texto_corregido != texto_original_sub:
                data['text'] = texto_corregido
                corregidos += 1
                print(f"✅ '{texto_original_sub[:35]}...' → '{texto_corregido[:35]}...'")
            else:
                sin_cambios += 1
                print(f"⏸️ Sin cambios: '{texto_original_sub[:35]}...'")
        
        self.actualizar_tabla()
        
        messagebox.showinfo(
            "Corrección Completada",
            f"✅ Subtítulos corregidos: {corregidos} de {len(self.datos_edicion)}\n"
            f"⏸️ Sin cambios: {sin_cambios}"
        )

    def agrupar_frases_similares(self):
        """Agrupa frases similares en grupos para compartir la misma imagen"""
        if not self.datos_edicion:
            messagebox.showwarning("Aviso", "Primero analiza la narrativa.")
            return
        
        try:
            frases_por_grupo = int(self.grupo_frases_spinbox.get())
            if frases_por_grupo < 1:
                frases_por_grupo = 1
        except:
            frases_por_grupo = 4
        
        grupos = []
        grupo_actual = []
        textos_grupo = []
        
        for idx, data in enumerate(self.datos_edicion):
            if len(grupo_actual) >= frases_por_grupo:
                grupos.append({
                    'indices': grupo_actual.copy(),
                    'textos': textos_grupo.copy()
                })
                grupo_actual = []
                textos_grupo = []
            
            grupo_actual.append(idx)
            textos_grupo.append(data['text'])
        
        if grupo_actual:
            grupos.append({
                'indices': grupo_actual,
                'textos': textos_grupo
            })
        
        for grupo_id, grupo in enumerate(grupos):
            for idx in grupo['indices']:
                self.datos_edicion[idx]['grupo'] = grupo_id + 1
                if idx == grupo['indices'][0]:
                    self.datos_edicion[idx]['es_imagen_principal'] = True
                else:
                    self.datos_edicion[idx]['es_imagen_principal'] = False
                    primera_img = self.datos_edicion[grupo['indices'][0]]['img']
                    self.datos_edicion[idx]['img'] = primera_img
        
        self.actualizar_tabla()
        
        messagebox.showinfo(
            "Agrupación Completada",
            f"✅ {len(self.datos_edicion)} frases agrupadas en {len(grupos)} grupos\n\n"
            f"📊 Promedio: {frases_por_grupo} frases por grupo\n"
            f"💡 Ahora puedes generar prompts para cada grupo"
        )

    def proceso_completo_automatico(self):
        """Ejecuta TODO el proceso en un solo clic"""
        if self.procesando:
            messagebox.showwarning("Espera", "Ya hay un proceso en curso.")
            return
        
        if not self.audio_ruta:
            messagebox.showwarning("Aviso", "Primero carga el audio (paso 2).")
            return
        
        if not self.texto_original:
            messagebox.showwarning("Aviso", "Primero pega el texto original (paso 2b).")
            return
        
        imagenes = [f for f in os.listdir(self.carpeta_imagenes_generadas) 
                   if f.endswith(('.png', '.jpg', '.jpeg'))]
        
        if not imagenes:
            messagebox.showwarning("Aviso", "Primero carga imágenes (paso 1).")
            return
        
        respuesta = messagebox.askyesno(
            "🚀 Proceso Automático",
            f"Se ejecutará TODO el proceso:\n\n"
            f"📷 Imágenes disponibles: {len(imagenes)}\n"
            f"🎵 Audio: {os.path.basename(self.audio_ruta)}\n"
            f"📝 Texto original: {len(self.texto_original)} caracteres\n\n"
            f"Pasos:\n"
            f"1. Analizar audio con Whisper\n"
            f"2. Corregir ortografía\n"
            f"3. Agrupar frases\n"
            f"4. Generar prompts para IA\n"
            f"5. Asignar imágenes automáticamente\n\n"
            f"¿Continuar?"
        )
        
        if not respuesta:
            return
        
        def tarea_completa():
            self.procesando = True
            try:
                self.actualizar_progreso(0.1, "🎙️ Analizando audio con Whisper...")
                model = whisper.load_model("base")
                result = model.transcribe(self.audio_ruta)
                
                self.datos_edicion = []
                img_index = 0
                palabras_por_linea = int(self.palabras_por_linea_var.get())
                
                for s in result['segments']:
                    frases = self.dividir_texto_en_frases(s['text'].strip(), palabras_por_linea)
                    tiempo_por_frase = (s['end'] - s['start']) / len(frases) if frases else 0
                    
                    for i, frase in enumerate(frases):
                        if self.imagenes_rutas:
                            img_path = self.imagenes_rutas[img_index % len(self.imagenes_rutas)]
                        else:
                            img_path = "temp.jpg"
                        
                        self.datos_edicion.append({
                            'text': frase,
                            'start': s['start'] + (i * tiempo_por_frase),
                            'end': s['start'] + ((i + 1) * tiempo_por_frase),
                            'img': img_path,
                            'font_size': 35,
                            'y_offset': 1050,
                            'stroke_width': 4,
                            'zoom_entrada': 1.08,
                            'duracion_zoom': 0.3,
                            'tipo_zoom': "Inverso",
                            'nombre_imagen': os.path.basename(img_path),
                            'generada_por_ia': False
                        })
                        img_index += 1
                
                self.actualizar_progreso(0.3, "✅ Audio analizado")
                
                self.actualizar_progreso(0.35, "✏️ Corrigiendo ortografía...")
                self.corregir_ortografia()
                
                if self.usar_agrupacion.get():
                    self.actualizar_progreso(0.4, "📊 Agrupando frases...")
                    self.agrupar_frases_similares()
                
                self.actualizar_progreso(0.5, "🤖 Generando prompts para IA...")
                prompts = self.generar_todos_los_prompts()
                print(f"✅ {len(prompts)} prompts generados")
                
                self.actualizar_progreso(0.7, "🖼️ Asignando imágenes...")
                self.asignar_imagenes_segun_narrativa()
                
                self.actualizar_tabla()
                self.actualizar_progreso(0.9, "✅ Todo listo para el video")
                
                respuesta_prompts = messagebox.askyesno(
                    "📝 Prompts Generados",
                    f"✅ Proceso completado!\n\n"
                    f"📊 {len(self.datos_edicion)} clips creados\n"
                    f"🎨 {len(prompts)} grupos con prompts\n\n"
                    f"¿Quieres ver los prompts generados?"
                )
                
                if respuesta_prompts:
                    self.generar_y_mostrar_prompts()
                
                respuesta_video = messagebox.askyesno(
                    "Generar Video",
                    f"✅ Proceso completado!\n\n"
                    f"📊 {len(self.datos_edicion)} clips creados\n"
                    f"🎨 {len(prompts)} prompts generados\n\n"
                    f"¿Quieres generar el video ahora?"
                )
                
                if respuesta_video:
                    self.generar_video()
                
                self.actualizar_progreso(1.0, "✅ ¡Proceso completado!")
                
            except Exception as e:
                self.actualizar_progreso(0, f"❌ Error: {str(e)}")
                messagebox.showerror("Error", str(e))
            finally:
                self.procesando = False
        
        threading.Thread(target=tarea_completa, daemon=True).start()

    def generar_y_mostrar_prompts(self):
        """Genera prompts y los muestra en una ventana"""
        if not self.datos_edicion:
            messagebox.showwarning("Aviso", "Primero analiza la narrativa.")
            return
        
        prompts = self.generar_todos_los_prompts()
        
        if not prompts:
            return
        
        win = ctk.CTkToplevel(self)
        win.title("📝 Prompts Generados para IA")
        win.geometry("1000x800")
        win.configure(fg_color="#1a1a1a")
        win.transient(self)
        win.grab_set()
        
        ctk.CTkLabel(
            win, 
            text=f"📝 {len(prompts)} Prompts generados para imágenes", 
            font=("Arial", 16, "bold"),
            text_color="#ecf0f1"
        ).pack(pady=10)
        
        ctk.CTkLabel(
            win,
            text="Cada prompt representa un grupo de frases. Úsalos con cualquier IA generadora de imágenes.",
            font=("Arial", 11),
            text_color="#bdc3c7"
        ).pack(pady=5)
        
        scroll_frame = ctk.CTkScrollableFrame(win, fg_color="#1a1a1a")
        scroll_frame.pack(fill="both", expand=True, padx=10, pady=10)
        
        for i, prompt_data in enumerate(prompts):
            frame_prompt = ctk.CTkFrame(scroll_frame, fg_color="#2d2d2d")
            frame_prompt.pack(fill="x", pady=5, padx=5)
            
            header_frame = ctk.CTkFrame(frame_prompt, fg_color="#2d2d2d")
            header_frame.pack(fill="x", padx=10, pady=5)
            
            ctk.CTkLabel(
                header_frame,
                text=f"📊 Grupo {prompt_data['grupo_id']}",
                font=("Arial", 12, "bold"),
                text_color="#f1c40f"
            ).pack(side="left", padx=5)
            
            ctk.CTkLabel(
                header_frame,
                text=f"🎯 Tema: {prompt_data['tema']}",
                font=("Arial", 11),
                text_color="#3498db"
            ).pack(side="left", padx=10)
            
            ctk.CTkLabel(
                header_frame,
                text=f"⏱️ {prompt_data['tiempo_inicio']:.1f}s - {prompt_data['tiempo_fin']:.1f}s",
                font=("Arial", 10),
                text_color="#bdc3c7"
            ).pack(side="right", padx=5)
            
            frases_text = " → ".join(prompt_data['frases'])
            ctk.CTkLabel(
                frame_prompt,
                text=f"📝 {frases_text}",
                font=("Arial", 10),
                text_color="#bdc3c7",
                wraplength=900
            ).pack(anchor="w", padx=10, pady=2)
            
            prompt_text = ctk.CTkTextbox(frame_prompt, height=120, fg_color="#1a1a1a", text_color="white", font=("Arial", 10))
            prompt_text.insert("1.0", prompt_data['prompt'])
            prompt_text.configure(state="disabled")
            prompt_text.pack(fill="x", padx=10, pady=5)
            
            botones_frame = ctk.CTkFrame(frame_prompt, fg_color="#2d2d2d")
            botones_frame.pack(fill="x", padx=10, pady=5)
            
            def crear_copiar(prompt_texto):
                def copiar():
                    self.clipboard_clear()
                    self.clipboard_append(prompt_texto)
                    messagebox.showinfo("Copiado", "Prompt copiado al portapapeles")
                return copiar
            
            ctk.CTkButton(
                botones_frame,
                text="📋 Copiar Prompt",
                command=crear_copiar(prompt_data['prompt']),
                fg_color="#3498db",
                width=120
            ).pack(side="left", padx=5)
            
            def crear_guardar_prompt(prompt_data):
                def guardar():
                    ruta = filedialog.asksaveasfilename(
                        defaultextension=".txt",
                        filetypes=[("Archivo de texto", "*.txt")],
                        initialfile=f"prompt_grupo_{prompt_data['grupo_id']}.txt"
                    )
                    if ruta:
                        with open(ruta, 'w', encoding='utf-8') as f:
                            f.write(prompt_data['prompt'])
                        messagebox.showinfo("Éxito", f"Prompt guardado en:\n{ruta}")
                return guardar
            
            ctk.CTkButton(
                botones_frame,
                text="💾 Guardar Prompt",
                command=crear_guardar_prompt(prompt_data),
                fg_color="#27ae60",
                width=120
            ).pack(side="left", padx=5)
        
        botones_inferiores = ctk.CTkFrame(win, fg_color="#1a1a1a")
        botones_inferiores.pack(pady=10)
        
        def guardar_todos_prompts():
            if not self.prompts_generados:
                messagebox.showwarning("Aviso", "No hay prompts para guardar.")
                return
            
            ruta = filedialog.asksaveasfilename(
                defaultextension=".txt",
                filetypes=[("Archivo de texto", "*.txt")],
                initialfile="todos_los_prompts.txt"
            )
            if ruta:
                with open(ruta, 'w', encoding='utf-8') as f:
                    f.write("="*70 + "\n")
                    f.write("📝 PROMPTS GENERADOS PARA IA\n")
                    f.write("="*70 + "\n\n")
                    for p in self.prompts_generados:
                        f.write(f"GRUPO {p['grupo_id']} - TEMA: {p['tema']}\n")
                        f.write(f"FRASES: {' → '.join(p['frases'])}\n")
                        f.write(f"TIEMPO: {p['tiempo_inicio']:.1f}s - {p['tiempo_fin']:.1f}s\n")
                        f.write("-"*50 + "\n")
                        f.write(p['prompt'])
                        f.write("\n\n" + "="*70 + "\n\n")
                messagebox.showinfo("Éxito", f"Todos los prompts guardados en:\n{ruta}")
        
        ctk.CTkButton(
            botones_inferiores,
            text="💾 GUARDAR TODOS LOS PROMPTS",
            command=guardar_todos_prompts,
            fg_color="#27ae60",
            height=35,
            font=("Arial", 12, "bold"),
            width=250
        ).pack(side="left", padx=10)
        
        ctk.CTkButton(
            botones_inferiores,
            text="📤 EXPORTAR GUÍA COMPLETA",
            command=self.exportar_guia_para_ia,
            fg_color="#3498db",
            height=35,
            font=("Arial", 12, "bold"),
            width=250
        ).pack(side="left", padx=10)
        
        ctk.CTkButton(
            botones_inferiores,
            text="Cerrar",
            command=win.destroy,
            fg_color="#7f8c8d",
            height=35,
            width=150
        ).pack(side="left", padx=10)

    def exportar_guia_para_ia(self):
        """Exporta una guía completa para usar con IA externa"""
        if not self.datos_edicion:
            messagebox.showwarning("Aviso", "Primero analiza la narrativa.")
            return
        
        if not self.prompts_generados:
            self.generar_todos_los_prompts()
        
        if not self.prompts_generados:
            return
        
        ruta = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Archivo de texto", "*.txt"), ("Archivo Markdown", "*.md")],
            initialfile="guia_prompts_ia.txt"
        )
        
        if not ruta:
            return
        
        try:
            with open(ruta, 'w', encoding='utf-8') as f:
                f.write("="*80 + "\n")
                f.write("📋 GUÍA PARA GENERAR IMÁGENES CON IA\n")
                f.write("="*80 + "\n\n")
                
                f.write(f"📊 TOTAL DE GRUPOS: {len(self.prompts_generados)}\n")
                f.write(f"📝 TOTAL DE FRASES: {len(self.datos_edicion)}\n")
                f.write(f"🎵 AUDIO: {os.path.basename(self.audio_ruta) if self.audio_ruta else 'No cargado'}\n")
                f.write("\n" + "="*80 + "\n\n")
                
                f.write("📌 INSTRUCCIONES PARA LA IA:\n")
                f.write("1. Genera UNA imagen para CADA grupo\n")
                f.write("2. La imagen debe representar TODAS las frases del grupo\n")
                f.write("3. Mantén coherencia visual entre grupos\n")
                f.write("4. Formato: 768x1230 píxeles (vertical)\n")
                f.write("5. Estilo: Cinematográfico, épico, alta calidad\n")
                f.write("6. Usa el tema y contexto proporcionado\n")
                f.write("\n" + "="*80 + "\n\n")
                
                for i, p in enumerate(self.prompts_generados, 1):
                    f.write(f"🎬 GRUPO {p['grupo_id']} - #{i}\n")
                    f.write("-"*80 + "\n")
                    f.write(f"⏱️ TIEMPO: {p['tiempo_inicio']:.1f}s - {p['tiempo_fin']:.1f}s\n")
                    f.write(f"🎯 TEMA: {p['tema']}\n")
                    f.write("\n📝 FRASES EN ESTE GRUPO:\n")
                    for j, frase in enumerate(p['frases'], 1):
                        f.write(f"   {j}. {frase}\n")
                    f.write("\n🎨 PROMPT SUGERIDO:\n")
                    f.write(p['prompt'])
                    f.write("\n\n" + "-"*80 + "\n\n")
                
                f.write("="*80 + "\n")
                f.write("✅ FIN DE LA GUÍA\n")
                f.write("="*80 + "\n")
            
            messagebox.showinfo(
                "Éxito", 
                f"✅ Guía exportada a:\n{ruta}\n\n"
                f"📊 {len(self.prompts_generados)} prompts incluidos"
            )
        except Exception as e:
            messagebox.showerror("Error", f"Error al exportar: {str(e)}")

    def asignar_imagenes_segun_narrativa(self):
        """Asigna automáticamente las imágenes según el orden narrativo"""
        if not self.datos_edicion:
            messagebox.showwarning("Aviso", "Primero analiza la narrativa.")
            return
        
        imagenes = sorted([f for f in os.listdir(self.carpeta_imagenes_generadas) 
                          if f.endswith(('.png', '.jpg', '.jpeg'))])
        
        if not imagenes:
            messagebox.showwarning(
                "Aviso", 
                "No hay imágenes en la carpeta.\n\n"
                "Primero genera las imágenes con IA o cárgalas manualmente."
            )
            return
        
        grupos = {}
        for idx, data in enumerate(self.datos_edicion):
            grupo_id = data.get('grupo', idx + 1)
            if grupo_id not in grupos:
                grupos[grupo_id] = {'indices': [], 'frases': []}
            grupos[grupo_id]['indices'].append(idx)
            grupos[grupo_id]['frases'].append(data['text'])
        
        grupos_lista = list(grupos.keys())
        num_grupos = len(grupos_lista)
        num_imagenes = len(imagenes)
        
        if num_imagenes < num_grupos:
            respuesta = messagebox.askyesno(
                "Imágenes insuficientes",
                f"Hay {num_imagenes} imágenes para {num_grupos} grupos.\n\n"
                "¿Quieres repetir las imágenes en orden?"
            )
            if not respuesta:
                return
            
            while len(imagenes) < num_grupos:
                imagenes.extend(imagenes[:num_grupos - len(imagenes)])
        
        asignadas = 0
        for i, grupo_id in enumerate(grupos_lista):
            if i < len(imagenes):
                ruta_img = os.path.join(self.carpeta_imagenes_generadas, imagenes[i])
                grupo = grupos[grupo_id]
                for idx in grupo['indices']:
                    self.datos_edicion[idx]['img'] = ruta_img
                    self.datos_edicion[idx]['nombre_imagen'] = imagenes[i]
                    self.datos_edicion[idx]['generada_por_ia'] = True
                asignadas += 1
        
        self.actualizar_tabla()
        
        messagebox.showinfo(
            "✅ Asignación Completada",
            f"✅ {asignadas} grupos asignados\n"
            f"📷 {num_imagenes} imágenes disponibles\n"
            f"📊 {num_grupos} grupos narrativos\n\n"
            f"💡 Cada grupo ahora tiene una imagen correspondiente."
        )

    def editar_subtitulos_masivo(self):
        """Abre una ventana para editar todos los subtítulos"""
        if not self.datos_edicion:
            messagebox.showwarning("Aviso", "Primero analiza la narrativa.")
            return
        
        win = ctk.CTkToplevel(self)
        win.title("✏️ Editar Subtítulos - Masivo")
        win.geometry("800x600")
        win.transient(self)
        win.grab_set()
        win.configure(fg_color="#1a1a1a")
        
        frame_scroll = ctk.CTkScrollableFrame(win, fg_color="#1a1a1a")
        frame_scroll.pack(fill="both", expand=True, padx=10, pady=10)
        
        entries = []
        
        for idx, data in enumerate(self.datos_edicion):
            item_frame = ctk.CTkFrame(frame_scroll, fg_color="#2d2d2d")
            item_frame.pack(fill="x", pady=3)
            
            ctk.CTkLabel(
                item_frame, 
                text=f"{idx+1}. [{data['start']:.1f}s - {data['end']:.1f}s]",
                font=("Arial", 10),
                width=120,
                text_color="#ecf0f1"
            ).pack(side="left", padx=5)
            
            entry = ctk.CTkEntry(item_frame, width=500, fg_color="#3d3d3d", text_color="white")
            entry.insert(0, data['text'])
            entry.pack(side="left", padx=5, fill="x", expand=True)
            
            def crear_guardar(idx, entry):
                def guardar():
                    self.datos_edicion[idx]['text'] = entry.get()
                    self.actualizar_tabla()
                    entry.configure(border_color="#27ae60", border_width=2)
                return guardar
            
            ctk.CTkButton(
                item_frame,
                text="✅ Guardar",
                command=crear_guardar(idx, entry),
                width=80,
                fg_color="#27ae60"
            ).pack(side="right", padx=5)
            
            entries.append((idx, entry))
        
        def guardar_todo():
            for idx, entry in entries:
                self.datos_edicion[idx]['text'] = entry.get()
            self.actualizar_tabla()
            messagebox.showinfo("Éxito", "✅ Todos los subtítulos guardados")
            win.destroy()
        
        ctk.CTkButton(
            win,
            text="💾 GUARDAR TODOS",
            command=guardar_todo,
            fg_color="#27ae60",
            height=40,
            font=("Arial", 14, "bold")
        ).pack(pady=10)

    def aplicar_estilo_subtitulos(self):
        estilo = self.estilo_sub_var.get()
        palabras_por_linea = int(self.palabras_por_linea_var.get())
        
        if not self.datos_edicion:
            messagebox.showwarning("Aviso", "Primero analiza la narrativa.")
            return
        
        if estilo == "CapCut":
            palabras_por_linea = 4
            self.palabras_por_linea_var.set("4")
        elif estilo == "YouTube":
            palabras_por_linea = 8
            self.palabras_por_linea_var.set("8")
        elif estilo == "TikTok":
            palabras_por_linea = 3
            self.palabras_por_linea_var.set("3")
        
        nuevos_datos = []
        for item in self.datos_edicion:
            texto = item['text']
            palabras = texto.split()
            chunks = [palabras[i:i + palabras_por_linea] for i in range(0, len(palabras), palabras_por_linea)]
            
            if len(chunks) == 1:
                nuevos_datos.append(item)
            else:
                duracion_total = item['end'] - item['start']
                tiempo_por_chunk = duracion_total / len(chunks)
                
                for i, chunk in enumerate(chunks):
                    nuevo_item = item.copy()
                    nuevo_item['text'] = " ".join(chunk)
                    nuevo_item['start'] = item['start'] + (i * tiempo_por_chunk)
                    nuevo_item['end'] = item['start'] + ((i + 1) * tiempo_por_chunk)
                    nuevos_datos.append(nuevo_item)
        
        self.datos_edicion = nuevos_datos
        self.actualizar_tabla()
        messagebox.showinfo("Éxito", f"Estilo '{estilo}' aplicado.")

    def nuevo_proyecto(self):
        if self.procesando:
            messagebox.showwarning("Espera", "Hay un proceso en curso.")
            return
        
        respuesta = messagebox.askyesno("Nuevo Proyecto", "¿Estás seguro?")
        if not respuesta:
            return
        
        self.imagenes_rutas = []
        self.audio_ruta = ""
        self.datos_edicion = []
        self.ruta_proyecto = ""
        self.portada_ruta = ""
        self.texto_original = ""
        self.prompts_generados = []
        self.label_texto_original.configure(text="📄 Texto original: No cargado")
        
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        self.progressbar.set(0)
        self.label_progreso.configure(text="🔄 Editor reiniciado.")
        self.portada_label.configure(text="📷 Ninguna")
        self.canvas_preview.delete("all")
        self.label_estado_ia.configure(text="🤖 IA: Inactiva")
        
        messagebox.showinfo("✅ Reiniciado", "Editor listo para nuevo proyecto.")

    def seleccionar_portada(self):
        archivo = filedialog.askopenfilename(title="Selecciona imagen de portada", filetypes=[("Imágenes", "*.jpg *.png *.jpeg")])
        if archivo:
            self.portada_ruta = archivo
            self.portada_label.configure(text=f"📷 {os.path.basename(archivo)}")

    def actualizar_progreso(self, valor, mensaje=""):
        self.progressbar.set(valor)
        if mensaje:
            self.label_progreso.configure(text=mensaje)
        self.update_idletasks()

    def mostrar_preview(self, imagen_pil):
        canvas_width = self.canvas_preview.winfo_width() or 280
        canvas_height = self.canvas_preview.winfo_height() or 400
        
        img_copy = imagen_pil.copy()
        img_copy.thumbnail((canvas_width, canvas_height), Image.Resampling.LANCZOS)
        tk_img = ImageTk.PhotoImage(img_copy)
        
        self.canvas_preview.delete("all")
        self.canvas_preview.create_image(canvas_width//2, canvas_height//2, anchor="center", image=tk_img)
        self.canvas_preview.image = tk_img

    def cargar_audio(self):
        archivo = filedialog.askopenfilename(title="Selecciona tu audio", filetypes=[("Audio", "*.mp3 *.wav")])
        if archivo:
            self.audio_ruta = archivo
            self.actualizar_progreso(0, "✅ Audio cargado correctamente")
            messagebox.showinfo("Éxito", "Audio cargado correctamente.")

    def recortar_para_video(self, imagen):
        ancho, alto = imagen.size
        
        if ancho == 768 and alto == 1376:
            return imagen.crop((0, 0, 768, 1230))
        
        if ancho != 768:
            ratio = 768 / ancho
            nuevo_alto = int(alto * ratio)
            imagen = imagen.resize((768, nuevo_alto), Image.Resampling.LANCZOS)
            ancho, alto = imagen.size
        
        if alto > 1230:
            return imagen.crop((0, 0, 768, 1230))
        elif alto < 1230:
            nueva = Image.new('RGB', (768, 1230), (0, 0, 0))
            nueva.paste(imagen, (0, 0))
            return nueva
        else:
            return imagen

    def guardar_proyecto(self):
        if not self.datos_edicion:
            messagebox.showerror("Error", "No hay datos para guardar.")
            return
        
        ruta = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Proyecto Editor Pro", "*.json")])
        if not ruta:
            return
        
        try:
            datos_guardar = {
                'version': '1.0',
                'fecha': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'audio_ruta': self.audio_ruta,
                'imagenes_rutas': self.imagenes_rutas,
                'datos_edicion': self.datos_edicion,
                'portada_ruta': self.portada_ruta,
                'portada_duracion': float(self.portada_duracion_entry.get()),
                'portada_texto': self.portada_texto_entry.get(),
                'texto_original': self.texto_original,
                'prompts_generados': self.prompts_generados,
                'mostrar_subtitulos': self.mostrar_subtitulos.get()
            }
            
            with open(ruta, 'w', encoding='utf-8') as f:
                json.dump(datos_guardar, f, indent=2, ensure_ascii=False)
            
            self.ruta_proyecto = ruta
            messagebox.showinfo("Éxito", f"Proyecto guardado en:\n{ruta}")
        except Exception as e:
            messagebox.showerror("Error", f"Error al guardar proyecto:\n{str(e)}")

    def cargar_proyecto(self):
        ruta = filedialog.askopenfilename(filetypes=[("Proyecto Editor Pro", "*.json")])
        if not ruta:
            return
        
        try:
            with open(ruta, 'r', encoding='utf-8') as f:
                datos = json.load(f)
            
            self.audio_ruta = datos.get('audio_ruta', '')
            self.imagenes_rutas = datos.get('imagenes_rutas', [])
            self.datos_edicion = datos.get('datos_edicion', [])
            self.portada_ruta = datos.get('portada_ruta', '')
            self.texto_original = datos.get('texto_original', '')
            self.prompts_generados = datos.get('prompts_generados', [])
            self.mostrar_subtitulos.set(datos.get('mostrar_subtitulos', True))
            
            if self.texto_original:
                self.label_texto_original.configure(text=f"📄 Texto original: {len(self.texto_original)} caracteres")
            
            if self.prompts_generados:
                self.label_estado_ia.configure(text=f"🤖 {len(self.prompts_generados)} prompts cargados")
            
            self.actualizar_tabla()
            self.ruta_proyecto = ruta
            
            messagebox.showinfo("Éxito", f"Proyecto cargado: {len(self.datos_edicion)} clips")
        except Exception as e:
            messagebox.showerror("Error", f"Error al cargar proyecto:\n{str(e)}")

    def actualizar_tabla(self):
        for i in self.tree.get_children(): self.tree.delete(i)
        for item in self.datos_edicion:
            nombre_imagen = item['img'].split('/')[-1].split('\\')[-1]
            
            if item.get('generada_por_ia', False):
                nombre_imagen = "🎨 " + nombre_imagen
            
            grupo = item.get('grupo', '-')
            tema = item.get('tema_ia', '-')[:20] + "..." if len(item.get('tema_ia', '')) > 20 else item.get('tema_ia', '-')
            
            self.tree.insert("", "end", values=(
                item['text'][:30] + "..." if len(item['text']) > 30 else item['text'],
                round(item['start'], 2),
                round(item['end'], 2),
                nombre_imagen,
                grupo,
                tema
            ))

    def vista_previa(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Aviso", "Selecciona un clip.")
            return
        
        idx = self.tree.index(selected[0])
        data = self.datos_edicion[idx]
        
        def tarea_preview():
            try:
                self.actualizar_progreso(0.5, "🔄 Generando vista previa...")
                
                if not os.path.exists(data['img']):
                    self.actualizar_progreso(0, f"❌ Imagen no encontrada")
                    return
                
                img = Image.open(data['img']).convert("RGB")
                img = self.recortar_para_video(img)
                
                img_pil = img.copy()
                draw = ImageDraw.Draw(img_pil)
                
                try: 
                    font = ImageFont.truetype(self.default_font, data['font_size'])
                except: 
                    font = ImageFont.load_default()
                
                center_x = img_pil.width // 2
                text_y = data.get('y_offset', 1050)
                stroke_width = data.get('stroke_width', 4)
                wrapped_text = textwrap.fill(data['text'], 25)
                
                draw.text((center_x, text_y), wrapped_text, font=font, fill="black",
                         anchor="mm", align="center", stroke_width=stroke_width, stroke_fill="black")
                draw.text((center_x, text_y), wrapped_text, font=font, fill="white",
                         anchor="mm", align="center", stroke_width=stroke_width//2, stroke_fill="black")
                
                self.mostrar_preview(img_pil)
                self.actualizar_progreso(1.0, "✅ Vista previa generada")
                
            except Exception as e:
                self.actualizar_progreso(0, f"❌ Error: {str(e)}")
                messagebox.showerror("Error", f"Error en vista previa:\n{str(e)}")
        
        threading.Thread(target=tarea_preview, daemon=True).start()

    def detener_vista_previa(self):
        self.canvas_preview.delete("all")
        self.actualizar_progreso(0, "Vista previa detenida")

    def editar_fila(self, event):
        selected = self.tree.selection()[0]
        index = self.tree.index(selected)
        data = self.datos_edicion[index]
        
        win = ctk.CTkToplevel(self)
        win.title("Editar Segmento")
        win.geometry("450x900")
        win.configure(fg_color="#1a1a1a")
        
        ctk.CTkLabel(win, text="Texto:", text_color="#ecf0f1").pack()
        txt = ctk.CTkEntry(win, width=300, fg_color="#3d3d3d", text_color="white")
        txt.insert(0, data['text'])
        txt.pack()
        
        ctk.CTkLabel(win, text="Inicio:", text_color="#ecf0f1").pack()
        start_e = ctk.CTkEntry(win, fg_color="#3d3d3d", text_color="white")
        start_e.insert(0, str(data['start']))
        start_e.pack()
        
        ctk.CTkLabel(win, text="Fin:", text_color="#ecf0f1").pack()
        end_e = ctk.CTkEntry(win, fg_color="#3d3d3d", text_color="white")
        end_e.insert(0, str(data['end']))
        end_e.pack()
        
        ctk.CTkLabel(win, text="Tamaño letra:", text_color="#ecf0f1").pack()
        size_e = ctk.CTkEntry(win, fg_color="#3d3d3d", text_color="white")
        size_e.insert(0, str(data['font_size']))
        size_e.pack()
        
        def cambiar_imagen():
            nueva_img = filedialog.askopenfilename(title="Selecciona nueva imagen", filetypes=[("Imágenes", "*.jpg *.png *.jpeg")])
            if nueva_img:
                data['img'] = nueva_img
                data['nombre_imagen'] = os.path.basename(nueva_img)
                data['generada_por_ia'] = False
                self.actualizar_tabla()
        
        ctk.CTkButton(win, text="Cambiar imagen", command=cambiar_imagen, fg_color="#8e44ad").pack(pady=5)
        
        ctk.CTkLabel(win, text="Posición Y:", text_color="#ecf0f1").pack()
        y_pos_e = ctk.CTkEntry(win, fg_color="#3d3d3d", text_color="white")
        y_pos_e.insert(0, str(data.get('y_offset', 1050)))
        y_pos_e.pack()
        
        ctk.CTkLabel(win, text="Grosor del borde:", text_color="#ecf0f1").pack()
        stroke_e = ctk.CTkEntry(win, fg_color="#3d3d3d", text_color="white")
        stroke_e.insert(0, str(data.get('stroke_width', 4)))
        stroke_e.pack()
        
        ctk.CTkLabel(win, text="Tema (para IA):", text_color="#ecf0f1").pack()
        tema_e = ctk.CTkEntry(win, width=300, fg_color="#3d3d3d", text_color="white")
        tema_e.insert(0, data.get('tema_ia', ''))
        tema_e.pack()
        
        def save():
            data.update({
                'text': txt.get(), 
                'start': float(start_e.get()), 
                'end': float(end_e.get()), 
                'font_size': int(size_e.get()),
                'y_offset': int(y_pos_e.get()),
                'stroke_width': int(stroke_e.get()),
                'tema_ia': tema_e.get()
            })
            self.actualizar_tabla()
            win.destroy()
            
        ctk.CTkButton(win, text="Guardar Cambios", command=save, fg_color="#27ae60").pack(pady=20)

    def preview_video_completo(self):
        """Genera una preview rápida del video completo"""
        if self.procesando:
            messagebox.showwarning("Espera", "Ya hay un proceso en curso.")
            return
            
        if not self.datos_edicion:
            messagebox.showerror("Error", "Primero analiza la narrativa.")
            return
        
        if self.preview_proceso_activo:
            messagebox.showinfo("Info", "Ya hay una preview en proceso.")
            return
        
        respuesta = messagebox.askyesno(
            "🎬 Preview Video",
            "¿Generar preview del video completo?\n"
            "⚠️ Esto puede tomar un momento.\n"
            "📊 Se usarán los primeros 10 clips para preview."
        )
        if not respuesta:
            return
        
        def tarea_preview():
            self.procesando = True
            self.preview_proceso_activo = True
            try:
                self.actualizar_progreso(0.1, "🔄 Generando preview...")
                
                clips = []
                total = min(len(self.datos_edicion), 10)
                imagen_anterior = None
                
                if self.portada_ruta and os.path.exists(self.portada_ruta):
                    try:
                        img_portada = Image.open(self.portada_ruta).convert("RGB")
                        img_portada = self.recortar_para_video(img_portada)
                        texto_portada = self.portada_texto_entry.get()
                        duracion_portada = min(float(self.portada_duracion_entry.get()), 1.0)
                        
                        img_portada_array = np.array(img_portada)
                        alto_portada, ancho_portada = img_portada_array.shape[:2]
                        
                        def make_frame_portada(t, img_array=img_portada_array.copy(), alto=alto_portada, ancho=ancho_portada,
                                              texto_portada=texto_portada):
                            img_pil = Image.fromarray(img_array)
                            draw = ImageDraw.Draw(img_pil)
                            
                            try:
                                font = ImageFont.truetype(self.default_font, 50)
                            except:
                                font = ImageFont.load_default()
                            
                            center_x = ancho // 2
                            text_y = alto // 2
                            stroke_width = 4
                            wrapped_text = textwrap.fill(texto_portada, 15)
                            
                            draw.text((center_x, text_y), wrapped_text, font=font, fill="black",
                                     anchor="mm", align="center", stroke_width=stroke_width+2, stroke_fill="black")
                            draw.text((center_x, text_y), wrapped_text, font=font, fill="white",
                                     anchor="mm", align="center", stroke_width=stroke_width, stroke_fill="black")
                            
                            return np.array(img_pil)
                        
                        clip_portada = VideoClip(make_frame_portada, duration=duracion_portada)
                        clips.append(clip_portada)
                    except Exception as e:
                        print(f"Error portada preview: {e}")
                
                for idx, d in enumerate(self.datos_edicion[:total]):
                    progreso = 0.1 + (idx / total) * 0.7
                    self.actualizar_progreso(progreso, f"🔄 Clip {idx+1}/{total}")
                    
                    if not os.path.exists(d['img']):
                        continue
                    
                    nombre_imagen_actual = d.get('nombre_imagen', os.path.basename(d['img']))
                    aplicar_zoom = False
                    
                    if self.zoom_inteligente_var.get():
                        if imagen_anterior is None or imagen_anterior != nombre_imagen_actual:
                            aplicar_zoom = True
                    else:
                        aplicar_zoom = True
                    
                    imagen_anterior = nombre_imagen_actual
                    
                    img = Image.open(d['img']).convert("RGB")
                    img = self.recortar_para_video(img)
                    
                    img_array = np.array(img)
                    alto, ancho = img_array.shape[:2]
                    
                    duracion_total = min(d['end'] - d['start'], 2.0)
                    text_y = d.get('y_offset', 1050)
                    stroke_width = d.get('stroke_width', 4)
                    font_size = min(d.get('font_size', 35), 30)
                    texto = d['text']
                    
                    zoom_entrada = d.get('zoom_entrada', 1.08)
                    duracion_zoom = min(d.get('duracion_zoom', 0.3), duracion_total * 0.5)
                    tipo_zoom = d.get('tipo_zoom', 'Inverso')
                    
                    def make_frame(t, img_array=img_array.copy(), alto=alto, ancho=ancho, 
                                  duracion_total=duracion_total, duracion_zoom=duracion_zoom,
                                  zoom_entrada=zoom_entrada, tipo_zoom=tipo_zoom, aplicar_zoom=aplicar_zoom,
                                  text_y=text_y, stroke_width=stroke_width, font_size=font_size, texto=texto):
                        
                        if not aplicar_zoom:
                            zoom_actual = 1.0
                        else:
                            if t < duracion_zoom:
                                progreso_zoom = t / duracion_zoom
                                progreso_suave = progreso_zoom * progreso_zoom * (3 - 2 * progreso_zoom)
                                
                                if tipo_zoom == "Inverso":
                                    zoom_actual = zoom_entrada - (zoom_entrada - 1.0) * progreso_suave
                                else:
                                    zoom_actual = 1.0 + (zoom_entrada - 1.0) * progreso_suave
                            else:
                                if tipo_zoom == "Inverso":
                                    zoom_actual = 1.0
                                else:
                                    zoom_actual = zoom_entrada
                        
                        img_zoom = scipy.ndimage.zoom(img_array, (zoom_actual, zoom_actual, 1), order=1)
                        
                        alto_zoom, ancho_zoom = img_zoom.shape[:2]
                        inicio_y = (alto_zoom - alto) // 2
                        inicio_x = (ancho_zoom - ancho) // 2
                        
                        img_recortada = img_zoom[inicio_y:inicio_y+alto, inicio_x:inicio_x+ancho]
                        
                        img_pil = Image.fromarray(img_recortada.astype('uint8'))
                        draw = ImageDraw.Draw(img_pil)
                        
                        try: 
                            font = ImageFont.truetype(self.default_font, font_size)
                        except: 
                            font = ImageFont.load_default()
                        
                        center_x = ancho // 2
                        wrapped_text = textwrap.fill(texto, 20)
                        
                        draw.text((center_x, text_y), wrapped_text, font=font, fill="black",
                                 anchor="mm", align="center", stroke_width=stroke_width, stroke_fill="black")
                        draw.text((center_x, text_y), wrapped_text, font=font, fill="white",
                                 anchor="mm", align="center", stroke_width=stroke_width//2, stroke_fill="black")
                        
                        return np.array(img_pil)
                    
                    clip = VideoClip(make_frame, duration=duracion_total)
                    clips.append(clip)
                
                if not clips:
                    messagebox.showerror("Error", "No se pudieron crear los clips para preview.")
                    return
                
                self.actualizar_progreso(0.85, "🔄 Renderizando preview...")
                final = concatenate_videoclips(clips, method="compose")
                
                if self.audio_ruta and os.path.exists(self.audio_ruta):
                    try:
                        audio_clip = AudioFileClip(self.audio_ruta).subclipped(0, min(15, final.duration))
                        final = final.with_audio(audio_clip)
                    except:
                        pass
                
                temp_dir = tempfile.gettempdir()
                self.preview_ruta_temp = os.path.join(temp_dir, "preview_video.mp4")
                
                if os.path.exists(self.preview_ruta_temp):
                    try:
                        os.remove(self.preview_ruta_temp)
                    except:
                        pass
                
                print("\n" + "="*60)
                print("🎬 GENERANDO PREVIEW...")
                print("="*60)
                
                try:
                    final.write_videofile(
                        self.preview_ruta_temp, 
                        fps=24, 
                        codec="libx264", 
                        audio_codec="aac",
                        logger=None
                    )
                except TypeError:
                    final.write_videofile(
                        self.preview_ruta_temp, 
                        fps=24, 
                        codec="libx264", 
                        audio_codec="aac"
                    )
                
                print("\n" + "="*60)
                print("✅ PREVIEW COMPLETADA!")
                print("="*60 + "\n")
                
                self.actualizar_progreso(0.95, "✅ Preview generada! Reproduciendo...")
                
                if os.name == 'nt':
                    os.startfile(self.preview_ruta_temp)
                elif os.name == 'posix':
                    subprocess.Popen(['xdg-open', self.preview_ruta_temp])
                
                messagebox.showinfo("Preview", f"✅ Preview generada! Se abrirá en tu reproductor.\n\n📊 Clips: {len(clips)}")
                
                self.actualizar_progreso(1.0, "✅ Preview completada!")
                
            except Exception as e:
                self.actualizar_progreso(0, f"❌ Error: {str(e)}")
                messagebox.showerror("Error", f"Error en preview:\n{str(e)}")
            finally:
                self.procesando = False
                self.preview_proceso_activo = False
        
        threading.Thread(target=tarea_preview, daemon=True).start()
    
    def detener_preview_video(self):
        try:
            if self.preview_ruta_temp and os.path.exists(self.preview_ruta_temp):
                os.remove(self.preview_ruta_temp)
            self.preview_ruta_temp = None
            self.preview_proceso_activo = False
            self.actualizar_progreso(0, "Preview detenida")
            messagebox.showinfo("Preview", "Preview detenida.")
        except:
            pass

    def generar_video(self):
        if self.procesando:
            messagebox.showwarning("Espera", "Ya hay un proceso en curso.")
            return
            
        if not self.datos_edicion:
            messagebox.showerror("Error", "Primero analiza la narrativa.")
            return
        
        ruta = filedialog.asksaveasfilename(defaultextension=".mp4")
        if not ruta: return
        
        if not self.portada_ruta:
            respuesta = messagebox.askyesno("Portada", "¿Quieres usar la primera imagen como portada?")
            if respuesta and self.datos_edicion:
                self.portada_ruta = self.datos_edicion[0]['img']
        
        def tarea_generar():
            self.procesando = True
            try:
                clips = []
                total = len(self.datos_edicion)
                imagen_anterior = None
                
                # Verificar si mostrar subtítulos
                mostrar_sub = self.mostrar_subtitulos.get()
                
                if self.portada_ruta and os.path.exists(self.portada_ruta):
                    self.actualizar_progreso(0.01, "🔄 Creando portada...")
                    try:
                        img_portada = Image.open(self.portada_ruta).convert("RGB")
                        img_portada = self.recortar_para_video(img_portada)
                        
                        texto_portada = self.portada_texto_entry.get()
                        duracion_portada = float(self.portada_duracion_entry.get())
                        
                        img_portada_array = np.array(img_portada)
                        alto_portada, ancho_portada = img_portada_array.shape[:2]
                        
                        def make_frame_portada(t, img_array=img_portada_array.copy(), alto=alto_portada, ancho=ancho_portada,
                                              texto_portada=texto_portada):
                            img_pil = Image.fromarray(img_array)
                            draw = ImageDraw.Draw(img_pil)
                            
                            try:
                                font = ImageFont.truetype(self.default_font, 60)
                            except:
                                font = ImageFont.load_default()
                            
                            center_x = ancho // 2
                            text_y = alto // 2
                            stroke_width = 6
                            wrapped_text = textwrap.fill(texto_portada, 15)
                            
                            draw.text((center_x, text_y), wrapped_text, font=font, fill="black",
                                     anchor="mm", align="center", stroke_width=stroke_width+2, stroke_fill="black")
                            draw.text((center_x, text_y), wrapped_text, font=font, fill="white",
                                     anchor="mm", align="center", stroke_width=stroke_width, stroke_fill="black")
                            
                            return np.array(img_pil)
                        
                        clip_portada = VideoClip(make_frame_portada, duration=duracion_portada)
                        clips.append(clip_portada)
                    except Exception as e:
                        print(f"Error portada: {e}")
                
                for idx, d in enumerate(self.datos_edicion):
                    progreso = 0.05 + (idx / total) * 0.90
                    self.actualizar_progreso(progreso, f"🔄 Clip {idx+1}/{total}")
                    
                    if not os.path.exists(d['img']):
                        d['img'] = self.imagenes_rutas[0] if self.imagenes_rutas else None
                        if not d['img']:
                            continue
                    
                    nombre_imagen_actual = d.get('nombre_imagen', os.path.basename(d['img']))
                    aplicar_zoom = False
                    
                    if self.zoom_inteligente_var.get():
                        if imagen_anterior is None or imagen_anterior != nombre_imagen_actual:
                            aplicar_zoom = True
                    else:
                        aplicar_zoom = True
                    
                    imagen_anterior = nombre_imagen_actual
                    
                    img = Image.open(d['img']).convert("RGB")
                    img = self.recortar_para_video(img)
                    
                    img_array = np.array(img)
                    alto, ancho = img_array.shape[:2]
                    
                    duracion_total = d['end'] - d['start']
                    text_y = d.get('y_offset', 1050)
                    stroke_width = d.get('stroke_width', 4)
                    font_size = d.get('font_size', 35)
                    texto = d['text']
                    
                    zoom_entrada = d.get('zoom_entrada', 1.08)
                    duracion_zoom = min(d.get('duracion_zoom', 0.3), duracion_total * 0.5)
                    tipo_zoom = d.get('tipo_zoom', 'Inverso')
                    
                    # Crear frame con o sin subtítulos
                    def make_frame(t, img_array=img_array.copy(), alto=alto, ancho=ancho, 
                                  duracion_total=duracion_total, duracion_zoom=duracion_zoom,
                                  zoom_entrada=zoom_entrada, tipo_zoom=tipo_zoom, aplicar_zoom=aplicar_zoom,
                                  text_y=text_y, stroke_width=stroke_width, font_size=font_size, texto=texto,
                                  mostrar_sub=mostrar_sub):
                        
                        if not aplicar_zoom:
                            zoom_actual = 1.0
                        else:
                            if t < duracion_zoom:
                                progreso_zoom = t / duracion_zoom
                                progreso_suave = progreso_zoom * progreso_zoom * (3 - 2 * progreso_zoom)
                                
                                if tipo_zoom == "Inverso":
                                    zoom_actual = zoom_entrada - (zoom_entrada - 1.0) * progreso_suave
                                else:
                                    zoom_actual = 1.0 + (zoom_entrada - 1.0) * progreso_suave
                            else:
                                if tipo_zoom == "Inverso":
                                    zoom_actual = 1.0
                                else:
                                    zoom_actual = zoom_entrada
                        
                        img_zoom = scipy.ndimage.zoom(img_array, (zoom_actual, zoom_actual, 1), order=1)
                        
                        alto_zoom, ancho_zoom = img_zoom.shape[:2]
                        inicio_y = (alto_zoom - alto) // 2
                        inicio_x = (ancho_zoom - ancho) // 2
                        
                        img_recortada = img_zoom[inicio_y:inicio_y+alto, inicio_x:inicio_x+ancho]
                        
                        img_pil = Image.fromarray(img_recortada.astype('uint8'))
                        
                        # Solo dibujar subtítulos si está activado
                        if mostrar_sub:
                            draw = ImageDraw.Draw(img_pil)
                            
                            try: 
                                font = ImageFont.truetype(self.default_font, font_size)
                            except: 
                                font = ImageFont.load_default()
                            
                            center_x = ancho // 2
                            wrapped_text = textwrap.fill(texto, 25)
                            
                            draw.text((center_x, text_y), wrapped_text, font=font, fill="black",
                                     anchor="mm", align="center", stroke_width=stroke_width, stroke_fill="black")
                            draw.text((center_x, text_y), wrapped_text, font=font, fill="white",
                                     anchor="mm", align="center", stroke_width=stroke_width//2, stroke_fill="black")
                        
                        return np.array(img_pil)
                    
                    clip = VideoClip(make_frame, duration=duracion_total)
                    clips.append(clip)
                
                if not clips:
                    messagebox.showerror("Error", "No se pudieron crear los clips.")
                    return
                
                self.actualizar_progreso(0.95, "🔄 Renderizando video...")
                final = concatenate_videoclips(clips, method="compose").with_audio(AudioFileClip(self.audio_ruta))
                
                print("\n" + "="*60)
                print("🎬 GENERANDO VIDEO FINAL...")
                print("="*60)
                
                try:
                    final.write_videofile(
                        ruta, 
                        fps=24, 
                        codec="libx264", 
                        audio_codec="aac",
                        logger=None
                    )
                except TypeError:
                    final.write_videofile(
                        ruta, 
                        fps=24, 
                        codec="libx264", 
                        audio_codec="aac"
                    )
                
                print("\n" + "="*60)
                print("✅ VIDEO COMPLETADO!")
                print("="*60 + "\n")
                
                self.actualizar_progreso(1.0, "✅ Video completado!")
                
                grupos = len(set(d.get('grupo', 0) for d in self.datos_edicion))
                imagenes_ia = sum(1 for d in self.datos_edicion if d.get('generada_por_ia', False))
                
                estado_sub = "ACTIVADOS" if mostrar_sub else "DESACTIVADOS"
                
                messagebox.showinfo("Éxito", 
                    f"✅ Video generado en:\n{ruta}\n\n"
                    f"📊 Resumen:\n"
                    f"• Total clips: {total}\n"
                    f"• Grupos de imágenes: {grupos}\n"
                    f"• Imágenes con IA: {imagenes_ia}\n"
                    f"• Subtítulos: {estado_sub}\n"
                    f"• Zoom inteligente: {'ACTIVADO' if self.zoom_inteligente_var.get() else 'DESACTIVADO'}"
                )
                
            except Exception as e:
                self.actualizar_progreso(0, f"❌ Error: {str(e)}")
                messagebox.showerror("Error", f"Error: {str(e)}")
            finally:
                self.procesando = False
        
        threading.Thread(target=tarea_generar, daemon=True).start()

if __name__ == "__main__":
    app = EditorApp()
    app.mainloop()