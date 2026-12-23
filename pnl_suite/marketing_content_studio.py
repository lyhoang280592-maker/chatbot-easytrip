"""
EasyTrip AI Marketing Content Studio & Branded Image Generator
--------------------------------------------------------------
Chuyên biệt cho Quản lý EasyTrip:
1. Phân tích thiếu sót (Gap Audit) của EasyTrip trên đa kênh (Telegram, Facebook, Zalo, Website, 4 thị trường).
2. Tự động đề xuất các bài viết sẵn sàng đăng (kèm bản tóm tắt tiếng Việt cho bài RU/EN/KO + link UTM).
3. Tự động tạo Image Prompt & sinh ảnh bài đăng (ưu tiên Gemini Image API, fallback Pillow Banner 1080x1080)
   và **LUÔN LUÔN ghép Logo chính hãng EasyTrip (`assets/easytrip-logo.png`)** vào ảnh.
4. Quy trình Quản lý: Chỉnh sửa nhẹ nội dung / prompt -> Tạo lại ảnh có logo -> Phê duyệt (APPROVED) -> Copy & Tải ảnh về đăng.
"""

import base64
import datetime
import io
import json
import os
import pathlib
import re
import textwrap
import urllib.request

from PIL import Image, ImageDraw, ImageEnhance, ImageFont

import marketing_intel_engine as mkt
import qa_audit_engine as qa

BASE_DIR = pathlib.Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "output"
UPLOAD_DIR = OUT_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
LOGO_PATH = BASE_DIR / "assets" / "easytrip-logo.png"
MARKETING_DB_DIR = BASE_DIR / "assets" / "marketing_db"
BRAND_ASSETS_FILE = MARKETING_DB_DIR / "brand_assets.json"
STUDIO_FILE = OUT_DIR / "marketing_posts_studio.json"

VN_TZ = datetime.timezone(datetime.timedelta(hours=7))


def _now_str():
    return datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M:%S")


def _today_str():
    return datetime.datetime.now(VN_TZ).strftime("%Y-%m-%d")


def _load_studio():
    if STUDIO_FILE.exists():
        try:
            return json.loads(STUDIO_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"generated_at": "", "engine": "", "gaps": [], "posts": []}


def _save_studio(data):
    STUDIO_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


# ==============================================================================
# 1. PHÂN TÍCH THIẾU SÓT ĐA KÊNH & TỰ ĐỘNG ĐỀ XUẤT BÀI VIẾT + PROMPT ẢNH
# ==============================================================================

