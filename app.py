import streamlit as st
import streamlit.components.v1 as components
import gspread
import pandas as pd
import datetime
import inspect
import re
from functools import lru_cache
from google.oauth2.credentials import Credentials

# ==========================================
# 1. 시스템 및 시트 설정
# ==========================================
st.set_page_config(page_title="외부생산업체 알레르기 취합 시스템", layout="wide")

try:
    SHEET_ID = st.secrets["GOOGLE_SHEET_ID"]
except KeyError as e:
    st.error(f"⚠️ 시스템 설정 오류: Streamlit Secrets에 {e} 값이 설정되지 않았습니다.")
    st.stop()

ADMIN_PASSWORD = "2082"

SUBMISSION_SHEET_NAME = "제출내역"
MASTER_SHEET_CANDIDATES = ("외부업체 명단", "외부제품 명단")

# 구글 시트 '제출내역' A1:J1 (10개 컬럼 — 원재료명 제외, 알레르기 전용)
SUBMISSION_HEADERS = [
    "외부생산업체명",
    "공통혼입_1최신(22종)",
    "공통혼입_2신규추가(4종)",
    "공통혼입_최종표기문구",
    "제품명",
    "식품유형",
    "현행알레르기_함유(22종)",
    "신규알레르기_함유(4종)",
    "최종알레르기_함유표시",
    "제출일시"
]

FOOD_TYPES = [
    "선택하세요 (검색 가능)",

    # 1. 과자류, 빵류 또는 떡류
    "과자", "캔디류", "추잉껌", "빵류", "떡류",

    # 2. 빙과류
    "아이스크림", "저지방아이스크림", "아이스밀크", "샤베트", "비유지방아이스크림",
    "아이스크림믹스", "저지방아이스크림믹스", "아이스밀크믹스", "샤베트믹스", "비유지방아이스크림믹스",
    "빙과", "식용얼음", "어업용얼음",

    # 3. 코코아가공품류 또는 초콜릿류
    "코코아매스", "코코아버터", "코코아분말", "기타 코코아가공품",
    "초콜릿", "밀크초콜릿", "화이트초콜릿", "준초콜릿", "초콜릿가공품",

    # 4. 당류
    "설탕", "기타설탕", "당시럽류", "올리고당", "올리고당가공품",
    "포도당", "과당", "기타과당", "물엿", "기타엿", "덱스트린", "당류가공품",

    # 5. 잼류
    "잼", "기타잼",

    # 6. 두부류 또는 묵류
    "두부", "유바", "가공두부", "묵류",

    # 7. 식용유지류
    "콩기름(대두유)", "옥수수기름(옥배유)", "채종유(유채유 또는 카놀라유)",
    "미강유(현미유)", "참기름", "추출참깨유", "들기름", "추출들깨유",
    "홍화유(사플라워유 또는 잇꽃유)", "해바라기유", "목화씨기름(면실유)",
    "땅콩기름(낙화생유)", "올리브유", "팜유류", "야자유", "고추씨기름",
    "기타식물성유지", "어유", "기타동물성유지", "혼합식용유", "향미유",
    "가공유지", "쇼트닝", "마가린", "모조치즈", "식물성크림",
    "기타 식용유지가공품",

    # 8. 면류
    "생면", "숙면", "건면", "유탕면",

    # 9. 음료류
    "침출차", "액상차", "고형차", "커피", "농축과·채즙(또는 과·채분)",
    "과·채주스", "과·채음료", "탄산음료", "탄산수", "원액두유",
    "가공두유", "유산균음료", "효모음료", "기타발효음료",
    "인삼·홍삼음료", "혼합음료", "음료베이스",

    # 10. 특수영양식품
    "영아용 조제유", "성장기용 조제유",
    "영아전기용 조제식", "영아후기용 조제식", "유아기용 조제식",
    "영·유아용 이유식", "체중조절용 조제식품", "임산·수유부용식품",
    "고령자용 영양조제식품",

    # 11. 특수의료용도식품
    "일반 환자용 균형영양조제식품", "당뇨환자용 영양조제식품",
    "신장질환자용 영양조제식품", "장질환자용 단백가수분해 영양조제식품",
    "암환자용 영양조제식품", "고혈압환자용 영양조제식품",
    "폐질환자용 영양조제식품", "간경변환자용 영양조제식품",
    "열량 및 영양공급용 식품", "연하곤란자용 점도조절 식품",
    "수분 및 전해질 보충용 조제식품", "선천성대사질환자용조제식품",
    "영·유아용 특수조제식품", "기타환자용 영양조제식품",
    "당뇨환자용 식단형 식품", "신장질환자용 식단형 식품",
    "암환자용 식단형 식품", "고혈압환자용 식단형 식품",

    # 12. 장류
    "한식메주", "개량메주", "한식간장", "양조간장", "산분해간장",
    "효소분해간장", "혼합간장", "한식된장", "된장", "고추장",
    "춘장", "청국장", "혼합장", "기타장류",

    # 13. 조미식품
    "발효식초", "희석초산", "소스", "마요네즈", "토마토케첩",
    "복합조미식품", "카레(커리)분", "카레(커리)", "고춧가루",
    "실고추", "천연향신료", "향신료조제품", "천일염",
    "재제소금(재제조소금)", "태움·용융소금", "정제소금",
    "기타소금", "가공소금",

    # 14. 절임류 또는 조림류
    "김치", "김칫속", "절임식품", "당절임", "조림류",

    # 15. 주류
    "탁주", "약주", "청주", "맥주", "과실주", "소주", "위스키",
    "브랜디", "일반증류주", "리큐르", "기타 주류", "주정",

    # 16. 농산가공식품류
    "전분", "전분가공품", "밀가루", "영양강화 밀가루", "땅콩버터",
    "땅콩 또는 견과류가공품", "시리얼류", "찐쌀", "효소식품",
    "과·채가공품", "곡류가공품", "두류가공품", "서류가공품",
    "기타 농산가공품",

    # 17. 식육가공품 및 포장육
    "햄", "생햄", "프레스햄", "혼합프레스햄",
    "소시지", "발효소시지", "혼합소시지", "베이컨",
    "건조저장육", "양념육", "분쇄가공육제품", "갈비가공품", "식육케이싱",
    "식육추출가공품", "식용우지", "식용돈지", "식육간편조리세트",
    "식육함유가공품", "포장육",

    # 18. 알가공품류
    "전란액", "난황액", "난백액", "전란분", "난황분", "난백분",
    "알가열제품", "피단", "알함유가공품",

    # 19. 유가공품류
    "우유", "저지방우유", "무지방우유",
    "환원유", "환원저지방우유", "환원무지방우유",
    "강화우유", "유산균첨가우유", "유산균첨가저지방우유", "유산균첨가무지방우유",
    "유당분해우유", "유당분해저지방우유", "유당분해무지방우유",
    "가공유", "저지방가공유", "무지방가공유", "산양유",
    "발효유", "농후발효유", "크림발효유", "농후크림발효유", "발효버터유", "발효유분말",
    "버터유", "농축우유", "탈지농축우유", "가당연유", "가당탈지연유", "가공연유",
    "유크림", "가공유크림", "버터", "가공버터", "버터오일",
    "자연치즈", "가공치즈",
    "전지분유", "탈지분유", "가당분유", "혼합분유",
    "유청", "농축유청", "유청단백분말", "유당", "유단백가수분해식품", "유함유가공품",

    # 20. 수산가공식품류
    "어육살", "연육", "어육반제품", "어묵", "어육소시지",
    "기타 어육가공품", "젓갈", "양념젓갈", "액젓", "조미액젓",
    "조미건어포", "건어포", "기타 건포류",
    "가공김(조미김 또는 구운김)", "한천", "기타 수산물가공품",

    # 21. 동물성가공식품류
    "기타식육 또는 기타알", "기타동물성가공식품", "곤충가공식품",
    "자라분말", "자라분말제품", "자라유제품", "추출가공식품",

    # 22. 벌꿀 및 화분가공품류
    "벌집꿀", "벌꿀", "사양벌집꿀", "사양벌꿀", "로열젤리",
    "로열젤리제품", "가공화분", "화분함유제품",

    # 23. 즉석식품류
    "생식제품", "생식함유제품", "즉석섭취식품", "신선편의식품",
    "즉석조리식품", "간편조리세트", "만두", "만두피",

    # 24. 기타식품류
    "캡슐류", "효모식품", "기타가공품",

    # 25. 식품첨가물 및 혼합제제류
    "식품첨가물", "화학적합성품 식품첨가물", "천연첨가물", "혼합제제 식품첨가물",
    "영양강화제", "L-글루탐산나트륨제제", "면류첨가알칼리제", "발색제제",
    "보존료제제", "사카린나트륨제제", "타르색소제제",
    "팽창제제", "향료", "향료제제", "혼합제제",

    # 26. 건강기능식품 및 원료
    "건강기능식품", "건강기능식품원료"
]

NONE_OPTION = "🟩 해당없음 (안전)"
CROSS_NONE_OPTION = "🟩 해당없음"

# 현행 법정 알레르기 유발물질 22종 (조개류, 굴, 전복, 홍합 각각 개별 분리)
CURRENT_ALLERGENS_22 = [
    NONE_OPTION,
    "난류(가금류)", "우유", "메밀", "땅콩", "대두", "밀", "고등어", "게", "새우",
    "돼지고기", "복숭아", "토마토", "아황산류", "호두", "닭고기", "쇠고기", "오징어",
    "조개류", "굴", "전복", "홍합", "잣"
]

# 신규 추가 알레르기 유발물질 4종 (합계 26종)
NEW_ALLERGENS_4 = [
    NONE_OPTION,
    "참깨", "들깨", "아몬드", "캐슈넛"
]

# 공통 혼입 선택지 분리:
# - 1. 최신 혼입 알레르기: 현행 22종 상시 노출
# - 2. 신규 추가 혼입 알레르기: 신규 4종 상시 노출
LATEST_CROSS_ALLERGENS = [CROSS_NONE_OPTION] + CURRENT_ALLERGENS_22[1:]
NEW_CROSS_ALLERGENS = [CROSS_NONE_OPTION] + NEW_ALLERGENS_4[1:]


def get_google_creds():
    try:
        creds = Credentials(
            token=None,
            refresh_token=st.secrets["google_oauth"]["refresh_token"],
            token_uri="https://oauth2.googleapis.com/token",
            client_id=st.secrets["google_oauth"]["client_id"],
            client_secret=st.secrets["google_oauth"]["client_secret"]
        )
        return creds
    except Exception as e:
        st.error(f"구글 인증 로드 실패: {e}")
        return None


