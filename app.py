import streamlit as st
import pandas as pd
from langchain_ollama import OllamaLLM
import time

# ================= KONFIGURASI =================
MODEL_NAME = "qwen2.5:14b"

# File BI (Satu File Khusus)
FILE_BI = 'Laporan_Analisis_Sanksi_Final_Formatted.xlsx'

# Files OJK (Gabungan Tahun)
FILES_OJK = [
    'Hasil_Analisa_OJK_Final_2023.xlsx',
    'Hasil_Analisa_OJK_Final_2024.xlsx',
    'Hasil_Analisa_OJK_Final_2025.xlsx',
    'Hasil_Analisa_OJK_Final_2026.xlsx'
]
# ===============================================

# --- SETUP HALAMAN ---
st.set_page_config(page_title="Analisis Sanksi BI & OJK", page_icon="⚖️", layout="wide")
st.title("⚖️ Portal Analisis Sanksi Regulasi")
st.markdown("---")

# --- FUNGSI LOAD DATA (CACHED) ---

@st.cache_data
def load_data_bi():
    """Memuat data Peraturan BI dari Laporan Analisis"""
    try:
        # BI menggunakan sheet 'Analisis Sanksi' dan kolom 'Prediksi Risiko'
        df = pd.read_excel(FILE_BI, sheet_name='Analisis Sanksi', engine='openpyxl')
        df.columns = df.columns.str.strip()
        
        # Filter High Risk
        # Kolom di file ini: 'Prediksi Risiko'
        if 'Prediksi Risiko' in df.columns:
            df_high = df[df['Prediksi Risiko'].str.upper() == 'HIGH RISK'].copy()
            return df_high
        else:
            st.error(f"Kolom 'Prediksi Risiko' tidak ditemukan di file BI.")
            return pd.DataFrame()
    except Exception as e:
        st.error(f"Gagal memuat file BI: {e}")
        return pd.DataFrame()

@st.cache_data
def load_data_ojk():
    """Memuat dan menggabungkan data OJK (2023-2026)"""
    all_data = []
    for file in FILES_OJK:
        try:
            # OJK menggunakan sheet 'Detail Pasal' dan kolom 'Risk Level'
            df = pd.read_excel(file, sheet_name='Detail Pasal', engine='openpyxl')
            df['Sumber_File'] = file  # Menandai tahun asalnya
            all_data.append(df)
        except Exception as e:
            # Skip jika file tahun tertentu belum ada
            continue
    
    if not all_data:
        return pd.DataFrame()

    combined_df = pd.concat(all_data, ignore_index=True)
    combined_df.columns = combined_df.columns.str.strip()

    # Filter High Risk
    # Kolom di file ini: 'Risk Level'
    if 'Risk Level' in combined_df.columns:
        return combined_df[combined_df['Risk Level'] == 'HIGH RISK'].copy()
    else:
        st.error("Kolom 'Risk Level' tidak ditemukan di data OJK")
        return pd.DataFrame()

@st.cache_resource
def load_llm():
    return OllamaLLM(model=MODEL_NAME)

# --- LOAD RESOURCES ---
# Load data di awal agar cepat
with st.spinner("Memuat database regulasi..."):
    df_bi = load_data_bi()
    df_ojk = load_data_ojk()
    llm = load_llm()

