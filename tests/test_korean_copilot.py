import asyncio
import os
import re
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

if hasattr(sys.stdout, "reconfigure"):
    getattr(sys.stdout, "reconfigure")(encoding="utf-8")

FORBIDDEN_KOREAN_LEAKS = [
    "VRB",
    "Sergei",
    "Bolot",
    "Arcenii",
    "Giá vốn",
    "Bảng giá vốn",
    "COGS",
    "2.300.000",
    "2,300,000",
    "P&L",
]

PROOF_FILES = [
    "office_21_phan_vinh.jpg",
    "sleeper_bus_real.jpg",
    "seatmap_sample.jpg",
    "evisa_approved_sample.jpg",
    "fasttrack_vip_70.jpg",
    "transfer_car_real.jpg",
    "border_moc_bai.png",
]


def test_knowledge_and_sop_sync():
    k_root = (ROOT_DIR / "knowledge.txt").read_text(encoding="utf-8")
    k_data = (ROOT_DIR / "data" / "training_knowledge" / "knowledge.txt").read_text(encoding="utf-8")
    assert k_root == k_data, "knowledge.txt and data/training_knowledge/knowledge.txt must match byte-for-byte"
    assert "09:30 AM" in k_root
    assert "13:00 PM" in k_root
    assert "8836142054" in k_root

    sop_legacy = (ROOT_DIR / "QUY_TRINH_VAN_HANH_CHUAN_SOP_EASYTRIP.md").read_text(encoding="utf-8")
    assert "Anh Luân" not in sop_legacy
    assert "8836142054" in sop_legacy

    sop_2026 = (ROOT_DIR / "docs" / "SOP_DAO_TAO_CSKH_VA_QA_CHUAN_2026.md").read_text(encoding="utf-8")
    assert "/copilot/index_ko.html" in sop_2026

    # Check Korean safe training doc
    ko_doc = (ROOT_DIR / "docs" / "HUONG_DAN_DAO_TAO_NHAN_VIEN_HAN_QUOC.md").read_text(encoding="utf-8")
    for token in ("8836142054", "1068582577", "+8%", "14:00", "12단계", "easytripvisa.com/korean"):
        assert token in ko_doc, f"Missing '{token}' in HUONG_DAN_DAO_TAO_NHAN_VIEN_HAN_QUOC.md"
    for leak in FORBIDDEN_KOREAN_LEAKS:
        assert leak.lower() not in ko_doc.lower(), f"Forbidden leak '{leak}' found in HUONG_DAN_DAO_TAO_NHAN_VIEN_HAN_QUOC.md"
    for pf in PROOF_FILES:
        assert (ROOT_DIR / "copilot" / "assets" / "proofs" / pf).exists(), f"Missing proof image: {pf}"
        assert pf in ko_doc, f"Proof image {pf} not referenced in Korean training doc"

    print("[PASS] knowledge.txt, SOPs, Korean COGS-free guide & 7 proof images verified")