# ==========================================
# 2. 구글 시트 통신 함수
# ==========================================
def get_submission_worksheet(sh):
    try:
        ws = sh.worksheet(SUBMISSION_SHEET_NAME)
    except Exception:
        ws = sh.sheet1
    first_row = ws.row_values(1)
    if not first_row:
        ws.append_row(SUBMISSION_HEADERS)
    return ws


def append_rows_to_sheet(rows_data):
    """제출된 전체 제품 데이터를 단 1회 API 호출로 구글 시트에 일괄 저장합니다."""
    try:
        creds = get_google_creds()
        gc = gspread.authorize(creds)
        sh = gc.open_by_key(SHEET_ID)
        worksheet = get_submission_worksheet(sh)
        worksheet.append_rows(rows_data, value_input_option="USER_ENTERED")
        return True
    except Exception as e:
        return str(e)


@st.cache_data(ttl=120)
def load_submission_data():
    try:
        creds = get_google_creds()
        gc = gspread.authorize(creds)
        sh = gc.open_by_key(SHEET_ID)
        worksheet = get_submission_worksheet(sh)
        records = worksheet.get_all_records()
        df_s = pd.DataFrame(records)
        if not df_s.empty:
            df_s.columns = [str(c).strip() for c in df_s.columns]
        return df_s
    except Exception:
        return pd.DataFrame()


def standardize_vendor_master(df_m):
    """
    구매팀 등에서 받은 외부업체 명단 시트('외부업체 명단' 또는 '외부제품 명단')의 컬럼을 표준화합니다.
    업체명만 1열로 붙여넣거나 업체명+제품명+비고 형태로 붙여넣어도 모두 자동 인식합니다.
    """
    if df_m is None or df_m.empty:
        return pd.DataFrame()
    df_m = df_m.copy()
    df_m.columns = [str(c).strip() for c in df_m.columns]

    if "업체명" not in df_m.columns:
        found_v_col = None
        for cand in ("외부생산업체명", "제조원", "제조업체", "제조사", "생산처", "거래처명", "협력업체명", "업체", "상호", "상호명"):
            if cand in df_m.columns:
                found_v_col = cand
                break
        if found_v_col:
            df_m["업체명"] = df_m[found_v_col]
        elif len(df_m.columns) >= 1:
            df_m["업체명"] = df_m[df_m.columns[0]]
        else:
            df_m["업체명"] = ""

    if "생산제품명" not in df_m.columns:
        found_p_col = None
        for cand in ("생산제품명(선택)", "납품제품명(선택)", "납품제품명", "제품명", "품목명", "완제품명", "상품명", "품명"):
            if cand in df_m.columns:
                found_p_col = cand
                break
        df_m["생산제품명"] = df_m[found_p_col] if found_p_col else ""

    if "비고" not in df_m.columns:
        df_m["비고"] = ""

    df_m["업체명"] = df_m["업체명"].fillna("").astype(str).str.strip()
    df_m["생산제품명"] = df_m["생산제품명"].fillna("").astype(str).str.strip()
    df_m["비고"] = df_m["비고"].fillna("").astype(str).str.strip()

    df_m = df_m[df_m["업체명"] != ""].reset_index(drop=True)
    return df_m


@st.cache_data(ttl=180)
def load_vendor_master_data():
    try:
        creds = get_google_creds()
        gc = gspread.authorize(creds)
        sh = gc.open_by_key(SHEET_ID)
        ws = None
        for tab_nm in MASTER_SHEET_CANDIDATES:
            try:
                ws = sh.worksheet(tab_nm)
                break
            except Exception:
                continue
        if ws is None:
            return pd.DataFrame()

        raw_values = ws.get_all_values()
        if not raw_values or len(raw_values) < 2:
            return pd.DataFrame()

        headers = [str(h).strip() if str(h).strip() else f"열{idx+1}" for idx, h in enumerate(raw_values[0])]
        rows = raw_values[1:]
        df_m = pd.DataFrame(rows, columns=headers)
        return standardize_vendor_master(df_m)
    except Exception:
        return pd.DataFrame()


# ==========================================
# 3. 범용 상호 정규화 헬퍼 함수 (동일 법인 매칭 룰 전체 보존)
# ==========================================
ENG_LETTER_PRON = {
    'a': '에이', 'b': '비', 'c': '씨', 'd': '디', 'e': '이', 'f': '에프',
    'g': '지', 'h': '에이치', 'i': '아이', 'j': '제이', 'k': '케이', 'l': '엘',
    'm': '엠', 'n': '엔', 'o': '오', 'p': '피', 'q': '큐', 'r': '알',
    's': '에스', 't': '티', 'u': '유', 'v': '브이', 'w': '더블유', 'x': '엑스',
    'y': '와이', 'z': '제트', '&': '엔'
}

KOR_PRON_TO_ENG = [
    ("더블유", "w"), ("에이치", "h"), ("엑스", "x"), ("에프", "f"), ("브이", "v"),
    ("와이", "y"), ("제트", "z"), ("제이", "j"), ("케이", "k"), ("에스", "s"),
    ("에이", "a"), ("아이", "i"), ("엠", "m"), ("엔", "n"), ("엘", "l"),
    ("알", "r"), ("비", "b"), ("씨", "c"), ("디", "d"), ("지", "g"),
    ("피", "p"), ("큐", "q"), ("티", "t")
]

GENERIC_CORP_SUFFIXES = (
    "인터내셔널", "인터내셔날", "인터내쇼날", "인터네셔널", "글로벌", "코퍼레이션", "트레이딩",
    "코리아", "산업", "상사", "통상", "무역", "유통", "물산", "화학", "케미칼", "케미컬",
    "바이오텍", "바이오켐", "바이오", "푸드텍", "푸드켐", "푸드", "식품", "향료", "제약",
    "상회", "농산", "축산", "수산", "에프엔비", "에프앤비", "유업", "유가공", "데어리",
    "international", "corporation", "trading", "global", "korea", "foods", "food", "fnb", "dairy"
)

IGNORE_PAREN_TAGS = {
    "주", "유", "합", "법인", "신규", "원료", "본사", "공장", "유지", "가공", "탈지",
    "냉장", "상온", "수입", "직거래", "인천세관장", "oem", "oem원료", "위탁"
}


def phonetic_korean_fold(s):
    """외래어 한글 표기 모음 편차 및 협동조합 약칭(농업협동조합->농협)을 표준 형태로 통일합니다."""
    if not s:
        return ""
    res = s.replace("농업협동조합", "농협")
    res = res.replace("인터내쇼날", "인터내셔널").replace("인터내셔날", "인터내셔널").replace("인터네셔널", "인터내셔널")
    res = res.replace("에치와이", "에이치와이").replace("에치엔", "에이치엔")
    res = res.replace("앤", "엔").replace("애", "에")
    return res


def spell_out_short_english(token):
    """영문 이니셜(1~4자 알파벳 및 &)을 표준 한글 발음으로 범용 변환합니다."""
    def repl(m):
        eng = m.group(0).lower()
        if len(eng) <= 4:
            return "".join(ENG_LETTER_PRON.get(ch, ch) for ch in eng)
        return eng
    return re.sub(r'[a-zA-Z&]+', repl, token)


def normalize_company_name(name, strip_parens=True, strip_branch=True):
    """법인 기호(농업/어업회사법인 포함), 언더바 부가태그, 사업장 접미사, 괄호 정보를 범용 제거합니다."""
    if pd.isna(name):
        return ""
    s = str(name).strip()
    s = re.sub(r'^(외부생산업체|생산업체|공급사|판매원|제조원|납품업체|거래처|상호명?)\s*[:：]\s*', '', s)
    s = s.replace("㈜", " ").replace("(주)", " ").replace("（주）", " ")
    s = s.replace("(유)", " ").replace("（유）", " ").replace("(합)", " ")
    s = re.sub(r'(농업회사법인|어업회사법인|영농조합법인|영어조합법인|주식회사|유한회사|유한책임회사|합자회사|합명회사)', ' ', s)
    s = re.sub(r'\b(co\.?,?\s*ltd\.?|corp\.?|inc\.?|llc|limited|company)\b', ' ', s, flags=re.IGNORECASE)
    if strip_branch:
        s = re.sub(r'_[^\s/]+', ' ', s)
    if strip_parens:
        s = re.sub(r'\([^)]*\)', ' ', s)
        s = re.sub(r'\[[^\]]*\]', ' ', s)
    if strip_branch:
        s = re.sub(r'(인천공장|제천공장|안산공장|천안공장|아산공장|평택공장|음성공장|진천공장|정읍공장|원주공장|제\d+공장)', ' ', s)
        s = re.sub(r'[\s_]+([가-힣]{1,4})?(제?\d+)?(공장|지점|사업소|물류센터|연구소)\b', ' ', s)
    s = re.sub(r'[^가-힣a-zA-Z0-9&]', '', s).lower()
    return s


@lru_cache(maxsize=32768)
def extract_company_keys(raw_name):
    """상호명에서 주 식별키(슬래시 공동거래처 분리 포함)와 보조 어근키를 추출합니다."""
    if pd.isna(raw_name) or not str(raw_name).strip():
        return frozenset(), frozenset()
    s_all = str(raw_name).strip()
    s_parts = [p.strip() for p in s_all.split('/') if p.strip()]

    primary_keys = set()
    stem_keys = set()

    for s in s_parts:
        raw_candidates = set()
        c1 = normalize_company_name(s, strip_parens=True, strip_branch=True)
        c2 = normalize_company_name(s, strip_parens=False, strip_branch=True)
        if c1:
            raw_candidates.add(c1)
        if c2:
            raw_candidates.add(c2)

        for pm in re.finditer(r'\(([^)]+)\)', s):
            inside = pm.group(1).strip()
            inside_clean = normalize_company_name(inside, strip_parens=True, strip_branch=True)
            if inside_clean and inside_clean not in IGNORE_PAREN_TAGS:
                if len(inside_clean) >= 2:
                    raw_candidates.add(inside_clean)
                after_str = s[pm.end():]
                combined_after = normalize_company_name(inside + after_str, strip_parens=True, strip_branch=True)
                if combined_after and len(combined_after) >= 2:
                    raw_candidates.add(combined_after)

        part_prim = set()
        for rc in raw_candidates:
            f1 = phonetic_korean_fold(rc)
            f2 = phonetic_korean_fold(spell_out_short_english(rc))
            if f1:
                part_prim.add(f1)
            if f2:
                part_prim.add(f2)
        primary_keys.update(part_prim)

        for pk in part_prim:
            if pk.startswith("한국") and len(pk) >= 4:
                stem_keys.add(pk[2:])
            for suf in GENERIC_CORP_SUFFIXES:
                suf_fold = phonetic_korean_fold(suf)
                if pk.endswith(suf_fold) and len(pk) - len(suf_fold) >= 2:
                    stem_keys.add(pk[:-len(suf_fold)])

    return frozenset(primary_keys), frozenset(stem_keys)


