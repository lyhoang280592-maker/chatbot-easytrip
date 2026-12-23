// ===================================================================
// EASY TRIP & VISA - CO-PILOT CHAT ENGINE & DYNAMIC LEARNING
// ===================================================================

const isArabicUI = window.location.pathname.includes('index_ar.html') || window.location.pathname.includes('arabic.html');
const isFrenchUI = window.location.pathname.includes('index_fr.html') || window.location.pathname.includes('french.html');
const isKoreanUI = window.location.pathname.includes('index_ko.html') || window.location.pathname.includes('korean.html');
const isEnglishUI = window.location.pathname.includes('index_en.html') || window.location.pathname.includes('english.html') || window.location.pathname.includes('index_my.html');

function uiText(vi, en, ko) {
    if (isKoreanUI) return ko;
    if (isEnglishUI) return en;
    return vi;
}

// Các phần tử giao diện
const customerChatHistory = document.getElementById('customer-chat-history');
const customerInput = document.getElementById('customer-input');
const customerSendBtn = document.getElementById('customer-send-btn');
const queryChips = document.querySelectorAll('.query-chip');

const agentChatHistory = document.getElementById('agent-chat-history');
const agentMonitorArea = document.getElementById('agent-monitor-area');
const copilotConfidenceBadge = document.getElementById('copilot-confidence-badge');
const customerQuestionText = document.getElementById('customer-question-text');
const draftTextarea = document.getElementById('draft-textarea');

const btnApprove = document.getElementById('btn-approve');
const btnEditSend = document.getElementById('btn-edit-send');
const btnTakeover = document.getElementById('btn-takeover');

const statApproved = document.getElementById('stat-approved');
const statLearned = document.getElementById('stat-learned');
const statConfidence = document.getElementById('stat-confidence');

const brainLessonsList = document.getElementById('brain-lessons-list');
const btnClearBrain = document.getElementById('btn-clear-brain');

// Trạng thái ứng dụng
let approvedCount = 0;
let confidenceSum = 0;
let queryCount = 0;
let lastCustomerMessage = '';

// Tri thức gốc của Easy Trip & Visa (Dựa trên knowledge.txt)
const defaultLessons = [
    {
        id: 'def-1',
        keywords: ['nga', 'hàn', 'lao', 'lào', 'visarun', 'russia', 'korea'],
        promptText: "Tôi là người Nga/Hàn, muốn đi visarun Lào từ Nha Trang",
        response: "🚌 Chào bạn! Với quốc tịch Nga/Hàn Quốc/ASEAN, bạn sẽ đi tuyến **Nha Trang <=> LÀO (Cửa khẩu Bờ Y)** vì được **MIỄN VISA LÀO** giúp tiết kiệm chi phí! \n\n* **Gói xe Trọn gói 45 ngày:** 1.400.000đ (Khách cũ: 1.300.000đ). Xe chạy hàng ngày lúc 21:00.\n* **Gói E-visa 90 ngày (Nga):** Khách mới 3.400.000đ (Single) / 4.400.000đ (Multi) | Khách cũ 3.000.000đ (Single) / 4.000.000đ (Multi). Xe chạy thứ 3, 5, CN lúc 21:30.\n👉 Đón khách tại River Station hoặc Oceanus Nha Trang. Bạn muốn đi vào ngày nào?"
    },
    {
        id: 'def-2',
        keywords: ['campuchia', 'mộc bài', 'cambodia', 'quốc tịch khác', 'mỹ', 'anh'],
        promptText: "Giá đi visarun Campuchia (Mộc Bài) thế nào?",
        response: "🇰🇭 Chào bạn! Tuyến **Nha Trang <=> CAMPUCHIA (Cửa khẩu Mộc Bài)** khởi hành lúc **21:30 tối Thứ 3, Thứ 5, Chủ Nhật** hàng tuần:\n\n* **Gói xe 45 ngày (miễn thị thực):** 1.400.000đ.\n* **Quốc tế / Hàn Quốc (`/english`, `/korean`):** 4.000.000đ (Bus + E-visa 90D, +1.000.000đ Visa Cam) | 5.000.000đ (Single + Visa Cam) | 6.000.000đ (Multi + Visa Cam).\n* **Nga & CIS (`/russian`):** 3.400.000đ (Single 90D) | 4.400.000đ (Single + Cam) | 5.400.000đ (Multi + Cam).\n* **Ả Rập (`/arabic`):** 5.500.000đ / 6.500.000đ / 7.500.000đ.\n👉 Bạn vui lòng gửi mình quốc tịch và hình ảnh passport/visa hiện tại để kiểm tra lịch xe phù hợp nhất nhé!"
    },
    {
        id: 'def-3',
        keywords: ['e-visa', '3-5 ngày', 'giá e-visa', 'chi phí', 'làm visa'],
        promptText: "Giá làm E-visa Việt Nam chuẩn 3-5 ngày là bao nhiêu?",
        response: "💳 Dạ, chi phí làm **E-visa Việt Nam tiêu chuẩn (3-5 ngày làm việc, Single Entry)** theo từng thị trường Website là:\n* **Quốc tế / Hàn Quốc (`/english`, `/korean`):** **1.810.000đ**\n* **Nga & CIS (`/russian`):** **1.610.000đ**\n* **Ả Rập (`/arabic`):** **3.310.000đ**\n🔥 Nếu là **Khách Hàng Cũ (Loyalty)** giá ưu đãi còn **1.110.000đ** (Multiple Entry +1.000.000đ). Bạn có cần làm gấp hơn (1h / 2h / 4h / 1-2 ngày) không?"
    },
    {
        id: 'def-4',
        keywords: ['thuê xe máy', 'xe máy', 'nha trang', 'thuê xe'],
        promptText: "Thủ tục thuê xe máy ở Nha Trang như thế nào?",
        response: "🛵 Easy Trip có dịch vụ **thuê xe máy 24/7 giao tận nơi** tại Nha Trang! \n* Đầy đủ mũ bảo hiểm, giấy tờ xe.\n* Thuê theo ngày, theo tuần hoặc tháng với giá ưu đãi cực tốt.\n👉 Bạn muốn thuê dòng xe ga hay xe số và nhận xe tại khách sạn nào ạ?"
    }
];

const defaultLessonsKo = [
    {
        id: 'def-ko-1',
        keywords: ['한국', '한국인', '라오스', '보이', '비자런', '45일', '90일'],
        promptText: "한국인인데 나트랑에서 라오스 비자런을 가고 싶어요.",
        response: "🚌 안녕하세요! 한국 국적 고객님은 라오스 무비자 입국이 가능하여 **나트랑 ↔ 라오스(보이 국경 Bờ Y)** 노선으로 안내해 드립니다.\n\n* **45일 무비자 버스 왕복:** 1,400,000 VND (매일 21:30 출발 → 익일 09:30 귀환)\n* **90일 E-비자 + 버스 패키지:** 4,000,000 VND (화·목·일 21:30 출발 → 익일 13:00 귀환)\n👉 출발 희망일과 기존 이용 여부, 세금계산서 필요 여부를 알려주시면 좌석 배치도를 확인해 드리겠습니다!"
    },
    {
        id: 'def-ko-2',
        keywords: ['캄보디아', '목바이', '미국', '영국', '캐나다', '호주', '국경'],
        promptText: "캄보디아 목바이 90일 비자런 요금과 일정이 궁금합니다.",
        response: "🇰🇭 안녕하세요! **나트랑 ↔ 캄보디아(목바이 국경 Mộc Bài)** 노선은 매주 화·목·일 21:30에 출발합니다.\n\n* **45일 무비자 버스:** 1,400,000 VND\n* **버스 + 90일 단수 E-비자:** 4,000,000 VND (캄보디아 비자 포함 시 5,000,000 VND / 복수+캄보디아 비자 6,000,000 VND)\n👉 목바이 국경에서는 E-비자 A4 용지 인쇄가 필수입니다. 국적과 현재 비자 만료일을 알려주시면 일정을 잡아드리겠습니다."
    },
    {
        id: 'def-ko-3',
        keywords: ['e-비자', '단독', '3~5일', '비용', '요금', '가격', '발급'],
        promptText: "베트남 90일 E-비자 단독 신청 요금은 얼마인가요?",
        response: "💳 한국어 공식 웹사이트(babysittervietnam.com/visa/ko/) 기준 **베트남 E-비자 단독 신청(단수 입국)** 요금 안내입니다:\n* **일반 (3~5영업일):** 1,810,000 VND\n* **급행 2영업일 / 1영업일:** 2,150,000 VND / 2,200,000 VND\n* **긴급 당일 (8시간 / 4시간 / 2시간 / 1시간):** 2,900,000 / 2,600,000 / 3,400,000 / 4,600,000 VND\n*(복수 입국 선택 시 +1,000,000 VND · 세금계산서 발행 시 +8% VAT 가산)*"
    },
    {
        id: 'def-ko-4',
        keywords: ['공항', '패스트트랙', 'vip', '나트랑', '깜란', '다낭'],
        promptText: "나트랑 공항 VIP 패스트트랙 요금이 얼마인가요?",
        response: "✈️ Easy Trip & Visa **공항 VIP 패스트트랙** 서비스 안내입니다!\n* **나트랑(CXR) · 다낭(DAD) · 푸꾸옥(PQC) 등 지방 공항:** 1,855,000 VND ($70)\n* **호치민(SGN) · 하노이(HAN) 공항:** 1,200,000 VND\n👉 대기 줄 없이 신속한 입출국 심사를 도와드립니다. 이용하실 공항과 항공편 일정을 알려주세요!"
    }
];

// Khởi tạo bộ não học tập (Tải từ localStorage hoặc rỗng)
let learnedLessons = [];
const BACKEND_URL = window.location.origin;
let isBackendOnline = false;

// --- BẢO MẬT & XÁC THỰC ADMIN ---
const originalFetch = window.fetch;
window.fetch = async function (url, options = {}) {
    if (url.toString().startsWith(BACKEND_URL)) {
        options.headers = options.headers || {};
        if (!(options.body instanceof FormData)) {
            if (!options.headers['Content-Type']) {
                options.headers['Content-Type'] = 'application/json';
            }
        }
        const token = localStorage.getItem('admin_access_code') || '';
        if (token) {
            options.headers['Authorization'] = `Bearer ${token}`;
        }
    }
    
    try {
        const response = await originalFetch(url, options);
        if (url.toString().startsWith(BACKEND_URL) && !url.toString().includes('/api/verify_code')) {
            if (response.status === 401 || response.status === 403) {
                localStorage.removeItem('admin_access_code');
                showAuthGate(true);
            }
        }
        return response;
    } catch (err) {
        throw err;
    }
};

function showAuthGate(visible) {
    const overlay = document.getElementById('auth-gate-overlay');
    if (!overlay) return;
    overlay.style.display = visible ? 'flex' : 'none';
    if (visible) {
        document.getElementById('auth-password-input').focus();
    }
}

function handleAuthKeyPress(event) {
    if (event.key === 'Enter') {
        submitAuthCode();
    }
}

async function submitAuthCode() {
    const input = document.getElementById('auth-password-input');
    const password = input.value.trim();
    if (!password) {
        showNotification(uiText("Vui lòng nhập mã bảo mật!", "Please enter the access code!", "보안 접속 코드를 입력해 주세요!"), "warning");
        return;
    }
    
    try {
        const response = await originalFetch(`${BACKEND_URL}/api/verify_code`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ code: password })
        });
        const data = await response.json();
        if (data.success) {
            localStorage.setItem('admin_access_code', password);
            showNotification(uiText("Đăng nhập quản trị thành công!", "Admin verification successful!", "인증이 완료되었습니다!"));
            showAuthGate(false);
            if (document.getElementById('tab-btn-live') && document.getElementById('tab-btn-live').classList.contains('active')) {
                startLivePolling();
                loadLiveBrainLessons();
            }
        } else {
            const errMsg = isKoreanUI
                ? "접속 비밀번호가 올바르지 않습니다!"
                : (isEnglishUI ? "Invalid access code!" : (data.message || "Mã truy cập không chính xác!"));
            showNotification(errMsg, "warning");
            input.value = '';
            input.focus();
        }
    } catch (e) {
        showNotification(uiText("Lỗi kết nối server xác thực.", "Auth server connection error.", "인증 서버 연결 오류가 발생했습니다."), "warning");
    }
}

function checkAuthOnStartup() {
    const token = localStorage.getItem('admin_access_code');
    if (!token) {
        showAuthGate(true);
        return;
    }
    showAuthGate(false);
    if (window.location.protocol.startsWith('http')) {
        originalFetch(`${BACKEND_URL}/api/verify_code`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ code: token })
        })
        .then(res => res.json())
        .then(data => {
            if (!data || !data.success) {
                localStorage.removeItem('admin_access_code');
                showAuthGate(true);
            }
        })
        .catch(() => {
            // Keep cached token during temporary network outage
        });
    }
}

// Hàm thông báo Toast đẹp mắt
function showNotification(message, type = 'success') {
    const toast = document.createElement('div');
    toast.className = `toast-notif ${type}`;
    toast.style.position = 'fixed';
    toast.style.bottom = '20px';
    toast.style.right = '20px';
    toast.style.padding = '12px 20px';
    toast.style.borderRadius = '12px';
    toast.style.color = '#fff';
    toast.style.fontSize = '0.85rem';
    toast.style.fontWeight = '600';
    toast.style.zIndex = '9999';
    toast.style.boxShadow = '0 10px 25px rgba(0,0,0,0.5)';
    toast.style.display = 'flex';
    toast.style.alignItems = 'center';
    toast.style.gap = '8px';
    toast.style.animation = 'toastIn 0.3s cubic-bezier(0.16, 1, 0.3, 1) forwards';
    
    let bg = 'linear-gradient(135deg, #10B981, #059669)'; // success
    let icon = '✅';
    if (type === 'warning') {
        bg = 'linear-gradient(135deg, #F59E0B, #D97706)';
        icon = '⚠️';
    } else if (type === 'info') {
        bg = 'linear-gradient(135deg, #3B82F6, #1D4ED8)';
        icon = 'ℹ️';
    }
    toast.style.background = bg;
    toast.innerHTML = `<span>${icon}</span> <span>${message}</span>`;
    
    document.body.appendChild(toast);
    
    if (!document.getElementById('toast-styles')) {
        const style = document.createElement('style');
        style.id = 'toast-styles';
        style.innerHTML = `
            @keyframes toastIn {
                from { opacity: 0; transform: translateY(20px) scale(0.9); }
                to { opacity: 1; transform: translateY(0) scale(1); }
            }
            @keyframes toastOut {
                from { opacity: 1; transform: translateY(0) scale(1); }
                to { opacity: 0; transform: translateY(20px) scale(0.9); }
            }
        `;
        document.head.appendChild(style);
    }
    
    setTimeout(() => {
        toast.style.animation = 'toastOut 0.3s cubic-bezier(0.16, 1, 0.3, 1) forwards';
        setTimeout(() => {
            toast.remove();
        }, 300);
    }, 3500);
}

// Kiểm tra kết nối với Backend FastAPI thực tế
async function checkBackendConnection() {
    try {
        const response = await fetch(`${BACKEND_URL}/admin/orders?status=PENDING`, {
            method: 'GET',
            mode: 'cors'
        });
        if (response.ok) {
            setBackendOnline(true);
        } else {
            setBackendOnline(false);
        }
    } catch (e) {
        setBackendOnline(false);
    }
}

function setBackendOnline(online) {
    isBackendOnline = online;
    const indicator = document.getElementById('backend-sync-indicator');
    const text = document.getElementById('backend-sync-text');
    if (!indicator || !text) return;
    
    if (online) {
        indicator.classList.remove('offline');
        indicator.classList.add('online');
        text.textContent = uiText('Backend Online', 'Backend Online', '서버 연결됨');
        indicator.title = uiText('Đang đồng bộ thời gian thực với server!', 'Synced in real time with backend server!', '백엔드 서버와 실시간 동기화 중입니다.');
    } else {
        indicator.classList.remove('online');
        indicator.classList.add('offline');
        text.textContent = uiText('Backend Offline', 'Backend Offline', '오프라인 모드');
        indicator.title = uiText('Nhấp để kiểm tra lại kết nối', 'Click to re-check server connection', '클릭하여 서버 연결을 다시 확인하세요.');
    }
}

function initBrain() {
    const saved = localStorage.getItem('hitl_bot_lessons');
    if (saved) {
        try {
            learnedLessons = JSON.parse(saved);
        } catch (e) {
            learnedLessons = [];
        }
    }
    updateBrainUI();
    updateStats();
    
    // Kiểm tra kết nối lần đầu
    checkBackendConnection();
    // Đăng ký sự kiện click nút kết nối để kiểm tra lại
    const indicator = document.getElementById('backend-sync-indicator');
    if (indicator && !indicator.dataset.boundClick) {
        indicator.dataset.boundClick = '1';
        indicator.addEventListener('click', () => {
            showNotification(uiText('Đang kiểm tra kết nối với server...', 'Checking server connection...', '서버 연결 상태를 확인하는 중...'), 'info');
            checkBackendConnection();
        });
    }
}

// Lưu bài học mới và đồng bộ vào Backend thực tế
function learnLesson(keywords, promptText, response) {
    const id = 'learned-' + Date.now();
    const newLesson = {
        id: id,
        keywords: keywords,
        promptText: promptText,
        response: response
    };
    learnedLessons.unshift(newLesson);
    localStorage.setItem('hitl_bot_lessons', JSON.stringify(learnedLessons));
    
    updateBrainUI();
    
    // Đồng bộ trực tiếp vào Backend thật nếu Server đang chạy
    if (isBackendOnline) {
        fetch(`${BACKEND_URL}/api/teach`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                question: promptText,
                answer: response
            })
        })
        .then(res => res.json())
        .then(data => {
            if (data.success) {
                showNotification(uiText('Đã đồng bộ trực tiếp vào Tri thức thực tế của AI Agent!', 'Synced directly to live AI knowledge!', 'AI 지식 허브에 실시간 반영되었습니다!'));
            } else {
                showNotification(uiText('Lỗi đồng bộ: ', 'Sync error: ', '동기화 오류: ') + (data.message || ''), 'warning');
            }
        })
        .catch(err => {
            showNotification(uiText('Lỗi kết nối đồng bộ backend.', 'Backend sync connection error.', '백엔드 동기화 연결 오류가 발생했습니다.'), 'warning');
        });
    } else {
        showNotification(uiText('Đã học trên máy (Chế độ giả lập).', 'Saved locally (Sandbox simulation).', '로컬 샌드박스에 학습 내용이 저장되었습니다.'));
    }
    
    setTimeout(() => {
        const firstCard = document.getElementById(`card-${id}`);
        if (firstCard) {
            firstCard.classList.add('new-learned');
        }
    }, 100);

    updateStats();
}

// Xóa bài học
btnClearBrain.addEventListener('click', () => {
    if (confirm(uiText(
        'Bạn có chắc chắn muốn xoá toàn bộ bài học đã dạy cho Bot không?',
        'Are you sure you want to clear all taught lessons?',
        '봇에게 직접 학습시킨 모든 내용을 초기화하시겠습니까?'
    ))) {
        learnedLessons = [];
        localStorage.removeItem('hitl_bot_lessons');
        updateBrainUI();
        updateStats();
    }
});

// Cập nhật giao diện Bộ Não Hub
function updateBrainUI() {
    // Giữ lại các bài học mặc định
    let html = '';
    const activeDefaultLessons = isKoreanUI ? defaultLessonsKo : defaultLessons;
    const labelLearned = uiText('Được Dạy Trực Tiếp', 'Taught Directly', '직접 학습됨');
    const labelDefault = uiText('Tri Thức Gốc', 'Core Knowledge', '기본 지식');
    const labelMatch = uiText('Khớp:', 'Match:', '키워드:');
    const labelAsk = uiText('Nếu khách hỏi:', 'Client asks:', '고객 질문:');
    const labelAns = uiText('Bot sẽ trả lời:', 'Bot replies:', 'AI 추천 답변:');
    
    // Render bài học đã học trước
    learnedLessons.forEach(l => {
        html += `
        <div class="lesson-card" id="card-${l.id}">
            <div class="lesson-meta">
                <span class="badge learned">${labelLearned}</span>
                <span>${labelMatch} <code>${l.keywords.join(', ')}</code></span>
            </div>
            <div class="lesson-qa">
                <div><strong>${labelAsk}</strong> "${l.promptText}"</div>
                <div><strong>${labelAns}</strong> "${formatResponseForPreview(l.response)}"</div>
            </div>
        </div>
        `;
    });

    // Render bài học mặc định ban đầu
    activeDefaultLessons.forEach(l => {
        html += `
        <div class="lesson-card default">
            <div class="lesson-meta">
                <span class="badge default">${labelDefault}</span>
                <span>${labelMatch} <code>${l.keywords.slice(0, 3).join(', ')}</code></span>
            </div>
            <div class="lesson-qa">
                <div><strong>${labelAsk}</strong> "${l.promptText}"</div>
                <div><strong>${labelAns}</strong> "${formatResponseForPreview(l.response)}"</div>
            </div>
        </div>
        `;
    });

    brainLessonsList.innerHTML = html;
}

// Format câu trả lời để hiển thị rút gọn trong danh sách
function formatResponseForPreview(text) {
    if (text.length > 120) {
        return text.substring(0, 117) + '...';
    }
    return text;
}

// Cập nhật thống kê trên header
function updateStats() {
    statApproved.textContent = approvedCount;
    statLearned.textContent = learnedLessons.length;
    
    if (queryCount > 0) {
        const avg = Math.round(confidenceSum / queryCount);
        statConfidence.textContent = `${avg}%`;
    } else {
        statConfidence.textContent = '--%';
    }
}