def _build_default_gaps_and_posts(report):
    today = _today_str()
    cs = (report or {}).get("chat_signals") or {}
    topics = cs.get("topics") or []
    top_topic = topics[0]["label"] if topics else "Xe buýt / Ghế / Trẻ em"
    by_plat = {p.get("platform"): p for p in (cs.get("by_platform") or [])}
    fb_sessions = (by_plat.get("Facebook") or {}).get("sessions", 0)
    zalo_sessions = (by_plat.get("Zalo") or {}).get("sessions", 0)

    gaps = [
        {
            "channel": "Facebook & Instagram",
            "severity": "HIGH",
            "issue": f"Lượng phiên Facebook hiện thấp ({fb_sessions} phiên so với Telegram) và thiếu bài đăng trực quan giải đáp '{top_topic}'.",
            "fix": "Đăng chuỗi bài có ảnh thiết kế mang logo EasyTrip + nút nhắn tin gắn UTM để kéo khách Âu-Mỹ & Hàn Quốc.",
        },
        {
            "channel": "Telegram Cộng đồng (Nga & CIS)",
            "severity": "HIGH",
            "issue": "Đối thủ (Dyadya Vanya, Innam...) phủ dày lịch chạy xe & ưu đãi gia đình, trong khi EasyTrip cần đẩy mạnh hơn lợi thế trẻ <9 tuổi miễn phí vé xe & giá 3.4M Bờ Y.",
            "fix": "Đăng bài lịch xe tuần kèm ảnh nhận diện xe giường nằm đỏ EasyTrip và link đặt nhanh @easytripvisa_co_ltd.",
        },
        {
            "channel": "Zalo OA & Thị trường Hàn/Ả Rập",
            "severity": "MEDIUM",
            "issue": f"Kênh Zalo OA ({zalo_sessions} phiên) và nhóm khách Hàn Quốc (Naver/Kakao) chưa có nội dung định kỳ cho E-Visa khẩn 4h & Fast Track.",
            "fix": "Phát hành bài review 5.0★ thực tế + cam kết hoàn tiền 100% và ưu đãi bán chéo -25% Babysitter Vietnam.",
        },
    ]

    posts = [
        {
            "id": f"post_{today}_ru_bus",
            "market": "RU",
            "channel": "Telegram / Facebook RU",
            "gap_addressed": "Cạnh tranh trực diện đối thủ Nga-CIS bằng lợi thế trẻ <9 tuổi miễn phí & giá 3.4M ₫ Bờ Y",
            "title": "🚍 Визаран из Нячанга (Лаос Бо-И / Камбоджа Мокбай) — Дети до 9 лет БЕСПЛАТНО!",
            "vi_summary": "Bài tiếng Nga quảng bá lịch xe Visa Run Nha Trang (45D hàng ngày 1.4M, Combo 90D Bờ Y 3.4M, Mộc Bài 4.4M), nhấn mạnh trẻ <9 tuổi miễn phí vé xe & giảm 25% khách Babysitter Vietnam.",
            "body": (
                "🚍 ВИЗАРАН ИЗ НЯЧАНГА С ОФИЦИАЛЬНОЙ КОМПАНИЕЙ EASY TRIP & VISA (ИНН 4202051389)\n\n"
                "Планируете продлить пребывание во Вьетнаме без переплат и рисков? Выбирайте комфортный слипбас и прозрачные цены:\n"
                "• 🇱🇦 45 дней Бо-И (Лаос) — 1.400.000 ₫ (выезд ежедневно в 21:15 / 21:30)\n"
                "• 🇱🇦 Комбо 90 дней Бо-И (Слипбас + E-Visa 4ч) — 3.400.000 ₫ (Вт / Чт / Вс)\n"
                "• 🇰🇭 Комбо 90 дней Мокбай (+ виза Камбоджи) — 4.400.000 ₫ (для всех гражданств)\n"
                "• 👶 Дети до 9 лет — АВТОБУС БЕСПЛАТНО!\n"
                "• 🎁 Скидка -25% для клиентов Babysitter Vietnam\n\n"
                "👉 Рассчитать цену и выбрать место: https://vietnamvisapass.com/?lang=ru&utm_source=telegram&utm_medium=social&utm_campaign=ru_visarun_weekly\n"
                "💬 Менеджер 24/7: @easytripvisa_co_ltd\n"
                "#ВизаранНячанг #ВизаВьетнам #EasyTripVisa #Нячанг2026"
            ),
            "banner_headline": "ВИЗАРАН НЯЧАНГ · ОТ 1.4M ₫\nДЕТИ ДО 9 ЛЕТ БЕСПЛАТНО!",
            "banner_sub": "45D Ежедневно · 90D Комбо 3.4M ₫ · Официально (ИНН 4202051389)",
            "image_prompt": (
                "Modern luxury red Vietnamese sleeper bus parked cleanly at twilight along a scenic coastal highway in Nha Trang Vietnam, "
                "warm golden sunset reflections, glowing turquoise accents, ultra-clean travel photography, high contrast, "
                "leave clean dark navy space at top-left for brand logo, 1:1 square social media banner, no text."
            ),
            "status": "DRAFT",
            "image_url": "",
            "image_engine": "",
            "updated_at": _now_str(),
        },
        {
            "id": f"post_{today}_en_evisa",
            "market": "EN",
            "channel": "Facebook Expat Groups / Instagram",
            "gap_addressed": "Tăng phủ sóng Facebook/IG cho khách Âu-Mỹ cần E-Visa khẩn 4h & tránh Overstay",
            "title": "⚡ Need a Vietnam 90-Day E-Visa in 4 Hours? Zero Hidden Fees · 100% Refund Guarantee",
            "vi_summary": "Bài tiếng Anh đánh trúng khách Âu-Mỹ sắp hết hạn visa: E-Visa khẩn 4h (2.6M ₫), Combo 90D Mộc Bài cho mọi quốc tịch, cam kết hoàn tiền 100%.",
            "body": (
                "⚡ VISA EXPIRING SOON? DON'T RISK AN OVERSTAY FINE IN VIETNAM!\n\n"
                "Easy Trip & Visa Co., Ltd (Licensed Tax ID: 4202051389 · Operating since 2015) provides fast, transparent border & e-visa solutions:\n"
                "✅ Urgent 90-Day E-Visa in 4 Hours — 2.600.000 ₫\n"
                "✅ Nha Trang ⇄ Moc Bai 90D Combo (All Nationalities) — 5.000.000 ₫\n"
                "✅ Da Nang ⇄ Lao Bao Same-Day 90D Combo — 3.800.000 ₫\n"
                "✅ VIP Airport Fast Track (SGN, HAN, DAD, CXR, PQC) — Skip 90-min queues!\n"
                "🛡️ 100% Service & State Fee Refund Guarantee if unperformed.\n\n"
                "👉 Instant Price Calculator: https://vietnamvisapass.com/?lang=en&utm_source=facebook&utm_medium=social&utm_campaign=en_urgent_evisa\n"
                "💬 WhatsApp 24/7: +84 85 320 1277 | Telegram: @visaEASYTRIP\n"
                "#VietnamEVisa #VietnamVisaRun #NhaTrangExpats #DaNangExpats #EasyTripVisa"
            ),
            "banner_headline": "URGENT VIETNAM E-VISA 4H\nZERO HIDDEN FEES · 100% REFUND",
            "banner_sub": "Nha Trang · Da Nang · Hanoi | VIP Sleeper Bus & Fast Track",
            "image_prompt": (
                "Minimalist luxury travel photography of an international passport with a glowing emerald approved stamp next to a sleek boarding pass "
                "on a dark navy marble desk, soft cyan ambient rim lighting, premium concierge aesthetic, clean composition with space at top-left for logo, 1:1 square, no text."
            ),
            "status": "DRAFT",
            "image_url": "",
            "image_engine": "",
            "updated_at": _now_str(),
        },
        {
            "id": f"post_{today}_ko_fasttrack",
            "market": "KO",
            "channel": "Naver Cafe / Kakao / Facebook KR",
            "gap_addressed": "Mở rộng thị trường Hàn Quốc biên lợi nhuận cao với combo E-Visa 4h + Fast Track sân bay",
            "title": "⭐ 베트남 입국 대기줄 5분 컷! 긴급 E-비자 4시간 & VIP 공항 패스트트랙",
            "vi_summary": "Bài tiếng Hàn đánh vào dịch vụ VIP Airport Fast Track (Cam Ranh, Đà Nẵng, Nội Bài, Tân Sơn Nhất) + E-Visa khẩn 4h + giảm 25% khách Babysitter Vietnam.",
            "body": (
                "⭐ 나트랑·다낭·하노이·호치민 공항 입국, 1시간 넘게 줄 서지 마세요!\n\n"
                "정식 등록 법인 Easy Trip & Visa (사업자번호 4202051389)가 빠르고 안전한 입국과 비자 연장을 책임집니다:\n"
                "• ⚡ 긴급 90일 E-비자 (4시간 발급): 2.600.000 ₫\n"
                "• 👑 공항 VIP 패스트트랙 (하노이/호치민 1.2M ₫ · 다낭/깜란/푸꾸옥 1.855M ₫)\n"
                "• 🚌 나트랑 ⇄ 라오스 보이(Bo Y) 비자런 (45일 1.4M ₫ / 90일 콤보 4.0M ₫)\n"
                "• 🎁 Babysitter Vietnam 고객님 25% 특별 할인 + 만 9세 미만 버스 무료!\n\n"
                "👉 1초 견적 계산하기: https://vietnamvisapass.com/?lang=kr&utm_source=naver&utm_medium=social&utm_campaign=ko_fasttrack_evisa\n"
                "💬 24시간 문의: WhatsApp +84 85 320 1277 | Telegram @visaEASYTRIP\n"
                "#베트남비자 #나트랑비자런 #베트남패스트트랙 #다낭긴급비자 #EasyTripVisa"
            ),
            "banner_headline": "베트남 긴급 E-비자 4시간\nVIP 공항 패스트트랙 5분 통과",
            "banner_sub": "나트랑 · 다낭 · 하노이 · 호치민 | 정식 법인 100% 환불 보장",
            "image_prompt": (
                "Bright modern international airport VIP priority lane in Vietnam, sleek architectural glass terminal, "
                "warm welcoming golden light mixed with deep navy and cyan luxury tones, clean editorial travel photography, "
                "negative space at top-left for brand logo, 1:1 square, no text."
            ),
            "status": "DRAFT",
            "image_url": "",
            "image_engine": "",
            "updated_at": _now_str(),
        },
        {
            "id": f"post_{today}_vi_family",
            "market": "VI",
            "channel": "Facebook / Zalo OA / Đối tác B2B",
            "gap_addressed": "Đẩy mạnh bán chéo hệ sinh thái EasyTrip × Babysitter Vietnam (-25%) & khách đại lý",
            "title": "🛡️ Easy Trip & Visa (MST 4202051389) — Hệ sinh thái Visa Run, E-Visa & Chăm sóc gia đình quốc tế",
            "vi_summary": "Bài tiếng Việt giới thiệu pháp lý minh bạch, văn phòng 21 Phan Vinh và đặc quyền giảm 25% khi dùng song hành Easy Trip & Visa × Babysitter Vietnam.",
            "body": (
                "🛡️ ĐỒNG HÀNH CÙNG DU KHÁCH & CHUYÊN GIA QUỐC TẾ TẠI VIỆT NAM TỪ 2015\n\n"
                "Công ty TNHH Easy Trip & Visa (MST: 4202051389 · VP 21 Phan Vinh, Nha Trang) cung cấp trọn gói dịch vụ minh bạch 100%:\n"
                "• 🚌 Xe giường nằm VIP Visa Run: Nha Trang (Bờ Y / Mộc Bài) · Đà Nẵng (Lao Bảo) · Hà Nội (Hữu Nghị)\n"
                "• ⚡ E-Visa khẩn 1h – 4h & Sửa lỗi E-Visa khẩn cấp\n"
                "• ⭐ VIP Airport Fast Track tại SGN, HAN, DAD, CXR, PQC\n"
                "• 👶 Đặc quyền gia đình: Trẻ < 9 tuổi MIỄN PHÍ vé xe + Giảm 25% phí Visa khi dùng dịch vụ Babysitter Vietnam!\n\n"
                "👉 Tính giá tự động & Đặt giữ ghế: https://vietnamvisapass.com/?lang=vi&utm_source=zalo&utm_medium=oa&utm_campaign=vi_ecosystem\n"
                "📞 Hotline / Zalo / WhatsApp 24/7: +84 85 320 1277\n"
                "#EasyTripVisa #VisaRunNhaTrang #EVisaKhan #BabysitterVietnam"
            ),
            "banner_headline": "EASY TRIP & VISA · MST 4202051389\nVISA RUN · E-VISA KHẨN 1H–4H",
            "banner_sub": "Trẻ < 9 tuổi miễn phí vé xe · Giảm 25% khách Babysitter Vietnam",
            "image_prompt": (
                "Premium corporate travel banner background featuring a coastal Vietnam sunrise over Nha Trang bay with subtle modern geometric dark-blue overlay, "
                "clean luxury hospitality vibe, space at top-left for logo, 1:1 square, no text."
            ),
            "status": "DRAFT",
            "image_url": "",
            "image_engine": "",
            "updated_at": _now_str(),
        },
    ]
    return {"engine": "studio_templates", "gaps": gaps, "posts": posts}


