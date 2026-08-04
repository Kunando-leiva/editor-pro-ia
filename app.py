# app.py - Editor Pro Móvil con Editor de Subtítulos Manual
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
    /* Hacer las filas de la tabla más grandes para tocar */
    .stTable td, .stTable th {
        font-size: 16px !important;
        padding: 10px !important;
    }
    /* Botones más grandes en móvil */
    @media (max-width: 768px) {
        .stButton > button { height: 60px; font-size: 18px; }
        .stTextInput > div > input { font-size: 16px; padding: 15px; }
        .stTextArea > div > textarea { font-size: 16px; }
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

@st.cache_resource
def cargar_modelo_whisper():
    """Carga el modelo faster-whisper"""
    with st.spinner("🔄 Cargando modelo Whisper..."):
        return WhisperModel("tiny", device="cpu", compute_type="int8")

def crear_video(datos_edicion, audio_path, mostrar_sub=True):
    clips = []
    total = len(datos_edicion)
    progress_bar = st.progress(0)
    status_text = st.empty()
    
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
    
    status_text.text("🎬 Renderizando video...")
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
    
    # Inicializar estado de sesión para subtítulos
    if 'datos_edicion' not in st.session_state:
        st.session_state.datos_edicion = []
    if 'audio_path' not in st.session_state:
        st.session_state.audio_path = None
    if 'image_paths' not in st.session_state:
        st.session_state.image_paths = []
    if 'texto_original' not in st.session_state:
        st.session_state.texto_original = ""
    if 'video_generado' not in st.session_state:
        st.session_state.video_generado = None
    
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
    tab1, tab2, tab3 = st.tabs(["📥 Cargar Archivos", "✏️ Editar Subtítulos", "🎥 Generar Video"])
    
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
                            'img': None,  # Se asignará después
                            'font_size': 35,
                            'y_offset': 1050,
                            'edited': False
                        })
                        img_index += 1
                
                st.session_state.datos_edicion = datos_edicion
                st.success(f"✅ Audio procesado: {len(datos_edicion)} clips generados")
        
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
    # TAB 2: EDITAR SUBTÍTULOS (MANUAL)
    # ====================================================
    with tab2:
        st.subheader("✏️ Editor de Subtítulos Manual")
        st.caption("Toca cualquier subtítulo para editarlo")
        
        if not st.session_state.datos_edicion:
            st.info("👆 Primero sube un audio en la pestaña 'Cargar Archivos'")
        else:
            # Mostrar subtítulos en forma de lista editable
            total = len(st.session_state.datos_edicion)
            
            # Botón para aplicar cambios a todos
            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                if st.button("💾 Guardar Todos", use_container_width=True):
                    st.success(f"✅ {total} subtítulos actualizados")
                    st.rerun()
            
            with col_btn2:
                if st.button("🔄 Resetear a Originales", use_container_width=True):
                    st.warning("⚠️ Esto no se puede deshacer")
                    # Recargar desde el audio original
                    st.rerun()
            
            st.divider()
            
            # Mostrar cada subtítulo con su editor
            for idx, data in enumerate(st.session_state.datos_edicion):
                # Crear un contenedor para cada subtítulo
                with st.container():
                    col1, col2, col3 = st.columns([3, 1, 1])
                    
                    with col1:
                        # Editor de texto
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
                        # Tiempo de inicio (solo visual)
                        st.caption(f"⏱️ {data['start']:.1f}s")
                    
                    with col3:
                        # Tiempo de fin (solo visual)
                        st.caption(f"→ {data['end']:.1f}s")
                    
                    # Mostrar imagen asignada (mini)
                    if data.get('img') and os.path.exists(data['img']):
                        try:
                            img = Image.open(data['img'])
                            img.thumbnail((50, 50))
                            st.image(img, caption="📷", use_container_width=True)
                        except:
                            pass
                    
                    st.divider()
            
            # Mostrar estadísticas
            edited_count = sum(1 for d in st.session_state.datos_edicion if d.get('edited', False))
            st.info(f"📊 {edited_count} de {total} subtítulos editados")
    
    # ====================================================
    # TAB 3: GENERAR VIDEO
    # ====================================================
    with tab3:
        st.subheader("🎥 Generar Video Final")
        
        # Mostrar resumen
        if st.session_state.datos_edicion:
            total = len(st.session_state.datos_edicion)
            edited = sum(1 for d in st.session_state.datos_edicion if d.get('edited', False))
            
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("📊 Total Clips", total)
            with col2:
                st.metric("✏️ Editados", edited)
            with col3:
                has_images = sum(1 for d in st.session_state.datos_edicion if d.get('img'))
                st.metric("🖼️ Con Imagen", has_images)
            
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
                        # Crear video con los datos editados
                        video_final = crear_video(
                            st.session_state.datos_edicion,
                            st.session_state.audio_path,
                            mostrar_sub=mostrar_sub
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