// ==========================================================
// CƠ CHẾ KHỚP TỪ KHOÁ VÀ TÍNH ĐỘ TIN CẬY (NLP ENGINE ĐƠN GIẢN)
// ==========================================================
function cleanText(text) {
    return text.toLowerCase()
        .replace(/[.,\/#!$%\^&\*;:{}=\-_`~()?]/g,"")
        .replace(/\s{2,}/g," ");
}

function calculateConfidence(inputText) {
    const cleanedInput = cleanText(inputText);
    
    let bestMatch = null;
    let maxScore = 0;
    let matchedFromLearned = false;

    // 1. Kiểm tra trong các bài học đã được học trực tiếp từ người dùng trước
    learnedLessons.forEach(lesson => {
        let matchCount = 0;
        lesson.keywords.forEach(kw => {
            if (cleanedInput.includes(kw)) {
                matchCount++;
            }
        });
        
        let score = (matchCount / Math.max(lesson.keywords.length, 1)) * 100;
        
        if (cleanText(lesson.promptText).includes(cleanedInput) || cleanedInput.includes(cleanText(lesson.promptText))) {
            score = 100;
        }

        if (score > maxScore) {
            maxScore = score;
            bestMatch = lesson;
            matchedFromLearned = true;
        }
    });

    // 2. Kiểm tra trong các bài học gốc
    const activeDefaultLessons = isKoreanUI ? defaultLessonsKo : defaultLessons;
    activeDefaultLessons.forEach(lesson => {
        let matchCount = 0;
        lesson.keywords.forEach(kw => {
            if (cleanedInput.includes(kw)) {
                matchCount++;
            }
        });
        
        let score = (matchCount / Math.max(lesson.keywords.length, 1)) * 100;

        if (cleanText(lesson.promptText).includes(cleanedInput) || cleanedInput.includes(cleanText(lesson.promptText))) {
            score = 98;
        }

        if (score > maxScore) {
            maxScore = score;
            bestMatch = lesson;
            matchedFromLearned = false;
        }
    });

    if (maxScore < 20) {
        return {
            confidence: Math.max(5, Math.round(maxScore)),
            draftText: uiText(
                "Dạ, Easy Trip xin ghi nhận thông tin của bạn. Bạn vui lòng đợi trong giây lát, nhân viên tư vấn sẽ liên hệ và giải đáp trực tiếp cho bạn ngay ạ! 📞",
                "Thank you for contacting Easy Trip & Visa! Please wait a moment, our specialist will reply to you shortly. 📞",
                "문의 감사합니다! Easy Trip & Visa 담당자가 확인 후 곧바로 정확하게 안내해 드리겠습니다. 잠시만 기다려 주세요! 📞"
            ),
            keywords: ['support', 'wait']
        };
    }

    const finalScore = Math.min(100, Math.round(maxScore));
    return {
        confidence: finalScore,
        draftText: bestMatch.response,
        keywords: bestMatch.keywords,
        matchedFromLearned: matchedFromLearned
    };
}

// Trích xuất từ khóa
function extractKeywords(text) {
    const skipWords = ['tôi', 'là', 'muốn', 'đi', 'cho', 'hỏi', 'giá', 'bao', 'nhiêu', 'thế', 'nào', 'ạ', 'và', 'có', 'ở', 'từ', 'cho', 'em', 'admin', 'bot', 'với'];
    const words = cleanText(text).split(' ');
    const uniqueKeywords = [...new Set(words)].filter(w => w.length > 2 && !skipWords.includes(w));
    
    if (uniqueKeywords.length === 0) {
        return words.filter(w => w.length > 1).slice(0, 4);
    }
    return uniqueKeywords;
}

// Gửi tin nhắn mô phỏng từ KHÁCH HÀNG
function handleCustomerSend(text) {
    if (!text.trim()) return;

    lastCustomerMessage = text;
    appendMessageToPhone('user', text);
    appendMessageToAgent('user', uiText('Khách hàng', 'Customer', '고객'), text);
    processCopilotDraft(text);
}

// Hiển thị tin nhắn bên điện thoại khách hàng
function appendMessageToPhone(role, text) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `phone-message ${role}`;
    
    const bubble = document.createElement('div');
    bubble.className = 'phone-message-bubble';
    bubble.innerHTML = formatMarkdown(text);
    
    msgDiv.appendChild(bubble);
    customerChatHistory.appendChild(msgDiv);
    customerChatHistory.scrollTop = customerChatHistory.scrollHeight;
}

// Hiển thị tin nhắn bên màn hình giám sát của Agent
function appendMessageToAgent(role, senderName, text) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `agent-message ${role === 'user' ? 'user' : (role === 'agent' ? 'agent-manual' : 'bot')}`;
    
    const sender = document.createElement('div');
    sender.className = 'sender-info';
    sender.textContent = `${senderName}:`;
    
    const bubble = document.createElement('div');
    bubble.className = 'bubble';
    bubble.innerHTML = formatMarkdown(text);
    
    msgDiv.appendChild(sender);
    msgDiv.appendChild(bubble);
    agentChatHistory.appendChild(msgDiv);
    
    agentMonitorArea.scrollTop = agentMonitorArea.scrollHeight;
}

// Xử lý Markdown nhẹ (Bold **, Linebreak \n, Images, Links)
function formatMarkdown(text) {
    if (!text) return "";
    let formatted = text;
    
    // Hỗ trợ hiển thị ảnh nếu là markdown ảnh hoặc link ảnh trực tiếp
    const imgRegex = /!\[.*?\]\((.*?)\)/g;
    formatted = formatted.replace(imgRegex, '<img src="$1" style="max-width: 200px; max-height: 200px; border-radius: 8px; margin-top: 5px; display: block;" />');
    
    // Hỗ trợ link file
    const linkRegex = /\[(.*?)\]\((.*?)\)/g;
    formatted = formatted.replace(linkRegex, '<a href="$2" target="_blank" style="color: #3B82F6; text-decoration: underline;">$1</a>');
    
    // Nếu là URL ảnh trực tiếp không có markdown
    const directImgRegex = /^(https?:\/\/.*\.(?:png|jpg|jpeg|gif|webp))$/i;
    if (directImgRegex.test(formatted.trim())) {
        formatted = `<img src="${formatted.trim()}" style="max-width: 200px; max-height: 200px; border-radius: 8px; margin-top: 5px; display: block;" />`;
    }

    formatted = formatted.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    return formatted.replace(/\n/g, '<br>');
}

function processCopilotDraft(question) {
    customerQuestionText.textContent = `"${question}"`;
    draftTextarea.value = uiText("Đang phân tích và soạn bản nháp...", "Analyzing and drafting reply...", "질문을 분석하고 초안을 작성 중입니다...");
    
    btnApprove.disabled = true;
    btnEditSend.disabled = true;
    btnTakeover.disabled = true;

    setTimeout(() => {
        const result = calculateConfidence(question);
        
        confidenceSum += result.confidence;
        queryCount++;
        updateStats();

        draftTextarea.value = result.draftText;
        copilotConfidenceBadge.textContent = `${result.confidence}%`;
        
        copilotConfidenceBadge.className = '';
        if (result.confidence >= 80) {
            copilotConfidenceBadge.classList.add('conf-high');
        } else if (result.confidence >= 50) {
            copilotConfidenceBadge.classList.add('conf-mid');
        } else {
            copilotConfidenceBadge.classList.add('conf-low');
        }

        btnApprove.disabled = false;
        btnEditSend.disabled = false;
        btnTakeover.disabled = false;
    }, 500);
}

// HÀNH ĐỘNG 1: DUYỆT & GỬI NGAY (Approve)
btnApprove.addEventListener('click', () => {
    const finalReply = draftTextarea.value;
    appendMessageToPhone('bot', finalReply);
    appendMessageToAgent('bot', uiText('Bot AI (Bạn đã duyệt)', 'AI Assistant (Approved)', 'AI 어시스턴트 (승인 완료)'), finalReply);

    approvedCount++;
    updateStats();
    resetDraftArea();
});

// HÀNH ĐỘNG 2: SỬA & DẠY BOT (Edit & Teach)
btnEditSend.addEventListener('click', () => {
    const editedReply = draftTextarea.value;
    appendMessageToPhone('bot', editedReply);
    appendMessageToAgent('bot', uiText('Bot AI (Đã sửa & dạy học)', 'AI Assistant (Edited & Taught)', 'AI 어시스턴트 (수정 및 학습)'), editedReply);

    const keywords = extractKeywords(lastCustomerMessage);
    learnLesson(keywords, lastCustomerMessage, editedReply);

    approvedCount++;
    updateStats();
    resetDraftArea();
});

// HÀNH ĐỘNG 3: TRỰC TIẾP CHAT (Agent Takeover)
btnTakeover.addEventListener('click', () => {
    const manualReply = draftTextarea.value;
    appendMessageToPhone('agent', manualReply);
    appendMessageToAgent('agent', uiText('Agent (Bạn trực tiếp chat)', 'Agent (Manual Reply)', '상담원 (직접 응대)'), manualReply);

    const keywords = extractKeywords(lastCustomerMessage);
    learnLesson(keywords, lastCustomerMessage, manualReply);

    approvedCount++;
    updateStats();
    resetDraftArea();
});

function resetDraftArea() {
    customerQuestionText.textContent = uiText("Đang đợi tin nhắn mới từ khách hàng...", "Waiting for new message from customer...", "고객의 새 메시지를 기다리는 중입니다...");
    draftTextarea.value = "";
    copilotConfidenceBadge.textContent = "--%";
    copilotConfidenceBadge.className = 'conf-low';
    
    btnApprove.disabled = true;
    btnEditSend.disabled = true;
    btnTakeover.disabled = true;
}

customerInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
        const text = customerInput.value.trim();
        if (text) {
            handleCustomerSend(text);
            customerInput.value = '';
        }
    }
});

customerSendBtn.addEventListener('click', () => {
    const text = customerInput.value.trim();
    if (text) {
        handleCustomerSend(text);
        customerInput.value = '';
    }
});

queryChips.forEach(chip => {
    chip.addEventListener('click', () => {
        const text = chip.getAttribute('data-text');
        handleCustomerSend(text);
    });
});

// ===================================================================
// PWA (PROGRESSIVE WEB APP) — SERVICE WORKER & MOBILE INSTALL SUPPORT
// ===================================================================
let deferredPwaPrompt = null;

function isIosSafariDevice() {
    const ua = window.navigator.userAgent || '';
    const isIos = /iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
    return isIos;
}

function isRunningStandalonePwa() {
    return window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;
}

function initPwaSupport() {
    if ('serviceWorker' in navigator) {
        navigator.serviceWorker.register('/copilot/sw.js', { scope: '/copilot/' })
            .catch(err => console.warn('PWA SW registration error:', err));
    }

    const installBtn = document.getElementById('btn-pwa-install');

    window.addEventListener('beforeinstallprompt', (e) => {
        e.preventDefault();
        deferredPwaPrompt = e;
        if (installBtn && !isRunningStandalonePwa()) {
            installBtn.style.display = 'inline-flex';
        }
    });

    window.addEventListener('appinstalled', () => {
        deferredPwaPrompt = null;
        if (installBtn) installBtn.style.display = 'none';
        showNotification(uiText(
            'Đã cài đặt Easy Trip Co-Pilot lên màn hình chính!',
            'Easy Trip Co-Pilot installed to your home screen!',
            'Easy Trip Co-Pilot 앱이 홈 화면에 설치되었습니다!'
        ));
    });

    if (installBtn && isIosSafariDevice() && !isRunningStandalonePwa()) {
        installBtn.style.display = 'inline-flex';
    }
}

async function triggerPwaInstall() {
    const installBtn = document.getElementById('btn-pwa-install');
    if (deferredPwaPrompt) {
        deferredPwaPrompt.prompt();
        try {
            const choice = await deferredPwaPrompt.userChoice;
            if (choice && choice.outcome === 'accepted' && installBtn) {
                installBtn.style.display = 'none';
            }
        } catch (e) {
            // ignore
        }
        deferredPwaPrompt = null;
        return;
    }

    if (isIosSafariDevice()) {
        showNotification(uiText(
            'Trên iPhone Safari: bấm nút Chia sẻ (⬆️) ở dưới ➔ chọn "Thêm vào MH chính".',
            'On iPhone Safari: tap Share (⬆️) ➔ select "Add to Home Screen".',
            '아이폰 Safari: 하단 공유(⬆️) 버튼 클릭 ➔ "홈 화면에 추가"를 선택하세요!'
        ), 'info');
    } else {
        showNotification(uiText(
            'Mở menu trình duyệt Chrome (⋮) ➔ chọn "Cài đặt ứng dụng / Thêm vào màn hình chính".',
            'Open Chrome menu (⋮) ➔ tap "Install app" or "Add to Home screen".',
            '크롬 메뉴(⋮)에서 "앱 설치" 또는 "홈 화면에 추가"를 눌러 설치해 주세요!'
        ), 'info');
    }
}

// Khởi chạy khi tải trang
window.addEventListener('DOMContentLoaded', () => {
    initBrain();
    checkAuthOnStartup();
    fetchGlobalBotMode();
    const savedTab = localStorage.getItem('copilot_active_tab') || 'live';
    switchTab(savedTab);
    setupStaffChatDragAndDrop();
    setupStaffChatPaste();
    initPwaSupport();
});


// ===================================================================
// EASY TRIP & VISA - REAL-TIME LIVE CONTROL STUDIO EXTENSION
// ===================================================================

let activeSessionId = null;
let liveSessions = [];
let livePollingInterval = null;
let liveLessons = [];

// Chuyển đổi giữa 3 tab Sandbox, Live Channels và Quy Trình Vận Hành
function switchTab(tabName) {
    localStorage.setItem('copilot_active_tab', tabName);
    const tabSandbox = document.getElementById('tab-sandbox');
    const tabLive = document.getElementById('tab-live');
    const tabOps = document.getElementById('tab-ops');
    
    const btnSandbox = document.getElementById('tab-btn-sandbox');
    const btnLive = document.getElementById('tab-btn-live');
    const btnOps = document.getElementById('tab-btn-ops');

    // Reset active panels
    tabSandbox.classList.remove('active');
    tabLive.classList.remove('active');
    tabOps.classList.remove('active');
    
    // Reset active buttons
    btnSandbox.classList.remove('active');
    btnLive.classList.remove('active');
    btnOps.classList.remove('active');

    if (tabName === 'sandbox') {
        tabSandbox.classList.add('active');
        btnSandbox.classList.add('active');
        
        stopLivePolling();
        initBrain();
    } else if (tabName === 'live') {
        tabLive.classList.add('active');
        btnLive.classList.add('active');
        
        startLivePolling();
        loadLiveBrainLessons();
    } else if (tabName === 'ops') {
        tabOps.classList.add('active');
        btnOps.classList.add('active');
        
        stopLivePolling();
        // Initialize Operations defaults
        calculateOps();
        changeSopLanguage();
    }
}

// Bắt đầu vòng lặp thăm dò
function startLivePolling() {
    stopLivePolling();
    pollLiveSessions();
    livePollingInterval = setInterval(pollLiveSessions, 2000);
}

// Dừng vòng lặp thăm dò
function stopLivePolling() {
    if (livePollingInterval) {
        clearInterval(livePollingInterval);
        livePollingInterval = null;
    }
}

// Ép làm mới danh sách phiên từ Backend SQLite
async function reloadLiveSessions() {
    const btn = document.getElementById('btn-reload-channels');
    if (btn) btn.innerHTML = `<span>⏳</span> <span>${uiText('Đang tải...', 'Loading...', '로딩 중...')}</span>`;
    try {
        await fetch(`${BACKEND_URL}/api/sessions/reload`, { method: 'POST' });
        await pollLiveSessions();
        if (activeSessionId) {
            await updateActiveLiveSessionDetail(true, true);
        }
    } catch (e) {
        console.error("Reload sessions error:", e);
    } finally {
        if (btn) btn.innerHTML = `<span>🔄</span> <span>${uiText('Tải lại', 'Reload', '새로고침')}</span>`;
    }
}

// Ép làm mới tin nhắn phiên hiện tại từ Database
async function reloadCurrentActiveSession() {
    const btn = document.getElementById('btn-reload-chat');
    if (btn) btn.innerHTML = `<span>⏳</span> <span>${uiText('Đang tải...', 'Loading...', '로딩 중...')}</span>`;
    try {
        if (activeSessionId) {
            await updateActiveLiveSessionDetail(true, true);
        }
    } catch (e) {
        console.error("Reload active session error:", e);
    } finally {
        if (btn) btn.innerHTML = `<span>🔄</span> <span>${uiText('Làm mới', 'Refresh', '대화 갱신')}</span>`;
    }
}

// Thăm dò các phiên chat thực tế từ Backend
async function pollLiveSessions() {
    try {
        const response = await fetch(`${BACKEND_URL}/api/sessions`);
        if (!response.ok) throw new Error("Offline");
        
        setBackendOnline(true);
        const data = await response.json();
        liveSessions = data;
        
        await fetchGlobalBotMode();
        renderLiveChannelsList();
        
        if (activeSessionId) {
            await updateActiveLiveSessionDetail();
        }
    } catch (e) {
        setBackendOnline(false);
    }
}

// Render danh sách các kênh thực tế
function renderLiveChannelsList() {
    const container = document.getElementById('live-channels-list-container');
    if (!container) return;
    
    if (liveSessions.length === 0) {
        container.innerHTML = `<div class="no-channels">${uiText('Không có cuộc trò chuyện nào đang hoạt động.', 'No active conversations.', '현재 진행 중인 대화가 없습니다.')}</div>`;
        return;
    }
    
    let html = '';
    liveSessions.forEach(session => {
        const isActive = session.session_id === activeSessionId ? 'active' : '';
        const platformClass = session.platform.toLowerCase();
        
        let modeLabel = '🟢 Auto';
        let modeClass = 'mode-auto';
        if (session.mode === 'copilot') {
            modeLabel = '🟡 Co-Pilot';
            modeClass = 'mode-copilot';
        } else if (session.mode === 'manual') {
            modeLabel = '🔴 Manual';
            modeClass = 'mode-manual';
        }
        
        const draftIndicator = session.pending_draft ? ` <span class="badge learned" style="font-size:0.6rem; margin-left:4px;">${uiText('Draft', 'Draft', '초안')}</span>` : '';
        
        html += `
        <div class="channel-item ${isActive}" onclick="selectLiveSession('${session.session_id}')">
            <div class="channel-item-header">
                <span class="channel-name">${session.customer_name}</span>
                <span class="channel-platform ${platformClass}">${session.platform}</span>
            </div>
            <div class="channel-item-last-msg">${session.last_message || uiText('Không có nội dung', 'No content', '메시지 내용 없음')}</div>
            <div class="channel-item-footer">
                <span>${session.last_update ? session.last_update.split(' ')[1] : ''}</span>
                <span class="channel-mode-badge ${modeClass}">${modeLabel}${draftIndicator}</span>
            </div>
        </div>
        `;
    });
    
    container.innerHTML = html;
}

// Chọn cuộc chat thực tế
async function selectLiveSession(sessionId) {
    activeSessionId = sessionId;
    
    document.querySelectorAll('.channel-item').forEach(item => {
        item.classList.remove('active');
    });
    
    document.getElementById('session-mode-indicator-wrap').style.display = 'flex';
    document.getElementById('live-chat-input-area-container').style.display = 'flex';
    
    await updateActiveLiveSessionDetail(true);
}

// Cập nhật nội dung cuộc chat đang chọn
async function updateActiveLiveSessionDetail(forceScroll = false, forceRefresh = false) {
    if (!activeSessionId) return;
    
    try {
        const url = forceRefresh 
            ? `${BACKEND_URL}/api/session/${activeSessionId}?refresh=true` 
            : `${BACKEND_URL}/api/session/${activeSessionId}`;
        const response = await fetch(url);
        const data = await response.json();
        
        if (!data.success) return;
        
        const platformIcon = activeSessionId.split('_')[0] === 'telegram' ? '🔵' : (activeSessionId.split('_')[0] === 'zalo' ? '🔹' : (activeSessionId.split('_')[0] === 'facebook' ? '🔷' : '🌐'));
        document.getElementById('live-chat-platform-icon').textContent = platformIcon;
        document.getElementById('live-chat-client-name').textContent = data.customer_name;
        
        const select = document.getElementById('session-mode-select');
        if (select && select.value !== data.mode) {
            select.value = data.mode;
        }
        
        const historyContainer = document.getElementById('live-chat-history-container');
        let html = '';
        if (data.history.length === 0) {
            html = `<div class="no-active-chat"><p>${uiText('Không có tin nhắn nào trong cuộc trò chuyện.', 'No messages in this conversation.', '이 대화에 아직 메시지가 없습니다.')}</p></div>`;
        } else {
            data.history.forEach(msg => {
                let sender = uiText('Khách hàng', 'Customer', '고객');
                let roleClass = 'user';
                
                if (msg.role === 'assistant' || msg.role === 'model') {
                    sender = 'Bot AI';
                    roleClass = 'bot';
                } else if (msg.role === 'agent') {
                    sender = uiText('Agent (Bạn)', 'Agent (You)', '상담원 (나)');
                    roleClass = 'agent-manual';
                }
                
                html += `
                <div class="agent-message ${roleClass}">
                    <div class="sender-info">${sender}:</div>
                    <div class="bubble">${formatMarkdown(msg.content)}</div>
                </div>
                `;
            });
        }
        
        const wasAtBottom = historyContainer.scrollHeight - historyContainer.scrollTop <= historyContainer.clientHeight + 100;
        historyContainer.innerHTML = html;
        if (forceScroll || wasAtBottom) {
            historyContainer.scrollTop = historyContainer.scrollHeight;
        }
        
        const copilotCard = document.getElementById('live-copilot-draft-card');
        const draftTextarea = document.getElementById('live-draft-textarea');
        
        if (data.mode === 'copilot' && data.pending_draft) {
            copilotCard.style.display = 'block';
            if (draftTextarea && document.activeElement !== draftTextarea) {
                draftTextarea.value = data.pending_draft;
            }
        } else {
            copilotCard.style.display = 'none';
        }
        
    } catch (e) {
        console.error("Lỗi cập nhật chi tiết hội thoại live:", e);
    }
}

// ==========================================================
// ĐIỀU KHIỂN CHẾ ĐỘ BOT TOÀN HỆ THỐNG (GLOBAL BOT SWITCH)
// ==========================================================

// Cập nhật giao diện Badge & Select chế độ Bot toàn hệ thống
function updateGlobalBotUI(mode) {
    const badge = document.getElementById('global-bot-badge');
    const select = document.getElementById('global-bot-mode-select');
    if (select && select.value !== mode) {
        select.value = mode;
    }
    if (badge) {
        badge.className = 'global-bot-badge';
        if (mode === 'auto') {
            badge.classList.add('badge-auto');
            badge.textContent = '🟢 AUTO';
        } else if (mode === 'copilot') {
            badge.classList.add('badge-copilot');
            badge.textContent = '🟡 CO-PILOT';
        } else {
            badge.classList.add('badge-off');
            badge.textContent = '🔴 OFF';
        }
    }
}

// Lấy chế độ Bot toàn hệ thống từ Backend
async function fetchGlobalBotMode() {
    try {
        const response = await fetch(`${BACKEND_URL}/api/system/bot-mode`);
        if (response.ok) {
            const data = await response.json();
            if (data.success && data.global_mode) {
                updateGlobalBotUI(data.global_mode);
            }
        }
    } catch (e) {
        // im lặng nếu offline
    }
}

