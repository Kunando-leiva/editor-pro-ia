# app.py - Editor Pro Móvil con Portada, Editor Manual y Agrupación de Frases
import streamlit as st
from faster_whisper import WhisperModel
from moviepy import *
from moviepy.video.VideoClip import VideoClip
from PIL import Image, ImageDraw, ImageFont
import numpy as np
import textwrap
import os
import tempfile
from datetime import datetime

# Configuración de la página
st.set_page_config(
    page_title="🎬 Editor Pro - Móvil",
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
    .portada-preview {
        border-radius: 10px;
        border: 2px solid #ff4b4b;
        padding: 10px;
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

def aplicar_subtitulos(imagen_pil, texto, font_size=35, y_offset=1050, stroke_width=4):
    if imagen_pil is None:
        return None
    draw = ImageDraw.Draw(imagen_pil)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVu-Sans-Bold.ttf", font_size)
    except:
        try:
            font = ImageFont.truetype("arial.ttf", font_size)
        except:
            font = ImageFont.load_default()
    center_x = imagen_pil.width // 2
    text_y = y_offset
    wrapped_text = textwrap.fill(texto, 25)
    draw.text((center_x, text_y), wrapped_text, font=font, fill="black",
             anchor="mm", align="center", stroke_width=stroke_width, stroke_fill="black")
    draw.text((center_x, text_y), wrapped_text, font=font, fill="white",
             anchor="mm", align="center", stroke_width=stroke_width//2, stroke_fill="black")
    return imagen_pil

def crear_portada(imagen_path, texto, duracion=1.5, font_size=60):
    """Crea un clip de portada con texto centrado"""
    if not imagen_path or not os.path.exists(imagen_path):
        return None
    
    img = Image.open(imagen_path).convert("RGB")
    img = recortar_para_video(img)
    img_array = np.array(img)
    alto, ancho = img_array.shape[:2]
    
    def make_frame_portada(t, img_array=img_array, alto=alto, ancho=ancho, texto=texto, font_size=font_size):
        img_pil = Image.fromarray(img_array)
        draw = ImageDraw.Draw(img_pil)
        
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVu-Sans-Bold.ttf", font_size)
        except:
            try:
                font = ImageFont.truetype("arial.ttf", font_size)
            except:
                font = ImageFont.load_default()
        
        center_x = ancho // 2
        text_y = alto // 2
        stroke_width = 6
        wrapped_text = textwrap.fill(texto, 15)
        
        # Sombra negra
        draw.text((center_x, text_y), wrapped_text, font=font, fill="black",
                 anchor="mm", align="center", stroke_width=stroke_width+2, stroke_fill="black")
        # Texto blanco
        draw.text((center_x, text_y), wrapped_text, font=font, fill="white",
                 anchor="mm", align="center", stroke_width=stroke_width, stroke_fill="black")
        
        return np.array(img_pil)
    
    return VideoClip(make_frame_portada, duration=duracion)

# ==================== FUNCIÓN DE AGRUPACIÓN ====================
def agrupar_frases(datos_edicion, frases_por_grupo):
    """Agrupa frases en grupos de N para compartir imagen"""
    if not datos_edicion:
        return datos_edicion
    
    # Limpiar grupos anteriores
    for item in datos_edicion:
        item.pop('grupo', None)
        item.pop('es_imagen_principal', None)
    
    grupos = []
    grupo_actual = []
    
    for idx in range(len(datos_edicion)):
        if len(grupo_actual) >= frases_por_grupo:
            grupos.append(grupo_actual.copy())
            grupo_actual = []
        grupo_actual.append(idx)
    
    if grupo_actual:
        grupos.append(grupo_actual)
    
    # Asignar grupos
    for grupo_id, grupo in enumerate(grupos):
        for idx in grupo:
            datos_edicion[idx]['grupo'] = grupo_id + 1
            if idx == grupo[0]:
                datos_edicion[idx]['es_imagen_principal'] = True
            else:
                datos_edicion[idx]['es_imagen_principal'] = False
                # La primera imagen del grupo se asigna a todas
                primera_img = datos_edicion[grupo[0]].get('img', '')
                if primera_img:
                    datos_edicion[idx]['img'] = primera_img
    
    return datos_edicion

@st.cache_resource
def cargar_modelo_whisper():
    """Carga el modelo faster-whisper"""
    with st.spinner("🔄 Cargando modelo Whisper..."):
        return WhisperModel("tiny", device="cpu", compute_type="int8")

def crear_video(datos_edicion, audio_path, mostrar_sub=True, portada_info=None):
    clips = []
    total = len(datos_edicion)
    progress_bar = st.progress(0)
    status_text = st.empty()
    
    # Agregar portada si existe
    if portada_info:
        status_text.text("🎬 Creando portada...")
        clip_portada = crear_portada(
            portada_info['imagen'],
            portada_info['texto'],
            portada_info['duracion']
        )
        if clip_portada:
            clips.append(clip_portada)
            st.info("✅ Portada agregada al inicio del video")
    
    for idx, d in enumerate(datos_edicion):
        status_text.text(f"🔄 Procesando clip {idx+1}/{total}")
        progress_bar.progress((idx + 1) / total)
        if d['img'] is None:
            continue
        img = Image.open(d['img']).convert("RGB")
        img = recortar_para_video(img)
        img_array = np.array(img)
        alto, ancho = img_array.shape[:2]
        duracion_total = d['end'] - d['start']
        texto = d['text']
        font_size = d.get('font_size', 35)
        y_offset = d.get('y_offset', 1050)
        
        def make_frame(t, img_array=img_array, alto=alto, ancho=ancho, 
                      texto=texto, font_size=font_size, y_offset=y_offset,
                      mostrar_sub=mostrar_sub):
            img_pil = Image.fromarray(img_array)
            if mostrar_sub:
                img_pil = aplicar_subtitulos(img_pil, texto, font_size, y_offset)
            return np.array(img_pil)
        
        clip = VideoClip(make_frame, duration=duracion_total)
        clips.append(clip)
    
    if not clips:
        return None
    
    status_text.text("🎬 Uniendo clips...")
    video_final = concatenate_videoclips(clips, method="compose")
    
    if audio_path and os.path.exists(audio_path):
        try:
            audio_clip = AudioFileClip(audio_path)
            video_final = video_final.with_audio(audio_clip)
        except Exception as e:
            st.warning(f"⚠️ No se pudo agregar audio: {e}")
    
    progress_bar.progress(1.0)
    status_text.text("✅ ¡Video generado!")
    return video_final

# ==================== INTERFAZ ====================

def main():
    st.title("🎬 Editor Pro - Móvil")
    st.markdown("### 📱 Edita y genera videos desde tu celular")
    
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
    if 'usar_agrupacion' not in st.session_state:
        st.session_state.usar_agrupacion = True
    if 'frases_por_grupo' not in st.session_state:
        st.session_state.frases_por_grupo = 4
    
    # Sidebar con configuraciones
    with st.sidebar:
        st.header("⚙️ Configuración")
        
        palabras_por_linea = st.slider("📝 Palabras por línea", min_value=2, max_value=10, value=5)
        
        mostrar_sub = st.toggle("📝 Mostrar subtítulos", value=True)
        
        st.divider()
        
        # Botón para generar video
        if st.button("🎬 GENERAR VIDEO", type="primary"):
            if st.session_state.datos_edicion:
                st.success("✅ Video listo para generar")
            else:
                st.warning("⚠️ Primero analiza el audio")
    
    # Tabs para organizar la interfaz móvil
    tab1, tab2, tab3, tab4 = st.tabs(["📥 Cargar Archivos", "🎬 Portada", "✏️ Editar Subtítulos", "🎥 Generar Video"])
    
    # ====================================================
    # TAB 1: CARGAR ARCHIVOS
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
        
        st.subheader("🎵 Audio")
        audio_file = st.file_uploader("Sube tu audio (MP3/WAV)", type=["mp3", "wav"])
        if audio_file:
            st.audio(audio_file, format="audio/mp3")
            with st.spinner("🎙️ Procesando audio..."):
                # Guardar audio
                with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp_audio:
                    tmp_audio.write(audio_file.getvalue())
                    audio_path = tmp_audio.name
                    st.session_state.audio_path = audio_path
                
                # Cargar modelo y transcribir
                modelo = cargar_modelo_whisper()
                segments, info = modelo.transcribe(audio_path, beam_size=5)
                
                # Crear datos de edición
                datos_edicion = []
                img_index = 0
                
                for segment in segments:
                    frases = dividir_texto_en_frases(segment.text.strip(), palabras_por_linea)
                    tiempo_por_frase = (segment.end - segment.start) / len(frases) if frases else 0
                    
                    for i, frase in enumerate(frases):
                        datos_edicion.append({
                            'text': frase,
                            'start': segment.start + (i * tiempo_por_frase),
                            'end': segment.start + ((i + 1) * tiempo_por_frase),
                            'img': None,
                            'font_size': 35,
                            'y_offset': 1050,
                            'edited': False
                        })
                        img_index += 1
                
                # ✅ AGRUPACIÓN AUTOMÁTICA
                usar_agrupacion = st.session_state.get('usar_agrupacion', True)
                if usar_agrupacion and datos_edicion:
                    frases_por_grupo = st.session_state.get('frases_por_grupo', 4)
                    datos_edicion = agrupar_frases(datos_edicion, frases_por_grupo)
                    grupos_count = len(set(item.get('grupo', 0) for item in datos_edicion))
                    st.success(f"✅ Frases agrupadas automáticamente en {grupos_count} grupos")
                
                st.session_state.datos_edicion = datos_edicion
                st.success(f"✅ Audio procesado: {len(datos_edicion)} clips generados")
        
        # ✅ CONTROLES DE AGRUPACIÓN
        st.divider()
        st.subheader("📊 Agrupación de Frases")
        st.caption("Agrupa frases para que compartan la misma imagen")
        
        col_ag1, col_ag2, col_ag3 = st.columns(3)
        with col_ag1:
            usar_agrupacion = st.checkbox(
                "Agrupar frases",
                value=st.session_state.get('usar_agrupacion', True),
                key="usar_agrupacion"
            )
        with col_ag2:
            frases_por_grupo = st.number_input(
                "Frases por grupo",
                min_value=2,
                max_value=20,
                value=st.session_state.get('frases_por_grupo', 4),
                step=1,
                key="frases_por_grupo"
            )
        with col_ag3:
            if st.button("🔄 Agrupar Ahora", use_container_width=True):
                if st.session_state.datos_edicion:
                    st.session_state.datos_edicion = agrupar_frases(
                        st.session_state.datos_edicion,
                        frases_por_grupo
                    )
                    grupos_count = len(set(item.get('grupo', 0) for item in st.session_state.datos_edicion))
                    st.success(f"✅ {len(st.session_state.datos_edicion)} frases agrupadas en {grupos_count} grupos")
                    st.rerun()
                else:
                    st.warning("⚠️ Primero analiza el audio")
        
        # Mostrar estadísticas de grupos
        if st.session_state.datos_edicion:
            grupos = set(item.get('grupo', 0) for item in st.session_state.datos_edicion)
            if len(grupos) > 1:
                st.info(f"📊 **{len(grupos)} grupos** | {len(st.session_state.datos_edicion)} frases totales")
            elif len(grupos) == 1:
                st.info(f"📊 **1 grupo** | {len(st.session_state.datos_edicion)} frases totales")
        
        st.subheader("🖼️ Imágenes")
        image_files = st.file_uploader(
            "Sube imágenes (en orden narrativo)",
            type=["jpg", "png", "jpeg", "webp"],
            accept_multiple_files=True
        )
        if image_files:
            st.success(f"✅ {len(image_files)} imágenes cargadas")
            # Guardar imágenes
            image_paths = []
            for i, img_file in enumerate(image_files):
                ext = os.path.splitext(img_file.name)[1]
                with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp_img:
                    tmp_img.write(img_file.getvalue())
                    image_paths.append(tmp_img.name)
            st.session_state.image_paths = image_paths
            
            # Asignar imágenes a los clips
            if st.session_state.datos_edicion:
                for i, data in enumerate(st.session_state.datos_edicion):
                    img_path = image_paths[i % len(image_paths)]
                    data['img'] = img_path
                st.success(f"✅ {len(st.session_state.datos_edicion)} clips asignados con imágenes")
            
            # Mostrar miniaturas
            cols = st.columns(3)
            for idx, img_file in enumerate(image_files[:6]):
                with cols[idx % 3]:
                    img = Image.open(img_file)
                    img.thumbnail((150, 150))
                    st.image(img, caption=f"#{idx+1}", use_container_width=True)
    
    # ====================================================
    # TAB 2: PORTADA
    # ====================================================
    with tab2:
        st.subheader("🎬 Configuración de Portada")
        st.caption("Agrega una imagen y texto de portada al inicio de tu video")
        
        col1, col2 = st.columns([2, 1])
        
        with col1:
            portada_img = st.file_uploader(
                "🖼️ Imagen de portada",
                type=["jpg", "png", "jpeg"],
                key="portada_uploader"
            )
            
            if portada_img:
                # Guardar imagen de portada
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
        
        with col2:
            portada_duracion = st.slider(
                "⏱️ Duración (segundos)",
                min_value=0.5,
                max_value=5.0,
                value=st.session_state.portada_duracion,
                step=0.5
            )
            st.session_state.portada_duracion = portada_duracion
            
            # Vista previa de la portada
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
        
        # Botón para activar/desactivar portada
        st.divider()
        if st.session_state.portada_imagen:
            if st.button("✅ Portada activada", use_container_width=True):
                st.success("La portada se agregará al inicio del video")
        else:
            st.warning("⚠️ Carga una imagen para activar la portada")
    
    # ====================================================
    # TAB 3: EDITAR SUBTÍTULOS
    # ====================================================
    with tab3:
        st.subheader("✏️ Editor de Subtítulos Manual")
        st.caption("Toca cualquier subtítulo para editarlo")
        
        if not st.session_state.datos_edicion:
            st.info("👆 Primero sube un audio en la pestaña 'Cargar Archivos'")
        else:
            # Mostrar subtítulos en forma de lista editable
            total = len(st.session_state.datos_edicion)
            
            # Mostrar estadísticas de grupos
            grupos = set(item.get('grupo', 0) for item in st.session_state.datos_edicion)
            col_info1, col_info2 = st.columns(2)
            with col_info1:
                st.info(f"📊 {len(grupos)} grupos de frases")
            with col_info2:
                st.info(f"📝 {total} frases totales")
            
            # Botón para aplicar cambios a todos
            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                if st.button("💾 Guardar Todos", use_container_width=True):
                    st.success(f"✅ {total} subtítulos actualizados")
                    st.rerun()
            
            with col_btn2:
                if st.button("🔄 Resetear a Originales", use_container_width=True):
                    st.warning("⚠️ Esto no se puede deshacer")
                    st.rerun()
            
            st.divider()
            
            # Mostrar cada subtítulo con su editor
            for idx, data in enumerate(st.session_state.datos_edicion):
                with st.container():
                    col1, col2, col3, col4 = st.columns([3, 1, 1, 1])
                    
                    with col1:
                        nuevo_texto = st.text_input(
                            f"📝 {idx+1}",
                            value=data['text'],
                            key=f"sub_{idx}",
                            label_visibility="collapsed"
                        )
                        if nuevo_texto != data['text']:
                            data['text'] = nuevo_texto
                            data['edited'] = True
                    
                    with col2:
                        grupo = data.get('grupo', '-')
                        st.caption(f"📊 G{grupo}")
                    
                    with col3:
                        st.caption(f"⏱️ {data['start']:.1f}s")
                    
                    with col4:
                        st.caption(f"→ {data['end']:.1f}s")
                    
                    # Mostrar miniatura de imagen si existe
                    if data.get('img') and os.path.exists(data['img']):
                        try:
                            img = Image.open(data['img'])
                            img.thumbnail((40, 40))
                            st.image(img, use_container_width=True)
                        except:
                            pass
                    
                    st.divider()
            
            edited_count = sum(1 for d in st.session_state.datos_edicion if d.get('edited', False))
            st.info(f"📊 {edited_count} de {total} subtítulos editados")
    
    # ====================================================
    # TAB 4: GENERAR VIDEO
    # ====================================================
    with tab4:
        st.subheader("🎥 Generar Video Final")
        
        # Mostrar resumen con grupos
        if st.session_state.datos_edicion:
            total = len(st.session_state.datos_edicion)
            edited = sum(1 for d in st.session_state.datos_edicion if d.get('edited', False))
            grupos = len(set(item.get('grupo', 0) for item in st.session_state.datos_edicion))
            
            col1, col2, col3, col4, col5 = st.columns(5)
            with col1:
                st.metric("📊 Clips", total)
            with col2:
                st.metric("✏️ Editados", edited)
            with col3:
                has_images = sum(1 for d in st.session_state.datos_edicion if d.get('img'))
                st.metric("🖼️ Con Imagen", has_images)
            with col4:
                st.metric("📂 Grupos", grupos)
            with col5:
                portada_status = "✅" if st.session_state.portada_imagen else "❌"
                st.metric("🎬 Portada", portada_status)
            
            # Info de portada
            if st.session_state.portada_imagen:
                st.info(f"🎬 Portada: '{st.session_state.portada_texto}' - {st.session_state.portada_duracion}s")
            
            st.divider()
            
            # Botón de generar
            if st.button("🚀 GENERAR VIDEO AHORA", type="primary", use_container_width=True):
                if not st.session_state.audio_path:
                    st.error("❌ No hay audio cargado")
                elif not st.session_state.datos_edicion:
                    st.error("❌ No hay datos para procesar")
                else:
                    # Verificar que todos tengan imagen
                    missing_images = [i for i, d in enumerate(st.session_state.datos_edicion) if not d.get('img')]
                    if missing_images:
                        st.warning(f"⚠️ {len(missing_images)} clips sin imagen. Usando imagen de respaldo.")
                    
                    with st.spinner("🎬 Generando video..."):
                        # Preparar info de portada
                        portada_info = None
                        if st.session_state.portada_imagen and os.path.exists(st.session_state.portada_imagen):
                            portada_info = {
                                'imagen': st.session_state.portada_imagen,
                                'texto': st.session_state.portada_texto,
                                'duracion': st.session_state.portada_duracion
                            }
                        
                        # Crear video con los datos editados y portada
                        video_final = crear_video(
                            st.session_state.datos_edicion,
                            st.session_state.audio_path,
                            mostrar_sub=mostrar_sub,
                            portada_info=portada_info
                        )
                        
                        if video_final:
                            # Guardar video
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
                            
                            # Mostrar video
                            st.success("✅ ¡Video generado exitosamente!")
                            
                            with open(output_path, "rb") as video_file:
                                video_bytes = video_file.read()
                                st.video(video_bytes)
                            
                            # Botón de descarga
                            st.download_button(
                                label="📥 DESCARGAR VIDEO",
                                data=video_bytes,
                                file_name=f"video_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4",
                                mime="video/mp4",
                                type="primary",
                                use_container_width=True
                            )
                            
                            # Limpiar
                            try:
                                os.unlink(output_path)
                            except:
                                pass
                        else:
                            st.error("❌ Error al generar el video")
        else:
            st.info("👆 Primero carga un audio en la pestaña 'Cargar Archivos'")

if __name__ == "__main__":
    main()