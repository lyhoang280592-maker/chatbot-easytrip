r"""
build_sales_kpi_payroll_excel.py
Tạo file Excel Tính KPI & Lương - Hoa hồng Tự động (2026) cho vị trí duy nhất:
  QUẢN LÝ KINH DOANH B2B & B2C (Lương cứng 8.000.000đ + Hoa hồng Lợi nhuận Gộp)
  Output: c:\Projects\Bang_Tinh_KPI_Va_Luong_Hoa_Hong_Kinh_Doanh_2026.xlsx
Gồm 5 sheet liên kết công thức động:
  1. 01_Tham_So_Gia_Von        - Tham số lương (NĐ 399/2026 & CV 2813/BHXH-QLT), hoa hồng & Giá vốn
  2. 02_Nhat_Ky_Don_Hang_Sales  - Nhật ký đơn hàng B2B & B2C (tự loại đơn công nợ quá 15h CN)
  3. 03_Cham_Diem_KPI_Thang     - Bảng chấm điểm KPI 100% của Quản lý Kinh doanh B2B & B2C
  4. 04_Bang_Luong_Hoa_Hong     - Bảng tính lương tự động (8.000.000đ cố định + hoa hồng + thưởng)
  5. 05_Mo_Phong_3_Kich_Ban     - Mô phỏng tài chính P&L theo 3 kịch bản: 80% / 100% / 120% KPI
"""

import sys
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

OUT_XLSX = Path(r"c:\Projects\Bang_Tinh_KPI_Va_Luong_Hoa_Hong_Kinh_Doanh_2026.xlsx")

NAVY_FILL = PatternFill("solid", fgColor="1B365D")
GOLD_FILL = PatternFill("solid", fgColor="FEF3C7")
ALT_FILL = PatternFill("solid", fgColor="F8FAFC")
GREEN_FILL = PatternFill("solid", fgColor="DCFCE7")
RED_FILL = PatternFill("solid", fgColor="FEE2E2")

FONT_TITLE = Font(name="Arial", size=14, bold=True, color="1B365D")
FONT_SUB = Font(name="Arial", size=10, italic=True, color="4B5563")
FONT_SEC = Font(name="Arial", size=11, bold=True, color="1B365D")
FONT_HDR = Font(name="Arial", size=9.5, bold=True, color="FFFFFF")
FONT_BODY = Font(name="Arial", size=9.5, color="1F2937")
FONT_BOLD = Font(name="Arial", size=9.5, bold=True, color="1F2937")
FONT_INPUT = Font(name="Arial", size=9.5, bold=False, color="0369A1")

THIN_SIDE = Side(border_style="thin", color="CBD5E1")
MED_NAVY = Side(border_style="medium", color="1B365D")
BORDER_CELL = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
BORDER_TOTAL = Border(left=THIN_SIDE, right=THIN_SIDE, top=MED_NAVY, bottom=MED_NAVY)

FMT_VND = '#,##0"đ"'
FMT_PCT = "0.0%"
FMT_INT = "#,##0"


def style_header_row(ws, row_idx, headers, start_col=1):
    ws.row_dimensions[row_idx].height = 28
    for idx, h in enumerate(headers):
        c = ws.cell(row_idx, start_col + idx, h)
        c.font = FONT_HDR
        c.fill = NAVY_FILL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER_CELL


def apply_row_style(ws, row_idx, max_col, is_alt=False, is_total=False):
    ws.row_dimensions[row_idx].height = 22
    for col in range(1, max_col + 1):
        cell = ws.cell(row_idx, col)
        cell.border = BORDER_TOTAL if is_total else BORDER_CELL
        if is_total:
            cell.fill = GOLD_FILL
            cell.font = FONT_BOLD
        elif is_alt:
            cell.fill = ALT_FILL
            if not cell.font or cell.font == Font():
                cell.font = FONT_BODY
        else:
            if not cell.font or cell.font == Font():
                cell.font = FONT_BODY


def set_col_widths(ws, widths: dict):
    for col_letter, w in widths.items():
        ws.column_dimensions[col_letter].width = w