def _generate_posts_with_gemini(report):
    api_key = os.environ.get("GEMINI_API_KEY", qa.GEMINI_API_KEY).strip()
    if not api_key:
        return None

    today = _today_str()
    cs = (report or {}).get("chat_signals") or {}
    posts_brief = [
        {"market": p["market"], "source": p["source"], "title": p["title"][:120]}
        for p in ((report or {}).get("market_posts") or [])[:12]
    ]
    chat_brief = {
        "topics": (cs.get("topics") or [])[:5],
        "by_platform": (cs.get("by_platform") or [])[:4],
        "recent_questions": [q["text"][:90] for q in (cs.get("recent_customer_questions") or [])[:6]],
    }

    prompt = (
        "Bạn là Giám đốc Marketing (CMO) & Creative Director của Easy Trip & Visa Co., Ltd (MST 4202051389, Nha Trang, Việt Nam). "
        "Dịch vụ chính: Xe buýt Visa Run (Nha Trang - Bờ Y 1.4M/3.4M RU/4.0M EN; Mộc Bài 4.4M RU/5.0M EN; Đà Nẵng Lao Bảo 950k/3.8M; Hà Nội Hữu Nghị 1.2M/3.4M), "
        "E-Visa khẩn 1h-4h (4h: 2.0M RU / 2.6M EN-KR / 4.1M AR), VIP Airport Fast Track (1.2M-1.855M), trẻ <9t miễn phí vé xe, giảm 25% cho khách Babysitter Vietnam. "
        "KHÔNG đề cập vé máy bay, taxi hay thuê xe máy.\n"
        f"Hôm nay {today}. Dựa vào tin đối thủ & hội thoại khách hàng thực tế bên dưới, trả về DUY NHẤT 1 JSON hợp lệ (không markdown):\n"
        "{\n"
        '  "gaps": [{"channel": "tên kênh", "severity": "HIGH|MEDIUM", "issue": "thiếu sót thực tế của EasyTrip", "fix": "giải pháp cụ thể"}],\n'
        '  "posts": [\n'
        '    {\n'
        '      "id": "post_1", "market": "RU|EN|KO|VI", "channel": "kênh đăng",\n'
        '      "gap_addressed": "thiếu sót bài này giải quyết",\n'
        '      "title": "tiêu đề bài viết bằng đúng ngôn ngữ market",\n'
        '      "vi_summary": "tóm tắt 1 câu bằng tiếng Việt cho quản lý duyệt nhanh",\n'
        '      "body": "nội dung bài đăng hoàn chỉnh sẵn sàng copy đăng (có bullet, CTA kèm link https://vietnamvisapass.com/?utm_source=... và hashtags)",\n'
        '      "banner_headline": "2 dòng tiêu đề ngắn in lên ảnh banner (tối đa 55 ký tự)",\n'
        '      "banner_sub": "1 dòng phụ ngắn in lên ảnh (tối đa 65 ký tự)",\n'
        '      "image_prompt": "prompt tiếng Anh chi tiết để AI tạo ảnh nền du lịch/visa run 1:1 không chữ, chừa góc trên trái đặt logo"\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "Tạo đúng 3 gaps và 4 posts (1 RU, 1 EN, 1 KO, 1 VI).\n"
        f"TIN THỊ TRƯỜNG/ĐỐI THỦ:\n{json.dumps(posts_brief, ensure_ascii=False)}\n"
        f"TÍN HIỆU CHAT KHÁCH HÀNG:\n{json.dumps(chat_brief, ensure_ascii=False)}"
    )

    candidate_models = list(dict.fromkeys([
        m for m in (os.environ.get("GEMINI_MODEL", "").strip(), "gemini-2.5-flash", "gemini-3.6-flash") if m
    ]))
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }
    raw_payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    for model_name in candidate_models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        try:
            req = urllib.request.Request(
                url,
                data=raw_payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            txt = res["candidates"][0]["content"]["parts"][0]["text"].strip()
            txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.DOTALL)
            parsed = json.loads(txt)
            if isinstance(parsed, dict) and parsed.get("posts"):
                for i, p in enumerate(parsed["posts"], 1):
                    p["id"] = f"post_{today}_{i}_{str(p.get('market', 'en')).lower()}"
                    p.setdefault("status", "DRAFT")
                    p.setdefault("image_url", "")
                    p.setdefault("image_engine", "")
                    p["updated_at"] = _now_str()
                parsed["engine"] = "gemini_ai"
                parsed["model"] = model_name
                return parsed
        except Exception as e:
            print(f"⚠️ Gemini Content Studio ({model_name}) lỗi: {e}")
    print("⚠️ Gemini Content Studio fallback sang bộ mẫu chuẩn")
    return None


