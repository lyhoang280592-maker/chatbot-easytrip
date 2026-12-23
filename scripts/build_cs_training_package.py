r"""
build_cs_training_package.py
Trích xuất mốc thời gian tin nhắn thực tế từ SQLite CRM (easytrip_chat.db)
và Bộ Q&A chuẩn 2026 (master_qa_standard_2026.json) để xuất bộ tài liệu đào tạo CSKH:
  1. Word (.docx): c:\Projects\SOP_CSKH_QA_CHUAN_VA_BANG_GIA_EASYTRIP_2026.docx
  2. PDF  (.pdf) : c:\Projects\SOP_CSKH_QA_CHUAN_VA_BANG_GIA_EASYTRIP_2026.pdf
"""

import html
import json
import re
import sqlite3
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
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
DB_PATH = BACKEND_DIR / "easytrip_chat.db"
QA_PATH = BACKEND_DIR / "data" / "training_knowledge" / "master_qa_standard_2026.json"

OUT_DOCX = ROOT_DIR / "SOP_CSKH_QA_CHUAN_VA_BANG_GIA_EASYTRIP_2026.docx"
OUT_HTML = BACKEND_DIR / "docs" / "SOP_CSKH_QA_CHUAN_VA_BANG_GIA_EASYTRIP_2026.html"
OUT_PDF = ROOT_DIR / "SOP_CSKH_QA_CHUAN_VA_BANG_GIA_EASYTRIP_2026.pdf"

EDGE_PATHS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]


# ==============================================================================
# 1. TRÍCH XUẤT MỐC TIN NHẮN THỰC TẾ TỪ LỊCH SỬ CHAT (GMT+7)
# ==============================================================================

def collect_chat_milestones():
    milestone_samples = {}
    if not DB_PATH.exists():
        return milestone_samples

    con = sqlite3.connect(str(DB_PATH))
    cur = con.cursor()
    rows = cur.execute(
        "SELECT platform, content, created_at FROM chat_messages "
        "WHERE content IS NOT NULL AND created_at IS NOT NULL"
    ).fetchall()
    con.close()

    patterns = {
        "bus_plate": (r"(bus number|79[A-Z]\s*-\s*\d|wifi:\s*\d)", "Gửi biển số xe & mật khẩu Wi-Fi"),
        "exit_stamp": (r"(exit stamp|dấu xuất cảnh|штамп|send.*stamp)", "Thu ảnh dấu xuất cảnh Việt Nam"),
        "pickup_msg": (r"(21:15|21:30|40 hòn chồng|trần phú)", "Nhắn điểm đón & giờ xuất bến"),
        "review_msg": (r"(g\.page/r/|review|отзыв)", "Xin đánh giá Google Maps 5.0★"),
    }
    for key, (pat, label) in patterns.items():
        rx = re.compile(pat, re.I)
        hrs = Counter()
        cnt = 0
        for _plat, content, ts in rows:
            if rx.search(content):
                cnt += 1
                s = str(ts).replace("T", " ").split(".")[0].rstrip("Z")
                try:
                    dt = datetime.strptime(s, "%Y-%m-%d %H:%M:%S") + timedelta(hours=7)
                    hrs[dt.hour] += 1
                except Exception:
                    pass
        top_hrs = ", ".join(f"{h:02d}h ({c})" for h, c in hrs.most_common(3))
        milestone_samples[key] = {"label": label, "matches": cnt, "top_hours": top_hrs}
    return milestone_samples