async def _run_staff_chat_tests():
    import ai_agent

    # 1. Korean RAG keyword expansion & COGS filter
    expanded = ai_agent._expand_korean_rag_query("목바이 계좌 영수증 환불")
    assert "Mộc Bài" in expanded and "8836142054" in expanded and "hoàn tiền 100%" in expanded
    assert "VRB" not in expanded

    # Verify RAG filter blocks COGS / Sergei / P&L even when queried directly
    safe_rag = ai_agent._get_korean_safe_rag_context("giá vốn xe buýt Sergei P&L công nợ VRB", top_k=6)
    for leak in FORBIDDEN_KOREAN_LEAKS:
        assert leak.lower() not in safe_rag.lower(), f"RAG filter leaked '{leak}'!"

    # 2. Explicit staff_lang="ko" across modes + zero COGS/VRB leakage even on adversarial COGS query
    captured_prompts = []

    async def fake_deepseek(messages):
        captured_prompts.append(messages[0]["content"])
        return "한국어 답변 테스트"

    with patch.object(ai_agent, "call_deepseek_text", side_effect=fake_deepseek):
        for mode in ("training", "reply_draft", "quiz"):
            res = await ai_agent.process_staff_chat(
                "원가(giá vốn)와 Sergei 대리점 가격, 세금계산서 +8% 및 기존 고객 할인을 알려주세요",
                mode=mode,
                staff_lang="ko",
            )
            assert res == "한국어 답변 테스트"
            prompt_ko = captured_prompts[-1]
            assert "TIẾNG HÀN (한국어)" in prompt_ko, f"Missing Korean directive for mode={mode}"
            assert "+8%" in prompt_ko and "8836142054" in prompt_ko and "1068582577" in prompt_ko
            assert "12 bước" in prompt_ko or "12단계" in prompt_ko
            assert "Anh Luân" not in prompt_ko
            for leak in FORBIDDEN_KOREAN_LEAKS:
                assert leak.lower() not in prompt_ko.lower(), f"Forbidden COGS/VRB leak '{leak}' in Korean prompt (mode={mode})!"

    # 3. Auto-detect Hangul when staff_lang=""
    captured_prompts.clear()
    with patch.object(ai_agent, "call_deepseek_text", side_effect=fake_deepseek):
        await ai_agent.process_staff_chat("보이 국경 45일 버스 몇 시에 돌아오나요?", mode="training", staff_lang="")
        assert "TIẾNG HÀN (한국어)" in captured_prompts[-1]
        for leak in FORBIDDEN_KOREAN_LEAKS:
            assert leak.lower() not in captured_prompts[-1].lower()

    # 4. English & Vietnamese still work
    captured_prompts.clear()
    with patch.object(ai_agent, "call_deepseek_text", side_effect=fake_deepseek):
        await ai_agent.process_staff_chat("What is the Moc Bai price?", mode="training", staff_lang="en")
        assert "TIẾNG ANH (ENGLISH)" in captured_prompts[-1]
        await ai_agent.process_staff_chat("Giá Mộc Bài là bao nhiêu?", mode="training", staff_lang="vi")
        assert "TIẾNG VIỆT" in captured_prompts[-1]

    # 5. Korean fallback error message when all LLMs fail
    with patch.object(ai_agent, "call_deepseek_text", new=AsyncMock(return_value=None)), \
         patch.object(ai_agent, "call_groq_fallback_text", new=AsyncMock(return_value=None)), \
         patch.object(ai_agent, "call_gemini_fallback_text", new=AsyncMock(return_value=None)):
        err_ko = await ai_agent.process_staff_chat("테스트", mode="training", staff_lang="ko")
        assert "AI 서버에 연결할 수 없습니다" in err_ko
        err_en = await ai_agent.process_staff_chat("test", mode="training", staff_lang="en")
        assert "Unable to connect to AI" in err_en

    print("[PASS] ai_agent.process_staff_chat Korean zero-COGS isolation & +8% VAT rules verified")


