from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import requests
import os
import csv
from urllib.parse import unquote # Untuk merapikan nama file %20

# --- KONFIGURASI ---
DOWNLOAD_DIR = "hasil_pdf_asli_ojk2026"
CSV_LOG_FILE = "mapping_regulasi2026.csv"
MAX_HALAMAN = 57 
# -------------------

os.makedirs(DOWNLOAD_DIR, exist_ok=True)

if not os.path.exists(CSV_LOG_FILE):
    with open(CSV_LOG_FILE, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        writer.writerow(["Nomor Regulasi", "Judul Regulasi", "Nama File Di Folder", "URL Detail"])

def download_pdf(url, retries=3):
    """Mendownload file dengan retry mechanism dan unquote name"""
    # unquote mengubah 'SEOJK%2032.pdf' menjadi 'SEOJK 32.pdf'
    raw_name = url.split('/')[-1].split('?')[0]
    original_name = unquote(raw_name)
    
    path = os.path.join(DOWNLOAD_DIR, original_name)
    
    # Logika agar tidak menimpa jika nama sama
    base, ext = os.path.splitext(original_name)
    counter = 1
    while os.path.exists(path):
        original_name = f"{base}_{counter}{ext}"
        path = os.path.join(DOWNLOAD_DIR, original_name)
        counter += 1

    # Mencoba download dengan mekanisme Retry
    for i in range(retries):
        try:
            r = requests.get(url, timeout=30)
            r.raise_for_status() # Cek apakah download sukses (HTTP 200)
            with open(path, "wb") as f:
                f.write(r.content)
            print(f"   [OK] Simpan: {original_name}")
            return original_name
        except Exception as e:
            if i < retries - 1:
                print(f"   [Retrying] Gagal koneksi, mencoba lagi ({i+1}/{retries})...")
                time.sleep(5) # Jeda sebelum coba lagi
            else:
                print(f"   [Gagal] {url} setelah {retries} percobaan: {e}")
    return None

driver = webdriver.Chrome()
driver.get("https://ojk.go.id/id/regulasi/Default.aspx")

try:
    print("\n" + "="*60)
    print("SILAHKAN FILTER MANUAL, LALU TEKAN ENTER")
    print("="*60)
    input("TEKAN ENTER...")

    current_page = 1
    while current_page <= MAX_HALAMAN:
        print(f"\n>>> Memproses Halaman {current_page}")
        
        try:
            WebDriverWait(driver, 20).until(EC.presence_of_element_located((By.CLASS_NAME, "table-bordered")))
        except:
            print("Tabel tidak muncul. Selesai.")
            break

        rows = driver.find_elements(By.XPATH, "//table[contains(@class, 'table-bordered')]/tbody/tr")
        data_halaman = []
        for row in rows:
            try:
                nomor = row.find_element(By.XPATH, "./td[1]").text.strip()
                link_el = row.find_element(By.XPATH, "./td[2]//a[contains(@id, 'ListViewArticles')]")
                judul = link_el.text.strip()
                detail_url = link_el.get_attribute("href")
                data_halaman.append({"nomor": nomor, "judul": judul, "url": detail_url})
            except: continue

        for item in data_halaman:
            print(f"\nTarget: {item['nomor']}")
            driver.execute_script(f"window.open('{item['url']}', '_blank');")
            driver.switch_to.window(driver.window_handles[1])
            
            try:
                # Menambah durasi tunggu agar halaman detail benar-benar siap
                # Mencari link yang berakhiran .pdf atau mengandung kata 'Download'
                pdf_elements = WebDriverWait(driver, 15).until(
                    EC.presence_of_all_elements_located((By.XPATH, "//a[contains(@href, '.pdf') or contains(@class, 'pdf')]"))
                )
                
                for pdf in pdf_elements:
                    pdf_url = pdf.get_attribute("href")
                    # Abaikan jika bukan link download (misal link gambar/navigasi)
                    if ".pdf" in pdf_url.lower():
                        real_filename = download_pdf(pdf_url)
                        if real_filename:
                            with open(CSV_LOG_FILE, 'a', newline='', encoding='utf-8') as f:
                                csv.writer(f).writerow([item['nomor'], item['judul'], real_filename, item['url']])
            except:
                print(f"   [!] Link PDF tidak terdeteksi (Coba cek manual halaman detail).")
            
            driver.close()
            driver.switch_to.window(driver.window_handles[0])

        # Paginasi
        current_page += 1
        try:
            next_btn = driver.find_elements(By.XPATH, f"//a[text()='{current_page}']")
            if next_btn:
                driver.execute_script("arguments[0].click();", next_btn[0])
                time.sleep(7)
            else:
                arrow = driver.find_elements(By.XPATH, "//a[contains(@class, 'fa-arrow-right')] | //a[text()='...']")
                if arrow:
                    driver.execute_script("arguments[0].click();", arrow[-1])
                    time.sleep(7)
                else: break
        except: break
finally:
    driver.quit()