// Thay đổi chế độ Bot toàn hệ thống (BẬT Tự Động / Co-Pilot / TẮT Bot)
async function changeGlobalBotMode() {
    const select = document.getElementById('global-bot-mode-select');
    if (!select) return;
    const newMode = select.value;
    
    try {
        const response = await fetch(`${BACKEND_URL}/api/system/bot-mode`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ mode: newMode })
        });
        
        const data = await response.json();
        if (data.success) {
            updateGlobalBotUI(newMode);
            const modeText = newMode === 'auto'
                ? uiText('🟢 BẬT Tự Động (Auto)', '🟢 Auto Reply (Auto)', '🟢 자동 응답 (Auto)')
                : (newMode === 'copilot'
                    ? uiText('🟡 Co-Pilot (Nháp & Duyệt)', '🟡 Co-Pilot (Draft & Review)', '🟡 초안 검수 (Co-Pilot)')
                    : uiText('🔴 TẮT Bot (Tạm Dừng / Test)', '🔴 Bot Off (Paused / Test)', '🔴 봇 정지 (Off)'));
            showNotification(uiText(`Đã chuyển trạng thái Bot toàn hệ thống sang: ${modeText}`, `Global bot mode switched to: ${modeText}`, `전체 시스템 봇 모드가 전환되었습니다: ${modeText}`));
        } else {
            showNotification(data.message || uiText("Không thể đổi trạng thái", "Unable to change bot mode", "봇 모드를 변경할 수 없습니다."), "warning");
        }
    } catch (e) {
        showNotification(uiText("Lỗi kết nối máy chủ", "Server connection error", "서버 연결 오류가 발생했습니다."), "warning");
    }
}

// Thay đổi chế độ của phiên chat cá nhân
async function changeSessionMode() {
    if (!activeSessionId) return;
    
    const select = document.getElementById('session-mode-select');
    const newMode = select.value;
    
    try {
        const response = await fetch(`${BACKEND_URL}/api/session/${activeSessionId}/mode`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ mode: newMode })
        });
        
        const data = await response.json();
        if (data.success) {
            const modeLabel = newMode === 'auto'
                ? uiText('Tự Động', 'Auto', '자동 응답')
                : (newMode === 'copilot' ? uiText('Co-Pilot', 'Co-Pilot', '초안 검수') : uiText('Agent Takeover', 'Manual', '수동 응대'));
            showNotification(uiText(`Đã chuyển sang chế độ ${modeLabel}`, `Switched session mode to ${modeLabel}`, `${modeLabel} 모드로 전환되었습니다.`));
            updateActiveLiveSessionDetail(true);
        }
    } catch (e) {
        showNotification(uiText("Lỗi kết nối khi đổi chế độ", "Connection error changing mode", "모드 변경 중 서버 연결 오류가 발생했습니다."), "warning");
    }
}

// Gửi tin nhắn tay trực tiếp cho khách hàng (Agent Takeover)
async function sendLiveManualMessage() {
    if (!activeSessionId) return;
    
    const input = document.getElementById('live-chat-input');
    const text = input.value.trim();
    if (!text) return;
    
    input.value = '';
    
    try {
        const response = await fetch(`${BACKEND_URL}/api/session/${activeSessionId}/message`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: text })
        });
        
        const data = await response.json();
        if (data.success) {
            showNotification(uiText("Đã gửi tin nhắn trực tiếp!", "Direct message sent!", "고객에게 메시지를 발송했습니다!"));
            document.getElementById('session-mode-select').value = 'manual';
            updateActiveLiveSessionDetail(true);
        } else {
            showNotification(uiText("Lỗi: ", "Error: ", "오류: ") + (data.message || ''), "warning");
        }
    } catch (e) {
        showNotification(uiText("Lỗi kết nối server.", "Server connection error.", "서버 연결 오류가 발생했습니다."), "warning");
    }
}

// Duyệt tin nhắn nháp của Bot
async function approveLiveDraft() {
    if (!activeSessionId) return;
    
    try {
        const response = await fetch(`${BACKEND_URL}/api/session/${activeSessionId}/approve`, {
            method: 'POST'
        });
        
        const data = await response.json();
        if (data.success) {
            showNotification(uiText("Đã duyệt và gửi tin nhắn!", "Draft approved and sent!", "초안을 승인하여 발송했습니다!"));
            updateActiveLiveSessionDetail(true);
        } else {
            showNotification(uiText("Lỗi: ", "Error: ", "오류: ") + (data.message || ''), "warning");
        }
    } catch (e) {
        showNotification(uiText("Lỗi kết nối server.", "Server connection error.", "서버 연결 오류가 발생했습니다."), "warning");
    }
}

// Chỉnh sửa và gửi tin nhắn nháp (đồng thời dạy Bot học)
async function editSendLiveDraft() {
    if (!activeSessionId) return;
    
    const draftTextarea = document.getElementById('live-draft-textarea');
    const text = draftTextarea.value.trim();
    if (!text) return;
    
    try {
        const response = await fetch(`${BACKEND_URL}/api/session/${activeSessionId}/edit_send`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: text })
        });
        
        const data = await response.json();
        if (data.success) {
            showNotification(uiText("Đã sửa, gửi và dạy Bot bài học thành công!", "Edited, sent & taught AI successfully!", "답변을 수정하여 발송하고 AI에 학습시켰습니다!"));
            updateActiveLiveSessionDetail(true);
            loadLiveBrainLessons();
        } else {
            showNotification(uiText("Lỗi: ", "Error: ", "오류: ") + (data.message || ''), "warning");
        }
    } catch (e) {
        showNotification(uiText("Lỗi kết nối server.", "Server connection error.", "서버 연결 오류가 발생했습니다."), "warning");
    }
}

// Tải danh sách tri thức thực tế
async function loadLiveBrainLessons() {
    try {
        const response = await fetch(`${BACKEND_URL}/api/knowledge`);
        const data = await response.json();
        
        if (!data.success) return;
        
        let html = '';
        const lblManual = uiText('Đã dạy tay', 'Manual Taught', '직접 학습됨');
        const lblOrigin = uiText('Tri thức gốc', 'Core Knowledge', '기본 지식');
        const lblQ = uiText('Hỏi:', 'Q:', '질문:');
        const lblA = uiText('Bot sẽ đáp:', 'A:', 'AI 답변:');
        const lblDelTitle = uiText('Xoá tri thức này', 'Delete lesson', '이 지식 삭제');
        
        data.manual.forEach((l, idx) => {
            html += `
            <div class="lesson-card" style="position:relative;">
                <button class="live-lessons-list-item-delete" onclick="deleteLiveLesson(${idx})" title="${lblDelTitle}">🗑️</button>
                <div class="lesson-meta">
                    <span class="badge learned">${lblManual}</span>
                </div>
                <div class="lesson-qa">
                    <div><strong>${lblQ}</strong> "${l.question}"</div>
                    <div><strong>${lblA}</strong> "${formatResponseForPreview(l.answer)}"</div>
                </div>
            </div>
            `;
        });
        
        data.original.forEach(l => {
            html += `
            <div class="lesson-card default">
                <div class="lesson-meta">
                    <span class="badge default">${lblOrigin}</span>
                </div>
                <div class="lesson-qa">
                    <div><strong>${lblQ}</strong> "${l.question}"</div>
                    <div><strong>${lblA}</strong> "${formatResponseForPreview(l.answer)}"</div>
                </div>
            </div>
            `;
        });
        
        const container = document.getElementById('live-brain-lessons-container');
        if (container) {
            container.innerHTML = html;
        }
    } catch (e) {
        console.error("Load live brain lessons error:", e);
    }
}

// Xoá một tri thức thực tế đã học
async function deleteLiveLesson(index) {
    if (!confirm(uiText("Bạn có chắc chắn muốn xoá tri thức đã dạy này không?", "Are you sure you want to delete this learned lesson?", "학습된 이 지식 항목을 삭제하시겠습니까?"))) return;
    
    try {
        const response = await fetch(`${BACKEND_URL}/api/knowledge`, {
            method: 'DELETE',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ index: index })
        });
        
        const data = await response.json();
        if (data.success) {
            showNotification(uiText("Đã xoá tri thức thành công!", "Lesson deleted!", "지식 항목이 삭제되었습니다!"));
            loadLiveBrainLessons();
        } else {
            showNotification(uiText("Lỗi: ", "Error: ", "오류: ") + (data.message || ''), "warning");
        }
    } catch (e) {
        showNotification(uiText("Lỗi kết nối khi xoá tri thức.", "Connection error deleting lesson.", "삭제 중 서버 연결 오류가 발생했습니다."), "warning");
    }
}

// Đồng bộ tri thức từ Excel Master
async function syncExcelMaster() {
    const btn = document.getElementById('btn-sync-excel');
    const oldText = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = uiText('🔄 Đang đồng bộ...', '🔄 Syncing...', '🔄 동기화 중...');
    
    try {
        const response = await fetch(`${BACKEND_URL}/api/sync-excel`, {
            method: 'POST'
        });
        const data = await response.json();
        if (data.success) {
            showNotification(uiText("Đồng bộ Excel Master thành công!", "Excel Master synced!", "Excel 마스터 동기화가 완료되었습니다!"));
            loadLiveBrainLessons();
        } else {
            showNotification(uiText("Lỗi đồng bộ: ", "Sync error: ", "동기화 오류: ") + (data.message || ''), "warning");
        }
    } catch (e) {
        showNotification(uiText("Lỗi kết nối server.", "Server connection error.", "서버 연결 오류가 발생했습니다."), "warning");
    } finally {
        btn.disabled = false;
        btn.innerHTML = oldText;
    }
}

// Lọc các phiên chat
function filterLiveSessions() {
    const query = document.getElementById('channels-search-input').value.toLowerCase();
    const items = document.querySelectorAll('.channel-item');
    
    items.forEach(item => {
        const name = item.querySelector('.channel-name').textContent.toLowerCase();
        const msg = item.querySelector('.channel-item-last-msg').textContent.toLowerCase();
        
        if (name.includes(query) || msg.includes(query)) {
            item.style.display = 'flex';
        } else {
            item.style.display = 'none';
        }
    });
}

// Ráp phím enter cho live chat input
document.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
        const liveInput = document.getElementById('live-chat-input');
        if (liveInput && document.activeElement === liveInput) {
            sendLiveManualMessage();
        }
    }
});

// Gửi ảnh hoặc file trực tiếp cho khách hàng (Agent Takeover)
async function uploadLiveMedia(inputElement) {
    if (!activeSessionId) return;
    const file = inputElement.files[0];
    if (!file) return;
    
    const clearInput = () => { inputElement.value = ''; };
    
    const formData = new FormData();
    formData.append('file', file);
    
    showNotification(uiText("Đang gửi ảnh/file...", "Sending media/file...", "사진 및 파일을 전송하는 중..."), "info");
    
    try {
        const response = await fetch(`${BACKEND_URL}/api/session/${activeSessionId}/media`, {
            method: 'POST',
            body: formData
        });
        
        const data = await response.json();
        if (data.success) {
            showNotification(uiText("Đã gửi ảnh/file trực tiếp!", "Media/file sent!", "사진 및 파일이 전송되었습니다!"));
            document.getElementById('session-mode-select').value = 'manual';
            updateActiveLiveSessionDetail(true);
        } else {
            showNotification(uiText("Lỗi gửi: ", "Send error: ", "전송 오류: ") + (data.message || ''), "warning");
        }
    } catch (e) {
        showNotification(uiText("Lỗi kết nối server khi gửi tệp.", "Server connection error sending file.", "파일 전송 중 서버 연결 오류가 발생했습니다."), "warning");
    } finally {
        clearInput();
    }
}

// ===================================================================
// EASY TRIP & VISA - OPERATIONS SOP & CALCULATOR HANDLERS
// ===================================================================

// Hàm sao chép văn bản vào clipboard
function copyText(elementId) {
    const el = document.getElementById(elementId);
    if (!el) return;
    
    let textVal = el.innerText || el.textContent || el.value;
    
    // Tạo textarea tạm thời để copy
    const tempTextarea = document.createElement('textarea');
    tempTextarea.value = textVal;
    document.body.appendChild(tempTextarea);
    tempTextarea.select();
    
    try {
        const successful = document.execCommand('copy');
        if (successful) {
            showNotification(uiText('Đã sao chép vào bộ nhớ tạm!', 'Copied to clipboard!', '클립보드에 복사되었습니다!'));
        } else {
            showNotification(uiText('Lỗi khi sao chép.', 'Copy failed.', '복사에 실패했습니다.'), 'warning');
        }
    } catch (err) {
        showNotification(uiText('Lỗi trình duyệt không hỗ trợ sao chép.', 'Browser does not support clipboard copy.', '브라우저에서 클립보드 복사를 지원하지 않습니다.'), 'warning');
    }
    
    document.body.removeChild(tempTextarea);
}

// Chuyển đổi giữa các tab cẩm nang vận hành (phía cột phải)
function switchSopTab(tabId) {
    // Ẩn tất cả các panels
    document.querySelectorAll('.sop-tab-panel').forEach(panel => {
        panel.classList.remove('active');
    });
    // Bỏ kích hoạt tất cả các nút
    document.querySelectorAll('.sop-tab-btn').forEach(btn => {
        btn.classList.remove('active');
    });
    
    // Hiện panel và active nút được chọn
    const activePanel = document.getElementById(tabId);
    const activeBtn = document.getElementById(`sop-tab-btn-${tabId.split('-')[1]}`);
    if (activePanel) activePanel.classList.add('active');
    if (activeBtn) activeBtn.classList.add('active');
    
    // Tải dữ liệu tương ứng khi đổi tab
    if (tabId === 'sop-greeting') {
        updateGreetingTemplate();
    } else if (tabId === 'sop-payment') {
        updatePaymentTemplate();
    } else if (tabId === 'sop-feedback') {
        updateFeedbackTemplate();
    }
}

// Chuyển đổi giữa các hướng dẫn cửa khẩu
function showBorderGuide(guideId) {
    document.querySelectorAll('.guide-content').forEach(g => {
        g.classList.remove('active');
    });
    document.querySelectorAll('.btn-route-select').forEach(btn => {
        btn.classList.remove('active');
    });
    
    const guideEl = document.getElementById(`guide-${guideId}`);
    if (guideEl) guideEl.classList.add('active');
    
    const btnEl = document.getElementById(`btn-guide-${guideId}`);
    if (btnEl) btnEl.classList.add('active');
}

// Hàm kiểm tra quốc tịch có thuộc khối CIS hoặc nhóm ưu đãi đặc biệt (Nga, Belarus, Ukraine, Trung Á...)
function isCISGroup(nationality) {
    if (!nationality) return false;
    const norm = removeVietnameseTones(nationality).toLowerCase();
    const cisKws = [
        'nga', 'russia', 'kyrgyz', 'kazakh', 'uzbek', 'ukrain', 'tajik', 'belarus', 'armenia', 'azerbaijan', 'moldova', 'turkmenistan', 'cis', 'sng',
        '러시아', '벨라루스', '우크라이나', '카자흐스탄', '우즈베키스탄', '키르기스스탄', '타지키스탄', '아르메니아', '아제르바이잔', '몰도바', '투르크메니스탄'
    ];
    return cisKws.some(kw => norm.includes(kw));
}

