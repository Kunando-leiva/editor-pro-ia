# app.py - Versión COMPLETA para móvil con TODAS las funciones de editor.py
import streamlit as st
import whisper
from moviepy import concatenate_videoclips, AudioFileClip, VideoFileClip
from moviepy.video.VideoClip import VideoClip
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import textwrap
import os
import tempfile
from datetime import datetime
import json
import re
from difflib import get_close_matches
import shutil
import scipy.ndimage

# Configuración de la página
st.set_page_config(
    page_title="🎬 Editor Pro - Completo",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Estilos personalizados para móvil
st.markdown("""
    <style>
    .main { background-color: #0e1117; }
    .stButton > button {
        width: 100%;
        background-color: #ff4b4b;
        color: white;
        font-weight: bold;
        border-radius: 10px;
        height: 50px;
        font-size: 16px;
    }
    .stButton > button:hover { background-color: #ff6b6b; }
    .stTable td, .stTable th {
        font-size: 16px !important;
        padding: 10px !important;
    }
    @media (max-width: 768px) {
        .stButton > button { height: 60px; font-size: 18px; }
        .stTextInput > div > input { font-size: 16px; padding: 15px; }
        .stTextArea > div > textarea { font-size: 16px; }
    }
    </style>
""", unsafe_allow_html=True)

# ==================== FUNCIONES ====================

def dividir_texto_en_frases(texto, max_palabras=5):
    """Divide el texto en frases para subtítulos"""
    palabras = texto.split()
    frases = []
    for i in range(0, len(palabras), max_palabras):
        frases.append(" ".join(palabras[i:i + max_palabras]))
    return frases

def recortar_para_video(imagen, ancho=768, alto=1230):
    """Recorta/redimensiona imagen para formato vertical"""
    if imagen is None:
        return None
    img_ancho, img_alto = imagen.size
    if img_ancho != ancho:
        ratio = ancho / img_ancho
        nuevo_alto = int(img_alto * ratio)
        imagen = imagen.resize((ancho, nuevo_alto), Image.Resampling.LANCZOS)
        img_ancho, img_alto = imagen.size
    if img_alto > alto:
        return imagen.crop((0, 0, ancho, alto))
    elif img_alto < alto:
        nueva = Image.new('RGB', (ancho, alto), (0, 0, 0))
        nueva.paste(imagen, (0, 0))
        return nueva
    else:
        return imagen

def aplicar_subtitulos(imagen_pil, texto, font_size=35, y_offset=1050, stroke_width=4, font_path=None):
    """Aplica subtítulos a una imagen con tipografía personalizada"""
    if imagen_pil is None:
        return None
    draw = ImageDraw.Draw(imagen_pil)
    
    # Intentar cargar la fuente personalizada
    try:
        if font_path and os.path.exists(font_path):
            font = ImageFont.truetype(font_path, font_size)
        else:
            # Fallback a fuentes comunes
            try:
                font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVu-Sans-Bold.ttf", font_size)
            except:
                try:
                    font = ImageFont.truetype("arial.ttf", font_size)
                except:
                    font = ImageFont.load_default()
    except:
        font = ImageFont.load_default()
    
    center_x = imagen_pil.width // 2
    text_y = y_offset
    wrapped_text = textwrap.fill(texto, 25)
    
    # Sombra negra (borde)
    draw.text((center_x, text_y), wrapped_text, font=font, fill="black",
             anchor="mm", align="center", stroke_width=stroke_width, stroke_fill="black")
    # Texto blanco
    draw.text((center_x, text_y), wrapped_text, font=font, fill="white",
             anchor="mm", align="center", stroke_width=stroke_width//2, stroke_fill="black")
    return imagen_pil

def extraer_tema_principal(texto):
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

def generar_prompt_contextual(frases, tema, contexto_general=""):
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

def corregir_ortografia_texto(texto, texto_original):
    """Corrige la ortografía del texto usando el texto original como referencia"""
    if not texto_original:
        return texto
    
    texto_original_limpio = texto_original.replace('\n', ' ').replace('\r', ' ')
    palabras_originales = re.findall(r'\b[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ]+\b', texto_original_limpio.lower())
    palabras_correctas = set(palabras_originales)
    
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

def crear_portada(imagen_path, texto, duracion=1.5, font_size=60, font_path=None):
    """Crea un clip de portada con texto centrado y tipografía personalizada"""
    if not imagen_path or not os.path.exists(imagen_path):
        return None
    
    img = Image.open(imagen_path).convert("RGB")
    img = recortar_para_video(img)
    img_array = np.array(img)
    alto, ancho = img_array.shape[:2]
    
    def make_frame_portada(t, img_array=img_array, alto=alto, ancho=ancho, texto=texto, font_size=font_size, font_path=font_path):
        img_pil = Image.fromarray(img_array)
        draw = ImageDraw.Draw(img_pil)
        
        try:
            if font_path and os.path.exists(font_path):
                font = ImageFont.truetype(font_path, font_size)
            else:
                try:
                    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVu-Sans-Bold.ttf", font_size)
                except:
                    try:
                        font = ImageFont.truetype("arial.ttf", font_size)
                    except:
                        font = ImageFont.load_default()
        except:
            font = ImageFont.load_default()
        
        center_x = ancho // 2
        text_y = alto // 2
        stroke_width = 6
        wrapped_text = textwrap.fill(texto, 15)
        
        draw.text((center_x, text_y), wrapped_text, font=font, fill="black",
                 anchor="mm", align="center", stroke_width=stroke_width+2, stroke_fill="black")
        draw.text((center_x, text_y), wrapped_text, font=font, fill="white",
                 anchor="mm", align="center", stroke_width=stroke_width, stroke_fill="black")
        
        return np.array(img_pil)
    
    return VideoClip(make_frame_portada, duration=duracion)

@st.cache_resource
def cargar_modelo_whisper():
    """Carga el modelo de Whisper"""
    with st.spinner("🔄 Cargando modelo Whisper (puede tomar unos minutos)..."):
        return whisper.load_model("base")

def crear_video(datos_edicion, audio_path, mostrar_sub=True, portada_info=None, zoom_inteligente=True, font_path=None):
    """Crea el video final con todas las configuraciones"""
    clips = []
    total = len(datos_edicion)
    progress_bar = st.progress(0)
    status_text = st.empty()
    imagen_anterior = None
    
    # Agregar portada si existe
    if portada_info:
        status_text.text("🎬 Creando portada...")
        clip_portada = crear_portada(
            portada_info['imagen'],
            portada_info['texto'],
            portada_info['duracion'],
            font_path=font_path
        )
        if clip_portada:
            clips.append(clip_portada)
            st.info("✅ Portada agregada al inicio del video")
    
    for idx, d in enumerate(datos_edicion):
        status_text.text(f"🔄 Procesando clip {idx+1}/{total}")
        progress_bar.progress((idx + 1) / total)
        
        if d.get('img') is None or not os.path.exists(d['img']):
            if st.session_state.image_paths:
                d['img'] = st.session_state.image_paths[0]
            else:
                continue
        
        # Zoom inteligente
        nombre_imagen_actual = d.get('nombre_imagen', os.path.basename(d['img']))
        aplicar_zoom = False
        
        if zoom_inteligente:
            if imagen_anterior is None or imagen_anterior != nombre_imagen_actual:
                aplicar_zoom = True
        else:
            aplicar_zoom = True
        imagen_anterior = nombre_imagen_actual
        
        try:
            img = Image.open(d['img']).convert("RGB")
            img = recortar_para_video(img)
            img_array = np.array(img)
            alto, ancho = img_array.shape[:2]
        except Exception as e:
            st.warning(f"⚠️ Error cargando imagen {idx+1}: {e}")
            continue
        
        duracion_total = d['end'] - d['start']
        text_y = d.get('y_offset', 1050)
        stroke_width = d.get('stroke_width', 4)
        font_size = d.get('font_size', 35)
        texto = d['text']
        
        zoom_entrada = d.get('zoom_entrada', 1.08)
        duracion_zoom = min(d.get('duracion_zoom', 0.3), duracion_total * 0.5)
        tipo_zoom = d.get('tipo_zoom', 'Inverso')
        
        def make_frame(t, img_array=img_array.copy(), alto=alto, ancho=ancho, 
                      duracion_total=duracion_total, duracion_zoom=duracion_zoom,
                      zoom_entrada=zoom_entrada, tipo_zoom=tipo_zoom, aplicar_zoom=aplicar_zoom,
                      text_y=text_y, stroke_width=stroke_width, font_size=font_size, texto=texto,
                      mostrar_sub=mostrar_sub, font_path=font_path):
            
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
            
            if mostrar_sub:
                img_pil = aplicar_subtitulos(img_pil, texto, font_size, text_y, stroke_width, font_path)
            
            return np.array(img_pil)
        
        clip = VideoClip(make_frame, duration=duracion_total)
        clips.append(clip)
    
    if not clips:
        st.error("❌ No se pudo crear ningún clip")
        return None
    
    status_text.text("🎬 Uniendo clips...")
    
    try:
        video_final = concatenate_videoclips(clips, method="compose")
    except Exception as e:
        st.error(f"❌ Error al concatenar clips: {e}")
        return None
    
    # Agregar audio
    if audio_path and os.path.exists(audio_path):
        try:
            audio_clip = AudioFileClip(audio_path)
            video_final = video_final.set_audio(audio_clip)
        except Exception as e:
            st.warning(f"⚠️ No se pudo agregar audio: {e}")
    
    progress_bar.progress(1.0)
    status_text.text("✅ ¡Video generado!")
    return video_final

# ==================== INTERFAZ ====================

def main():
    st.title("🎬 Editor Pro - Completo")
    st.markdown("### 📱 Todas las funciones del editor de escritorio en tu celular")
    
    # Inicializar estado de sesión
    if 'datos_edicion' not in st.session_state:
        st.session_state.datos_edicion = []
    if 'audio_path' not in st.session_state:
        st.session_state.audio_path = None
    if 'image_paths' not in st.session_state:
        st.session_state.image_paths = []
    if 'texto_original' not in st.session_state:
        st.session_state.texto_original = ""
    if 'portada_imagen' not in st.session_state:
        st.session_state.portada_imagen = None
    if 'portada_texto' not in st.session_state:
        st.session_state.portada_texto = "🎬 Video"
    if 'portada_duracion' not in st.session_state:
        st.session_state.portada_duracion = 1.5
    if 'prompts_generados' not in st.session_state:
        st.session_state.prompts_generados = []
    if 'imagenes_rutas' not in st.session_state:
        st.session_state.imagenes_rutas = []
    if 'font_path' not in st.session_state:
        st.session_state.font_path = None
    
    # Sidebar con configuraciones
    with st.sidebar:
        st.header("⚙️ Configuraciones")
        
        # Configuración de subtítulos
        st.subheader("📝 Subtítulos")
        
        # Tipografía personalizada
        font_file = st.file_uploader(
            "🔤 Cargar tipografía (.ttf)",
            type=["ttf"],
            help="Sube un archivo de fuente .ttf para personalizar los subtítulos"
        )
        if font_file:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".ttf") as tmp_font:
                tmp_font.write(font_file.getvalue())
                st.session_state.font_path = tmp_font.name
                st.success("✅ Tipografía cargada correctamente")
        
        palabras_por_linea = st.slider("Palabras por línea", min_value=2, max_value=10, value=5)
        mostrar_sub = st.toggle("Mostrar subtítulos", value=True)
        
        estilo_sub = st.selectbox(
            "Estilo de subtítulos",
            ["CapCut", "YouTube", "TikTok", "Personalizado"]
        )
        
        if estilo_sub == "CapCut":
            palabras_por_linea = 4
        elif estilo_sub == "YouTube":
            palabras_por_linea = 8
        elif estilo_sub == "TikTok":
            palabras_por_linea = 3
        
        st.divider()
        
        # Configuración de texto
        st.subheader("✏️ Estilo de texto")
        font_size = st.slider("Tamaño de letra", min_value=20, max_value=80, value=35)
        y_offset = st.slider("Posición Y del texto", min_value=500, max_value=1200, value=1050)
        stroke_width = st.slider("Grosor del borde", min_value=1, max_value=10, value=4)
        
        st.divider()
        
        # Configuración de zoom
        st.subheader("🎥 Zoom")
        zoom_inteligente = st.toggle("Zoom inteligente", value=True)
        zoom_entrada = st.slider("Intensidad del zoom", min_value=1.01, max_value=1.20, value=1.08, step=0.01)
        duracion_zoom = st.slider("Duración del zoom (s)", min_value=0.1, max_value=1.0, value=0.3, step=0.1)
        tipo_zoom = st.selectbox("Tipo de zoom", ["Inverso", "Normal"])
        
        st.divider()
        
        # Agrupación
        st.subheader("📊 Agrupación")
        usar_agrupacion = st.toggle("Agrupar frases similares", value=True)
        frases_por_grupo = st.number_input("Frases por grupo", min_value=1, max_value=10, value=4)
        
        st.divider()
        
        # Botón Proceso Completo
        if st.button("🚀 PROCESO COMPLETO", type="primary"):
            st.success("✅ Proceso iniciado")
    
    # Tabs principales
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "📥 Cargar", 
        "🎬 Portada", 
        "🤖 IA Prompts", 
        "✏️ Editar", 
        "📊 Agrupar",
        "🎥 Generar"
    ])
    
    # ====================================================
    # TAB 1: CARGAR ARCHIVOS (Completo)
    # ====================================================
    with tab1:
        st.subheader("📝 Texto Original")
        texto_original = st.text_area(
            "Pega el texto CORRECTO de tu narrativa:",
            height=100,
            placeholder="Ej: 'Había una vez un valiente caballero...'",
            key="texto_original_input"
        )
        if texto_original:
            st.session_state.texto_original = texto_original
            st.success(f"✅ Texto guardado: {len(texto_original)} caracteres")
        
        st.divider()
        
        st.subheader("🎵 Audio")
        audio_file = st.file_uploader("Sube tu audio (MP3/WAV)", type=["mp3", "wav"])
        if audio_file:
            st.audio(audio_file, format="audio/mp3")
            
            if st.button("🎙️ ANALIZAR AUDIO", type="primary"):
                with st.spinner("🎙️ Procesando audio con Whisper..."):
                    # Guardar audio
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp_audio:
                        tmp_audio.write(audio_file.getvalue())
                        audio_path = tmp_audio.name
                        st.session_state.audio_path = audio_path
                    
                    # Cargar modelo y transcribir
                    modelo = cargar_modelo_whisper()
                    result = modelo.transcribe(audio_path)
                    
                    # Crear datos de edición
                    datos_edicion = []
                    img_index = 0
                    
                    for segment in result['segments']:
                        frases = dividir_texto_en_frases(segment['text'].strip(), palabras_por_linea)
                        tiempo_por_frase = (segment['end'] - segment['start']) / len(frases) if frases else 0
                        
                        for i, frase in enumerate(frases):
                            img_path = None
                            if st.session_state.image_paths:
                                img_path = st.session_state.image_paths[img_index % len(st.session_state.image_paths)]
                            
                            datos_edicion.append({
                                'text': frase,
                                'start': segment['start'] + (i * tiempo_por_frase),
                                'end': segment['start'] + ((i + 1) * tiempo_por_frase),
                                'img': img_path,
                                'font_size': font_size,
                                'y_offset': y_offset,
                                'stroke_width': stroke_width,
                                'zoom_entrada': zoom_entrada,
                                'duracion_zoom': duracion_zoom,
                                'tipo_zoom': tipo_zoom,
                                'edited': False,
                                'nombre_imagen': os.path.basename(img_path) if img_path else None,
                                'generada_por_ia': False
                            })
                            img_index += 1
                    
                    st.session_state.datos_edicion = datos_edicion
                    st.success(f"✅ Audio procesado: {len(datos_edicion)} clips generados")
        
        st.divider()
        
        st.subheader("🖼️ Imágenes")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("📷 Cargar Imágenes (Manual)", use_container_width=True):
                st.info("Usa el botón de abajo para subir imágenes")
        
        with col2:
            if st.button("🔄 Asignar Imágenes Automático", use_container_width=True):
                if st.session_state.datos_edicion and st.session_state.image_paths:
                    for i, data in enumerate(st.session_state.datos_edicion):
                        img_path = st.session_state.image_paths[i % len(st.session_state.image_paths)]
                        data['img'] = img_path
                        data['nombre_imagen'] = os.path.basename(img_path)
                    st.success("✅ Imágenes asignadas automáticamente")
                else:
                    st.warning("⚠️ Primero sube imágenes y analiza el audio")
        
        image_files = st.file_uploader(
            "Selecciona imágenes (en orden narrativo)",
            type=["jpg", "png", "jpeg", "webp"],
            accept_multiple_files=True
        )
        if image_files:
            st.success(f"✅ {len(image_files)} imágenes cargadas")
            image_paths = []
            for i, img_file in enumerate(image_files):
                ext = os.path.splitext(img_file.name)[1]
                with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp_img:
                    tmp_img.write(img_file.getvalue())
                    image_paths.append(tmp_img.name)
            st.session_state.image_paths = image_paths
            st.session_state.imagenes_rutas = image_paths
            
            if st.session_state.datos_edicion:
                for i, data in enumerate(st.session_state.datos_edicion):
                    img_path = image_paths[i % len(image_paths)]
                    data['img'] = img_path
                    data['nombre_imagen'] = os.path.basename(img_path)
                st.success(f"✅ {len(st.session_state.datos_edicion)} clips asignados con imágenes")
            
            # Mostrar miniaturas
            cols = st.columns(3)
            for idx, img_file in enumerate(image_files[:6]):
                with cols[idx % 3]:
                    img = Image.open(img_file)
                    img.thumbnail((150, 150))
                    st.image(img, caption=f"#{idx+1}", use_container_width=True)
        
        # Corrección ortográfica
        st.divider()
        st.subheader("✏️ Corrección Ortográfica")
        if st.button("🔍 CORREGIR ORTOGRAFÍA", use_container_width=True):
            if st.session_state.datos_edicion and st.session_state.texto_original:
                corregidos = 0
                for data in st.session_state.datos_edicion:
                    texto_corregido = corregir_ortografia_texto(data['text'], st.session_state.texto_original)
                    if texto_corregido != data['text']:
                        data['text'] = texto_corregido
                        data['edited'] = True
                        corregidos += 1
                st.success(f"✅ {corregidos} subtítulos corregidos")
            else:
                st.warning("⚠️ Primero analiza el audio y pega el texto original")
    
    # ====================================================
    # TAB 2: PORTADA
    # ====================================================
    with tab2:
        st.subheader("🎬 Configuración de Portada")
        
        col1, col2 = st.columns([2, 1])
        
        with col1:
            portada_img = st.file_uploader(
                "🖼️ Imagen de portada",
                type=["jpg", "png", "jpeg"],
                key="portada_uploader"
            )
            
            if portada_img:
                ext = os.path.splitext(portada_img.name)[1]
                with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp_img:
                    tmp_img.write(portada_img.getvalue())
                    st.session_state.portada_imagen = tmp_img.name
                st.success("✅ Imagen de portada cargada")
            
            portada_texto = st.text_input(
                "📝 Texto de portada",
                value=st.session_state.portada_texto,
                placeholder="Escribe el título del video"
            )
            st.session_state.portada_texto = portada_texto
            
            portada_font_size = st.slider(
                "🔤 Tamaño del texto de portada",
                min_value=30,
                max_value=100,
                value=60
            )
        
        with col2:
            portada_duracion = st.slider(
                "⏱️ Duración (segundos)",
                min_value=0.5,
                max_value=5.0,
                value=st.session_state.portada_duracion,
                step=0.5
            )
            st.session_state.portada_duracion = portada_duracion
            
            if st.session_state.portada_imagen and os.path.exists(st.session_state.portada_imagen):
                st.markdown("### 👀 Vista previa")
                try:
                    img = Image.open(st.session_state.portada_imagen)
                    img.thumbnail((200, 300))
                    st.image(img, caption="Imagen de portada", use_container_width=True)
                    st.caption(f"Texto: '{portada_texto}'")
                    st.caption(f"Duración: {portada_duracion}s")
                except:
                    pass
    
    # ====================================================
    # TAB 3: IA PROMPTS
    # ====================================================
    with tab3:
        st.subheader("🤖 Generación de Prompts para IA")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("📝 GENERAR PROMPTS", use_container_width=True):
                if st.session_state.datos_edicion:
                    prompts = []
                    grupos = {}
                    
                    for idx, data in enumerate(st.session_state.datos_edicion):
                        grupo_id = data.get('grupo', idx + 1)
                        if grupo_id not in grupos:
                            grupos[grupo_id] = {'indices': [], 'frases': [], 'tiempo_inicio': data['start'], 'tiempo_fin': data['end']}
                        grupos[grupo_id]['indices'].append(idx)
                        grupos[grupo_id]['frases'].append(data['text'])
                    
                    for grupo_id, grupo in grupos.items():
                        frases_unidas = " ".join(grupo['frases'])
                        tema = extraer_tema_principal(frases_unidas)
                        prompt = generar_prompt_contextual(
                            frases=grupo['frases'],
                            tema=tema,
                            contexto_general=st.session_state.texto_original[:200] if st.session_state.texto_original else ""
                        )
                        prompts.append({
                            'grupo_id': grupo_id,
                            'frases': grupo['frases'],
                            'prompt': prompt,
                            'tema': tema,
                            'tiempo_inicio': grupo['tiempo_inicio'],
                            'tiempo_fin': grupo['tiempo_fin']
                        })
                    
                    st.session_state.prompts_generados = prompts
                    st.success(f"✅ {len(prompts)} prompts generados")
                else:
                    st.warning("⚠️ Primero analiza el audio")
        
        with col2:
            if st.button("📤 EXPORTAR GUÍA IA", use_container_width=True):
                if st.session_state.prompts_generados:
                    guia = "="*80 + "\n"
                    guia += "📋 GUÍA PARA GENERAR IMÁGENES CON IA\n"
                    guia += "="*80 + "\n\n"
                    
                    for p in st.session_state.prompts_generados:
                        guia += f"🎬 GRUPO {p['grupo_id']}\n"
                        guia += "-"*50 + "\n"
                        guia += f"⏱️ {p['tiempo_inicio']:.1f}s - {p['tiempo_fin']:.1f}s\n"
                        guia += f"🎯 TEMA: {p['tema']}\n"
                        guia += f"📝 FRASES: {' → '.join(p['frases'])}\n\n"
                        guia += p['prompt']
                        guia += "\n\n" + "="*80 + "\n\n"
                    
                    st.download_button(
                        label="📥 DESCARGAR GUÍA",
                        data=guia,
                        file_name=f"guia_prompts_{datetime.now().strftime('%Y%m%d')}.txt",
                        mime="text/plain",
                        use_container_width=True
                    )
                    st.success("✅ Guía exportada")
                else:
                    st.warning("⚠️ Primero genera prompts")
        
        if st.session_state.prompts_generados:
            st.divider()
            st.subheader("📝 Prompts Generados")
            for p in st.session_state.prompts_generados:
                with st.expander(f"📊 Grupo {p['grupo_id']} - {p['tema']}"):
                    st.caption(f"⏱️ {p['tiempo_inicio']:.1f}s - {p['tiempo_fin']:.1f}s")
                    st.caption(f"📝 {' → '.join(p['frases'])}")
                    st.code(p['prompt'], language="text")
    
    # ====================================================
    # TAB 4: EDITAR SUBTÍTULOS (Con todas las opciones)
    # ====================================================
    with tab4:
        st.subheader("✏️ Editor de Subtítulos Manual")
        
        if not st.session_state.datos_edicion:
            st.info("👆 Primero analiza el audio en 'Cargar'")
        else:
            total = len(st.session_state.datos_edicion)
            
            col1, col2 = st.columns(2)
            with col1:
                if st.button("💾 Guardar Todos", use_container_width=True):
                    st.success(f"✅ {total} subtítulos actualizados")
                    st.rerun()
            
            with col2:
                if st.button("🔄 Resetear", use_container_width=True):
                    st.warning("⚠️ Esto no se puede deshacer")
                    st.rerun()
            
            st.divider()
            
            # Opciones de edición masiva
            with st.expander("⚙️ Edición masiva"):
                col1, col2, col3 = st.columns(3)
                with col1:
                    if st.button("📏 Aplicar tamaño a todos", use_container_width=True):
                        for data in st.session_state.datos_edicion:
                            data['font_size'] = font_size
                        st.success("✅ Tamaño aplicado a todos")
                with col2:
                    if st.button("📐 Aplicar posición a todos", use_container_width=True):
                        for data in st.session_state.datos_edicion:
                            data['y_offset'] = y_offset
                        st.success("✅ Posición aplicada a todos")
                with col3:
                    if st.button("🎯 Aplicar zoom a todos", use_container_width=True):
                        for data in st.session_state.datos_edicion:
                            data['zoom_entrada'] = zoom_entrada
                            data['duracion_zoom'] = duracion_zoom
                            data['tipo_zoom'] = tipo_zoom
                        st.success("✅ Zoom aplicado a todos")
            
            st.divider()
            
            # Editar cada subtítulo
            for idx, data in enumerate(st.session_state.datos_edicion):
                with st.container():
                    st.caption(f"🎬 Clip #{idx+1} | ⏱️ {data['start']:.1f}s → {data['end']:.1f}s")
                    
                    col1, col2, col3, col4, col5 = st.columns([3, 1, 1, 1, 1])
                    
                    with col1:
                        nuevo_texto = st.text_input(
                            f"📝 Texto",
                            value=data['text'],
                            key=f"sub_{idx}",
                            label_visibility="collapsed"
                        )
                        if nuevo_texto != data['text']:
                            data['text'] = nuevo_texto
                            data['edited'] = True
                    
                    with col2:
                        nuevo_font_size = st.number_input(
                            f"🔤 Tamaño",
                            value=data.get('font_size', 35),
                            min_value=20,
                            max_value=80,
                            key=f"font_{idx}",
                            label_visibility="collapsed"
                        )
                        if nuevo_font_size != data.get('font_size', 35):
                            data['font_size'] = nuevo_font_size
                            data['edited'] = True
                    
                    with col3:
                        nuevo_y_offset = st.number_input(
                            f"📐 Y",
                            value=data.get('y_offset', 1050),
                            min_value=500,
                            max_value=1200,
                            key=f"y_{idx}",
                            label_visibility="collapsed"
                        )
                        if nuevo_y_offset != data.get('y_offset', 1050):
                            data['y_offset'] = nuevo_y_offset
                            data['edited'] = True
                    
                    with col4:
                        nuevo_zoom = st.number_input(
                            f"🎯 Zoom",
                            value=data.get('zoom_entrada', 1.08),
                            min_value=1.01,
                            max_value=1.20,
                            step=0.01,
                            key=f"zoom_{idx}",
                            label_visibility="collapsed"
                        )
                        if nuevo_zoom != data.get('zoom_entrada', 1.08):
                            data['zoom_entrada'] = nuevo_zoom
                            data['edited'] = True
                    
                    with col5:
                        if data.get('img') and os.path.exists(data['img']):
                            try:
                                img = Image.open(data['img'])
                                img.thumbnail((50, 50))
                                st.image(img, use_container_width=True)
                            except:
                                pass
                    
                    st.divider()
            
            edited_count = sum(1 for d in st.session_state.datos_edicion if d.get('edited', False))
            st.info(f"📊 {edited_count} de {total} subtítulos editados")
    
    # ====================================================
    # TAB 5: AGRUPAR
    # ====================================================
    with tab5:
        st.subheader("📊 Agrupación de Frases")
        
        if not st.session_state.datos_edicion:
            st.info("👆 Primero analiza el audio en 'Cargar'")
        else:
            st.caption(f"Total de frases: {len(st.session_state.datos_edicion)}")
            
            col1, col2 = st.columns(2)
            with col1:
                grupos_input = st.number_input("Frases por grupo", min_value=1, max_value=10, value=frases_por_grupo)
            
            with col2:
                if st.button("🔄 Agrupar Ahora", use_container_width=True):
                    grupos = []
                    grupo_actual = []
                    
                    for idx, data in enumerate(st.session_state.datos_edicion):
                        if len(grupo_actual) >= grupos_input:
                            grupos.append(grupo_actual.copy())
                            grupo_actual = []
                        grupo_actual.append(idx)
                    
                    if grupo_actual:
                        grupos.append(grupo_actual)
                    
                    for grupo_id, grupo in enumerate(grupos):
                        for idx in grupo:
                            st.session_state.datos_edicion[idx]['grupo'] = grupo_id + 1
                            if idx == grupo[0]:
                                st.session_state.datos_edicion[idx]['es_imagen_principal'] = True
                            else:
                                st.session_state.datos_edicion[idx]['es_imagen_principal'] = False
                                primera_img = st.session_state.datos_edicion[grupo[0]]['img']
                                st.session_state.datos_edicion[idx]['img'] = primera_img
                                st.session_state.datos_edicion[idx]['nombre_imagen'] = st.session_state.datos_edicion[grupo[0]].get('nombre_imagen', os.path.basename(primera_img) if primera_img else None)
                    
                    st.success(f"✅ {len(st.session_state.datos_edicion)} frases agrupadas en {len(grupos)} grupos")
            
            grupos_mostrar = {}
            for idx, data in enumerate(st.session_state.datos_edicion):
                grupo_id = data.get('grupo', idx + 1)
                if grupo_id not in grupos_mostrar:
                    grupos_mostrar[grupo_id] = []
                grupos_mostrar[grupo_id].append(data['text'])
            
            for grupo_id, frases in grupos_mostrar.items():
                with st.expander(f"📊 Grupo {grupo_id} - {len(frases)} frases"):
                    for i, frase in enumerate(frases, 1):
                        st.caption(f"{i}. {frase}")
    
    # ====================================================
    # TAB 6: GENERAR VIDEO
    # ====================================================
    with tab6:
        st.subheader("🎥 Generar Video Final")
        
        if st.session_state.datos_edicion:
            total = len(st.session_state.datos_edicion)
            edited = sum(1 for d in st.session_state.datos_edicion if d.get('edited', False))
            has_images = sum(1 for d in st.session_state.datos_edicion if d.get('img'))
            
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("📊 Total Clips", total)
            with col2:
                st.metric("✏️ Editados", edited)
            with col3:
                st.metric("🖼️ Con Imagen", has_images)
            with col4:
                portada_status = "✅" if st.session_state.portada_imagen else "❌"
                st.metric("🎬 Portada", portada_status)
            
            if st.session_state.portada_imagen:
                st.info(f"🎬 Portada: '{st.session_state.portada_texto}' - {st.session_state.portada_duracion}s")
            
            st.divider()
            
            # Mostrar configuración actual
            st.caption("⚙️ Configuración actual:")
            col1, col2, col3, col4, col5 = st.columns(5)
            with col1:
                st.caption(f"Subtítulos: {'✅' if mostrar_sub else '❌'}")
            with col2:
                st.caption(f"Zoom: {'✅' if zoom_inteligente else '❌'}")
            with col3:
                st.caption(f"Tamaño: {font_size}")
            with col4:
                st.caption(f"Posición Y: {y_offset}")
            with col5:
                st.caption(f"Palabras: {palabras_por_linea}")
            
            st.divider()
            
            if st.button("🚀 GENERAR VIDEO AHORA", type="primary", use_container_width=True):
                if not st.session_state.audio_path:
                    st.error("❌ No hay audio cargado")
                elif not st.session_state.datos_edicion:
                    st.error("❌ No hay datos para procesar")
                else:
                    missing_images = [i for i, d in enumerate(st.session_state.datos_edicion) if not d.get('img')]
                    if missing_images:
                        st.warning(f"⚠️ {len(missing_images)} clips sin imagen. Usando imagen de respaldo.")
                        if st.session_state.image_paths:
                            for i in missing_images:
                                st.session_state.datos_edicion[i]['img'] = st.session_state.image_paths[0]
                                st.session_state.datos_edicion[i]['nombre_imagen'] = os.path.basename(st.session_state.image_paths[0])
                    
                    with st.spinner("🎬 Generando video..."):
                        portada_info = None
                        if st.session_state.portada_imagen and os.path.exists(st.session_state.portada_imagen):
                            portada_info = {
                                'imagen': st.session_state.portada_imagen,
                                'texto': st.session_state.portada_texto,
                                'duracion': st.session_state.portada_duracion
                            }
                        
                        # Aplicar estilo de subtítulos
                        datos_finales = []
                        for data in st.session_state.datos_edicion:
                            texto = data['text']
                            palabras = texto.split()
                            chunks = [palabras[i:i + palabras_por_linea] for i in range(0, len(palabras), palabras_por_linea)]
                            
                            if len(chunks) == 1:
                                # Asegurar que todos los datos del clip se mantienen
                                data['font_size'] = data.get('font_size', font_size)
                                data['y_offset'] = data.get('y_offset', y_offset)
                                data['stroke_width'] = data.get('stroke_width', stroke_width)
                                data['zoom_entrada'] = data.get('zoom_entrada', zoom_entrada)
                                data['duracion_zoom'] = data.get('duracion_zoom', duracion_zoom)
                                data['tipo_zoom'] = data.get('tipo_zoom', tipo_zoom)
                                datos_finales.append(data)
                            else:
                                duracion_total = data['end'] - data['start']
                                tiempo_por_chunk = duracion_total / len(chunks)
                                for i, chunk in enumerate(chunks):
                                    nuevo_item = data.copy()
                                    nuevo_item['text'] = " ".join(chunk)
                                    nuevo_item['start'] = data['start'] + (i * tiempo_por_chunk)
                                    nuevo_item['end'] = data['start'] + ((i + 1) * tiempo_por_chunk)
                                    nuevo_item['img'] = data['img']
                                    nuevo_item['nombre_imagen'] = data.get('nombre_imagen')
                                    nuevo_item['font_size'] = data.get('font_size', font_size)
                                    nuevo_item['y_offset'] = data.get('y_offset', y_offset)
                                    nuevo_item['stroke_width'] = data.get('stroke_width', stroke_width)
                                    nuevo_item['zoom_entrada'] = data.get('zoom_entrada', zoom_entrada)
                                    nuevo_item['duracion_zoom'] = data.get('duracion_zoom', duracion_zoom)
                                    nuevo_item['tipo_zoom'] = data.get('tipo_zoom', tipo_zoom)
                                    datos_finales.append(nuevo_item)
                        
                        video_final = crear_video(
                            datos_finales if datos_finales else st.session_state.datos_edicion,
                            st.session_state.audio_path,
                            mostrar_sub=mostrar_sub,
                            portada_info=portada_info,
                            zoom_inteligente=zoom_inteligente,
                            font_path=st.session_state.font_path
                        )
                        
                        if video_final:
                            output_path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4").name
                            try:
                                video_final.write_videofile(
                                    output_path,
                                    fps=24,
                                    codec="libx264",
                                    audio_codec="aac",
                                    logger=None,
                                    verbose=False
                                )
                            except TypeError:
                                video_final.write_videofile(
                                    output_path,
                                    fps=24,
                                    codec="libx264",
                                    audio_codec="aac"
                                )
                            
                            st.success("✅ ¡Video generado exitosamente!")
                            
                            with open(output_path, "rb") as video_file:
                                video_bytes = video_file.read()
                                st.video(video_bytes)
                            
                            st.download_button(
                                label="📥 DESCARGAR VIDEO",
                                data=video_bytes,
                                file_name=f"video_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4",
                                mime="video/mp4",
                                type="primary",
                                use_container_width=True
                            )
                            
                            with st.expander("📊 Resumen del video"):
                                st.write(f"**Total clips:** {len(datos_finales if datos_finales else st.session_state.datos_edicion)}")
                                st.write(f"**Subtítulos:** {'Activados' if mostrar_sub else 'Desactivados'}")
                                st.write(f"**Zoom inteligente:** {'Activado' if zoom_inteligente else 'Desactivado'}")
                                st.write(f"**Palabras por línea:** {palabras_por_linea}")
                                st.write(f"**Tamaño de letra:** {font_size}")
                                st.write(f"**Posición Y:** {y_offset}")
                                st.write(f"**Portada:** {'Sí' if portada_info else 'No'}")
                                if st.session_state.font_path:
                                    st.write(f"**Tipografía personalizada:** ✅ Cargada")
                            
                            try:
                                os.unlink(output_path)
                            except:
                                pass
                        else:
                            st.error("❌ Error al generar el video")
        else:
            st.info("👆 Primero analiza el audio en 'Cargar'")

if __name__ == "__main__":
    main()