@lru_cache(maxsize=65536)
def is_same_company(vendor_input, master_vendor, allow_stem=True):
    """두 상호명의 동일 법인 여부를 판별합니다 (끝 1글자 누락 오타 허용 포함)."""
    v_str = "" if pd.isna(vendor_input) else str(vendor_input)
    m_str = "" if pd.isna(master_vendor) else str(master_vendor)
    p_a, s_a = extract_company_keys(v_str)
    p_b, s_b = extract_company_keys(m_str)
    if not p_a or not p_b:
        return False
    if p_a & p_b:
        return True
    if allow_stem:
        if (p_a & s_b) or (s_a & p_b):
            return True
        for ka in p_a:
            for kb in p_b:
                shorter, longer = (ka, kb) if len(ka) <= len(kb) else (kb, ka)
                if len(shorter) >= 5 and len(longer) - len(shorter) == 1 and longer.startswith(shorter):
                    return True
    return False


# ==========================================
# 4. 알레르기·혼입문구 자동 계산 및 필수 입력·체크칸 전용 파스텔 음영·테두리 CSS / 헬퍼
# ==========================================
def make_checkbox_card_container(key=None):
    """체크박스 박스(border=True)만 개별 타겟팅할 수 있도록 컨테이너를 생성합니다."""
    if not hasattr(st, "container"):
        return st.empty()
    try:
        params = inspect.signature(st.container).parameters
        kwargs = {}
        if "border" in params:
            kwargs["border"] = True
        if key and "key" in params:
            kwargs["key"] = key
        return st.container(**kwargs)
    except Exception:
        return st.container()


def inject_input_highlight_css():
    """
    Streamlit 모든 버전(st-key 미지원 구버전 및 최신 BaseWeb DOM 포함)에서 동작하도록
    data-testid + placeholder + 실시간 JS data-oem-empty 속성을 결합하여 스타일을 적용합니다.
      - 상단 1번 공통 영역(외부 생산업체명, 1. 최신 혼입, 2. 신규 추가): 미입력·미체크 시 연노랑(#fefce8) + 주황 테두리(#f97316)
      - 하단 2번 개별 제품 영역(제품명, 식품유형, 현행 22종 함유, 신규 4종 함유): 미입력·미선택·미체크 시 연파랑(#eff6ff) + 주황 테두리(#f97316)
      - 글자를 1자라도 입력하거나 항목을 선택·체크하는 즉시 배경 음영과 주황 테두리가 모두 해제되어 기본 상태로 돌아갑니다.
    """
    st.markdown(
        """
        <style>
        /* =========================================================
           [A-1] 외부 생산업체명 입력칸 — 미입력 시 연노랑(#fefce8) + 주황 2px 테두리
           ========================================================= */
        div[data-testid="stTextInput"][data-oem-tone="yellow"][data-oem-empty="1"] div[data-testid="stTextInputRootElement"],
        div[data-testid="stTextInput"][data-oem-tone="yellow"][data-oem-empty="1"] div[data-baseweb="input"],
        div[data-testid="stTextInput"][data-oem-tone="yellow"][data-oem-empty="1"] div[data-baseweb="base-input"],
        div[data-testid="stTextInput"][data-oem-tone="yellow"][data-oem-empty="1"] input,
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="OO식품"]:placeholder-shown) div[data-testid="stTextInputRootElement"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="OO식품"]:placeholder-shown) div[data-baseweb="input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="OO식품"]:placeholder-shown) div[data-baseweb="base-input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="OO식품"]:placeholder-shown) input {
            background-color: #fefce8 !important;
        }

        div[data-testid="stTextInput"][data-oem-tone="yellow"][data-oem-empty="1"] div[data-testid="stTextInputRootElement"],
        div[data-testid="stTextInput"][data-oem-tone="yellow"][data-oem-empty="1"]:not(:has(div[data-testid="stTextInputRootElement"])) div[data-baseweb="input"],
        div[data-testid="stTextInput"][data-oem-tone="yellow"][data-oem-empty="1"]:not(:has(div[data-testid="stTextInputRootElement"])):not(:has(div[data-baseweb="input"])) div[data-baseweb="base-input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="OO식품"]:placeholder-shown) div[data-testid="stTextInputRootElement"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):not(:has(div[data-testid="stTextInputRootElement"])):has(input[placeholder*="OO식품"]:placeholder-shown) div[data-baseweb="input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):not(:has(div[data-testid="stTextInputRootElement"])):not(:has(div[data-baseweb="input"])):has(input[placeholder*="OO식품"]:placeholder-shown) div[data-baseweb="base-input"] {
            border: 2px solid #f97316 !important;
            border-radius: 0.5rem !important;
            box-sizing: border-box !important;
        }

        div[data-testid="stTextInput"][data-oem-tone="yellow"][data-oem-empty="1"] div[data-testid="stTextInputRootElement"] div[data-baseweb="input"],
        div[data-testid="stTextInput"][data-oem-tone="yellow"][data-oem-empty="1"] div[data-testid="stTextInputRootElement"] div[data-baseweb="base-input"],
        div[data-testid="stTextInput"][data-oem-tone="yellow"][data-oem-empty="1"] div[data-baseweb="input"] div[data-baseweb="base-input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="OO식품"]:placeholder-shown) div[data-testid="stTextInputRootElement"] div[data-baseweb="input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="OO식품"]:placeholder-shown) div[data-testid="stTextInputRootElement"] div[data-baseweb="base-input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="OO식품"]:placeholder-shown) div[data-baseweb="input"] div[data-baseweb="base-input"] {
            border-color: transparent !important;
        }

        /* =========================================================
           [A-2] 당사 납품 제품명 입력칸 — 미입력 시 연파랑(#eff6ff) + 주황 2px 테두리
           ========================================================= */
        div[data-testid="stTextInput"][data-oem-tone="blue"][data-oem-empty="1"] div[data-testid="stTextInputRootElement"],
        div[data-testid="stTextInput"][data-oem-tone="blue"][data-oem-empty="1"] div[data-baseweb="input"],
        div[data-testid="stTextInput"][data-oem-tone="blue"][data-oem-empty="1"] div[data-baseweb="base-input"],
        div[data-testid="stTextInput"][data-oem-tone="blue"][data-oem-empty="1"] input,
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="고소한 아몬드"]:placeholder-shown) div[data-testid="stTextInputRootElement"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="고소한 아몬드"]:placeholder-shown) div[data-baseweb="input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="고소한 아몬드"]:placeholder-shown) div[data-baseweb="base-input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="고소한 아몬드"]:placeholder-shown) input {
            background-color: #eff6ff !important;
        }

        div[data-testid="stTextInput"][data-oem-tone="blue"][data-oem-empty="1"] div[data-testid="stTextInputRootElement"],
        div[data-testid="stTextInput"][data-oem-tone="blue"][data-oem-empty="1"]:not(:has(div[data-testid="stTextInputRootElement"])) div[data-baseweb="input"],
        div[data-testid="stTextInput"][data-oem-tone="blue"][data-oem-empty="1"]:not(:has(div[data-testid="stTextInputRootElement"])):not(:has(div[data-baseweb="input"])) div[data-baseweb="base-input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="고소한 아몬드"]:placeholder-shown) div[data-testid="stTextInputRootElement"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):not(:has(div[data-testid="stTextInputRootElement"])):has(input[placeholder*="고소한 아몬드"]:placeholder-shown) div[data-baseweb="input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):not(:has(div[data-testid="stTextInputRootElement"])):not(:has(div[data-baseweb="input"])):has(input[placeholder*="고소한 아몬드"]:placeholder-shown) div[data-baseweb="base-input"] {
            border: 2px solid #f97316 !important;
            border-radius: 0.5rem !important;
            box-sizing: border-box !important;
        }

        div[data-testid="stTextInput"][data-oem-tone="blue"][data-oem-empty="1"] div[data-testid="stTextInputRootElement"] div[data-baseweb="input"],
        div[data-testid="stTextInput"][data-oem-tone="blue"][data-oem-empty="1"] div[data-testid="stTextInputRootElement"] div[data-baseweb="base-input"],
        div[data-testid="stTextInput"][data-oem-tone="blue"][data-oem-empty="1"] div[data-baseweb="input"] div[data-baseweb="base-input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="고소한 아몬드"]:placeholder-shown) div[data-testid="stTextInputRootElement"] div[data-baseweb="input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="고소한 아몬드"]:placeholder-shown) div[data-testid="stTextInputRootElement"] div[data-baseweb="base-input"],
        div[data-testid="stTextInput"]:not([data-oem-sync="1"]):has(input[placeholder*="고소한 아몬드"]:placeholder-shown) div[data-baseweb="input"] div[data-baseweb="base-input"] {
            border-color: transparent !important;
        }

        /* =========================================================
           [B] 식품유형 선택칸 — 미선택('선택하세요') 시 연파랑(#eff6ff) + 주황 2px 테두리
           ========================================================= */
        div[data-testid="stSelectbox"][data-oem-empty="1"] div[data-baseweb="select"] > div,
        div[data-testid="stSelectbox"]:not([data-oem-sync="1"]):has(input[aria-label*="선택하세요"]) div[data-baseweb="select"] > div {
            border: 2px solid #f97316 !important;
            border-radius: 0.5rem !important;
            background-color: #eff6ff !important;
            box-sizing: border-box !important;
        }

        /* =========================================================
           [C] 알레르기 체크박스 칸 (상단 혼입 = 연노랑 / 하단 함유 = 연파랑)
           미체크 시 음영 + 주황 2px 테두리 -> 1개 이상 체크 시 음영 제거 + 회색 1px 테두리
           ========================================================= */
        div[class*="st-key-algbox_"]:not(div[data-testid="stVerticalBlockBorderWrapper"] *),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.alg-chk-box-anchor):not(:has(div[data-testid="stVerticalBlockBorderWrapper"])) {
            border: 2px solid #f97316 !important;
            border-radius: 0.5rem !important;
            transition: border-color 0.15s ease, background-color 0.15s ease !important;
        }

        div[class*="st-key-algbox_c"]:not(div[data-testid="stVerticalBlockBorderWrapper"] *),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.alg-tone-yellow):not(:has(div[data-testid="stVerticalBlockBorderWrapper"])) {
            background-color: #fefce8 !important;
        }

        div[class*="st-key-algbox_p_"]:not(div[data-testid="stVerticalBlockBorderWrapper"] *),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.alg-tone-blue):not(:has(div[data-testid="stVerticalBlockBorderWrapper"])) {
            background-color: #eff6ff !important;
        }

        div[class*="st-key-algbox_"]:not(div[data-testid="stVerticalBlockBorderWrapper"] *):has(input[type="checkbox"]:checked),
        div[class*="st-key-algbox_"]:not(div[data-testid="stVerticalBlockBorderWrapper"] *):has([aria-checked="true"]),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.alg-chk-box-anchor):not(:has(div[data-testid="stVerticalBlockBorderWrapper"])):has(input[type="checkbox"]:checked),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.alg-chk-box-anchor):not(:has(div[data-testid="stVerticalBlockBorderWrapper"])):has([aria-checked="true"]) {
            background-color: transparent !important;
            border: 1px solid rgba(49, 51, 63, 0.22) !important;
        }

        /* 0-height 동기화 스크립트 iframe 여백 완전 제거 */
        div[data-testid="stElementContainer"]:has(iframe[height="0"]),
        div.element-container:has(iframe[height="0"]) {
            height: 0px !important;
            min-height: 0px !important;
            margin: 0px !important;
            padding: 0px !important;
            overflow: hidden !important;
        }

        .alg-hidden-anchor {
            display: none;
        }
        </style>
        """,
        unsafe_allow_html=True
    )