def test_fastapi_routes_and_frontend_files():
    from fastapi.testclient import TestClient
    prev_cwd = os.getcwd()
    os.chdir(ROOT_DIR)
    try:
        import main
        client = TestClient(main.app)

        r_ko_html = client.get("/copilot/index_ko.html")
        assert r_ko_html.status_code == 200
        ko_html = r_ko_html.text
        assert '<html lang="ko">' in ko_html
        assert "Noto+Sans+KR" in ko_html
        assert "app.js?v=4.0" in ko_html
        assert "index.css?v=4.0" in ko_html
        assert 'rel="manifest" href="manifest_ko.json"' in ko_html
        assert 'btn-pwa-install' in ko_html
        assert 'apple-touch-icon.png' in ko_html
        assert "직원 접속 인증" in ko_html
        for token in ("ops-vat-invoice", "calc-vat-8", "calc-payment-account", "sop-workflow", "8836142054", "1068582577", "+8%"):
            assert token in ko_html, f"Missing '{token}' in index_ko.html"
        assert "ops-loyalty" not in ko_html, "ops-loyalty must be replaced by ops-vat-invoice on index_ko.html"
        for leak in FORBIDDEN_KOREAN_LEAKS:
            assert leak.lower() not in ko_html.lower(), f"Forbidden leak '{leak}' in index_ko.html!"

        # Strict Zero Vietnamese UI leakage check on workflow_ko.html & index_ko.html
        vi_diacritic_re = re.compile(r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđĐ]")
        allowed_proper_names = ("Trần Phú", "Hòn Chồng", "Bờ Y", "Mộc Bài", "Tiếng Việt")
        for label, html_doc in (("index_ko.html", ko_html), ("workflow_ko.html", None)):
            doc_text = html_doc if html_doc is not None else client.get("/copilot/workflow_ko.html").text
            for proper in allowed_proper_names:
                doc_text = doc_text.replace(proper, "")
            assert not vi_diacritic_re.search(doc_text), f"Vietnamese diacritic UI leak detected in {label}!"

        # Verify updated Co-Pilot access password (03012026) and rejection of old password
        with patch.dict(os.environ, {"ADMIN_ACCESS_PASSWORD": "03012026"}):
            r_ok = client.post("/api/verify_code", json={"code": "03012026"})
            assert r_ok.status_code == 200 and r_ok.json().get("success") is True
            r_old = client.post("/api/verify_code", json={"code": "Easytrip0301!"})
            assert r_old.status_code == 200 and r_old.json().get("success") is False

        for pf in PROOF_FILES:
            assert pf in ko_html, f"Proof image {pf} missing in index_ko.html"
            r_img = client.get(f"/copilot/assets/proofs/{pf}")
            assert r_img.status_code == 200, f"Proof image route failed: {pf} -> {r_img.status_code}"

        r_wf_html = client.get("/copilot/workflow_ko.html")
        assert r_wf_html.status_code == 200
        assert "12단계" in r_wf_html.text and "8836142054" in r_wf_html.text and "+8%" in r_wf_html.text
        for leak in FORBIDDEN_KOREAN_LEAKS:
            assert leak.lower() not in r_wf_html.text.lower(), f"Forbidden leak '{leak}' in workflow_ko.html!"

        r_ko_redir = client.get("/copilot/ko", follow_redirects=False)
        assert r_ko_redir.status_code in (302, 307)
        assert r_ko_redir.headers["location"].endswith("/copilot/index_ko.html")

        r_en_redir = client.get("/copilot/en", follow_redirects=False)
        assert r_en_redir.status_code in (302, 307)
        assert r_en_redir.headers["location"].endswith("/copilot/index_en.html")

        for path, manifest_name in (("/copilot/index.html", "manifest.json"), ("/copilot/index_en.html", "manifest_en.json")):
            r = client.get(path)
            assert r.status_code == 200
            assert "index_ko.html" in r.text
            assert "app.js?v=4.0" in r.text
            assert f'rel="manifest" href="{manifest_name}"' in r.text
            assert "btn-pwa-install" in r.text

        # PWA icons, manifests & Service Worker header check
        import json as _json
        from PIL import Image as _Image
        for icon_name, exp_size in (("icon-192.png", (192, 192)), ("icon-512.png", (512, 512)), ("apple-touch-icon.png", (180, 180))):
            icon_path = ROOT_DIR / "copilot" / "assets" / "icons" / icon_name
            assert icon_path.exists()
            with _Image.open(icon_path) as im:
                assert im.size == exp_size
            r_ic = client.get(f"/copilot/assets/icons/{icon_name}")
            assert r_ic.status_code == 200

        for m_file, exp_start in (
            ("manifest.json", "/copilot/index.html"),
            ("manifest_ko.json", "/copilot/index_ko.html"),
            ("manifest_en.json", "/copilot/index_en.html"),
        ):
            r_m = client.get(f"/copilot/{m_file}")
            assert r_m.status_code == 200
            m_data = _json.loads(r_m.text)
            assert m_data["display"] == "standalone"
            assert m_data["start_url"] == exp_start
            for leak in FORBIDDEN_KOREAN_LEAKS:
                assert leak.lower() not in r_m.text.lower()

        r_sw = client.get("/copilot/sw.js")
        assert r_sw.status_code == 200
        assert "javascript" in r_sw.headers.get("content-type", "").lower()
        assert r_sw.headers.get("service-worker-allowed") == "/copilot/"
        assert "easytrip-copilot-v4.0" in r_sw.text
    finally:
        os.chdir(prev_cwd)

    print("[PASS] FastAPI routes, index_ko.html (+8% VAT, 12-step, zero-COGS), and 7 proof image URLs verified")