// Bộ tính phí và lộ trình tự động
function calculateOps() {
    const custName = document.getElementById('ops-cust-name').value.trim() || 'John Doe';
    const nationalityRaw = document.getElementById('ops-nationality').value.trim();
    const city = document.getElementById('ops-city').value;
    const expiryVal = document.getElementById('ops-expiry').value;
    const visaType = document.getElementById('ops-visa-type').value;
    const entryType = document.getElementById('ops-entry-type').value;
    const transport = document.getElementById('ops-transport').value;
    const adults = parseInt(document.getElementById('ops-adults').value) || 1;
    const children = parseInt(document.getElementById('ops-children').value) || 0;
    const fasttrack = document.getElementById('ops-fasttrack').value;
    const loyaltyEl = document.getElementById('ops-loyalty');
    const isLoyalty = loyaltyEl ? loyaltyEl.checked : false;
    const vatEl = document.getElementById('ops-vat-invoice');
    const isVatInvoice = vatEl ? vatEl.checked : false;
    const isUrgent24h = document.getElementById('ops-urgent-24h').checked;

    let route = '--';
    let basePrice = 0;
    let surchargeNation = 0;
    let surchargeMulti = 0;
    let surchargeFasttrack = 0;
    let total = 0;
    
    let isDifficultNation = false;
    let difficultNationType = ''; // '850k' or '650k'

    // 1. Phân loại lộ trình dựa vào quốc tịch
    if (nationalityRaw) {
        const natNorm = removeVietnameseTones(nationalityRaw).toLowerCase();
        
        // Tự động chuyển đổi ngôn ngữ cẩm nang/tin nhắn mẫu
        let autoLang = 'en'; // mặc định tiếng Anh
        if (natNorm.includes('nga') || natNorm.includes('russia') || natNorm.includes('러시아')) {
            autoLang = 'ru';
        } else if (natNorm.includes('han') || natNorm.includes('korea') || natNorm.includes('한국')) {
            autoLang = 'kr';
        } else if (natNorm.includes('phap') || natNorm.includes('france') || natNorm.includes('프랑스')) {
            autoLang = 'fr';
        } else if (natNorm.includes('viet') || natNorm.includes('kinh') || natNorm.includes('베트남')) {
            autoLang = 'vi';
        } else if (natNorm.includes('ai cap') || natNorm.includes('egypt') || natNorm.includes('arab') || natNorm.includes('morocco') || natNorm.includes('ma roc') || natNorm.includes('tunisia') || natNorm.includes('uae') || natNorm.includes('아랍') || natNorm.includes('이집트') || natNorm.includes('사우디') || natNorm.includes('모로코')) {
            autoLang = 'ar';
        }
        
        const langSelect = document.getElementById('greet-lang-select');
        if (langSelect && langSelect.querySelector(`option[value="${autoLang}"]`) && langSelect.value !== autoLang) {
            langSelect.value = autoLang;
            changeSopLanguage();
        }

        // Nhóm đi Lào (Miễn visa Lào: Nga, Belarus, Hàn Quốc, Nhật Bản, Luxembourg, và 12 nước ASEAN)
        const laosKws = [
            'nga', 'russia', 'han quoc', 'korea', 'belarus', 'japan', 'nhat', 'luxembourg',
            'malaysia', 'asean', 'thailand', 'thai lan', 'singapore', 'philippines', 'indonesia',
            'myanmar', 'cambodia', 'campuchia', 'laos', 'lao', 'brunei', 'timor', 'vietnam', 'viet nam',
            '러시아', '벨라루스', '한국', '대한민국', '일본', '룩셈부르크', '태국', '싱가포르',
            '말레이시아', '인도네시아', '필리핀', '미얀마', '캄보디아', '라오스', '브루나이', '동티모르', '베트남'
        ];
        let matchesLaos = false;
        laosKws.forEach(kw => {
            if (natNorm.includes(kw)) matchesLaos = true;
        });
        
        if (matchesLaos) {
            if (isArabicUI) {
                route = 'نها ترانغ ↔ لاوس (معبر بو إي الحدودي)';
            } else if (isFrenchUI) {
                route = 'Nha Trang ↔ LAOS (Frontière de Bo Y)';
            } else if (isKoreanUI) {
                route = '나트랑 ↔ 라오스 (보이 국경 Bờ Y)';
            } else if (isEnglishUI) {
                route = 'Nha Trang ↔ LAOS (Bo Y Border)';
            } else {
                route = 'Nha Trang ↔ LÀO (Cửa khẩu Bờ Y)';
            }
        } else {
            if (isArabicUI) {
                route = 'نها ترانغ ↔ كمبوديا (معبر موk باي الحدودي)';
            } else if (isFrenchUI) {
                route = 'Nha Trang ↔ CAMBODGE (Frontière de Moc Bai)';
            } else if (isKoreanUI) {
                route = '나트랑 ↔ 캄보디아 (목바이 국경 Mộc Bài)';
            } else if (isEnglishUI) {
                route = 'Nha Trang ↔ CAMBODIA (Moc Bai Border)';
            } else {
                route = 'Nha Trang ↔ CAMPUCHIA (Cửa khẩu Mộc Bài)';
            }
        }
        
        // Nhóm phụ phí quốc tịch khó
        const difficult850 = ['ai cap', 'egypt', 'algeria', 'tunisia', 'tunusia', 'sri lanka', 'srilanka', 'mauritius', '이집트', '알제리', '튀니지', '스리랑카', '모리셔스'];
        const difficult650 = ['tho nhi ky', 'turkey', 'turkiye', 'morocco', 'morroco', 'ma roc', 'uae', 'cac tieu vuong quoc arab thong nhat', '터키', '튀르키예', '모로코', '아랍에미리트'];
        
        difficult850.forEach(kw => {
            if (natNorm.includes(kw)) {
                isDifficultNation = true;
                difficultNationType = '850k';
            }
        });
        
        difficult650.forEach(kw => {
            if (natNorm.includes(kw)) {
                isDifficultNation = true;
                difficultNationType = '650k';
            }
        });
    } else {
        if (isArabicUI) {
            route = 'يرجى إدخال الجنسية';
        } else if (isFrenchUI) {
            route = 'Veuillez saisir la nationalité';
        } else if (isKoreanUI) {
            route = '국적을 입력해 주세요';
        } else if (isEnglishUI) {
            route = 'Please enter nationality';
        } else {
            route = 'Vui lòng nhập quốc tịch';
        }
    }

    // Kiểm tra và tự động đổi gói Free Visa nếu quốc tịch không được miễn thị thực vào VN
    const isExemptVN = isVietnamVisaExempt(nationalityRaw);
    const visaWarningEl = document.getElementById('ops-visa-warning');
    
    if (!isExemptVN && nationalityRaw) {
        const visaSelect = document.getElementById('ops-visa-type');
        if (visaType === 'visarun-laos-45d') {
            visaSelect.value = 'visarun-laos-90d';
        } else if (visaType === 'visarun-cambodia-45d') {
            visaSelect.value = 'visarun-cambodia-90d';
        }
        if (visaWarningEl) {
            let warnMsg = "⚠️ Quốc tịch này không được miễn thị thực VN, không thể chọn gói 45 ngày.";
            if (isArabicUI) {
                warnMsg = "⚠️ هذه الجنسية غير معفاة من تأشيرة فيتنام، لا يمكن اختيار إعفاء 45 يومًا.";
            } else if (isFrenchUI) {
                warnMsg = "⚠️ Cette nationalité n'est pas exemptée de visa pour le VN, le forfait de 45 jours n'est pas disponible.";
            } else if (isKoreanUI) {
                warnMsg = "⚠️ 해당 국적은 베트남 45일 무비자 면제 대상이 아니므로 90일 E-비자 패키지로 자동 변경되었습니다.";
            } else if (isEnglishUI) {
                warnMsg = "⚠️ This nationality is not visa-exempt for 45 days in Vietnam. Switched to 90-Day E-Visa package.";
            }
            visaWarningEl.textContent = warnMsg;
            visaWarningEl.style.display = 'block';
        }
    } else {
        if (visaWarningEl) visaWarningEl.style.display = 'none';
    }

    // Lấy lại giá trị visaType sau khi đã tự động điều chỉnh ở trên
    const finalVisaType = document.getElementById('ops-visa-type').value;

    // 2. Tính toán Giá nền theo đúng 4 bảng giá Website (/english, /korean, /russian, /arabic)
    const isLaos = route.includes('LÀO') || route.includes('LAOS') || route.includes('لاوس') || route.includes('라오스');
    const isCIS = isCISGroup(nationalityRaw);
    const natNormLower = nationalityRaw ? removeVietnameseTones(nationalityRaw).toLowerCase() : '';
    const isArabNat = ['arab', 'saudi', 'uae', 'emirates', 'egypt', 'ai cap', 'qatar', 'kuwait', 'oman', 'bahrain', 'jordan', 'iraq', 'morocco', 'ma roc', 'algeria', 'tunisia', 'tunusia', '아랍', '사우디', '이집트', '카타르', '쿠웨이트', '오만', '바레인', '요르단', '이라크', '모로코', '알제리', '튀니지', '아랍에미리트'].some(k => natNormLower.includes(k));
    const tierSelect = document.getElementById('ops-market-tier');
    const selectedTier = tierSelect ? tierSelect.value : 'auto';
    const marketTier = selectedTier === 'auto' ? (isArabNat ? 'ar' : (isCIS ? 'ru' : 'en_kr')) : selectedTier;
    const isArabicTier = marketTier === 'ar';
    const isRussianTier = marketTier === 'ru';
    
    let adultPrice = 0;
    let childPrice = 0;

    if (finalVisaType.startsWith('visarun-')) {
        const isExempt = finalVisaType.endsWith('-45d');
        const isDaNang = city === 'Da Nang';
        let standardAdultPackPrice = 4000000;
        if (isExempt) {
            standardAdultPackPrice = isDaNang ? (isLoyalty ? 850000 : 950000) : (isLoyalty ? 1300000 : 1400000);
        } else if (isDaNang) {
            standardAdultPackPrice = isLoyalty ? 3550000 : (isArabicTier ? 5300000 : 3800000);
        } else if (isArabicTier) {
            standardAdultPackPrice = isLoyalty ? 3550000 : (isLaos ? 5500000 : 6500000);
        } else if (isRussianTier) {
            standardAdultPackPrice = isLoyalty ? 3000000 : (isLaos ? 3400000 : 4400000);
        } else {
            standardAdultPackPrice = isLoyalty ? 3550000 : (isLaos ? 4000000 : 5000000);
        }
        const busTicketPrice = isDaNang ? (isLoyalty ? 850000 : 950000) : (isLoyalty ? 1300000 : 1400000);
        
        // Adult Price calculation
        if (transport === 'no') {
            if (isExempt) {
                adultPrice = 0;
            } else {
                adultPrice = isRussianTier ? 2000000 : Math.max(0, standardAdultPackPrice - busTicketPrice);
            }
        } else {
            adultPrice = standardAdultPackPrice;
        }

        // Child under 9 Price calculation (bus ticket is free 0 VND, E-visa portion only)
        if (isExempt) {
            childPrice = 0;
        } else {
            childPrice = isLoyalty ? 1480000 : (isArabicTier ? 2980000 : 1480000);
        }
        
        basePrice = (adults * adultPrice) + (children * childPrice);
    } else {
        // E-Visa khẩn cấp / tiêu chuẩn theo từng thị trường Website
        const pricingTableEnKr = {
            'ev-1h': { standard: 4600000, loyalty: 3300000 },
            'ev-2h': { standard: 3400000, loyalty: 2900000 },
            'ev-3h': { standard: 3000000, loyalty: 2500000 },
            'ev-4h': { standard: 2600000, loyalty: 1600000 },
            'ev-8h': { standard: 2900000, loyalty: 1900000 },
            'ev-1d': { standard: 2200000, loyalty: 1500000 },
            'ev-2d': { standard: 2150000, loyalty: 1450000 },
            'ev-std': { standard: 1810000, loyalty: 1110000 }
        };
        const pricingTableRu = {
            'ev-1h': { standard: 4600000, loyalty: 3300000 },
            'ev-2h': { standard: 3400000, loyalty: 2900000 },
            'ev-3h': { standard: 3000000, loyalty: 2500000 },
            'ev-4h': { standard: 2000000, loyalty: 1600000 },
            'ev-8h': { standard: 2200000, loyalty: 1800000 },
            'ev-1d': { standard: 1810000, loyalty: 1500000 },
            'ev-2d': { standard: 1760000, loyalty: 1450000 },
            'ev-std': { standard: 1610000, loyalty: 1110000 }
        };
        const table = isRussianTier ? pricingTableRu : pricingTableEnKr;
        const p = table[finalVisaType] || table['ev-std'];
        let evPrice = isLoyalty ? p.loyalty : p.standard;
        if (!isLoyalty && isArabicTier) {
            evPrice += 1500000;
        }
        basePrice = (adults + children) * evPrice;
    }

    // 3. Tính toán Phụ phí (Nhân với tổng số lượng khách)
    const totalPax = adults + children;
    if (isDifficultNation) {
        surchargeNation = (difficultNationType === '850k' ? 850000 : 650000) * totalPax;
    }
    
    // Nếu chọn Multi entry và dịch vụ hỗ trợ multi (không phải 45D exemption)
    const isExemption = finalVisaType.endsWith('-45d');
    if (entryType === 'multi' && !isExemption) {
        surchargeMulti = 1000000 * totalPax;
    } else {
        if (isExemption && entryType === 'multi') {
            document.getElementById('ops-entry-type').value = 'single';
        }
    }
    
    if (fasttrack !== 'none') {
        let ftPrice = 1855000; // $70 (CXR, DAD, PQC, VDO, HPH, HUI, VII, DLI, VCA)
        if (fasttrack === 'SGN' || fasttrack === 'HAN') {
            ftPrice = isLoyalty ? 675000 : 1200000;
        } else if (fasttrack === 'LAO_BORDER') {
            ftPrice = 300000;
        } else if (isLoyalty) {
            ftPrice = 540000;
        }
        surchargeFasttrack = ftPrice * totalPax;
    }

    total = basePrice + surchargeNation + surchargeMulti + surchargeFasttrack;
    const vatAmount = isVatInvoice ? Math.round(total * 0.08) : 0;
    total += vatAmount;

    // 4. Tính toán ngày đi (Hạn visa - 1 ngày)
    let departureDateStr = uiText('Đang chờ nhập ngày...', 'Waiting for expiry date...', '만료일 입력 대기 중...');
    let formattedDepDate = '';
    const dateWarningEl = document.getElementById('ops-date-warning');

    if (expiryVal) {
        const expiryDate = new Date(expiryVal);
        const departureDate = new Date(expiryDate);
        departureDate.setDate(expiryDate.getDate() - 1);
        
        const dd = String(departureDate.getDate()).padStart(2, '0');
        const mm = String(departureDate.getMonth() + 1).padStart(2, '0');
        const yyyy = departureDate.getFullYear();
        formattedDepDate = `${dd}/${mm}/${yyyy}`;
        
        const depDayOfWeek = departureDate.getDay();
        const weekdays = isKoreanUI
            ? ['일요일', '월요일', '화요일', '수요일', '목요일', '금요일', '토요일']
            : (isEnglishUI
                ? ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
                : ['Chủ Nhật', 'Thứ 2', 'Thứ 3', 'Thứ 4', 'Thứ 5', 'Thứ 6', 'Thứ 7']);
        departureDateStr = `${formattedDepDate} (${weekdays[depDayOfWeek]})`;
        
        if (!isLaos && nationalityRaw && (depDayOfWeek !== 0 && depDayOfWeek !== 2 && depDayOfWeek !== 4)) {
            if (dateWarningEl) {
                dateWarningEl.textContent = uiText(
                    "⚠️ Xe đi Campuchia chỉ khởi hành vào Thứ 3, Thứ 5, Chủ Nhật.",
                    "⚠️ Cambodia (Moc Bai) bus only departs on Tuesday, Thursday, and Sunday at 21:30.",
                    "⚠️ 캄보디아(목바이) 버스는 매주 화요일, 목요일, 일요일 21:30에만 출발합니다."
                );
                dateWarningEl.style.display = 'block';
            }
        } else if ((finalVisaType === 'ev-4h' || finalVisaType === 'ev-8h') && (depDayOfWeek === 0 || depDayOfWeek === 6)) {
            if (dateWarningEl) {
                dateWarningEl.textContent = uiText(
                    "⚠️ E-Visa 4–8h không xử lý cuối tuần (T7/CN) & ngày lễ. Hoàn 100% nếu trễ hạn GMT+7.",
                    "⚠️ 4–8h urgent E-Visa is unavailable on Sat/Sun & public holidays. 100% refund if missed GMT+7 deadline.",
                    "⚠️ 4~8시간 긴급 E-비자는 주말(토/일) 및 공휴일에 처리되지 않습니다. GMT+7 약속 시간 지연 시 100% 환불."
                );
                dateWarningEl.style.display = 'block';
            }
        } else {
            if (dateWarningEl) dateWarningEl.style.display = 'none';
        }
    } else if (finalVisaType === 'ev-4h' || finalVisaType === 'ev-8h') {
        const todayDow = new Date().getDay();
        if ((todayDow === 0 || todayDow === 6) && dateWarningEl) {
            dateWarningEl.textContent = uiText(
                "⚠️ Hôm nay là cuối tuần (T7/CN): gói 4–8h tạm nghỉ cuối tuần, hãy báo khách liên hệ WhatsApp/Telegram nếu khẩn.",
                "⚠️ Weekend (Sat/Sun): 4–8h packages are paused — instruct clients to contact WhatsApp/Telegram for urgent cases.",
                "⚠️ 오늘은 주말(토/일)입니다: 4~8시간 상품이 중단되므로 초긴급 고객은 WhatsApp/Telegram으로 안내하세요."
            );
            dateWarningEl.style.display = 'block';
        } else if (dateWarningEl) {
            dateWarningEl.style.display = 'none';
        }
    } else if (dateWarningEl) {
        dateWarningEl.style.display = 'none';
    }

    // 5. Tính toán E-visa Khẩn Cấp dựa trên thời gian có dấu xuất cảnh
    const emergencyBox = document.getElementById('ops-emergency-box');
    const urgentPackageRow = document.getElementById('calc-urgent-package-row');
    const urgentPackageNameEl = document.getElementById('calc-urgent-package-name');
    const emergencyWarningEl = document.getElementById('ops-emergency-warning');

    if (finalVisaType.startsWith('ev-') && finalVisaType !== 'ev-std' && finalVisaType !== 'ev-2d' && finalVisaType !== 'ev-1d') {
        if (emergencyBox) emergencyBox.style.display = 'block';
        if (urgentPackageRow) urgentPackageRow.style.display = 'flex';
        
        const stampTimeStr = document.getElementById('ops-stamp-time').value;
        const releaseTimeStr = document.getElementById('ops-release-time').value;
        
        const [stampH, stampM] = stampTimeStr.split(':').map(Number);
        const stampMinutes = stampH * 60 + stampM;
        
        let recommendedPackage = 'ev-std';
        let recommendedName = uiText('Không khả dụng gói khẩn cấp cùng ngày', 'Same-day urgent package unavailable', '당일 긴급 처리 불가');
        let warnMsg = '';

        if (releaseTimeStr === '11:30') {
            if (stampMinutes > 11 * 60) {
                warnMsg = uiText(
                    "⚠️ Thời điểm nộp/dấu xuất cảnh sau 11:00 sáng. Vui lòng chuyển sang khung giờ chiều 17:30.",
                    "⚠️ Exit stamp after 11:00 AM. Please switch to the afternoon release slot (17:30).",
                    "⚠️ 출국 스탬프가 오전 11:00 이후입니다. 오후 발급 시간대(17:30)로 변경해 주세요."
                );
                recommendedName = "N/A";
            } else {
                if (stampMinutes <= 8 * 60 + 30) {
                    recommendedPackage = 'ev-4h';
                    recommendedName = uiText("Gói khẩn cấp 4 tiếng (Dấu xuất cảnh trễ nhất 8:30)", "4-Hour Urgent (Stamp before 8:30 AM)", "4시간 긴급 (08:30 이전 스탬프)");
                } else if (stampMinutes <= 9 * 60) {
                    recommendedPackage = 'ev-3h';
                    recommendedName = uiText("Gói khẩn cấp 3 tiếng (Nhận dấu trước 9:00)", "3-Hour Urgent (Stamp before 9:00 AM)", "3시간 긴급 (09:00 이전 스탬프)");
                } else if (stampMinutes <= 10 * 60) {
                    recommendedPackage = 'ev-2h';
                    recommendedName = uiText("Gói khẩn cấp 2 tiếng (Nhận dấu trước 10:00)", "2-Hour Urgent (Stamp before 10:00 AM)", "2시간 긴급 (10:00 이전 스탬프)");
                } else if (stampMinutes <= 11 * 60) {
                    recommendedPackage = 'ev-1h';
                    recommendedName = uiText("Gói khẩn cấp 1 tiếng (Nhận dấu trước 11:00)", "1-Hour Urgent (Stamp before 11:00 AM)", "1시간 긴급 (11:00 이전 스탬프)");
                }
            }
        } else {
            // Chiều 17:30
            if (stampMinutes > 16 * 60 + 30) {
                warnMsg = uiText(
                    "⚠️ Nộp/dấu xuất cảnh sau 16:30. Không thể nhận kết quả trong ngày, vui lòng chuyển sang ngày hôm sau.",
                    "⚠️ Exit stamp after 16:30. Cannot release same-day, please move to the next working day.",
                    "⚠️ 16:30 이후 스탬프는 당일 발급이 불가합니다. 다음 영업일로 안내해 주세요."
                );
                recommendedName = "N/A";
            } else {
                if (stampMinutes <= 14 * 60) {
                    recommendedPackage = 'ev-4h';
                    recommendedName = uiText("Gói khẩn cấp 4 tiếng (Dấu xuất cảnh trễ nhất 14:00)", "4-Hour Urgent (Stamp before 14:00)", "4시간 긴급 (14:00 이전 스탬프)");
                } else if (stampMinutes <= 15 * 60) {
                    recommendedPackage = 'ev-2h';
                    recommendedName = uiText("Gói khẩn cấp 2 tiếng hoặc 3 tiếng (Dấu trước 15:00)", "2-Hour or 3-Hour Urgent (Stamp before 15:00)", "2~3시간 긴급 (15:00 이전 스탬프)");
                } else if (stampMinutes <= 16 * 60 + 30) {
                    recommendedPackage = 'ev-1h';
                    recommendedName = uiText("Gói khẩn cấp 1 tiếng (Dấu trước 16:30)", "1-Hour Urgent (Stamp before 16:30)", "1시간 긴급 (16:30 이전 스탬프)");
                }
            }
        }

        if (urgentPackageNameEl) urgentPackageNameEl.textContent = recommendedName;
        if (emergencyWarningEl) {
            if (warnMsg) {
                emergencyWarningEl.textContent = warnMsg;
                emergencyWarningEl.style.display = 'block';
            } else {
                emergencyWarningEl.style.display = 'none';
            }
        }
    } else {
        if (emergencyBox) emergencyBox.style.display = 'none';
        if (urgentPackageRow) urgentPackageRow.style.display = 'none';
    }

    if (isUrgent24h) {
        if (emergencyWarningEl) {
            emergencyWarningEl.textContent = uiText(
                "⚠️ Đăng ký khẩn cấp trước 24 tiếng. Cần thỏa thuận lại mức giá và điều khoản!",
                "⚠️ Last-minute <24h booking — confirm surcharge and availability with operations first!",
                "⚠️ 출발 24시간 이내 긴급 예약입니다. 운영팀과 요금 및 좌석 가능 여부를 먼저 확인하세요!"
            );
            emergencyWarningEl.style.display = 'block';
        }
    }

    // 5. Cập nhật giao diện Kết quả
    const numLocale = isKoreanUI ? 'ko-KR' : 'vi-VN';
    document.getElementById('calc-route').textContent = route;
    document.getElementById('calc-departure').textContent = departureDateStr;
    document.getElementById('calc-surcharge-nation').textContent = surchargeNation.toLocaleString(numLocale) + ' VND';
    document.getElementById('calc-surcharge-multi').textContent = surchargeMulti.toLocaleString(numLocale) + ' VND';
    document.getElementById('calc-surcharge-fasttrack').textContent = surchargeFasttrack.toLocaleString(numLocale) + ' VND';
    const vatDispEl = document.getElementById('calc-vat-8');
    if (vatDispEl) vatDispEl.textContent = vatAmount.toLocaleString(numLocale) + ' VND';
    const payAccEl = document.getElementById('calc-payment-account');
    if (payAccEl) {
        payAccEl.textContent = isVatInvoice
            ? 'VCB 법인 1056275448 (BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED) · +8% VAT'
            : 'BIDV 개인 8836142054 (LY VIET HOANG) · 웹사이트 정가';
    }
    document.getElementById('calc-total').textContent = total.toLocaleString(numLocale) + ' VND';

    // 6. Tạo lệnh Command Copy Telegram/WhatsApp
    const depDateShort = formattedDepDate ? formattedDepDate.substring(0, 5) : uiText('[Ngày/Tháng]', '[DD/MM]', '[일/월]');
    
    // Command 1: Lệnh đăng ký Bus General
    const visaCode = finalVisaType.includes('45d') ? '45D' : '90D';
    const destCode = isLaos ? 'Laos' : 'Cambodia';
    const paxDetails = isKoreanUI
        ? (children > 0 ? `성인 ${adults}명 + 어린이 ${children}명` : `${adults}명`)
        : (children > 0 ? `${adults}L+${children}TE` : `${adults} khách`);
    document.getElementById('cmd-bus-booking').textContent = `Scheme ${depDateShort} - ${visaCode} ${destCode} x ${paxDetails}`;

    // Command 2: Lệnh khóa ghế
    const seatLockCmd = isKoreanUI
        ? `${depDateShort} - ${visaCode} ${destCode}
고객명: ${custName || '[고객 성함]'} · 성인 ${adults}석${children > 0 ? ` (만 9세 미만 어린이 ${children}명 보호자 동반)` : ''}
희망 좌석: [운영팀 좌석 배치도 확인 후 선택]
탑승 장소: [예: 40 Hòn Chồng 나트랑]
상담 채널: KakaoTalk / WhatsApp
결제 상태: 입금 대기 (출발 당일 14:00 전까지 결제 필수)${isVatInvoice ? '\n세금계산서: 발행 요청 (+8% VAT · VCB 법인)' : ''}`
        : `${depDateShort} - ${visaCode} ${destCode}
${custName} x ${adults} ghế ${children > 0 ? `(+ ${children} trẻ em nằm chung cabin)` : ''}
Số ghế: [Đợi nhà xe cập nhật sơ đồ]
Điểm đón: [Chọn ví dụ: 40 Hòn Chồng Nha Trang]
Nguồn: Zalo/WhatsApp
Trạng thái: Unpaid (Cần thanh toán trước 14:00 ngày đi)`;
    document.getElementById('cmd-seat-lock').textContent = seatLockCmd;

    // Command 3: Chi tiết nộp EV WhatsApp
    const entryBorder = isLaos ? 'Bờ Y' : 'Mộc Bài';
    const evType = (entryType === 'multi') ? 'MULTI' : 'SINGLE';
    const evApplyCmd = isKoreanUI
        ? `${evType}
90일 E-비자 x 총 ${totalPax}명${children > 0 ? ` (성인 ${adults}명, 어린이 ${children}명)` : ''}
${depDateShort} - 08:00 출국 ${entryBorder}
${depDateShort} - 11:30 재입국 ${entryBorder}
E-비자 효력 시작일: ${depDateShort}`
        : `${evType}
E-VISA 90 ngày x ${totalPax} khách ${children > 0 ? `(${adults} người lớn, ${children} trẻ em)` : ''}
${depDateShort} - 8:00 exit ${entryBorder}
${depDateShort} - 11:30 enter ${entryBorder}
EFFECTIVE DATE EV: ${depDateShort}`;
    document.getElementById('cmd-ev-apply').textContent = evApplyCmd;
}

function onVisaTypeChange() {
    calculateOps();
}