# ==============================================================================
# SHEET 1: THAM SỐ LƯƠNG, HOA HỒNG & GIÁ VỐN CHUẨN
# ==============================================================================

def build_sheet_params(wb):
    ws = wb.active
    ws.title = "01_Tham_So_Gia_Von"
    ws.views.sheetView[0].showGridLines = True

    ws["A1"] = "BẢNG THAM SỐ LƯƠNG, HOA HỒNG & GIÁ VỐN — QUẢN LÝ KINH DOANH B2B & B2C (2026)"
    ws["A1"].font = FONT_TITLE
    ws["A2"] = "Ô chữ xanh dương là ô tham số có thể chỉnh sửa; toàn bộ bảng tính ở Sheet 02–05 tự động cập nhật theo."
    ws["A2"].font = FONT_SUB

    # Block 1: Tham số Lương, BHXH & Thưởng (Rows 3..11)
    style_header_row(ws, 3, ["Mã", "Tham số Lương, BHXH & Thưởng nóng", "Giá trị", "Đơn vị / Quy định áp dụng"])
    params = [
        ("P01", "Lương cơ bản BHXH (> Vùng II 5.08tr & +7% 5.44tr; Vùng III 4.45tr)", 5500000, FMT_VND, "Nghị định 399/2026/NĐ-CP & Công văn 2813/BHXH-QLT"),
        ("P02", "Tỷ lệ BHXH NLĐ đóng (10.5%)", 0.105, FMT_PCT, "Khấu trừ vào lương nhân sự chính thức (577.500đ/tháng)"),
        ("P03", "Tỷ lệ BHXH Công ty đóng (21.5%)", 0.215, FMT_PCT, "Chi phí doanh nghiệp đóng thêm (1.182.500đ/tháng)"),
        ("P04", "Hệ số lương thử việc (2 tháng đầu)", 0.85, FMT_PCT, "85% x 8.000.000đ = 6.800.000đ (> Vùng II 5.08tr) + 100% hoa hồng"),
        ("P05", "Thưởng mở mới đối tác B2B đạt >= 3 đơn", 300000, FMT_VND, "Chỉ chi khi đối tác 0đ nợ xấu"),
        ("P06", "Thưởng upsell / Tái mua T-10d / Bán chéo 25%", 50000, FMT_VND, "Tính trên mỗi đơn upsell đã thu đủ 100%"),
        ("P07", "Thưởng nóng Review Google Maps 5.0★ nêu tên", 100000, FMT_VND, "Xác minh công khai trên Google Maps"),
        ("P08", "Thưởng thêm gói High-Ticket (TRC / Work Permit / 5-Year)", 0.05, FMT_PCT, "5% Lợi nhuận Gộp đơn High-Ticket"),
    ]
    for i, (code, name, val, fmt, note) in enumerate(params):
        r = 4 + i
        ws.cell(r, 1, code).alignment = Alignment(horizontal="center", vertical="center")
        ws.cell(r, 2, name).alignment = Alignment(vertical="center")
        c_val = ws.cell(r, 3, val)
        c_val.number_format = fmt
        c_val.font = FONT_INPUT
        c_val.alignment = Alignment(horizontal="right", vertical="center")
        ws.cell(r, 4, note).alignment = Alignment(vertical="center")
        apply_row_style(ws, r, 4, is_alt=(i % 2 == 1))

    # Block 2: Thang Hoa hồng theo Bậc KPI (Rows 14..17)
    style_header_row(ws, 14, ["Mã", "Bậc Hoa hồng Lợi nhuận Gộp — Quản lý Kinh doanh B2B & B2C", "Tỷ lệ %", "Điều kiện áp dụng"])
    comm_tiers = [
        ("C01", "Mức 1: Đạt < 80% KPI tháng", 0.04, "Tính trên Lợi nhuận Gộp đơn đã thu đủ 100% tiền"),
        ("C02", "Mức 2: Đạt 80% – 100% KPI tháng", 0.06, "Đạt ngưỡng mục tiêu chuẩn"),
        ("C03", "Mức 3: Vượt > 100% KPI tháng", 0.08, "Vượt chỉ tiêu KPI tháng"),
    ]
    for i, (code, name, val, note) in enumerate(comm_tiers):
        r = 15 + i
        ws.cell(r, 1, code).alignment = Alignment(horizontal="center", vertical="center")
        ws.cell(r, 2, name).alignment = Alignment(vertical="center")
        c_val = ws.cell(r, 3, val)
        c_val.number_format = FMT_PCT
        c_val.font = FONT_INPUT
        c_val.alignment = Alignment(horizontal="right", vertical="center")
        ws.cell(r, 4, note).alignment = Alignment(vertical="center")
        apply_row_style(ws, r, 4, is_alt=(i % 2 == 1))

    # Block 3: Bảng Giá Vốn Chuẩn (Rows 20..28)
    style_header_row(ws, 20, ["Mã", "Hạng mục Giá Vốn Chuẩn (Ngưỡng bảo vệ giá sàn)", "Giá vốn (VNĐ)", "Ghi chú nghiệp vụ"])
    cogs_items = [
        ("G01", "Xe buýt Nha Trang ⇄ Viêng Chăn / Bờ Y (45 ngày)", 1000000, "Gói 45 ngày miễn thị thực"),
        ("G02", "Xe buýt Nha Trang ⇄ Viêng Chăn / Bờ Y (có làm E-Visa)", 1100000, "Đồng giá tuyến Lào có làm E-Visa"),
        ("G03", "Xe buýt Nha Trang ⇄ Campuchia (Mộc Bài 45D & 90D)", 1100000, "Đồng giá tuyến Mộc Bài"),
        ("G04", "Xe buýt Đà Nẵng ⇄ Lao Bảo (xe không làm E-Visa)", 850000, "Xe thuần chạy ban ngày"),
        ("G05", "Xe TP.HCM ⇄ Mộc Bài (Thuê nguyên xe ô tô 4 chỗ)", 2300000, "Tính theo 1 xe ô tô 4 chỗ"),
        ("G06", "Xe TP.HCM ⇄ Mộc Bài (Vé khứ hồi xe ghép)", 950000, "Tính theo 1 chỗ ngồi xe ghép"),
        ("G07", "Visa Lào dán tại cửa khẩu", 1650000, "Dán trực tiếp tại cửa khẩu Lào"),
        ("G08", "Visa Campuchia làm online", 1000000, "KHÔNG làm được cho quốc tịch Kazakhstan"),
    ]
    for i, (code, name, val, note) in enumerate(cogs_items):
        r = 21 + i
        ws.cell(r, 1, code).alignment = Alignment(horizontal="center", vertical="center")
        ws.cell(r, 2, name).alignment = Alignment(vertical="center")
        c_val = ws.cell(r, 3, val)
        c_val.number_format = FMT_VND
        c_val.font = FONT_INPUT
        c_val.alignment = Alignment(horizontal="right", vertical="center")
        ws.cell(r, 4, note).alignment = Alignment(vertical="center")
        apply_row_style(ws, r, 4, is_alt=(i % 2 == 1))

    set_col_widths(ws, {"A": 9, "B": 56, "C": 18, "D": 50})