def inject_realtime_field_observer(form_ver, item_count):
    """
    st-key 클래스 유무와 무관하게 data-testid="stTextInput" 및 data-testid="stSelectbox"를 직접 감지하여:
      1) 외부 생산업체명(노랑), 당사 납품 제품명(파랑): 빈칸이면 음영+주황 테두리, 한글 조합('ㅇ') 포함 1자라도 입력 즉시 음영 해제
      2) 식품유형(파랑): '선택하세요' 상태이면 음영+주황 테두리, 실제 식품유형 선택 즉시 음영 해제
    를 실시간 동기화합니다.
    """
    components.html(
        f"""
        <!-- sync_v{form_ver}_cnt{item_count} -->
        <script>
        (function() {{
            const doc = (window.parent && window.parent.document) ? window.parent.document : null;
            if (!doc) return;

            function syncTextInputs() {{
                const wraps = doc.querySelectorAll('div[data-testid="stTextInput"]');
                wraps.forEach(function(wrap) {{
                    const inp = wrap.querySelector('input');
                    if (!inp) return;
                    const ph = inp.getAttribute('placeholder') || '';
                    const lbl = (wrap.innerText || wrap.textContent || '');
                    let tone = '';
                    if (ph.includes('OO식품') || lbl.includes('외부 생산업체명')) {{
                        tone = 'yellow';
                    }} else if (ph.includes('고소한 아몬드') || lbl.includes('당사 납품 제품명')) {{
                        tone = 'blue';
                    }} else {{
                        return;
                    }}

                    wrap.setAttribute('data-oem-tone', tone);
                    wrap.setAttribute('data-oem-sync', '1');

                    const updateVal = function(isComposingNow) {{
                        const hasText = (inp.value && inp.value.length > 0) || isComposingNow === true;
                        const nextEmpty = hasText ? '0' : '1';
                        if (wrap.getAttribute('data-oem-empty') !== nextEmpty) {{
                            wrap.setAttribute('data-oem-empty', nextEmpty);
                        }}
                    }};

                    updateVal(false);

                    if (!inp.dataset.oemBound) {{
                        inp.dataset.oemBound = '1';
                        inp.addEventListener('input', function() {{ updateVal(false); }});
                        inp.addEventListener('keyup', function() {{ updateVal(false); }});
                        inp.addEventListener('change', function() {{ updateVal(false); }});
                        inp.addEventListener('compositionstart', function() {{ updateVal(true); }});
                        inp.addEventListener('compositionupdate', function(e) {{
                            updateVal(Boolean(e && e.data && e.data.length > 0));
                        }});
                        inp.addEventListener('compositionend', function() {{ updateVal(false); }});
                    }}
                }});
            }}

            function syncFoodTypeSelects() {{
                const boxes = doc.querySelectorAll('div[data-testid="stSelectbox"]');
                boxes.forEach(function(wrap) {{
                    const lbl = (wrap.innerText || wrap.textContent || '');
                    if (!lbl.includes('식품유형')) return;
                    const sel = wrap.querySelector('div[data-baseweb="select"]');
                    if (!sel) return;
                    const txt = (sel.innerText || sel.textContent || '').trim();
                    const isUnselected = (txt.length === 0 || txt.includes('선택하세요'));
                    const nextEmpty = isUnselected ? '1' : '0';
                    wrap.setAttribute('data-oem-sync', '1');
                    if (wrap.getAttribute('data-oem-empty') !== nextEmpty) {{
                        wrap.setAttribute('data-oem-empty', nextEmpty);
                    }}
                }});
            }}

            function syncAll() {{
                syncTextInputs();
                syncFoodTypeSelects();
            }}

            syncAll();

            if (window.parent.__oemFieldObserver) {{
                window.parent.__oemFieldObserver.disconnect();
            }}
            const observer = new MutationObserver(function() {{
                syncAll();
            }});
            observer.observe(doc.body, {{
                childList: true,
                subtree: true,
                characterData: true
            }});
            window.parent.__oemFieldObserver = observer;
        }})();
        </script>
        """,
        height=0
    )


def format_allergen_list(selected_list):
    """선택된 리스트에서 '해당없음'을 정제하여 쉼표 구분 문자열로 변환합니다."""
    if not selected_list:
        return "해당없음"
    cleaned = [
        str(x).strip()
        for x in selected_list
        if str(x).strip() and "해당없음" not in str(x)
    ]
    return ", ".join(cleaned) if cleaned else "해당없음"


def get_korean_object_particle(word):
    """괄호를 제외한 마지막 한글 음절의 받침 유무에 따라 자연스러운 조사('을' 또는 '를')를 반환합니다."""
    base = re.sub(r'\([^)]*\)', '', str(word)).strip()
    if not base:
        base = str(word).strip()
    for ch in reversed(base):
        code = ord(ch)
        if 0xAC00 <= code <= 0xD7A3:
            has_batchim = ((code - 0xAC00) % 28) != 0
            return "을" if has_batchim else "를"
    return "을(를)"


def compute_final_cross_allergens(latest_list, add_list):
    """(1. 최신 혼입 22종 + 2. 신규 추가 4종) 순서로 최종 공통 혼입 대상 물질 리스트를 산출합니다."""
    ordered_base = CURRENT_ALLERGENS_22[1:] + NEW_ALLERGENS_4[1:]
    latest_set = {x for x in latest_list if "해당없음" not in str(x)}
    add_set = {x for x in add_list if "해당없음" not in str(x)}
    final_set = latest_set | add_set
    return [a for a in ordered_base if a in final_set]


def build_standard_cross_phrase(final_allergen_list):
    """산출된 최종 혼입 알레르기 항목으로 실제 포장지 인쇄용 표준 주의문구를 생성합니다."""
    if not final_allergen_list:
        return "해당없음 (공통 혼입 표시문구 없음)"
    joined = ", ".join(final_allergen_list)
    josa = get_korean_object_particle(final_allergen_list[-1])
    return f"이 제품은 {joined}{josa} 사용한 제품과 같은 제조시설에서 제조하고 있습니다."


def build_combined_contain_display(current_list, new_list):
    """제품별 현행 알레르기(22종) + 신규 알레르기(4종) 함유 항목을 합쳐 포장지 표시용 문자열을 만듭니다."""
    ordered_base = CURRENT_ALLERGENS_22[1:] + NEW_ALLERGENS_4[1:]
    combined_set = {
        x for x in (list(current_list) + list(new_list))
        if x and "해당없음" not in str(x)
    }
    ordered = [a for a in ordered_base if a in combined_set]
    if not ordered:
        return "해당없음"
    return f"{', '.join(ordered)} 함유"


def render_inline_checkbox_box(
    title_label,
    options,
    default_selected,
    key_prefix,
    none_option_label,
    grid_cols=3,
    subtitle="",
    box_tone="yellow"
):
    """
    접힌 드롭다운 없이 화면에 모든 알레르기 체크박스를 한눈에 펼쳐 보여주는 컴포넌트입니다.
    미체크 상태일 때는 파스텔 음영(상단 혼입=연노랑, 하단 함유=연파랑)과 주황색 테두리(2px)로 강조되며,
    1개 이상 체크하는 즉시 배경 음영이 사라지고 기본 회색 테두리로 복귀합니다.
    """
    tone_cls = "alg-tone-blue" if box_tone == "blue" else "alg-tone-yellow"
    divider_color = "#e9ecef"

    box = make_checkbox_card_container(key=f"algbox_{key_prefix}")
    checked_results = []
    with box:
        st.markdown(
            f'<span class="alg-chk-box-anchor {tone_cls} alg-hidden-anchor"></span>**{title_label}**',
            unsafe_allow_html=True
        )
        if subtitle:
            st.caption(subtitle)

        none_val = st.checkbox(
            none_option_label,
            value=(none_option_label in default_selected),
            key=f"chk_{key_prefix}_none"
        )
        if none_val:
            checked_results.append(none_option_label)

        st.markdown(
            f"<hr style='margin: 4px 0 8px 0; border: 0; border-top: 1px solid {divider_color};'>",
            unsafe_allow_html=True
        )

        real_items = [opt for opt in options if opt != none_option_label]
        cols = st.columns(max(1, grid_cols))
        for idx_opt, opt_name in enumerate(real_items):
            with cols[idx_opt % max(1, grid_cols)]:
                c_val = st.checkbox(
                    opt_name,
                    value=(opt_name in default_selected),
                    key=f"chk_{key_prefix}_{idx_opt}"
                )
                if c_val:
                    checked_results.append(opt_name)

    return checked_results


def convert_df_to_csv(df):
    return df.to_csv(index=False).encode('utf-8-sig')


def clean_allergen_text(text):
    text = str(text).replace(NONE_OPTION, "-").replace(CROSS_NONE_OPTION, "-").strip()
    text = re.sub(r'[🟩⚠️🚨]', '', text).strip()
    if not text or text == "해당없음":
        return "-"
    return text


def highlight_new_allergens(text):
    text = str(text)
    targets = ["참깨", "들깨", "아몬드", "캐슈넛"]
    if any(t in text for t in targets):
        return f'<span style="background-color: #ffcccc; color: #cc0000; padding: 2px 6px; border-radius: 4px; font-weight: bold;">{text}</span>'
    return text


def has_any_new4(text):
    s = str(text)
    return any(t in s for t in ("참깨", "들깨", "아몬드", "캐슈넛"))


