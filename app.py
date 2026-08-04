# app.py - Versión MEJORADA (Selector compacto + Zoom por grupo)
import streamlit as st
import whisper
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import textwrap
import os
import tempfile
import subprocess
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

# Estilos personalizados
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
    @media (max-width: 768px) {
        .stButton > button { height: 60px; font-size: 18px; }
        .stTextInput > div > input { font-size: 16px; padding: 15px; }
        .stTextArea > div > textarea { font-size: 16px; }
    }
    .clip-card {
        background-color: #1e1e1e;
        padding: 15px;
        border-radius: 10px;
        margin-bottom: 10px;
        border-left: 4px solid #ff4b4b;
    }
    .clip-card:hover {
        background-color: #2d2d2d;
    }
    /* Selector de imágenes compacto */
    .image-grid {
        display: grid;
        grid-template-columns: repeat(4, 1fr);
        gap: 5px;
        padding: 5px;
    }
    .image-item {
        border-radius: 8px;
        padding: 3px;
        background-color: #2d2d2d;
        text-align: center;
        cursor: pointer;
        transition: all 0.2s;
    }
    .image-item:hover {
        background-color: #ff4b4b;
        transform: scale(1.05);
    }
    .image-item img {
        border-radius: 5px;
        width: 100%;
        aspect-ratio: 9/16;
        object-fit: cover;
    }
    .image-item .label {
        font-size: 10px;
        color: #bdc3c7;
        margin-top: 2px;
    }
    </style>