# ==============================================================================
# SHEET 2: NHẬT KÝ ĐƠN HÀNG KINH DOANH B2B & B2C
# ==============================================================================

def build_sheet_orders(wb):
    ws = wb.create_sheet("02_Nhat_Ky_Don_Hang_Sales")
    ws.views.sheetView[0].showGridLines = True
    ws.freeze_panes = "A5"

    ws["A1"] = "NHẬT KÝ ĐƠN HÀNG & KIỂM SOÁT LỢI NHUẬN GỘP — QUẢN LÝ KINH DOANH B2B & B2C"
    ws["A1"].font = FONT_TITLE
    ws["A2"] = "Chỉ các đơn 'Đã thu 100%' mới được tính vào Lợi nhuận Gộp hợp lệ. Đơn 'Còn công nợ quá 15h CN' tự động về 0đ."
    ws["A2"].font = FONT_SUB

    headers = [
        "Mã đơn", "Ngày", "Nhân sự phụ trách", "Phân khúc", "Kênh / Đối tác",
        "Dịch vụ", "Xuất HĐ?", "Tài khoản thu", "Doanh thu (VNĐ)", "Giá vốn (VNĐ)",
        "Lợi nhuận Gộp", "Thưởng thêm", "Trạng thái thanh toán", "LN Gộp hợp lệ"
    ]
    style_header_row(ws, 4, headers)

    samples = [
        ("ORD-001", "2026-12-01", "Quản lý KD B2B & B2C", "B2B FDI", "FDI Cam Ranh", "TRC 2 năm + Work Permit", "Có", "VCB Công ty 1068582577", 18500000, 9500000, "High-Ticket TRC/WP", "Đã thu 100%"),
        ("ORD-002", "2026-12-02", "Quản lý KD B2B & B2C", "B2B Hotel", "Resort Bãi Dài", "90D Mộc Bài (Trọn gói + Visa Cam) x2", "Có", "VCB Công ty 1068582577", 10000000, 4200000, "Không", "Đã thu 100%"),
        ("ORD-003", "2026-12-03", "Quản lý KD B2B & B2C", "B2B FDI", "TT Ngoại ngữ", "Miễn thị thực 5 năm", "Có", "VCB Công ty 1068582577", 9500000, 4000000, "High-Ticket TRC/WP", "Đã thu 100%"),
        ("ORD-004", "2026-12-04", "Quản lý KD B2B & B2C", "B2C Mới", "Telegram (RU)", "90D Lào (Bus + EV) + Fast Track", "Không", "BIDV Cá nhân 8836142054", 4900000, 2200000, "Upsell 50k", "Đã thu 100%"),
        ("ORD-005", "2026-12-05", "Quản lý KD B2B & B2C", "B2C Mới", "WhatsApp (EN)", "90D Mộc Bài Multi + Visa Cam", "Không", "VRB Công ty", 6000000, 3200000, "Upsell 50k", "Đã thu 100%"),
        ("ORD-006", "2026-12-06", "Quản lý KD B2B & B2C", "B2C Mới", "Zalo OA (VN)", "Đà Nẵng ⇄ Lao Bảo 90D (VN đặt hộ)", "Có", "VCB Công ty 1068582577", 3800000, 1950000, "Không", "Đã thu 100%"),
        ("ORD-007", "2026-12-07", "Quản lý KD B2B & B2C", "B2C Tái mua", "CRM T-10d", "45D Bờ Y + E-Visa trẻ <9T (1.480k)", "Không", "BIDV Cá nhân 8836142054", 2780000, 1860000, "Upsell 50k", "Đã thu 100%"),
        ("ORD-008", "2026-12-08", "Quản lý KD B2B & B2C", "B2C Mới", "Meta FB (KR)", "90D Mộc Bài Bus + EV Single", "Không", "BIDV Cá nhân 8836142054", 4000000, 2100000, "Không", "Đã thu 100%"),
        ("ORD-009", "2026-12-09", "Quản lý KD B2B & B2C", "B2C Tái mua", "Telegram (RU)", "E-Visa 4h lẻ + Bán chéo 25% Fast Track", "Không", "VRB Công ty", 3390000, 1650000, "Upsell 50k", "Đã thu 100%"),
        ("ORD-010", "2026-12-10", "Quản lý KD B2B & B2C", "B2B CTV", "Khách sạn NT", "TP.HCM ⇄ Mộc Bài (Thuê xe 4 chỗ + EV)", "Có", "VCB Công ty 1068582577", 4500000, 3300000, "Không", "Còn công nợ quá 15h CN"),
    ]

    for r in range(5, 51):
        idx = r - 5
        if idx < len(samples):
            code, dt, emp, seg, ch, svc, inv, bank, rev, cost, bonus_type, status = samples[idx]
            ws.cell(r, 1, code)
            ws.cell(r, 2, dt)
            ws.cell(r, 3, emp)
            ws.cell(r, 4, seg)
            ws.cell(r, 5, ch)
            ws.cell(r, 6, svc)
            ws.cell(r, 7, inv)
            ws.cell(r, 8, bank)
            ws.cell(r, 9, rev).number_format = FMT_VND
            ws.cell(r, 10, cost).number_format = FMT_VND
            ws.cell(r, 12, bonus_type)
            ws.cell(r, 13, status)
        else:
            ws.cell(r, 9).number_format = FMT_VND
            ws.cell(r, 10).number_format = FMT_VND

        c_gp = ws.cell(r, 11, f'=IF(I{r}="","",I{r}-J{r})')
        c_gp.number_format = FMT_VND
        c_el = ws.cell(r, 14, f'=IF(I{r}="",0,IF(M{r}="Đã thu 100%",MAX(0,K{r}),0))')
        c_el.number_format = FMT_VND

        apply_row_style(ws, r, 14, is_alt=(idx % 2 == 1))
        if idx < len(samples) and samples[idx][11] != "Đã thu 100%":
            ws.cell(r, 13).fill = RED_FILL
            ws.cell(r, 14).fill = RED_FILL

    ws.cell(51, 1, "TỔNG CỘNG")
    ws.cell(51, 9, "=SUM(I5:I50)").number_format = FMT_VND
    ws.cell(51, 10, "=SUM(J5:J50)").number_format = FMT_VND
    ws.cell(51, 11, "=SUM(K5:K50)").number_format = FMT_VND
    ws.cell(51, 14, "=SUM(N5:N50)").number_format = FMT_VND
    apply_row_style(ws, 51, 14, is_total=True)

    set_col_widths(ws, {
        "A": 11, "B": 12, "C": 22, "D": 13, "E": 15, "F": 34, "G": 10, "H": 24,
        "I": 15, "J": 14, "K": 15, "L": 20, "M": 24, "N": 16,
    })