// 7. Cấu hình cẩm nang đa ngôn ngữ (Cập nhật dữ liệu từ Google Sheet)
const greetingTemplates = {
    vi: {
        greet: `Welcome to Easy Trip & Visa Co. Ltd, the only legitimate visarun service in Vietnam.
Business registration number: 4202015912.
Please tell us: your nationality, the city you are currently staying in Vietnam, and your visa expiry date!
* Nhằm cung cấp trải nghiệm dịch vụ tốt nhất xin quý khách hãy cho chúng tôi biết dịch vụ mà bạn muốn sử dụng: Free visa 45 hay E-visa 90 ngày (Áp dụng cho khách hàng đến từ các quốc gia được miễn thị thực Việt Nam).`,
        route: `🚌 Lựa chọn lộ trình phù hợp dựa vào quốc tịch:

👉 TUYẾN LÀO (Cửa khẩu Bờ Y): Dành cho các quốc tịch được miễn visa Lào (Nga, Hàn Quốc, Belarus, Malaysia, Czech, ASEAN...).
- Free Visa 45 ngày Lào: Vé xe buýt khởi hành hàng ngày lúc 21:30 tại 40 Hòn Chồng (https://maps.app.goo.gl/XCinCHmvwBAT5x7Q7). Giá: 1.400.000 VND.
- E-Visa 90 ngày Lào: Xe chạy tối Thứ 3, Thứ 5, Chủ Nhật hàng tuần lúc 21:30. Giá người Nga: Khách Mới 3.400.000 VND (Single) / 4.400.000 VND (Multi) | Khách Cũ 3.000.000 VND (Single) / 4.000.000 VND (Multi).

👉 TUYẾN CAMPUCHIA (Cửa khẩu Mộc Bài): Dành cho các quốc tịch còn lại (Mỹ, Anh, Úc, Canada, Ukraine, Kyrgyz, Brazil...).
- Vé xe buýt (45 ngày hoặc 90 ngày) khởi hành tối Thứ 3, Thứ 5, Chủ Nhật hàng tuần lúc 21:30 tại 40 Hòn Chồng (Bản đồ: https://maps.app.goo.gl/AUkyctD6mwBtkiBF7).
- Giá xe buýt đi Campuchia 45 ngày: 1.400.000 VND.
- Giá xe buýt + E-visa Việt Nam 90 ngày: 4.000.000 VND.`,
        danang: `🚌 LỘ TRÌNH ĐÀ NẴNG - LAO BẢO (E-Visa 90 Phút):
1. Khởi hành: Có mặt trước 15-30 phút. Đón lúc 5:45 sáng tại Bến xe trung tâm Đà Nẵng (Định vị: https://maps.app.goo.gl/ioAj2jBXYm31yC7s5).
2. Có mặt tại cửa khẩu Lao Bảo lúc 10:30 sáng cùng ngày.
3. Phí đóng dấu: Quý khách chuẩn bị 200.000 VND tiền mặt gửi cho Hanie (nhân viên hỗ trợ của chúng tôi tại cửa khẩu).
4. Nhận visa điện tử trong vòng 90 phút (dự kiến hoàn tất trước 12:15 trưa).
5. Trở về Đà Nẵng lúc 18:00 chiều.
💰 Chi phí trọn gói:
- 3.550.000 VND (Đăng ký trước ngày khởi hành ít nhất 03 ngày).
- 3.800.000 VND (Hồ sơ xử lý khẩn cấp).`
    },
    en: {
        greet: `Welcome to Easy Trip & Visa Co. Ltd, the only legitimate visarun service in Vietnam.
Business registration number: 4202015912.
Please tell us: your nationality, the city you are currently staying in Vietnam, and your visa expiry date!
* To provide you with the best service, please tell us which service you want to use: Free visa 45 days or E-visa 90 days (Applicable to countries exempt from Vietnam visa).`,
        route: `🚌 Recommended Route Options:

👉 LAOS ROUTE (Bo Y border): Recommended for nationalities exempt from Laos visa (Russia, South Korea, Belarus, Malaysia, Czech Republic, ASEAN...).
- Free Visa 45 days Laos: Bus departs daily at 9:30 PM from 40 Hon Chong (https://maps.app.goo.gl/XCinCHmvwBAT5x7Q7). Cost: 1,400,000 VND.
- E-Visa 90 days Laos: Bus departs Tue, Thu, Sun at 9:30 PM. Cost: 3,400,000 VND.

👉 CAMBODIA ROUTE (Moc Bai border): Recommended for other nationalities (USA, UK, Australia, Canada, Ukraine, Brazil...).
- Bus departs Tue, Thu, Sun at 9:30 PM from 40 Hon Chong (Map: https://maps.app.goo.gl/AUkyctD6mwBtkiBF7).
- Cambodia 45 days cost: 1,400,000 VND (excl. Cambodia visa fee).
- Cambodia 90 days E-visa package: 4,000,000 VND (includes bus round trip + urgent 4h Vietnam E-visa).`,
        danang: `🚌 DA NANG - LAO BAO BORDER RUN (90-Minute E-Visa):
1. Departure: Be present 15-30 mins early. Pickup at 5:45 AM at Da Nang Central Bus Station (https://maps.app.goo.gl/ioAj2jBXYm31yC7s5).
2. Arrival at Lao Bao Border around 10:30 AM on the same day.
3. Stamping fee: Prepare 200,000 VND cash to give to Hanie (our checkpoint support staff).
4. E-visa processed within 90 minutes (completed by 12:15 PM).
5. Arrival back in Da Nang at 6:00 PM.
💰 Cost:
- 3,550,000 VND (registered at least 3 days in advance).
- 3,800,000 VND (urgent same-day processing).`
    },
    my: {
        greet: `Easy Trip & Visa Co. Ltd မှ ကြိုဆိုပါတယ်! ဗီယက်နမ်ရှိ တရားဝင် ဗီဇာရန်း (Visa Run) ဝန်ဆောင်မှု ဖြစ်ပါသည်။
လုပ်ငန်းမှတ်ပုံတင်အမှတ် - 4202015912
ကျေးဇူးပြု၍ လူကြီးမင်း၏ နိုင်ငံသား၊ ဗီယက်နမ်တွင် လက်ရှိနေထိုင်သည့်မြို့ နှင့် လက်ရှိ ဗီဇာသက်တမ်းကုန်ဆုံးရက် တို့ကို ပြောပြပေးပါ။
* မြန်မာနိုင်ငံသားဖြစ်ပါက ဗီယက်နမ်သို့ ၁၄ ရက်သာ ဗီဇာကင်းလွတ်ခွင့်ရရှိပြီး ရက် ၉၀ နေထိုင်ရန်အတွက် E-Visa 90 Days ပြုလုပ်ရန် အကြံပြုအပ်ပါသည်။`,
        route: `🚌 နိုင်ငံသားအလိုက် ရွေးချယ်သင့်သော လမ်းကြောင်းများ -

👉 လာအိုလမ်းကြောင်း (Bờ Y နယ်စပ်ဂိတ်) - လာအိုဗီဇာကင်းလွတ်ခွင့်ရ နိုင်ငံသားများ (ရုရှား၊ ကိုရီးယား၊ ဘီလာရုစ်၊ မြန်မာ နှင့် ASEAN ၁၂ နိုင်ငံ...) အတွက်ဖြစ်သည်။
- Nha Trang ⇄ Bờ Y (နေ့စဉ် ည ၂၁:၃၀ တွင် 40 Hon Chong မှ ထွက်ခွာ): ရက်တို Visa-Free ဘတ်စ်ကားခ 1,400,000 VND | ရက် ၉၀ Single E-Visa + ဘတ်စ်ကား 4,000,000 VND (ရုရှား/CIS 3,400,000 VND)။

👉 ကမ္ဘောဒီးယားလမ်းကြောင်း (Mộc Bài နယ်စပ်ဂိတ်) - အခြားနိုင်ငံသားအားလုံး (အမေရိကန်၊ ဥရောပ၊ ကာဇက်စတန်၊ ယူကရိန်း...) အတွက်ဖြစ်သည်။
- အင်္ဂါ၊ ကြာသပတေး၊ တနင်္ဂနွေ ည ၂၁:၃၀ တွင် 40 Hon Chong မှ ထွက်ခွာသည်။
- နိုင်ငံတကာ (/english): 45D 1,400,000 VND | Bus+90D EV 4,000,000 VND (+1M Cam) | Single+Cam 5,000,000 VND | Multi+Cam 6,000,000 VND။`,
        danang: `🚌 ဒါနန်း - လာအို (Lao Bảo နယ်စပ်ဂိတ်) E-Visa ၉၀ မိနစ် လမ်းကြောင်း -
1. ထွက်ခွာချိန် - ၁၅-၃၀ မိနစ်စော၍ နံနက် ၀၅:၃၀ တွင် Da Nang Central Bus Station ၌ စောင့်ဆိုင်းပါ။
2. နေ့လယ်ပိုင်း Lao Bảo နယ်စပ်ဂိတ်သို့ ရောက်ရှိမည် (E-visa ၉၀ မိနစ်အတွင်း ရရှိမည်)။
3. စုစုပေါင်း ကုန်ကျစရိတ် - 3,800,000 VND (၃ ရက်ကြိုတင်စာရင်းသွင်းပါက 3,550,000 VND) | 45D Visa-Free ဘတ်စ် 950,000 VND။`
    },
    kr: {
        greet: `안녕하세요! 베트남 정식 비자런 전문 여행사 Easy Trip & Visa Co. Ltd입니다. (사업자등록번호: 4202015912)
고객님께 가장 정확한 일정과 노선, 요금을 안내해 드리기 위해 아래 사항을 확인 부탁드립니다.

1. 국적 (여권 기준)
2. 현재 비자 만료일
3. 현재 체류 중인 도시 (나트랑 / 다낭 / 호치민 / 하노이)
4. 희망 서비스 (45일 무비자 연장 또는 90일 E-비자 단수/복수)
5. 연락처 (카카오톡 / WhatsApp / 전화번호)
6. 이전에 저희 Easy Trip & Visa 서비스를 이용해 보신 적이 있으신가요?
7. 세금계산서(VAT 인보이스) 발행이 필요하신가요?`,
        route: `🚌 국적별 추천 비자런 노선 안내 (공식 정가: https://www.babysittervietnam.com/visa/ko/)

▶ 라오스 노선 (보이 국경 Bờ Y) — 한국·일본·러시아·벨라루스·룩셈부르크·ASEAN 12개국 전용
- 45일 무비자 버스 왕복: 1,400,000 VND
  (매일 21:15 04 Trần Phú / 21:30 40 Hòn Chồng 출발 → 익일 09:30 귀환)
- 90일 E-비자 + 버스 패키지: 4,000,000 VND
  (매주 화·목·일 21:30 출발 → 익일 13:00 귀환 / 보이 국경은 모바일 PDF 제시 가능)

▶ 캄보디아 노선 (목바이 국경 Mộc Bài) — 그 외 모든 국적 (매주 화·목·일 21:30 출발)
- 45일 무비자 버스: 1,400,000 VND
- 버스 + 90일 단수 E-비자: 4,000,000 VND
  (캄보디아 비자 포함 올인클루시브: 단수 5,000,000 VND / 복수 6,000,000 VND)

※ 세금계산서 발행을 요청하시는 경우 상기 판매 금액에 부가세 8%(VAT)가 별도 가산됩니다.`,
        danang: `🚌 다낭 ↔ 라오바오(라오스) 90분 E-비자 당일 왕복 안내
1. 출발: 오전 05:30 다낭 중앙 버스터미널 집결 (출발 15~30분 전 도착 권장)
2. 오전 09:00경 라오바오 국경 도착 및 출국 수속 → 11:30~13:30 E-비자 발급 (현장 직원 Hanie 지원)
3. 오후 18:30경 다낭 복귀 도착

💰 공식 요금:
- 45일 무비자 버스: 950,000 VND (월~토 운행)
- 90일 E-비자 패키지: 3,800,000 VND (3일 전 사전 예약 시 3,550,000 VND, 라오스 비자 비용 별도)`
    }
};

const reqDocsTemplates = {
    vi: `📷 HƯỚNG DẪN CUNG CẤP HỒ SƠ LÀM E-VISA:
Xin quý khách vui lòng gửi cho chúng tôi:
1. Ảnh chụp trang thông tin hộ chiếu (Passport Bio Page).
2. Ảnh chân dung (ảnh chụp khuôn mặt để lộ rõ trán, mắt nhìn thẳng, không đeo kính).
🚨 Yêu cầu ảnh chụp hộ chiếu: Chụp vuông góc đủ 4 góc, rõ nét các ký tự, không bị lóa sáng và không có ngón tay xuất hiện trong ảnh.
* Đối với khách đi visarun hoặc bay đi Thái Lan/Malaysia trong ngày: Bắt buộc chụp ảnh dấu xuất cảnh (Exit Stamp) gửi cho chúng tôi ngay khi qua hải quan Việt Nam để bắt đầu xử lý visa khẩn cấp.`,
    en: `📷 PORTRAIT AND PASSPORT PHOTO GUIDELINES:
Please send us the following documents:
1. Scanned or clear photograph of your passport's information page (Bio Page).
2. A recent portrait photo (showing your face, forehead, and ears clearly, looking straight, no glasses).
🚨 Photo requirements: Must show all 4 corners of the passport page, clearly readable text, no glare, and no fingers holding the passport.
* For visarun or fly-out customers: Please send us a photo of your exit stamp immediately after exiting Vietnam boundary to start the emergency processing.`,
    my: `📷 E-VISA လျှောက်ထားရန် လိုအပ်သော စာရွက်စာတမ်း ဓာတ်ပုံလမ်းညွှန် -
ကျေးဇူးပြု၍ အောက်ပါတို့ကို ပေးပို့ပါ -
1. နိုင်ငံကူးလက်မှတ် (Passport Bio Page) အချက်အလက်စာမျက်နှာ ဓာတ်ပုံ။
2. မျက်နှာပုံ (နဖူးနှင့် နားရွက် ရှင်းလင်းစွာမြင်ရပြီး မျက်မှန်မတပ်ထားသော ပုံ)။
🚨 ဓာတ်ပုံစည်းကမ်း - Passport ထောင့် ၄ ထောင့်လုံး ပါဝင်ရမည်၊ စာသားကြည်လင်ရမည်၊ အလင်းမပြန်ရပါ၊ လက်ချောင်းမပါရပါ (သက်တမ်း အနည်းဆုံး ၆ လ ကျန်ရမည်)။
* Visa Run / ပြည်ပထွက်ခွာ ဧည့်သည်များ - ဗီယက်နမ် လဝက မှ ထွက်ခွာတံဆိပ်တုံး (Exit Stamp) ရိုက်ပြီးသည်နှင့် နံနက် ၀၈:၀၀ မတိုင်မီ ဓာတ်ပုံချက်ချင်းပို့ပေးပါ။`,
    kr: `📷 E-비자 신청을 위한 여권 및 증명사진 촬영 가이드
정확한 비자 발급 심사를 위해 아래 두 가지 사진을 선명하게 촬영하여 전달해 주세요.

1. 여권 정보면 사진 (Passport Bio Page)
   - 여권 페이지 네 모서리가 모두 잘리지 않고 나와야 하며, 하단 2줄 영문/숫자 코드가 선명하게 보여야 합니다.
2. 정면 증명사진 (Portrait)
   - 밝은 단색 배경에서 정면을 바라보고 촬영해 주세요. (안경·모자 착용 금지, 이마와 양쪽 귀 노출 필수)

🚨 필수 유의사항:
- 빛 반사나 손가락 가림이 없어야 하며, 여권 잔여 유효기간이 최소 6개월 이상 남아 있어야 합니다.
- 비자런 고객님께서는 베트남 출국 심사 직후 익일 오전 08:00 이전까지 출국 스탬프 사진을 바로 보내주셔야 신속한 E-비자 접수가 진행됩니다.`
};

const busDispatchTemplates = {
    vi: `🚍 THÔNG TIN XE BUÝT DÀNH CHO KHÁCH HÀNG:
Kính chào quý khách, chúng tôi xin thông báo thông tin xe buýt cho hành trình của bạn:
- Biển số xe buýt (License Plate): [Nhân viên nhập biển số thực tế]
- Điểm đón (Pickup): 40 Hòn Chồng, Bắc Nha Trang, Khánh Hòa.
  (Xem bản đồ: https://maps.app.goo.gl/AUkyctD6mwBtkiBF7)
- Giờ xuất phát (Departure): 21:30 PM (Vui lòng có mặt trước 15-30 phút).
- Mật khẩu Wi-Fi trên xe (Bus Wi-Fi Password): **19002679**`,
    en: `🚍 DEPARTURE BUS INFORMATION:
Dear customer, here is the bus details for your upcoming visa run:
- License Plate: [Staff insert license plate]
- Pickup location: 40 Hon Chong, North Nha Trang, Khanh Hoa.
  (View map: https://maps.app.goo.gl/AUkyctD6mwBtkiBF7)
- Departure time: 21:30 PM (Please arrive 15-30 minutes early).
- Bus Wi-Fi Password: **19002679**`,
    my: `🚍 ဘတ်စ်ကား ထွက်ခွာမှု အချက်အလက်များ -
လေးစားအပ်သော ဧည့်သည်တော်ခင်ဗျာ၊ လူကြီးမင်း၏ ခရီးစဉ် ဘတ်စ်ကား အချက်အလက်များမှာ အောက်ပါအတိုင်းဖြစ်ပါသည် -
- ကားနံပါတ် (License Plate) - [ဝန်ထမ်းမှ ဖြည့်သွင်းရန်]
- ကြိုမည့်နေရာ (Pickup) - 40 Hòn Chồng, North Nha Trang (သို့) 04 Trần Phú
- ထွက်ခွာချိန် - ည ၂၁:၃၀ (၁၅-၃၀ မိနစ် ကြိုတင်ရောက်ရှိပါ)
- ဘတ်စ်ကား Wi-Fi စကားဝှက် - **19002679**`,
    kr: `🚍 출발 버스 탑승 안내 — Easy Trip & Visa (출발 당일 약 14:00 발송)
안녕하세요, 고객님. 오늘 탑승하실 버스 운행 정보를 안내해 드립니다.

- 차량 번호판: [운영팀에서 받은 실제 차량 번호 입력]
- 지정 좌석: [예: A3 / B10]
- 탑승 장소:
  • 04 Trần Phú (21:15 출발): https://maps.app.goo.gl/ew7bXTr79tZfu4FLA
  • 40 Hòn Chồng (21:30 출발): https://maps.app.goo.gl/AUkyctD6mwBtkiBF7
  ※ 다리 인근 정류장은 버스가 매우 짧게 정차하므로 반드시 위 정식 탑승 장소로 출발 15~30분 전까지 도착해 주세요.
- 기내 Wi-Fi 비밀번호: 19002679
- 필수 준비물: 여권 원본(유효기간 6개월 이상), 국경 현금 수수료(라오스 총 140,000 VND), 볼펜, 가벼운 겉옷

📸 [90일 E-비자 고객 필수 안내]
내일 오전 베트남 출국 심사 직후 오전 08:00 이전까지 여권 출국 스탬프 사진을 꼭 전송해 주시기 바랍니다.`
};

const paymentTemplates = {
    vi: `💰 THÔNG TIN THANH TOÁN EASY TRIP & VISA:
Quý khách có thể chọn thanh toán bằng chuyển khoản ngân hàng, USDT (crypto) hoặc tiền mặt VND/USD:

🏦 Ngân hàng: Vietcombank (VCB) Công ty (Khách xuất hóa đơn / VN đặt hộ, đúng giá niêm yết)
👤 Chủ tài khoản: BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED
🔢 Số tài khoản (VCB OneQR): QRPACQ1ZZZZ50600546
🔢 Số tài khoản thường: 1056275448 | 🌐 SWIFT: BFTVVNVX
---
🏦 Khách không xuất hóa đơn / có giảm giá: BIDV Cá nhân - STK \`8836142054\` (LY VIET HOANG)
🏦 Khách Nga chuyển công ty: Tài khoản VRB công ty
🪙 Crypto: Hỗ trợ thanh toán USDT

📍 Văn phòng Nha Trang: 21 Phan Vinh, Nha Trang (https://maps.app.goo.gl/hPNMWxUAmm4VcgWK9).

🚨 LƯU Ý QUAN TRỌNG:
- Hạn chót thanh toán vé xe buýt: TRƯỚC 14:00 ngày khởi hành.
- E-Visa 4–8h không xử lý Thứ 7, Chủ Nhật & ngày lễ. Hoàn tiền 100% nếu không đạt đúng hạn GMT+7.
- Sau khi nhận thanh toán, nhân viên đóng dấu mộc đỏ công ty lên receipt và chụp ảnh gửi khách hàng.`,
    en: `💰 PAYMENT DETAILS — BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED:
You may pay via Bank Transfer, USDT (crypto), or Cash (VND / USD):

🏦 Company Account (Invoice / Listed Price): Vietcombank (VCB) / VRB (for Russian clients)
👤 Recipient: BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED
🔢 Account number (VCB OneQR): QRPACQ1ZZZZ50600546
🔢 Standard Account number: 1056275448 | 🌐 SWIFT Code: BFTVVNVX
---
🏦 Non-Invoice / Discounted Retail Transfer: BIDV Personal - \`8836142054\` (LY VIET HOANG)
🪙 Crypto: USDT accepted

📍 Office address in Nha Trang: 21 Phan Vinh, South Nha Trang (https://maps.app.goo.gl/hPNMWxUAmm4VcgWK9).

🚨 IMPORTANT NOTES:
- Bus ticket payment must be completed BEFORE 2:00 PM (14:00) on departure day.
- 4–8h urgent E-visa processing is unavailable on Sat/Sun & public holidays. 100% full refund if E-visa is not delivered within promised GMT+7 hours.
- We will issue a red-stamped confirmation receipt once payment is confirmed.`,
    kr: `💰 결제 계좌 안내 — BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED
고객님의 세금계산서 발행 필요 여부에 따라 아래 지정 계좌로 이체해 주시기 바랍니다.

1️⃣ 일반 개인 고객 (세금계산서 미발행 · 공식 정가 기준)
🏦 은행: BIDV
👤 예금주: LY VIET HOANG
🔢 계좌번호: 8836142054
*(또는 21 Phan Vinh 사무실 방문 현금 VND/USD · USDT 결제 가능)*

2️⃣ 세금계산서(VAT 인보이스) 발행 요청 고객 (판매가 +8% VAT 가산)
🏦 은행: Vietcombank (VCB 법인 계좌)
👤 예금주: BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED
🔢 VCB OneQR: QRPACQ1ZZZZ50600546
🔢 계좌번호: 1056275448 | 🌐 SWIFT 코드: BFTVVNVX

📍 나트랑 사무실 위치: 21 Phan Vinh, Nha Trang (https://maps.app.goo.gl/hPNMWxUAmm4VcgWK9)

🚨 중요 안내:
- 계좌 이체 후 이체 확인증을 전달해 주시면 입금 확인 즉시 회사 공식 직인이 날인된 영수증 사진을 발송해 드립니다.
- 출발 당일 오후 14:00 이전 취소 시 버스 요금 환불이 가능하며, E-비자는 베트남 시간(GMT+7) 기준 약속 기한 내 미발급 시 100% 전액 환불을 보장합니다.`,
    ru: `💰 СПОСОБЫ ОПЛАТЫ — BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED:
Вы можете оплатить наличными (VND / USD), криптовалютой USDT или банковским переводом:

🏦 Банк: Vietcombank (VCB) / VRB (счет компании для клиентов из РФ)
👤 Получатель: BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED
🔢 Номер счета (VCB OneQR): QRPACQ1ZZZZ50600546
🔢 Номер счета: 1056275448
🌐 SWIFT: BFTVVNVX
🪙 Криптовалюта: принимаем USDT

📍 Офис в Нячанге: 21 Phan Vinh, South Nha Trang.
(Карта: https://maps.app.goo.gl/hPNMWxUAmm4VcgWK9)

🚨 ВАЖНО:
- Оплата автобуса строго до 14:00 в день отправления.
- Срочные E-Visa 4–8ч не оформляются в сб/вс и праздники. Гарантия возврата 100% при несоблюдении сроков (GMT+7).`,
    ar: `💰 تفاصيل الدفع — BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED:
يمكنكم الدفع نقداً (VND / USD)، أو بعملة USDT، أو عبر التحويل البنكي:

🏦 البنك: Vietcombank (VCB) / VRB
👤 اسم الحساب: BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED
🔢 رقم الحساب: 1056275448
🌐 رمز SWIFT: BFTVVNVX
🪙 العملات الرقمية: نقبل الدفع بـ USDT

📍 عنوان المكتب في نها ترانج: 21 Phan Vinh, South Nha Trang.
(الخريطة: https://maps.app.goo.gl/hPNMWxUAmm4VcgWK9)

🚨 ملاحظات هامة:
- يجب دفع تذكرة الحافلة قبل الساعة 14:00 في يوم المغادرة.
- استرداد 100% في حال عدم استلام التأشيرة ضمن المدة المحددة (GMT+7).`,
    my: `💰 ငွေပေးချေမှု အချက်အလက် — BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED -
ဘဏ်ငွေလွှဲ၊ USDT (Crypto) သို့မဟုတ် ငွေသား (VND / USD) ဖြင့် ပေးချေနိုင်ပါသည် -

🏦 ဘဏ် - Vietcombank (VCB) / VRB
👤 အကောင့်အမည် - BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED
🔢 VCB OneQR - QRPACQ1ZZZZ50600546
🔢 ဘဏ်အကောင့်နံပါတ် - 1056275448
🌐 SWIFT ကုဒ် - BFTVVNVX
🪙 Crypto - USDT လက်ခံပါသည်

📍 နာထရန်း ရုံးလိပ်စာ - 21 Phan Vinh, South Nha Trang (https://maps.app.goo.gl/hPNMWxUAmm4VcgWK9)

🚨 အရေးကြီးသတိပြုရန် -
- ဘတ်စ်ကားလက်မှတ်ခကို ထွက်ခွာသည့်နေ့ **၁၄:၀၀ နာရီမတိုင်မီ** ပေးချေရမည်။
- ၄-၈ နာရီ အမြန် E-Visa ကို စနေ/တနင်္ဂနွေနှင့် ရုံးပိတ်ရက်များတွင် မပြုလုပ်ပါ။ GMT+7 သတ်မှတ်ချိန်အတွင်း မရပါက **၁၀၀% ငွေပြန်အမ်းပေးပါသည်**။`
};