""", unsafe_allow_html=True)

# ==================== FUNCIONES ====================

def dividir_texto_en_frases(texto, max_palabras=5):
    palabras = texto.split()
    frases = []
    for i in range(0, len(palabras), max_palabras):
        frases.append(" ".join(palabras[i:i + max_palabras]))
    return frases

def recortar_para_video(imagen, ancho=768, alto=1230):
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
    if imagen_pil is None or not texto:
        return imagen_pil
    
    draw = ImageDraw.Draw(imagen_pil)
    font = None
    
    if font_path and os.path.exists(font_path):
        try:
            font = ImageFont.truetype(font_path, font_size)
        except:
            font = None
    
    if font is None:
        rutas = ["fonts/comic.ttf", "comic.ttf"]
        for ruta in rutas:
            try:
                if os.path.exists(ruta):
                    font = ImageFont.truetype(ruta, font_size)
                    break
            except:
                continue
    
    if font is None:
        fuentes = [
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/ubuntu/Ubuntu-B.ttf",
        ]
        for fuente in fuentes:
            try:
                if os.path.exists(fuente):
                    font = ImageFont.truetype(fuente, font_size)
                    break
            except:
                continue
    
    if font is None:
        font = ImageFont.load_default()
    
    center_x = imagen_pil.width // 2
    text_y = y_offset
    wrapped_text = textwrap.fill(texto, 25)
    
    draw.text((center_x, text_y), wrapped_text, font=font, fill="black",
             anchor="mm", align="center", stroke_width=stroke_width, stroke_fill="black")
    draw.text((center_x, text_y), wrapped_text, font=font, fill="white",
             anchor="mm", align="center", stroke_width=stroke_width//2, stroke_fill="black")
    return imagen_pil

def extraer_tema_principal(texto):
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
        return Counter(temas_encontrados).most_common(1)[0][0]
    else:
        palabras = texto.split()
        if len(palabras) >= 3:
            return " ".join(palabras[:3])
        return texto if texto else "escena"

def generar_prompt_contextual(frases, tema, contexto_general=""):
    frases_completas = " ".join(frases)
    estilos = ["cinematográfico", "alta calidad", "4K", "detallado", "iluminación profesional", "composición cinematográfica", "colores vibrantes"]
    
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
    if not imagen_path or not os.path.exists(imagen_path):
        return None
    
    img = Image.open(imagen_path).convert("RGB")
    img = recortar_para_video(img)
    draw = ImageDraw.Draw(img)
    
    font = None
    if font_path and os.path.exists(font_path):
        try:
            font = ImageFont.truetype(font_path, font_size)
        except:
            font = None
    
    if font is None:
        rutas = ["fonts/comic.ttf", "comic.ttf"]
        for ruta in rutas:
            try:
                if os.path.exists(ruta):
                    font = ImageFont.truetype(ruta, font_size)
                    break
            except:
                continue
    
    if font is None:
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", font_size)
        except:
            font = ImageFont.load_default()
    
    center_x = img.width // 2
    text_y = img.height // 2
    stroke_width = 6
    wrapped_text = textwrap.fill(texto, 15)
    
    draw.text((center_x, text_y), wrapped_text, font=font, fill="black",
             anchor="mm", align="center", stroke_width=stroke_width+2, stroke_fill="black")
    draw.text((center_x, text_y), wrapped_text, font=font, fill="white",
             anchor="mm", align="center", stroke_width=stroke_width, stroke_fill="black")
    
    temp_path = tempfile.NamedTemporaryFile(delete=False, suffix=".png").name
    img.save(temp_path)
    return {'path': temp_path, 'duration': duracion}

@st.cache_resource
def cargar_modelo_whisper():
    with st.spinner("🔄 Cargando modelo Whisper..."):
        return whisper.load_model("base")

def generar_video_con_ffmpeg(datos_edicion, audio_path, output_path, mostrar_sub=True, font_path=None, 
                             palabras_por_linea=5, font_size=35, y_offset=1050, stroke_width=4,
                             zoom_inteligente=True, zoom_entrada=1.08, duracion_zoom=0.3, tipo_zoom="Inverso"):
    
    temp_images = []
    progress_bar = st.progress(0)
    status_text = st.empty()
    total = len(datos_edicion)
    grupo_actual = None
    
    # Mostrar información de grupos para DEBUG
    st.info(f"📊 Total de clips: {total}")
    grupos_info = {}
    for idx, d in enumerate(datos_edicion):
        g = d.get('grupo', idx + 1)
        if g not in grupos_info:
            grupos_info[g] = []
        grupos_info[g].append(idx)
    st.caption(f"📊 Grupos: {len(grupos_info)}")
    for g, indices in grupos_info.items():
        st.caption(f"  Grupo {g}: clips {[i+1 for i in indices]}")
    
    temp_dir = "temp_frames"
    os.makedirs(temp_dir, exist_ok=True)
    
    for idx, d in enumerate(datos_edicion):
        status_text.text(f"🔄 Procesando clip {idx+1}/{total}")
        progress_bar.progress((idx + 1) / total)
        
        if d.get('img') is None or not os.path.exists(d['img']):
            if st.session_state.image_paths:
                d['img'] = st.session_state.image_paths[0]
            else:
                continue
        
        clip_font_size = d.get('font_size', font_size)
        clip_y_offset = d.get('y_offset', y_offset)
        clip_stroke_width = d.get('stroke_width', stroke_width)
        clip_texto = d['text']
        
        try:
            img = Image.open(d['img']).convert("RGB")
            img = recortar_para_video(img)
            
            # ========================================
            # ZOOM INTELIGENTE: SOLO cuando CAMBIA DE GRUPO
            # ========================================
            grupo_id = d.get('grupo', idx + 1)
            aplicar_zoom = False
            
            if zoom_inteligente:
                # ✅ Zoom SOLO cuando cambia de grupo
                if grupo_actual is None or grupo_actual != grupo_id:
                    aplicar_zoom = True
                    grupo_actual = grupo_id
                    st.caption(f"🔍 Clip {idx+1} → ZOOM (grupo {grupo_id})")
                else:
                    aplicar_zoom = False
                    st.caption(f"   Clip {idx+1} → Sin zoom (grupo {grupo_id})")
            else:
                aplicar_zoom = True
            
            if aplicar_zoom:
                img_array = np.array(img)
                alto, ancho = img_array.shape[:2]
                zoom_entrada_clip = d.get('zoom_entrada', zoom_entrada)
                tipo_zoom_clip = d.get('tipo_zoom', tipo_zoom)
                
                # ZOOM INVERSO: empieza con zoom, termina normal
                if tipo_zoom_clip == "Inverso":
                    zoom_actual = zoom_entrada_clip
                else:
                    zoom_actual = 1.0 + (zoom_entrada_clip - 1.0) * 0.5
                
                img_zoom = scipy.ndimage.zoom(img_array, (zoom_actual, zoom_actual, 1), order=1)
                alto_zoom, ancho_zoom = img_zoom.shape[:2]
                inicio_y = (alto_zoom - alto) // 2
                inicio_x = (ancho_zoom - ancho) // 2
                img_recortada = img_zoom[inicio_y:inicio_y+alto, inicio_x:inicio_x+ancho]
                img = Image.fromarray(img_recortada.astype('uint8'))
            
            if mostrar_sub and clip_texto and clip_texto.strip():
                img = aplicar_subtitulos(
                    img, clip_texto, clip_font_size, clip_y_offset, clip_stroke_width, font_path
                )
            
            temp_path = os.path.join(temp_dir, f"frame_{idx:04d}.png")
            img.save(temp_path)
            
            duration = d['end'] - d['start']
            if duration <= 0:
                duration = 1.0
            
            temp_images.append({'path': temp_path, 'duration': duration})
            
        except Exception as e:
            st.warning(f"⚠️ Error en clip {idx+1}: {e}")
            continue
    
    if not temp_images:
        st.error("❌ No se pudo generar ninguna imagen")
        return False
    
    list_file = os.path.join(temp_dir, "lista.txt")
    with open(list_file, 'w') as f:
        for img_data in temp_images:
            rel_path = os.path.basename(img_data['path'])
            f.write(f"file '{rel_path}'\n")
            f.write(f"duration {img_data['duration']}\n")
    
    original_dir = os.getcwd()
    os.chdir(temp_dir)
    
    cmd = [
        "ffmpeg", "-f", "concat", "-safe", "0", "-i", "lista.txt",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "24", "-y", "output.mp4"
    ]
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            st.error(f"❌ Error FFmpeg: {result.stderr}")
            os.chdir(original_dir)
            return False
        
        if not os.path.exists("output.mp4"):
            st.error("❌ FFmpeg no creó el archivo output.mp4")
            os.chdir(original_dir)
            return False
        
        shutil.move("output.mp4", output_path)
        
        if audio_path and os.path.exists(audio_path):
            st.info("🎵 Agregando audio...")
            os.chdir(original_dir)
            cmd_audio = [
                "ffmpeg", "-i", output_path, "-i", audio_path,
                "-c:v", "copy", "-c:a", "aac", "-shortest", "-y", output_path + ".temp.mp4"
            ]
            result = subprocess.run(cmd_audio, capture_output=True, text=True)
            if result.returncode == 0 and os.path.exists(output_path + ".temp.mp4"):
                os.replace(output_path + ".temp.mp4", output_path)
                st.success("✅ Audio agregado")
            else:
                st.warning(f"⚠️ Audio no agregado: {result.stderr}")
        else:
            os.chdir(original_dir)
        
        shutil.rmtree(temp_dir, ignore_errors=True)
        progress_bar.progress(1.0)
        status_text.text("✅ ¡Video generado!")
        return True
        
    except Exception as e:
        st.error(f"❌ Error: {e}")
        os.chdir(original_dir)
        return False

# ==================== EDITOR DE CLIPS MEJORADO ====================

def mostrar_editor_clips():
    """Muestra la tabla de clips con selector de imágenes compacto"""
    
    if not st.session_state.datos_edicion:
        st.info("👆 Primero analiza el audio en 'Cargar'")
        return
    
    total = len(st.session_state.datos_edicion)
    
    # Controles de edición masiva
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("💾 Guardar Todos", use_container_width=True):
            st.success(f"✅ {total} clips actualizados")
            st.rerun()
    with col2:
        if st.button("🔄 Resetear Todo", use_container_width=True):
            st.session_state.datos_edicion = []
            st.rerun()
    with col3:
        if st.button("📊 Ver Agrupación", use_container_width=True):
            st.info("Ve a la pestaña '📊 Agrupar' para ver los grupos")
    
    st.divider()
    
    # Mostrar cada clip
    for idx, data in enumerate(st.session_state.datos_edicion):
        with st.container():
            # Cabecera del clip
            col_header1, col_header2, col_header3 = st.columns([2, 1, 1])
            with col_header1:
                grupo = data.get('grupo', 'Sin grupo')
                st.markdown(f"**🎬 Clip #{idx+1}** | 📊 Grupo {grupo}")
            with col_header2:
                st.caption(f"⏱️ {data['start']:.1f}s → {data['end']:.1f}s")
            with col_header3:
                if data.get('edited', False):
                    st.caption("✏️ Editado")
            
            # Columnas de edición
            col1, col2, col3, col4, col5 = st.columns([2, 0.8, 0.8, 0.8, 1])
            
            with col1:
                nuevo_texto = st.text_input(
                    "📝 Texto",
                    value=data['text'],
                    key=f"text_{idx}",
                    label_visibility="collapsed"
                )
                if nuevo_texto != data['text']:
                    data['text'] = nuevo_texto
                    data['edited'] = True
            
            with col2:
                nuevo_font = st.number_input(
                    "🔤",
                    value=data.get('font_size', 35),
                    min_value=20,
                    max_value=80,
                    key=f"font_{idx}",
                    label_visibility="collapsed"
                )
                if nuevo_font != data.get('font_size', 35):
                    data['font_size'] = nuevo_font
                    data['edited'] = True
            
            with col3:
                nuevo_y = st.number_input(
                    "📐",
                    value=data.get('y_offset', 1050),
                    min_value=500,
                    max_value=1200,
                    key=f"y_{idx}",
                    label_visibility="collapsed"
                )
                if nuevo_y != data.get('y_offset', 1050):
                    data['y_offset'] = nuevo_y
                    data['edited'] = True
            
            with col4:
                nuevo_zoom = st.number_input(
                    "🎯",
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
                # Mostrar imagen actual (mini)
                if data.get('img') and os.path.exists(data['img']):
                    try:
                        img = Image.open(data['img'])
                        img.thumbnail((60, 80))
                        st.image(img, use_container_width=True)
                    except:
                        pass
                
                # Botón para cambiar imagen (más pequeño)
                if st.button(f"📷", key=f"cambiar_img_{idx}", use_container_width=True):
                    st.session_state.cambiar_imagen_idx = idx
                    st.session_state.mostrar_selector = True
            
            # SELECTOR DE IMÁGENES COMPACTO (se cierra automáticamente)
            if st.session_state.get('cambiar_imagen_idx') == idx and st.session_state.get('mostrar_selector', False):
                st.caption("🖼️ Toca una imagen para asignarla:")
                
                if st.session_state.image_paths:
                    # Grid compacto de imágenes (4 columnas)
                    cols = st.columns(4)
                    for i, img_path in enumerate(st.session_state.image_paths[:12]):
                        with cols[i % 4]:
                            try:
                                img = Image.open(img_path)
                                img.thumbnail((80, 100))
                                st.image(img, use_container_width=True)
                                # Botón pequeño
                                if st.button(f"#{i+1}", key=f"usar_img_{idx}_{i}", use_container_width=True):
                                    data['img'] = img_path
                                    data['nombre_imagen'] = os.path.basename(img_path)
                                    data['edited'] = True
                                    # CERRAR SELECTOR AUTOMÁTICAMENTE
                                    st.session_state.cambiar_imagen_idx = None
                                    st.session_state.mostrar_selector = False
                                    st.success(f"✅ Imagen {i+1} asignada al clip #{idx+1}")
                                    st.rerun()
                            except:
                                pass
                    
                    if len(st.session_state.image_paths) > 12:
                        st.caption(f"... y {len(st.session_state.image_paths) - 12} más")
                    
                    # Botón para cerrar el selector
                    if st.button("❌ Cerrar selector", key=f"cerrar_selector_{idx}"):
                        st.session_state.cambiar_imagen_idx = None
                        st.session_state.mostrar_selector = False
                        st.rerun()
                else:
                    st.warning("⚠️ No hay imágenes cargadas")
                    if st.button("❌ Cerrar", key=f"cerrar_no_img_{idx}"):
                        st.session_state.cambiar_imagen_idx = None
                        st.session_state.mostrar_selector = False
                        st.rerun()
            
            # Vista previa del clip (opcional)
            with st.expander(f"👁️ Vista previa", expanded=False):
                if data.get('img') and os.path.exists(data['img']):
                    try:
                        img = Image.open(data['img'])
                        img = recortar_para_video(img)
                        if st.session_state.get('mostrar_sub', True) and data['text']:
                            img = aplicar_subtitulos(
                                img, data['text'], 
                                data.get('font_size', 35),
                                data.get('y_offset', 1050),
                                data.get('stroke_width', 4),
                                st.session_state.font_path
                            )
                        img.thumbnail((200, 300))
                        st.image(img, use_container_width=True)
                        st.caption(f"📝 {data['text']}")
                    except:
                        pass
            
            st.divider()
    
    # Estadísticas
    edited_count = sum(1 for d in st.session_state.datos_edicion if d.get('edited', False))
    st.info(f"📊 {edited_count} de {total} clips editados")

# ==================== INTERFAZ PRINCIPAL ====================

def main():
    st.title("🎬 Editor Pro - Completo")
    st.markdown("### 📱 Todas las funciones del editor de escritorio")
    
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
    if 'font_path' not in st.session_state:
        st.session_state.font_path = None
    if 'cambiar_imagen_idx' not in st.session_state:
        st.session_state.cambiar_imagen_idx = None
    if 'mostrar_selector' not in st.session_state:
        st.session_state.mostrar_selector = False
    
    # ====================================================
    # SIDEBAR - CONFIGURACIONES
    # ====================================================
    with st.sidebar:
        st.header("⚙️ Configuraciones")
        
        st.subheader("📝 Subtítulos")
        font_file = st.file_uploader("🔤 Cargar tipografía (.ttf)", type=["ttf"])
        if font_file:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".ttf") as tmp_font:
                tmp_font.write(font_file.getvalue())
                st.session_state.font_path = tmp_font.name
                st.success("✅ Tipografía cargada")
        
        st.session_state.palabras_por_linea = st.slider("Palabras por línea", min_value=2, max_value=10, value=5)
        st.session_state.mostrar_sub = st.toggle("Mostrar subtítulos", value=True)
        st.session_state.font_size = st.slider("Tamaño de letra", min_value=20, max_value=80, value=35)
        st.session_state.y_offset = st.slider("Posición Y", min_value=500, max_value=1200, value=1050)
        st.session_state.stroke_width = st.slider("Grosor del borde", min_value=1, max_value=10, value=4)
        
        st.divider()
        
        st.subheader("🎥 Zoom Inteligente")
        st.caption("⚠️ El zoom solo se aplica al PRIMER clip de cada grupo")
        st.session_state.zoom_inteligente = st.toggle("Activar zoom", value=True)
        st.session_state.zoom_entrada = st.slider("Intensidad del zoom", min_value=1.01, max_value=1.20, value=1.08, step=0.01)
        st.session_state.duracion_zoom = st.slider("Duración zoom (s)", min_value=0.1, max_value=1.0, value=0.3, step=0.1)
        st.session_state.tipo_zoom = st.selectbox("Tipo de zoom", ["Inverso", "Normal"])
        
        st.divider()
        
        st.subheader("📊 Agrupación")
        st.session_state.frases_por_grupo = st.number_input("Frases por grupo", min_value=1, max_value=10, value=4)
    
    # Obtener configuraciones
    palabras_por_linea = st.session_state.get('palabras_por_linea', 5)
    mostrar_sub = st.session_state.get('mostrar_sub', True)
    font_size = st.session_state.get('font_size', 35)
    y_offset = st.session_state.get('y_offset', 1050)
    stroke_width = st.session_state.get('stroke_width', 4)
    zoom_inteligente = st.session_state.get('zoom_inteligente', True)
    zoom_entrada = st.session_state.get('zoom_entrada', 1.08)
    duracion_zoom = st.session_state.get('duracion_zoom', 0.3)
    tipo_zoom = st.session_state.get('tipo_zoom', "Inverso")
    frases_por_grupo = st.session_state.get('frases_por_grupo', 4)
    
    # Tabs principales
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📥 Cargar", 
        "✏️ Editar Clips",
        "📊 Agrupar",
        "🤖 IA Prompts",
        "🎥 Generar"
    ])
    
    # ====================================================
    # TAB 1: CARGAR
    # ====================================================
    with tab1:
        st.subheader("📝 Texto Original")
        texto_original = st.text_area(
            "Pega el texto CORRECTO de tu narrativa:",
            height=100,
            placeholder="Ej: 'Había una vez un valiente caballero...'"
        )
        if texto_original:
            st.session_state.texto_original = texto_original
            st.success(f"✅ Texto guardado: {len(texto_original)} caracteres")
        
        st.divider()
        
        st.subheader("🖼️ 1. Cargar Imágenes")
        st.caption("Las imágenes se asignarán en orden a los clips")
        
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
            
            # Mostrar miniaturas
            cols = st.columns(4)
            for idx, img_file in enumerate(image_files[:8]):
                with cols[idx % 4]:
                    try:
                        img = Image.open(img_file)
                        img.thumbnail((120, 120))
                        st.image(img, caption=f"#{idx+1}", use_container_width=True)
                    except:
                        pass
            
            if len(image_files) > 8:
                st.caption(f"... y {len(image_files) - 8} más")
        
        st.divider()
        
        st.subheader("🎵 2. Analizar Audio")
        audio_file = st.file_uploader("Sube tu audio (MP3/WAV)", type=["mp3", "wav"])
        
        if audio_file:
            st.audio(audio_file, format="audio/mp3")
            
            col1, col2 = st.columns(2)
            with col1:
                if st.button("🎙️ ANALIZAR AUDIO", type="primary", use_container_width=True):
                    with st.spinner("🎙️ Procesando audio con Whisper..."):
                        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp_audio:
                            tmp_audio.write(audio_file.getvalue())
                            audio_path = tmp_audio.name
                            st.session_state.audio_path = audio_path
                        
                        modelo = cargar_modelo_whisper()
                        result = modelo.transcribe(audio_path)
                        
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
                                    'nombre_imagen': os.path.basename(img_path) if img_path else None,
                                    'font_size': font_size,
                                    'y_offset': y_offset,
                                    'stroke_width': stroke_width,
                                    'zoom_entrada': zoom_entrada,
                                    'duracion_zoom': duracion_zoom,
                                    'tipo_zoom': tipo_zoom,
                                    'edited': False
                                })
                                img_index += 1
                        
                        st.session_state.datos_edicion = datos_edicion
                        st.success(f"✅ Audio procesado: {len(datos_edicion)} clips generados")
                        st.info("👉 Ve a '✏️ Editar Clips' para revisar y modificar cada clip")
            
            with col2:
                if st.button("🚀 PROCESO COMPLETO", use_container_width=True):
                    if not st.session_state.audio_path:
                        st.warning("⚠️ Primero carga el audio")
                    elif not st.session_state.texto_original:
                        st.warning("⚠️ Primero pega el texto original")
                    elif not st.session_state.image_paths:
                        st.warning("⚠️ Primero carga imágenes")
                    else:
                        with st.spinner("🎬 Ejecutando proceso completo..."):
                            modelo = cargar_modelo_whisper()
                            result = modelo.transcribe(st.session_state.audio_path)
                            
                            datos_edicion = []
                            img_index = 0
                            
                            for segment in result['segments']:
                                frases = dividir_texto_en_frases(segment['text'].strip(), palabras_por_linea)
                                tiempo_por_frase = (segment['end'] - segment['start']) / len(frases) if frases else 0
                                
                                for i, frase in enumerate(frases):
                                    img_path = st.session_state.image_paths[img_index % len(st.session_state.image_paths)]
                                    datos_edicion.append({
                                        'text': frase,
                                        'start': segment['start'] + (i * tiempo_por_frase),
                                        'end': segment['start'] + ((i + 1) * tiempo_por_frase),
                                        'img': img_path,
                                        'nombre_imagen': os.path.basename(img_path),
                                        'font_size': font_size,
                                        'y_offset': y_offset,
                                        'stroke_width': stroke_width,
                                        'zoom_entrada': zoom_entrada,
                                        'duracion_zoom': duracion_zoom,
                                        'tipo_zoom': tipo_zoom,
                                        'edited': False
                                    })
                                    img_index += 1
                            
                            st.session_state.datos_edicion = datos_edicion
                            
                            for data in st.session_state.datos_edicion:
                                texto_corregido = corregir_ortografia_texto(data['text'], st.session_state.texto_original)
                                if texto_corregido != data['text']:
                                    data['text'] = texto_corregido
                                    data['edited'] = True
                            
                            grupos = []
                            grupo_actual = []
                            for idx, data in enumerate(st.session_state.datos_edicion):
                                if len(grupo_actual) >= frases_por_grupo:
                                    grupos.append(grupo_actual.copy())
                                    grupo_actual = []
                                grupo_actual.append(idx)
                            if grupo_actual:
                                grupos.append(grupo_actual)
                            
                            for grupo_id, grupo in enumerate(grupos):
                                primera_img = st.session_state.datos_edicion[grupo[0]]['img']
                                primera_nombre = st.session_state.datos_edicion[grupo[0]].get('nombre_imagen')
                                for idx in grupo:
                                    st.session_state.datos_edicion[idx]['grupo'] = grupo_id + 1
                                    st.session_state.datos_edicion[idx]['img'] = primera_img
                                    st.session_state.datos_edicion[idx]['nombre_imagen'] = primera_nombre
                            
                            prompts = []
                            for grupo_id, grupo in enumerate(grupos):
                                frases_grupo = [st.session_state.datos_edicion[idx]['text'] for idx in grupo]
                                frases_unidas = " ".join(frases_grupo)
                                tema = extraer_tema_principal(frases_unidas)
                                prompt = generar_prompt_contextual(
                                    frases=frases_grupo,
                                    tema=tema,
                                    contexto_general=st.session_state.texto_original[:200] if st.session_state.texto_original else ""
                                )
                                prompts.append({
                                    'grupo_id': grupo_id + 1,
                                    'frases': frases_grupo,
                                    'prompt': prompt,
                                    'tema': tema,
                                    'tiempo_inicio': st.session_state.datos_edicion[grupo[0]]['start'],
                                    'tiempo_fin': st.session_state.datos_edicion[grupo[-1]]['end']
                                })
                            st.session_state.prompts_generados = prompts
                            
                            st.success(f"✅ Proceso completado: {len(datos_edicion)} clips, {len(grupos)} grupos")
                            st.info("👉 Ve a '✏️ Editar Clips' para revisar y modificar")
    
    # ====================================================
    # TAB 2: EDITAR CLIPS
    # ====================================================
    with tab2:
        st.subheader("✏️ Editar Clips Individualmente")
        st.caption("📝 Edita texto, tamaño, posición, zoom y cambia la imagen de cada clip")
        
        mostrar_editor_clips()
    
    # ====================================================
    # TAB 3: AGRUPAR
    # ====================================================
    with tab3:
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
                        primera_img = st.session_state.datos_edicion[grupo[0]]['img']
                        primera_nombre = st.session_state.datos_edicion[grupo[0]].get('nombre_imagen', os.path.basename(primera_img) if primera_img else None)
                        
                        for idx in grupo:
                            st.session_state.datos_edicion[idx]['grupo'] = grupo_id + 1
                            st.session_state.datos_edicion[idx]['img'] = primera_img
                            st.session_state.datos_edicion[idx]['nombre_imagen'] = primera_nombre
                    
                    st.success(f"✅ {len(st.session_state.datos_edicion)} frases agrupadas en {len(grupos)} grupos")
                    st.info(f"📸 Cada grupo comparte la imagen del primer clip")
                    st.rerun()
            
            # Mostrar grupos
            st.divider()
            st.subheader("📊 Grupos creados")
            
            grupos_mostrar = {}
            for idx, data in enumerate(st.session_state.datos_edicion):
                grupo_id = data.get('grupo', idx + 1)
                if grupo_id not in grupos_mostrar:
                    grupos_mostrar[grupo_id] = []
                grupos_mostrar[grupo_id].append({
                    'text': data['text'],
                    'img': data.get('nombre_imagen', 'Sin imagen')
                })
            
            for grupo_id, items in grupos_mostrar.items():
                with st.expander(f"📊 Grupo {grupo_id} - {len(items)} frases"):
                    for i, item in enumerate(items, 1):
                        st.caption(f"{i}. {item['text']} (📷 {item['img']})")
    
    # ====================================================
    # TAB 4: IA PROMPTS
    # ====================================================
    with tab4:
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
            if st.button("📤 EXPORTAR GUÍA", use_container_width=True):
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
                        type="primary",
                        use_container_width=True
                    )
                    st.success("✅ Guía exportada")
                else:
                    st.warning("⚠️ Primero genera prompts")
        
        if st.session_state.prompts_generados:
            st.divider()
            for p in st.session_state.prompts_generados:
                with st.expander(f"📊 Grupo {p['grupo_id']} - {p['tema']}"):
                    st.caption(f"⏱️ {p['tiempo_inicio']:.1f}s - {p['tiempo_fin']:.1f}s")
                    st.caption(f"📝 {' → '.join(p['frases'])}")
                    st.code(p['prompt'], language="text")
    
    # ====================================================
    # TAB 5: GENERAR VIDEO
    # ====================================================
    with tab5:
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
            
            st.divider()
            
            # Configurar portada
            st.subheader("🎬 Configuración de Portada")
            col1, col2 = st.columns([2, 1])
            with col1:
                portada_img = st.file_uploader("🖼️ Imagen de portada", type=["jpg", "png", "jpeg"], key="portada_uploader")
                if portada_img:
                    ext = os.path.splitext(portada_img.name)[1]
                    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp_img:
                        tmp_img.write(portada_img.getvalue())
                        st.session_state.portada_imagen = tmp_img.name
                    st.success("✅ Imagen de portada cargada")
                
                portada_texto = st.text_input("📝 Texto de portada", value=st.session_state.portada_texto)
                st.session_state.portada_texto = portada_texto
            
            with col2:
                portada_duracion = st.slider("⏱️ Duración (segundos)", min_value=0.5, max_value=5.0, value=st.session_state.portada_duracion, step=0.5)
                st.session_state.portada_duracion = portada_duracion
            
            st.divider()
            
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
                    
                    output_path = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4").name
                    
                    with st.spinner("🎬 Generando video..."):
                        try:
                            portada_data = None
                            if st.session_state.portada_imagen and os.path.exists(st.session_state.portada_imagen):
                                portada_data = crear_portada(
                                    st.session_state.portada_imagen,
                                    st.session_state.portada_texto,
                                    st.session_state.portada_duracion,
                                    60,
                                    st.session_state.font_path
                                )
                            
                            datos_finales = []
                            
                            if portada_data:
                                datos_finales.append({
                                    'img': portada_data['path'],
                                    'text': '',
                                    'start': 0,
                                    'end': portada_data['duration'],
                                    'font_size': 60,
                                    'y_offset': 615,
                                    'stroke_width': 6,
                                    'nombre_imagen': 'portada'
                                })
                            
                            for data in st.session_state.datos_edicion:
                                texto = data['text']
                                palabras = texto.split()
                                chunks = [palabras[i:i + palabras_por_linea] for i in range(0, len(palabras), palabras_por_linea)]
                                
                                if len(chunks) == 1:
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
                                        if data.get('grupo') is not None:
                                            nuevo_item['grupo'] = data['grupo']
                                        datos_finales.append(nuevo_item)
                            
                            success = generar_video_con_ffmpeg(
                                datos_finales,
                                st.session_state.audio_path,
                                output_path,
                                mostrar_sub=mostrar_sub,
                                font_path=st.session_state.font_path,
                                palabras_por_linea=palabras_por_linea,
                                font_size=font_size,
                                y_offset=y_offset,
                                stroke_width=stroke_width,
                                zoom_inteligente=zoom_inteligente,
                                zoom_entrada=zoom_entrada,
                                duracion_zoom=duracion_zoom,
                                tipo_zoom=tipo_zoom
                            )
                            
                            if success and os.path.exists(output_path):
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
                                    st.write(f"**Total clips:** {len(datos_finales)}")
                                    st.write(f"**Subtítulos:** {'Activados' if mostrar_sub else 'Desactivados'}")
                                    st.write(f"**Zoom inteligente:** {'Activado' if zoom_inteligente else 'Desactivado'}")
                                    st.write(f"**Palabras por línea:** {palabras_por_linea}")
                                    st.write(f"**Tamaño de letra:** {font_size}")
                                    st.write(f"**Posición Y:** {y_offset}")
                                    st.write(f"**Portada:** {'Sí' if portada_data else 'No'}")
                            else:
                                st.error("❌ Error al generar el video")
                        except Exception as e:
                            st.error(f"❌ Error: {str(e)}")
        else:
            st.info("👆 Primero analiza el audio en 'Cargar'")

if __name__ == "__main__":
    main()