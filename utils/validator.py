# utils/validator.py

def validate_row(row: dict) -> dict:
    """
    Validasi satu baris data hasil OCR.
    
    Parameter row adalah dictionary dengan key nama kolom.
    Fungsi ini mengembalikan dictionary yang sama
    dengan tambahan key 'errors' berisi list pesan error.
    """
    errors = []

    def safe_int(value):
        """Konversi nilai ke integer, kembalikan 0 jika gagal."""
        try:
            return int(str(value).strip().replace(',', ''))
        except (ValueError, TypeError):
            return 0

    # Ambil nilai dari masing-masing kolom
    btt   = safe_int(row.get('bangunan_tempat_tinggal', 0))
    bttk  = safe_int(row.get('bangunan_tempat_tinggal_kosong', 0))
    bku   = safe_int(row.get('bangunan_khusus', 0))
    bbtt  = safe_int(row.get('bangunan_bukan_tempat_tinggal', 0))
    total = safe_int(row.get('total_muatan', 0))

    # Cek apakah total konsisten
    expected_total = btt + bttk + bku + bbtt
    if total != 0 and expected_total != 0:
        if total != expected_total:
            errors.append(
                f"Total Muatan tidak sesuai: "
                f"terdeteksi {total}, "
                f"seharusnya {expected_total} "
                f"({btt}+{bttk}+{bku}+{bbtt})"
            )

    # Cek apakah ada nilai negatif
    for col_name, val in [
        ('BTT', btt), ('BTTK', bttk),
        ('BKU', bku), ('BBTT', bbtt), ('Total', total)
    ]:
        if val < 0:
            errors.append(f"Nilai {col_name} tidak boleh negatif: {val}")

    row['errors'] = errors
    row['is_valid'] = len(errors) == 0
    return row


def validate_table(data: list) -> list:
    """
    Validasi seluruh tabel (list of dict).
    Kembalikan tabel yang sudah ditambahkan info validasi.
    """
    return [validate_row(row) for row in data]