# ==============================================================================
# 2. TỰ TẠO ẢNH CÓ LOGO THƯƠNG HIỆU EASY TRIP (GEMINI IMAGE + PILLOW BRANDED BANNER)
# ==============================================================================

def _try_gemini_image_generation(image_prompt):
    """Thử sinh ảnh nền bằng Google Gemini Image Generation API (nếu API key hỗ trợ)."""
    api_key = os.environ.get("GEMINI_API_KEY", qa.GEMINI_API_KEY).strip()
    if not api_key or not image_prompt:
        return None
    payload = {
        "contents": [{"parts": [{"text": f"Generate a clean 1:1 travel marketing background image: {image_prompt}"}]}],
        "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]},
    }
    raw_payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    for model_name in ("gemini-2.5-flash-image", "gemini-3.1-flash-image", "gemini-3-pro-image"):
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
            req = urllib.request.Request(
                url,
                data=raw_payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=25) as resp:
                res = json.loads(resp.read().decode("utf-8"))
            for cand in res.get("candidates", []):
                for part in cand.get("content", {}).get("parts", []):
                    inline = part.get("inlineData") or part.get("inline_data")
                    if inline and inline.get("data"):
                        return Image.open(io.BytesIO(base64.b64decode(inline["data"]))).convert("RGBA"), model_name
        except Exception as e:
            print(f"⚠️ Gemini Image ({model_name}) lỗi: {e}")
    return None


