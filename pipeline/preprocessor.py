# pipeline/preprocessor.py

import cv2
import numpy as np

def deskew(image):
    """Meluruskan gambar yang miring."""
    # Ubah ke grayscale dulu
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    
    # Balik warna (teks jadi putih, background hitam)
    gray = cv2.bitwise_not(gray)
    
    # Deteksi koordinat piksel yang bukan background
    coords = np.column_stack(np.where(gray > 0))
    
    # Hitung sudut kemiringan
    angle = cv2.minAreaRect(coords)[-1]
    
    # Koreksi sudut
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle
    
    # Putar gambar sesuai koreksi sudut
    (h, w) = image.shape[:2]
    center = (w // 2, h // 2)
    M = cv2.getRotationMatrix2D(center, angle, 1.0)
    rotated = cv2.warpAffine(
        image, M, (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE
    )
    return rotated

def denoise(image):
    """Membersihkan noise pada gambar."""
    return cv2.fastNlMeansDenoisingColored(
        image,
        None,
        h=10,           # kekuatan filter luminance
        hColor=10,      # kekuatan filter warna
        templateWindowSize=7,
        searchWindowSize=21
    )

def enhance_contrast(image):
    """Meningkatkan kontras gambar supaya teks lebih jelas."""
    # Ubah ke LAB color space
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    
    # CLAHE = otomatis perbaiki kontras per area
    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
    l = clahe.apply(l)
    
    # Gabungkan kembali
    lab = cv2.merge((l, a, b))
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)

def preprocess(image):
    """
    Fungsi utama: jalankan semua preprocessing secara berurutan.
    Panggil fungsi ini sebelum gambar dimasukkan ke PaddleOCR.
    """
    image = deskew(image)
    image = denoise(image)
    image = enhance_contrast(image)
    return image