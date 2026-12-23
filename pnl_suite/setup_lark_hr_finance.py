import argparse
import json
import pathlib
import sys
import urllib.error
import urllib.request

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

import os
BASE_DIR = pathlib.Path(__file__).resolve().parent
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())
APP_ID = os.environ.get("LARK_APP_ID", "cli_aaf335eab3f81e13")
APP_SECRET = os.environ.get("LARK_APP_SECRET", "")
APP_TOKEN = os.environ.get("LARK_APP_TOKEN", "QIdAbCjeuaa6oxs9fyGjrHNapsh")

# Định nghĩa 4 bảng chuẩn Quản trị Nhân sự (HR) & Kế toán Tài chính (FIN) trên Lark Base
SCHEMA_AND_SEED = [
    {
        "name": "HR_01_Ho_So_Nhan_Su",
        "fields": [
            ("Mã NV", 1, None),
            ("Họ và tên", 1, None),
            ("Khối Biên chế", 3, ["Khối 1", "Khối 2"]),
            ("Chức danh", 1, None),
            ("Trạng thái", 3, ["Đang làm việc", "Thử việc", "Đã nghỉ"]),
            ("Lương cơ bản (VNĐ)", 2, None),
            ("Lương đóng BHXH (VNĐ)", 2, None),
            ("Số Người Phụ Thuộc (NPT)", 2, None),
            ("Số điện thoại", 1, None),
            ("STK Ngân hàng (Chi ngày 05)", 1, None),
            ("CCCD / Lý lịch 4 vòng", 1, None),
            ("Ghi chú", 1, None),
        ],
        "seed": [
            ["NV01", "GM / Điều hành Ca Sáng (07:30-16:30)", "Khối 1", "Tổng Quản lý & Điều hành", "Đang làm việc", 0, 0, 0, "", "", "Đã xác minh", "Thưởng 2% Net Profit quý"],
            ["NV02", "Điều hành Ca Chiều/Tối + Kế toán", "Khối 1", "Điều hành & Kế toán Nội bộ", "Đang làm việc", 0, 0, 0, "", "", "Đã xác minh", "Thưởng 2% Net Profit quý"],
            ["NV03", "Trưởng nhóm Điều phối Babysitter + CSKH", "Khối 2", "Điều phối & CSKH Đa ngôn ngữ", "Đang làm việc", 0, 0, 0, "", "", "Đủ 4 vòng", "Hoa hồng VIP & bán chéo 25%"],
            ["NV04", "Nanny Rose", "Khối 2", "Bảo mẫu In-House", "Đang làm việc", 0, 0, 0, "", "", "Đủ 4 vòng", "Trẻ 3 tháng - 1 tuổi"],
            ["NV05", "Nanny Kim", "Khối 2", "Bảo mẫu In-House", "Đang làm việc", 0, 0, 0, "", "", "Đủ 4 vòng", "Chăm sóc quốc tế"],
            ["NV06", "Nanny Isabella", "Khối 2", "Bảo mẫu In-House", "Đang làm việc", 0, 0, 0, "", "", "Đủ 4 vòng", "Trẻ 3-7 tuổi"],
            ["NV07", "Nanny Tamara", "Khối 2", "Bảo mẫu In-House", "Đang làm việc", 0, 0, 0, "", "", "Đủ 4 vòng", "In-House"],
            ["NV08", "Nanny Mina / Mila", "Khối 2", "Bảo mẫu In-House", "Đang làm việc", 0, 0, 0, "", "", "Đủ 4 vòng", "In-House"],
        ],
    },
    {
        "name": "HR_02_Cham_Cong_Thang",
        "fields": [
            ("Kỳ lương (YYYY-MM)", 1, None),
            ("Mã NV", 1, None),
            ("Họ và tên", 1, None),
            ("Khối Biên chế", 3, ["Khối 1", "Khối 2"]),
            ("Công chuẩn", 2, None),
            ("Ngày công thực tế", 2, None),
            ("Giờ ca tối sau 18h", 2, None),
            ("Số lần lưu trú xa (500k)", 2, None),
            ("Review 5.0★ khen đích danh", 2, None),
            ("Hoa hồng VIP & Bán chéo 25%", 2, None),
            ("Thưởng KPI không lỗi", 2, None),
            ("Khấu trừ / Tạm ứng", 2, None),
            ("Ghi chú", 1, None),
        ],
        "seed": [
            ["2026-11", "NV01", "GM / Điều hành Ca Sáng (07:30-16:30)", "Khối 1", 26, 26, 0, 0, 0, 0, 0, 0, "Chốt công ngày 25"],
            ["2026-11", "NV02", "Điều hành Ca Chiều/Tối + Kế toán", "Khối 1", 26, 26, 0, 0, 0, 0, 0, 0, "Chốt công ngày 25"],
            ["2026-11", "NV03", "Trưởng nhóm Điều phối Babysitter + CSKH", "Khối 2", 26, 26, 0, 0, 0, 0, 0, 0, "Chốt công ngày 25"],
            ["2026-11", "NV04", "Nanny Rose", "Khối 2", 26, 26, 0, 0, 0, 0, 0, 0, ""],
            ["2026-11", "NV05", "Nanny Kim", "Khối 2", 26, 26, 0, 0, 0, 0, 0, 0, ""],
            ["2026-11", "NV06", "Nanny Isabella", "Khối 2", 26, 26, 0, 0, 0, 0, 0, 0, ""],
            ["2026-11", "NV07", "Nanny Tamara", "Khối 2", 26, 26, 0, 0, 0, 0, 0, 0, ""],
            ["2026-11", "NV08", "Nanny Mina / Mila", "Khối 2", 26, 26, 0, 0, 0, 0, 0, 0, ""],
        ],
    },
    {
        "name": "FIN_01_Chi_Phi_OPEX",
        "fields": [
            ("Tháng (YYYY-MM)", 1, None),
            ("Nguồn chi", 3, ["Sổ chính - Data KH 2026", "Ngoài sổ - Khách ngoài sổ"]),
            ("Nhóm chi phí", 3, ["Thuê văn phòng", "Điện nước", "Nước uống", "Hoa", "Văn phòng phẩm", "Ăn ca nhân viên", "Marketing / Ads", "Chi phí khác"]),
            ("Tài khoản kế toán", 3, ["TK 641 - Chi phí bán hàng", "TK 642 - Chi phí QLDN"]),
            ("Số tiền (VNĐ)", 2, None),
            ("VAT đầu vào khấu trừ", 2, None),
            ("Trạng thái chi", 3, ["Dự kiến ngày 05", "Đã thanh toán"]),
            ("Ghi chú", 1, None),
        ],
        "seed": [
            ["2026-11", "Sổ chính - Data KH 2026", "Thuê văn phòng", "TK 642 - Chi phí QLDN", 15000000, 0, "Dự kiến ngày 05", "21 Phan Vinh, Nha Trang"],
            ["2026-11", "Sổ chính - Data KH 2026", "Điện nước", "TK 642 - Chi phí QLDN", 5000000, 0, "Dự kiến ngày 05", "Thanh toán ngày 05"],
            ["2026-11", "Sổ chính - Data KH 2026", "Nước uống", "TK 642 - Chi phí QLDN", 300000, 0, "Dự kiến ngày 05", "Nước uống văn phòng"],
            ["2026-11", "Sổ chính - Data KH 2026", "Hoa", "TK 641 - Chi phí bán hàng", 4000000, 0, "Dự kiến ngày 05", "Hoa lễ tân / văn phòng"],
            ["2026-11", "Sổ chính - Data KH 2026", "Văn phòng phẩm", "TK 642 - Chi phí QLDN", 1000000, 0, "Dự kiến ngày 05", "In hợp đồng, mực in"],
            ["2026-11", "Ngoài sổ - Khách ngoài sổ", "Ăn ca nhân viên", "TK 642 - Chi phí QLDN", 9000000, 0, "Dự kiến ngày 05", "Chi riêng từ nguồn Khách ngoài sổ"],
        ],
    },
    {
        "name": "FIN_02_So_Quy_Va_Thue",
        "fields": [
            ("Kỳ (YYYY-MM)", 1, None),
            ("Tài khoản / Quỹ", 3, [
                "VCB Công ty (1068582577 - Đại lý)",
                "BIDV Cá nhân (8836142054 - Khách lẻ)",
                "Quỹ Tiền mặt VP 21 Phan Vinh",
            ]),
            ("Số dư đầu kỳ", 2, None),
            ("Tổng thu trong kỳ", 2, None),
            ("Tổng chi trong kỳ", 2, None),
            ("VAT phải nộp (8%)", 2, None),
            ("TNDN tạm tính (15%/17%)", 2, None),
            ("Trạng thái đối soát", 3, ["Khớp 0đ", "Đang rà soát"]),
            ("Ghi chú", 1, None),
        ],
        "seed": [
            ["2026-11", "VCB Công ty (1068582577 - Đại lý)", 0, 0, 0, 0, 0, "Đang rà soát", "Đối soát tài khoản công ty"],
            ["2026-11", "BIDV Cá nhân (8836142054 - Khách lẻ)", 0, 0, 0, 0, 0, "Đang rà soát", "Đối soát khách lẻ"],
            ["2026-11", "Quỹ Tiền mặt VP 21 Phan Vinh", 0, 0, 0, 0, 0, "Đang rà soát", "Khách cũ Telegram + ăn ca"],
        ],
    },
]