const feedbackTemplates = {
    vi: `✨ Cảm ơn quý khách đã tin tưởng và sử dụng dịch vụ của Easy Trip & Visa!
Nếu quý khách hài lòng, xin vui lòng gửi đánh giá ủng hộ chúng tôi trên Google Maps để nhận các ưu đãi lần sau:
🔗 https://g.page/r/CREMymPQwmBuEBI/review

Mọi góp ý hoặc phản hồi trực tiếp, vui lòng liên hệ:
👤 Mr. Ly Viet Hoang - Chairman, Easy Trip & Visa Co. Ltd
📞 +84 89 69 16 361 (Hỗ trợ tiếng Anh)`,
    en: `✨ Thank you for choosing Easy Trip & Visa!
If you are satisfied with our service, please leave us a positive review on Google Maps:
🔗 https://g.page/r/CREMymPQwmBuEBI/review

For direct feedback, please contact management:
👤 Mr. Ly Viet Hoang - Chairman, Easy Trip & Visa Co. Ltd
📞 +84 89 69 16 361 (English support)`,
    kr: `✨ Easy Trip & Visa를 이용해 주셔서 진심으로 감사드립니다!
서비스에 만족하셨다면 다음 이용 시 추가 혜택(에코시스템 25% 할인 등)을 받으실 수 있도록 구글 지도 별점 5점 리뷰를 부탁드립니다:
🔗 https://g.page/r/CREMymPQwmBuEBI/review

직접 피드백 및 문의:
👤 Mr. Ly Viet Hoang - 대표이사 (Easy Trip & Visa Co. Ltd)
📞 +84 89 69 16 361 (영어/베트남어 지원) | 카카오 오픈채팅: https://open.kakao.com/o/shnltJHh`,
    fr: `✨ Merci de faire confiance à Easy Trip & Visa !

Si vous êtes satisfait, veuillez laisser un avis sur Google Maps :
🔗 https://g.page/r/CREMymPQwmBuEBI/review

Pour tout retour direct, veuillez contacter la direction :
👤 Mr. Ly Viet Hoang - Président, Easy Trip & Visa Co. Ltd
📞 +84 89 69 16 361 (Support en anglais)`,
    my: `✨ Easy Trip & Visa ၏ ဝန်ဆောင်မှုကို အသုံးပြုသည့်အတွက် ကျေးဇူးတင်ပါသည်!
ဝန်ဆောင်မှုကို ကျေနပ်မှုရှိပါက Google Maps တွင် ကြယ် ၅ ပွင့် သုံးသပ်ချက် ရေးသားပေးပါရန် မေတ္တာရပ်ခံအပ်ပါသည် -
🔗 https://g.page/r/CREMymPQwmBuEBI/review

တိုက်ရိုက်ဆက်သွယ်ရန် -
👤 Mr. Ly Viet Hoang - Chairman, Easy Trip & Visa Co. Ltd
📞 +84 89 69 16 361`
};

const warningTemplates = {
    vi: `🚨 CẢNH BÁO KIỂM TRA HẠN THỊ THỰC TẠI CỬA KHẨU:

Tránh việc nhân viên biên giới đóng dấu sai hạn lưu trú (không khớp E-visa), quý khách vui lòng KIỂM TRA THẬT KỸ ngày đóng dấu trên hộ chiếu trước khi rời quầy kiểm soát/cửa khẩu!`,
    en: `🚨 BORDER CONTROL ENTRY STAMP WARNING:

Please DOUBLE CHECK the entry stamp expiry date on your passport before leaving the border counter to ensure the officer stamped the correct date matching your E-visa.`,
    kr: `🚨 입국 심사 도장(스탬프) 날짜 확인 필수 안내

출입국 심사 창구 직원의 착오로 고객님의 90일 E-비자 기간과 다른 체류 기간(예: 45일)이 날인되는 경우가 간혹 발생할 수 있습니다.
비자 심사대를 떠나시기 전에 반드시 여권에 찍힌 입국 스탬프의 체류 만료일을 확인하시고, 이상이 있을 경우 자리를 뜨지 마시고 즉시 담당 심사관에게 90일 E-비자를 제시하여 정정을 요청해 주시기 바랍니다.`,
    ru: `🚨 ВНИМАНИЕ: ПРОВЕРЯЙТЕ ДАТУ НА ШТАМПЕ!

Во избежание ошибок сотрудников погранконтроля, пожалуйста, внимательно ПРОВЕРЬТЕ дату окончания пребывания на штампе в паспорте перед тем, как покинуть пункт контроля.`,
    ar: `🚨 تحذير هام بشأن ختم الدخول عند المعبر الحدودي:

يرجى التحقق مرتين من تاريخ انتهاء الصلاحية الموضح على ختم الدخول في جواز سفرك قبل مغادرة شباك الجوازات لضمان تطابقه مع تأشيرة E-visa الخاصة بك.`,
    fr: `🚨 AVERTISSEMENT CONTRÔLE VISA À LA FRONTIÈRE :

Veuillez VERIFIER ATTENTIVEMENT la date d'expiration imprimée sur le tampon d'entrée de votre passeport avant de quitter le guichet frontalier pour vous assurer qu'elle correspond à votre E-visa.`,
    my: `🚨 နယ်စပ်ဂိတ် ဝင်ခွင့်တံဆိပ်တုံး သတိပေးချက် -

လဝက ဝန်ထမ်းမှ ရက်စွဲမှားယွင်းတံဆိပ်တုံးထုခြင်း (ဥပမာ - ရက် ၉၀ E-visa ပါသော်လည်း ၁၄/၄၅ ရက်သာ ထုပေးခြင်း) မဖြစ်စေရန် နယ်စပ်ကောင်တာမှ မထွက်ခွာမီ Passport စာမျက်နှာပေါ်ရှိ တံဆိပ်တုံးရက်စွဲကို သေချာစွာ စစ်ဆေးပါ!`
};

function updateFeedbackTemplate() {
    const langSelect = document.getElementById('greet-lang-select');
    const lang = langSelect ? langSelect.value : 'vi';
    const feedbackText = feedbackTemplates[lang] || feedbackTemplates.vi;
    const warningText = warningTemplates[lang] || warningTemplates.vi;
    
    const feedEl = document.getElementById('tmpl-feedback-text');
    const warnEl = document.getElementById('tmpl-warning-text');
    if (feedEl) feedEl.textContent = feedbackText;
    if (warnEl) warnEl.textContent = warningText;
}

function updateGreetingTemplate() {
    const langSelect = document.getElementById('greet-lang-select');
    const lang = langSelect ? langSelect.value : 'vi';
    const data = greetingTemplates[lang] || greetingTemplates.en || greetingTemplates.vi;
    
    const greetEl = document.getElementById('tmpl-greeting-text');
    const routeEl = document.getElementById('tmpl-route-text');
    if (greetEl) greetEl.textContent = data.greet;
    if (routeEl) routeEl.textContent = data.route;
}

function updatePaymentTemplate() {
    const langSelect = document.getElementById('greet-lang-select');
    const lang = langSelect ? langSelect.value : 'vi';
    const text = paymentTemplates[lang] || paymentTemplates.en || paymentTemplates.vi;
    const el = document.getElementById('tmpl-payment-text');
    if (el) el.textContent = text;
}

function updateReqDocsTemplate() {
    const langSelect = document.getElementById('greet-lang-select');
    const lang = langSelect ? langSelect.value : 'vi';
    const text = reqDocsTemplates[lang] || reqDocsTemplates.en || reqDocsTemplates.vi;
    const el = document.getElementById('tmpl-req-docs');
    if (el) el.textContent = text;
}

function updateBusDispatchTemplate() {
    const langSelect = document.getElementById('greet-lang-select');
    const lang = langSelect ? langSelect.value : 'vi';
    const text = busDispatchTemplates[lang] || busDispatchTemplates.en || busDispatchTemplates.vi;
    const el = document.getElementById('tmpl-bus-dispatch');
    if (el) el.textContent = text;
}

function updateDanangTemplate() {
    const langSelect = document.getElementById('greet-lang-select');
    const lang = langSelect ? langSelect.value : 'vi';
    const data = greetingTemplates[lang] || greetingTemplates.en || greetingTemplates.vi;
    const el = document.getElementById('tmpl-danang-text');
    if (el && data.danang) {
        el.textContent = data.danang;
    } else if (el) {
        // Fallback to english danang template if selected language doesn't have it
        const fallbackData = greetingTemplates.en || greetingTemplates.vi;
        el.textContent = fallbackData.danang || '';
    }
}

// Hàm điều phối thay đổi ngôn ngữ cẩm nang toàn cục
function changeSopLanguage() {
    updateGreetingTemplate();
    updatePaymentTemplate();
    updateFeedbackTemplate();
    updateReqDocsTemplate();
    updateBusDispatchTemplate();
    updateDanangTemplate();
}

// 8. LOGIC CHATBOT AI ĐÀO TẠO & HỎI ĐÁP NGHIỆP VỤ NHÂN VIÊN (Staff Internal Training & Helpdesk AI)
const staffAIDatabase = [
    {
        keywords: ['4 website', 'bang gia', 'arabic', 'a rap', 'korean', 'russian', 'english', 'english', 'fast track', '$70', '1.855'],
        answer: `🌍 **BẢNG GIÁ ĐỒNG BỘ 4 WEBSITE (/english, /korean, /russian, /arabic):**
1. **Quốc tế & Hàn Quốc (/english, /korean):**
   - Mộc Bài (T3/T5/CN 21:30): **6.000.000đ** (Multi+Cam) | **5.000.000đ** (Single+Cam) | **4.000.000đ** (Bus+90D EV, +1M Cam) | **1.400.000đ** (45D).
   - Bờ Y (Lào): **1.400.000đ** (45D hằng ngày) | **4.000.000đ** (90D không phải Nga).
   - Đà Nẵng–Lào Bảo: **3.800.000đ** (90D, đặt >=3d còn 3.550.000đ) | **950.000đ** (45D).
   - E-visa lẻ: 1h 4.6M | 2h 3.4M | 4h 2.6M | 8h 2.9M | 1d 2.2M | 2d 2.15M | 3-5d 1.81M (Multi +1M) | Trẻ <9T: **1.480.000đ** + miễn 100% vé xe.
2. **Nga & CIS (/russian):**
   - Bờ Y 90D Single: **3.400.000đ** (Khách cũ CRM 3.0M) | Multi: **4.400.000đ** (Khách cũ 4.0M) | 45D: **1.400.000đ** (Khách cũ 1.3M).
   - Mộc Bài: **5.400.000đ** (Multi+Cam) | **4.400.000đ** (Single+Cam) | **3.400.000đ** (90D Single Bus+EV) | **1.400.000đ** (45D).
   - E-visa lẻ RU: 1h 4.6M | 2h 3.4M | 4h **2.0M** | 1d **1.81M** | 2d **1.76M** | 3-5d **1.61M** (Multi +1M).
3. **Ả Rập (/arabic = Giá EN + 1.500.000đ):**
   - Mộc Bài: **7.5M** (Multi+Cam) | **6.5M** (Single+Cam) | **5.5M** (Bus+90D EV) | Đà Nẵng–Lào: **5.3M**.
   - E-visa lẻ AR: 1h 6.1M | 2h 4.9M | 4h 4.1M | 1d 3.7M | 2d 3.65M | 3-5d 3.31M | Trẻ <9T card: **2.98M**.
4. **VIP Fast Track & Hỗ trợ cửa khẩu:**
   - Sân bay CXR / DAD / PQC / VDO / HPH / HUI / VII / DLI / VCA: **1.855.000đ ($70)**.
   - Sân bay SGN / HAN: **1.200.000đ** | Hỗ trợ cửa khẩu Lào (Lao Bảo / Bờ Y): **300.000đ**.`
    },
    {
        keywords: ['nham dau', '45d', '45 ngay', 'sai dau', 'dong dau sai', 'in a4', 'pdf', 'moc bai', 'giay a4'],
        answer: `🚨 **XỬ LÝ SỰ CỐ CỬA KHẨU & GIẤY TỜ E-VISA:**
1. **Sự cố đóng nhầm dấu 45 ngày dù khách có E-visa 90 ngày:**
   - Nguyên nhân: Khách quên báo hoặc quên đưa bản E-visa tại quầy nhập cảnh.
   - Xử lý: Yêu cầu khách giữ bình tĩnh, đứng tại khu vực quầy hải quan, đưa bản E-visa ra ngay cho cán bộ kiểm soát đối chiếu để **hủy dấu 45D và đóng lại dấu đúng hạn 90D** trước khi rời cửa khẩu! Không rời khỏi trạm rồi mới báo.
2. **In giấy A4 tại Mộc Bài vs PDF tại Bờ Y / Lao Bảo:**
   - **Mộc Bài (Campuchia):** **BẮT BUỘC in E-visa ra giấy A4** (có tiệm photo ngay khu vực cửa khẩu hỗ trợ in).
   - **Bờ Y & Lao Bảo (Lào):** Dùng file PDF trên điện thoại là được chấp nhận.`
    },
    {
        keywords: ['gui dau tre', 'sau 08:00', 'sau 8:00', 'lo xe', '13:00', '2 gio chieu', 'xe quay ve', '11:30', '09:10', 'p&l'],
        answer: `⏰ **4 MỐC ĐỎ GMT+7 & XỬ LÝ TRỄ DẤU (>08:00) / TRỄ VISA (>11:30):**
- **4 Mốc Đỏ hàng ngày:**
  1. **08:00 sáng ngày khách ở biên giới:** **100%** khách E-visa gửi ảnh dấu xuất cảnh VN.
  2. **09:10 sáng hàng ngày:** Đăng ký E-visa trên Cổng DVC BCA cho khách cấp visa vào **3 ngày sau** (bắt buộc thu tiền trước đó).
  3. **11:30 sáng ngày khách ở biên giới:** Đảm bảo **100% khách được trả E-visa**; quá 11:30 kích hoạt ngay quy trình khẩn cấp.
  4. **14:00 ngày khởi hành:** Cut-off thanh toán vé xe buýt | **15:00 chiều Chủ Nhật:** Báo cáo P&L tuần & xử lý sạch toàn bộ công nợ.
- **Nếu khách gửi dấu trễ sau 08:00–08:30:**
  1. Gọi/nhắn WhatsApp hướng dẫn khách bắt Wi-Fi chụp gửi ngay; báo **Quản lý & Bộ phận Điều hành** đẩy xử lý khẩn linh hoạt (2h/1h hoặc ca chiều 17:30).
  2. Nếu xe không đợi được quá 13:00: bố trí xe tuyến sau/xe riêng và báo Giám đốc Mr. Lý Việt Hoàng (+84 89 69 16 361).`
    },
    {
        keywords: ['cuoi tuan', 'thu 7', 'chu nhat', 'ngay le', 'hoan tien', '100%', 'refund'],
        answer: `🛡️ **CHÍNH SÁCH CUỐI TUẦN T7/CN & CAM KẾT HOÀN TIỀN 100%:**
- **Cuối tuần (Thứ 7, Chủ Nhật) & Ngày lễ:** Không xử lý E-visa khẩn gói 4–8h theo lịch chuẩn. Nếu khách cần cực gấp cuối tuần, hướng dẫn liên hệ trực tiếp **WhatsApp (+84 85 320 1277)** hoặc **Telegram (@easytripvisa_co_ltd)** để Giám đốc kiểm tra ca hỗ trợ riêng.
- **Cam kết hoàn tiền 100%:** Nếu E-visa không ra đúng khung giờ đã cam kết theo giờ Việt Nam (**GMT+7**), Easy Trip & Visa hoàn tiền **100%**.
- **Điều kiện hộ chiếu:** Bắt buộc còn hạn **>= 6 tháng**.`
    },
    {
        keywords: ['so do ghe', 'mau trang', 'gach vang', 'lock ghe', 'scheme', 'tang tren', 'tang duoi', 'a11', 'a20'],
        answer: `🚌 **QUY TẮC ĐỌC SƠ ĐỒ GHẾ & LỆNH TELEGRAM:**
- **Cấu trúc xe:** CHỈ có Tầng dưới số lẻ (\`A1, B1, A3, B3, A5, B5, A7, B7, A9, B9\`) và Tầng trên số chẵn (\`A2, B2, A4, B4, A6, B6, A8, B8, A10, B10\`, đôi khi có \`A12\` dài 160cm). **TUYỆT ĐỐI KHÔNG** có \`A11, B11, A13..A20\`.
- **Cách đọc ảnh sơ đồ:**
  - ⬜ **Ô màu trắng (không gạch):** CÒN TRỐNG — khách được chọn.
  - 🟨 **Ô gạch vàng / đánh dấu X:** ĐÃ ĐẶT — tuyệt đối không cho khách chọn.
- **Lệnh Telegram Topic General:** \`Scheme [DD/MM] - [45D/90D] [Laos/Cambodia]\` -> Đợi nhà xe gửi ảnh -> Cho khách chọn ô trắng -> Gửi lệnh Topic **Lock Ghế** trước **14:00** ngày khởi hành.`
    },
    {
        keywords: ['tre em', 'cabin', 'duoi 9 tuoi', 'so luong', 'khong xe buyt', 'khong di xe buyt', 'tu di chuyen'],
        answer: `👶 **CHÍNH SÁCH TRẺ EM & PHƯƠNG TIỆN (VISA RUN):**
- **Trẻ em dưới 9 tuổi:** **MIỄN PHÍ 100% vé xe buýt (0 VND)** khi nằm chung cabin với bố mẹ. E-visa khẩn trợ giá: **1.480.000đ** (Web Quốc tế/Nga, đăng ký trước 4 ngày) hoặc **2.980.000đ** (Web /arabic).
- **Khách tự di chuyển (Không sử dụng xe buýt):**
  - Nga / CIS: Visa 90D lẻ (không bus) **2.000.000 VND**.
  - Các quốc tịch khác: Trừ 1.400.000đ tiền vé xe khỏi gói combo tương ứng.`
    },
    {
        keywords: ['gia', 'khan cap', 'bao nhieu', '1 gio', '2 gio', '3 gio', '4 gio', '8 gio', '1 ngay', '2 ngay', 'tieu chuan'],
        answer: `💵 **BẢNG GIÁ E-VISA KHẨN CẤP LẺ (SINGLE — MULTI +1.000.000đ):**
- **Quốc tế & Hàn Quốc (/english, /korean):** 1h: 4.6M | 2h: 3.4M | 4h: 2.6M | 8h: 2.9M | 1d: 2.2M | 2d: 2.15M | 3–5d: 1.81M.
- **Nga & CIS (/russian):** 1h: 4.6M | 2h: 3.4M | 4h: **2.0M** | 1d: **1.81M** | 2d: **1.76M** | 3–5d: **1.61M**.
- **Ả Rập (/arabic):** Cộng thêm **+1.500.000đ** vào giá /english (1h 6.1M | 4h 4.1M | 1d 3.7M | 3–5d 3.31M).
- **Nội bộ Loyalty / Đại lý:** 1h 3.3M | 2h 2.9M | 3h 2.5M | 4h 1.6M | 8h 1.9M | 1d 1.5M | 2d 1.45M | 3–5d 1.11M.
- **Phụ phí quốc tịch khó:** Nhóm 1 (Ai Cập, Algeria, Tunisia, Sri Lanka, Mauritius) **+850k** | Nhóm 2 (Thổ Nhĩ Kỳ, Morocco, UAE) **+650k**.`
    },
    {
        keywords: ['tai khoan', 'ngan hang', 'vcb', 'vietcombank', 'vrb', 'bidv', 'usdt', 'bank', 'stk', 'swift', 'chuyen khoan', 'thanh toan', 'moc do', 'receipt'],
        answer: `🏦 **PHÂN LUỒNG 3 TÀI KHOẢN NGÂN HÀNG & QUY TRÌNH RECEIPT MỘC ĐỎ:**
- **Hỏi khách có xuất hóa đơn không trước khi gửi STK:**
  1. **Khách muốn xuất hóa đơn** HOẶC **Khách VN đặt cho người nước ngoài** (lấy uy tín) ➔ **VCB Công ty** (\`1056275448\` — \`BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED\`, SWIFT \`BFTVVNVX\`) & **BẮT BUỘC bán đúng giá niêm yết**.
  2. **Khách người Nga** chuyển vào TK công ty ➔ **Tài khoản VRB công ty**.
  3. **Khách KHÔNG xuất hóa đơn** HOẶC **có giảm giá** ➔ **BIDV Cá nhân** (\`8836142054\` — \`LY VIET HOANG\`) hoặc tiền mặt VND/USD/USDT tại **21 Phan Vinh** (Khách cũ Telegram thu tiền mặt khi lên xe).
- **Quy trình bắt buộc:** Kiểm tra tiền vào TK trước **14:00**, đóng **dấu mộc đỏ công ty** lên receipt chụp gửi khách và cập nhật \`Đã tt\` trên Telegram Lock Ghế.`
    },
    {
        keywords: ['dia chi', 'van phong', 'dinh vi', 'office', 'nha trang', 'phan vinh', 'maps', 'o dau'],
        answer: `📍 **THÔNG TIN VĂN PHÒNG & ĐIỂM ĐÓN:**
- **Văn phòng:** 21 Phan Vinh, Nha Trang ([Google Maps](https://maps.app.goo.gl/hPNMWxUAmm4VcgWK9)) — MST: \`4202015912\`
- **Điểm đón Nha Trang:** 40 Hòn Chồng / Oceanus (21:30) hoặc Số 4 Trần Phú (21:15).
- **Hotline Điều hành & Giám đốc:** Mr. Lý Việt Hoàng (+84 89 69 16 361) | WhatsApp/Zalo CSKH: +84 85 320 1277 | Telegram: @easytripvisa_co_ltd.`
    },
    {
        keywords: ['ho so', 'bio', 'chup', 'anh', 'forehead', 'tran', 'passport', 'ho chieu'],
        answer: `📷 **QUY ĐỊNH HỒ SƠ YÊU CẦU:**
1. **Passport Bio Page:** Rõ nét, chụp vuông góc đủ **4 góc**, không lóa đèn, không che ngón tay, hộ chiếu còn hạn **>= 6 tháng**.
2. **Ảnh chân dung (Portrait):** Nền sáng, nhìn thẳng, **lộ rõ trán và hai tai**, không đeo kính.
3. **Ảnh dấu xuất cảnh (Exit Stamp):** Gửi ngay khi qua hải quan Việt Nam (trước **08:00 sáng** tại Mộc Bài).`
    },
    {
        keywords: ['lich', 'chay', 'lao', 'campuchia', 'bo y', 'bus', 'xe buyt', 'thoi gian', 'da nang'],
        answer: `🚌 **LỊCH TRÌNH & TUYẾN XE VISARUN:**
- **Nha Trang ⇄ Lào (Bờ Y):** CHỈ dành cho Nga, Belarus, Hàn Quốc, Nhật, Luxembourg, 12 nước ASEAN. 45D chạy **hàng ngày** (1.4M); 90D chạy **T3, T5, CN** lúc 21:30 (Nga 3.4M / 4.4M Multi; Non-RU 4.0M).
- **Nha Trang ⇄ Campuchia (Mộc Bài):** Toàn bộ quốc tịch khác (Mỹ, EU, Kazakhstan, Ukraine, Ả Rập...). Chạy **T3, T5, CN** lúc 21:30 tại 40 Hòn Chồng.
- **Đà Nẵng ⇄ Lao Bảo (Lào):** 90D chạy T2–T6 lúc 05:30–18:30 (3.8M website / 3.55M đặt trước >=3d; Web /arabic 5.3M; +Hanie tại cửa khẩu). 45D chạy T2–T7 (950k).`
    }
];