def _load_font(size, bold=False, market=""):
    mkt_u = str(market or "").upper()
    candidates = []
    if mkt_u in ("KO", "KR"):
        candidates.extend([
            "C:/Windows/Fonts/malgunbd.ttf" if bold else "C:/Windows/Fonts/malgun.ttf",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansKR-Bold.ttf",
        ])
    candidates.extend([
        "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ])
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                continue
    return ImageFont.load_default()


def load_brand_assets():
    """Tải danh sách kho ảnh thương hiệu EasyTrip & Visa đã chuẩn hóa."""
    if BRAND_ASSETS_FILE.exists():
        try:
            data = json.loads(BRAND_ASSETS_FILE.read_text(encoding="utf-8"))
            assets = data.get("assets") or []
            return [a for a in assets if (MARKETING_DB_DIR / a.get("filename", "")).exists()]
        except Exception:
            pass
    return []


def recommend_brand_assets_for_post(post, limit=6):
    """Tự động chấm điểm và đề xuất Top ảnh từ kho EasyTrip & Visa phù hợp nhất với từng bài viết."""
    assets = load_brand_assets()
    if not assets:
        return []
    market = str(post.get("market") or "").upper()
    text_blob = " ".join([
        str(post.get("title") or ""),
        str(post.get("body") or ""),
        str(post.get("gap_addressed") or ""),
        str(post.get("vi_summary") or ""),
        str(post.get("image_prompt") or ""),
    ]).lower()

    title_l = str(post.get("title") or "").lower()
    # Nhận diện chủ đề chính của bài viết
    is_fasttrack = any(k in title_l for k in ("fast track", "fasttrack", "fast-track", "패스트트랙", "공항")) or (
        any(k in text_blob for k in ("fast track", "패스트트랙")) and not any(k in title_l for k in ("e-visa", "visarun", "визаран"))
    )
    is_evisa = any(k in title_l for k in ("e-visa", "evisa", "e-비자", "overstay")) or any(k in text_blob for k in ("e-visa", "evisa", "e-비자", "overstay", "khẩn 4h", "urgent"))
    is_bus = any(k in text_blob for k in ("bus", "sleeper", "слипбас", "автобус", "xe buýt", "xe giường", "visarun", "визаран", "비자런", "border"))
    is_family = any(k in text_blob for k in ("babysitter", "gia đình", "family", "trẻ", "дети", "văn phòng", "21 phan vinh", "mst", "4202051389", "pháp lý"))
    is_mocbai = any(k in text_blob for k in ("moc bai", "mộc bài", "мокбай", "cambodia", "campuchia"))
    is_laos = any(k in text_blob for k in ("bo y", "bờ y", "бо-и", "lao bao", "lao bảo", "laos", "lào", "лаос"))

    scored = []
    for a in assets:
        score = 0
        aid = a["id"]
        tags = set(t.lower() for t in (a.get("tags") or []))
        cat = a.get("category", "")
        lang = str(a.get("language") or "none").lower()
        has_text = bool(a.get("has_embedded_text"))

        # Ưu tiên ảnh sạch không chữ (dễ ghép tiêu đề đa ngôn ngữ đẹp)
        if not has_text and "clean-no-text" in tags:
            score += 34
        elif not has_text and lang == "none":
            score += 24
        elif not has_text:
            score += 12
        if a.get("design_tier") == "tier_1_master_brand":
            score += 10

        # Khớp chủ đề
        if is_fasttrack and (tags & {"fast-track", "airport", "vip"} or aid in ("etv_013", "loc_021")):
            score += 65
            if aid == "loc_021":
                score += 18
        if is_evisa and (tags & {"e-visa", "passport", "visa-service"} or aid in ("loc_020", "loc_011", "etv_065", "etv_005")):
            score += 50
            if any(k in title_l for k in ("e-visa", "evisa")) and aid in ("loc_020", "loc_011"):
                score += 30
        if is_bus and (tags & {"sleeper-bus", "visarun", "lien-hung", "fleet"} or cat == "poster_illustrated_visarun"):
            score += 48
            if aid in ("etv_071", "etv_090", "loc_023", "loc_008", "etv_014"):
                score += 24
        if is_family and (tags & {"family", "team", "office", "21-phan-vinh", "nha-trang"} or aid in ("etv_015", "fb_002", "etv_073", "etv_002")):
            score += 52
            if market == "VI" and aid in ("etv_015", "fb_002", "etv_002", "etv_073"):
                score += 24
        if is_mocbai and (tags & {"moc-bai", "cambodia-border", "angkor-wat"} or aid in ("etv_094", "loc_018", "etv_068")):
            score += 26
        if is_laos and (tags & {"bo-y", "lao-bao", "laos", "laos-border"} or aid in ("loc_016", "loc_017", "etv_077", "etv_054")):
            score += 26

        # Khớp ngôn ngữ nếu ảnh có sẵn chữ
        if has_text:
            if (market == "RU" and lang == "ru") or (market == "EN" and lang == "en"):
                score += 14
            elif lang != "none" and lang != market.lower():
                score -= 22

        scored.append((score, a))

    scored.sort(key=lambda x: (-x[0], x[1]["id"]))
    return [
        {
            "id": a["id"],
            "title": a["title"],
            "url": a["url"],
            "category": a["category"],
            "source_group": a["source_group"],
            "has_embedded_text": a.get("has_embedded_text", False),
        }
        for _, a in scored[:limit]
    ]


def _fit_cover_square(img, size=1080):
    """Cắt giữa (center-crop) giữ nguyên tỷ lệ rồi phóng/thu sắc nét về vuông 1080x1080."""
    img = img.convert("RGBA")
    w, h = img.size
    if w == 0 or h == 0:
        return _render_studio_banner_background(size)
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    cropped = img.crop((left, top, left + side, top + side))
    return cropped.resize((size, size), Image.Resampling.LANCZOS)


def _render_studio_banner_background(size=1080):
    """Tạo nền 1080x1080 chuẩn thương hiệu EasyTrip (Dark Navy + Cyan/Emerald Glow)."""
    img = Image.new("RGBA", (size, size), (7, 11, 20, 255))
    draw = ImageDraw.Draw(img)
    for y in range(size):
        t = y / float(size)
        r = int(7 + t * 10)
        g = int(14 + t * 22)
        b = int(32 + t * 44)
        draw.line([(0, y), (size, y)], fill=(r, g, b, 255))
    overlay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.ellipse([(-180, -180), (520, 520)], fill=(2, 132, 199, 55))
    od.ellipse([(620, 580), (1240, 1200)], fill=(16, 185, 129, 48))
    od.rounded_rectangle([(44, 44), (size - 44, size - 44)], radius=36, outline=(56, 189, 248, 90), width=3)
    img = Image.alpha_composite(img, overlay)
    return img


def _apply_easytrip_branding(base_img, post, overlay_text=True):
    """
    Ghép Logo chính hãng EasyTrip (`assets/easytrip-logo.png`), badge thị trường,
    tiêu đề ngắn gọn (nếu overlay_text=True) và thanh chân thương hiệu lên ảnh 1080x1080.
    """
    size = 1080
    img = _fit_cover_square(base_img, size)
    mkt_code = str(post.get("market") or "GLOBAL").upper()

    if overlay_text:
        # Phủ lớp tối gradient phía trên (nhẹ) và phía dưới (đậm vừa đủ) để ảnh thật vẫn rực rỡ & chữ sắc nét
        scrim = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        sd = ImageDraw.Draw(scrim)
        for y in range(230):
            alpha = int(155 * (1 - y / 230.0))
            sd.line([(0, y), (size, y)], fill=(7, 11, 20, alpha))
        for y in range(size - 470, size):
            alpha = int(232 * ((y - (size - 470)) / 470.0))
            sd.line([(0, y), (size, y)], fill=(7, 11, 20, alpha))
        img = Image.alpha_composite(img, scrim)

    draw = ImageDraw.Draw(img)

    # 1. Ghép Logo EasyTrip góc trên trái trên nền kính bo tròn
    if LOGO_PATH.exists():
        try:
            logo = Image.open(LOGO_PATH).convert("RGBA")
            logo.thumbnail((124, 124), Image.Resampling.LANCZOS)
            pill_w = logo.width + 26
            pill_h = logo.height + 20
            pill = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            pd = ImageDraw.Draw(pill)
            pd.rounded_rectangle(
                [(52, 52), (52 + pill_w, 52 + pill_h)],
                radius=24,
                fill=(10, 18, 34, 210),
                outline=(72, 216, 216, 180),
                width=3,
            )
            img = Image.alpha_composite(img, pill)
            img.paste(logo, (65, 62), logo)
            draw = ImageDraw.Draw(img)
        except Exception:
            pass

    if not overlay_text:
        # Chế độ chỉ ghép Logo + thanh watermark nhỏ góc dưới phải (dùng cho ảnh poster/infographic đã có chữ sẵn)
        f_wm = _load_font(22, bold=True)
        wm_box = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        wd = ImageDraw.Draw(wm_box)
        wd.rounded_rectangle([(620, 996), (1036, 1044)], radius=14, fill=(10, 18, 34, 210), outline=(72, 216, 216, 160), width=2)
        img = Image.alpha_composite(img, wm_box)
        draw = ImageDraw.Draw(img)
        draw.text((642, 1007), "easytripvisa.com · +84 85 320 1277", font=f_wm, fill=(72, 216, 216, 255))
        return img.convert("RGB")

    # 2. Badge Thị trường + Tên công ty góc trên phải
    f_badge = _load_font(25, bold=True)
    badge_txt = f"EASY TRIP & VISA · {mkt_code}"
    bx1, by1, bx2, by2 = 636, 68, 1028, 130
    draw.rounded_rectangle([(bx1, by1), (bx2, by2)], radius=31, fill=(0, 72, 168, 232), outline=(72, 216, 216, 190), width=2)
    draw.text((bx1 + 26, by1 + 15), badge_txt, font=f_badge, fill=(255, 255, 255, 255))

    # 3. Tiêu đề & phụ đề phía dưới (canh neo từ thanh chân lên để không bao giờ đè footer)
    headline = (post.get("banner_headline") or post.get("title") or "EASY TRIP & VISA").strip()
    sub = (post.get("banner_sub") or "Official Visa Run & Urgent E-Visa 1h-4h").strip()
    f_h1 = _load_font(46, bold=True, market=mkt_code)
    f_sub = _load_font(27, bold=False, market=mkt_code)
    f_foot = _load_font(23, bold=True)

    h1_lines = []
    for line in headline.splitlines()[:3]:
        h1_lines.extend(textwrap.wrap(line, width=28)[:2])
    h1_lines = h1_lines[:3]
    sub_lines = textwrap.wrap(sub, width=50)[:2]

    block_h = len(h1_lines) * 58 + (12 if sub_lines else 0) + len(sub_lines) * 36
    y_cursor = max(560, 932 - block_h)

    for wrapped in h1_lines:
        draw.text((66, y_cursor + 3), wrapped, font=f_h1, fill=(0, 0, 0, 220))
        draw.text((64, y_cursor), wrapped, font=f_h1, fill=(255, 255, 255, 255))
        y_cursor += 58

    y_cursor += 12
    for wrapped in sub_lines:
        draw.text((66, y_cursor + 2), wrapped, font=f_sub, fill=(0, 0, 0, 200))
        draw.text((64, y_cursor), wrapped, font=f_sub, fill=(72, 216, 216, 255))
        y_cursor += 36

    # 4. Thanh chân thương hiệu cố định
    draw.rounded_rectangle([(56, 954), (1024, 1020)], radius=18, fill=(10, 18, 34, 235), outline=(72, 216, 216, 190), width=2)
    draw.text((86, 973), "easytripvisa.com  |  Hotline/WA: +84 85 320 1277  |  MST: 4202051389", font=f_foot, fill=(72, 216, 216, 255))

    return img.convert("RGB")


def generate_branded_image_for_post(post_id, custom_prompt=None, base_asset_id=None, overlay_text=None, use_ai_bg=False):
    studio = _load_studio()
    target = None
    for p in studio.get("posts", []):
        if p.get("id") == post_id:
            target = p
            break
    if not target:
        raise ValueError("Không tìm thấy bài viết trong Studio.")

    prompt_to_use = (custom_prompt or target.get("image_prompt") or "").strip()
    if custom_prompt is not None:
        target["image_prompt"] = prompt_to_use

    recs = recommend_brand_assets_for_post(target, limit=6)
    target["recommended_assets"] = recs

    # Xác định nền ảnh: ưu tiên ảnh được chọn từ kho EasyTrip DB -> AI Gemini (nếu bật) -> Top 1 đề xuất từ kho EasyTrip DB -> Pillow fallback
    base_img = None
    eng_name = ""
    chosen_id = (base_asset_id or "").strip() or None

    if chosen_id:
        asset_path = MARKETING_DB_DIR / f"{chosen_id}.jpg"
        if asset_path.exists():
            base_img = Image.open(asset_path).convert("RGBA")
            eng_name = f"easytrip_db:{chosen_id}"
            target["selected_asset_id"] = chosen_id

    if base_img is None and use_ai_bg:
        ai_pair = _try_gemini_image_generation(prompt_to_use)
        if ai_pair:
            base_img, eng_name = ai_pair
            target["selected_asset_id"] = ""

    if base_img is None and recs:
        used_ids = {
            p.get("selected_asset_id")
            for p in studio.get("posts", [])
            if p.get("id") != post_id and p.get("selected_asset_id")
        }
        pick = next((r for r in recs if r["id"] not in used_ids), recs[0])
        auto_id = pick["id"]
        asset_path = MARKETING_DB_DIR / f"{auto_id}.jpg"
        if asset_path.exists():
            base_img = Image.open(asset_path).convert("RGBA")
            eng_name = f"easytrip_db:{auto_id}"
            target["selected_asset_id"] = auto_id

    if base_img is None:
        base_img, eng_name = _render_studio_banner_background(1080), "pillow_branded_studio"
        target["selected_asset_id"] = ""

    # Nếu chưa truyền overlay_text, tự động tắt phủ chữ nếu ảnh được chọn đã có chữ thiết kế sẵn (infographic/poster)
    if overlay_text is None:
        all_assets = {a["id"]: a for a in load_brand_assets()}
        cur_asset = all_assets.get(target.get("selected_asset_id") or "")
        do_overlay = not bool(cur_asset and cur_asset.get("has_embedded_text"))
    else:
        do_overlay = bool(overlay_text)

    target["overlay_text"] = do_overlay
    final_img = _apply_easytrip_branding(base_img, target, overlay_text=do_overlay)
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", post_id)[:48]
    fname = f"mkt_{safe_id}_{int(datetime.datetime.now().timestamp())}.png"
    out_path = UPLOAD_DIR / fname
    final_img.save(out_path, format="PNG", optimize=True)

    target["image_url"] = f"/uploads/{fname}"
    target["image_engine"] = eng_name
    target["updated_at"] = _now_str()
    _save_studio(studio)
    return target


def generate_studio_campaign(use_ai=True, auto_images=True):
    """Sinh trọn bộ phân tích thiếu sót đa kênh + 4 bài viết + ảnh có logo EasyTrip."""
    report = mkt.get_latest_marketing_report(auto_generate=True)
    res = _generate_posts_with_gemini(report) if use_ai else None
    if not res:
        res = _build_default_gaps_and_posts(report)

    studio = {
        "generated_at": _now_str(),
        "engine": res.get("engine", "studio_templates"),
        "gaps": res.get("gaps", []),
        "posts": res.get("posts", []),
    }
    _save_studio(studio)

    if auto_images:
        for p in studio["posts"]:
            try:
                generate_branded_image_for_post(p["id"])
            except Exception as e:
                print(f"⚠️ Lỗi tạo ảnh cho {p['id']}: {e}")
        studio = _load_studio()
    return studio


def get_studio_data(auto_init=True):
    studio = _load_studio()
    if studio.get("posts"):
        changed = False
        for p in studio["posts"]:
            if not p.get("recommended_assets"):
                p["recommended_assets"] = recommend_brand_assets_for_post(p, limit=6)
                changed = True
            img_url = str(p.get("image_url") or "")
            fname = pathlib.Path(img_url).name if img_url else ""
            # Tự động tái tạo ảnh nếu file bị mất (ví dụ sau khi Render restart) hoặc còn dùng nền đen cũ
            if (not fname) or (not (UPLOAD_DIR / fname).exists()) or p.get("image_engine") == "pillow_branded_studio":
                try:
                    _save_studio(studio)
                    generate_branded_image_for_post(p["id"], base_asset_id=p.get("selected_asset_id"))
                    studio = _load_studio()
                    changed = False
                except Exception as e:
                    print(f"⚠️ Tự phục hồi ảnh cho {p.get('id')} lỗi: {e}")
        if changed:
            _save_studio(studio)
        return studio
    if auto_init:
        return generate_studio_campaign(use_ai=True, auto_images=True)
    return studio


def update_studio_post(post_id, title=None, body=None, image_prompt=None, status=None):
    studio = _load_studio()
    for p in studio.get("posts", []):
        if p.get("id") == post_id:
            if title is not None:
                p["title"] = str(title).strip()
            if body is not None:
                p["body"] = str(body).strip()
            if image_prompt is not None:
                p["image_prompt"] = str(image_prompt).strip()
            if status is not None and str(status).upper() in ("DRAFT", "APPROVED", "PUBLISHED"):
                p["status"] = str(status).upper()
            p["updated_at"] = _now_str()
            _save_studio(studio)
            return p
    raise ValueError("Không tìm thấy bài viết cần cập nhật.")


# ==============================================================================
# 3. BIÊN TẬP LẠI ẢNH ĐỐI THỦ THEO PHONG CÁCH EASY TRIP & VISA (COMPETITOR REMIX)
# ==============================================================================

def get_competitor_visuals(limit=20):
    """Lấy danh sách các hình ảnh đối thủ mới nhất từ Radar thị trường (Telegram công khai & Web đối thủ)."""
    report = mkt.get_latest_marketing_report(auto_generate=False) or {}
    posts = report.get("market_posts") or []
    visuals = [p for p in posts if p.get("image_url") and str(p.get("image_url")).startswith("http")]
    if not visuals:
        # Quét nhanh trực tiếp các kênh công khai trong watchlist nếu snapshot cũ chưa có trường image_url
        wl = mkt.get_watchlist()
        fresh = []
        for ch in wl.get("telegram_public_channels", []):
            fresh.extend(mkt._fetch_public_telegram_channel(ch, max_items=8))
        for site in wl.get("competitor_websites", []):
            fresh.extend(mkt._fetch_competitor_website(site, max_items=4))
        visuals = [p for p in fresh if p.get("image_url") and str(p.get("image_url")).startswith("http")]
    # Khử trùng lặp theo image_url
    seen = set()
    out = []
    for v in visuals:
        u = v["image_url"]
        if u in seen:
            continue
        seen.add(u)
        out.append({
            "source": v.get("source", "Đối thủ"),
            "channel_type": v.get("channel_type", ""),
            "market": v.get("market", "RU"),
            "title": v.get("title", ""),
            "snippet": v.get("snippet", ""),
            "image_url": u,
            "post_url": v.get("url", ""),
            "published_at": v.get("published_at", ""),
        })
        if len(out) >= limit:
            break
    return out


def _analyze_competitor_visual_with_gemini(img_bytes, post, comp_source="", comp_caption=""):
    """Dùng Gemini Vision phân tích bố cục/điểm hút mắt của ảnh đối thủ và viết prompt vẽ lại theo phong cách EasyTrip."""
    api_key = os.environ.get("GEMINI_API_KEY", qa.GEMINI_API_KEY).strip()
    if not api_key:
        return None
    b64_img = base64.b64encode(img_bytes).decode("ascii")
    mkt_code = str(post.get("market") or "RU").upper()
    headline = str(post.get("banner_headline") or post.get("title") or "").strip()
    prompt = (
        "Bạn là Creative Director của Easy Trip & Visa (Nha Trang, Việt Nam). "
        "Hãy phân tích hình ảnh marketing của đối thủ dưới đây và thiết kế lại 100% mới theo phong cách thương hiệu Easy Trip & Visa "
        "(tông màu chủ đạo Tropical Cyan #48D8D8, Royal Ocean Blue #0048A8, Golden Sunset #F59E0B, phong cách du lịch biển/xe giường nằm cao cấp/sân bay VIP, "
        "TUYỆT ĐỐI KHÔNG giữ lại logo, số điện thoại hay chữ của đối thủ).\n"
        f"Nguồn đối thủ: {comp_source or 'Competitor'} | Ngữ cảnh: {comp_caption[:160]}\n"
        f"Bài đăng mục tiêu của EasyTrip ({mkt_code}): {headline}\n"
        "Trả về DUY NHẤT 1 JSON hợp lệ (không markdown):\n"
        '{"remix_note": "1 câu tiếng Việt giải thích điểm hút mắt của ảnh đối thủ & cách đã biên tập lại theo chất EasyTrip", '
        '"easytrip_image_prompt": "detailed English image generation prompt (1:1 square, no text, leave clean space top-left for logo and bottom for headline) recreating the winning visual concept in Easy Trip & Visa style"}'
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
    payload = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": "image/jpeg", "data": b64_img}},
            ]
        }],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            res = json.loads(resp.read().decode("utf-8"))
        txt = res["candidates"][0]["content"]["parts"][0]["text"].strip()
        txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt, flags=re.DOTALL)
        parsed = json.loads(txt)
        if isinstance(parsed, dict) and parsed.get("easytrip_image_prompt"):
            return parsed
    except Exception as e:
        print(f"⚠️ Gemini Vision competitor remix fallback: {e}")
    return None