def export_lark_import_excel(out_path):
    wb = openpyxl.Workbook()
    navy = PatternFill("solid", fgColor="0F172A")
    white_bold = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    reg_font = Font(name="Calibri", size=10, color="1E293B")
    thin = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    for idx, tbl in enumerate(SCHEMA_AND_SEED):
        ws = wb.active if idx == 0 else wb.create_sheet(tbl["name"])
        ws.title = tbl["name"]
        headers = [f[0] for f in tbl["fields"]]
        for c, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=c, value=h)
            cell.fill = navy
            cell.font = white_bold
            cell.border = thin
            cell.alignment = Alignment(horizontal="center")
        for r_i, row_vals in enumerate(tbl["seed"], start=2):
            for c, v in enumerate(row_vals, 1):
                cell = ws.cell(row=r_i, column=c, value=v)
                cell.font = reg_font
                cell.border = thin
                if isinstance(v, (int, float)) and abs(v) >= 1000:
                    cell.number_format = "#,##0"
        for c in range(1, len(headers) + 1):
            ws.column_dimensions[get_column_letter(c)].width = 24

    wb.save(out_path)
    print(f"✅ Đã xuất file mẫu Import 1-Click lên Lark Base: {out_path}")


def push_tables_to_lark():
    req = urllib.request.Request(
        "https://open.larksuite.com/open-apis/auth/v3/tenant_access_token/internal",
        data=json.dumps({"app_id": APP_ID, "app_secret": APP_SECRET}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    token = json.loads(urllib.request.urlopen(req, timeout=15).read().decode())["tenant_access_token"]
    hdr = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    def api_get(url):
        with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=20) as r:
            return json.loads(r.read().decode())

    def api_post(url, payload):
        r = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers=hdr, method="POST")
        try:
            with urllib.request.urlopen(r, timeout=25) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            return {"http_error": e.code, "body": e.read().decode("utf-8", errors="ignore")}

    existing = {t["name"]: t["table_id"] for t in api_get(f"https://open.larksuite.com/open-apis/bitable/v1/apps/{APP_TOKEN}/tables")["data"]["items"]}
    for tbl in SCHEMA_AND_SEED:
        tname = tbl["name"]
        if tname in existing:
            print(f"ℹ️ Bảng '{tname}' đã tồn tại trên Lark ({existing[tname]}).")
            continue
        fields_payload = []
        for fname, ftype, opts in tbl["fields"]:
            fd = {"field_name": fname, "type": ftype}
            if opts:
                fd["property"] = {"options": [{"name": o} for o in opts]}
            fields_payload.append(fd)
        res = api_post(
            f"https://open.larksuite.com/open-apis/bitable/v1/apps/{APP_TOKEN}/tables",
            {"table": {"name": tname, "default_view_name": "Danh sách chuẩn", "fields": fields_payload}},
        )
        if res.get("code") == 0:
            tid = res["data"]["table_id"]
            print(f"✅ Đã tạo bảng '{tname}' trên Lark ({tid}) — đang nạp dữ liệu mẫu...")
            fnames = [f[0] for f in tbl["fields"]]
            records_payload = [{"fields": {fnames[i]: row[i] for i in range(len(fnames)) if row[i] != ""}} for row in tbl["seed"]]
            api_post(
                f"https://open.larksuite.com/open-apis/bitable/v1/apps/{APP_TOKEN}/tables/{tid}/records/batch_create",
                {"records": records_payload},
            )
        else:
            print(f"⚠️ Chưa có quyền ghi để tự tạo '{tname}' trên Lark: {res}")
            print("   -> Vào Lark Wiki 'Data' -> Share -> Cấp quyền 'Can Edit' cho App Lark, hoặc dùng nút Import Excel với file Lark_Import_HR_Va_Tai_Chinh_2026.xlsx!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--push-lark", action="store_true", help="Tự tạo 4 bảng trực tiếp trên Lark Base (cần quyền Can Edit)")
    args = parser.parse_args()

    out_xlsx = BASE_DIR / "Lark_Import_HR_Va_Tai_Chinh_2026.xlsx"
    export_lark_import_excel(out_xlsx)
    if args.push_lark:
        push_tables_to_lark()