# ==========================================
# 5. 화면 라우팅 (관리자 vs 외부 생산 협력업체)
# ==========================================
with st.sidebar:
    st.markdown("### 🔐 식품안전팀 관리자 로그인")
    user_pw = st.text_input("접속 암호를 입력하세요:", type="password")

is_admin = (user_pw == ADMIN_PASSWORD)

if not is_admin:
    # ----------------------------------------------------
    # [프론트엔드] 외부 생산 협력업체(OEM) 일괄 제출 폼 (원재료명 제외 · 알레르기 전용)
    # ----------------------------------------------------
    inject_input_highlight_css()

    st.title("🏭 외부생산업체 신규 알레르기(4종) 및 제품별 알레르기 등록 시스템")

    if st.session_state.get("submit_success_msg"):
        st.success(st.session_state.pop("submit_success_msg"))
        st.balloons()

    st.markdown("""
    <div style="background-color: #f0f7ff; padding: 16px 18px; border-radius: 8px; border-left: 5px solid #0056b3; margin-bottom: 18px; line-height: 1.65;">
    <strong>📢 [안내] 신규 알레르기 유발물질 4종 추가에 따른 외부생산 완제품 알레르기 표시사항 조사</strong><br>
    식약처 표시기준 개정에 따라 알레르기 유발물질 의무 표시 대상이 현행 22종에서 <strong>신규 4종(참깨, 들깨, 아몬드, 캐슈넛)을 포함한 26종</strong>으로 확대됩니다.<br>
    연세유업에 완제품을 생산·납품하시는 협력업체(제조원)에서는 아래 두 영역의 차이를 확인하신 후 입력·체크하여 하단의 <strong>[작성한 내용 제출하기]</strong> 버튼을 눌러주시기 바랍니다.<br>
    &nbsp;&nbsp;• <strong>1번 상단 (연노랑 입력·체크칸)</strong> : <span style="background-color:#fef08a; color:#78350f; font-weight:700; padding:1px 6px; border-radius:3px;">외부 생산업체명 및 귀사 공장 제조시설 전체 기준 공통 혼입문구 표시사항</span> (<em>"같은 제조시설에서 제조"</em> 주의문구용 · 공통 1회 작성)<br>
    &nbsp;&nbsp;• <strong>2번 하단 (연파랑 입력·체크칸)</strong> : <span style="background-color:#dbeafe; color:#1e3a8a; font-weight:700; padding:1px 6px; border-radius:3px;">당사 납품 개별 제품의 제품명·식품유형 및 직접 들어가는 알레르기 함유 물질</span> (<em>"OO 함유"</em> 표시용 · 제품마다 각각 작성)<br>
    &nbsp;&nbsp;※ 아직 입력·체크하지 않은 필수 칸은 <strong>배경 음영(연노랑·연파랑)과 <span style="color:#ea580c;">주황색 테두리</span></strong>로 표시되며, 내용을 입력하거나 체크하시면 음영이 사라지고 기본 회색 테두리로 바뀝니다.
    </div>
    """, unsafe_allow_html=True)

    # 세션 상태 초기화
    if "form_ver" not in st.session_state:
        st.session_state.form_ver = 0
    if "phrase_ver" not in st.session_state:
        st.session_state.phrase_ver = 0
    if "item_count" not in st.session_state:
        st.session_state.item_count = 1
    if "oem_vendor_name" not in st.session_state:
        st.session_state.oem_vendor_name = ""
    if "cross_1_latest" not in st.session_state:
        st.session_state.cross_1_latest = []
    if "cross_2_add" not in st.session_state:
        st.session_state.cross_2_add = []
    if "cross_final_phrase" not in st.session_state:
        st.session_state.cross_final_phrase = ""
    if "last_auto_phrase" not in st.session_state:
        st.session_state.last_auto_phrase = ""
    if "oem_items" not in st.session_state:
        st.session_state.oem_items = [{} for _ in range(100)]

    fv = int(st.session_state.form_ver)
    pv = int(st.session_state.phrase_ver)

    def reset_all_form():
        """폼 버전(form_ver)을 올려 모든 체크박스와 텍스트 입력칸을 충돌 없이 즉시 초기화합니다."""
        st.session_state.form_ver = int(st.session_state.get("form_ver", 0)) + 1
        st.session_state.phrase_ver = 0
        st.session_state.item_count = 1
        st.session_state.oem_vendor_name = ""
        st.session_state.cross_1_latest = []
        st.session_state.cross_2_add = []
        st.session_state.cross_final_phrase = ""
        st.session_state.last_auto_phrase = ""
        st.session_state.oem_items = [{} for _ in range(100)]

    # 전체 입력 요소를 단일 st.form 안에 배치하여 체크박스 연속 클릭 시 끊김이 전혀 없도록 구성
    with st.form(key=f"oem_batch_form_v{fv}", border=False):

        # ====================================================
        # 1️⃣ 업체명 + 취급 알레르기 혼입문구 표시사항 (미입력·미체크 시 연노랑 음영 -> 입력·체크 시 음영 제거)
        # ====================================================
        st.markdown("### 1️⃣ 외부 생산업체 정보 및 취급 알레르기 혼입문구 표시사항 (공통 1회 작성)")

        vendor_name = st.text_input(
            "🏢 외부 생산업체명 (사업자등록증 / 제품 표시사항 제조원명 기준, 필수)",
            value=st.session_state.oem_vendor_name,
            placeholder="예: ㈜OO식품",
            key=f"vendor_name_v{fv}"
        )

        st.markdown(
            """
            <div style="margin: 10px 0 6px 0;">
                <div style="font-size: 19px; font-weight: 700; line-height: 1.5;">
                    🔄 <span style="background-color:#fef08a; color:#78350f; padding:2px 8px; border-radius:4px;">취급 알레르기 혼입문구 표시사항 — 공장 제조시설 전체 기준 (1. 최신 혼입 / 2. 신규 추가)</span>
                </div>
                <div style="font-size: 13.5px; color: #4b5563; margin-top: 4px; line-height: 1.55;">
                    💡 개별 제품 원재료가 아니라, <span style="background-color:#fef9c3; color:#854d0e; font-weight:700; padding:1px 5px; border-radius:3px;">귀사 공장 내 제조시설에서 취급하여 혼입 주의문구("같은 제조시설에서 제조")에 표기하는 항목</span>을 모두 체크해 주세요. 해당 사항이 없는 구분에는 <strong>🟩 해당없음</strong>을 체크하시면 됩니다.
                </div>
            </div>
            """,
            unsafe_allow_html=True
        )

        c_col1, c_col2 = st.columns([2.1, 1.0])
        with c_col1:
            sel_cross_latest = render_inline_checkbox_box(
                title_label="1. 최신 혼입 알레르기 (현행 22종, 필수)",
                options=LATEST_CROSS_ALLERGENS,
                default_selected=st.session_state.cross_1_latest,
                key_prefix=f"c1_v{fv}",
                none_option_label=CROSS_NONE_OPTION,
                grid_cols=3,
                subtitle="단종·제거된 물질은 제외하고, 현재 귀사 최신 기준으로 혼입 표시하는 항목만 체크하세요.",
                box_tone="yellow"
            )

        with c_col2:
            sel_cross_add = render_inline_checkbox_box(
                title_label="2. 신규 추가 혼입 알레르기 (신규 4종, 필수)",
                options=NEW_CROSS_ALLERGENS,
                default_selected=st.session_state.cross_2_add,
                key_prefix=f"c2_v{fv}",
                none_option_label=CROSS_NONE_OPTION,
                grid_cols=1,
                subtitle="이번에 혼입문구에 새로 추가하는 신규 4종을 체크하세요.",
                box_tone="yellow"
            )

        preview_col1, preview_col2 = st.columns([3, 7])
        with preview_col1:
            preview_phrase_btn = st.form_submit_button(
                "🔄 체크 항목으로 혼입문구 미리보기",
                use_container_width=True
            )
        with preview_col2:
            if st.session_state.cross_1_latest or st.session_state.cross_2_add:
                prev_comp = compute_final_cross_allergens(
                    st.session_state.cross_1_latest,
                    st.session_state.cross_2_add
                )
                st.caption(
                    f"현재 반영된 최종 혼입 물질({len(prev_comp)}종): "
                    f"**{', '.join(prev_comp) if prev_comp else '해당없음'}**"
                )
            else:
                st.caption("💡 아래 문구칸을 비워두셔도 **제출 시 체크하신 [1.최신 혼입 + 2.신규 추가] 항목으로 표준 혼입문구가 자동 완성·저장**됩니다.")

        cross_final_input = st.text_area(
            "📌 최종 공통 혼입 표시문구 (비워두면 제출 시 자동 생성 · 자사 고유 표기 문구가 다른 경우에만 직접 기재/수정)",
            value=st.session_state.cross_final_phrase,
            height=72,
            key=f"cross_phrase_v{fv}_pv{pv}",
            placeholder="비워두시면 제출 시 '이 제품은 OOO을(를) 사용한 제품과 같은 제조시설에서 제조하고 있습니다.' 표준 문구가 자동 저장됩니다."
        )

        st.markdown("<hr style='border:2px solid #ddd'>", unsafe_allow_html=True)

        # ====================================================
        # 2️⃣ 납품(위탁생산) 제품 개수 설정 및 제품별 알레르기 함유 입력 (미입력·미선택·미체크 시 연파랑 음영 -> 완료 시 음영 제거)
        # ====================================================
        st.markdown(
            """
            <div style="font-size: 22px; font-weight: 700; margin-bottom: 4px; line-height: 1.5;">
                2️⃣ 연세유업 납품(위탁생산) 제품 개수 선택 및 <span style="background-color:#dbeafe; color:#1e3a8a; padding:2px 8px; border-radius:4px;">제품별 알레르기 함유 입력</span>
            </div>
            <div style="font-size: 13.5px; color: #6b7280; margin-bottom: 8px;">
                💡 여러 제품을 생산·납품하시는 경우 제품 개수를 입력하고 <strong>[입력칸 개수 적용]</strong> 또는 <strong>[➕ 제품 입력칸 1개 추가]</strong>를 눌러주세요. (이미 체크·입력하신 내용은 그대로 유지됩니다.)
            </div>
            """,
            unsafe_allow_html=True
        )

        cnt_col1, cnt_col2, cnt_col3 = st.columns([3, 2, 2.5])
        with cnt_col1:
            desired_count = st.number_input(
                "귀사에서 생산·납품 중인 연세유업 제품 개수를 선택하세요",
                min_value=1,
                value=int(st.session_state.item_count),
                step=1,
                key=f"item_count_num_v{fv}_{st.session_state.item_count}"
            )
        with cnt_col2:
            st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
            apply_count_btn = st.form_submit_button("입력칸 개수 적용", use_container_width=True)
        with cnt_col3:
            st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
            add_one_btn = st.form_submit_button("➕ 제품 입력칸 1개 추가", use_container_width=True)

        st.markdown("---")

        products_collected = []

        for i in range(int(st.session_state.item_count)):
            saved_p = st.session_state.oem_items[i]

            st.markdown(
                f"""
                <div style="margin: 4px 0 8px 0;">
                    <div style="font-size: 18px; font-weight: 700; line-height: 1.5;">
                        📦 납품(위탁생산) 제품 {i + 1} — <span style="background-color:#dbeafe; color:#1e40af; padding:2px 8px; border-radius:4px;">이 제품에 직접 들어가는 알레르기 함유 물질 (제품마다 작성)</span>
                    </div>
                    <div style="font-size: 13.5px; color: #4b5563; margin-top: 3px; line-height: 1.5;">
                        💡 상단의 공장 공통 혼입 물질이 아니라, <span style="background-color:#e0f2fe; color:#075985; font-weight:700; padding:1px 5px; border-radius:3px;">이 제품에 원재료로 직접 투입되어 'OO 함유'로 표시하는 알레르기 물질만</span> 체크해 주세요.
                    </div>
                </div>
                """,
                unsafe_allow_html=True
            )

            p_top1, p_top2 = st.columns([3, 2])
            with p_top1:
                p_name = st.text_input(
                    "🏷️ 당사 납품 제품명 (실제 포장지 한글표시사항에 표기되는 제품명, 필수)",
                    value=saved_p.get("name", ""),
                    placeholder="예: 연세 고소한 아몬드 & 검은콩 두유 190mL",
                    key=f"p_name_{i}_v{fv}"
                )
            with p_top2:
                def_t_idx = FOOD_TYPES.index(saved_p["type"]) if saved_p.get("type") in FOOD_TYPES else 0
                p_type = st.selectbox(
                    "🥛 식품유형 (타이핑하여 검색 가능, 필수)",
                    options=FOOD_TYPES,
                    index=def_t_idx,
                    key=f"p_type_{i}_v{fv}"
                )

            p_alg_col1, p_alg_col2 = st.columns([2.2, 1.0])
            with p_alg_col1:
                p_cur_sel = render_inline_checkbox_box(
                    title_label=f"⚠️ [제품 {i + 1}] 현행 알레르기(22종) 함유 물질 (원재료 직접 함유 기준, 필수)",
                    options=CURRENT_ALLERGENS_22,
                    default_selected=saved_p.get("cur_alg", []),
                    key_prefix=f"p_ca_{i}_v{fv}",
                    none_option_label=NONE_OPTION,
                    grid_cols=4,
                    subtitle="이 제품에 원재료로 직접 함유되어 'OO 함유'로 표시하는 현행 22종을 모두 체크하세요.",
                    box_tone="blue"
                )
            with p_alg_col2:
                p_new_sel = render_inline_checkbox_box(
                    title_label=f"🚨 [제품 {i + 1}] 신규 알레르기(4종) 함유 물질 (필수)",
                    options=NEW_ALLERGENS_4,
                    default_selected=saved_p.get("new_alg", []),
                    key_prefix=f"p_na_{i}_v{fv}",
                    none_option_label=NONE_OPTION,
                    grid_cols=2,
                    subtitle="이 제품에 원재료로 직접 함유된 신규 4종 항목을 체크하세요.",
                    box_tone="blue"
                )

            products_collected.append({
                "name": p_name.strip(),
                "type": p_type,
                "cur_alg": p_cur_sel,
                "new_alg": p_new_sel
            })

            st.markdown("<hr style='border:1px dashed #ccc'>", unsafe_allow_html=True)

        submit_btn = st.form_submit_button(
            "📤 작성한 내용 제출하기",
            type="primary",
            use_container_width=True
        )

    # 초기화 버튼은 폼 외부 우측에 배치
    _, rst_col = st.columns([8, 2])
    with rst_col:
        if st.button("🗑️ 전체 입력 초기화", use_container_width=True):
            reset_all_form()
            st.rerun()

    # 외부 생산업체명(노랑), 제품명(파랑), 식품유형(파랑) 실시간 입력·선택 상태 동기화
    inject_realtime_field_observer(fv, st.session_state.item_count)

    # ----------------------------------------------------
    # 폼 버튼 이벤트 일괄 처리 (미리보기 / 제품 개수 변경 / 최종 제출 공통으로 현재 입력값 보존)
    # ----------------------------------------------------
    def persist_current_form_inputs():
        st.session_state.oem_vendor_name = vendor_name
        st.session_state.cross_1_latest = sel_cross_latest
        st.session_state.cross_2_add = sel_cross_add
        for idx_p, p_item in enumerate(products_collected):
            st.session_state.oem_items[idx_p] = dict(p_item)

    if preview_phrase_btn:
        persist_current_form_inputs()
        comp_now = compute_final_cross_allergens(sel_cross_latest, sel_cross_add)
        auto_p = build_standard_cross_phrase(comp_now)
        st.session_state.cross_final_phrase = auto_p
        st.session_state.last_auto_phrase = auto_p
        st.session_state.phrase_ver = int(st.session_state.phrase_ver) + 1
        st.rerun()

    if apply_count_btn:
        persist_current_form_inputs()
        st.session_state.cross_final_phrase = cross_final_input
        st.session_state.item_count = max(1, int(desired_count))
        st.rerun()

    if add_one_btn:
        persist_current_form_inputs()
        st.session_state.cross_final_phrase = cross_final_input
        st.session_state.item_count = int(st.session_state.item_count) + 1
        st.rerun()

    if submit_btn:
        persist_current_form_inputs()

        # 업체가 제품 개수 숫자칸만 늘리고 '입력칸 개수 적용'을 누르지 않은 채 제출을 누른 경우 안전하게 칸부터 펼쳐줌
        if int(desired_count) > int(st.session_state.item_count):
            st.session_state.cross_final_phrase = cross_final_input
            st.session_state.item_count = int(desired_count)
            st.rerun()

        has_err = False

        if not vendor_name.strip():
            st.error("❌ [1번 항목] 외부 생산업체명을 반드시 입력해 주세요.")
            has_err = True

        for label_nm, sel_vals in [
            ("1. 최신 혼입 알레르기(22종)", sel_cross_latest),
            ("2. 신규 추가 혼입 알레르기(4종)", sel_cross_add)
        ]:
            if not sel_vals:
                st.error(f"❌ [1번 혼입문구] '{label_nm}' 박스가 아직 미체크(주황색 테두리) 상태입니다. 해당 항목 또는 '🟩 해당없음'을 체크해 주세요.")
                has_err = True
            elif CROSS_NONE_OPTION in sel_vals and len(sel_vals) > 1:
                st.error(f"❌ [1번 혼입문구] '{label_nm}'에서 '🟩 해당없음'과 알레르기 물질을 동시에 체크할 수 없습니다. '해당없음' 체크를 해제해 주세요.")
                has_err = True

        for idx, item in enumerate(products_collected):
            if not item["name"] or item["type"] == "선택하세요 (검색 가능)":
                st.error(f"❌ [납품 제품 {idx + 1}] 필수 항목(제품명, 식품유형)이 누락되었습니다.")
                has_err = True

            if not item["cur_alg"]:
                st.error(f"❌ [납품 제품 {idx + 1}] 현행 알레르기(22종) 함유 박스가 아직 미체크(주황색 테두리) 상태입니다. 해당 항목 또는 '🟩 해당없음 (안전)'을 체크해 주세요.")
                has_err = True
            elif NONE_OPTION in item["cur_alg"] and len(item["cur_alg"]) > 1:
                st.error(f"❌ [납품 제품 {idx + 1}] 현행 알레르기(22종)에서 '🟩 해당없음 (안전)'과 알레르기 물질을 동시에 체크할 수 없습니다.")
                has_err = True

            if not item["new_alg"]:
                st.error(f"❌ [납품 제품 {idx + 1}] 신규 알레르기(4종) 함유 박스가 아직 미체크(주황색 테두리) 상태입니다. 해당 항목 또는 '🟩 해당없음 (안전)'을 체크해 주세요.")
                has_err = True
            elif NONE_OPTION in item["new_alg"] and len(item["new_alg"]) > 1:
                st.error(f"❌ [납품 제품 {idx + 1}] 신규 알레르기(4종)에서 '🟩 해당없음 (안전)'과 알레르기 물질을 동시에 체크할 수 없습니다.")
                has_err = True

        if not has_err:
            comp_final = compute_final_cross_allergens(sel_cross_latest, sel_cross_add)
            auto_final_phrase = build_standard_cross_phrase(comp_final)
            typed_phrase = cross_final_input.strip()
            if not typed_phrase or typed_phrase == st.session_state.last_auto_phrase:
                final_cross_clean = auto_final_phrase
            else:
                final_cross_clean = typed_phrase

            submitted_vendor = vendor_name.strip()
            now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            c1_str = format_allergen_list(sel_cross_latest)
            c2_str = format_allergen_list(sel_cross_add)

            rows_to_append = []
            for item in products_collected:
                contain_disp = build_combined_contain_display(item["cur_alg"], item["new_alg"])
                # 구글 시트 '제출내역' A~J열 (10개 컬럼):
                # A:외부생산업체명, B:공통혼입_1최신(22종), C:공통혼입_2신규추가(4종), D:공통혼입_최종표기문구,
                # E:제품명, F:식품유형, G:현행알레르기_함유(22종), H:신규알레르기_함유(4종), I:최종알레르기_함유표시, J:제출일시
                rows_to_append.append([
                    submitted_vendor,
                    c1_str,
                    c2_str,
                    final_cross_clean,
                    item["name"],
                    item["type"],
                    format_allergen_list(item["cur_alg"]),
                    format_allergen_list(item["new_alg"]),
                    contain_disp,
                    now_str
                ])

            with st.spinner(f"총 {len(rows_to_append)}개 제품의 알레르기 데이터를 저장 중입니다..."):
                res = append_rows_to_sheet(rows_to_append)

            if res is True:
                load_submission_data.clear()
                reset_all_form()
                st.session_state["submit_success_msg"] = (
                    f"🎉 [{submitted_vendor}] 총 {len(rows_to_append)}개 제품의 알레르기 함유 정보 및 공통 혼입문구가 정상 제출되었습니다! 협조해 주셔서 감사합니다."
                )
                st.rerun()
            else:
                st.error(f"⚠️ 시트 저장 중 오류가 발생했습니다: {res}")

