# utils/sipw_automation.py

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time

class SIPWAutomation:
    """
    Kelas untuk mengotomasi pengisian data ke sistem SIPW.
    CATATAN: URL dan selector elemen perlu disesuaikan
    dengan sistem SIPW BPS yang sebenarnya.
    """

    def __init__(self, sipw_url: str, username: str, password: str):
        self.sipw_url = sipw_url
        self.username = username
        self.password = password
        self.driver = None

    def start_browser(self):
        """Membuka browser Chrome secara otomatis."""
        options = webdriver.ChromeOptions()
        # Hapus tanda pagar di bawah jika ingin browser tidak terlihat
        # options.add_argument('--headless')
        self.driver = webdriver.Chrome(options=options)
        self.driver.maximize_window()

    def login(self):
        """Login ke sistem SIPW."""
        self.driver.get(self.sipw_url)
        wait = WebDriverWait(self.driver, 10)
        
        # Isi username dan password
        # Sesuaikan selector 'id' dengan elemen form login SIPW
        wait.until(EC.presence_of_element_located((By.ID, 'username')))
        self.driver.find_element(By.ID, 'username').send_keys(self.username)
        self.driver.find_element(By.ID, 'password').send_keys(self.password)
        self.driver.find_element(By.ID, 'btn-login').click()
        time.sleep(2)

    def fill_row(self, row: dict):
        """
        Mengisi satu baris data ke form SIPW.
        Sesuaikan selector dengan form SIPW yang sebenarnya.
        """
        wait = WebDriverWait(self.driver, 10)
        
        # Contoh pengisian field Kode SLS
        field_kode = wait.until(
            EC.presence_of_element_located((By.NAME, 'kode_sls'))
        )
        field_kode.clear()
        field_kode.send_keys(row.get('kode_sls', ''))
        
        # Tambahkan field lainnya dengan pola yang sama
        # field_nama = self.driver.find_element(By.NAME, 'nama_sls')
        # field_nama.send_keys(row.get('nama_sls', ''))

    def fill_all(self, data: list):
        """Mengisi semua baris data dari hasil OCR."""
        self.start_browser()
        self.login()
        for row in data:
            self.fill_row(row)
        print("Pengisian selesai!")

    def close(self):
        """Menutup browser."""
        if self.driver:
            self.driver.quit()