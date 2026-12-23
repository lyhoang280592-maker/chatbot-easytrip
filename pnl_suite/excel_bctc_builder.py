import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


def export_standard_bctc_excel(report, main_rows, off_rows, xlsx_path):
    """
    Xuất Bộ Báo cáo Tài chính Nội bộ & Thuế chuẩn Việt Nam 2026 (8 Sheets liên kết công thức động):
    - Thông tư 99/2025/TT-BTC (Mẫu số B02-DN hiệu lực 01/01/2026)
    - Luật Thuế TNDN số 67/2025/QH15 (15% <= 3 tỷ | 17% 3-50 tỷ | 20% > 50 tỷ)
    - Giảm thuế GTGT 8% năm 2026 (tách Thu hộ - Chi hộ lệ phí nhà nước không chịu VAT)
    - Mức giảm trừ gia cảnh TNCN 2026: 15,5 triệu/tháng bản thân + 6,2 triệu/tháng/người phụ thuộc
    """
    wb = openpyxl.Workbook()

    # Palette & Styles
    f_navy = PatternFill("solid", fgColor="0F172A")
    f_blue_hdr = PatternFill("solid", fgColor="1E3A8A")
    f_sub = PatternFill("solid", fgColor="E2E8F0")
    f_green = PatternFill("solid", fgColor="DCFCE7")
    f_amber = PatternFill("solid", fgColor="FEF3C7")
    f_blue_soft = PatternFill("solid", fgColor="EFF6FF")
    f_pink_soft = PatternFill("solid", fgColor="FDF2F8")
    f_zebra = PatternFill("solid", fgColor="F8FAFC")
    f_input = PatternFill("solid", fgColor="FFFBEB")

    font_title = Font(name="Times New Roman", size=14, bold=True, color="0F172A")
    font_sub = Font(name="Times New Roman", size=10, italic=True, color="334155")
    font_hdr = Font(name="Times New Roman", size=10, bold=True, color="FFFFFF")
    font_bold = Font(name="Times New Roman", size=10, bold=True, color="0F172A")
    font_reg = Font(name="Times New Roman", size=10, color="1E293B")
    font_ital = Font(name="Times New Roman", size=10, italic=True, color="334155")

    thin_side = Side(style="thin", color="94A3B8")
    med_navy = Side(style="medium", color="0F172A")
    border_thin = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    border_total = Border(left=thin_side, right=thin_side, top=med_navy, bottom=med_navy)

    vnd_fmt = '#,##0;(#,##0);"-"'
    pct_fmt = "0.0%"

    cur_ym = report["default_ym"]
    m_opex = report.get("main_opex", {})
    o_opex = report.get("off_opex", {})
    tax_in = report.get("tax_inputs", {})
    staff_list = report.get("payroll_staff") or [
        {"name": "GM / Điều hành Ca Sáng (Chốt 09:10)", "group": "Khối 1", "base": 0, "bonus": 0, "npt": 0},
        {"name": "Điều hành Ca Chiều/Tối + Kế toán", "group": "Khối 1", "base": 0, "bonus": 0, "npt": 0},
    ]
    payroll_total_row = 5 + len(staff_list)
    n_main = max(len(main_rows) + 1, 2)
    n_off = max(len(off_rows) + 1, 2)

    # =========================================================================
    # SHEET 1: 01_Tham_So_Thue_OPEX
    # =========================================================================
    ws1 = wb.active
    ws1.title = "01_Tham_So_Thue_OPEX"
    ws1["A1"] = "BẢNG THAM SỐ KẾ TOÁN, THUẾ 2026 & CHI PHÍ CỐ ĐỊNH (CONTROL PANEL)"
    ws1["A1"].font = font_title
    ws1["A2"] = f"Cập nhật tự động từ Lark Base lúc: {report['generated_at']} | Chỉ chỉnh sửa các ô nền vàng nhạt"
    ws1["A2"].font = font_sub

    params = [
        ("NHÓM / CHỈ TIÊU THAM SỐ", "GIÁ TRỊ", "CĂN CỨ PHÁP LÝ / GHI CHÚ"),
        ("Kỳ báo cáo (Tháng YYYY-MM)", cur_ym, "Đổi thành 2026-10, 2026-11... để toàn bộ BCTC tự nhảy số"),
        ("Năm tài chính", cur_ym[:4] if len(cur_ym) >= 4 else "2026", "Áp dụng Thông tư 99/2025/TT-BTC từ 01/01/2026"),
        ("Thuế suất GTGT dịch vụ năm 2026", 0.08, "Giảm 2% VAT còn 8% đến hết 31/12/2026 (trên phí dịch vụ, không gồm thu hộ chi hộ)"),
        ("Thuế suất TNDN bậc 1 (DT năm <= 3 tỷ)", 0.15, "Luật Thuế TNDN số 67/2025/QH15"),
        ("Thuế suất TNDN bậc 2 (DT 3 tỷ - 50 tỷ)", 0.17, "Luật Thuế TNDN số 67/2025/QH15"),
        ("Thuế suất TNDN bậc 3 (DT > 50 tỷ)", 0.20, "Luật Thuế TNDN số 67/2025/QH15"),
        ("Giảm trừ gia cảnh bản thân (TNCN 2026)", 15500000, "Mức mới áp dụng từ kỳ tính thuế 2026 (186tr/năm)"),
        ("Giảm trừ mỗi người phụ thuộc (TNCN 2026)", 6200000, "Mức mới áp dụng từ kỳ tính thuế 2026"),
        ("Tỷ lệ Thưởng Quý Khối 1 (% Net Profit)", report.get("bonus_rate", 0.02), "Thưởng quý theo P&L cho Khối 1 (Điều hành + Kế toán)"),
        ("--- CHI PHÍ CỐ ĐỊNH SỔ CHÍNH (DATA KH 2026 — THANH TOÁN NGÀY 05) ---", "", "Chốt lương ngày 25 · Thanh toán ngày 05 hàng tháng"),
        ("Quỹ lương & BHXH DN đóng (Tự kéo từ Sheet 06)", f"='06_Bang_Luong_TNCN_2026'!N{payroll_total_row}", "Tự động liên kết từ Bảng lương tháng (Sheet 06)"),
        ("Chi phí thuê văn phòng (21 Phan Vinh)", float(m_opex.get("thue_van_phong", 15000000)), "TK 6427 — Chi phí dịch vụ mua ngoài"),
        ("Chi phí điện nước", float(m_opex.get("dien_nuoc", 5000000)), "TK 6427 — Chi phí dịch vụ mua ngoài"),
        ("Chi phí nước uống văn phòng", float(m_opex.get("nuoc_uong", 300000)), "TK 6428 — Chi phí bằng tiền khác"),
        ("Chi phí hoa văn phòng / lễ tân", float(m_opex.get("hoa", 4000000)), "TK 6418 / 6428 — Chi phí tiếp khách/bán hàng"),
        ("Chi phí văn phòng phẩm", float(m_opex.get("van_phong_pham", 1000000)), "TK 6423 — Đồ dùng văn phòng"),
        ("Chi phí quản lý khác (Sổ chính)", float(m_opex.get("chi_phi_khac", 0)), "TK 6428 — Phát sinh khác (nếu có)"),
        ("TỔNG OPEX SỔ CHÍNH / THÁNG (KỲ CHI NGÀY 05)", "=SUM(B15:B21)", "Tổng chi phí cố định chi từ nguồn Data KH 2026"),
        ("--- CHI PHÍ CỐ ĐỊNH NGOÀI SỔ (KHÁCH NGOÀI SỔ) ---", "", "Nguồn tiền ngoài chi riêng ăn ca nhân viên"),
        ("Chi phí ăn ca nhân viên (Nguồn ngoài sổ)", float(o_opex.get("an_ca_nhan_vien", 9000000)), "Chi từ doanh thu bảng Khách ngoài sổ"),
        ("TỔNG OPEX TOÀN CÔNG TY / THÁNG", "=B22+B24", "Sổ chính + Ngoài sổ"),
    ]
    for idx, (k, v, note) in enumerate(params, start=4):
        c1 = ws1.cell(row=idx, column=1, value=k)
        c2 = ws1.cell(row=idx, column=2, value=v)
        c3 = ws1.cell(row=idx, column=3, value=note)
        for c in (c1, c2, c3):
            c.border = border_thin
            c.font = font_reg
        if idx == 4:
            for c in (c1, c2, c3):
                c.fill = f_navy; c.font = font_hdr; c.alignment = Alignment(horizontal="center")
        elif str(k).startswith("---"):
            for c in (c1, c2, c3):
                c.fill = f_sub; c.font = font_bold
        elif str(k).startswith("TỔNG"):
            for c in (c1, c2, c3):
                c.fill = f_green; c.font = font_bold
            c2.number_format = vnd_fmt
        else:
            if idx in (5, 16, 17, 18, 19, 20, 21, 24):
                c2.fill = f_input
            if idx in (7, 8, 9, 10, 13):
                c2.number_format = pct_fmt
            elif idx in (11, 12, 15, 16, 17, 18, 19, 20, 21, 24):
                c2.number_format = vnd_fmt
            c2.alignment = Alignment(horizontal="right")

    ws1.column_dimensions["A"].width = 48
    ws1.column_dimensions["B"].width = 22
    ws1.column_dimensions["C"].width = 58

    # =========================================================================
    # SHEET 2: 02_B02_DN_TT99_2025 (Mẫu B02-DN chuẩn Thông tư 99/2025/TT-BTC)
    # =========================================================================
    ws2 = wb.create_sheet("02_B02_DN_TT99_2025")
    ws2["A1"] = "Đơn vị: CÔNG TY TNHH EASY TRIP & VISA (MST: 4202051389)"
    ws2["A1"].font = font_bold
    ws2["A2"] = "Địa chỉ: 21 Phan Vinh, P. Vĩnh Nguyên (Nam Nha Trang), Khánh Hòa"
    ws2["A2"].font = font_ital
    ws2["E1"] = "Mẫu số B02 - DN"
    ws2["E1"].font = font_bold; ws2["E1"].alignment = Alignment(horizontal="right")
    ws2["E2"] = "(Ban hành kèm theo Thông tư số 99/2025/TT-BTC ngày 27/10/2025 của Bộ Tài chính)"
    ws2["E2"].font = font_ital; ws2["E2"].alignment = Alignment(horizontal="right")

    ws2.merge_cells("A4:F4")
    ws2["A4"] = "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KINH DOANH (NỘI BỘ & PHÁP NHÂN)"
    ws2["A4"].font = font_title; ws2["A4"].alignment = Alignment(horizontal="center")
    ws2.merge_cells("A5:F5")
    ws2["A5"] = '="Kỳ báo cáo: Tháng " & \'01_Tham_So_Thue_OPEX\'!B5 & " (Đơn vị tính: Đồng Việt Nam)"'
    ws2["A5"].font = font_sub; ws2["A5"].alignment = Alignment(horizontal="center")

    h_b02 = [
        "CHỈ TIÊU",
        "Mã số",
        "Thuyết minh",
        "Sổ Chính (Data KH 2026)",
        "Ngoài Sổ (Khách ngoài sổ)",
        "Hợp Nhất Toàn Công Ty",
    ]
    for c, h in enumerate(h_b02, 1):
        cell = ws2.cell(row=7, column=c, value=h)
        cell.fill = f_navy; cell.font = font_hdr; cell.border = border_thin
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws2.row_dimensions[7].height = 28

    ym_ref = "'01_Tham_So_Thue_OPEX'!$B$5"
    # Formulas referencing Sheet 07 (Main) and Sheet 08 (Offbook)
    # Col B = Tháng (YYYY-MM), Col H = Sales revenue, Col O = Total cost, Col I..N = cost breakdown
    m_rev_f = f"=SUMIFS('07_Raw_DataKH2026'!$H$2:$H${n_main},'07_Raw_DataKH2026'!$B$2:$B${n_main},{ym_ref})"
    o_rev_f = f"=SUMIFS('08_Raw_KhachNgoaiSo'!$H$2:$H${n_off},'08_Raw_KhachNgoaiSo'!$B$2:$B${n_off},{ym_ref})"
    m_cost_f = f"=SUMIFS('07_Raw_DataKH2026'!$O$2:$O${n_main},'07_Raw_DataKH2026'!$B$2:$B${n_main},{ym_ref})"
    o_cost_f = f"=SUMIFS('08_Raw_KhachNgoaiSo'!$O$2:$O${n_off},'08_Raw_KhachNgoaiSo'!$B$2:$B${n_off},{ym_ref})"
    # Sponsor losses (Chi phí bán hàng / tài trợ) -> already reflected in rev/cost, keep 02=0

    b02_rows = [
        # (Chỉ tiêu, Mã số, TM, Sổ Chính, Ngoài Sổ, Hợp Nhất, is_bold, fill)
        ("1. Doanh thu bán hàng và cung cấp dịch vụ", "01", "VI.01", m_rev_f, o_rev_f, "=D8+E8", False, None),
        ("2. Các khoản giảm trừ doanh thu", "02", "VI.02", 0, 0, "=D9+E9", False, None),
        ("3. Doanh thu thuần về bán hàng và cung cấp dịch vụ (10 = 01 - 02)", "10", "", "=D8-D9", "=E8-E9", "=D10+E10", True, f_blue_soft),
        ("4. Giá vốn hàng bán (Vận tải, Lệ phí EV, Phí đẩy, Visa cửa khẩu)", "11", "VI.03", m_cost_f, o_cost_f, "=D11+E11", False, None),
        ("5. Lợi nhuận gộp về bán hàng và cung cấp dịch vụ (20 = 10 - 11)", "20", "", "=D10-D11", "=E10-E11", "=D12+E12", True, f_green),
        ("6. Lãi/lỗ của hoạt động bán, thanh lý bất động sản đầu tư", "21", "", 0, 0, "=D13+E13", False, None),
        ("7. Doanh thu hoạt động tài chính", "22", "", 0, 0, "=D14+E14", False, None),
        ("8. Chi phí tài chính", "23", "", 0, 0, "=D15+E15", False, None),
        ("   - Trong đó: Chi phí lãi vay", "24", "", 0, 0, "=D16+E16", False, None),
        ("9. Chi phí bán hàng (Hoa lễ tân, Marketing)", "25", "VI.04", "='01_Tham_So_Thue_OPEX'!B19", 0, "=D17+E17", False, None),
        ("10. Chi phí quản lý doanh nghiệp (Lương, Thuê VP, Điện nước, VPP / Ăn ca)", "26", "VI.05", "='01_Tham_So_Thue_OPEX'!B22-'01_Tham_So_Thue_OPEX'!B19", "='01_Tham_So_Thue_OPEX'!B24", "=D18+E18", False, None),
        ("11. Lợi nhuận thuần từ hoạt động kinh doanh [30 = 20+21+22-(23+25+26)]", "30", "", "=D12+D13+D14-(D15+D17+D18)", "=E12+E13+E14-(E15+E17+E18)", "=D19+E19", True, f_blue_soft),
        ("12. Thu nhập khác", "31", "", 0, 0, "=D20+E20", False, None),
        ("13. Chi phí khác", "32", "", 0, 0, "=D21+E21", False, None),
        ("14. Lợi nhuận khác (40 = 31 - 32)", "40", "", "=D20-D21", "=E20-E21", "=D22+E22", True, None),
        ("15. Tổng lợi nhuận kế toán trước thuế (50 = 30 + 40)", "50", "", "=D19+D22", "=E19+E22", "=D23+E23", True, f_green),
        ("16. Chi phí thuế TNDN hiện hành (Luật 67/2025/QH15)", "51", "Sheet 03", "='03_Ke_Khai_Thue_2026'!C20", 0, "=D24+E24", False, f_amber),
        ("17. Chi phí thuế TNDN hoãn lại", "52", "", 0, 0, "=D25+E25", False, None),
        ("18. Lợi nhuận sau thuế thu nhập doanh nghiệp (60 = 50 - 51 - 52)", "60", "", "=D23-D24-D25", "=E23-E24-E25", "=D26+E26", True, f_green),
        ("   * Trích Thưởng Quý Khối 1 (2% Lợi nhuận sau thuế / Net Profit)", "QT", "SOP", "=MAX(0,D26*'01_Tham_So_Thue_OPEX'!$B$13)", "=MAX(0,E26*'01_Tham_So_Thue_OPEX'!$B$13)", "=MAX(0,F26*'01_Tham_So_Thue_OPEX'!$B$13)", True, f_pink_soft),
    ]

    for idx, (lbl, code, tm, v_m, v_o, v_t, is_b, fill) in enumerate(b02_rows, start=8):
        vals = [lbl, code, tm, v_m, v_o, v_t]
        for c, val in enumerate(vals, 1):
            cell = ws2.cell(row=idx, column=c, value=val)
            cell.border = border_total if code in ("10", "20", "30", "50", "60") else border_thin
            cell.font = font_bold if is_b else font_reg
            if fill:
                cell.fill = fill
            if c in (2, 3):
                cell.alignment = Alignment(horizontal="center")
            elif c >= 4:
                cell.number_format = vnd_fmt
                cell.alignment = Alignment(horizontal="right")

    # Signature block on B02-DN
    ws2["A29"] = "Người lập biểu"
    ws2["C29"] = "Kế toán trưởng / Khối 1"
    ws2["E29"] = "Nha Trang, ngày ..... tháng ..... năm 2026"
    ws2["E30"] = "CHỦ TỊCH / GIÁM ĐỐC"
    for cell_ref in ("A29", "C29", "E30"):
        ws2[cell_ref].font = font_bold; ws2[cell_ref].alignment = Alignment(horizontal="center")
    ws2["E29"].font = font_ital; ws2["E29"].alignment = Alignment(horizontal="center")
    ws2["A30"] = "(Ký, họ tên)"; ws2["A30"].font = font_ital; ws2["A30"].alignment = Alignment(horizontal="center")
    ws2["C30"] = "(Ký, họ tên)"; ws2["C30"].font = font_ital; ws2["C30"].alignment = Alignment(horizontal="center")
    ws2["E31"] = "(Ký, họ tên, đóng dấu)"; ws2["E31"].font = font_ital; ws2["E31"].alignment = Alignment(horizontal="center")

    for c, w in enumerate([52, 9, 12, 22, 22, 24], 1):
        ws2.column_dimensions[get_column_letter(c)].width = w

    # =========================================================================
    # SHEET 3: 03_Ke_Khai_Thue_2026 (GTGT 8% + TNDN Luật 67/2025/QH15)
    # =========================================================================
    ws3 = wb.create_sheet("03_Ke_Khai_Thue_2026")
    ws3["A1"] = "BẢNG TÍNH & DỰ KIẾN NGHĨA VỤ THUẾ NĂM 2026 (SỔ CHÍNH — DATA KH 2026)"
    ws3["A1"].font = font_title
    ws3["A2"] = "Căn cứ: Luật Thuế GTGT 48/2024/QH15 (Giảm VAT 8% đến 31/12/2026) & Luật Thuế TNDN 67/2025/QH15 (15% / 17% / 20%)"
    ws3["A2"].font = font_sub

    # Sum of Thu hộ - Chi hộ (Lệ phí EV VN + Visa Cam + Visa Laos) in Main Book for selected month
    m_thuho_f = (
        f"=SUMIFS('07_Raw_DataKH2026'!$K$2:$K${n_main},'07_Raw_DataKH2026'!$B$2:$B${n_main},{ym_ref})"
        f"+SUMIFS('07_Raw_DataKH2026'!$N$2:$N${n_main},'07_Raw_DataKH2026'!$B$2:$B${n_main},{ym_ref})"
    )
    m_ytd_rev_f = f"=SUM('07_Raw_DataKH2026'!$H$2:$H${n_main})"

    cur_m_data = next((m for m in report.get("months", []) if m.get("ym") == cur_ym), {})
    bus_vat_in_auto = float(cur_m_data.get("main_bus_vat_in", 0.0))
    push_no_inv_auto = float(cur_m_data.get("main_push_no_inv", 0.0))
    vat_in_total_excel = bus_vat_in_auto + float(tax_in.get("vat_input_credit", 0))
    cit_addback_total = push_no_inv_auto + float(tax_in.get("cit_addback", 0))

    tax_rows = [
        ("STT", "CHỈ TIÊU THUẾ (KỲ THÁNG ĐANG CHỌN)", "GIÁ TRỊ (VNĐ)", "DIỄN GIẢI / CÔNG THỨC PHÁP LÝ"),
        ("I", "THUẾ GIÁ TRỊ GIA TĂNG (GTGT / VAT — 8% NĂM 2026)", "", "Phương pháp khấu trừ — Tách thu hộ chi hộ lệ phí nhà nước"),
        ("1", "Tổng doanh thu thu của khách (Sổ chính)", "='02_B02_DN_TT99_2025'!D8", "Kéo từ B02-DN Mã số 01"),
        ("2", "Trừ: Khoản Thu hộ – Chi hộ không chịu VAT (Lệ phí EV VN, Visa Cam)", m_thuho_f, "Lệ phí nhà nước thu hộ chi hộ không tính vào doanh thu chịu VAT"),
        ("3", "Doanh thu dịch vụ đã bao gồm VAT 8%", "=MAX(0,C6-C7)", "Công thức: (1) - (2)"),
        ("4", "Doanh thu tính thuế GTGT (chưa VAT)", "=C8/(1+'01_Tham_So_Thue_OPEX'!$B$7)", "Công thức: (3) / 1,08"),
        ("5", "Thuế GTGT đầu ra phải kê khai (8%)", "=C8-C9", "Công thức: 8% × Doanh thu chưa VAT"),
        ("6", "Thuế GTGT đầu vào được khấu trừ (Hóa đơn xe Mộc Bài 1.29M / Lào 1.25M + Khác)", vat_in_total_excel, f"Tự động từ hóa đơn xe ({bus_vat_in_auto:,.0f}đ) + VAT đầu vào khác"),
        ("7", "Thuế GTGT còn phải nộp trong kỳ", "=MAX(0,C10-C11)", "Công thức: VAT đầu ra - VAT đầu vào khấu trừ"),
        ("II", "THUẾ THU NHẬP DOANH NGHIỆP (TNDN — LUẬT 67/2025/QH15)", "", "Phân tầng 15% (<=3 tỷ) · 17% (3–50 tỷ) · 20% (>50 tỷ)"),
        ("1", "Tổng doanh thu lũy kế năm 2026 (Sổ chính)", m_ytd_rev_f, "Căn cứ xác định bậc thuế suất TNDN ưu đãi SME"),
        ("2", "Thuế suất TNDN áp dụng tự động", "=IF(C14<=3000000000,'01_Tham_So_Thue_OPEX'!$B$8,IF(C14<=50000000000,'01_Tham_So_Thue_OPEX'!$B$9,'01_Tham_So_Thue_OPEX'!$B$10))", "Tự động chọn 15% nếu <= 3 tỷ, 17% nếu 3–50 tỷ, 20% nếu > 50 tỷ"),
        ("3", "Cảnh báo ngưỡng doanh thu 3 tỷ đồng", '=IF(C14>3000000000,"ĐÃ VƯỢT 3 TỶ — BẬC 17%",IF(C14>=2700000000,"SẮP CHẠM 3 TỶ (Còn "&TEXT(3000000000-C14,"#,##0")&" đ)","AN TOÀN TRONG BẬC 15%"))', "Giúp Ban Giám đốc chủ động hoạch định thuế"),
        ("4", "Lợi nhuận kế toán trước thuế kỳ báo cáo (B02-DN Mã 50)", "='02_B02_DN_TT99_2025'!D23", "Sổ chính Data KH 2026"),
        ("5", "Điều chỉnh tăng (Phí đẩy không HĐ qua CSH + Chi phí không HĐ khác)", cit_addback_total, f"Tự động cộng phí đẩy không HĐ ({push_no_inv_auto:,.0f}đ) + điều chỉnh khác"),
        ("6", "Thu nhập tính thuế TNDN trong kỳ", "=MAX(0,C17+C18)", "Công thức: Lợi nhuận trước thuế + Điều chỉnh tăng"),
        ("7", "Chi phí Thuế TNDN hiện hành phải nộp (Mã 51 B02-DN)", "=C19*C15", "Công thức: Thu nhập tính thuế × Thuế suất TNDN (15%/17%/20%)"),
        ("III", "TỔNG NGHĨA VỤ NGÂN SÁCH DỰ KIẾN TRONG KỲ", "=C12+C20", "Công thức: Thuế GTGT phải nộp + Thuế TNDN tạm tính"),
    ]

    for idx, (stt, lbl, val, desc) in enumerate(tax_rows, start=4):
        for c, v in enumerate((stt, lbl, val, desc), 1):
            cell = ws3.cell(row=idx, column=c, value=v)
            cell.border = border_thin; cell.font = font_reg
        if idx == 4:
            for c in range(1, 5):
                ws3.cell(row=idx, column=c).fill = f_navy
                ws3.cell(row=idx, column=c).font = font_hdr
                ws3.cell(row=idx, column=c).alignment = Alignment(horizontal="center")
        elif stt in ("I", "II", "III"):
            for c in range(1, 5):
                ws3.cell(row=idx, column=c).fill = f_blue_soft if stt != "III" else f_amber
                ws3.cell(row=idx, column=c).font = font_bold
            if stt == "III":
                ws3.cell(row=idx, column=3).number_format = vnd_fmt
        else:
            ws3.cell(row=idx, column=1).alignment = Alignment(horizontal="center")
            c3 = ws3.cell(row=idx, column=3)
            if idx == 15:
                c3.number_format = pct_fmt
                c3.font = font_bold
            elif idx == 16:
                c3.font = font_bold; c3.fill = f_amber
            else:
                c3.number_format = vnd_fmt
                if idx in (11, 18):
                    c3.fill = f_input
                if idx in (12, 20):
                    c3.font = font_bold; c3.fill = f_green
            c3.alignment = Alignment(horizontal="right")

    for c, w in enumerate([7, 56, 36, 56], 1):
        ws3.column_dimensions[get_column_letter(c)].width = w

    # =========================================================================
    # SHEET 4: 04_Luu_Chuyen_Tien_25_05 (Dòng tiền theo chu kỳ Chốt 25 / Chi 05)
    # =========================================================================
    ws4 = wb.create_sheet("04_Luu_Chuyen_Tien_25_05")
    ws4["A1"] = "BÁO CÁO LƯU CHUYỂN TIỀN TỆ NỘI BỘ & SỨC KHỎE KỲ CHI NGÀY 05"
    ws4["A1"].font = font_title
    ws4["A2"] = "Tách bạch Thực thu vs Công nợ chờ thu — Đảm bảo thanh khoản Quỹ lương (chốt 25, chi 05) & Ăn ca ngoài sổ"
    ws4["A2"].font = font_sub

    m_col_rev = f"=SUMIFS('07_Raw_DataKH2026'!$H$2:$H${n_main},'07_Raw_DataKH2026'!$B$2:$B${n_main},{ym_ref},'07_Raw_DataKH2026'!$R$2:$R${n_main},\"DA_THU\")"
    o_col_rev = f"=SUMIFS('08_Raw_KhachNgoaiSo'!$H$2:$H${n_off},'08_Raw_KhachNgoaiSo'!$B$2:$B${n_off},{ym_ref},'08_Raw_KhachNgoaiSo'!$R$2:$R${n_off},\"DA_THU\")"
    m_unp_rev = f"=SUMIFS('07_Raw_DataKH2026'!$H$2:$H${n_main},'07_Raw_DataKH2026'!$B$2:$B${n_main},{ym_ref},'07_Raw_DataKH2026'!$R$2:$R${n_main},\"CHO_THU\")"
    o_unp_rev = f"=SUMIFS('08_Raw_KhachNgoaiSo'!$H$2:$H${n_off},'08_Raw_KhachNgoaiSo'!$B$2:$B${n_off},{ym_ref},'08_Raw_KhachNgoaiSo'!$R$2:$R${n_off},\"CHO_THU\")"

    cf_rows = [
        ("CHỈ TIÊU DÒNG TIỀN (THÁNG ĐANG CHỌN)", "SỔ CHÍNH (DATA KH 2026)", "NGOÀI SỔ (KHÁCH NGOÀI SỔ)", "HỢP NHẤT TOÀN CÔNG TY"),
        ("1. Tiền thực thu từ khách hàng (Đã vào VCB / BIDV / Quỹ TM)", m_col_rev, o_col_rev, "=B5+C5"),
        ("2. Tiền đang treo công nợ (Đang đợi thanh toán — Chưa về túi)", m_unp_rev, o_unp_rev, "=B6+C6"),
        ("3. Chi trả Giá vốn trực tiếp (Xe, EV VN, Phí đẩy, Cửa khẩu)", "='02_B02_DN_TT99_2025'!D11", "='02_B02_DN_TT99_2025'!E11", "=B7+C7"),
        ("4. Dòng tiền thuần sau Giá vốn (Thực thu - Giá vốn)", "=B5-B7", "=C5-C7", "=B8+C8"),
        ("5. Chi cố định ngày 05 (Lương + Thuê VP + Điện nước + Hoa + VPP) / Ăn ca", "='01_Tham_So_Thue_OPEX'!B22", "='01_Tham_So_Thue_OPEX'!B24", "=B9+C9"),
        ("6. Dự phòng nộp Thuế GTGT + TNDN kỳ báo cáo", "='03_Ke_Khai_Thue_2026'!C21", 0, "=B10+C10"),
        ("7. THẶNG DƯ / THIẾU HỤT TIỀN MẶT RÒNG TRONG KỲ", "=B8-B9-B10", "=C8-C9-C10", "=B11+C11"),
        ("8. Đánh giá Sức khỏe Thanh khoản kỳ chi ngày 05", '=IF(B11>=0,"AN TOÀN — ĐỦ TIỀN CHI NGÀY 05","CẢNH BÁO — CẦN THU HỒI CÔNG NỢ")', '=IF(C11>=0,"AN TOÀN — ĐỦ CHI ĂN CA","CẢNH BÁO — THIẾU QUỸ ĂN CA")', '=IF(D11>=0,"SỨC KHỎE TỐT","CẦN CAN THIỆP DÒNG TIỀN")'),
    ]
    for idx, rvals in enumerate(cf_rows, start=4):
        for c, v in enumerate(rvals, 1):
            cell = ws4.cell(row=idx, column=c, value=v)
            cell.border = border_thin; cell.font = font_reg
            if idx == 4:
                cell.fill = f_navy; cell.font = font_hdr; cell.alignment = Alignment(horizontal="center")
            else:
                if c >= 2 and idx < 12:
                    cell.number_format = vnd_fmt; cell.alignment = Alignment(horizontal="right")
                if idx in (8, 11):
                    cell.fill = f_green; cell.font = font_bold
                elif idx == 6:
                    cell.fill = f_amber
                elif idx == 12:
                    cell.fill = f_blue_soft; cell.font = font_bold; cell.alignment = Alignment(horizontal="center")
    for c, w in enumerate([52, 26, 26, 28], 1):
        ws4.column_dimensions[get_column_letter(c)].width = w

    # =========================================================================
    # SHEET 5: 05_Cong_No_Phai_Thu_131
    # =========================================================================
    ws5 = wb.create_sheet("05_Cong_No_Phai_Thu_131")
    ws5["A1"] = "SỔ CHI TIẾT CÔNG NỢ PHẢI THU KHÁCH HÀNG (TK 131 — CẢ 2 BẢNG)"
    ws5["A1"].font = font_title
    h5 = ["STT", "Nguồn Bảng", "Ngày", "Họ và tên", "Dịch vụ", "Kênh", "Doanh thu chờ thu", "Lợi nhuận gộp", "Trạng thái", "Ghi chú"]
    for c, h in enumerate(h5, 1):
        cell = ws5.cell(row=3, column=c, value=h)
        cell.fill = f_navy; cell.font = font_hdr; cell.border = border_thin
    for idx, r in enumerate(report["all_receivables"], start=4):
        vals = [idx - 3, r["source"], r["date"], r["name"], r["service"], r["channel"], r["rev"], r["profit"], r["status"], r["note"]]
        for c, v in enumerate(vals, 1):
            cell = ws5.cell(row=idx, column=c, value=v)
            cell.border = border_thin; cell.font = font_reg
            if c in (7, 8): cell.number_format = vnd_fmt
            if c == 7: cell.fill = f_amber
    last_r5 = max(len(report["all_receivables"]) + 3, 4)
    ws5.cell(row=last_r5 + 1, column=6, value="TỔNG CỘNG").font = font_bold
    t5 = ws5.cell(row=last_r5 + 1, column=7, value=f"=SUM(G4:G{last_r5})")
    t5.font = font_bold; t5.number_format = vnd_fmt; t5.fill = f_amber; t5.border = border_total
    for c, w in enumerate([6, 22, 13, 28, 22, 16, 18, 16, 22, 30], 1):
        ws5.column_dimensions[get_column_letter(c)].width = w

    # =========================================================================
    # SHEET 6: 06_Bang_Luong_TNCN_2026 (Chốt 25 / Chi 05 — Giảm trừ 15.5tr / 6.2tr)
    # =========================================================================
    ws6 = wb.create_sheet("06_Bang_Luong_TNCN_2026")
    ws6["A1"] = "BẢNG TÍNH LƯƠNG, BHXH & THUẾ TNCN NĂM 2026 (CHỐT NGÀY 25 — CHI NGÀY 05)"
    ws6["A1"].font = font_title
    ws6["A2"] = "Mức giảm trừ gia cảnh 2026: Bản thân 15.500.000đ/tháng · Người phụ thuộc 6.200.000đ/tháng · Điền lương thực tế vào các ô nền vàng (Tự link sang B02-DN)"
    ws6["A2"].font = font_sub

    h6 = [
        "STT", "Họ tên / Vị trí", "Khối Biên chế", "Lương cơ bản", "Lương đóng BHXH", "Phụ cấp / Thưởng KPI",
        "Tổng Thu nhập", "Số NPT", "BHXH/YT/TN NV (10.5%)", "Thu nhập tính thuế",
        "Thuế TNCN tạm tính", "Thực lĩnh (Chi ngày 05)", "BHXH DN đóng (21.5%)", "Tổng Chi phí DN (Link B02)"
    ]
    for c, h in enumerate(h6, 1):
        cell = ws6.cell(row=4, column=c, value=h)
        cell.fill = f_navy; cell.font = font_hdr; cell.border = border_thin
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
    ws6.row_dimensions[4].height = 28

    for idx, st in enumerate(staff_list, start=5):
        r = idx
        stt = idx - 4
        role = st.get("name", "")
        grp = st.get("group", "Khối 2")
        base_sal = float(st.get("base", 0) or 0)
        bhxh_sal = float(st.get("bhxh_base", 0) or 0)
        bonus = float(st.get("bonus", 0) or 0)
        npt = int(st.get("npt", 0) or 0)
        vals = [
            stt, role, grp, base_sal, bhxh_sal, bonus,
            f"=D{r}+F{r}",
            npt,
            f"=E{r}*0.105",
            f"=MAX(0,G{r}-I{r}-'01_Tham_So_Thue_OPEX'!$B$11-H{r}*'01_Tham_So_Thue_OPEX'!$B$12)",
            f"=IF(J{r}<=0,0,IF(J{r}<=5000000,J{r}*0.05,IF(J{r}<=10000000,J{r}*0.1-250000,IF(J{r}<=18000000,J{r}*0.15-750000,IF(J{r}<=32000000,J{r}*0.2-1650000,J{r}*0.25-3250000)))))",
            f"=G{r}-I{r}-K{r}",
            f"=E{r}*0.215",
            f"=G{r}+M{r}",
        ]
        for c, v in enumerate(vals, 1):
            cell = ws6.cell(row=r, column=c, value=v)
            cell.border = border_thin; cell.font = font_reg
            if c in (4, 5, 6, 8):
                cell.fill = f_input
            if c in (4, 5, 6, 7, 9, 10, 11, 12, 13, 14):
                cell.number_format = vnd_fmt
            if c == 12:
                cell.font = font_bold; cell.fill = f_green
            if c == 14:
                cell.font = font_bold; cell.fill = f_blue_soft

    last_staff_row = payroll_total_row - 1
    ws6.cell(row=payroll_total_row, column=2, value="TỔNG QUỸ LƯƠNG & BHXH THÁNG (CHI NGÀY 05)").font = font_bold
    for c in range(1, 15):
        ws6.cell(row=payroll_total_row, column=c).border = border_total
        ws6.cell(row=payroll_total_row, column=c).fill = f_green
    for c in (4, 5, 6, 7, 9, 10, 11, 12, 13, 14):
        col_l = get_column_letter(c)
        cell = ws6.cell(row=payroll_total_row, column=c, value=f"=SUM({col_l}5:{col_l}{last_staff_row})")
        cell.font = font_bold; cell.number_format = vnd_fmt

    for c, w in enumerate([5, 34, 11, 15, 16, 16, 16, 8, 16, 16, 16, 18, 16, 18], 1):
        ws6.column_dimensions[get_column_letter(c)].width = w

    # =========================================================================
    # SHEETS 7 & 8: RAW DATA TỰ ĐỘNG TỪ LARK BASE (Cơ sở cho mọi hàm SUMIFS)
    # =========================================================================
    raw_headers = [
        "Ngày", "Tháng", "Họ và tên", "Quốc tịch", "Loại dịch vụ", "Kênh", "Trạng thái",
        "Sales revenue", "Liên Hưng Bus", "Bus / Taxi", "Lệ phí EV VN", "Đối tác 1",
        "Đối tác 2", "Visa Cam", "Total cost", "Lợi nhuận gộp", "Ghi chú", "Mã Dòng Tiền"
    ]
    for title, data_rows in [("07_Raw_DataKH2026", main_rows), ("08_Raw_KhachNgoaiSo", off_rows)]:
        ws = wb.create_sheet(title)
        for c, h in enumerate(raw_headers, 1):
            cell = ws.cell(row=1, column=c, value=h)
            cell.fill = f_blue_hdr; cell.font = font_hdr; cell.border = border_thin
        for idx, r in enumerate(data_rows, start=2):
            cf_tag = "CHO_THU" if r["is_unpaid"] else ("DA_THU" if r["is_collected"] else "KHAC")
            vals = [
                r["date"], r["ym"], r["name"], r["nation"], r["service"], r["channel"], r["status"],
                r["rev"], r["bus_lh"], r["bus_tx"], r["ev_vn"], r["p_luan"], r["p_tung"], r["v_cam"],
                r["cost"], r["profit"], r["note"], cf_tag
            ]
            for c, v in enumerate(vals, 1):
                cell = ws.cell(row=idx, column=c, value=v)
                if 8 <= c <= 16:
                    cell.number_format = vnd_fmt
        for c in range(1, len(raw_headers) + 1):
            ws.column_dimensions[get_column_letter(c)].width = 16

    wb.save(xlsx_path)