def _style_edit_competitor_to_easytrip(comp_img):
    """
    Biên tập trực tiếp ảnh đối thủ sang ngôn ngữ hình ảnh Easy Trip & Visa:
    1. Cắt gọt 9% viền ngoài (loại bỏ logo góc / khung chữ của đối thủ) + center-crop 1080x1080.
    2. Chỉnh màu (Color Grading) theo bộ màu EasyTrip: tăng độ trong trẻo, phủ lớp ánh sáng Tropical Cyan / Deep Ocean Blue.
    3. Phủ dải header navy đặc phía trên cùng để che sạch khu vực logo/tên thương hiệu cũ nếu còn sót.
    """
    im = comp_img.convert("RGB")
    w, h = im.size
    # Cắt gọt 9% viền ngoài để loại bỏ watermark góc của đối thủ
    mx, my = int(w * 0.09), int(h * 0.09)
    if w - 2 * mx >= 200 and h - 2 * my >= 200:
        im = im.crop((mx, my, w - mx, h - my))
    im = _fit_cover_square(im, 1080).convert("RGB")

    # Tăng độ sắc nét & tương phản chuẩn ảnh quảng cáo EasyTrip
    im = ImageEnhance.Contrast(im).enhance(1.12)
    im = ImageEnhance.Color(im).enhance(1.10)
    im = ImageEnhance.Sharpness(im).enhance(1.15)

    # Phủ tông màu nhận diện Tropical Cyan + Ocean Blue nhẹ (14%) để đồng nhất feed EasyTrip
    tint = Image.new("RGBA", (1080, 1080), (0, 96, 168, 34))
    out = Image.alpha_composite(im.convert("RGBA"), tint)

    # Thanh khung viền thương hiệu EasyTrip trên/dưới
    frame = Image.new("RGBA", (1080, 1080), (0, 0, 0, 0))
    fd = ImageDraw.Draw(frame)
    # Phủ mờ đậm vùng trên (0..185px) để che sạch header cũ & tôn Logo EasyTrip
    for y in range(210):
        a = int(215 * (1 - y / 210.0))
        fd.line([(0, y), (1080, y)], fill=(7, 15, 32, a))
    # Đường line nhấn Tropical Cyan thanh lịch quanh khung ảnh
    fd.rounded_rectangle([(20, 20), (1060, 1060)], radius=28, outline=(72, 216, 216, 150), width=4)
    out = Image.alpha_composite(out, frame)
    return out


