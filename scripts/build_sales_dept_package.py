r"""
build_sales_dept_package.py
Xuất bộ Đề án Thành lập & Vận hành Bộ phận Kinh doanh (2026)
của Công ty TNHH Easy Trip & Visa ra 2 định dạng chuẩn:
  1. Word (.docx): c:\Projects\DE_AN_THANH_LAP_BO_PHAN_KINH_DOANH_EASYTRIP_2026.docx
  2. PDF  (.pdf) : c:\Projects\DE_AN_THANH_LAP_BO_PHAN_KINH_DOANH_EASYTRIP_2026.pdf
"""

import html
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT_DIR = Path(r"c:\Projects")
BACKEND_DIR = ROOT_DIR / "backend"

OUT_DOCX = ROOT_DIR / "DE_AN_THANH_LAP_BO_PHAN_KINH_DOANH_EASYTRIP_2026.docx"
OUT_HTML = BACKEND_DIR / "docs" / "DE_AN_THANH_LAP_BO_PHAN_KINH_DOANH_EASYTRIP_2026.html"
OUT_PDF = ROOT_DIR / "DE_AN_THANH_LAP_BO_PHAN_KINH_DOANH_EASYTRIP_2026.pdf"

EDGE_PATHS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]


# ==============================================================================
# DỮ LIỆU CÁC BẢNG CHUẨN CHO ĐỀ ÁN BỘ PHẬN KINH DOANH 2026
# ==============================================================================

PILLARS_ROWS = [
    ["1. Mở rộng Khách lẻ B2C Đa kênh", "Phủ sóng 4 thị trường (/english, /russian, /korean, /arabic) trên toàn bộ tuyến Nha Trang, Đà Nẵng, TP.HCM, Hà Nội qua Co-Pilot Studio."],
    ["2. Phát triển Mạng lưới B2B & CTV mới", "Khai thác Khách sạn, Resort, Công ty lữ hành, Cộng đồng Expat & CTV theo nguyên tắc Prepaid / sạch công nợ 0đ trước Chủ Nhật 15:00."],
    ["3. Tăng Chuyển đổi & Tái mua", "Khai thác danh sách khách sắp hết hạn visa trước 10 ngày (T-10d), bán chéo VIP Fast Track, ưu đãi 25% & gói trẻ em <9T (1.480.000đ + miễn vé xe)."],
    ["4. Mảng Giá trị cao (High-Ticket)", "Khai thác Thẻ tạm trú (TRC 2–3 năm), Giấy phép lao động (Work Permit), Miễn thị thực 5 năm & gói doanh nghiệp FDI."],
]

ORG_ROWS = [
    ["Quản lý Kinh doanh B2B & B2C (Sales & BD Manager)", "01 nhân sự", "Săn đối tác B2B mới (Hotel, Resort, Tour, FDI); chốt High-Ticket (TRC, Work Permit); tối ưu phễu B2C & tái mua T-10d; bảo vệ giá sàn & sạch công nợ."],
    ["Bộ phận Vận hành & CSKH hiện có (Không tuyển thêm)", "Giữ nguyên", "Trực chat Co-Pilot Studio hàng ngày, khóa ghế Telegram Scheme/Lock, xử lý mốc giờ cửa khẩu (08:00 / 09:10 / 11:30 / 14:00) — không chồng chéo với Quản lý KD."],
]

RACI_ROWS = [
    ["Săn đối tác B2B mới (Hotel, Resort, Tour, FDI)", "R", "I", "I", "A"],
    ["Chiến dịch tăng chuyển đổi B2C, tái mua T-10d & bán chéo 25%", "R", "C", "I", "A"],
    ["Chốt hợp đồng High-Ticket (TRC / Work Permit / 5-Year)", "R", "C", "C", "A"],
    ["Thu tiền đúng luồng (VCB / VRB / BIDV) & Xuất hóa đơn", "R", "C", "A", "I"],
    ["Khóa ghế Telegram, đăng ký E-Visa 09:10, trả PDF <11:30", "I", "R", "I", "A"],
    ["Báo cáo P&L Chủ Nhật 15:00 & Sạch 100% công nợ", "C", "I", "R", "A"],
]

COMPENSATION_ROWS = [
    [
        "Quản lý Kinh doanh B2B & B2C (01 người)",
        "• Lương CB (BHXH): 5.500.000đ\n• Phụ cấp trách nhiệm & TT: 2.500.000đ\n• Tổng lương cứng: 8.000.000đ/tháng\n(Thử việc 85%: 6.800.000đ > Vùng II 5.08tr)\n(NĐ 399/2026 & CV 2813/BHXH-QLT)",
        "• < 80% KPI tháng: 4% Gross Profit\n• 80% – 100% KPI tháng: 6% Gross Profit\n• > 100% KPI tháng: 8% Gross Profit\n(Chỉ tính đơn đã thu 100%, 0đ công nợ)",
        "• Mở mới đối tác B2B: 300.000đ/đối tác (từ đơn thứ 3).\n• High-Ticket TRC/WP/5-Year: 5% Gross Profit.\n• Upsell / T-10d / 25%: 50.000đ/đơn; Review 5.0★: 100.000đ.",
    ],
]

