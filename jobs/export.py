import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter, range_boundaries
from datetime import datetime


class Export_Job:
    @staticmethod
    def apply_border_to_merged_range(ws, cell_range, border_style):
    # Mengambil koordinat angka dari rentang (misal 'A1:M3')
        min_col, min_row, max_col, max_row = range_boundaries(cell_range)
        for row in range(min_row, max_row + 1):
            for col in range(min_col, max_col + 1):
                ws.cell(row, col).border = border_style
    @staticmethod
    def export_excel(pembelian_list, file_path, judul_laporan, start_date, end_date):
        print(f"[DEBUG] Total records: {len(pembelian_list)}")
        if pembelian_list:
            print(f"[DEBUG] Sample record: {pembelian_list[0]}")

        rows = []
        for p in pembelian_list:
            grade_info = p.get('Grade') or {}
            anggota_info = p.get('Anggota') or {}
            pot = p.get('Potongan') or {}
            if isinstance(pot, list):
                pot = pot[0] if pot else {}

            rows.append({
                'kelompok_pos': anggota_info.get('kelompok_pos') or 'TANPA KELOMPOK',
                'desa': anggota_info.get('desa_anggota') or '-',
                'no_kartu': anggota_info.get('no_kartu') or '-',
                'nama': anggota_info.get('nama') or '-',
                'kw': grade_info.get('nama_grade') or '-',
                'jumlah_susu': p.get('jumlah_susu') or 0,
                'jumlah_rp': p.get('total_harga_kotor') or 0,
                'sp': pot.get('simpan_pinjam') or 0,
                'ksapi': pot.get('kredit_sapi') or 0,
                'wsd': pot.get('waserda') or 0,
                's_wjb': 0,
                'transp': pot.get('transportasi') or 0,
                'diterima': p.get('total_bayar') or 0,
            })

        print(f"[DEBUG] Total rows setelah mapping: {len(rows)}")

        if not rows:
            print("[WARNING] Tidak ada data untuk di-export!")
            wb = Workbook()
            ws = wb.active
            ws['A1'] = 'Tidak ada data pada periode ini.'
            wb.save(file_path)
            return

        df_master = pd.DataFrame(rows)

        # Format periode
        clean_start = start_date.split('T')[0] if 'T' in start_date else start_date[:10]
        clean_end = end_date.split('T')[0] if 'T' in end_date else end_date[:10]
        try:
            dt_start = datetime.strptime(clean_start, '%Y-%m-%d').strftime('%d/%m/%Y')
            dt_end = datetime.strptime(clean_end, '%Y-%m-%d').strftime('%d/%m/%Y')
            periode_str = f"{dt_start}-{dt_end}"
        except Exception:
            periode_str = f"{clean_start} - {clean_end}"

        judul_str = judul_laporan.upper() if judul_laporan else 'REKAPAN PEMBAYARAN SUSU'

        wb = Workbook()
        # Gunakan satu sheet saja
        ws = wb.active
        ws.title = 'Laporan'

        thin = Side(style='thin')
        border_all = Border(left=thin, right=thin, top=thin, bottom=thin)
        header_bg = 'DDDDDD'

        def style_cell(cell, bold=False, center=False, bg_color=None, num_format=None, wrap=False, border=True):
            cell.font = Font(name='Arial', bold=bold, size=10)
            if center:
                cell.alignment = Alignment(horizontal='center', vertical='center', wrap_text=wrap)
            else:
                cell.alignment = Alignment(vertical='center', wrap_text=wrap)
            if bg_color:
                cell.fill = PatternFill('solid', start_color=bg_color, end_color=bg_color)
            if num_format:
                cell.number_format = num_format
            if border:
                cell.border = border_all

        # ── JUDUL KOPERASI (sekali saja di paling atas) ──
        ws.merge_cells('A1:M1')
        c = ws['A1']
        c.value = 'KOPERASI SUSU NUSANTARA'
        c.font = Font(name='Arial', bold=True, size=12)
        c.alignment = Alignment(horizontal='center', vertical='center')

        ws.merge_cells('A2:M2')
        c = ws['A2']
        c.value = judul_str
        c.font = Font(name='Arial', bold=True, size=12)
        c.alignment = Alignment(horizontal='center', vertical='center')

        # Loop kelompok mulai dari baris 4 (baris 3 kosong)
        current_row = 5

        def write_kelompok_header(ws, start_row, kelompok, desa_val, periode_str):
            """Tulis info kelompok + header tabel. Return baris data pertama."""

            # ── INFO KELOMPOK ──
            ws[f'A{start_row}'] = f'KELOMPOK POS : {kelompok}'
            ws[f'F{start_row}'] = f'DESA: {desa_val}'
            ws[f'I{start_row}'] = f'PERIODE: {periode_str}'

            for col in ['A', 'F', 'I']:
                ws[f'{col}{start_row}'].font = Font(name='Arial', bold=True, size=10)

            # ── HEADER TABEL (3 baris: row+1, row+2, row+3) ──
            h1 = start_row + 1
            h2 = start_row + 2
            h3 = start_row + 3

            merge_headers = [
                (f'A{h1}', f'A{h3}', 'NO.'),
                (f'B{h1}', f'B{h3}', 'NO.KARTU'),
                (f'C{h1}', f'C{h3}', 'N A M A'),
                (f'D{h1}', f'D{h3}', 'BYK SUSU\n(LITER)'),
                (f'E{h1}', f'E{h3}', 'KW.'),
                (f'F{h1}', f'F{h3}', 'JUMLAH\n(RP)'),
                (f'G{h1}', f'K{h1}', 'P O T O N G A N'),
                (f'L{h1}', f'L{h3}', 'DITERIMA\n(RP)'),
                (f'M{h1}', f'M{h3}', 'TTD.'),
            ]
            # for start_cell, end_cell, text in merge_headers:
            #     if start_cell == end_cell:
            #         c = ws[start_cell]
            #         c.value = text
            #         style_cell(c, bold=True, center=True, bg_color=header_bg, wrap=True)
            #     else:
            #         ws.merge_cells(f'{start_cell}:{end_cell}')
            #         c = ws[start_cell]
            #         c.value = text
            #         style_cell(c, bold=True, center=True, bg_color=header_bg, wrap=True)
            # CONTOH PERUBAHAN DI DALAM write_kelompok_header:
            for start_cell, end_cell, text in merge_headers:
                ws.merge_cells(f'{start_cell}:{end_cell}')
                c = ws[start_cell]
                c.value = text
                style_cell(c, bold=True, center=True, bg_color=header_bg, wrap=True)
                Export_Job.apply_border_to_merged_range(ws, f'{start_cell}:{end_cell}', border_all)

            # Sub-header POTONGAN
            sub_pot = [('G', 'S.P'), ('H', 'K.SAPI'), ('I', 'WSD'), ('J', 'S.WJB'), ('K', 'TRANSP.')]
            for col_letter, label in sub_pot:
                ws.merge_cells(f'{col_letter}{h2}:{col_letter}{h3}')
                c = ws[f'{col_letter}{h2}']
                c.value = label
                style_cell(c, bold=True, center=True, bg_color=header_bg, wrap=True)
                Export_Job.apply_border_to_merged_range(ws, f'{col_letter}{h2}:{col_letter}{h3}', border_all)

            ws.row_dimensions[h1].height = 20
            ws.row_dimensions[h2].height = 20
            ws.row_dimensions[h3].height = 20

            # Baris data pertama = start_row + 4
            return start_row + 4

        # ── LEBAR KOLOM (set sekali) ──
        col_widths = {1: 5, 2: 13, 3: 26, 4: 12, 5: 6, 6: 14,
                      7: 10, 8: 10, 9: 10, 10: 10, 11: 10, 12: 14, 13: 6}
        for col_idx, width in col_widths.items():
            ws.column_dimensions[get_column_letter(col_idx)].width = width

        # ── TRACKING UNTUK GRAND TOTAL ──
        grand_total = {
            'jumlah_susu': 0, 'jumlah_rp': 0, 'sp': 0, 'ksapi': 0,
            'wsd': 0, 's_wjb': 0, 'transp': 0, 'diterima': 0
        }

        # Nomor urut berlanjut antar kelompok
        global_no = 0

        kelompok_groups = list(df_master.groupby('kelompok_pos'))
        total_kelompok = len(kelompok_groups)
        subtotal_rows = []

        for idx, (kelompok, data_kelompok) in enumerate(kelompok_groups):
            desa_val = data_kelompok['desa'].iloc[0] if not data_kelompok.empty else '-'

            # Tulis header kelompok (tanpa judul koperasi)
            data_start_row = write_kelompok_header(
                ws, current_row, kelompok, desa_val, periode_str
            )

            curr_row = data_start_row

            for _, row in data_kelompok.iterrows():
                global_no += 1
                ws.cell(curr_row, 1, global_no)
                ws.cell(curr_row, 2, row['no_kartu'])
                ws.cell(curr_row, 3, row['nama'])
                ws.cell(curr_row, 4, row['jumlah_susu'])
                ws.cell(curr_row, 5, row['kw'])
                ws.cell(curr_row, 6, row['jumlah_rp'])
                ws.cell(curr_row, 7, row['sp'])
                ws.cell(curr_row, 8, row['ksapi'])
                ws.cell(curr_row, 9, row['wsd'])
                ws.cell(curr_row, 10, row['s_wjb'])
                ws.cell(curr_row, 11, row['transp'])
                ws.cell(curr_row, 12, row['diterima'])
                ws.cell(curr_row, 13, '')  # TTD dikosongkan

                for col in range(1, 14):
                    c = ws.cell(curr_row, col)
                    c.font = Font(name='Arial', size=10)
                    c.border = border_all
                    if col in (4, 6, 7, 8, 9, 10, 11, 12):
                        c.number_format = '#,##0'
                        c.alignment = Alignment(horizontal='right', vertical='center')
                    elif col in (1, 5, 13):
                        c.alignment = Alignment(horizontal='center', vertical='center')
                    else:
                        c.alignment = Alignment(vertical='center')

                # Akumulasi grand total
                grand_total['jumlah_susu'] += row['jumlah_susu']
                grand_total['jumlah_rp'] += row['jumlah_rp']
                grand_total['sp'] += row['sp']
                grand_total['ksapi'] += row['ksapi']
                grand_total['wsd'] += row['wsd']
                grand_total['s_wjb'] += row['s_wjb']
                grand_total['transp'] += row['transp']
                grand_total['diterima'] += row['diterima']

                curr_row += 1

            # ── SUB TOTAL baris kelompok ──
            subtotal_row = curr_row
            subtotal_rows.append(subtotal_row)

            ws.merge_cells(f'A{subtotal_row}:C{subtotal_row}')
            c = ws[f'A{subtotal_row}']
            c.value = 'SUB TOTAL'
            style_cell(c, bold=True, center=True, bg_color=header_bg)
            Export_Job.apply_border_to_merged_range(ws, f'A{subtotal_row}:C{subtotal_row}', border_all)

            total_cols = {4: 'D', 6: 'F', 7: 'G', 8: 'H', 9: 'I', 10: 'J', 11: 'K', 12: 'L'}
            for col_idx, col_letter in total_cols.items():
                c = ws.cell(subtotal_row, col_idx)
                c.value = f'=SUM({col_letter}{data_start_row}:{col_letter}{subtotal_row - 1})'
                style_cell(c, bold=True, bg_color='F5F5F5')
                c.number_format = '#,##0'
                c.alignment = Alignment(horizontal='right', vertical='center')

            for col_idx in (5, 13):
                style_cell(ws.cell(subtotal_row, col_idx), bg_color='F5F5F5')

            # Pindah ke kelompok berikutnya — 4 baris kosong pemisah
            current_row = subtotal_row + 1 + 4  # +1 subtotal, +4 baris kosong

        # ── GRAND TOTAL tepat setelah subtotal kelompok terakhir ──
        grand_row = subtotal_rows[-1] + 1

        ws.merge_cells(f'A{grand_row}:C{grand_row}')
        c = ws[f'A{grand_row}']
        c.value = 'T O T A L'
        style_cell(c, bold=True, center=True, bg_color='BBBBBB')
        c.font = Font(name='Arial', bold=True, size=10)
        Export_Job.apply_border_to_merged_range(ws, f'A{grand_row}:C{grand_row}', border_all)

        grand_values = {
            4: grand_total['jumlah_susu'],
            6: grand_total['jumlah_rp'],
            7: grand_total['sp'],
            8: grand_total['ksapi'],
            9: grand_total['wsd'],
            10: grand_total['s_wjb'],
            11: grand_total['transp'],
            12: grand_total['diterima'],
        }
        for col_idx, val in grand_values.items():
            c = ws.cell(grand_row, col_idx)
            c.value = val
            c.font = Font(name='Arial', bold=True, size=10)
            c.number_format = '#,##0'
            c.alignment = Alignment(horizontal='right', vertical='center')
            c.border = border_all
            c.fill = PatternFill('solid', start_color='BBBBBB', end_color='BBBBBB')

        for col_idx in (5, 13):
            c = ws.cell(grand_row, col_idx)
            style_cell(c, bg_color='BBBBBB')

        # SAPU BERSIH BORDER
        # Mulai dari baris 6 (Header pertama) sampai baris terakhir
        for row in ws.iter_rows(min_row=6, max_row=ws.max_row, min_col=1, max_col=13):
            # Ambil nilai sel pertama di baris tersebut untuk pengecekan
            first_cell_value = str(row[0].value) if row[0].value else ""
            
            # Jika baris ini mengandung teks info kelompok, lewati (jangan beri border)
            if "KELOMPOK POS" in first_cell_value:
                continue
                
            for cell in row:
                cell.border = border_all

        wb.save(file_path)
        print(f"[OK] File '{file_path}' berhasil dibuat (1 sheet, {global_no} anggota, {total_kelompok} kelompok)!")

    @staticmethod
    def export_pdf():
        pass