def remix_competitor_image_for_post(
    post_id,
    competitor_image_url=None,
    image_data_url=None,
    competitor_source="",
    competitor_caption="",
    remix_mode="auto",
):
    """
    Lấy ảnh đối thủ (từ URL Radar hoặc ảnh Quản lý tải lên/dán vào), phân tích & biên tập lại
    theo phong cách thương hiệu Easy Trip & Visa (ưu tiên AI vẽ lại mới, fallback biên tập màu + khung brand).
    """
    studio = _load_studio()
    target = None
    for p in studio.get("posts", []):
        if p.get("id") == post_id:
            target = p
            break
    if not target:
        raise ValueError("Không tìm thấy bài viết trong Studio.")

    img_bytes = None
    if image_data_url:
        raw_b64 = str(image_data_url)
        if "," in raw_b64:
            raw_b64 = raw_b64.split(",", 1)[1]
        img_bytes = base64.b64decode(raw_b64)
    elif competitor_image_url:
        req = urllib.request.Request(
            str(competitor_image_url).strip(),
            headers={"User-Agent": "Mozilla/5.0 EasyTrip-VisualRemix/1.0"},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            img_bytes = resp.read()
    else:
        raise ValueError("Vui lòng chọn 1 ảnh đối thủ hoặc tải ảnh đối thủ lên.")

    comp_img = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    # Chuẩn hóa sang JPEG nhỏ để gửi Gemini Vision nhanh
    buf = io.BytesIO()
    comp_preview = comp_img.copy()
    comp_preview.thumbnail((800, 800), Image.Resampling.LANCZOS)
    comp_preview.save(buf, format="JPEG", quality=82)
    vision_bytes = buf.getvalue()

    remix_note = f"Đã biên tập lại bố cục từ ảnh đối thủ ({competitor_source or 'tải lên'}) sang tông màu Cyan/Ocean Blue, cắt bỏ viền cũ và đóng dấu Logo + ưu đãi Easy Trip & Visa."
    vision_res = _analyze_competitor_visual_with_gemini(vision_bytes, target, competitor_source, competitor_caption)
    if vision_res:
        if vision_res.get("remix_note"):
            remix_note = str(vision_res["remix_note"]).strip()
        if vision_res.get("easytrip_image_prompt"):
            target["image_prompt"] = str(vision_res["easytrip_image_prompt"]).strip()

    base_img = None
    eng_name = ""

    # Chế độ auto hoặc ai_recreate: thử AI vẽ lại ảnh mới 100% theo prompt đã học từ đối thủ
    if remix_mode in ("auto", "ai_recreate"):
        ai_pair = _try_gemini_image_generation(target.get("image_prompt") or "")
        if ai_pair:
            base_img, ai_eng = ai_pair
            eng_name = f"competitor_ai_remix:{ai_eng}"

    # Fallback (hoặc chế độ style_edit): biên tập trực tiếp ảnh đối thủ theo bộ màu & khung brand EasyTrip
    if base_img is None:
        base_img = _style_edit_competitor_to_easytrip(comp_img)
        eng_name = f"competitor_style_remix:{competitor_source or 'upload'}"

    final_img = _apply_easytrip_branding(base_img, target, overlay_text=True)
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", post_id)[:48]
    fname = f"mkt_remix_{safe_id}_{int(datetime.datetime.now().timestamp())}.png"
    out_path = UPLOAD_DIR / fname
    final_img.save(out_path, format="PNG", optimize=True)

    target["image_url"] = f"/uploads/{fname}"
    target["image_engine"] = eng_name
    target["remix_note"] = remix_note
    target["overlay_text"] = True
    target["selected_asset_id"] = ""
    target["updated_at"] = _now_str()
    _save_studio(studio)
    return target