KPI_ROWS = [
    ["1. Lợi nhuận Gộp B2B & B2C", "Tổng Lợi nhuận Gộp đơn đã thu đủ 100% tiền", "100% chỉ tiêu tháng", "35%"],
    ["2. Phát triển Đối tác B2B mới", "Số đối tác tiếp cận / Số đối tác có đơn phát sinh", ">= 30 liên hệ/tuần · >= 4 đối tác mới/tháng", "25%"],
    ["3. Chốt High-Ticket (TRC/WP/5-Year)", "Hồ sơ giá trị cao ký với doanh nghiệp FDI / expat", "3 – 5 hồ sơ/tháng", "20%"],
    ["4. Kỷ luật Công nợ & Dòng tiền", "Đúng luồng VCB/VRB/BIDV & Sạch công nợ trước Chủ Nhật 15:00", "100% chính xác (0đ nợ xấu)", "15%"],
    ["5. Chuyển đổi & Tái mua B2C", "Tỷ lệ chốt B2C, tái mua T-10d & phối hợp Vận hành", "B2C >= 30% · Tái mua >= 40%", "5%"],
]

B2B_POLICY_ROWS = [
    [
        "Hạng CTV / Lễ tân Khách sạn",
        "Lễ tân khách sạn, homestay, hướng dẫn viên, CTV cộng đồng expat",
        "Chiết khấu 100.000 – 200.000đ/khách (Visa Run / E-Visa lẻ) hoặc 10% giá bán lẻ",
        "Thanh toán trước 100% (Prepaid) khi chốt chỗ (<14:00 ngày chạy / <09:10 ngày đăng ký EV) hoặc khách tự chuyển khoản công ty rồi đối soát hoa hồng Chủ Nhật 15:00.",
    ],
    [
        "Hạng Đối tác B2B Chuẩn",
        "Khách sạn 3–5 sao, Resort, Công ty Lữ hành, Doanh nghiệp FDI",
        "Bảng giá B2B theo hợp đồng + Hỗ trợ xuất hóa đơn VAT (VCB Công ty)",
        "Chuyển khoản 100% trước khi giao hồ sơ/xe, hoặc đối soát tất toán sạch 100% công nợ trước 15:00 chiều Chủ Nhật hàng tuần. Quá hạn tự động khóa quyền đặt đơn.",
    ],
]

COGS_FLOOR_ROWS = [
    ["Xe buýt Nha Trang ⇄ Viêng Chăn / Bờ Y (45 ngày)", "1.000.000đ", "Ngưỡng giá vốn gói 45D Lào"],
    ["Xe buýt NT ⇄ Bờ Y (có E-Visa) & NT ⇄ Mộc Bài (45D/90D)", "1.100.000đ", "Đồng giá cho các tuyến đi Campuchia & Bờ Y có E-Visa"],
    ["Xe buýt Đà Nẵng ⇄ Lao Bảo (xe thuần không E-Visa)", "850.000đ", "Tuyến Đà Nẵng chạy trong ngày"],
    ["Xe TP.HCM ⇄ Mộc Bài (4 chỗ / Xe ghép)", "2.300.000đ/xe | 950.000đ/chỗ", "Thuê nguyên xe 4 chỗ hoặc 1 chỗ xe ghép khứ hồi"],
    ["Visa Lào dán cửa khẩu / Visa Campuchia online", "1.650.000đ / 1.000.000đ", "Visa Campuchia online KHÔNG làm được cho quốc tịch Kazakhstan"],
]

ROADMAP_ROWS = [
    [
        "Giai đoạn 1: 30 Ngày đầu\n(Nền tảng & Chuẩn hóa)",
        "• Tuyển đủ 01 Quản lý Kinh doanh B2B & B2C (lương cứng 8.000.000đ + hoa hồng).\n• Thi đạt Bài Test đầu vào >= 80/100 trên Staff AI (SOP_CSKH_QA_CHUAN_2026).\n• Phân định rõ phối hợp với Bộ phận Vận hành/CSKH hiện có (không chồng chéo).\n• Khai thác 100% danh sách khách sắp hết hạn T-10 ngày.",
        "• Thuộc 100% bảng giá 4 thị trường, giá sàn & quy tắc xuất hóa đơn.\n• Tỷ lệ tái mua đạt >= 35%; phối hợp mượt mà với Vận hành.",
    ],
    [
        "Giai đoạn 2: 60 Ngày tiếp\n(Mở rộng B2B & Đa tuyến)",
        "• Tiếp cận 60+ khách sạn/resort/lữ hành tại Nha Trang, KKT Vân Phong, Cam Ranh, Đà Nẵng.\n• Đẩy mạnh tuyến Đà Nẵng ⇄ Lao Bảo, TP.HCM ⇄ Mộc Bài, Hà Nội ⇄ Hữu Nghị.\n• Triển khai đều đặn bán chéo 25% & VIP Airport Fast Track.",
        "• Phát sinh đơn đều từ 8–12 đối tác B2B/CTV mới (0đ nợ xấu).\n• Tỷ trọng đơn ngoài Nha Trang đạt >= 25% tổng đơn.",
    ],
    [
        "Giai đoạn 3: 90 Ngày\n(Tăng tốc High-Ticket)",
        "• Chào gói TRC 2–3 năm, Work Permit, Miễn thị thực 5 năm cho doanh nghiệp FDI.\n• Chuẩn hóa họp P&L & dọn sạch công nợ mỗi Chủ Nhật 15:00.",
        "• Đạt đều 5–8+ hồ sơ High-Ticket/tháng.\n• Biên lợi nhuận gộp tăng >= 20%, sạch công nợ 100%, giữ 5.0★ Google Maps.",
    ],
]


# ==============================================================================
# HELPERS WORD (.DOCX)
# ==============================================================================

