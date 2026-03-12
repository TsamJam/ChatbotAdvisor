
import pandas as pd
import pdfplumber
import re
import os

# ================= KONFIGURASI =================
CSV_FILE = 'mapping_regulasi2026.csv'
FOLDER_PDF = r"C:/Users/abdil/Downloads/banktest/hasil_pdf_asli_ojk2026" 
OUTPUT_NAME = "Hasil_Analisa_OJK_Final_2026.xlsx"

# ===============================================
def analyze_risk_comprehensive(text_lower):
    """
    Logika dengan Filter Pengecualian:
    1. Cek apakah ada kata kunci HIGH RISK.
    2. Jika ada, cek apakah kata tersebut berada dalam konteks 'Persyaratan' (Exclusion).
    """
    found_keywords = []
    final_risk = "LOW RISK"

    # 1. Pattern untuk HIGH RISK (Hukuman Nyata)
    high_patterns = [
        r"dipidana", 
        r"pidana\s+denda", 
        r"denda\s+paling\s+banyak",
        r"sanksi\s+administratif\s+berupa\s+denda"
    ]

    # 2. Pattern untuk PENGECUALIAN (Konteks Persyaratan/History)
    # Jika kata-kata ini ada, maka 'pidana' di situ kemungkinan besar bukan sanksi baru.
    exclusion_patterns = [
        r"tidak\s+pernah\s+dihukum", 
        r"surat\s+pernyataan", 
        r"persyaratan\s+administratif",
        r"persyaratan\s+calon",
        r"syarat\s+menjadi"
    ]

    # Cek apakah ada konteks pengecualian di seluruh teks pasal tersebut
    is_exclusion = any(re.search(p, text_lower) for p in exclusion_patterns)

    if not is_exclusion:
        # Jika BUKAN pengecualian, baru kita cari sanksi HIGH RISK
        is_high = False
        for pattern in high_patterns:
            match = re.search(pattern, text_lower)
            if match:
                found_keywords.append(match.group(0))
                is_high = True
        
        if is_high:
            final_risk = "HIGH RISK"

    # Jika ada pengecualian, atau tidak ketemu pattern High, otomatis LOW RISK
    keywords_str = ", ".join(sorted(list(set(found_keywords)))) if found_keywords else "-"
    return final_risk, keywords_str

def extract_pasal_risk(pdf_path):
    """Ekstraksi teks per pasal dari PDF"""
    pasal_pattern = re.compile(r"^\s*Pasal\s+(\d+)", re.IGNORECASE)
    bab_pattern = re.compile(r"^\s*BAB\s+[IVXLCDM]+", re.IGNORECASE)
    stop_pattern = re.compile(r"^\s*PENJELASAN\s*(ATAS)?.*$", re.IGNORECASE)

    extracted_list = []
    current_bab = "-"
    current_pasal_num = None
    current_content = []

    try:
        with pdfplumber.open(pdf_path) as pdf:
            # Gabungkan teks semua halaman
            full_text = "\n".join([p.extract_text(x_tolerance=1) or "" for p in pdf.pages])
        
        for line in full_text.split('\n'):
            clean_line = line.strip()
            if not clean_line or stop_pattern.match(clean_line): continue

            # Deteksi BAB
            if bab_pattern.match(clean_line):
                if current_pasal_num:
                    save_pasal_data(extracted_list, current_bab, current_pasal_num, current_content)
                current_bab = clean_line
                current_pasal_num = None
                continue

            # Deteksi Pasal
            pasal_match = pasal_pattern.match(clean_line)
            if pasal_match and (len(clean_line) < 30 or "Pasal" in clean_line):
                if current_pasal_num:
                    save_pasal_data(extracted_list, current_bab, current_pasal_num, current_content)
                current_pasal_num = pasal_match.group(1)
                current_content = [clean_line[pasal_match.end():].strip()]
            elif current_pasal_num:
                # Abaikan footer website OJK
                if "jdih.ojk" not in clean_line.lower():
                    current_content.append(clean_line)

        # Simpan pasal terakhir
        if current_pasal_num:
            save_pasal_data(extracted_list, current_bab, current_pasal_num, current_content)
            
    except Exception as e:
        print(f"Error pada file {os.path.basename(pdf_path)}: {e}")
        
    return extracted_list

def save_pasal_data(data_list, bab, pasal_num, content_list):
    text = " ".join(content_list)
    risk, keys = analyze_risk_comprehensive(text.lower())
    data_list.append({
        "BAB": bab,
        "Pasal": f"Pasal {pasal_num}",
        "Risk Level": risk,
        "Jenis Sanksi": keys,
        "Isi Ayat/Pasal": text
    })

def calculate_file_conclusion(detail_list, filename, judul):
    """Logika: 1 saja Pasal HIGH -> File Jadi HIGH RISK"""
    if not detail_list:
        return {"Nama File": filename, "Judul": judul, "Kesimpulan Risk": "KOSONG", "Jml High": 0, "Jml Low": 0}

    high_count = len([x for x in detail_list if x['Risk Level'] == "HIGH RISK"])
    low_count = len([x for x in detail_list if x['Risk Level'] == "LOW RISK"])

    # Penentuan Akhir: Mutlak jika ada HIGH
    conclusion = "HIGH RISK" if high_count > 0 else "LOW RISK"

    return {
        "Nama File": filename, 
        "Judul Regulasi": judul, 
        "Kesimpulan Risk": conclusion, 
        "Jumlah Pasal High": high_count,
        "Jumlah Pasal Low": low_count
    }

def process_all_files():
    print("Memulai Analisis Regulasi OJK...")
    try:
        df_map = pd.read_csv(CSV_FILE)
    except Exception as e:
        print(f"Gagal membuka CSV: {e}")
        return

    detail_results, summary_results = [], []

    for _, row in df_map.iterrows():
        fname, judul = row['Nama File Di Folder'], row['Judul Regulasi']
        fpath = os.path.join(FOLDER_PDF, fname)

        if os.path.exists(fpath):
            print(f"Sedang Memproses: {fname}...", end=" ")
            pdf_data = extract_pasal_risk(fpath)
            
            for item in pdf_data:
                item.update({"Nama File": fname, "Judul Regulasi": judul})
                detail_results.append(item)
            
            summary = calculate_file_conclusion(pdf_data, fname, judul)
            summary_results.append(summary)
            print(f"[{summary['Kesimpulan Risk']}]")
        else:
            print(f"Skip: {fname} (File tidak ditemukan)")

    if summary_results:
        df_summary = pd.DataFrame(summary_results)
        # Sortir agar High Risk muncul paling atas
        df_summary = df_summary.sort_values('Kesimpulan Risk', ascending=True) 

        with pd.ExcelWriter(OUTPUT_NAME, engine='openpyxl') as writer:
            df_summary.to_excel(writer, sheet_name='Summary', index=False)
            pd.DataFrame(detail_results).to_excel(writer, sheet_name='Detail Pasal', index=False)
        print(f"\nSelesai! File tersimpan di: {OUTPUT_NAME}")

if __name__ == "__main__":
    process_all_files()