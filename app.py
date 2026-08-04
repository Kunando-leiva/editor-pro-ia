# app.py - Editor Pro para Streamlit (Versión Móvil)
import streamlit as st
import whisper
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

# Estilos personalizados
st.markdown("""
    <style>
    .main {
        background-color: #0e1117;
    }
    .stButton > button {
        width: 100%;
        background-color: #ff4b4b;
        color: white;
        font-weight: bold;
        border-radius: 10px;
        height: 50px;
    }
    .stButton > button:hover {
        background-color: #ff6b6b;
    }
    .success-box {
        background-color: #1e3a2a;
        padding: 20px;
        border-radius: 10px;
        border-left: 5px solid #00ff00;
    }
    .warning-box {
        background-color: #3a2a1e;
        padding: 20px;
        border-radius: 10px;
        border-left: 5px solid #ffa500;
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

def aplicar_subtitulos(imagen_pil, texto, font_size=35, y_offset=1050, stroke_width=4):
    """Aplica subtítulos a una imagen"""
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
    
    # Sombra negra
    draw.text((center_x, text_y), wrapped_text, font=font, fill="black",
             anchor="mm", align="center", stroke_width=stroke_width, stroke_fill="black")
    # Texto blanco
    draw.text((center_x, text_y), wrapped_text, font=font, fill="white",
             anchor="mm", align="center", stroke_width=stroke_width//2, stroke_fill="black")
    
    return imagen_pil

@st.cache_resource
def cargar_modelo_whisper():
    """Carga el modelo de Whisper (cacheado)"""
    with st.spinner("🔄 Cargando modelo Whisper (puede tomar unos minutos la primera vez)..."):
        return whisper.load_model("base")

def crear_video(datos_edicion, audio_path, mostrar_sub=True):
    """Crea el video final"""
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
    st.title("🎬 Editor Pro - IA Generativa")
    st.markdown("### Crea videos automáticos desde tu celular 📱")
    
    with st.sidebar:
        st.header("📋 Instrucciones")
        st.markdown("""
        1. 📝 **Pega el texto** original
        2. 🎵 **Sube el audio** (MP3/WAV)
        3. 🖼️ **Sube las imágenes**
        4. 🚀 Haz clic en **"GENERAR VIDEO"**
        """)
        
        st.divider()
        
        palabras_por_linea = st.slider(
            "📝 Palabras por línea",
            min_value=2,
            max_value=10,
            value=5
        )
        
        mostrar_sub = st.toggle(
            "📝 Mostrar subtítulos",
            value=True
        )
    
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.subheader("📝 Texto Original")
        texto_original = st.text_area(
            "Pega el texto CORRECTO de tu narrativa:",
            height=100,
            placeholder="Ej: 'Había una vez un valiente caballero que...'"
        )
        
        st.subheader("🎵 Audio")
        audio_file = st.file_uploader(
            "Sube tu audio (MP3/WAV)",
            type=["mp3", "wav"]
        )
        
        if audio_file:
            st.audio(audio_file, format="audio/mp3")
    
    with col2:
        st.subheader("🖼️ Imágenes")
        image_files = st.file_uploader(
            "Sube imágenes (en orden narrativo)",
            type=["jpg", "png", "jpeg", "webp"],
            accept_multiple_files=True
        )
        
        if image_files:
            st.success(f"✅ {len(image_files)} imágenes cargadas")
            cols = st.columns(3)
            for idx, img_file in enumerate(image_files[:6]):
                with cols[idx % 3]:
                    img = Image.open(img_file)
                    img.thumbnail((100, 100))
                    st.image(img, caption=f"#{idx+1}", use_container_width=True)
    
    st.divider()
    
    if st.button("🚀 GENERAR VIDEO", type="primary"):
        if not texto_original:
            st.warning("⚠️ Por favor, pega el texto original")
            return
        
        if not audio_file:
            st.warning("⚠️ Por favor, sube un audio")
            return
        
        if not image_files:
            st.warning("⚠️ Por favor, sube al menos una imagen")
            return
        
        try:
            with st.spinner("📁 Preparando archivos..."):
                with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as tmp_audio:
                    tmp_audio.write(audio_file.getvalue())
                    audio_path = tmp_audio.name
                
                image_paths = []
                for i, img_file in enumerate(image_files):
                    ext = os.path.splitext(img_file.name)[1]
                    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp_img:
                        tmp_img.write(img_file.getvalue())
                        image_paths.append(tmp_img.name)
            
            modelo = cargar_modelo_whisper()
            
            with st.spinner("🎙️ Analizando audio con Whisper..."):
                result = modelo.transcribe(audio_path)
            
            datos_edicion = []
            img_index = 0
            
            for segment in result['segments']:
                frases = dividir_texto_en_frases(segment['text'].strip(), palabras_por_linea)
                tiempo_por_frase = (segment['end'] - segment['start']) / len(frases) if frases else 0
                
                for i, frase in enumerate(frases):
                    img_path = image_paths[img_index % len(image_paths)]
                    datos_edicion.append({
                        'text': frase,
                        'start': segment['start'] + (i * tiempo_por_frase),
                        'end': segment['start'] + ((i + 1) * tiempo_por_frase),
                        'img': img_path,
                        'font_size': 35,
                        'y_offset': 1050
                    })
                    img_index += 1
            
            st.info(f"📊 {len(datos_edicion)} clips generados")
            
            video_final = crear_video(
                datos_edicion,
                audio_path,
                mostrar_sub=mostrar_sub
            )
            
            if video_final is None:
                st.error("❌ Error al crear el video")
                return
            
            with st.spinner("💾 Guardando video..."):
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
                type="primary"
            )
            
            with st.expander("📊 Resumen del proceso"):
                st.write(f"**Total clips:** {len(datos_edicion)}")
                st.write(f"**Imágenes usadas:** {len(image_files)}")
                st.write(f"**Subtítulos:** {'Activados' if mostrar_sub else 'Desactivados'}")
            
            try:
                os.unlink(audio_path)
                for path in image_paths:
                    os.unlink(path)
                os.unlink(output_path)
            except:
                pass
            
        except Exception as e:
            st.error(f"❌ Error: {str(e)}")
            import traceback
            st.code(traceback.format_exc())

if __name__ == "__main__":
    main()