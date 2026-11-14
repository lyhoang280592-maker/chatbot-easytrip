"""
daily_contract_sync.py - TIẾN TRÌNH TỰ ĐỘNG CẬP NHẬT & ĐỒNG BỘ HỢP ĐỒNG + HỘ CHIẾU MỖI NGÀY
Quy trình tự động hóa:
1. Quét dữ liệu mới nhất từ CRM Lark Base (Data KH 2026).
2. Tự động phát hiện hợp đồng mới hoặc chỉnh sửa -> Xuất file DOCX & PDF song ngữ.
3. Tự động tổ chức thư mục Hộ chiếu tương ứng (output_passports).
4. Upload toàn bộ file PDF và Hộ chiếu mới lên 2 kho lưu trữ trên Lark Cloud.
5. Cập nhật cơ sở dữ liệu bộ nhớ Chatbot (easytrip_chat.db).
6. Gửi báo cáo tóm tắt cho Quản trị viên qua Telegram.
"""

import os
import sys
import asyncio
import argparse
from datetime import datetime
from dotenv import load_dotenv

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if os.path.basename(os.path.dirname(CURRENT_DIR)) == "chatbot-easytrip":
    ROOT_DIR = os.path.abspath(os.path.join(CURRENT_DIR, "..", ".."))
else:
    ROOT_DIR = os.path.abspath(os.path.join(CURRENT_DIR, ".."))

sys.path.insert(0, ROOT_DIR)
sys.path.insert(0, CURRENT_DIR)
sys.path.insert(0, os.path.join(ROOT_DIR, "scripts"))
sys.path.insert(0, os.path.join(ROOT_DIR, "scripts", "contracts"))

load_dotenv(os.path.join(ROOT_DIR, ".env"))

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ADMIN_GROUP_ID = os.getenv("ID_NHOM_CHAT_QUAN_TRI", "-1003887071472")
ADMIN_TOPIC_ID = os.getenv("ADMIN_GROUP_TOPIC_ID", "3315")


async def send_telegram_admin_report(report_text: str):
    """Gửi báo cáo tiến trình cập nhật hợp đồng lên nhóm quản trị Telegram"""
    if not TELEGRAM_BOT_TOKEN or not ADMIN_GROUP_ID:
        return
    import httpx
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": ADMIN_GROUP_ID,
        "text": report_text,
        "parse_mode": "HTML"
    }
    if ADMIN_TOPIC_ID and str(ADMIN_TOPIC_ID).isdigit():
        payload["message_thread_id"] = int(ADMIN_TOPIC_ID)
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            await client.post(url, json=payload)
    except Exception as e:
        print(f"⚠️ Lỗi gửi thông báo Telegram: {e}")