# ==============================================================================
# SHEET 3: BẢNG CHẤM ĐIỂM KPI THÁNG
# ==============================================================================

def build_sheet_kpi(wb):
    ws = wb.create_sheet("03_Cham_Diem_KPI_Thang")
    ws.views.sheetView[0].showGridLines = True

    ws["A1"] = "BẢNG CHẤM ĐIỂM KPI THÁNG — QUẢN LÝ KINH DOANH B2B & B2C (THANG 100%)"
    ws["A1"].font = FONT_TITLE
    ws["A2"] = "Nhập tỷ lệ hoàn thành thực tế (%) vào cột E; Tổng điểm KPI tại ô F10 tự động liên kết sang Sheet 04_Bang_Luong_Hoa_Hong."
    ws["A2"].font = FONT_SUB

    ws.cell(3, 1, "CHỈ TIÊU ĐÁNH GIÁ HIỆU SUẤT THÁNG — VỊ TRÍ: QUẢN LÝ KINH DOANH B2B & B2C").font = FONT_SEC
    style_header_row(ws, 4, ["STT", "Nhóm KPI", "Mục tiêu chuẩn (Target / Tháng)", "Trọng số", "% Hoàn thành", "Điểm KPI quy đổi"])

    items = [
        ("1", "Lợi nhuận Gộp B2B & B2C (đã thu 100% tiền)", "Đạt 100% chỉ tiêu Lợi nhuận Gộp tháng (không tính đơn nợ quá 15h CN)", 0.35, 1.05),
        ("2", "Mở mới Đối tác B2B có phát sinh đơn", "Tiếp cận >= 30 đối tác/tuần; phát sinh đơn từ >= 4 đối tác mới/tháng", 0.25, 1.00),
        ("3", "Chốt dịch vụ High-Ticket (TRC / Work Permit / 5-Year)", "Chốt thành công 3 – 5 hồ sơ/tháng", 0.20, 1.00),
        ("4", "Kỷ luật Công nợ & Dòng tiền", "0đ công nợ quá hạn sau 15h00 Chủ Nhật; 100% đúng luồng VCB / VRB / BIDV", 0.15, 1.00),
        ("5", "Tối ưu Tỷ lệ Chuyển đổi & Tái mua (T-10d / Bán chéo 25%)", "Tăng chuyển đổi B2C >= 30%, tái mua >= 40% & không chồng chéo Vận hành", 0.05, 1.00),
    ]
    for idx, (stt, grp, target, w, actual) in enumerate(items):
        r = 5 + idx
        ws.cell(r, 1, stt).alignment = Alignment(horizontal="center", vertical="center")
        ws.cell(r, 2, grp).alignment = Alignment(vertical="center")
        ws.cell(r, 3, target).alignment = Alignment(vertical="center")
        cw = ws.cell(r, 4, w)
        cw.number_format = FMT_PCT
        cw.alignment = Alignment(horizontal="center", vertical="center")
        ca = ws.cell(r, 5, actual)
        ca.number_format = FMT_PCT
        ca.font = FONT_INPUT
        ca.alignment = Alignment(horizontal="right", vertical="center")
        cf = ws.cell(r, 6, f"=D{r}*E{r}")
        cf.number_format = FMT_PCT
        cf.alignment = Alignment(horizontal="right", vertical="center")
        apply_row_style(ws, r, 6, is_alt=(idx % 2 == 1))

    ws.cell(10, 2, "TỔNG ĐIỂM KPI THÁNG")
    ws.cell(10, 4, "=SUM(D5:D9)").number_format = FMT_PCT
    ws.cell(10, 6, "=SUM(F5:F9)").number_format = FMT_PCT
    apply_row_style(ws, 10, 6, is_total=True)

    set_col_widths(ws, {"A": 7, "B": 40, "C": 56, "D": 12, "E": 15, "F": 18})