def load_master_qa():
    with open(QA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


# ==============================================================================
# 2. DỮ LIỆU CHUẨN HÓA CHO CÁC BẢNG
# ==============================================================================

WORK_ROUTING_ROWS = [
    [
        "1. Tiếp nhận & Sàng lọc 5 thông tin",
        "Hỏi đủ 5 thông tin (Quốc tịch, Hạn visa, Thành phố, Gói 45D/90D, SĐT); phân tuyến đúng cửa khẩu; tính ngày đi <= T_expiry - 1 ngày",
        "Văn phòng 21 Phan Vinh / Trực online",
        "Từ: Khách hàng đa kênh",
        "Co-Pilot Studio (Telegram, FB/IG, WhatsApp, Zalo OA, Web)",
    ],
    [
        "2. Sơ đồ ghế & Khóa ghế xe buýt",
        "Gửi lệnh Scheme [Ngày] - [Dịch vụ], chỉ chọn ghế ô TRẮNG (tránh ô tô vàng; KHÔNG có A11/B11 hay 13–20), gửi Lock [Ghế] [Kênh] đúng Topic",
        "Telegram Nhóm 'EasyTrip booking BUS'",
        "Từ/Đến: Nhà xe & Điều phối xe",
        "Telegram (Topic #General & [Ngày] - [Tuyến])",
    ],
    [
        "3. Gửi Biển số xe & Wi-Fi (08:45–12:00)",
        "Nhận biển số (79H-... / 79F-...) từ nhà xe -> nhắn khách Biển số + Wi-Fi 19002679 + Số ghế + Link Google Maps điểm đón",
        "Chat 1-1 với khách hàng",
        "Từ: Nhà xe -> Gửi: Khách hàng",
        "Telegram / WhatsApp / Meta / Zalo",
    ],
    [
        "4. [MỐC ĐỎ] Thu tiền, Đối soát & Phân luồng đúng Tài khoản Ngân hàng",
        "Hỏi rõ khách muốn xuất hóa đơn không để phân luồng đúng TK:\n• Xuất hóa đơn HOẶC Khách VN đặt cho người nước ngoài (lấy uy tín) -> Vietcombank Công ty 1068582577 & BẮT BUỘC bán đúng giá niêm yết.\n• Khách người Nga chuyển công ty -> Tài khoản VRB công ty.\n• Không xuất hóa đơn HOẶC có giảm giá -> BIDV cá nhân 8836142054 (LY VIET HOANG) hoặc TM/USD/USDT.\nTrước 14:00: kiểm số dư, đóng MỘC ĐỎ Receipt gửi khách, cập nhật 'Đã tt'.",
        "Văn phòng 21 Phan Vinh & App Ngân hàng",
        "Khách lẻ / Khách VN đặt hộ -> VCB / VRB / BIDV theo quy tắc xuất hóa đơn & giá",
        "VCB Digibiz, VRB, BIDV SmartBanking, Telegram, Lark Base",
    ],
    [
        "5. Đăng ký E-Visa trên Cổng DVC BCA (09:10)",
        "Lúc 09:10 hàng ngày: đăng ký E-Visa trên Cổng DVC Bộ Công An cho các khách hàng sẽ cấp visa vào 3 ngày sau (BẮT BUỘC thu tiền trước thời điểm đó) & ghi mã lên Lark Base",
        "Cổng DVC Bộ Công An & Lark Base",
        "NV Vận hành đăng ký & lưu mã",
        "Cổng DVC Bộ Công An, Lark Base",
    ],
    [
        "6. Đẩy nhanh E-Visa khẩn",
        "Việc đẩy nhanh E-Visa khẩn do Quản lý và Bộ phận Điều hành trực tiếp thực hiện linh hoạt theo tình hình thực tế",
        "Kênh điều hành nội bộ",
        "Quản lý & Bộ phận Điều hành chủ trì thực hiện",
        "Zalo / Telegram / Cổng DVC",
    ],
    [
        "7. Thu dấu xuất cảnh (08:00) & Trả E-Visa (11:30)",
        "Ngày khách ở biên giới (Ngày đi + 1): thu ảnh dấu xuất cảnh VN trước 08:00; đảm bảo trả 100% E-Visa PDF trước 11:30 (nhắc in A4 ở Mộc Bài / PDF ở Bờ Y). Quá 11:30 kích hoạt khẩn cấp",
        "Chat 1-1 với khách hàng",
        "Từ: Khách & Điều hành -> Đến: Khách",
        "Telegram / WhatsApp / Meta / Zalo",
    ],
    [
        "8. Đón chiều về (09:30 / 13:00) & Xin Review 5.0★",
        "Xác nhận khách lên xe về (09:30 45D / 13:00 90D); nếu kẹt hàng báo tài xế đợi; gửi link Google Maps xin 5.0★ & ưu đãi giảm 25% hệ sinh thái",
        "EasyTrip booking BUS & Chat 1-1",
        "Giữa: Tài xế <-> CSKH <-> Khách hàng",
        "Telegram / WhatsApp / Google Maps",
    ],
    [
        "9. Báo cáo P&L Hàng tuần (15:00 Chủ Nhật)",
        "Báo cáo P&L định kỳ 1 tuần/lần vào lúc 15:00 (3:00 chiều) ngày Chủ Nhật. Trước 15:00 chiều Chủ Nhật BẮT BUỘC phải sạch toàn bộ công nợ trong bảng P&L",
        "Văn phòng 21 Phan Vinh & Hệ thống tài chính",
        "Kế toán / Quản lý -> Chủ tịch Lý Việt Hoàng",
        "Lark Base, PnL Dashboard",
    ],
]

TIMELINE_ROWS = [
    ["06:00 – 07:30 (Ngày ở biên giới)", "Visa Run Bờ Y / Mộc Bài", "Xác nhận xe đã đến cửa khẩu an toàn; nhắn khách hướng dẫn xếp hàng làm thủ tục xuất cảnh VN.", "EasyTrip booking BUS -> Khách"],
    ["08:00 sáng ngày khách ở biên giới (Ngày đi + 1) [MỐC ĐỎ #1]", "Visa Run 90D & E-Visa", "100% khách hàng đăng ký visa BẮT BUỘC gửi ảnh dấu xuất cảnh Việt Nam trước 08:00 sáng. Quá 08:00 chưa gửi -> gọi điện/WA ngay.", "Khách -> CSKH -> Điều hành"],
    ["08:45 – 12:00 (Ngày khởi hành)", "Xe buýt tối nay", "Nhận Biển số xe (79H-... / 79F-...) từ nhà xe trên Telegram -> nhắn khách Biển số + Wi-Fi 19002679 + Ghế + Link Maps điểm đón.", "Nhà xe -> CSKH -> Khách"],
    ["09:10 sáng hàng ngày [MỐC ĐỎ #2]", "E-Visa (Cổng DVC BCA)", "Đăng ký E-Visa trên Cổng DVC Bộ Công An cho những khách hàng sẽ cấp visa vào 3 ngày sau, và BẮT BUỘC thu tiền trước thời điểm đó. Đẩy khẩn do Quản lý & Điều hành thực hiện theo thực tế.", "CSKH / Điều hành -> DVC BCA"],
    ["09:30 (Ngày ở biên giới)", "Visa Run 45D Lào", "Xác nhận 100% khách 45D Lào đã đóng dấu miễn thị thực xong và lên xe quay về Nha Trang.", "EasyTrip booking BUS"],
    ["11:30 sáng ngày khách ở biên giới [MỐC ĐỎ #3]", "E-Visa khẩn / 90D", "Đảm bảo 100% khách được trả file PDF E-Visa (Mộc Bài IN GIẤY A4; Bờ Y dùng PDF điện thoại & kiểm tra dấu). Nếu khách nào bị trễ E-Visa -> PHẢI kích hoạt quy trình khẩn cấp!", "Quản lý & Điều hành -> Khách"],
    ["13:00 – 13:30 (Ngày ở biên giới)", "Visa Run 90D & Mộc Bài", "Xác nhận 100% khách lên xe quay về Nha Trang. Nếu kẹt hàng chờ -> báo tài xế giữ xe & nhắn trấn an khách.", "EasyTrip booking BUS + Tài xế"],
    ["13:30 – 15:00 (Ngày ở biên giới)", "Hậu kiểm & Bán chéo", "Gửi tin cảm ơn + Link đánh giá Google Maps 5.0★ + thông tin ưu đãi giảm 25% hệ sinh thái.", "Telegram / WA / FB / Zalo"],
    ["Trước 14:00 (Ngày khởi hành) [MỐC ĐỎ #4]", "Cut-off Thanh toán", "Hạn chót thanh toán vé xe tối nay; đối soát đúng TK (VCB / VRB / BIDV); đóng dấu MỘC ĐỎ Receipt gửi khách; chốt sơ đồ ghế cuối.", "VCB / VRB / BIDV -> Telegram"],
    ["20:30 – 20:45 (Tối ngày khởi hành)", "Nhắc đón xe buýt", "Nhắn nhắc khách ra điểm đón trước 15 phút, mang hộ chiếu gốc, bút viết và tiền mặt lệ phí cửa khẩu.", "CSKH -> Khách"],
    ["21:15 – 21:45 (Tối ngày khởi hành)", "Điểm danh xuất bến", "Điểm danh tại Số 4 Trần Phú (21:15) & 40 Hòn Chồng (21:30); thu tiền mặt khách cũ Telegram (45D 1.150k / 90D 3.000k).", "Tài xế + Điều phối tối"],
    ["15:00 chiều Chủ Nhật (Hàng tuần)", "Báo cáo P&L tuần", "Báo cáo P&L 1 tuần/lần lúc 15:00 chiều Chủ Nhật. Trước 15:00 chiều Chủ Nhật phải xử lý sạch toàn bộ công nợ trong bảng P&L.", "Kế toán / Quản lý -> Chủ tịch"],
]

COGS_ROWS = [
    ["Xe buýt Nha Trang ⇄ Viêng Chăn / Bờ Y (Lào) — 45 ngày", "1.000.000đ", "Gói 45 ngày miễn thị thực"],
    ["Xe buýt Nha Trang ⇄ Viêng Chăn / Bờ Y (có làm E-Visa)", "1.100.000đ", "Đồng giá cho tuyến Bờ Y có làm E-Visa"],
    ["Xe buýt Nha Trang ⇄ Campuchia (Mộc Bài) — 45D & 90D có làm E-Visa", "1.100.000đ", "Đồng giá cho tuyến Mộc Bài"],
    ["Xe buýt Đà Nẵng ⇄ Lao Bảo (xe không làm E-Visa)", "850.000đ", "Xe thuần chạy ban ngày trong ngày"],
    ["Xe TP.HCM ⇄ Mộc Bài (Thuê nguyên xe ô tô 4 chỗ)", "2.300.000đ / xe", "Tính theo chuyến xe ô tô 4 chỗ"],
    ["Xe TP.HCM ⇄ Mộc Bài (Vé khứ hồi xe ghép)", "950.000đ / chỗ", "Tính theo 1 chỗ ngồi trên xe khứ hồi / xe ghép"],
    ["Visa Lào dán tại cửa khẩu", "1.650.000đ", "Dán trực tiếp tại cửa khẩu Lào"],
    ["Visa Campuchia làm online", "1.000.000đ", "KHÔNG làm được cho khách quốc tịch Kazakhstan"],
]

VISARUN_PRICING_ROWS = [
    ["Free Visa 45D Bờ Y (Lào)", "1.400.000đ", "1.400.000đ", "Theo tuyến", "CRM 1.300k / TG TM 1.150k"],
    ["Free Visa 45D Mộc Bài (Cam)", "1.400.000đ", "1.400.000đ", "Theo tuyến", "CRM 1.300.000đ"],
    ["90D Lào (Bus + EV Single)", "4.000.000đ", "3.400.000đ (2h)", "N/A (đi Cam)", "CRM 3.550k / TG 3.000k"],
    ["90D Lào (Bus + EV Multi)", "5.000.000đ", "4.400.000đ", "N/A (đi Cam)", "TG 4.000.000đ"],
    ["90D Mộc Bài (Bus + EV Single)", "4.000.000đ", "3.400.000đ", "5.500.000đ", "3.550.000đ"],
    ["90D Mộc Bài (Trọn gói Single + Visa Cam)", "5.000.000đ", "4.400.000đ", "6.500.000đ", "+1.000k Visa Cam (trừ Kazakhstan)"],
    ["90D Mộc Bài (Trọn gói Multi + Visa Cam)", "6.000.000đ", "5.400.000đ", "7.500.000đ", "+1.000k Multi"],
    ["Đà Nẵng ⇄ Lao Bảo (45D Bus)", "950.000đ", "950.000đ", "—", "950.000đ"],
    ["Đà Nẵng ⇄ Lao Bảo (90D Single)", "3.800k (Sớm 3.550k)", "3.800.000đ", "5.300.000đ", "3.550.000đ"],
]

EVISA_PRICING_ROWS = [
    ["Siêu khẩn 1 giờ", "4.600.000đ", "4.600.000đ", "6.100.000đ", "3.300k–4.600k"],
    ["Khẩn 2 giờ", "3.400.000đ", "3.400.000đ", "4.900.000đ", "2.900k–3.400k"],
    ["Khẩn 4 giờ", "2.600.000đ", "2.000.000đ", "4.100.000đ", "1.600k–2.000k"],
    ["Gấp 8 giờ", "2.900.000đ", "—", "—", "1.900.000đ"],
    ["Gấp 1 ngày", "2.200.000đ", "1.810.000đ", "3.700.000đ", "1.500.000đ"],
    ["Gấp 2 ngày", "2.150.000đ", "1.760.000đ", "3.650.000đ", "1.450.000đ"],
    ["Tiêu chuẩn 3–5 ngày", "1.810.000đ", "1.610.000đ", "3.310.000đ", "1.110.000đ"],
    ["Trẻ em < 9 tuổi", "1.480.000đ", "1.480.000đ", "2.980.000đ", "Miễn 100% vé xe buýt"],
]

OTHER_PRICING_ROWS = [
    ["VIP Fast Track Sân bay (Đón / Tiễn)", "CXR, DAD, PQC, VDO, HPH, HUI, VII, DLI, VCA: 1.855.000đ ($70) | SGN & HAN: 1.200.000đ | Hỗ trợ cửa khẩu Lào: 300.000đ"],
    ["Visa Lào & Visa Campuchia", "Visa Lào dán tại cửa khẩu: 1.650.000đ | Visa Campuchia làm online: 1.000.000đ (KHÔNG làm được cho khách quốc tịch Kazakhstan)"],
    ["Phụ phí Quốc tịch khó", "Nhóm 1 (+850.000đ): Ai Cập, Algeria, Tunisia, Sri Lanka, Mauritius | Nhóm 2 (+650.000đ): Thổ Nhĩ Kỳ, Ma-rốc (Morocco), UAE"],
    ["Chính sách Bán chéo & Trẻ em < 9 tuổi", "Bán chéo ưu đãi giảm 25% phí dịch vụ | Trẻ em < 9 tuổi miễn phí 100% vé xe buýt (nằm chung cabin) & làm E-Visa giá 1.480.000đ"],
]

SPECIAL_CASES_ROWS = [
    ["1. Quá 11:30 chưa trả E-Visa", "Khẩn cấp", "Kích hoạt ngay quy trình khẩn cấp: Quản lý & Bộ phận Điều hành đẩy ưu tiên tối đa -> Báo tài xế giữ xe chờ sau 13:00 -> Nhắn trấn an khách mỗi 15 phút -> Bố trí lưu trú hoặc hoàn 100% phí nếu lỡ trong ngày."],
    ["2. Đóng nhầm dấu 45D / sai ngày", "Cao", "Còn ở cửa khẩu: Quay lại ngay quầy xuất trình E-Visa 90D nhờ gạch đóng lại dấu. Đã về Nha Trang: Thu ảnh hộ chiếu + E-Visa báo Quản lý / Điều hành đính chính ngay."],
    ["3. Khách gửi dấu muộn sau 08:00", "Cao", "Gọi điện/WA ngay hướng dẫn bắt Wi-Fi quán café chụp gửi dấu -> Báo Quản lý & Điều hành đưa vào diện đẩy ưu tiên khẩn."],
    ["4. Ùn tắc cửa khẩu lúc 13:00", "Trung bình", "Gọi tài xế giữ xe đợi (0 khách bị bỏ lại) -> Nhắn khách: 'Yên tâm, chúng tôi đã dặn tài xế đợi bạn'."],
    ["5. Khách bị Overstay", "Nghiêm trọng", "KHÔNG xếp xe bình thường. Bật Manual Mode, chụp hộ chiếu + dấu gần nhất -> Báo Quản lý hoặc Chủ tịch (+84 896 916 361)."],
    ["6. Sửa lỗi E-Visa tại sân bay", "Khẩn cấp", "Thu ảnh hộ chiếu + E-Visa sai + giờ bay -> Bật Manual Mode -> Báo Quản lý / Điều hành hoặc Chủ tịch xử lý siêu khẩn 1h–2h."],
    ["7. Thất lạc hành lý (lost_and_found)", "Trung bình", "Ghi sổ lost_and_found -> Gọi tài xế kiểm tra khoang/ghế -> Lưu VP 21 Phan Vinh, dán nhãn, chụp ảnh trả khách trong 24h."],
    ["8. Khách Mộc Bài xuống TP.HCM", "Thấp", "Hỗ trợ được dọc đường về (vẫn thu đủ vé khứ hồi), ghi chú rõ vào danh sách gửi tài xế."],
    ["9. Khiếu nại / Đe dọa review 1★", "Cao", "Bật Manual Mode -> Quản lý tiếp quản trong 15p bằng ngôn ngữ của khách -> Duyệt hoàn <=5tr (trên 5tr báo Chủ tịch)."],
    ["10. Cuối tuần T7/CN & Lễ Tết", "Quy tắc cứng", "Không chạy E-Visa 4–8h cuối tuần/Lễ; ca khẩn thực sự chuyển Quản lý / Chủ tịch xử lý ngoại lệ."],
]


# ==============================================================================
# 3. XUẤT FILE WORD (.DOCX) CHUYÊN NGHIỆP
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


def build_docx(milestone_samples, qa_items):
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(1.6)
        sec.bottom_margin = Cm(1.6)
        sec.left_margin = Cm(1.5)
        sec.right_margin = Cm(1.5)
        sec.different_first_page_header_footer = True

        hdr = sec.header.paragraphs[0]
        hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        rh = hdr.add_run("CÔNG TY TNHH EASY TRIP & VISA | CẨM NANG CSKH & QA CHUẨN 2026")
        rh.font.name = "Arial"
        rh.font.size = Pt(8)
        rh.font.color.rgb = MUTED_TEXT

        ftr = sec.footer.paragraphs[0]
        ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rf = ftr.add_run("Tài liệu đào tạo nội bộ — Văn phòng 21 Phan Vinh, Vĩnh Nguyên, Nha Trang | Hotline: +84 853 201 277")
        rf.font.name = "Arial"
        rf.font.size = Pt(8)
        rf.font.color.rgb = MUTED_TEXT

    # --- TRANG ĐẦU TIÊN: GIỚI THIỆU CÔNG TY & DỊCH VỤ VISA ---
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
    p_title.paragraph_format.space_before = Pt(14)
    p_title.paragraph_format.space_after = Pt(8)
    rt = p_title.add_run("CẨM NANG QUY TRÌNH CHĂM SÓC KHÁCH HÀNG,\nMỐC THỜI GIAN CÔNG VIỆC, BẢNG GIÁ\n& CƠ SỞ DỮ LIỆU QA CHUẨN 2026")
    rt.bold = True
    rt.font.name = "Arial"
    rt.font.size = Pt(19.5)
    rt.font.color.rgb = NAVY

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(16)
    rs = p_sub.add_run("Tài liệu Đào tạo Nhân viên Chăm sóc Khách hàng & Điều hành Dịch vụ Visa")
    rs.italic = True
    rs.font.name = "Arial"
    rs.font.size = Pt(11)
    rs.font.color.rgb = MUTED_TEXT

    add_callout(
        doc,
        "1. GIỚI THIỆU VỀ CÔNG TY TNHH EASY TRIP & VISA",
        [
            "• Easy Trip & Visa (MST: 4202051389) là đơn vị chuyên sâu về dịch vụ hỗ trợ xuất nhập cảnh, gia hạn thị thực Việt Nam và vận tải cửa khẩu dành cho người nước ngoài đang sinh sống, làm việc và du lịch tại Việt Nam.",
            "• Văn phòng giao dịch: 21 Phan Vinh, P. Vĩnh Nguyên (Nam Nha Trang), Tỉnh Khánh Hòa.",
            "• Hotline / Zalo / WhatsApp CSKH: +84 853 201 277 | Telegram: @easytripvisa_co_ltd | Website: www.easytripvisa.com (/english, /russian, /korean, /arabic).",
            "• Cam kết vận hành: Tư vấn đúng luật xuất nhập cảnh (0% Overstay), trả kết quả E-Visa đúng hẹn, minh bạch quy trình tài chính và đồng hành hỗ trợ khách hàng 24/7.",
        ],
        bg_hex="F8FAFC",
        border_hex="1B365D",
    )

    add_callout(
        doc,
        "2. GIỚI THIỆU CÁC DỊCH VỤ VISA TRỌNG TÂM",
        [
            "• Visa Run xuyên biên giới trọn gói (Xe + Thủ tục cửa khẩu + E-Visa): Khởi hành từ Nha Trang (đi Bờ Y - Lào & Mộc Bài - Campuchia), Đà Nẵng (đi Lao Bảo - Lào), TP.HCM (đi Mộc Bài - Campuchia) và Hà Nội (đi Hữu Nghị - Trung Quốc).",
            "• E-Visa Việt Nam khẩn & tiêu chuẩn (Single / Multi 90 ngày): Xử lý linh hoạt từ siêu khẩn 1 giờ, 2 giờ, 4 giờ, 8 giờ, 1–2 ngày đến 3–5 ngày; dịch vụ E-Visa trẻ em dưới 9 tuổi (1.480.000đ + miễn phí vé xe buýt); sửa lỗi E-Visa khẩn tại sân bay.",
            "• Dịch vụ Cửa khẩu & Sân bay: VIP Airport Fast Track (đón/tiễn tại CXR, DAD, SGN, HAN, PQC...), hỗ trợ cửa khẩu Lào, Visa Lào dán tại cửa khẩu (1.650.000đ), Visa Campuchia làm online (1.000.000đ, trừ quốc tịch Kazakhstan) và ưu đãi bán chéo giảm 25%.",
        ],
        bg_hex="FEF3C7",
        border_hex="9E770E",
    )

    add_callout(
        doc,
        "LƯU Ý BẢO MẬT & ĐÀO TẠO NỘI BỘ",
        [
            "• Mục Giá Vốn Chuẩn chỉ dùng để đào tạo nội bộ và kiểm soát biên lợi nhuận — TUYỆT ĐỐI KHÔNG gửi cho khách hàng.",
            f"• Bộ {len(qa_items)} câu hỏi Q&A chuẩn 2026 đã được tích hợp vào Trợ lý AI Nội bộ (Co-Pilot Studio -> tab 'Vận Hành & Đào Tạo AI').",
        ],
        bg_hex="FEF2F2",
        border_hex="DC2626",
    )
    doc.add_page_break()

    # --- PHẦN 1: MỐC TIN NHẮN TRÍCH XUẤT TỪ LỊCH SỬ CHAT ---
    add_section_h1(doc, "PHẦN 1. MỐC TIN NHẮN TRÍCH XUẤT TỪ LỊCH SỬ CHAT (GMT+7)")
    add_body_p(
        doc,
        "Thống kê khung giờ phát sinh tin nhắn công việc trọng yếu từ lịch sử hội thoại thực tế (múi giờ Việt Nam GMT+7) giúp nhân viên chủ động gửi thông báo đúng nhịp:"
    )
    ms_rows = [[v["label"], f"{v['matches']} bản ghi", v["top_hours"] or "Theo lịch điều phối"] for v in milestone_samples.values()]
    add_styled_table(doc, ["Mốc tin nhắn trích xuất từ lịch sử chat (GMT+7)", "Số mẫu nhận diện", "Khung giờ tập trung thực tế"], ms_rows, [7.0, 3.8, 7.2], font_size=9)

    # --- PHẦN 2: BẢN ĐỒ CÔNG VIỆC ---
    add_section_h1(doc, "PHẦN 2. BẢN ĐỒ CÔNG VIỆC CSKH: LÀM GÌ – Ở ĐÂU – TỪ AI – ỨNG DỤNG NÀO?")
    add_body_p(doc, "Bảng phân định rõ nhiệm vụ từng bước để nhân viên nắm chính xác mình làm gì, thao tác ở đâu, nhận/giao cho ai:")
    add_styled_table(
        doc,
        ["Nhóm công việc", "Nhân viên phải làm gì?", "Ở đâu / Hệ thống", "Từ ai / Cho ai?", "Ứng dụng"],
        WORK_ROUTING_ROWS,
        [3.1, 5.5, 2.9, 3.6, 2.9],
        font_size=8.4,
    )

    # --- PHẦN 3: MỐC THỜI GIAN TIN NHẮN CÔNG VIỆC CHUẨN ---
    add_section_h1(doc, "PHẦN 3. MỐC THỜI GIAN TIN NHẮN CÔNG VIỆC CHUẨN (TIMELINE GMT+7)")
    add_callout(
        doc,
        "4 MỐC ĐỎ BẮT BUỘC (HARD CHECKPOINTS)",
        [
            "• 08:00 sáng ngày khách ở biên giới (Ngày khởi hành + 1): 100% khách đăng ký visa gửi ảnh dấu xuất cảnh Việt Nam.",
            "• 09:10 sáng hàng ngày: Đăng ký E-Visa trên Cổng DVC Bộ Công An cho những khách hàng sẽ cấp visa vào 3 ngày sau, và bắt buộc thu tiền trước thời điểm đó.",
            "• 11:30 sáng ngày khách ở biên giới: Đảm bảo 100% khách được trả E-Visa. Khách nào bị trễ E-Visa -> PHẢI kích hoạt ngay quy trình khẩn cấp!",
            "• Trước 14:00 ngày khởi hành: Cut-off thanh toán vé xe buýt tối nay, đóng mộc đỏ Receipt & chốt sơ đồ ghế.",
        ],
    )
    add_styled_table(
        doc,
        ["Mốc thời gian (GMT+7)", "Dịch vụ", "Hành động & Tin nhắn công việc bắt buộc", "Luồng thực hiện"],
        TIMELINE_ROWS,
        [3.6, 2.8, 8.2, 3.4],
        font_size=8.4,
    )

    add_section_h2(doc, "3.1. Bộ Tin Nhắn Mẫu Chuẩn (Copy-Paste Đa Ngôn Ngữ)")
    add_body_p(doc, "[Ngày/Tháng] - [Tuyến] | [Họ tên/Năm sinh] | Seat: [A/B...] | Bus number: [79H-...] | Wi-Fi: 19002679 | Pick-up: [4 Tran Phu 21:15 / 40 Hon Chong 21:30] + Link Google Maps. Please arrive 15 mins early with original passport, pen & border fee cash.", bold_prefix="1) Tin báo Biển số xe & Wi-Fi (08:45–12:00): ")
    add_body_p(doc, "Good morning! Please take a clear photo of your Vietnam EXIT STAMP and send it here before 08:00 AM so we can process your E-visa on time.", bold_prefix="2) Tin đòi ảnh dấu xuất cảnh (trước 08:00 ngày ở biên giới): ")
    add_body_p(doc, "Mộc Bài: 'IMPORTANT: You MUST PRINT this E-visa on A4 paper at the border before immigration!' | Bờ Y: 'Show PDF on your phone, tell the officer you have a 90-day E-visa, and double-check the stamped expiry date right at the counter!'", bold_prefix="3) Tin trả PDF E-Visa (trước 11:30): ")
    add_body_p(doc, "Thank you for choosing Easy Trip & Visa Co., Ltd (Tax ID: 4202051389)! Review link: https://g.page/r/CREMymPQwmBuEBI/review", bold_prefix="4) Tin xin Review 5.0★ (13:30–15:00): ")

    # --- PHẦN 4: QUY TRÌNH NGHIỆP VỤ, PHÂN TUYẾN ĐÀ NẴNG & SƠ ĐỒ GHẾ ---
    add_section_h1(doc, "PHẦN 4. QUY TRÌNH NGHIỆP VỤ, PHÂN TUYẾN ĐÀ NẴNG & SƠ ĐỒ GHẾ TELEGRAM")
    add_section_h2(doc, "4.1. Phân tuyến Cửa khẩu & Chống Overstay")
    add_body_p(doc, "CHỈ dành cho Nga, Belarus, Hàn Quốc, Nhật Bản, Luxembourg & 12 nước ASEAN. Chạy 45D hàng ngày (21:15 Trần Phú / 21:30 40 Hòn Chồng); 90D chạy tối T3, T5, CN. Phí cửa khẩu khách tự trả: 140.000đ (50k×2 VN + 20k×2 Lào). Fast Track Bờ Y tạm ngưng từ 23/04.", bold_prefix="• Nha Trang ⇄ Bờ Y (Lào): ")
    add_body_p(doc, "BẮT BUỘC cho TẤT CẢ quốc tịch khác (Kazakhstan, Ukraine, Uzbekistan, Kyrgyzstan, Mỹ, Úc, Anh, EU, Trung Đông...). Chạy tối T3, T5, CN lúc 21:30. Quốc tịch không miễn thị thực VN khóa tuyệt đối gói 45D.", bold_prefix="• Nha Trang ⇄ Mộc Bài (Campuchia): ")
    add_body_p(doc, "Gói 90D chạy Thứ 2 – Thứ 6 (05:30 sáng xuất phát tại Đà Nẵng, 18:30 tối về lại Đà Nẵng); gói 45D chạy Thứ 2 – Thứ 7 (05:30 sáng); hoặc xe VIP 7 chỗ hàng ngày (03:00 sáng). Mốc tin nhắn: gửi biển số xe & nhắc đón chiều/tối hôm trước; thu dấu xuất cảnh lúc 09:00; trả E-Visa khung 11:30–13:30; về Đà Nẵng lúc 18:30. Khách không được miễn visa Lào cần làm Visa Lào dán tại cửa khẩu (1.650.000đ).", bold_prefix="• Phân tuyến Visa Run tại Đà Nẵng (Đà Nẵng ⇄ Lao Bảo, Lào): ")
    add_body_p(doc, "TP.HCM ⇄ Mộc Bài hỗ trợ thuê nguyên xe ô tô 4 chỗ hoặc vé khứ hồi xe ghép. Hà Nội ⇄ Hữu Nghị chạy Limousine 9–11 chỗ hàng ngày (09:00–20:00), gửi biển số tối hôm trước hoặc trước 08:00 sáng.", bold_prefix="• Tuyến TP.HCM ⇄ Mộc Bài & Hà Nội ⇄ Hữu Nghị: ")
    add_body_p(doc, "T_depart <= T_expiry - 1 ngày (hộ chiếu còn hạn >= 6 tháng). Nếu T_expiry - 1 rơi vào ngày không có xe (T2, T4, T6, T7 cho tuyến 90D Bờ Y & Mộc Bài) -> lùi về chuyến T3, T5, CN gần nhất trước đó.", bold_prefix="• Thuật toán chống Overstay: ")

    add_section_h2(doc, "4.2. Sơ đồ Ghế Chuẩn & Lệnh Gửi lên Telegram (EasyTrip booking BUS)")
    add_body_p(doc, "Tầng dưới (số lẻ): A1, B1, A3, B3, A5, B5, A7, B7, A9, B9 (cuối tầng dưới là WC — KHÔNG có A11/B11). Tầng trên (số chẵn): A2, B2, A4, B4, A6, B6, A8, B8, A10, B10 (+ đôi khi A12 dài 160cm; KHÔNG có số 13–20). Ô tô vàng = đã đặt; ô trắng = còn trống.", bold_prefix="• Cấu trúc ghế chuẩn: ")
    add_body_p(doc, "Lấy sơ đồ: Scheme [Ngày/Tháng] - [Dịch vụ] (Topic #General hoặc @easytripvisa_co_ltd). Khóa tạm: Lock [Ghế] [Kênh]. Chốt chính thức: [HỌ TÊN]/[NĂM SINH] [SỐ GHẾ] [KÊNH] [ĐIỂM ĐÓN] [Đã tt / Chưa tt]. Tuyến 45D Lào bắt buộc xuất vé xe; 90D & Mộc Bài không cần vé giấy.", bold_prefix="• Lệnh Telegram & Vé xe: ")

    add_section_h2(doc, "4.3. Chính sách Bán chéo (25%) & Trẻ em dưới 9 tuổi (1.480.000đ)")
    add_body_p(doc, "Áp dụng ưu đãi bán chéo giảm 25% phí dịch vụ theo chương trình của hệ sinh thái. Trẻ em dưới 9 tuổi đi cùng bố mẹ (nằm chung giường cabin) được miễn phí 100% vé xe buýt (0 VNĐ), dịch vụ làm E-Visa cho trẻ em dưới 9 tuổi là 1.480.000đ.")

    # --- PHẦN 5: BẢNG GIÁ VỐN CHUẨN, BẢNG GIÁ BÁN & QUY TẮC THANH TOÁN ---
    add_section_h1(doc, "PHẦN 5. BẢNG GIÁ VỐN CHUẨN, BẢNG GIÁ BÁN & QUY TẮC THANH TOÁN")
    add_callout(
        doc,
        "5.1. QUY TẮC THANH TOÁN & PHÂN LUỒNG TÀI KHOẢN NGÂN HÀNG (BẮT BUỘC)",
        [
            "• Nhân viên PHẢI hỏi khách lẻ xem khách có muốn XUẤT HÓA ĐƠN không:",
            "  1) Khách muốn xuất hóa đơn HOẶC Khách người Việt Nam đặt cho người nước ngoài (lấy uy tín công ty) -> Chuyển Vietcombank Công ty (STK: 1068582577 — EASY TRIP & VISA CO. LTD) và BẮT BUỘC BÁN ĐÚNG GIÁ NIÊM YẾT.",
            "  2) Khách là người Nga chuyển khoản vào tài khoản công ty -> Cung cấp tài khoản VRB của công ty.",
            "  3) Khách KHÔNG muốn xuất hóa đơn HOẶC có áp dụng giảm giá -> Thu ngoài qua tài khoản BIDV cá nhân (STK: 8836142054 — LY VIET HOANG) hoặc tiền mặt VND / USD / USDT (Khách cũ Telegram thu tiền mặt khi lên xe).",
        ],
    )

    add_section_h2(doc, "5.2. Bảng Giá Vốn Chuẩn (Bảo mật Nội bộ — Không gửi khách)")
    add_styled_table(doc, ["Hạng mục Giá vốn Chuẩn", "Đơn giá Vốn (VNĐ)", "Ghi chú nghiệp vụ"], COGS_ROWS, [7.2, 3.8, 7.0], font_size=8.8)

    add_section_h2(doc, "5.3. Bảng Giá Bán Visa Run Trọn gói & Xe buýt")
    add_styled_table(
        doc,
        ["Dịch vụ / Tuyến đường", "/english & /korean", "/russian (Nga/CIS)", "/arabic (Trung Đông)", "Khách cũ"],
        VISARUN_PRICING_ROWS,
        [5.2, 3.2, 3.0, 3.0, 3.6],
        font_size=8.5,
    )

    add_section_h2(doc, "5.4. Bảng Giá E-Visa Việt Nam Lẻ (Single — Multi cộng +1.000.000đ)")
    add_styled_table(
        doc,
        ["Tốc độ xử lý E-Visa", "/english & /korean", "/russian", "/arabic", "Khách cũ"],
        EVISA_PRICING_ROWS,
        [4.4, 3.4, 3.2, 3.2, 3.8],
        font_size=8.5,
    )

    add_section_h2(doc, "5.5. Dịch vụ Cửa khẩu, Fast Track, Bán chéo 25% & Trẻ em < 9 tuổi")
    add_styled_table(doc, ["Hạng mục dịch vụ", "Chi tiết bảng giá & Quy định áp dụng"], OTHER_PRICING_ROWS, [5.0, 13.0], font_size=8.8)

    # --- PHẦN 6: XỬ LÝ TRƯỜNG HỢP ĐẶC BIỆT ---
    add_section_h1(doc, "PHẦN 6. BỘ QUY TẮC CSKH & XỬ LÝ TRƯỜNG HỢP ĐẶC BIỆT (SPECIAL CASES)")
    add_styled_table(doc, ["Tình huống đặc biệt", "Mức độ", "Quy trình xử lý chuẩn bắt buộc"], SPECIAL_CASES_ROWS, [4.6, 2.2, 11.2], font_size=8.6)

    # --- PHẦN 7: BỘ CƠ SỞ DỮ LIỆU QA CHUẨN 2026 ---
    add_section_h1(doc, f"PHẦN 7. BỘ CƠ SỞ DỮ LIỆU QA CHUẨN 2026 ({len(qa_items)} CÂU HỎI – ĐÁP ĐÀO TẠO)")
    add_body_p(doc, "Toàn bộ các cặp Hỏi – Đáp chuẩn hóa dưới đây đã được đồng bộ vào file master_qa_standard_2026.json và Trợ lý AI Nội bộ:")

    grouped = defaultdict(list)
    for idx, item in enumerate(qa_items, 1):
        grouped[item["category"]].append((idx, item))

    for cat, pairs in grouped.items():
        add_section_h2(doc, cat)
        rows = [[f"QA-{i:02d}", it["service"], it["question"], it["answer"]] for i, it in pairs]
        add_styled_table(doc, ["Mã", "Dịch vụ", "Câu hỏi khách hàng / Tình huống CSKH", "Câu trả lời & Quy tắc xử lý chuẩn 2026"], rows, [1.4, 2.6, 5.2, 8.8], font_size=8.3)

    # --- PHẦN 8: HƯỚNG DẪN NHÂN VIÊN HỎI AI ---
    add_section_h1(doc, "PHẦN 8. HƯỚNG DẪN NHÂN VIÊN HỎI AI TRONG HỆ THỐNG CO-PILOT STUDIO")
    add_body_p(doc, "Truy cập Co-Pilot Studio (/copilot/index.html) -> bấm tab '📋 Vận Hành & 🎓 Đào Tạo AI'.", bold_prefix="Bước 1: ")
    add_body_p(doc, "Chọn ngôn ngữ làm việc (Tiếng Việt / English / Myanmar).", bold_prefix="Bước 2: ")
    add_body_p(doc, "Chọn chế độ phù hợp: '🎓 Hỏi tình huống / SOP' (hỏi quy trình, bảng giá, mốc giờ), '💬 Soạn tin trả lời khách' (dán tin nhắn ngoại ngữ của khách để AI soạn câu trả lời chuẩn kèm lưu ý), hoặc '🎯 Luyện tập tình huống' (AI ra đề Quiz & chấm điểm).", bold_prefix="Bước 3: ")
    add_body_p(doc, "Có thể bấm nút '📎' đính kèm ảnh hộ chiếu, dấu xuất cảnh, sơ đồ ghế hoặc hóa đơn để AI hỗ trợ kiểm tra trực tiếp.", bold_prefix="Bước 4: ")

    doc.save(str(OUT_DOCX))
    print(f"[OK] Saved Word DOCX: {OUT_DOCX} ({OUT_DOCX.stat().st_size:,} bytes)")


# ==============================================================================
# 4. XUẤT FILE HTML IN ẤN & CHUYỂN ĐỔI SANG PDF BẰNG EDGE HEADLESS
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


def build_html_and_pdf(milestone_samples, qa_items):
    grouped = defaultdict(list)
    for idx, item in enumerate(qa_items, 1):
        grouped[item["category"]].append((idx, item))

    qa_sections_html = []
    for cat, pairs in grouped.items():
        rows = [[f"QA-{i:02d}", it["service"], it["question"], it["answer"]] for i, it in pairs]
        qa_sections_html.append(f"<h3>{html.escape(cat)}</h3>" + html_table(["Mã", "Dịch vụ", "Câu hỏi / Tình huống", "Đáp án & Quy tắc chuẩn 2026"], rows, small=True))

    ms_rows = [[v["label"], f"{v['matches']} bản ghi", v["top_hours"] or "Theo lịch điều phối"] for v in milestone_samples.values()]

    html_doc = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<title>Cẩm Nang CSKH, Mốc Thời Gian, Bảng Giá & QA Chuẩn 2026 | Easy Trip & Visa</title>
<style>
  @page {{ size: A4; margin: 14mm 12mm 15mm 12mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: Arial, "Segoe UI", Tahoma, sans-serif; color: #1f2937; font-size: 9.5pt; line-height: 1.42; margin: 0; padding: 0; }}
  .cover {{ text-align: center; padding: 26px 18px 18px; border: 2px solid #1b365d; border-radius: 10px; background: linear-gradient(180deg, #f8fafc 0%, #ffffff 100%); margin-bottom: 18px; page-break-after: always; }}
  .brand {{ color: #9e770e; font-weight: 700; font-size: 11.5pt; letter-spacing: 0.6px; }}
  .title {{ color: #1b365d; font-size: 19pt; font-weight: 800; margin: 14px 0 8px; line-height: 1.25; }}
  .subtitle {{ color: #4b5563; font-style: italic; font-size: 10.5pt; margin-bottom: 18px; }}
  h2 {{ color: #1b365d; font-size: 13pt; border-bottom: 2px solid #1b365d; padding-bottom: 4px; margin: 18px 0 8px; page-break-after: avoid; }}
  h3 {{ color: #9e770e; font-size: 10.5pt; margin: 12px 0 6px; page-break-after: avoid; }}
  p {{ margin: 4px 0 7px; }}
  ul {{ margin: 4px 0 8px 18px; padding: 0; }}
  li {{ margin-bottom: 3px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 6px 0 12px; font-size: 8.4pt; }}
  .tbl-sm {{ font-size: 7.8pt; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 5px 6px; vertical-align: top; text-align: left; }}
  th {{ background: #1b365d; color: #ffffff; font-weight: 700; }}
  tr:nth-child(even) td {{ background: #f8fafc; }}
  tr {{ page-break-inside: avoid; }}
  .callout {{ background: #fef3c7; border-left: 5px solid #d97706; padding: 8px 12px; margin: 8px 0 12px; border-radius: 4px; page-break-inside: avoid; text-align: left; }}
  .callout-blue {{ background: #f8fafc; border-left: 5px solid #1b365d; padding: 8px 12px; margin: 8px 0 12px; border-radius: 4px; page-break-inside: avoid; text-align: left; }}
  .callout-red {{ background: #fef2f2; border-left: 5px solid #dc2626; padding: 8px 12px; margin: 8px 0 12px; border-radius: 4px; page-break-inside: avoid; text-align: left; }}
  .callout-title {{ font-weight: 700; color: #1b365d; margin-bottom: 4px; }}
  .mono {{ font-family: Consolas, monospace; background: #f1f5f9; padding: 1px 4px; border-radius: 3px; font-size: 8.3pt; }}
</style>
</head>
<body>
<div class="cover">
  <div class="brand">CÔNG TY TNHH EASY TRIP &amp; VISA (EASY TRIP &amp; VISA CO. LTD)</div>
  <div class="title">CẨM NANG QUY TRÌNH CHĂM SÓC KHÁCH HÀNG,<br>MỐC THỜI GIAN CÔNG VIỆC, BẢNG GIÁ<br>&amp; CƠ SỞ DỮ LIỆU QA CHUẨN 2026</div>
  <div class="subtitle">Tài liệu Đào tạo Nhân viên Chăm sóc Khách hàng &amp; Điều hành Dịch vụ Visa</div>
  <div class="callout-blue">
    <div class="callout-title">1. GIỚI THIỆU VỀ CÔNG TY TNHH EASY TRIP &amp; VISA</div>
    • <strong>Easy Trip &amp; Visa</strong> (MST: 4202051389) là đơn vị chuyên sâu về dịch vụ hỗ trợ xuất nhập cảnh, gia hạn thị thực Việt Nam và vận tải cửa khẩu dành cho người nước ngoài tại Việt Nam.<br>
    • <strong>Văn phòng giao dịch:</strong> 21 Phan Vinh, P. Vĩnh Nguyên (Nam Nha Trang), Tỉnh Khánh Hòa.<br>
    • <strong>Kênh liên hệ:</strong> Hotline / Zalo / WhatsApp: +84 853 201 277 | Telegram: @easytripvisa_co_ltd | Website: easytripvisa.com (/english, /russian, /korean, /arabic).<br>
    • <strong>Cam kết vận hành:</strong> Tư vấn đúng luật (0% Overstay), trả E-Visa đúng hẹn, minh bạch thanh toán và đồng hành hỗ trợ 24/7.
  </div>
  <div class="callout">
    <div class="callout-title">2. GIỚI THIỆU CÁC DỊCH VỤ VISA TRỌNG TÂM</div>
    • <strong>Visa Run xuyên biên giới trọn gói:</strong> Nha Trang ⇄ Bờ Y (Lào) &amp; Mộc Bài (Campuchia); Đà Nẵng ⇄ Lao Bảo (Lào); TP.HCM ⇄ Mộc Bài (Campuchia); Hà Nội ⇄ Hữu Nghị (Trung Quốc).<br>
    • <strong>E-Visa Việt Nam khẩn &amp; tiêu chuẩn (90 ngày Single / Multi):</strong> Từ siêu khẩn 1h, 2h, 4h, 8h, 1–2 ngày đến 3–5 ngày; E-Visa trẻ em dưới 9 tuổi (1.480.000đ + miễn phí vé xe); sửa lỗi E-Visa khẩn tại sân bay.<br>
    • <strong>Hỗ trợ Cửa khẩu &amp; Sân bay:</strong> VIP Airport Fast Track (CXR, DAD, SGN, HAN, PQC...), Visa Lào dán tại cửa khẩu (1.650.000đ), Visa Campuchia online (1.000.000đ, trừ quốc tịch Kazakhstan) và chính sách bán chéo giảm 25%.
  </div>
  <div class="callout-red">
    <div class="callout-title">LƯU Ý BẢO MẬT &amp; ĐÀO TẠO NỘI BỘ</div>
    • Mục <strong>Giá Vốn Chuẩn</strong> chỉ dùng để đào tạo nội bộ và kiểm soát biên lợi nhuận — <strong>TUYỆT ĐỐI KHÔNG gửi cho khách hàng</strong>.<br>
    • Toàn bộ {len(qa_items)} cặp Q&amp;A chuẩn 2026 đã được tích hợp vào <strong>Trợ lý AI Nội bộ (Co-Pilot Studio → Vận Hành &amp; Đào Tạo AI)</strong>.
  </div>
</div>

<h2>PHẦN 1. MỐC TIN NHẮN TRÍCH XUẤT TỪ LỊCH SỬ CHAT (GMT+7)</h2>
<p>Thống kê khung giờ phát sinh tin nhắn công việc trọng yếu từ lịch sử hội thoại thực tế (múi giờ Việt Nam GMT+7):</p>
{html_table(["Mốc tin nhắn trích xuất từ lịch sử chat (GMT+7)", "Số mẫu nhận diện", "Khung giờ tập trung thực tế"], ms_rows)}

<h2>PHẦN 2. BẢN ĐỒ CÔNG VIỆC CSKH: LÀM GÌ – Ở ĐÂU – TỪ AI – ỨNG DỤNG NÀO?</h2>
{html_table(["Nhóm công việc", "Nhân viên phải làm gì?", "Ở đâu / Hệ thống", "Từ ai / Cho ai?", "Ứng dụng"], WORK_ROUTING_ROWS, small=True)}

<h2>PHẦN 3. MỐC THỜI GIAN TIN NHẮN CÔNG VIỆC CHUẨN (TIMELINE GMT+7)</h2>
<div class="callout">
  <div class="callout-title">4 MỐC ĐỎ BẮT BUỘC (HARD CHECKPOINTS)</div>
  • <strong>08:00 sáng ngày khách ở biên giới (Ngày khởi hành + 1)</strong>: 100% khách đăng ký visa gửi ảnh dấu xuất cảnh Việt Nam.<br>
  • <strong>09:10 sáng hàng ngày</strong>: Đăng ký E-Visa trên Cổng DVC Bộ Công An cho những khách hàng sẽ cấp visa vào 3 ngày sau, và bắt buộc thu tiền trước thời điểm đó.<br>
  • <strong>11:30 sáng ngày khách ở biên giới</strong>: Đảm bảo 100% khách được trả E-Visa. Khách nào bị trễ E-Visa → <strong>PHẢI kích hoạt ngay quy trình khẩn cấp!</strong><br>
  • <strong>Trước 14:00 ngày khởi hành</strong>: Cut-off thanh toán vé xe buýt tối nay, đóng mộc đỏ Receipt &amp; chốt sơ đồ ghế.
</div>
{html_table(["Mốc thời gian (GMT+7)", "Dịch vụ", "Hành động & Tin nhắn công việc bắt buộc", "Luồng thực hiện"], TIMELINE_ROWS, small=True)}

<h3>3.1. Bộ Tin Nhắn Mẫu Chuẩn</h3>
<ul>
  <li><strong>Biển số xe &amp; Wi-Fi (08:45–12:00):</strong> <span class="mono">[Ngày] - [Tuyến] | [Họ tên/Năm sinh] | Seat: [A/B] | Bus: [79H-...] | Wi-Fi: 19002679 | Pick-up: [4 Tran Phu 21:15 / 40 Hon Chong 21:30] + Maps link.</span></li>
  <li><strong>Đòi ảnh dấu xuất cảnh (trước 08:00 ngày ở biên giới):</strong> <span class="mono">Good morning! Please take a clear photo of your Vietnam EXIT STAMP and send it here before 08:00 AM.</span></li>
  <li><strong>Trả E-Visa (trước 11:30):</strong> Mộc Bài nhắc <strong>IN GIẤY A4</strong>; Bờ Y dùng <strong>PDF điện thoại</strong> + kiểm tra ngay ngày đóng dấu trên hộ chiếu tại quầy!</li>
  <li><strong>Xin Review 5.0★ (13:30–15:00):</strong> <span class="mono">https://g.page/r/CREMymPQwmBuEBI/review</span></li>
</ul>

<h2>PHẦN 4. QUY TRÌNH NGHIỆP VỤ, PHÂN TUYẾN ĐÀ NẴNG &amp; SƠ ĐỒ GHẾ TELEGRAM</h2>
<ul>
  <li><strong>Nha Trang ⇄ Bờ Y (Lào):</strong> CHỈ cho Nga, Belarus, Hàn Quốc, Nhật Bản, Luxembourg &amp; 12 nước ASEAN. 45D chạy hàng ngày; 90D chạy T3, T5, CN. Phí cửa khẩu: 140.000đ. Fast Track Bờ Y tạm ngưng từ 23/04.</li>
  <li><strong>Nha Trang ⇄ Mộc Bài (Campuchia):</strong> BẮT BUỘC cho mọi quốc tịch khác (Kazakhstan, Ukraine, Uzbekistan, Kyrgyzstan, Mỹ, Úc, Anh, EU, Trung Đông...). Chạy T3, T5, CN (21:30). Quốc tịch không miễn thị thực khóa gói 45D.</li>
  <li><strong>Phân tuyến Visa Run tại Đà Nẵng (Đà Nẵng ⇄ Lao Bảo, Lào):</strong> Gói 90D chạy Thứ 2 – Thứ 6 (05:30–18:30); gói 45D chạy Thứ 2 – Thứ 7 (05:30); hoặc xe VIP 7 chỗ hàng ngày (03:00). Mốc tin nhắn: gửi biển số &amp; nhắc đón chiều/tối hôm trước; thu dấu xuất cảnh 09:00; trả E-Visa 11:30–13:30; về Đà Nẵng 18:30. Visa Lào dán cửa khẩu: 1.650.000đ.</li>
  <li><strong>Sơ đồ ghế chuẩn Telegram:</strong> Tầng dưới lẻ (<span class="mono">A1,B1..A9,B9</span> — cuối xe là WC, KHÔNG có A11/B11); Tầng trên chẵn (<span class="mono">A2,B2..A10,B10</span> + đôi khi A12 160cm; KHÔNG có 13–20). Ô vàng = đã đặt; ô trắng = trống. Tuyến 45D Lào xuất vé xe; 90D &amp; Mộc Bài không cần vé giấy.</li>
  <li><strong>Chính sách Bán chéo (25%) &amp; Trẻ em &lt; 9 tuổi:</strong> Áp dụng giảm <strong>25%</strong> phí dịch vụ bán chéo; trẻ &lt; 9 tuổi miễn 100% vé xe buýt + E-Visa <strong>1.480.000đ</strong>.</li>
</ul>

<h2>PHẦN 5. BẢNG GIÁ VỐN CHUẨN, BẢNG GIÁ BÁN &amp; QUY TẮC THANH TOÁN</h2>
<div class="callout-blue">
  <div class="callout-title">5.1. QUY TẮC THANH TOÁN &amp; PHÂN LUỒNG TÀI KHOẢN NGÂN HÀNG</div>
  Nhân viên <strong>BẮT BUỘC hỏi khách lẻ có muốn xuất hóa đơn không</strong>:<br>
  • <strong>Xuất hóa đơn</strong> HOẶC <strong>Khách VN đặt cho người nước ngoài (lấy uy tín)</strong> → Chuyển <strong>Vietcombank Công ty (1068582577 — EASY TRIP &amp; VISA CO. LTD)</strong> &amp; <strong>BÁN ĐÚNG GIÁ NIÊM YẾT</strong>.<br>
  • <strong>Khách người Nga</strong> chuyển khoản vào tài khoản công ty → Cung cấp <strong>tài khoản VRB của công ty</strong>.<br>
  • <strong>Không xuất hóa đơn</strong> HOẶC <strong>có áp dụng giảm giá</strong> → Thu ngoài qua <strong>BIDV cá nhân (8836142054 — LY VIET HOANG)</strong> hoặc tiền mặt VND/USD/USDT (Khách cũ Telegram thu tiền mặt khi lên xe).
</div>
<h3>5.2. Bảng Giá Vốn Chuẩn (Bảo mật Nội bộ — Không gửi khách)</h3>
{html_table(["Hạng mục Giá vốn Chuẩn", "Đơn giá Vốn (VNĐ)", "Ghi chú nghiệp vụ"], COGS_ROWS)}
<h3>5.3. Bảng Giá Bán Visa Run Trọn gói &amp; Xe buýt</h3>
{html_table(["Dịch vụ / Tuyến đường", "/english & /korean", "/russian (Nga/CIS)", "/arabic (Trung Đông)", "Khách cũ"], VISARUN_PRICING_ROWS)}
<h3>5.4. Bảng Giá E-Visa Việt Nam Lẻ (Single — Multi cộng +1.000.000đ)</h3>
{html_table(["Tốc độ xử lý E-Visa", "/english & /korean", "/russian", "/arabic", "Khách cũ"], EVISA_PRICING_ROWS)}
<h3>5.5. Dịch vụ Cửa khẩu, Fast Track, Bán chéo 25% &amp; Trẻ em &lt; 9 tuổi</h3>
{html_table(["Hạng mục dịch vụ", "Chi tiết bảng giá & Quy định áp dụng"], OTHER_PRICING_ROWS)}

<h2>PHẦN 6. BỘ QUY TẮC CSKH &amp; XỬ LÝ TRƯỜNG HỢP ĐẶC BIỆT</h2>
{html_table(["Tình huống đặc biệt", "Mức độ", "Quy trình xử lý chuẩn bắt buộc"], SPECIAL_CASES_ROWS)}

<h2>PHẦN 7. BỘ CƠ SỞ DỮ LIỆU QA CHUẨN 2026 ({len(qa_items)} CÂU HỎI – ĐÁP ĐÀO TẠO)</h2>
{''.join(qa_sections_html)}

<h2>PHẦN 8. HƯỚNG DẪN NHÂN VIÊN HỎI AI TRONG CO-PILOT STUDIO</h2>
<ul>
  <li>Mở <strong>Co-Pilot Studio (<span class="mono">/copilot/index.html</span>)</strong> → chọn tab <strong>📋 Vận Hành &amp; 🎓 Đào Tạo AI</strong>.</li>
  <li>Chọn ngôn ngữ (Tiếng Việt / English / Myanmar) và 1 trong 3 chế độ: <strong>🎓 Hỏi tình huống / SOP</strong>, <strong>💬 Soạn tin trả lời khách</strong>, hoặc <strong>🎯 Luyện tập tình huống (Quiz)</strong>.</li>
  <li>Có thể bấm nút <strong>📎</strong> để đính kèm ảnh hộ chiếu, dấu xuất cảnh, sơ đồ ghế hoặc hóa đơn cho AI kiểm tra.</li>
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
    print(f"[OK] Saved PDF: {OUT_PDF} ({OUT_PDF.stat().st_size:,} bytes)")


def main():
    milestone_samples = collect_chat_milestones()
    qa_items = load_master_qa()
    print(f"Loaded {len(qa_items)} QA items and {len(milestone_samples)} chat milestone groups.")
    build_docx(milestone_samples, qa_items)
    build_html_and_pdf(milestone_samples, qa_items)


if __name__ == "__main__":
    main()