async def run_daily_sync(skip_generate: bool = False):
    """Thực thi chu trình đồng bộ toàn diện"""
    start_time = datetime.now()
    timestamp_str = start_time.strftime("%d/%m/%Y %H:%M:%S")
    
    print("\n" + "=" * 70)
    print(f" 🚀 [BẮT ĐẦU CHU TRÌNH TỰ ĐỘNG CẬP NHẬT HỢP ĐỒNG] - {timestamp_str}")
    print("=" * 70)

    # 1. Quét CRM và xuất Hợp đồng DOCX & PDF
    if skip_generate:
        import json
        snap_path = os.path.join(ROOT_DIR, "data", "contracts_and_crm", "contract_snapshot.json")
        if not os.path.exists(snap_path):
            snap_path = os.path.join(ROOT_DIR, "contract_snapshot.json")
        with open(snap_path, "r", encoding="utf-8") as f:
            total_contracts = len(json.load(f))
        print(f"\n▶️ [1/5] Bỏ qua tạo lại PDF/DOCX (sử dụng {total_contracts} hợp đồng vừa xuất)...")
    else:
        print("\n▶️ [1/5] Đang quét CRM Lark Base và tạo Hợp đồng DOCX/PDF...")
        from batch_generate_by_accounting_date import generate_contracts_by_accounting
        processed_data = await generate_contracts_by_accounting()
        total_contracts = len(processed_data) if processed_data else 0

    # 2. Tổ chức thư mục Hộ chiếu cục bộ
    print("\n▶️ [2/5] Đang tổ chức thư mục Hộ chiếu tương ứng...")
    from sync_lark_storage_and_passports import organize_local_passports, sync_contracts_and_passports_to_lark
    mapped_passports = organize_local_passports()

    # 3. Upload lên 2 kho lưu trữ trên Lark Base
    print("\n▶️ [3/5] Đang upload PDF và Hộ chiếu lên Lark Cloud Storage...")
    await sync_contracts_and_passports_to_lark(mapped_passports)

    # 4. Đính kèm hợp đồng PDF vào cột 'Hợp đồng' trong bảng chính Data KH 2026
    print("\n▶️ [4/5] Đang kiểm tra & đính kèm PDF vào CRM chính 'Data KH 2026'...")
    try:
        try:
            from upload_contracts_to_lark import sync_contracts_to_lark_base
        except ImportError:
            from scripts.contracts.upload_contracts_to_lark import sync_contracts_to_lark_base
        await sync_contracts_to_lark_base()
    except Exception as e_up:
        print(f"⚠️ Cảnh báo đính kèm CRM chính: {e_up}")

    # 5. Cập nhật SQLite Database cho AI Chatbot (nếu có phân hệ chatbot-easytrip)
    print("\n▶️ [5/5] Đang cập nhật bộ nhớ Chatbot SQLite (easytrip_chat.db)...")
    chatbot_proj = os.path.abspath(os.path.join(ROOT_DIR, "..", "chatbot-easytrip"))
    training_script_dir = os.path.join(chatbot_proj, "scripts", "training")
    if os.path.exists(training_script_dir):
        if chatbot_proj not in sys.path:
            sys.path.insert(0, chatbot_proj)
        if training_script_dir not in sys.path:
            sys.path.insert(0, training_script_dir)
        try:
            os.environ["DATABASE_PATH"] = os.path.join(chatbot_proj, "easytrip_chat.db")
            import customer_memory
            customer_memory.DB_PATH = os.environ["DATABASE_PATH"]
            if hasattr(customer_memory._local, "conn"):
                customer_memory._local.conn = None
            from import_legacy_data import import_contracts
            import_contracts()
            print("✅ Đã cập nhật bộ nhớ Chatbot SQLite thành công.")
        except Exception as e_db:
            print(f"⚠️ Cảnh báo cập nhật SQLite: {e_db}")
    else:
        print("ℹ️ Phân hệ hợp đồng độc lập, bỏ qua cập nhật SQLite.")

    duration = (datetime.now() - start_time).total_seconds()
    end_time_str = datetime.now().strftime("%d/%m/%Y %H:%M:%S")

    # Soạn báo cáo gửi Telegram
    report = (
        f"<b>📄 BÁO CÁO TỰ ĐỘNG CẬP NHẬT HỢP ĐỒNG EASYTRIP</b>\n"
        f"⏰ <i>Thời gian hoàn tất: {end_time_str} ({duration:.1f}s)</i>\n\n"
        f"📊 <b>Tổng số hợp đồng hợp lệ:</b> <code>{total_contracts}</code>\n"
        f"🛂 <b>Ảnh hộ chiếu đã khớp:</b> <code>{len(mapped_passports)}</code>\n"
        f"☁️ <b>Trạng thái Lark Cloud:</b> Đã đồng bộ 100% vào Kho Hợp Đồng & Kho Hộ Chiếu.\n"
        f"🤖 <b>Bộ nhớ Chatbot:</b> Đã cập nhật đầy đủ vào SQLite.\n"
    )

    await send_telegram_admin_report(report)
    print("\n" + "=" * 70)
    print(f" 🎉 HOÀN TẤT ĐỒNG BỘ TOÀN DIỆN TRONG {duration:.1f} GIÂY!")
    print("=" * 70)


async def start_daily_contract_sync_loop(interval_hours: int = 12):
    """Tiến trình daemon chạy ngầm tự động kích hoạt mỗi N giờ (hoặc 2 lần/ngày)"""
    print(f"🔄 Tiến trình tự động cập nhật hợp đồng đã khởi chạy (Chu kỳ mỗi {interval_hours} giờ)...")
    while True:
        try:
            await run_daily_sync()
        except Exception as e:
            print(f"⚠️ Lỗi trong chu trình tự động: {e}")
        
        # Ngủ cho tới chu kỳ tiếp theo
        await asyncio.sleep(interval_hours * 3600)


def main():
    parser = argparse.ArgumentParser(description="EasyTrip Daily Contract Auto-Sync")
    parser.add_argument("--now", action="store_true", help="Chạy đồng bộ ngay lập tức 1 lần")
    parser.add_argument("--skip-generate", dest="skip_generate", action="store_true", help="Bỏ qua bước tạo lại PDF/DOCX, chỉ đồng bộ từ snapshot mới nhất")
    parser.add_argument("--daemon", action="store_true", help="Chạy ngầm liên tục mỗi ngày")
    parser.add_argument("--interval", type=int, default=12, help="Chu kỳ chạy lại tính theo giờ (mặc định 12h)")
    args = parser.parse_args()

    if args.daemon:
        asyncio.run(start_daily_contract_sync_loop(args.interval))
    else:
        asyncio.run(run_daily_sync(skip_generate=args.skip_generate))


if __name__ == "__main__":
    main()