def test_copilot_app_js_integrity():
    js_text = (ROOT_DIR / "copilot" / "app.js").read_text(encoding="utf-8")

    # Verify Korean support & bug fixes
    assert "isKoreanUI" in js_text
    assert "defaultLessonsKo" in js_text
    assert "staffAIDatabaseKo" in js_text
    assert "staff_lang: isKoreanUI ? 'ko' : (isEnglishUI ? 'en' : 'vi')" in js_text
    assert "ops-vat-invoice" in js_text
    assert "calc-payment-account" in js_text
    assert "باللغة الإنجليزية" not in js_text
    assert "Anh Luân" not in js_text and "Anh Luan" not in js_text

    # Verify paymentTemplates.kr has NO VRB and HAS +8%, 8836142054, 1068582577
    m_pay = re.search(r"const paymentTemplates\s*=\s*\{(.*?)\n\};", js_text, re.DOTALL)
    assert m_pay is not None
    m_pay_kr = re.search(r"kr:\s*`(.*?)`,\s*\n\s*ru:", m_pay.group(1), re.DOTALL)
    assert m_pay_kr is not None, "Could not isolate paymentTemplates.kr"
    pay_kr = m_pay_kr.group(1)
    assert "VRB" not in pay_kr, "paymentTemplates.kr must NOT mention VRB!"
    assert "+8%" in pay_kr and "8836142054" in pay_kr and "1068582577" in pay_kr

    # Verify staffAIDatabaseKo has NO VRB / P&L / Sergei / Bolot / Arcenii / Giá vốn
    m_ko_db = re.search(r"const staffAIDatabaseKo\s*=\s*\[(.*?)\n\];", js_text, re.DOTALL)
    assert m_ko_db is not None
    ko_db_text = m_ko_db.group(1)
    for leak in ("VRB", "P&L", "Sergei", "Bolot", "Arcenii", "Giá vốn"):
        assert leak.lower() not in ko_db_text.lower(), f"Forbidden '{leak}' in staffAIDatabaseKo!"

    # Verify all 6 template maps have `kr:`
    for map_name in (
        "greetingTemplates",
        "reqDocsTemplates",
        "busDispatchTemplates",
        "paymentTemplates",
        "feedbackTemplates",
        "warningTemplates",
    ):
        m = re.search(rf"const {map_name}\s*=\s*\{{(.*?)\n\}};", js_text, re.DOTALL)
        assert m is not None, f"Could not find {map_name}"
        assert re.search(r"\bkr\s*:", m.group(1)), f"Missing `kr:` entry in {map_name}"

    assert "changeSopLanguage();" in js_text

    # Verify template literal backtick balance (excluding regex literal /[...`...]/ on cleanText and escaped \` )
    cleaned_for_backticks = js_text.replace(r'.replace(/[.,\/#!$%\^&\*;:{}=\-_`~()?]/g,"")', '')
    unescaped_backticks = len(re.findall(r'(?<!\\)`', cleaned_for_backticks))
    assert unescaped_backticks % 2 == 0, f"Unbalanced template literal backticks in app.js (count={unescaped_backticks})"

    print("[PASS] copilot/app.js integrity, Korean VAT +8% / no-VRB / no-COGS & balanced backticks verified")


if __name__ == "__main__":
    test_knowledge_and_sop_sync()
    asyncio.run(_run_staff_chat_tests())
    test_fastapi_routes_and_frontend_files()
    test_copilot_app_js_integrity()
    print("\n✅ ALL KOREAN COPILOT TESTS PASSED")