// State variables for staff chat attachments, history, and training mode
let staffAttachments = [];
let staffChatHistory = [];
let staffChatMode = 'training';

const staffAIDatabaseEn = [
    {
        keywords: ['4 website', 'pricing', 'price', 'english', 'korean', 'russian', 'arabic', 'fast track', '$70'],
        answer: `🌍 **SYNCED PRICING ACROSS ALL 4 WEBSITES (/english, /korean, /russian, /arabic):**
1. **International & Korean (/english, /korean):**
   - Moc Bai (Tue/Thu/Sun 21:30): **6,000,000 VND** (Multi+Cam) | **5,000,000 VND** (Single+Cam) | **4,000,000 VND** (Bus+90D EV, +1M Cam) | **1,400,000 VND** (45D).
   - Bo Y (Laos): **1,400,000 VND** (Daily 45D) | **4,000,000 VND** (90D non-RU).
   - Da Nang – Lao Bao: **3,800,000 VND** (90D, >=3d early 3,550,000 VND) | **950,000 VND** (45D).
   - Standalone E-visa: 1h 4.6M | 2h 3.4M | 4h 2.6M | 8h 2.9M | 1d 2.2M | 2d 2.15M | 3-5d 1.81M (Multi +1M) | Kids <9yo: **1,480,000 VND** + 100% Free bus.
2. **Russia & CIS (/russian):**
   - Bo Y 90D Single: **3,400,000 VND** (Returning CRM 3.0M) | Multi: **4,400,000 VND** (Returning 4.0M) | 45D: **1,400,000 VND** (Returning 1.3M).
   - Moc Bai: **5.4M** (Multi+Cam) | **4.4M** (Single+Cam) | **3.4M** (90D Single) | **1.4M** (45D).
   - Standalone RU E-visa: 1h 4.6M | 2h 3.4M | 4h **2.0M** | 1d **1.81M** | 2d **1.76M** | 3-5d **1.61M** (Multi +1M).
3. **Arabic (/arabic = EN + 1,500,000 VND):**
   - Moc Bai: **7.5M / 6.5M / 5.5M** | Da Nang: **5.3M** | Standalone E-visa: 1h 6.1M | 4h 4.1M | 1d 3.7M | 3-5d 3.31M | Kids <9yo: **2.98M**.
4. **VIP Fast Track & Border Assistance:**
   - CXR / DAD / PQC / VDO / HPH / HUI / VII / DLI / VCA: **1,855,000 VND ($70)**.
   - SGN / HAN: **1,200,000 VND** | Laos Border Support (Lao Bao / Bo Y): **300,000 VND**.`
    },
    {
        keywords: ['wrong stamp', '45d', 'stamp', 'a4', 'pdf', 'moc bai', 'print'],
        answer: `🚨 **BORDER INCIDENTS & E-VISA PRINT RULES:**
1. **Officer stamped 45 days (or 14 days) even though client has a 90-day E-Visa:**
   - Instruct the client: **DO NOT LEAVE the immigration counter!** Stay calm at the booth, show the 90-day E-Visa document to the officer immediately, and ask them to cancel the wrong stamp and re-stamp for 90 days.
2. **Printed A4 vs Mobile PDF:**
   - **Moc Bai (Cambodia):** **MUST print E-Visa on A4 paper** (print shops available at the border).
   - **Bo Y & Lao Bao (Laos):** Mobile PDF file is accepted.`
    },
    {
        keywords: ['08:00', 'late', '13:00', 'exit stamp', 'missed bus', '11:30', '09:10', 'p&l', 'deadline'],
        answer: `⏰ **4 RED DEADLINES (GMT+7) & LATE STAMP (>08:00) / >11:30 ESCALATION:**
- **4 Mandatory Red Deadlines:**
  1. **08:00 AM (Border Day):** **100%** of E-Visa passengers must send their Vietnam exit stamp photo.
  2. **09:10 AM (Daily):** Register E-Visas on DVC BCA for clients due **3 days later** (payment collected beforehand).
  3. **11:30 AM (Border Day):** Ensure **100%** of clients receive their E-Visa PDF; trigger emergency escalation immediately if delayed.
  4. **14:00 (Departure Day):** Bus payment cut-off | **Sunday 15:00:** Weekly P&L report & zero outstanding debt.
- **If exit stamp is sent after 08:00–08:30 AM:**
  1. Call/WhatsApp the client to connect to café Wi-Fi and send immediately; alert **Management & Operations** for flexible urgent acceleration (2h/1h or 17:30 batch).
  2. If the bus cannot wait past 13:00: arrange a later public bus / private car and notify Director **Mr. Ly Viet Hoang (+84 89 69 16 361)**.`
    },
    {
        keywords: ['weekend', 'saturday', 'sunday', 'holiday', 'refund', '100%'],
        answer: `🛡️ **WEEKEND POLICY (SAT/SUN) & 100% REFUND GUARANTEE:**
- **Sat/Sun & Public Holidays:** Standard 4–8h urgent E-visa processing is unavailable. Direct urgent clients to **WhatsApp (+84 85 320 1277)** or **Telegram (@easytripvisa_co_ltd)** for emergency review.
- **100% Refund Guarantee:** Full **100% refund** if the E-visa is not delivered within the promised GMT+7 timeframe (passport must have >= 6 months validity).`
    },
    {
        keywords: ['seat', 'white', 'yellow', 'lock', 'scheme', 'a11', 'a20'],
        answer: `🚌 **BUS SEAT MAP RULES & TELEGRAM COMMANDS:**
- **Valid Seats Only:** Lower deck odd numbers (A1, B1, A3, B3, A5, B5, A7, B7, A9, B9) & Upper deck even numbers (A2, B2, A4, B4, A6, B6, A8, B8, A10, B10, sometimes A12). **NEVER offer A11, B11, or 13–20!**
- ⬜ **White boxes:** Available seats | 🟨 **Yellow crossed boxes:** Already booked (unavailable).
- **Telegram General Topic:** Send \`Scheme [DD/MM] - [45D/90D] [Laos/Cambodia]\` -> wait for dispatcher image -> post final seat booking in **Lock Ghế** topic before **14:00** on departure day.`
    },
    {
        keywords: ['vcb', 'vrb', 'bidv', 'usdt', 'payment', 'bank', 'receipt', 'red stamp', 'invoice'],
        answer: `🏦 **3-WAY BANK ROUTING & RED-STAMPED RECEIPT SOP:**
- **Always ask retail clients if they need an invoice first:**
  1. **Invoice requested** OR **Vietnamese client booking for a foreigner:** **VCB Company** (\`1056275448\` — \`BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED\`, SWIFT \`BFTVVNVX\`) — **MUST sell at full listed price**.
  2. **Russian client** transferring to company account: **VRB Company account**.
  3. **No invoice** OR **discounted price:** **BIDV Personal** (\`8836142054\` — \`LY VIET HOANG\`) or Cash (VND/USD) / **USDT** at 21 Phan Vinh (returning Telegram guests pay cash on bus).
- **Mandatory Step:** Verify transfer before **14:00**, apply the **company red stamp** to the receipt, send photo to client, and mark **Paid** in Telegram Lock Ghế.`
    }
];

const staffAIDatabaseKo = [
    {
        keywords: ['요금표', '가격', 'korean', '패스트트랙', '$70', '보이', '목바이', '다낭', '웹사이트'],
        answer: `🌍 **한국어 공식 웹사이트 (https://www.babysittervietnam.com/visa/ko/) 판매 요금표:**
1. **나트랑 ↔ 보이(Bờ Y, 라오스) — 한국·일본·러시아·벨라루스·룩셈부르크·ASEAN 12개국 전용:**
   - 45일 무비자 버스 왕복(매일 21:30 출발 → 09:30 귀환): **1,400,000 VND** (국경 현금 수수료 140,000 VND 별도)
   - 90일 E-비자 + 버스 (화·목·일 21:30 출발 → 13:00 귀환): **4,000,000 VND**
2. **나트랑 ↔ 목바이(Mộc Bài, 캄보디아, 화·목·일 21:30 출발 → 13:00 귀환):**
   - 45일 무비자: **1,400,000 VND** | 버스 + 90일 단수 E-비자: **4,000,000 VND**
   - 올인클루시브(버스 + 90일 + 캄보디아 비자): 단수 **5,000,000 VND** / 복수 **6,000,000 VND**
3. **다낭 ↔ 라오바오:** 45일(월~토) **950,000 VND** | 90일(월~금) **3,800,000 VND** (3일 이상 사전 예약 **3,550,000 VND**)
4. **하노이 ↔ 후응이:** 리무진 **1,200,000 VND** | 90일 패키지 **3,400,000 VND**
5. **단독 E-비자 (단수 기준, 복수 +1,000,000 VND):** 1시간 **4,600,000** | 2시간 **3,400,000** | 4시간 **2,600,000** | 8시간 **2,900,000** | 1영업일 **2,200,000** | 2영업일 **2,150,000** | 일반(3~5영업일) **1,810,000 VND** | 만 9세 미만 어린이 **1,480,000 VND** (+버스 100% 무료)
6. **VIP 공항 패스트트랙:** 지방 공항(CXR/DAD/PQC 등) **1,855,000 VND ($70)** | 호치민(SGN)/하노이(HAN) **1,200,000 VND** | 라오스 국경 현장 지원 **300,000 VND**`
    },
    {
        keywords: ['계좌', '결제', 'bidv', 'vcb', '세금계산서', '+8%', '8%', 'vat', '인보이스', '영수증'],
        answer: `🏦 **한국어 버전 결제 계좌 & +8% VAT 필수 규정:**
1. **일반 개인 고객 (세금계산서 미발행):**
   - **가격:** \`https://www.babysittervietnam.com/visa/ko/\` 공식 웹사이트 정가 그대로 적용합니다.
   - **결제 계좌:** **BIDV 개인 계좌 \`8836142054\` (\`LY VIET HOANG\`)** (또는 21 Phan Vinh 사무실 현금 · USDT)
2. **세금계산서(VAT 인보이스) 발행 요청 고객:**
   - **가격:** **웹사이트 판매가 + 8% VAT 가산** (예: 4,000,000 VND → 4,320,000 VND).
   - **결제 계좌:** **VCB 법인 계좌 \`1056275448\` (\`BABYSITTER VIETNAM ONE MEMBER COMPANY LIMITED\`, SWIFT: \`BFTVVNVX\`)**.
3. **영수증 발송:** 고객의 이체 확인증을 운영팀에 전달하여 입금 확인을 요청한 뒤, **운영팀에서 발급한 법인 직인 영수증 사진을 고객에게 발송**하세요.`
    },
    {
        keywords: ['12단계', '협업', '운영팀', '부킹', '절차', '흐름', '14:00', '차량번호'],
        answer: `🤝 **한국인 담당 직원 ↔ 운영팀 12단계 표준 협업 프로세스:**
1. 고객 상담 (5대 기본 정보 + 기존 이용 여부 + 세금계산서 +8% 여부 확인)
2. **운영팀**에 예약 접수 보고
3. 운영팀으로부터 **버스 좌석 배치도, 서비스 안내문, 필수 서류 목록, 판매 규정(기존 고객 시 권장 할인가 포함)** 수령
4. 고객에게 좌석 선택(흰색 칸)·출발 일시·서비스 패키지 안내
5. \`babysittervietnam.com/visa/ko/\` 기준 견적(세금계산서 시 +8%) 안내 및 수금 (BIDV \`8836142054\` 또는 VCB \`1056275448\`)
6. 운영팀에 **고객 입금 완료 확인 요청**
7. 운영팀으로부터 **공식 영수증** 수령
8. **영수증 사진**을 고객에게 발송
9. 여권·증명사진 전달 및 출발 전 지속 케어
10. 출발 당일 **약 14:00** 운영팀에서 받은 **버스 차량 번호판 및 기내 Wi-Fi \`19002679\`**를 고객에게 발송 + 익일 **08:00 이전 출국 스탬프 사진 요청**
11. 국경 관련 고객 문의를 운영팀과 협업하여 신속히 답변
12. E-비자 PDF 발송(목바이 A4 인쇄 / 보이 모바일 PDF) → 안전 귀환 확인 및 구글 리뷰 요청으로 완료`
    },
    {
        keywords: ['기존', '할인', '단골', '재이용', '감액', '깎아'],
        answer: `🏷️ **기존 고객 할인 확인 및 운영팀 협업 규칙:**
- 한국인 담당 직원은 **단독으로 할인 금액을 결정하거나 약속할 수 없습니다**.
- **표준 처리 순서:**
  1. 고객에게 먼저 *"혹시 이전에 저희 Easy Trip & Visa 서비스를 이용해 보신 적이 있으신가요?"*라고 여쭤봅니다.
  2. 기존 이용 이력이 있다고 하면 성함·연락처·이전 이용 시기를 받아 **운영팀**에 확인을 요청합니다.
  3. **운영팀이 CRM으로 기존 고객 여부를 검증한 뒤 안내해 준 권장 가격으로 고객에게 안내**하여 고객 이탈을 방지합니다.`
    },
    {
        keywords: ['원가', 'cogs', 'gia von', '마진', '수수료', '대리점', '내부'],
        answer: `🔒 **원가(COGS) 및 내부 정산 정보 보안 안내:**
회사의 원가, 내부 정산 및 에이전시 비공개 요금 정보는 **한국어 Co-Pilot에 제공되지 않는 기밀 사항**입니다.
한국인 담당 직원은 항상 공식 웹사이트 **\`https://www.babysittervietnam.com/visa/ko/\` 정가**(세금계산서 요청 시 +8% VAT)를 기준으로 안내하고, 기존 고객 할인이나 특수 건은 **운영팀**의 안내 가격을 따라주세요.`
    },
    {
        keywords: ['faq', '기사님', '현장 결제', '다리', '증명사진', '취소', '환불', '실제', '질문'],
        answer: `💬 **실제 한국 고객 채팅 데이터 기반 FAQ Top 5:**
1. **기사님 현장 결제 가능 여부:** 첫 이용 고객은 출발 전 사전 결제가 필수이므로 기사님께 직접 결제는 불가합니다 (BIDV \`8836142054\` / VCB \`1056275448\`+8% / \`21 Phan Vinh\` 사무실 방문 결제).
2. **다리 근처 탑승 요청:** 다리 인근 정류장은 버스가 매우 짧게 정차하여 놓치는 경우가 잦으므로 반드시 **04 Trần Phú (21:15)** 또는 **40 Hòn Chồng (21:30)**으로 안내하세요.
3. **인물/증명사진:** 휴대폰 셀카도 가능하나 **밝은 배경, 정면, 이마·양쪽 귀 노출, 안경/모자 미착용** + 여권 네 모서리가 선명해야 합니다.
4. **취소 및 환불:** 출발 당일 **오후 14:00 이전** 취소 시 버스 요금 환불 가능(14:00 이후 불가). E-비자는 GMT+7 약속 시간 지연 시 **100% 환불**.
5. **라오스 보이 90일 10단계:** 베트남 출국(50,000 VND) 후 **08:00 이전 스탬프 전송** → 라오스(20,000 VND × 2회) → 카페 대기 → **11:30경 PDF 수령** → 베트남 재입국(50,000 VND, **"90일 E-비자 있음" 꼭 말씀** 및 도장 확인) → 13:00 복귀.`
    },
    {
        keywords: ['좌석', '배치도', '흰색', '노란색', 'a11', '스탬프', '오날인', '45일', 'a4', 'pdf'],
        answer: `💺 **좌석 배치도 & 국경 스탬프 오날인·인쇄 규정:**
- **좌석 구조:** 1층 홀수(\`A1, B1...A9, B9\`, 뒤는 화장실이라 A11/B11 없음), 2층 짝수(\`A2, B2...A10, B10\`, 간혹 \`A12\`). **흰색 칸 = 선택 가능 / 노란색 X = 예약 완료**.
- **90일 비자인데 45일 도장이 잘못 찍힌 경우:** 고객에게 **절대 심사대를 떠나지 말고** 즉시 90일 E-비자를 제시하여 재날인을 요청하라고 안내하고 운영팀에 알리세요.
- **인쇄 규정:** **목바이(캄보디아) = A4 용지 인쇄 필수** | **보이/라오바오(라오스) = 휴대폰 PDF 화면 제시 가능**.`
    }
];

function setStaffChatMode(mode) {
    if (!['training', 'reply_draft', 'quiz'].includes(mode)) mode = 'training';
    staffChatMode = mode;

    document.querySelectorAll('.staff-mode-btn').forEach(btn => {
        btn.classList.toggle('active', btn.dataset.mode === mode);
    });

    const input = document.getElementById('staff-chat-input');
    if (input) {
        if (isKoreanUI) {
            if (mode === 'reply_draft') {
                input.placeholder = '고객 메시지(한국어/영어/러시아어/아랍어)를 붙여넣으면 맞춤 답장 + 실무 가이드를 작성합니다...';
            } else if (mode === 'quiz') {
                input.placeholder = '실전 상황에 대한 본인의 처리 답변을 입력하세요 (또는 "실전 상황 모의훈련 시작" 클릭)...';
            } else {
                input.placeholder = '궁금한 SOP 규정이나 고객 상황을 한국어로 입력하세요 (Enter 전송)...';
            }
        } else if (isEnglishUI) {
            if (mode === 'reply_draft') {
                input.placeholder = 'Paste the client message here — AI will draft a native reply + SOP notes...';
            } else if (mode === 'quiz') {
                input.placeholder = 'Type your answer to the scenario (or click "Start Practice Case")...';
            } else {
                input.placeholder = 'Ask any unclear SOP or client scenario (press Enter to send)...';
            }
        } else {
            if (mode === 'reply_draft') {
                input.placeholder = 'Dán tin nhắn khách hỏi (Anh/Nga/Hàn/Ả Rập/Việt) để AI soạn câu trả lời chuẩn...';
            } else if (mode === 'quiz') {
                input.placeholder = 'Nhập câu trả lời xử lý tình huống của bạn (hoặc bấm "Ra bài tập tình huống")...';
            } else {
                input.placeholder = 'Nhập tình huống bạn chưa rõ, hỏi SOP, dán ảnh passport... (Enter để gửi)';
            }
        }
    }
}