# --- FUNGSI CHAT ENGINE PER TAB ---
def render_chat_tab(dataframe, label, chat_key, col_mapping):
    """
    Fungsi reusable untuk merender chat interface di setiap tab.
    
    dataframe: Dataframe yang digunakan (BI atau OJK)
    label: Nama Tab (misal: "BI" atau "OJK")
    chat_key: Kunci unik session state (agar chat tidak campur)
    col_mapping: Dictionary nama kolom {'text': ..., 'judul': ..., 'sanksi': ...}
    """
    
    st.header(f"Asisten Sanksi {label}")
    st.caption(f"Database {label}: {len(dataframe)} pasal High Risk terindeks.")

    # 1. Inisialisasi History Khusus Tab Ini
    if chat_key not in st.session_state:
        st.session_state[chat_key] = []

    # 2. Tampilkan History Chat
    for msg in st.session_state[chat_key]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # 3. Input User (Kunci unik per tab sangat penting di sini!)
    if prompt := st.chat_input(f"Tanya tentang sanksi {label}...", key=f"input_{chat_key}"):
        
        # Simpan pesan user ke history tab ini
        st.session_state[chat_key].append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # 4. Logika Pencarian (RAG)
        with st.chat_message("assistant"):
            message_placeholder = st.empty()
            
            # Cari di DataFrame
            keywords = prompt.lower().split()
            # Gunakan kolom teks yang sesuai mapping
            mask = dataframe[col_mapping['text']].str.contains('|'.join(keywords), case=False, na=False)
            results = dataframe[mask].head(3)

            full_response = ""
            
            if results.empty:
                full_response = f"Maaf, tidak ditemukan data sanksi berat terkait hal tersebut di regulasi {label}."
                message_placeholder.markdown(full_response)
            else:
                # Susun Konteks
                context_str = ""
                for _, row in results.iterrows():
                    context_str += (
                        f"\n--- REFERENSI ---\n"
                        f"Regulasi: {row[col_mapping['judul']]}\n"
                        f"Bunyi Ayat: {row[col_mapping['text']]}\n"
                        f"Jenis Sanksi: {row[col_mapping['sanksi']]}\n"
                    )
                
                # Prompt Engineering
                final_prompt = f"""
                Kamu adalah asisten ahli hukum. Gunakan referensi berikut dari peraturan {label}.
                Jelaskan sanksi PIDANA atau DENDA secara spesifik berdasarkan teks yang tersedia.
                
                Referensi:
                {context_str}
                
                Pertanyaan: {prompt}
                
                Jawaban:
                """

                # Streaming Response dari Qwen
                try:
                    raw_response = llm.invoke(final_prompt)
                    # Efek mengetik
                    for chunk in raw_response.split():
                        full_response += chunk + " "
                        time.sleep(0.05)
                        message_placeholder.markdown(full_response + "▌")
                    message_placeholder.markdown(full_response)
                except Exception as e:
                    full_response = f"Error model: {e}"
                    message_placeholder.error(full_response)
            
            # Simpan jawaban AI ke history tab ini
            st.session_state[chat_key].append({"role": "assistant", "content": full_response})


# --- UI TABS UTAMA ---
tab1, tab2 = st.tabs(["🏛️ Peraturan BI", "🏢 Peraturan OJK"])

# TAB 1: PERATURAN BI
with tab1:
    if not df_bi.empty:
        # Mapping nama kolom sesuai file BI
        mapping_bi = {
            'text': 'Bukti Kalimat Sanksi',
            'judul': 'Judul Asli',
            'sanksi': 'Jenis Sanksi'
        }
        render_chat_tab(df_bi, "BI", "chat_history_bi", mapping_bi)
        
        with st.expander("Lihat Data Mentah BI"):
            st.dataframe(df_bi[[mapping_bi['judul'], mapping_bi['text']]].head())
    else:
        st.warning("Data BI tidak ditemukan.")

# TAB 2: PERATURAN OJK
with tab2:
    if not df_ojk.empty:
        # Mapping nama kolom sesuai file OJK
        mapping_ojk = {
            'text': 'Isi Ayat/Pasal',
            'judul': 'Judul Regulasi',
            'sanksi': 'Jenis Sanksi'
        }
        render_chat_tab(df_ojk, "OJK", "chat_history_ojk", mapping_ojk)
        
        with st.expander("Lihat Data Mentah OJK"):
            st.dataframe(df_ojk[[mapping_ojk['judul'], mapping_ojk['text']]].head())
    else:
        st.warning("Data OJK tidak ditemukan.")