# ==============================================================================
# SHEET 4: BẢNG TÍNH LƯƠNG & HOA HỒNG TỰ ĐỘNG
# ==============================================================================

def build_sheet_payroll(wb):
    ws = wb.create_sheet("04_Bang_Luong_Hoa_Hong")
    ws.views.sheetView[0].showGridLines = True
    ws.freeze_panes = "B5"

    ws["A1"] = "BẢNG TÍNH LƯƠNG & HOA HỒNG TỰ ĐỘNG — QUẢN LÝ KINH DOANH B2B & B2C"
    ws["A1"].font = FONT_TITLE
    ws["A2"] = "Định mức lương cứng cố định 8.000.000đ/tháng (CB BHXH 5.500.000đ + Phụ cấp 2.500.000đ) + Hoa hồng & Thưởng KPI. Chốt ngày 25, trả ngày 05."
    ws["A2"].font = FONT_SUB

    headers = [
        "Nhân sự", "Vị trí", "Trạng thái", "Lương cơ bản (BHXH)",
        "Phụ cấp trách nhiệm & TT", "Tổng lương cứng niêm yết", "Lương cứng thực tính",
        "% KPI đạt", "LN Gộp hợp lệ", "Hoa hồng LN Gộp", "Thưởng High-Ticket",
        "Thưởng Upsell 50k", "SL B2B mới", "SL Review 5★", "Thưởng B2B & 5★",
        "Khấu trừ nợ/lỗi", "Tổng Thu nhập Gross", "BHXH NLĐ (10.5%)", "Thực lĩnh (Net)", "Tổng Chi phí Công ty"
    ]
    style_header_row(ws, 4, headers)

    r = 5
    ws.cell(r, 1, "Quản lý KD B2B & B2C")
    ws.cell(r, 2, "Quản lý Kinh doanh B2B & B2C")
    ws.cell(r, 3, "Chính thức").font = FONT_INPUT
    ws.cell(r, 4, "='01_Tham_So_Gia_Von'!$C$4").number_format = FMT_VND
    ws.cell(r, 5, 2500000).number_format = FMT_VND
    ws.cell(r, 5).font = FONT_INPUT
    ws.cell(r, 6, f"=D{r}+E{r}").number_format = FMT_VND
    ws.cell(r, 7, f'=IF(C{r}="Thử việc",F{r}*\'01_Tham_So_Gia_Von\'!$C$7,F{r})').number_format = FMT_VND
    ws.cell(r, 8, "='03_Cham_Diem_KPI_Thang'!$F$10").number_format = FMT_PCT
    ws.cell(r, 9, f"=SUMIFS('02_Nhat_Ky_Don_Hang_Sales'!$N$5:$N$50,'02_Nhat_Ky_Don_Hang_Sales'!$C$5:$C$50,A{r})").number_format = FMT_VND
    ws.cell(r, 10, f"=I{r}*IF(H{r}<0.8,'01_Tham_So_Gia_Von'!$C$15,IF(H{r}<=1,'01_Tham_So_Gia_Von'!$C$16,'01_Tham_So_Gia_Von'!$C$17))").number_format = FMT_VND
    ws.cell(r, 11, f"=SUMIFS('02_Nhat_Ky_Don_Hang_Sales'!$N$5:$N$50,'02_Nhat_Ky_Don_Hang_Sales'!$C$5:$C$50,A{r},'02_Nhat_Ky_Don_Hang_Sales'!$L$5:$L$50,\"High-Ticket TRC/WP\")*'01_Tham_So_Gia_Von'!$C$11").number_format = FMT_VND
    ws.cell(r, 12, f"=COUNTIFS('02_Nhat_Ky_Don_Hang_Sales'!$C$5:$C$50,A{r},'02_Nhat_Ky_Don_Hang_Sales'!$L$5:$L$50,\"Upsell 50k\",'02_Nhat_Ky_Don_Hang_Sales'!$M$5:$M$50,\"Đã thu 100%\")*'01_Tham_So_Gia_Von'!$C$9").number_format = FMT_VND
    ws.cell(r, 13, 4).number_format = FMT_INT
    ws.cell(r, 13).font = FONT_INPUT
    ws.cell(r, 14, 5).number_format = FMT_INT
    ws.cell(r, 14).font = FONT_INPUT
    ws.cell(r, 15, f"=M{r}*'01_Tham_So_Gia_Von'!$C$8+N{r}*'01_Tham_So_Gia_Von'!$C$10").number_format = FMT_VND
    ws.cell(r, 16, 0).number_format = FMT_VND
    ws.cell(r, 16).font = FONT_INPUT
    ws.cell(r, 17, f"=G{r}+J{r}+K{r}+L{r}+O{r}-P{r}").number_format = FMT_VND
    ws.cell(r, 18, f'=IF(C{r}="Chính thức",\'01_Tham_So_Gia_Von\'!$C$4*\'01_Tham_So_Gia_Von\'!$C$5,0)').number_format = FMT_VND
    ws.cell(r, 19, f"=Q{r}-R{r}").number_format = FMT_VND
    ws.cell(r, 20, f'=Q{r}+IF(C{r}="Chính thức",\'01_Tham_So_Gia_Von\'!$C$4*\'01_Tham_So_Gia_Von\'!$C$6,0)').number_format = FMT_VND

    apply_row_style(ws, r, 20, is_total=False)
    ws.cell(r, 19).fill = GREEN_FILL
    ws.cell(r, 19).font = FONT_BOLD
    ws.cell(r, 20).fill = GOLD_FILL
    ws.cell(r, 20).font = FONT_BOLD

    set_col_widths(ws, {
        "A": 22, "B": 26, "C": 12, "D": 16, "E": 17, "F": 17, "G": 16, "H": 10,
        "I": 16, "J": 16, "K": 16, "L": 15, "M": 11, "N": 11, "O": 15, "P": 14,
        "Q": 17, "R": 15, "S": 17, "T": 18,
    })