function resetStaffChat() {
    staffChatHistory = [];
    const chatWindow = document.getElementById('staff-chat-window');
    if (chatWindow) {
        if (isKoreanUI) {
            const modeLabel = staffChatMode === 'reply_draft' ? '💬 고객 답장 작성' : staffChatMode === 'quiz' ? '🎯 실전 모의훈련' : '🎓 SOP / 상황 Q&A';
            chatWindow.innerHTML = `
                <div class="staff-msg bot">
                    <div class="staff-msg-content">
                        🔄 새로운 교육 / 질의응답 세션을 시작했습니다 (현재 모드: <strong>${modeLabel}</strong>). 궁금한 규정이나 고객 상황을 입력해 주세요!
                    </div>
                </div>
            `;
        } else if (isEnglishUI) {
            const modeLabel = staffChatMode === 'reply_draft' ? '💬 Draft Client Reply' : staffChatMode === 'quiz' ? '🎯 Practice Scenario' : '🎓 SOP / Case Q&A';
            chatWindow.innerHTML = `
                <div class="staff-msg bot">
                    <div class="staff-msg-content">
                        🔄 Started a new training / Q&A session (current mode: <strong>${modeLabel}</strong>). Ask any unclear question or scenario!
                    </div>
                </div>
            `;
        } else {
            chatWindow.innerHTML = `
                <div class="staff-msg bot">
                    <div class="staff-msg-content">
                        🔄 Đã bắt đầu phiên đào tạo / hỏi đáp mới (chế độ hiện tại: <strong>${staffChatMode === 'reply_draft' ? '💬 Soạn tin trả lời khách' : staffChatMode === 'quiz' ? '🎯 Luyện tập tình huống' : '🎓 Hỏi tình huống / SOP'}</strong>). Bạn hãy nhập câu hỏi hoặc tình huống nhé!
                    </div>
                </div>
            `;
        }
    }
}

function startQuizScenario() {
    setStaffChatMode('quiz');
    if (isKoreanUI) {
        quickAskStaff('Easy Trip & Visa의 창구 상담 또는 국경 현장에서 발생할 수 있는 실전 시나리오 1가지를 출제해 주세요.');
    } else if (isEnglishUI) {
        quickAskStaff('Give me 1 realistic front-desk or border-checkpoint scenario at Easy Trip & Visa to practice handling.');
    } else {
        quickAskStaff('Hãy ra cho tôi 1 tình huống thực tế khó vừa phải tại quầy hoặc cửa khẩu Easy Trip & Visa để tôi tập xử lý.');
    }
}

function copyStaffBotReply(btnEl) {
    const msgEl = btnEl.closest('.staff-msg.bot');
    const raw = msgEl ? (msgEl.dataset.rawText || msgEl.innerText) : '';
    if (!raw) return;
    navigator.clipboard.writeText(raw).then(() => {
        const prev = btnEl.textContent;
        btnEl.textContent = uiText('✅ Đã chép', '✅ Copied', '✅ 복사됨');
        setTimeout(() => { btnEl.textContent = prev; }, 1500);
    });
}

function autoResizeStaffInput(el) {
    el.style.height = 'auto';
    el.style.height = (el.scrollHeight) + 'px';
}

function handleStaffFileSelect(input) {
    const files = Array.from(input.files);
    processStaffFiles(files);
    input.value = ''; // Reset file input
}

function processStaffFiles(files) {
    files.forEach(file => {
        if (staffAttachments.length >= 5) {
            showNotification(uiText("Chỉ được đính kèm tối đa 5 tệp tin.", "Maximum 5 attachments allowed.", "파일은 최대 5개까지 첨부할 수 있습니다."), "warning");
            return;
        }
        
        const fileId = 'staff-file-' + Date.now() + '-' + Math.round(Math.random() * 100000);
        const isImage = file.type.startsWith('image/');
        
        const attachment = {
            id: fileId,
            file: file,
            name: file.name,
            type: file.type,
            size: file.size,
            url: '',
            uploaded: false
        };
        
        staffAttachments.push(attachment);
        renderStaffPreviews();
        
        if (isBackendOnline) {
            uploadStaffFileToServer(attachment);
        } else {
            // Simulated upload for sandbox
            setTimeout(() => {
                attachment.url = URL.createObjectURL(file);
                attachment.uploaded = true;
                renderStaffPreviews();
            }, 300);
        }
    });
}

async function uploadStaffFileToServer(attachment) {
    const formData = new FormData();
    formData.append('file', attachment.file);
    
    try {
        const response = await fetch(`${BACKEND_URL}/api/staff/media`, {
            method: 'POST',
            body: formData
        });
        const data = await response.json();
        if (data.success) {
            attachment.url = data.url;
            attachment.uploaded = true;
        } else {
            showNotification(uiText("Lỗi tải tệp: ", "File upload error: ", "파일 업로드 오류: ") + (data.message || ''), "warning");
            removeStaffAttachment(attachment.id);
        }
    } catch (e) {
        console.error("Upload error, using local url instead", e);
        attachment.url = URL.createObjectURL(attachment.file);
        attachment.uploaded = true;
    }
    renderStaffPreviews();
}

function renderStaffPreviews() {
    const previewArea = document.getElementById('staff-chat-attachment-preview');
    if (!previewArea) return;
    
    if (staffAttachments.length === 0) {
        previewArea.style.display = 'none';
        previewArea.innerHTML = '';
        return;
    }
    
    previewArea.style.display = 'flex';
    let html = '';
    const removeTitle = uiText('Xóa', 'Remove', '삭제');
    staffAttachments.forEach(att => {
        const isImg = att.type.startsWith('image/');
        const opacity = att.uploaded ? '1' : '0.5';
        const loadingIndicator = att.uploaded ? '' : '<span style="font-size:0.55rem; color:var(--warning); margin-left:2px;">...</span>';
        
        let previewIconHtml = '';
        if (isImg) {
            const imgUrl = att.url || URL.createObjectURL(att.file);
            previewIconHtml = `<img src="${imgUrl}" class="staff-preview-thumbnail" />`;
        } else {
            let icon = '📁';
            if (att.name.endsWith('.pdf')) icon = '📕';
            else if (att.name.endsWith('.xlsx') || att.name.endsWith('.xls')) icon = '📗';
            else if (att.name.endsWith('.docx') || att.name.endsWith('.doc')) icon = '📘';
            else if (att.name.endsWith('.zip') || att.name.endsWith('.rar')) icon = '🗂️';
            previewIconHtml = `<span class="staff-preview-doc-icon">${icon}</span>`;
        }
        
        html += `
        <div class="staff-preview-badge" id="preview-${att.id}" style="opacity: ${opacity};">
            ${previewIconHtml}
            <span class="staff-preview-name" title="${att.name}">${att.name}</span>
            ${loadingIndicator}
            <button class="staff-preview-remove" onclick="removeStaffAttachment('${att.id}')" title="${removeTitle}">×</button>
        </div>
        `;
    });
    previewArea.innerHTML = html;
}

function removeStaffAttachment(id) {
    const index = staffAttachments.findIndex(att => att.id === id);
    if (index !== -1) {
        const att = staffAttachments[index];
        if (att.url && att.url.startsWith('blob:')) {
            URL.revokeObjectURL(att.url);
        }
        staffAttachments.splice(index, 1);
    }
    renderStaffPreviews();
}

function setupStaffChatDragAndDrop() {
    const chatWindow = document.getElementById('staff-chat-window');
    if (!chatWindow) return;
    
    ['dragenter', 'dragover'].forEach(eventName => {
        chatWindow.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            chatWindow.classList.add('drag-over');
        }, false);
    });
    
    ['dragleave', 'drop'].forEach(eventName => {
        chatWindow.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            chatWindow.classList.remove('drag-over');
        }, false);
    });
    
    chatWindow.addEventListener('drop', (e) => {
        const dt = e.dataTransfer;
        const files = Array.from(dt.files);
        if (files.length > 0) {
            processStaffFiles(files);
        }
    }, false);
}

function setupStaffChatPaste() {
    const input = document.getElementById('staff-chat-input');
    if (!input) return;
    
    input.addEventListener('paste', (e) => {
        const items = (e.clipboardData || e.originalEvent.clipboardData).items;
        const files = [];
        for (const item of items) {
            if (item.kind === 'file') {
                const file = item.getAsFile();
                if (file) {
                    files.push(file);
                }
            }
        }
        if (files.length > 0) {
            e.preventDefault();
            processStaffFiles(files);
        }
    });
}

function handleStaffChatTextareaKey(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        sendStaffChatMessage();
    }
}

function appendStaffMessage(chatWindow, sender, text, attachmentsList = []) {
    const msgDiv = document.createElement('div');
    msgDiv.className = `staff-msg ${sender}`;
    if (text) {
        msgDiv.dataset.rawText = text;
    }
    
    let contentHtml = '';
    if (text) {
        contentHtml += `<div class="staff-msg-content">${formatMarkdown(text)}</div>`;
    }
    
    if (attachmentsList.length > 0) {
        let attachmentsHtml = '<div class="staff-message-attachments" style="margin-top: 5px; display: flex; flex-direction: column; gap: 6px;">';
        attachmentsList.forEach(att => {
            const isImg = att.type.startsWith('image/');
            if (isImg) {
                attachmentsHtml += `<img src="${att.url}" class="staff-msg-image" onclick="window.open('${att.url}')" />`;
            } else {
                let icon = '📁';
                if (att.name.endsWith('.pdf')) icon = '📕';
                else if (att.name.endsWith('.xlsx') || att.name.endsWith('.xls')) icon = '📗';
                else if (att.name.endsWith('.docx') || att.name.endsWith('.doc')) icon = '📘';
                else if (att.name.endsWith('.zip') || att.name.endsWith('.rar')) icon = '🗂️';
                
                let sizeStr = '';
                if (att.size) {
                    const kb = att.size / 1024;
                    sizeStr = kb > 1024 ? (kb / 1024).toFixed(1) + ' MB' : kb.toFixed(0) + ' KB';
                }
                
                attachmentsHtml += `
                <a href="${att.url}" target="_blank" class="staff-file-card">
                    <span class="staff-file-icon">${icon}</span>
                    <span class="staff-file-info">
                        <div class="staff-file-name">${att.name}</div>
                        <div class="staff-file-meta">${sizeStr || uiText('Tài liệu', 'Document', '문서')}</div>
                    </span>
                    <span class="staff-file-download">📥</span>
                </a>`;
            }
        });
        attachmentsHtml += '</div>';
        contentHtml += attachmentsHtml;
    }

    if (sender === 'bot' && text) {
        contentHtml += `
        <div class="staff-msg-actions">
            <button class="staff-copy-msg-btn" onclick="copyStaffBotReply(this)">${uiText('📋 Sao chép', '📋 Copy', '📋 복사')}</button>
        </div>`;
    }
    
    msgDiv.innerHTML = contentHtml;
    chatWindow.appendChild(msgDiv);
    chatWindow.scrollTop = chatWindow.scrollHeight;
}

function sendStaffChatMessage() {
    const input = document.getElementById('staff-chat-input');
    const chatWindow = document.getElementById('staff-chat-window');
    if (!input || !chatWindow) return;
    
    const question = input.value.trim();
    if (!question && staffAttachments.length === 0) return;
    
    const currentAttachments = [...staffAttachments];
    const historySnapshot = staffChatHistory.slice(-10);
    
    appendStaffMessage(chatWindow, 'user', question, currentAttachments);
    
    input.value = '';
    input.style.height = 'auto';
    staffAttachments = [];
    renderStaffPreviews();
    
    const botMsgDiv = document.createElement('div');
    botMsgDiv.className = 'staff-msg bot typing-indicator';
    botMsgDiv.innerHTML = uiText(
        '<span style="font-style: italic; color: var(--text-secondary);">🤖 Mentor AI đang phân tích tình huống...</span>',
        '<span style="font-style: italic; color: var(--text-secondary);">🤖 AI Mentor is analyzing the scenario...</span>',
        '<span style="font-style: italic; color: var(--text-secondary);">🤖 한국어 AI 멘토가 상황을 분석하고 있습니다...</span>'
    );
    chatWindow.appendChild(botMsgDiv);
    chatWindow.scrollTop = chatWindow.scrollHeight;

    const apiAttachments = currentAttachments.map(att => ({
        url: att.url,
        filename: att.name,
        content_type: att.type
    }));

    fetch(`${BACKEND_URL}/api/staff/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            question: question,
            history: historySnapshot,
            mode: staffChatMode,
            staff_lang: isKoreanUI ? 'ko' : (isEnglishUI ? 'en' : 'vi'),
            attachments: apiAttachments
        })
    })
    .then(res => {
        if (!res.ok) throw new Error("HTTP error " + res.status);
        return res.json();
    })
    .then(data => {
        if (botMsgDiv.parentNode) chatWindow.removeChild(botMsgDiv);
        let replyText = '';
        const isApiErr = data.answer && (
            data.answer.startsWith('🤖 Không thể kết nối với AI') ||
            data.answer.startsWith('🤖 Unable to connect to AI') ||
            data.answer.startsWith('🤖 AI 서버에 연결할 수 없습니다')
        );
        if (data.success && data.answer && !isApiErr) {
            replyText = data.answer;
        } else {
            replyText = getLocalStaffAnswer(question, staffChatMode);
        }
        appendStaffMessage(chatWindow, 'bot', replyText);
        if (question) staffChatHistory.push({ role: 'user', content: question });
        if (replyText) staffChatHistory.push({ role: 'assistant', content: replyText });
        if (staffChatHistory.length > 12) staffChatHistory = staffChatHistory.slice(-12);
    })
    .catch(err => {
        console.warn("⚠️ Staff AI API Error, falling back to local keywords:", err);
        if (botMsgDiv.parentNode) chatWindow.removeChild(botMsgDiv);
        const localAnswer = getLocalStaffAnswer(question, staffChatMode);
        appendStaffMessage(chatWindow, 'bot', localAnswer);
        if (question) staffChatHistory.push({ role: 'user', content: question });
        if (localAnswer) staffChatHistory.push({ role: 'assistant', content: localAnswer });
        if (staffChatHistory.length > 12) staffChatHistory = staffChatHistory.slice(-12);
    });
}

function getLocalStaffAnswer(question, mode = 'training') {
    if (isKoreanUI) {
        const qKoLow = (question || '').toLowerCase();
        if (mode === 'quiz' && (qKoLow.includes('시나리오') || qKoLow.includes('모의훈련') || qKoLow.includes('문제') || qKoLow.includes('quiz'))) {
            return `🎯 **실전 모의훈련 문제 (오프라인 모드):**
한국인 고객이 메시지를 보냈습니다: *"안녕하세요, 나트랑에서 90일 라오스(보이) 비자런 하려고 합니다. 예전에 여기서 한 번 이용한 적이 있는 것 같은데 할인 되나요? 그리고 회사 경비 처리 때문에 세금계산서도 필요합니다!"*
👉 **직원 미션 (12단계 협업 기준):**
1. 고객의 기존 이용 여부 할인은 직원이 바로 결정할 수 있나요? 운영팀과 어떻게 확인해야 하나요?
2. 세금계산서 요청 시 \`babysittervietnam.com/visa/ko/\` 정가(4,000,000 VND)에 얼마를 추가해야 하며, **BIDV 개인 계좌**와 **VCB 법인 계좌** 중 어디로 안내해야 하나요?
3. 결제 확인 후 영수증 전달 및 출발 당일 **약 14:00** 차량번호·익일 **08:00** 출국 스탬프 안내는 어떻게 진행하나요?`;
        }
        let bestKo = '';
        let bestKoScore = 0;
        for (const item of staffAIDatabaseKo) {
            let s = 0;
            for (const kw of item.keywords) {
                if (qKoLow.includes(kw.toLowerCase())) s += 1;
            }
            if (s > bestKoScore) {
                bestKoScore = s;
                bestKo = item.answer;
            }
        }
        if (bestKo) return bestKo;
        return `🤖 현재 오프라인 키워드 조회 모드로 동작 중입니다 (AI 백엔드 미연결).
다음 키워드로 질문해 보세요: *"/korean 요금표"*, *"계좌 BIDV VCB +8%"*, *"12단계 협업"*, *"기존 고객 할인"*, *"좌석 배치도 스탬프"*, *"실제 고객 FAQ"*!`;
    }

    if (isEnglishUI) {
        if (mode === 'quiz' && (question.toLowerCase().includes('scenario') || question.toLowerCase().includes('practice') || question.toLowerCase().includes('quiz'))) {
            return `🎯 **PRACTICE SCENARIO (OFFLINE MODE):**
A **Kazakhstan** citizen messages you: *"Hi, my visa expires in 4 days. I'm in Nha Trang and want to take the Laos Bo Y 90-day bus with my 6-year-old child."*
👉 **Your Tasks:**
1. Can this client take the Laos (Bo Y) bus? Which route MUST they take instead?
2. What is the total price (check /russian vs /english website tier)?
3. Do they need an A4 printout or is a mobile PDF accepted at that border?`;
        }
        let bestEn = '';
        let bestEnScore = 0;
        const qLow = question.toLowerCase();
        for (const item of staffAIDatabaseEn) {
            let s = 0;
            for (const kw of item.keywords) {
                if (qLow.includes(kw.toLowerCase())) s += 1;
            }
            if (s > bestEnScore) {
                bestEnScore = s;
                bestEn = item.answer;
            }
        }
        if (bestEn) return bestEn;
        return `🤖 Currently using offline lookup (AI backend unreachable).
Try keywords like: *"4 website pricing"*, *"wrong stamp 45D"*, *"08:00 late"*, *"weekend & 100% refund"*, *"seat map white yellow"*, *"VCB / VRB / USDT"*!`;
    }

    if (mode === 'quiz' && removeVietnameseTones(question).toLowerCase().includes('tinh huong')) {
        return `🎯 **BÀI TẬP TÌNH HUỐNG MẪU (CHẾ ĐỘ OFFLINE):**
Khách quốc tịch **Kazakhstan** nhắn tin: *"Xin chào, visa của tôi sắp hết hạn sau 4 ngày. Tôi đang ở Nha Trang và muốn đi xe sang Lào Bờ Y gói 90 ngày, có mang theo con 6 tuổi."*
👉 **Câu hỏi cho bạn:**
1. Khách này đi tuyến nào? Có đi Lào Bờ Y được không?
2. Báo tổng chi phí là bao nhiêu tiền (theo bảng giá \`/russian\` hoặc \`/english\`)?
3. Nhắn lại cho khách như thế nào và cần dặn in giấy A4 hay dùng PDF?`;
    }

    let answerText = '';
    const cleanQuestion = removeVietnameseTones(question).toLowerCase();
    
    // Score keywords so multi-keyword queries hit the best entry
    let bestScore = 0;
    for (const item of staffAIDatabase) {
        let score = 0;
        for (const kw of item.keywords) {
            const cleanKw = removeVietnameseTones(kw).toLowerCase();
            if (cleanQuestion.includes(cleanKw)) {
                score += 1;
            }
        }
        if (score > bestScore) {
            bestScore = score;
            answerText = item.answer;
        }
    }
    
    if (!answerText) {
        answerText = `🤖 Hiện đang dùng bộ tra cứu ngoại tuyến nên chưa phân tích được chi tiết câu hỏi tự do này.
Bạn có thể hỏi các tình huống như: *"bảng giá 4 website"*, *"nhầm dấu 45D"*, *"gửi dấu trễ >08:00"*, *"cuối tuần & hoàn tiền 100%"*, *"sơ đồ ghế trắng vàng"*, *"thanh toán VCB / VRB / USDT"*, hoặc kiểm tra kết nối AI Backend!`;
    }
    return answerText;
}

function handleStaffChatKey(event) {
    if (event.key === 'Enter') {
        sendStaffChatMessage();
    }
}

function quickAskStaff(question) {
    const input = document.getElementById('staff-chat-input');
    if (input) {
        input.value = question;
        autoResizeStaffInput(input);
        sendStaffChatMessage();
    }
}

// Hàm chuẩn hoá chuỗi tiếng Việt không dấu để so khớp
function removeVietnameseTones(str) {
    if (!str) return '';
    str = str.replace(/à|á|ạ|ả|ã|â|ầ|ấ|ậ|ẩ|ẫ|ă|ằ|ắ|ặ|ẳ|ẵ/g,"a"); 
    str = str.replace(/è|é|ẹ|ẻ|ẽ|ê|ề|ế|ệ|ể|ễ/g,"e"); 
    str = str.replace(/ì|í|ị|ỉ|ĩ/g,"i"); 
    str = str.replace(/ò|ó|ọ|ỏ|õ|ô|ồ|ố|ộ|ổ|ỗ|ơ|ờ|ớ|ợ|ở|ỡ/g,"o"); 
    str = str.replace(/ù|ú|ụ|ủ|ũ|ư|ừ|ứ|ự|ử|ữ/g,"u"); 
    str = str.replace(/ỳ|ý|ỵ|ỷ|ỹ/g,"y"); 
    str = str.replace(/đ/g,"d");
    str = str.replace(/À|Á|Ạ|Ả|Ã|Â|Ầ|Ấ|Ậ|Ẩ|Ẫ|Ă|Ằ|Ắ|Ặ|Ẳ|Ẵ/g, "A");
    str = str.replace(/È|É|Ẹ|Ẻ|Ẽ|Ê|Ề|Ế|Ệ|Ể|Ễ/g, "E");
    str = str.replace(/Ì|Í|Ị|Ỉ|Ĩ/g, "I");
    str = str.replace(/Ò|Ó|Ọ|Ỏ|Õ|Ô|Ồ|Ố|Ộ|Ổ|Ỗ|Ơ|Ờ|Ớ|Ợ|Ở|Ỡ/g, "O");
    str = str.replace(/Ù|Ú|Ụ|Ủ|Ũ|Ư|Ừ|Ứ|Ự|Ử|Ữ/g, "U");
    str = str.replace(/Ỳ|Ý|Ỵ|Ỷ|Ỹ/g, "Y");
    str = str.replace(/Đ/g, "D");
    // Remove extra spaces
    str = str.replace(/\s+/g, ' ');
    return str.trim();
}

// Hàm kiểm tra quốc tịch có được miễn thị thực vào Việt Nam hay không
function isVietnamVisaExempt(nationality) {
    if (!nationality) return false;
    const norm = removeVietnameseTones(nationality).toLowerCase();
    // Danh sách các quốc tịch miễn thị thực đơn phương/song phương vào Việt Nam
    const exemptList = [
        'nga', 'russia', 'han quoc', 'korea', 'nhat ban', 'japan', 'belarus',
        'anh', 'united kingdom', 'uk', 'phap', 'france', 'duc', 'germany',
        'y', 'italy', 'tay ban nha', 'spain', 'dan mach', 'denmark',
        'thuy dien', 'sweden', 'na uy', 'norway', 'phan lan', 'finland',
        'singapore', 'thailan', 'thai lan', 'malaysia', 'philippin', 'indonesia',
        'myanmar', 'brunei', 'campuchia', 'cambodia', 'lao',
        '러시아', '한국', '대한민국', '일본', '벨라루스', '영국', '프랑스', '독일',
        '이탈리아', '스페인', '덴마크', '스웨덴', '노르웨이', '핀란드',
        '싱가포르', '태국', '말레이시아', '필리핀', '인도네시아', '미얀마', '브루나이', '캄보디아', '라오스'
    ];
    return exemptList.some(kw => norm.includes(kw));
}