else:
    # ----------------------------------------------------
    # [백엔드] 식품안전팀 관리자 현황 대시보드 (코드 부여 없음 · 3개 핵심 뷰)
    # ----------------------------------------------------
    col_adm_title, col_adm_refresh = st.columns([8, 2])
    with col_adm_title:
        st.title("🛡️ 외부생산(OEM) 알레르기·혼입문구 취합 현황 대시보드")
    with col_adm_refresh:
        st.markdown("<div style='margin-top: 22px;'></div>", unsafe_allow_html=True)
        if st.button("🔄 최신 시트 데이터 새로고침", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    raw_df = load_submission_data()
    vendor_master_df = load_vendor_master_data()

    sub_df = pd.DataFrame()
    if not raw_df.empty:
        sub_df = raw_df.copy()
        # 이전 시트 헤더 하위 호환 매핑
        if "공통혼입_1최신(22종)" not in sub_df.columns and "공통혼입_1기존" in sub_df.columns:
            sub_df["공통혼입_1최신(22종)"] = sub_df["공통혼입_1기존"]
        if "공통혼입_2신규추가(4종)" not in sub_df.columns:
            for old_c in ("공통혼입_2신규4종추가", "공통혼입_2신규추가"):
                if old_c in sub_df.columns:
                    sub_df["공통혼입_2신규추가(4종)"] = sub_df[old_c]
                    break
        if "현행알레르기_함유(22종)" not in sub_df.columns and "기존알레르기_함유" in sub_df.columns:
            sub_df["현행알레르기_함유(22종)"] = sub_df["기존알레르기_함유"]
        if "신규알레르기_함유(4종)" not in sub_df.columns and "신규알레르기_함유" in sub_df.columns:
            sub_df["신규알레르기_함유(4종)"] = sub_df["신규알레르기_함유"]

        for col in SUBMISSION_HEADERS:
            if col not in sub_df.columns:
                sub_df[col] = ""
        non_empty_mask = (
            (sub_df["외부생산업체명"].astype(str).str.strip() != "") |
            (sub_df["제품명"].astype(str).str.strip() != "")
        )
        sub_df = sub_df[non_empty_mask].reset_index(drop=True)

    # 제출 데이터를 동일 법인 단위로 클러스터링하여 업체별 요약 테이블 구성
    sub_vendor_summary_list = []

    if not sub_df.empty:
        raw_sub_vendors = sub_df["외부생산업체명"].astype(str).str.strip().tolist()
        unique_sv = list(dict.fromkeys([v for v in raw_sub_vendors if v]))
        sv_parent = {i: i for i in range(len(unique_sv))}

        def find_sv(i):
            while sv_parent[i] != i:
                sv_parent[i] = sv_parent[sv_parent[i]]
                i = sv_parent[i]
            return i

        for i in range(len(unique_sv)):
            for j in range(i + 1, len(unique_sv)):
                if is_same_company(unique_sv[i], unique_sv[j], allow_stem=False):
                    ri, rj = find_sv(i), find_sv(j)
                    if ri != rj:
                        sv_parent[rj] = ri

        sv_map = {unique_sv[i]: unique_sv[find_sv(i)] for i in range(len(unique_sv))}
        sub_df["_통합제출업체명"] = sub_df["외부생산업체명"].astype(str).str.strip().map(lambda x: sv_map.get(x, x))

        for rep_v, grp in sub_df.groupby("_통합제출업체명", sort=False):
            latest = grp.iloc[-1]
            unique_prods = list(dict.fromkeys([str(p).strip() for p in grp["제품명"].tolist() if str(p).strip()]))
            new4_prod_cnt = sum(1 for _, r in grp.iterrows() if has_any_new4(r.get("신규알레르기_함유(4종)", "")))
            sub_vendor_summary_list.append({
                "외부생산업체명": rep_v,
                "생산 제품 수": len(grp),
                "고유 제품명 수": len(unique_prods),
                "신규4종 함유 제품 수": new4_prod_cnt,
                "1. 최신 혼입(22종)": latest.get("공통혼입_1최신(22종)", ""),
                "2. 신규 추가(4종)": latest.get("공통혼입_2신규추가(4종)", ""),
                "최종 공통 혼입 표시문구": latest.get("공통혼입_최종표기문구", ""),
                "생산 제품 목록": ", ".join(unique_prods),
                "최근 제출일시": latest.get("제출일시", "")
            })

    sub_vendor_summary_df = pd.DataFrame(sub_vendor_summary_list)

    admin_tab1, admin_tab2, admin_tab3 = st.tabs([
        "📊 1. 업체 제출 현황 및 진행률 (미제출 확인)",
        "📦 2. 업체별 생산 제품 수 & 전체 제품 알레르기 명단",
        "🔄 3. 업체별 공통 혼입문구 한눈에 보기"
    ])

    # ==========================================================
    # [탭 1] 업체 제출 현황 및 진행률 (구매팀 명단 기반 미제출 체크)
    # ==========================================================
    with admin_tab1:
        st.markdown("### 📈 외부생산업체 제출 진행률 및 미제출 업체 확인")

        if vendor_master_df.empty:
            st.info(
                "💡 **구매팀 등에서 외부생산업체 명단을 받으시면 구글 시트의 `외부업체 명단` 탭 A열(`업체명`)에 붙여넣어 주세요.**\n"
                "붙여넣는 즉시 전체 업체 대비 **제출 진행률(%)**, **제출 완료 업체**, **아직 안 낸 미제출 업체 명단**이 자동으로 계산됩니다."
            )
            c1, c2, c3 = st.columns(3)
            sub_v_cnt = len(sub_vendor_summary_df)
            sub_p_cnt = len(sub_df)
            new4_v_cnt = (
                sum(
                    1 for _, r in sub_vendor_summary_df.iterrows()
                    if has_any_new4(r.get("2. 신규 추가(4종)", "")) or int(r.get("신규4종 함유 제품 수", 0)) > 0
                )
                if not sub_vendor_summary_df.empty else 0
            )
            c1.metric("🟢 현재까지 제출한 업체 수", f"{sub_v_cnt}개사")
            c2.metric("📦 총 등록된 납품 제품 수", f"{sub_p_cnt}개")
            c3.metric("🚨 신규 4종(혼입추가/원료함유) 해당 업체", f"{new4_v_cnt}개사")

            if not sub_vendor_summary_df.empty:
                st.markdown("#### 🟢 현재 제출 완료 업체 목록")
                st.dataframe(
                    sub_vendor_summary_df[["외부생산업체명", "생산 제품 수", "2. 신규 추가(4종)", "최종 공통 혼입 표시문구", "생산 제품 목록", "최근 제출일시"]],
                    use_container_width=True,
                    hide_index=True
                )
        else:
            m_raw_vendors = vendor_master_df["업체명"].tolist()
            unique_mv = list(dict.fromkeys([v for v in m_raw_vendors if v]))
            mv_parent = {i: i for i in range(len(unique_mv))}

            def find_mv(i):
                while mv_parent[i] != i:
                    mv_parent[i] = mv_parent[mv_parent[i]]
                    i = mv_parent[i]
                return i

            for i in range(len(unique_mv)):
                for j in range(i + 1, len(unique_mv)):
                    if is_same_company(unique_mv[i], unique_mv[j], allow_stem=False):
                        ri, rj = find_mv(i), find_mv(j)
                        if ri != rj:
                            mv_parent[rj] = ri

            mv_group_map = {}
            mv_aliases = {}
            for idx, vn in enumerate(unique_mv):
                rep = unique_mv[find_mv(idx)]
                mv_group_map[vn] = rep
                mv_aliases.setdefault(rep, []).append(vn)

            vendor_master_df["_통합마스터업체"] = vendor_master_df["업체명"].map(mv_group_map)

            submitted_records = []
            missing_records = []
            matched_sub_rep_vendors = set()

            for m_rep, m_grp in vendor_master_df.groupby("_통합마스터업체", sort=False):
                ref_prods = [p for p in dict.fromkeys(m_grp["생산제품명"].tolist()) if p]
                ref_notes = [n for n in dict.fromkeys(m_grp["비고"].tolist()) if n]
                aliases_list = mv_aliases.get(m_rep, [m_rep])

                matched_rows = []
                if not sub_vendor_summary_df.empty:
                    for _, s_row in sub_vendor_summary_df.iterrows():
                        sv_name = s_row["외부생산업체명"]
                        if any(is_same_company(sv_name, al, allow_stem=False) for al in aliases_list):
                            matched_rows.append(s_row)
                    if not matched_rows:
                        for _, s_row in sub_vendor_summary_df.iterrows():
                            sv_name = s_row["외부생산업체명"]
                            if any(is_same_company(sv_name, al, allow_stem=True) for al in aliases_list):
                                matched_rows.append(s_row)

                if matched_rows:
                    total_p_cnt = sum(int(r["생산 제품 수"]) for r in matched_rows)
                    sub_names = ", ".join(dict.fromkeys([r["외부생산업체명"] for r in matched_rows]))
                    latest_r = matched_rows[-1]
                    for r in matched_rows:
                        matched_sub_rep_vendors.add(r["외부생산업체명"])

                    submitted_records.append({
                        "명단 업체명": m_rep,
                        "실제 제출 업체명": sub_names,
                        "제출 제품 수": total_p_cnt,
                        "신규(4종) 혼입추가": latest_r.get("2. 신규 추가(4종)", ""),
                        "제출 제품 목록": ", ".join([r["생산 제품 목록"] for r in matched_rows if r["생산 제품 목록"]]),
                        "최근 제출일시": latest_r.get("최근 제출일시", ""),
                        "비고": ", ".join(ref_notes)
                    })
                else:
                    missing_records.append({
                        "미제출 업체명": m_rep,
                        "명단 기재 참고제품": ", ".join(ref_prods) if ref_prods else "-",
                        "비고": ", ".join(ref_notes) if ref_notes else "-"
                    })

            submitted_v_df = pd.DataFrame(submitted_records)
            missing_v_df = pd.DataFrame(missing_records)

            total_target_v = len(submitted_records) + len(missing_records)
            done_v_cnt = len(submitted_records)
            miss_v_cnt = len(missing_records)
            progress_pct = round((done_v_cnt / total_target_v) * 100, 1) if total_target_v > 0 else 0.0

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("🎯 전체 대상 업체", f"{total_target_v}개사")
            k2.metric("🟢 제출 완료 업체", f"{done_v_cnt}개사")
            k3.metric("🔴 미제출 업체 (독촉 대상)", f"{miss_v_cnt}개사")
            k4.metric("📈 업체 제출 진행률", f"{progress_pct}%", f"총 등록 제품 {len(sub_df)}건")

            st.progress(min(1.0, progress_pct / 100.0))
            st.markdown(f"**전체 대상 {total_target_v}개 업체 중 {done_v_cnt}개사 제출 완료 ({progress_pct}%) · 미제출 잔여 {miss_v_cnt}개사**")
            st.markdown("---")

            col_miss, col_done = st.columns([4.5, 5.5])
            with col_miss:
                st.markdown(f"#### 🔴 아직 안 낸 미제출 업체 ({miss_v_cnt}개사)")
                if missing_v_df.empty:
                    st.success("🎉 명단에 있는 모든 외부생산업체가 제출을 완료했습니다!")
                else:
                    q_m = st.text_input("🔍 미제출 업체 검색:", key="q_miss_vendor")
                    view_miss = missing_v_df
                    if q_m.strip():
                        view_miss = view_miss[view_miss["미제출 업체명"].astype(str).str.contains(q_m.strip(), case=False, na=False)]
                    st.dataframe(view_miss, use_container_width=True, hide_index=True)
                    st.download_button(
                        label=f"📥 미제출 업체 명단 다운로드 ({len(view_miss)}개사 / CSV)",
                        data=convert_df_to_csv(view_miss),
                        file_name="외부생산업체_미제출_명단.csv",
                        mime="text/csv"
                    )

            with col_done:
                st.markdown(f"#### 🟢 제출 완료 업체 ({done_v_cnt}개사)")
                if submitted_v_df.empty:
                    st.info("아직 제출한 업체가 없습니다.")
                else:
                    st.dataframe(submitted_v_df, use_container_width=True, hide_index=True)
                    st.download_button(
                        label=f"📥 제출 완료 업체 현황 다운로드 ({len(submitted_v_df)}개사 / CSV)",
                        data=convert_df_to_csv(submitted_v_df),
                        file_name="외부생산업체_제출완료_현황.csv",
                        mime="text/csv"
                    )

            if not sub_vendor_summary_df.empty:
                extra_sub_df = sub_vendor_summary_df[~sub_vendor_summary_df["외부생산업체명"].isin(matched_sub_rep_vendors)]
                if not extra_sub_df.empty:
                    with st.expander(f"ℹ️ `외부업체 명단`에 없으나 제출한 업체 ({len(extra_sub_df)}개사 — 상호 표기 차이 확인용)"):
                        st.dataframe(
                            extra_sub_df[["외부생산업체명", "생산 제품 수", "생산 제품 목록", "최근 제출일시"]],
                            use_container_width=True,
                            hide_index=True
                        )

    # ==========================================================
    # [탭 2] 업체별 생산 제품 수 요약 & 전체 제품 알레르기 명단 쭉 보기
    # ==========================================================
    with admin_tab2:
        if sub_df.empty:
            st.info("아직 협력업체에서 제출한 제품 데이터가 없습니다.")
        else:
            st.markdown("### 🏢 업체별 납품 제품 수 현황 (어느 업체가 몇 개를 생산·납품하는지 한눈에 보기)")
            count_view_df = sub_vendor_summary_df[[
                "외부생산업체명",
                "생산 제품 수",
                "신규4종 함유 제품 수",
                "최종 공통 혼입 표시문구",
                "생산 제품 목록",
                "최근 제출일시"
            ]].sort_values(by=["생산 제품 수", "외부생산업체명"], ascending=[False, True]).reset_index(drop=True)

            st.dataframe(count_view_df, use_container_width=True, hide_index=True)

            st.markdown("---")
            st.markdown(f"### 📋 전체 외부생산 제품 알레르기 함유 명단 (총 {len(sub_df)}개 제품)")

            f_c1, f_c2 = st.columns([3.5, 6.5])
            with f_c1:
                vendor_opts = ["전체 업체 보기"] + count_view_df["외부생산업체명"].tolist()
                sel_v_tab2 = st.selectbox("🏢 특정 업체 생산 제품만 모아보기:", options=vendor_opts)
            with f_c2:
                kw_tab2 = st.text_input("🔍 제품명 · 식품유형 · 알레르기 성분 검색 (쉼표로 다중 검색 가능, 예: 참깨, 아몬드, 굴):")

            prod_view_df = sub_df.copy()
            if sel_v_tab2 != "전체 업체 보기":
                prod_view_df = prod_view_df[prod_view_df["_통합제출업체명"] == sel_v_tab2]

            if kw_tab2.strip():
                qs = [q.strip() for q in kw_tab2.split(",") if q.strip()]
                pat = "|".join(re.escape(q) for q in qs)
                prod_view_df = prod_view_df[
                    prod_view_df["외부생산업체명"].astype(str).str.contains(pat, regex=True, na=False) |
                    prod_view_df["제품명"].astype(str).str.contains(pat, regex=True, na=False) |
                    prod_view_df["식품유형"].astype(str).str.contains(pat, regex=True, na=False) |
                    prod_view_df["현행알레르기_함유(22종)"].astype(str).str.contains(pat, regex=True, na=False) |
                    prod_view_df["신규알레르기_함유(4종)"].astype(str).str.contains(pat, regex=True, na=False) |
                    prod_view_df["최종알레르기_함유표시"].astype(str).str.contains(pat, regex=True, na=False) |
                    prod_view_df["공통혼입_최종표기문구"].astype(str).str.contains(pat, regex=True, na=False)
                ]

            export_prod_df = prod_view_df[SUBMISSION_HEADERS].copy()

            html_prod_df = prod_view_df.copy()
            html_prod_df["현행알레르기_함유(22종)"] = html_prod_df["현행알레르기_함유(22종)"].apply(clean_allergen_text)
            html_prod_df["신규알레르기_함유(4종)"] = html_prod_df["신규알레르기_함유(4종)"].apply(clean_allergen_text).apply(highlight_new_allergens)
            html_prod_df["최종알레르기_함유표시"] = html_prod_df["최종알레르기_함유표시"].apply(highlight_new_allergens)
            html_prod_df["공통혼입_최종표기문구"] = html_prod_df["공통혼입_최종표기문구"].apply(highlight_new_allergens)

            disp_cols = [
                "외부생산업체명",
                "제품명",
                "식품유형",
                "현행알레르기_함유(22종)",
                "신규알레르기_함유(4종)",
                "최종알레르기_함유표시",
                "공통혼입_최종표기문구",
                "제출일시"
            ]

            st.markdown(
                """
                <style>
                .oem-list-wrap { max-height: 620px; overflow-y: auto; border: 1px solid #ddd; border-radius: 6px; margin-bottom: 14px; }
                .oem-list-tbl { width: 100%; border-collapse: collapse; font-size: 13.5px; }
                .oem-list-tbl th, .oem-list-tbl td { border: 1px solid #ddd; padding: 8px 10px; text-align: left; vertical-align: top; }
                .oem-list-tbl th { background-color: #f2f4f8; font-weight: bold; position: sticky; top: 0; z-index: 1; }
                </style>
                """,
                unsafe_allow_html=True
            )
            st.markdown(
                f'<div class="oem-list-wrap">{html_prod_df[disp_cols].to_html(classes="oem-list-tbl", index=False, escape=False)}</div>',
                unsafe_allow_html=True
            )

            st.download_button(
                label=f"📥 조회된 제품별 알레르기 전체 명단 다운로드 ({len(export_prod_df)}건 / CSV)",
                data=convert_df_to_csv(export_prod_df),
                file_name="외부생산업체_전체제품_알레르기_명단.csv",
                mime="text/csv"
            )

    # ==========================================================
    # [탭 3] 업체별 공통 혼입문구 한눈에 보기
    # ==========================================================
    with admin_tab3:
        st.markdown("### 🔄 업체별 공통 혼입문구(1. 최신 혼입 22종 / 2. 신규 추가 4종 / 최종 표기문구) 비교표")
        st.caption("각 외부생산업체가 공통 혼입문구를 어떻게 표기하는지, 최신 혼입 항목과 신규 4종 추가 내역을 업체당 1줄로 한눈에 확인합니다.")

        if sub_vendor_summary_df.empty:
            st.info("아직 제출된 업체 데이터가 없습니다.")
        else:
            cross_filter = st.radio(
                "조회 필터:",
                options=[
                    f"전체 제출 업체 ({len(sub_vendor_summary_df)}개사)",
                    "신규 4종(참깨·들깨·아몬드·캐슈넛) 혼입 추가 업체만 보기"
                ],
                horizontal=True
            )

            c_view = sub_vendor_summary_df.copy()
            if cross_filter.startswith("신규 4종"):
                c_view = c_view[
                    c_view["2. 신규 추가(4종)"].apply(has_any_new4) |
                    c_view["최종 공통 혼입 표시문구"].apply(has_any_new4)
                ]

            cross_cols = [
                "외부생산업체명",
                "생산 제품 수",
                "1. 최신 혼입(22종)",
                "2. 신규 추가(4종)",
                "최종 공통 혼입 표시문구",
                "최근 제출일시"
            ]

            export_cross_df = c_view[cross_cols].copy()

            html_cross_df = export_cross_df.copy()
            html_cross_df["1. 최신 혼입(22종)"] = html_cross_df["1. 최신 혼입(22종)"].apply(clean_allergen_text)
            html_cross_df["2. 신규 추가(4종)"] = html_cross_df["2. 신규 추가(4종)"].apply(clean_allergen_text).apply(highlight_new_allergens)
            html_cross_df["최종 공통 혼입 표시문구"] = html_cross_df["최종 공통 혼입 표시문구"].apply(highlight_new_allergens)

            st.markdown(
                """
                <style>
                .oem-list-wrap { max-height: 620px; overflow-y: auto; border: 1px solid #ddd; border-radius: 6px; margin-bottom: 14px; }
                .oem-list-tbl { width: 100%; border-collapse: collapse; font-size: 13.5px; }
                .oem-list-tbl th, .oem-list-tbl td { border: 1px solid #ddd; padding: 8px 10px; text-align: left; vertical-align: top; }
                .oem-list-tbl th { background-color: #f2f4f8; font-weight: bold; position: sticky; top: 0; z-index: 1; }
                </style>
                """,
                unsafe_allow_html=True
            )
            st.markdown(
                f'<div class="oem-list-wrap">{html_cross_df.to_html(classes="oem-list-tbl", index=False, escape=False)}</div>',
                unsafe_allow_html=True
            )

            st.download_button(
                label=f"📥 업체별 공통 혼입문구 비교표 다운로드 ({len(export_cross_df)}개사 / CSV)",
                data=convert_df_to_csv(export_cross_df),
                file_name="외부생산업체별_공통혼입문구_비교표.csv",
                mime="text/csv"
            )