# ==============================================================================
# SHEET 5: MÔ PHỎNG TÀI CHÍNH 3 KỊCH BẢN (1 QUẢN LÝ KINH DOANH B2B & B2C)
# ==============================================================================

def build_sheet_simulation(wb):
    ws = wb.create_sheet("05_Mo_Phong_3_Kich_Ban")
    ws.views.sheetView[0].showGridLines = True

    ws["A1"] = "MÔ PHỎNG TÀI CHÍNH P&L — 01 QUẢN LÝ KINH DOANH B2B & B2C (LƯƠNG CỨNG 8.000.000Đ + HOA HỒNG)"
    ws["A1"].font = FONT_TITLE
    ws["A2"] = "So sánh hiệu quả tài chính theo 3 kịch bản: Thận trọng (80% KPI) / Mục tiêu (100% KPI) / Tăng tốc (120% KPI)."
    ws["A2"].font = FONT_SUB

    style_header_row(
        ws, 4,
        [
            "Chỉ tiêu Tài chính / Tháng",
            "Kịch bản 1:\nThận trọng (<80% KPI)",
            "Kịch bản 2:\nMục tiêu (80–100% KPI)",
            "Kịch bản 3:\nTăng tốc (>100% KPI)",
        ],
    )

    sim_rows = [
        (5, "Định biên Bộ phận Kinh doanh (người)", [1, 1, 1], FMT_INT, True),
        (6, "Doanh thu thu đủ 100% từ kênh KD / tháng", [120000000, 180000000, 260000000], FMT_VND, True),
        (7, "Tỷ lệ Giá vốn trung bình / Doanh thu", [0.54, 0.52, 0.50], FMT_PCT, True),
        (8, "Lợi nhuận Gộp tạo ra (Gross Profit)", ["=B6*(1-B7)", "=C6*(1-C7)", "=D6*(1-D7)"], FMT_VND, False),
        (9, "Lương cứng cố định (5.5tr CB + 2.5tr PC)", [8000000, 8000000, 8000000], FMT_VND, True),
        (10, "BHXH Công ty đóng (21.5% x nền 5.5tr)", ["=B5*'01_Tham_So_Gia_Von'!$C$4*'01_Tham_So_Gia_Von'!$C$6", "=C5*'01_Tham_So_Gia_Von'!$C$4*'01_Tham_So_Gia_Von'!$C$6", "=D5*'01_Tham_So_Gia_Von'!$C$4*'01_Tham_So_Gia_Von'!$C$6"], FMT_VND, False),
        (11, "Tỷ lệ Hoa hồng Lợi nhuận Gộp theo bậc KPI", ["='01_Tham_So_Gia_Von'!$C$15", "='01_Tham_So_Gia_Von'!$C$16", "='01_Tham_So_Gia_Von'!$C$17"], FMT_PCT, False),
        (12, "Hoa hồng theo Lợi nhuận Gộp", ["=B8*B11", "=C8*C11", "=D8*D11"], FMT_VND, False),
        (13, "Thưởng nóng dự kiến (B2B mới, TRC/WP, Upsell, 5★)", [1200000, 2600000, 4200000], FMT_VND, True),
        (14, "TỔNG CHI PHÍ QUẢN LÝ KINH DOANH", ["=B9+B10+B12+B13", "=C9+C10+C12+C13", "=D9+D10+D12+D13"], FMT_VND, False),
        (15, "Tỷ lệ Chi phí Sales / Lợi nhuận Gộp", ["=B14/B8", "=C14/C8", "=D14/D8"], FMT_PCT, False),
        (16, "LỢI NHUẬN GIỮ LẠI CHO CÔNG TY (SAU CHI PHÍ SALES)", ["=B8-B14", "=C8-C14", "=D8-D14"], FMT_VND, False),
    ]

    for row_idx, label, vals, fmt, is_input in sim_rows:
        ws.cell(row_idx, 1, label)
        for c_off, v in enumerate(vals):
            cell = ws.cell(row_idx, 2 + c_off, v)
            cell.number_format = fmt
            cell.alignment = Alignment(horizontal="right", vertical="center")
            if is_input:
                cell.font = FONT_INPUT
        is_tot = row_idx in (14, 16)
        apply_row_style(ws, row_idx, 4, is_alt=(row_idx % 2 == 1), is_total=is_tot)
        if row_idx == 16:
            for col in range(1, 5):
                ws.cell(row_idx, col).fill = GREEN_FILL

    set_col_widths(ws, {"A": 48, "B": 24, "C": 24, "D": 24})


def main():
    wb = openpyxl.Workbook()
    build_sheet_params(wb)
    build_sheet_orders(wb)
    build_sheet_kpi(wb)
    build_sheet_payroll(wb)
    build_sheet_simulation(wb)
    wb.save(str(OUT_XLSX))
    print(f"[OK] Saved Excel KPI & Payroll Workbook: {OUT_XLSX} ({OUT_XLSX.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