NAVY = RGBColor(0x1B, 0x36, 0x5D)
GOLD = RGBColor(0x9E, 0x77, 0x0E)
DARK_TEXT = RGBColor(0x1F, 0x29, 0x37)
MUTED_TEXT = RGBColor(0x4B, 0x55, 0x63)


def set_cell_shading(cell, fill_hex):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=80, bottom=80, left=110, right=110):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color="CBD5E1"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def prevent_row_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def repeat_header_row(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def add_styled_table(doc, headers, rows, col_widths_cm=None, font_size=9):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(table)

    hdr_row = table.rows[0]
    repeat_header_row(hdr_row)
    prevent_row_split(hdr_row)
    for j, h in enumerate(headers):
        cell = hdr_row.cells[j]
        set_cell_shading(cell, "1B365D")
        set_cell_margins(cell, top=90, bottom=90, left=100, right=100)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(h)
        r.bold = True
        r.font.name = "Arial"
        r.font.size = Pt(font_size)
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        if col_widths_cm and j < len(col_widths_cm):
            cell.width = Cm(col_widths_cm[j])

    for i, row_data in enumerate(rows):
        row = table.rows[i + 1]
        prevent_row_split(row)
        bg = "F8FAFC" if i % 2 == 1 else "FFFFFF"
        for j, val in enumerate(row_data):
            cell = row.cells[j]
            set_cell_shading(cell, bg)
            set_cell_margins(cell, top=70, bottom=70, left=100, right=100)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.15
            r = p.add_run(str(val))
            r.font.name = "Arial"
            r.font.size = Pt(font_size)
            r.font.color.rgb = DARK_TEXT
            if j == 0:
                r.bold = True
            if col_widths_cm and j < len(col_widths_cm):
                cell.width = Cm(col_widths_cm[j])

    p_after = doc.add_paragraph()
    p_after.paragraph_format.space_before = Pt(0)
    p_after.paragraph_format.space_after = Pt(4)
    return table


def add_callout(doc, title, body_lines, bg_hex="FEF3C7", border_hex="D97706"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.rows[0].cells[0]
    cell.width = Cm(18.0)
    set_cell_shading(cell, bg_hex)
    set_cell_margins(cell, top=100, bottom=100, left=150, right=140)
    tcPr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{border_hex}"/>'
        f"</w:tcBorders>"
    )
    tcPr.append(borders)
    p0 = cell.paragraphs[0]
    p0.paragraph_format.space_before = Pt(0)
    p0.paragraph_format.space_after = Pt(3)
    rt = p0.add_run(title)
    rt.bold = True
    rt.font.name = "Arial"
    rt.font.size = Pt(10)
    rt.font.color.rgb = NAVY

    for idx, line in enumerate(body_lines):
        p = cell.add_paragraph()
        p.paragraph_format.space_before = Pt(1)
        p.paragraph_format.space_after = Pt(1 if idx < len(body_lines) - 1 else 0)
        p.paragraph_format.line_spacing = 1.15
        r = p.add_run(line)
        r.font.name = "Arial"
        r.font.size = Pt(9.5)
        r.font.color.rgb = DARK_TEXT

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def add_section_h1(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    pPr = p._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="12" w:space="3" w:color="1B365D"/></w:pBdr>'
    )
    pPr.append(pBdr)
    r = p.add_run(text)
    r.bold = True
    r.font.name = "Arial"
    r.font.size = Pt(13.5)
    r.font.color.rgb = NAVY


def add_section_h2(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.bold = True
    r.font.name = "Arial"
    r.font.size = Pt(11)
    r.font.color.rgb = GOLD


def add_body_p(doc, text, bold_prefix=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.18
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        rb.bold = True
        rb.font.name = "Arial"
        rb.font.size = Pt(9.8)
        rb.font.color.rgb = DARK_TEXT
    r = p.add_run(text)
    r.font.name = "Arial"
    r.font.size = Pt(9.8)
    r.font.color.rgb = DARK_TEXT
    return p


def build_docx():
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(1.6)
        sec.bottom_margin = Cm(1.6)
        sec.left_margin = Cm(1.5)
        sec.right_margin = Cm(1.5)
        sec.different_first_page_header_footer = True

        hdr = sec.header.paragraphs[0]
        hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        rh = hdr.add_run("CÔNG TY TNHH EASY TRIP & VISA | ĐỀ ÁN THÀNH LẬP BỘ PHẬN KINH DOANH 2026")
        rh.font.name = "Arial"
        rh.font.size = Pt(8)
        rh.font.color.rgb = MUTED_TEXT

        ftr = sec.footer.paragraphs[0]
        ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rf = ftr.add_run("Tài liệu điều hành nội bộ — 21 Phan Vinh, Vĩnh Nguyên, Nha Trang | MST: 4202051389")
        rf.font.name = "Arial"
        rf.font.size = Pt(8)
        rf.font.color.rgb = MUTED_TEXT

    # --- COVER PAGE ---
    p_brand = doc.add_paragraph()
    p_brand.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_brand.paragraph_format.space_before = Pt(24)
    rb = p_brand.add_run("CÔNG TY TNHH EASY TRIP & VISA (EASY TRIP & VISA CO. LTD)")
    rb.bold = True
    rb.font.name = "Arial"
    rb.font.size = Pt(12)
    rb.font.color.rgb = GOLD

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(16)
    p_title.paragraph_format.space_after = Pt(8)
    rt = p_title.add_run("ĐỀ ÁN THÀNH LẬP & VẬN HÀNH\nBỘ PHẬN KINH DOANH (SALES & BD)\nMÔ HÌNH TINH GỌN 2026")
    rt.bold = True
    rt.font.name = "Arial"
    rt.font.size = Pt(20)
    rt.font.color.rgb = NAVY

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(16)
    rs = p_sub.add_run("Định biên Tinh gọn (01 Quản lý KD B2B & B2C — Không chồng chéo Vận hành) · Lương 8tr + Hoa hồng · Lộ trình 30–60–90 Ngày")
    rs.italic = True
    rs.font.name = "Arial"
    rs.font.size = Pt(10.5)
    rs.font.color.rgb = MUTED_TEXT

    add_styled_table(doc, ["4 Trụ cột Tăng trưởng Chiến lược", "Phạm vi & Định hướng Thực thi"], PILLARS_ROWS, [5.5, 12.5], font_size=9.2)

    add_callout(
        doc,
        "NGUYÊN TẮC TÀI CHÍNH & PHÂN ĐỊNH VAI TRÒ BẮT BUỘC",
        [
            "• Định biên duy nhất tuyển mới: 01 Quản lý Kinh doanh B2B & B2C (Lương cứng 8.000.000đ/tháng + Hoa hồng Lợi nhuận Gộp), phối hợp cùng Bộ phận Vận hành/CSKH hiện có để không chồng chéo tác nghiệp.",
            "• Nguyên tắc 0đ Nợ xấu: Mọi đối tác B2B/CTV mới áp dụng Prepaid 100% hoặc tất toán sạch công nợ trước 15:00 chiều Chủ Nhật hàng tuần.",
            "• Hoa hồng chỉ tính trên Lợi nhuận Gộp của các đơn đã thu đủ 100% tiền, đúng luồng VCB / VRB / BIDV và không bán dưới giá vốn chuẩn.",
        ],
        bg_hex="FEF2F2",
        border_hex="DC2626",
    )
    doc.add_page_break()

    # --- PHẦN 1 ---
    add_section_h1(doc, "PHẦN 1. CƠ CẤU TỔ CHỨC TINH GỌN (01 QUẢN LÝ KD) & MA TRẬN PHỐI HỢP (RACI)")
    add_styled_table(doc, ["Bộ phận / Vị trí", "Định biên", "Trách nhiệm cốt lõi (Không chồng chéo)"], ORG_ROWS, [5.5, 2.5, 10.0], font_size=9)
    add_section_h2(doc, "1.1. Ma trận Phối hợp Liên phòng ban (R = Thực hiện | A = Chịu trách nhiệm cuối | C = Tham vấn | I = Nhận tin)")
    add_styled_table(doc, ["Đầu mục công việc", "Quản lý KD B2B&B2C", "Vận hành/CSKH", "Kế toán", "Giám đốc/CT"], RACI_ROWS, [7.6, 2.8, 2.6, 2.4, 2.6], font_size=8.6)

    # --- PHẦN 2 ---
    add_section_h1(doc, "PHẦN 2. MÔ TẢ CÔNG VIỆC (JD), TIÊU CHUẨN TUYỂN DỤNG & BÀI TEST ĐẦU VÀO")
    add_section_h2(doc, "2.1. Vị trí duy nhất: Quản lý Kinh doanh B2B & B2C (01 người)")
    add_body_p(doc, "Lập danh sách tối thiểu 30 đối tác B2B mới/tuần (Khách sạn, Resort, Công ty lữ hành, Cộng đồng Expat, Doanh nghiệp FDI); ký kết hợp tác không công nợ; trực tiếp tư vấn chốt mảng High-Ticket (TRC 2–3 năm, Work Permit, Miễn thị thực 5 năm); triển khai chiến dịch tái mua B2C T-10 ngày & bán chéo 25%; phối hợp bàn giao cho Vận hành/CSKH hiện có thực thi và bảo vệ giá sàn.", bold_prefix="• Nhiệm vụ chính: ")
    add_body_p(doc, "1.5–2 năm kinh nghiệm Quản lý Kinh doanh / BD (ưu tiên Du lịch, Khách sạn, Visa/FDI); tiếng Anh thương thảo thành thạo (biết thêm tiếng Nga hoặc Hàn là lợi thế lớn).", bold_prefix="• Yêu cầu: ")

    add_section_h2(doc, "2.2. Bài Test Đầu vào Bắt buộc trước khi Nhận việc (Đạt >= 80/100 điểm)")
    add_body_p(doc, "(1) Phân tuyến cửa khẩu Bờ Y vs Mộc Bài vs Đà Nẵng–Lao Bảo & ngoại lệ Visa Campuchia online không làm được cho Kazakhstan (30đ); (2) Phân luồng VCB công ty (xuất hóa đơn / khách VN đặt hộ — bán đúng giá) vs VRB (khách Nga chuyển công ty) vs BIDV cá nhân (không hóa đơn / giảm giá) (30đ); (3) Roleplay chốt High-Ticket B2B / chào khách sạn & chiến dịch tái mua B2C T-10 ngày (40đ).")

    # --- PHẦN 3 ---
    add_section_h1(doc, "PHẦN 3. CHÍNH SÁCH LƯƠNG CỨNG, THANG HOA HỒNG & HỆ THỐNG KPI")
    add_styled_table(doc, ["Vị trí", "Lương cứng (NĐ 399/2026 & CV 2813)", "Thang Hoa hồng Lợi nhuận Gộp", "Thưởng Mở mới B2B & High-Ticket"], COMPENSATION_ROWS, [3.6, 4.2, 5.0, 5.2], font_size=8.6)
    add_section_h2(doc, "3.1. Hệ thống Chỉ số KPI Đánh giá")
    add_styled_table(doc, ["Nhóm KPI", "Chỉ số đo lường", "Mục tiêu chuẩn (Target)", "Trọng số"], KPI_ROWS, [3.8, 6.2, 5.4, 2.6], font_size=8.6)

    # --- PHẦN 4 ---
    add_section_h1(doc, "PHẦN 4. CHÍNH SÁCH ĐỐI TÁC B2B / CTV MỚI & QUY TẮC THANH TOÁN")
    add_styled_table(doc, ["Hạng Đối tác", "Đối tượng áp dụng", "Quyền lợi & Chiết khấu", "Điều kiện Thanh toán (0đ Nợ xấu)"], B2B_POLICY_ROWS, [3.2, 3.8, 4.5, 6.5], font_size=8.6)

    add_callout(
        doc,
        "QUY TẮC PHÂN LUỒNG TÀI KHOẢN NGÂN HÀNG (BẮT BUỘC VỚI TOÀN BỘ TEAM SALES)",
        [
            "• Luôn hỏi khách lẻ có muốn XUẤT HÓA ĐƠN không:",
            "  1) Xuất hóa đơn HOẶC Khách người Việt Nam đặt cho người nước ngoài (lấy uy tín) -> Vietcombank Công ty 1068582577 & BẮT BUỘC BÁN ĐÚNG GIÁ NIÊM YẾT.",
            "  2) Khách người Nga chuyển vào tài khoản công ty -> Cung cấp tài khoản VRB của công ty.",
            "  3) Không xuất hóa đơn HOẶC có áp dụng giảm giá -> Thu ngoài qua BIDV cá nhân 8836142054 (LY VIET HOANG) hoặc tiền mặt VND/USD/USDT.",
        ],
    )
    add_section_h2(doc, "4.1. Ngưỡng Giá Vốn Chuẩn cần Bảo vệ (Không bán dưới giá sàn)")
    add_styled_table(doc, ["Hạng mục dịch vụ gốc", "Giá vốn chuẩn (Nội bộ)", "Lưu ý Sales cần nhớ"], COGS_FLOOR_ROWS, [6.2, 4.4, 7.4], font_size=8.8)

    # --- PHẦN 5 ---
    add_section_h1(doc, "PHẦN 5. QUY TRÌNH SALES CHUẨN (PLAYBOOK) & KỊCH BẢN THỰC CHIẾN")
    add_section_h2(doc, "5.1. Quy trình Sales B2C (6 Bước) & B2B (6 Bước)")
    add_body_p(doc, "1) Phản hồi <5p & hỏi đủ 5 thông tin -> 2) Phân tuyến & chống Overstay (hộ chiếu >=6 tháng; chặn Visa Cam online với Kazakhstan) -> 3) Báo giá đúng thị trường + upsell Fast Track / Multi / trẻ <9T (1.480k) / bán chéo 25% -> 4) Xin sơ đồ Scheme & Lock ghế ô trắng -> 5) Hỏi xuất hóa đơn & thu đúng TK VCB/VRB/BIDV trước 14:00 (vé xe) hoặc 09:10 (E-Visa cấp 3 ngày sau) -> 6) Lưu hạn visa mới vào CRM để nhắc lại T-10 ngày.", bold_prefix="• Quy trình B2C: ")
    add_body_p(doc, "1) Lập danh sách mục tiêu (Hotel/Resort/Tour/FDI) -> 2) Tiếp cận kèm hồ sơ năng lực & cam kết trả E-Visa 11:30 -> 3) Khảo sát nhu cầu Visa Run/Fast Track/TRC/WP -> 4) Ký thỏa thuận Prepaid / tất toán trước Chủ Nhật 15:00 -> 5) Theo sát đơn đầu tiên hoàn hảo -> 6) Chốt đối soát Chủ Nhật & mở rộng.", bold_prefix="• Quy trình B2B: ")

    add_section_h2(doc, "5.2. 4 Kịch bản Chốt đơn & Tiếp cận Thực chiến")
    add_body_p(doc, "Sau khi chốt gói 90D: 'Nếu anh/chị có kế hoạch bay quốc tế trong 3 tháng tới, nâng cấp lên Multi Entry (+1.000.000đ) và đặt kèm VIP Fast Track sân bay sẽ tiết kiệm 45–60 phút xếp hàng nhập cảnh.'", bold_prefix="1) Kịch bản Upsell B2C: ")
    add_body_p(doc, "'Chào [Tên], Easy Trip & Visa nhận thấy visa Việt Nam của bạn sẽ hết hạn sau 10 ngày nữa ([Ngày]). Để tránh Overstay và giữ trước giường tầng dưới đẹp (A1/B1/A3/B3), bạn có thể đặt lịch ngay hôm nay với ưu đãi khách hàng thân thiết.'", bold_prefix="2) Kịch bản Tái mua T-10 ngày: ")
    add_body_p(doc, "'Em từ Công ty TNHH Easy Trip & Visa (21 Phan Vinh, Nha Trang — MST 4202051389). Bên em chuyên Visa Run, E-Visa khẩn trả đúng hẹn 11:30 và VIP Fast Track sân bay Cam Ranh; có xuất hóa đơn VCB đầy đủ và hoa hồng minh bạch đối soát hàng tuần cho bộ phận lễ tân/đặt phòng.'", bold_prefix="3) Kịch bản Chào Khách sạn / Resort: ")
    add_body_p(doc, "'Easy Trip & Visa cung cấp trọn gói Giấy phép lao động (Work Permit), Thẻ tạm trú 2–3 năm (TRC) và E-Visa chuyên gia cho doanh nghiệp FDI; đầy đủ pháp nhân xuất hóa đơn VAT và theo dõi tiến độ minh bạch.'", bold_prefix="4) Kịch bản Chào Doanh nghiệp FDI (TRC / Work Permit): ")

    # --- PHẦN 6 ---
    add_section_h1(doc, "PHẦN 6. LỘ TRÌNH TRIỂN KHAI 30 – 60 – 90 NGÀY")
    add_styled_table(doc, ["Giai đoạn", "Hành động trọng tâm", "Mục tiêu đầu ra cần đạt"], ROADMAP_ROWS, [3.6, 8.2, 6.2], font_size=8.6)

    # --- PHẦN 7 ---
    add_section_h1(doc, "PHẦN 7. HỆ SINH THÁI CÔNG CỤ & NHỊP BÁO CÁO P&L CHỦ NHẬT 15:00")
    add_body_p(doc, "Gom 5 kênh chat (Telegram, Meta FB/IG, WhatsApp, Zalo OA, Web); nhân viên Sales tra cứu bảng giá/quy tắc qua tab 'Vận Hành & Đào Tạo AI'.", bold_prefix="• Co-Pilot Studio & Staff AI: ")
    add_body_p(doc, "Ghi nhận đơn hàng, kiểm soát đối soát dòng tiền VCB / VRB / BIDV và nhắc khách hết hạn visa T-10 ngày lúc 09:00 sáng hàng ngày.", bold_prefix="• Lark Base, PnL Dashboard & Cronjob visa_reminder.py: ")
    add_body_p(doc, "Họp nhanh 10 phút lúc 09:00 hàng ngày (soát hồ sơ đăng ký E-Visa lúc 09:10 cho khách cấp 3 ngày sau). Họp Báo cáo P&L Bộ phận Kinh doanh định kỳ 1 tuần/lần lúc 15:00 (3:00 chiều) ngày Chủ Nhật — bắt buộc sạch 100% công nợ trước 15:00 chiều Chủ Nhật.", bold_prefix="• Nhịp họp & Báo cáo P&L: ")

    doc.save(str(OUT_DOCX))
    print(f"[OK] Saved Word DOCX: {OUT_DOCX} ({OUT_DOCX.stat().st_size:,} bytes)")


# ==============================================================================
# HTML & PDF EXPORT
# ==============================================================================

def html_table(headers, rows, small=False):
    cls = ' class="tbl-sm"' if small else ""
    ths = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    trs = []
    for row in rows:
        tds = []
        for idx, val in enumerate(row):
            esc = html.escape(str(val)).replace("\n", "<br>")
            if idx == 0:
                tds.append(f"<td><strong>{esc}</strong></td>")
            else:
                tds.append(f"<td>{esc}</td>")
        trs.append("<tr>" + "".join(tds) + "</tr>")
    return f"<table{cls}><thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table>"


def build_html_and_pdf():
    html_doc = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<title>Đề Án Thành Lập Bộ Phận Kinh Doanh 2026 | Easy Trip & Visa</title>
<style>
  @page {{ size: A4; margin: 14mm 12mm 15mm 12mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Arial, "Segoe UI", Tahoma, sans-serif; color: #1f2937; font-size: 9.5pt; line-height: 1.42; margin: 0; padding: 0; }}
  .cover {{ text-align: center; padding: 26px 18px 18px; border: 2px solid #1b365d; border-radius: 10px; background: linear-gradient(180deg, #f8fafc 0%, #ffffff 100%); margin-bottom: 18px; page-break-after: always; }}
  .brand {{ color: #9e770e; font-weight: 700; font-size: 11.5pt; letter-spacing: 0.6px; }}
  .title {{ color: #1b365d; font-size: 19.5pt; font-weight: 800; margin: 14px 0 8px; line-height: 1.25; }}
  .subtitle {{ color: #4b5563; font-style: italic; font-size: 10.5pt; margin-bottom: 18px; }}
  h2 {{ color: #1b365d; font-size: 13pt; border-bottom: 2px solid #1b365d; padding-bottom: 4px; margin: 18px 0 8px; page-break-after: avoid; }}
  h3 {{ color: #9e770e; font-size: 10.5pt; margin: 12px 0 6px; page-break-after: avoid; }}
  p {{ margin: 4px 0 7px; }}
  ul {{ margin: 4px 0 8px 18px; padding: 0; }}
  li {{ margin-bottom: 3px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 6px 0 12px; font-size: 8.4pt; }}
  .tbl-sm {{ font-size: 7.9pt; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 5px 6px; vertical-align: top; text-align: left; }}
  th {{ background: #1b365d; color: #ffffff; font-weight: 700; }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  tr {{ page-break-inside: avoid; }}
  .callout {{ background: #fef3c7; border-left: 5px solid #d97706; padding: 8px 12px; margin: 8px 0 12px; border-radius: 4px; page-break-inside: avoid; text-align: left; }}
  .callout-red {{ background: #fef2f2; border-left: 5px solid #dc2626; padding: 8px 12px; margin: 8px 0 12px; border-radius: 4px; page-break-inside: avoid; text-align: left; }}
  .callout-title {{ font-weight: 700; color: #1b365d; margin-bottom: 4px; }}
</style>
</head>
<body>
<div class="cover">
  <div class="brand">CÔNG TY TNHH EASY TRIP &amp; VISA (EASY TRIP &amp; VISA CO. LTD)</div>
  <div class="title">ĐỀ ÁN THÀNH LẬP &amp; VẬN HÀNH<br>BỘ PHẬN KINH DOANH (SALES &amp; BD)<br>MÔ HÌNH TINH GỌN 2026</div>
  <div class="subtitle">Định biên Tinh gọn (01 Quản lý KD B2B &amp; B2C — Không chồng chéo Vận hành) · Lương 8tr + Hoa hồng · Lộ trình 30–60–90 Ngày</div>
  {html_table(["4 Trụ cột Tăng trưởng Chiến lược", "Phạm vi & Định hướng Thực thi"], PILLARS_ROWS)}
  <div class="callout-red">
    <div class="callout-title">NGUYÊN TẮC TÀI CHÍNH &amp; PHÂN ĐỊNH VAI TRÒ BẮT BUỘC</div>
    • Định biên duy nhất tuyển mới: <strong>01 Quản lý Kinh doanh B2B &amp; B2C</strong> (Lương cứng <strong>8.000.000đ/tháng</strong> + Hoa hồng Lợi nhuận Gộp), phối hợp cùng Vận hành/CSKH hiện có để không chồng chéo.<br>
    • <strong>Nguyên tắc 0đ Nợ xấu:</strong> Đối tác B2B/CTV mới áp dụng Prepaid 100% hoặc tất toán sạch công nợ <strong>trước 15:00 chiều Chủ Nhật hàng tuần</strong>.<br>
    • Hoa hồng chỉ tính trên <strong>Lợi nhuận Gộp đã thu đủ 100% tiền</strong>, đúng luồng VCB / VRB / BIDV và không bán dưới giá vốn chuẩn.
  </div>
</div>

<h2>PHẦN 1. CƠ CẤU TỔ CHỨC TINH GỌN (01 QUẢN LÝ KD) &amp; MA TRẬN PHỐI HỢP (RACI)</h2>
{html_table(["Bộ phận / Vị trí", "Định biên", "Trách nhiệm cốt lõi (Không chồng chéo)"], ORG_ROWS)}
<h3>1.1. Ma trận Phối hợp Liên phòng ban (R = Thực hiện | A = Chịu trách nhiệm cuối | C = Tham vấn | I = Nhận tin)</h3>
{html_table(["Đầu mục công việc", "Quản lý KD B2B&B2C", "Vận hành/CSKH", "Kế toán", "Giám đốc/CT"], RACI_ROWS, small=True)}

<h2>PHẦN 2. MÔ TẢ CÔNG VIỆC (JD), TIÊU CHUẨN TUYỂN DỤNG &amp; BÀI TEST ĐẦU VÀO</h2>
<ul>
  <li><strong>Quản lý Kinh doanh B2B &amp; B2C (01 người):</strong> Lập danh sách tối thiểu 30 đối tác B2B mới/tuần (Hotel, Resort, Tour, Expat, FDI); ký hợp tác không công nợ; trực tiếp chốt mảng High-Ticket (TRC 2–3 năm, Work Permit, Miễn thị thực 5 năm); triển khai chiến dịch tái mua B2C T-10 ngày &amp; bán chéo 25%; phối hợp bàn giao cho Vận hành/CSKH hiện có thực thi và bảo vệ giá sàn. Yêu cầu: 1.5–2 năm kinh nghiệm Quản lý KD/BD, tiếng Anh thương thảo tốt (biết Nga/Hàn là lợi thế).</li>
  <li><strong>Bài Test Đầu vào (Đạt &gt;= 80/100đ):</strong> (1) Phân tuyến cửa khẩu &amp; ngoại lệ Visa Campuchia online trừ Kazakhstan (30đ); (2) Phân luồng VCB/VRB/BIDV &amp; bảo vệ giá vốn (30đ); (3) Roleplay chốt High-Ticket B2B / chào khách sạn &amp; chiến dịch tái mua B2C T-10d (40đ).</li>
</ul>

<h2>PHẦN 3. CHÍNH SÁCH LƯƠNG CỨNG, THANG HOA HỒNG &amp; HỆ THỐNG KPI</h2>
{html_table(["Vị trí", "Lương cứng (NĐ 399/2026 & CV 2813)", "Thang Hoa hồng Lợi nhuận Gộp", "Thưởng Mở mới B2B & High-Ticket"], COMPENSATION_ROWS, small=True)}
<h3>3.1. Hệ thống Chỉ số KPI Đánh giá</h3>
{html_table(["Nhóm KPI", "Chỉ số đo lường", "Mục tiêu chuẩn (Target)", "Trọng số"], KPI_ROWS)}

<h2>PHẦN 4. CHÍNH SÁCH ĐỐI TÁC B2B / CTV MỚI &amp; QUY TẮC THANH TOÁN</h2>
{html_table(["Hạng Đối tác", "Đối tượng áp dụng", "Quyền lợi & Chiết khấu", "Điều kiện Thanh toán (0đ Nợ xấu)"], B2B_POLICY_ROWS, small=True)}
<div class="callout">
  <div class="callout-title">QUY TẮC PHÂN LUỒNG TÀI KHOẢN NGÂN HÀNG (BẮT BUỘC VỚI TEAM SALES)</div>
  Luôn hỏi khách lẻ có muốn <strong>XUẤT HÓA ĐƠN</strong> không:<br>
  • <strong>Xuất hóa đơn</strong> HOẶC <strong>Khách Việt Nam đặt cho người nước ngoài (lấy uy tín)</strong> → <strong>Vietcombank Công ty 1068582577</strong> &amp; <strong>BẮT BUỘC BÁN ĐÚNG GIÁ NIÊM YẾT</strong>.<br>
  • <strong>Khách người Nga</strong> chuyển vào tài khoản công ty → Cung cấp <strong>tài khoản VRB công ty</strong>.<br>
  • <strong>Không xuất hóa đơn</strong> HOẶC <strong>có giảm giá</strong> → Thu ngoài qua <strong>BIDV cá nhân 8836142054 (LY VIET HOANG)</strong> hoặc tiền mặt VND/USD/USDT.
</div>
<h3>4.1. Ngưỡng Giá Vốn Chuẩn cần Bảo vệ (Không bán dưới giá sàn)</h3>
{html_table(["Hạng mục dịch vụ gốc", "Giá vốn chuẩn (Nội bộ)", "Lưu ý Sales cần nhớ"], COGS_FLOOR_ROWS)}

<h2>PHẦN 5. QUY TRÌNH SALES CHUẨN (PLAYBOOK) &amp; KỊCH BẢN THỰC CHIẾN</h2>
<ul>
  <li><strong>Quy trình B2C (6 bước):</strong> (1) Phản hồi &lt;5p &amp; hỏi đủ 5 thông tin → (2) Phân tuyến &amp; chống Overstay (chặn Visa Cam online cho Kazakhstan) → (3) Báo giá + upsell Fast Track / Multi / trẻ &lt;9T (1.480k) / bán chéo 25% → (4) Xin sơ đồ Scheme &amp; Lock ghế → (5) Hỏi hóa đơn &amp; thu đúng TK VCB/VRB/BIDV trước 14:00 (xe) / 09:10 (đăng ký E-Visa trước 3 ngày) → (6) Lưu hạn visa mới vào CRM để nhắc T-10 ngày.</li>
  <li><strong>Quy trình B2B (6 bước):</strong> (1) Lập danh sách Hotel/Resort/Tour/FDI → (2) Tiếp cận kèm cam kết trả E-Visa 11:30 → (3) Khảo sát nhu cầu → (4) Ký thỏa thuận Prepaid / tất toán trước Chủ Nhật 15:00 → (5) Chăm sóc đơn đầu tiên hoàn hảo → (6) Chốt đối soát Chủ Nhật &amp; mở rộng.</li>
  <li><strong>4 Kịch bản thực chiến:</strong> (1) Upsell Multi + VIP Fast Track; (2) Nhắn tái mua T-10 ngày giữ giường tầng dưới; (3) Chào lễ tân khách sạn/resort xuất hóa đơn VCB &amp; hoa hồng tuần; (4) Chào gói Work Permit &amp; TRC 2–3 năm cho doanh nghiệp FDI.</li>
</ul>

<h2>PHẦN 6. LỘ TRÌNH TRIỂN KHAI 30 – 60 – 90 NGÀY</h2>
{html_table(["Giai đoạn", "Hành động trọng tâm", "Mục tiêu đầu ra cần đạt"], ROADMAP_ROWS)}

<h2>PHẦN 7. HỆ SINH THÁI CÔNG CỤ &amp; NHỊP BÁO CÁO P&amp;L CHỦ NHẬT 15:00</h2>
<ul>
  <li><strong>Co-Pilot Studio &amp; Staff AI:</strong> Gom 5 kênh chat (Telegram, Meta FB/IG, WhatsApp, Zalo OA, Web); tra cứu bảng giá/quy tắc qua tab <em>Vận Hành &amp; Đào Tạo AI</em>.</li>
  <li><strong>Lark Base, PnL Dashboard &amp; Cronjob visa_reminder.py:</strong> Ghi đơn, đối soát VCB/VRB/BIDV, nhắc khách T-10 ngày lúc 09:00 sáng hàng ngày.</li>
  <li><strong>Nhịp họp &amp; Báo cáo:</strong> Họp nhanh 10 phút lúc 09:00 hàng ngày; <strong>Báo cáo P&amp;L Bộ phận Kinh doanh định kỳ 1 tuần/lần lúc 15:00 (3:00 chiều) ngày Chủ Nhật — bắt buộc sạch 100% công nợ trước 15:00 chiều Chủ Nhật</strong>.</li>
</ul>
</body>
</html>
"""
    OUT_HTML.write_text(html_doc, encoding="utf-8")
    print(f"[OK] Saved Print HTML: {OUT_HTML} ({OUT_HTML.stat().st_size:,} bytes)")

    browser = next((p for p in EDGE_PATHS if Path(p).exists()), None)
    if not browser:
        raise FileNotFoundError("Không tìm thấy Microsoft Edge hoặc Google Chrome để xuất PDF!")

    cmd = [
        browser,
        "--headless",
        "--disable-gpu",
        "--no-sandbox",
        "--no-pdf-header-footer",
        f"--print-to-pdf={OUT_PDF}",
        OUT_HTML.as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    if res.returncode != 0 or not OUT_PDF.exists():
        raise RuntimeError(f"Edge PDF export failed (code={res.returncode}): {res.stderr}")
    OUT_HTML.unlink(missing_ok=True)
    print(f"[OK] Saved PDF: {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes)")


def main():
    build_docx()
    build_html_and_pdf()


if __name__ == "__main__":
    main()
