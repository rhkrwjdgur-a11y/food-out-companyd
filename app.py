import streamlit as st
import gspread
import pandas as pd
import datetime
import re
from functools import lru_cache
from google.oauth2.credentials import Credentials

# ==========================================
# 1. 시스템 및 시트 설정
# ==========================================
st.set_page_config(page_title="외부생산업체 알레르기 및 표시사항 취합 시스템", layout="wide")

try:
    SHEET_ID = st.secrets["GOOGLE_SHEET_ID"]
except KeyError as e:
    st.error(f"⚠️ 시스템 설정 오류: Streamlit Secrets에 {e} 값이 설정되지 않았습니다.")
    st.stop()

ADMIN_PASSWORD = "2082"

SUBMISSION_SHEET_NAME = "제출내역"
MASTER_SHEET_CANDIDATES = ("외부업체 명단", "외부제품 명단")

SUBMISSION_HEADERS = [
    "외부생산업체명",
    "신규4종_공장사용물질",
    "신규4종_진행상태",
    "신규4종_세부계획",
    "공통혼입_1기존",
    "공통혼입_2신규4종추가",
    "공통혼입_3제거",
    "공통혼입_최종표기문구",
    "제품명",
    "식품유형",
    "원재료명(표시사항)",
    "기존알레르기_함유",
    "신규알레르기_함유",
    "최종알레르기_함유표시",
    "제출일시"
]

PROGRESS_STATUS_OPTIONS = [
    "해당없음 (공장 내 신규 4종 미사용 · 기존 표시 유지)",
    "변경 진행 중 (포장재·표시사항 개정 준비 중)",
    "검토 중 (원료사 확인 및 제조라인 검토 중)",
    "변경 완료 (현재 포장재 반영 완료)"
]

DEFAULT_NO_CHANGE_PLAN = "해당없음 (신규 4종 미사용으로 변동 없음)"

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

OLD_ALLERGENS = [
    NONE_OPTION, "난류(가금류)", "우유", "메밀", "땅콩", "대두", "밀", "고등어", "게", "새우",
    "돼지고기", "복숭아", "토마토", "아황산류", "호두", "닭고기", "쇠고기", "오징어", "조개류(굴, 전복, 홍합 포함)", "잣"
]

NEW_ALLERGENS = [
    NONE_OPTION, "참깨", "들깨", "아몬드", "캐슈넛"
]

# 공통 혼입 선택지 분리:
# - 1. 기존 / 3. 제거: 기존 알레르기 19종만 표시
# - 2. 신규: 신규 알레르기 4종만 고정 표시
OLD_CROSS_ALLERGENS = [CROSS_NONE_OPTION] + OLD_ALLERGENS[1:]
NEW_CROSS_ALLERGENS = [CROSS_NONE_OPTION] + NEW_ALLERGENS[1:]

# 원재료명 텍스트 내 잠복 알레르기 자동 점검 키워드 사전
ALLERGEN_KEYWORD_RULES = {
    "난류(가금류)": ["난류", "계란", "달걀", "전란", "난백", "난황", "알부민", "오리알", "메추리알"],
    "우유": ["우유", "원유", "유크림", "버터", "치즈", "분유", "유청", "유당", "카제인", "연유", "유단백"],
    "메밀": ["메밀"],
    "땅콩": ["땅콩", "피넛", "낙화생"],
    "대두": ["대두", "콩기름", "두유", "두부", "된장", "간장", "대두레시틴", "분리대두단백"],
    "밀": ["밀가루", "소맥", "글루텐", "밀단백", "통밀", "듀럼밀"],
    "고등어": ["고등어"],
    "게": ["꽃게", "홍게", "대게", "게살", "게추출"],
    "새우": ["새우"],
    "돼지고기": ["돼지고기", "돈육", "돈지", "베이컨", "라드", "돼지"],
    "복숭아": ["복숭아", "백도", "황도"],
    "토마토": ["토마토", "케첩"],
    "아황산류": ["아황산", "메타중아황산", "산성아황산", "차아황산"],
    "호두": ["호두"],
    "닭고기": ["닭고기", "계육", "치킨"],
    "쇠고기": ["쇠고기", "소고기", "우육", "우지", "비프"],
    "오징어": ["오징어"],
    "조개류(굴, 전복, 홍합 포함)": ["조개", "전복", "홍합", "바지락", "가리비", "모시조개", "재첩", "소라", "꼬막", "굴추출", "굴소스"],
    "잣": ["잣"],
    "참깨": ["참깨", "참기름", "흑임자", "검은깨", "통깨", "볶음깨", "참깨유"],
    "들깨": ["들깨", "들기름", "생들깨", "들깨유", "수임"],
    "아몬드": ["아몬드"],
    "캐슈넛": ["캐슈넛", "캐슈너트", "캐슈"]
}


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
        for cand in ("생산제품명(선택)", "제품명", "품목명", "완제품명", "상품명", "품명"):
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
# 4. 알레르기·혼입문구 자동 계산 및 체크박스 팝오버 UI 헬퍼
# ==========================================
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


def compute_final_cross_allergens(old_list, add_list, remove_list):
    """(1. 기존 + 2. 신규4종 - 3. 제거) 순서로 최종 공통 혼입 대상 물질 리스트를 산출합니다."""
    ordered_base = OLD_ALLERGENS[1:] + NEW_ALLERGENS[1:]
    old_set = {x for x in old_list if "해당없음" not in str(x)}
    add_set = {x for x in add_list if "해당없음" not in str(x)}
    rem_set = {x for x in remove_list if "해당없음" not in str(x)}
    final_set = (old_set | add_set) - rem_set
    return [a for a in ordered_base if a in final_set]


def build_standard_cross_phrase(final_allergen_list):
    """산출된 최종 혼입 알레르기 항목으로 실제 포장지 인쇄용 표준 주의문구를 즉시 생성합니다."""
    if not final_allergen_list:
        return "해당없음 (공통 혼입 표시문구 없음)"
    joined = ", ".join(final_allergen_list)
    josa = get_korean_object_particle(final_allergen_list[-1])
    return f"이 제품은 {joined}{josa} 사용한 제품과 같은 제조시설에서 제조하고 있습니다."


def build_combined_contain_display(old_list, new_list):
    """제품별 기존 알레르기 + 신규 4종 알레르기 함유 항목을 합쳐 포장지 표시용 문자열을 만듭니다."""
    ordered_base = OLD_ALLERGENS[1:] + NEW_ALLERGENS[1:]
    combined_set = {
        x for x in (list(old_list) + list(new_list))
        if x and "해당없음" not in str(x)
    }
    ordered = [a for a in ordered_base if a in combined_set]
    if not ordered:
        return "해당없음"
    return f"{', '.join(ordered)} 함유"


def render_allergen_badge_summary(selected_list):
    """확정된 알레르기 항목을 버튼 하단에 배지 형태로 요약 표시합니다."""
    if not selected_list:
        return "⚪ 미선택 (위 버튼을 눌러 체크 후 [확인] 클릭)"
    if any("해당없음" in str(x) for x in selected_list):
        return "🟩 **해당없음**"
    return "🔴 **" + "**, **".join(str(x) for x in selected_list) + "**"


def render_checkbox_confirm_selector(
    title_label,
    options,
    current_selected,
    key_prefix,
    none_option_label,
    grid_cols=2,
    help_text=""
):
    """
    버튼 클릭 시 체크박스 창이 열리며, 연속으로 체크해도 끊김이 없고
    [✅ 확인 (선택 적용)] 클릭 시 한 번에 반영되는 체크박스 폼 선택기입니다.
    버전 키(sel_ver) 동기화를 통해 '해당없음' <-> 일반 알레르기 전환 시 이전 체크 상태가 남지 않습니다.
    """
    st.markdown(f"**{title_label}**", help=help_text if help_text else None)

    if not current_selected:
        btn_text = "📋 클릭하여 항목 체크하기 (미선택)"
    elif any("해당없음" in str(x) for x in current_selected):
        btn_text = "🟩 해당없음 (변경하려면 클릭)"
    else:
        preview = ", ".join(str(x).split("(")[0] for x in current_selected[:4])
        if len(current_selected) > 4:
            preview += f" 외 {len(current_selected) - 4}건"
        btn_text = f"✅ {len(current_selected)}종 선택됨: {preview}"

    updated_selection = list(current_selected)
    ver_key = f"sel_ver_{key_prefix}"
    cur_ver = int(st.session_state.get(ver_key, 0))
    form_ver = int(st.session_state.get("form_ver", 0))
    scoped_prefix = f"{key_prefix}_fv{form_ver}_sv{cur_ver}"

    container_ctx = (
        st.popover(btn_text, use_container_width=True)
        if hasattr(st, "popover")
        else st.expander(btn_text, expanded=False)
    )

    with container_ctx:
        with st.form(key=f"chk_form_{scoped_prefix}", border=False):
            st.caption("💡 해당 항목을 모두 체크한 뒤 아래 **[✅ 확인 (선택 적용)]** 버튼을 눌러주세요.")

            is_none_default = (none_option_label in current_selected)
            prev_real_selected = [opt for opt in options if opt != none_option_label and opt in current_selected]

            none_checked = st.checkbox(
                none_option_label,
                value=is_none_default,
                key=f"chk_{scoped_prefix}_none"
            )
            st.markdown("<hr style='margin: 6px 0 10px 0; border-top: 1px solid #eee;'>", unsafe_allow_html=True)

            real_items = [opt for opt in options if opt != none_option_label]
            cols = st.columns(max(1, grid_cols))
            checked_real_map = {}
            for idx_opt, opt_name in enumerate(real_items):
                with cols[idx_opt % max(1, grid_cols)]:
                    checked_real_map[opt_name] = st.checkbox(
                        opt_name,
                        value=(opt_name in current_selected),
                        key=f"chk_{scoped_prefix}_{idx_opt}"
                    )

            st.markdown("<div style='margin-top: 8px;'></div>", unsafe_allow_html=True)
            confirm_clicked = st.form_submit_button(
                "✅ 확인 (선택 적용)",
                type="primary",
                use_container_width=True
            )

            if confirm_clicked:
                picked_real = [opt for opt in real_items if checked_real_map.get(opt, False)]
                if picked_real and none_checked:
                    if is_none_default:
                        # 기존에 '해당없음'이었는데 일반 물질을 새로 체크한 경우 -> '해당없음' 자동 해제 후 일반 물질 적용
                        updated_selection = picked_real
                    elif prev_real_selected and set(picked_real).issubset(set(prev_real_selected)):
                        # 기존에 일반 물질이 선택되어 있었는데 '해당없음'을 새로 체크한 경우 -> 일반 물질 자동 해제 후 '해당없음' 적용
                        updated_selection = [none_option_label]
                    else:
                        # 아무것도 없던 상태에서 동시에 둘 다 새로 체크한 경우에도 실제 체크한 알레르기 물질 우선 적용 (중복 에러 방지)
                        updated_selection = picked_real
                elif none_checked:
                    updated_selection = [none_option_label]
                else:
                    updated_selection = picked_real

                # 확인 클릭 시 내부 체크박스 버전을 올려 다음 렌더링에서 확정된 목록과 체크박스가 100% 일치하도록 동기화
                st.session_state[ver_key] = cur_ver + 1

    st.caption(render_allergen_badge_summary(updated_selection))
    return updated_selection, (updated_selection != list(current_selected))


def detect_allergens_in_ingredients(ingredients_text):
    """원재료명 텍스트에서 의심되는 알레르기 유발물질을 자동 탐지합니다."""
    text = str(ingredients_text or "").strip()
    if not text:
        return []
    detected = []
    for allergen, keywords in ALLERGEN_KEYWORD_RULES.items():
        matched_kws = [kw for kw in keywords if kw in text]
        if allergen == "조개류(굴, 전복, 홍합 포함)" and not matched_kws:
            if re.search(r'(?:^|[,(\s/])굴(?:[,)\s/]|추출|농축|분말|$)', text):
                matched_kws.append("굴")
        if matched_kws:
            detected.append((allergen, matched_kws))
    return detected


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
    # [프론트엔드] 외부 생산 협력업체(OEM) 간소화 입력 화면
    # ----------------------------------------------------
    st.title("🏭 외부생산업체 신규 알레르기(4종) 및 제품별 표시사항 등록 시스템")

    # 직전 제출 완료 메시지가 있으면 최상단에 명확히 표시하고 빈 폼을 유지
    if st.session_state.get("submit_success_msg"):
        st.success(st.session_state.pop("submit_success_msg"))
        st.balloons()

    st.markdown("""
    <div style="background-color: #f0f7ff; padding: 16px 18px; border-radius: 8px; border-left: 5px solid #0056b3; margin-bottom: 20px; line-height: 1.6;">
    <strong>📢 [안내] 신규 알레르기 유발물질 4종 추가에 따른 외부생산 완제품 표시사항 조사</strong><br>
    식약처 표시기준 개정에 따라 알레르기 유발물질 의무 표시 대상에 <strong>신규 4종(참깨, 들깨, 아몬드, 캐슈넛)</strong>이 추가됩니다.<br>
    연세유업 제품을 생산하시는 협력업체(제조원)에서는 <strong>① 귀사 신규 4종 진행 계획 및 공통 혼입문구(1회 선택)</strong>와 <strong>② 생산 중인 당사 각 제품별 표시 원재료명 및 알레르기 함유 물질</strong>을 선택·제출해 주시기 바랍니다.
    </div>
    """, unsafe_allow_html=True)

    # 세션 상태 초기화
    if "form_ver" not in st.session_state:
        st.session_state.form_ver = 0
    if "item_count" not in st.session_state:
        st.session_state.item_count = 1
    if "oem_vendor_name" not in st.session_state:
        st.session_state.oem_vendor_name = ""
    if "factory_new4_items" not in st.session_state:
        st.session_state.factory_new4_items = []
    if "factory_progress_status" not in st.session_state:
        st.session_state.factory_progress_status = PROGRESS_STATUS_OPTIONS[0]
    if "factory_detail_plan" not in st.session_state:
        st.session_state.factory_detail_plan = DEFAULT_NO_CHANGE_PLAN
    if "cross_1_old" not in st.session_state:
        st.session_state.cross_1_old = []
    if "cross_2_add" not in st.session_state:
        st.session_state.cross_2_add = []
    if "cross_3_rem" not in st.session_state:
        st.session_state.cross_3_rem = []
    if "cross_final_phrase" not in st.session_state:
        st.session_state.cross_final_phrase = ""
    if "oem_items" not in st.session_state:
        st.session_state.oem_items = [{} for _ in range(100)]

    fv = int(st.session_state.form_ver)

    def save_item_field(idx, key, val):
        st.session_state.oem_items[idx][key] = val

    def sync_auto_cross_phrase():
        """1.기존 / 2.신규 / 3.제거 변경 시 즉시 표준 혼입문구를 재계산하여 입력칸에 자동 반영합니다."""
        comp = compute_final_cross_allergens(
            st.session_state.cross_1_old,
            st.session_state.cross_2_add,
            st.session_state.cross_3_rem
        )
        new_phrase = build_standard_cross_phrase(comp)
        st.session_state.cross_final_phrase = new_phrase
        st.session_state[f"cross_phrase_widget_v{fv}"] = new_phrase

    def on_progress_status_change():
        """진행 상태 변경 시 '해당없음'이면 자동 문구를 채우고, 변경 진행/검토 중이면 직접 적을 수 있게 비워줍니다."""
        sel_st = st.session_state.get(f"progress_status_widget_v{fv}", PROGRESS_STATUS_OPTIONS[0])
        st.session_state.factory_progress_status = sel_st
        if sel_st.startswith("해당없음"):
            st.session_state.factory_detail_plan = DEFAULT_NO_CHANGE_PLAN
            st.session_state[f"detail_plan_widget_v{fv}"] = DEFAULT_NO_CHANGE_PLAN
        else:
            if st.session_state.factory_detail_plan == DEFAULT_NO_CHANGE_PLAN:
                st.session_state.factory_detail_plan = ""
                st.session_state[f"detail_plan_widget_v{fv}"] = ""

    def reset_all_form():
        """폼 버전(form_ver)을 증가시켜 이미 렌더링된 위젯 키 충돌 없이 전체 입력칸을 깨끗하게 초기화합니다."""
        st.session_state.form_ver = int(st.session_state.get("form_ver", 0)) + 1
        st.session_state.item_count = 1
        st.session_state.oem_vendor_name = ""
        st.session_state.factory_new4_items = []
        st.session_state.factory_progress_status = PROGRESS_STATUS_OPTIONS[0]
        st.session_state.factory_detail_plan = DEFAULT_NO_CHANGE_PLAN
        st.session_state.cross_1_old = []
        st.session_state.cross_2_add = []
        st.session_state.cross_3_rem = []
        st.session_state.cross_final_phrase = ""
        st.session_state.oem_items = [{} for _ in range(100)]

    # ----------------------------------------------------
    # STEP 1: 외부 생산업체 정보 및 신규 알레르기 4종 진행 계획 (객관식 + 1줄 메모)
    # ----------------------------------------------------
    st.markdown("### 1️⃣ 외부 생산업체(제조원) 정보 및 신규 알레르기 4종 진행 계획 (1회 작성)")
    col_v1, col_v2 = st.columns([2, 3])
    with col_v1:
        vendor_name = st.text_input(
            "🏢 외부 생산업체명 (사업자등록증 / 표시사항 제조원명 기준, 필수)",
            value=st.session_state.oem_vendor_name,
            placeholder="예: ㈜OO식품",
            key=f"vendor_name_widget_v{fv}"
        )
        st.session_state.oem_vendor_name = vendor_name

        factory_new4, changed_f4 = render_checkbox_confirm_selector(
            title_label="🚨 신규 4종(참깨·들깨·아몬드·캐슈넛) 중 귀사 공장 내 사용/추가 물질 (필수)",
            options=NEW_ALLERGENS,
            current_selected=st.session_state.factory_new4_items,
            key_prefix="factory_new4",
            none_option_label=NONE_OPTION,
            grid_cols=2,
            help_text="귀사 제조시설에서 사용 중이거나 추가 예정인 신규 4종 물질을 체크한 뒤 [확인]을 눌러주세요."
        )
        if changed_f4:
            st.session_state.factory_new4_items = factory_new4
            if any("해당없음" not in str(x) for x in factory_new4) and st.session_state.factory_progress_status.startswith("해당없음"):
                st.session_state.factory_progress_status = PROGRESS_STATUS_OPTIONS[1]
                st.session_state[f"progress_status_widget_v{fv}"] = PROGRESS_STATUS_OPTIONS[1]
                if st.session_state.factory_detail_plan == DEFAULT_NO_CHANGE_PLAN:
                    st.session_state.factory_detail_plan = ""
                    st.session_state[f"detail_plan_widget_v{fv}"] = ""
            elif all("해당없음" in str(x) for x in factory_new4):
                st.session_state.factory_progress_status = PROGRESS_STATUS_OPTIONS[0]
                st.session_state[f"progress_status_widget_v{fv}"] = PROGRESS_STATUS_OPTIONS[0]
                st.session_state.factory_detail_plan = DEFAULT_NO_CHANGE_PLAN
                st.session_state[f"detail_plan_widget_v{fv}"] = DEFAULT_NO_CHANGE_PLAN
            st.rerun()

    with col_v2:
        cur_st_idx = (
            PROGRESS_STATUS_OPTIONS.index(st.session_state.factory_progress_status)
            if st.session_state.factory_progress_status in PROGRESS_STATUS_OPTIONS
            else 0
        )
        progress_status = st.selectbox(
            "📌 신규 4종 관련 귀사 표시사항 변경 진행 상태 (선택, 필수)",
            options=PROGRESS_STATUS_OPTIONS,
            index=cur_st_idx,
            key=f"progress_status_widget_v{fv}",
            on_change=on_progress_status_change
        )
        st.session_state.factory_progress_status = progress_status

        detail_plan = st.text_input(
            "🗓️ 세부 진행 계획 또는 포장재 적용 예정 시기 (1줄 요약, 필수)",
            value=st.session_state.factory_detail_plan,
            key=f"detail_plan_widget_v{fv}",
            placeholder="예: 2027년 상반기 포장재 발주분부터 혼입문구에 '참깨, 아몬드' 추가 반영 예정"
        )
        st.session_state.factory_detail_plan = detail_plan
        st.caption("💡 '해당없음(미사용)' 선택 시 자동 입력되며, 변경 진행·검토 중인 경우에만 예정 시기나 계획을 간단히 적어주세요.")

    st.markdown("<hr style='border:1px solid #e0e0e0'>", unsafe_allow_html=True)

    # ----------------------------------------------------
    # STEP 2: 공통 알레르기 혼입 가능성 표시사항 (공통 1회 작성 · 자동 완성)
    # ----------------------------------------------------
    st.markdown("### 2️⃣ 공통 알레르기 혼입 가능성 표시사항 (공통 1회 작성)")
    st.caption("💡 각 항목 버튼을 열어 체크 후 **[✅ 확인 (선택 적용)]**을 누르시면 아래 최종 공통 혼입 표시문구가 자동으로 완성됩니다.")

    c_col1, c_col2, c_col3 = st.columns(3)
    with c_col1:
        cross_old, changed_c1 = render_checkbox_confirm_selector(
            title_label="1. 기존 (현재 표시 중인 기존 19종 혼입, 필수)",
            options=OLD_CROSS_ALLERGENS,
            current_selected=st.session_state.cross_1_old,
            key_prefix="cross_1_old",
            none_option_label=CROSS_NONE_OPTION,
            grid_cols=2,
            help_text="현재 포장지 혼입문구에 표기 중인 기존 알레르기 항목을 모두 체크한 뒤 [확인]을 누르세요."
        )
        if changed_c1:
            st.session_state.cross_1_old = cross_old
            sync_auto_cross_phrase()
            st.rerun()

    with c_col2:
        cross_add, changed_c2 = render_checkbox_confirm_selector(
            title_label="2. 신규 (새로 추가하는 신규 4종 혼입, 필수)",
            options=NEW_CROSS_ALLERGENS,
            current_selected=st.session_state.cross_2_add,
            key_prefix="cross_2_add",
            none_option_label=CROSS_NONE_OPTION,
            grid_cols=2,
            help_text="신규 알레르기 4종(참깨, 들깨, 아몬드, 캐슈넛) 중 혼입문구에 새로 추가하는 항목만 체크한 뒤 [확인]을 누르세요."
        )
        if changed_c2:
            st.session_state.cross_2_add = cross_add
            sync_auto_cross_phrase()
            st.rerun()

    with c_col3:
        cross_rem, changed_c3 = render_checkbox_confirm_selector(
            title_label="3. 제거 (이번 변경 시 없애는 기존 혼입, 필수)",
            options=OLD_CROSS_ALLERGENS,
            current_selected=st.session_state.cross_3_rem,
            key_prefix="cross_3_rem",
            none_option_label=CROSS_NONE_OPTION,
            grid_cols=2,
            help_text="원료 단종·라인 분리 등으로 이번 변경과 함께 기존 혼입문구에서 삭제(제거)하는 항목이 있으면 체크하세요. 없으면 '해당없음'을 선택하세요."
        )
        if changed_c3:
            st.session_state.cross_3_rem = cross_rem
            sync_auto_cross_phrase()
            st.rerun()

    computed_cross_items = compute_final_cross_allergens(
        st.session_state.cross_1_old,
        st.session_state.cross_2_add,
        st.session_state.cross_3_rem
    )

    st.markdown(
        f"""
        <div style="background-color: #fff8e6; padding: 12px 16px; border-radius: 6px; border-left: 4px solid #ff9800; margin: 8px 0 12px 0; font-size: 14px;">
        <strong>🔄 [1. 기존 + 2. 신규(4종) - 3. 제거] 최종 혼입 대상 물질 ({len(computed_cross_items)}종):</strong>
        <span style="color: #b35900; font-weight: bold;"> {', '.join(computed_cross_items) if computed_cross_items else '없음 (해당없음)'}</span>
        </div>
        """,
        unsafe_allow_html=True
    )

    cross_final_text = st.text_area(
        "📌 최종 공통 혼입 표시문구 (위 선택에 따라 자동 입력됨 · 자사 표기 문구가 다를 경우에만 수정하세요)",
        value=st.session_state.cross_final_phrase,
        height=76,
        key=f"cross_phrase_widget_v{fv}",
        placeholder="위 1·2·3번 항목을 선택하고 [확인]을 누르면 표준 혼입문구가 자동으로 채워집니다."
    )
    st.session_state.cross_final_phrase = cross_final_text

    st.markdown("<hr style='border:2px solid #ddd'>", unsafe_allow_html=True)

    # ----------------------------------------------------
    # STEP 3: 생산 제품별 원재료명 & 알레르기 함유 입력 (다중 품목)
    # ----------------------------------------------------
    st.markdown("### 3️⃣ 연세유업 생산 제품별 표시사항 입력 (원재료명 · 알레르기 함유)")
    col_num1, col_num2, col_num3 = st.columns([3, 2, 2.5])
    with col_num1:
        new_count = st.number_input(
            "귀사에서 생산 중인 연세유업 제품 개수를 입력하세요",
            min_value=1,
            value=int(st.session_state.item_count),
            step=1,
            key=f"item_count_widget_v{fv}_{st.session_state.item_count}"
        )
    with col_num2:
        st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
        if st.button("입력칸 개수 적용", type="secondary", use_container_width=True):
            st.session_state.item_count = int(new_count)
            st.rerun()
    with col_num3:
        st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
        if st.button("➕ 제품 입력칸 1개 바로 추가", type="secondary", use_container_width=True):
            st.session_state.item_count = int(st.session_state.item_count) + 1
            st.rerun()

    st.markdown("---")

    items_payload = []

    for i in range(int(st.session_state.item_count)):
        cur_item = st.session_state.oem_items[i]
        st.markdown(f"#### 📦 생산 제품 {i + 1}")

        p_col1, p_col2 = st.columns([3, 2])
        with p_col1:
            p_name = st.text_input(
                "🏷️ 제품명 (실제 포장지 한글표시사항에 표기되는 제품명, 필수)",
                value=cur_item.get("name", ""),
                placeholder="예: 연세 고소한 아몬드 & 검은콩 두유 190mL",
                key=f"p_name_{i}_v{fv}"
            )
            save_item_field(i, "name", p_name)

        with p_col2:
            default_t_idx = 0
            if cur_item.get("type") in FOOD_TYPES:
                default_t_idx = FOOD_TYPES.index(cur_item["type"])
            p_type = st.selectbox(
                "🥛 식품유형 (타이핑하여 검색 가능, 필수)",
                options=FOOD_TYPES,
                index=default_t_idx,
                key=f"p_type_{i}_v{fv}"
            )
            save_item_field(i, "type", p_type)

        p_col3, p_col4 = st.columns([3, 2])
        with p_col3:
            p_ingredients = st.text_area(
                "📝 제품에 표시하는 원재료명 (포장지에 인쇄되는 원재료명 및 복합원재료 괄호 표기 전체, 필수)",
                value=cur_item.get("ingredients", ""),
                height=145,
                placeholder="포장지 한글표시사항의 '원재료명' 칸에 실제로 표시하는 내용을 그대로 기재해 주세요.",
                key=f"p_ing_{i}_v{fv}"
            )
            save_item_field(i, "ingredients", p_ingredients)

        with p_col4:
            p_old_alg, changed_poa = render_checkbox_confirm_selector(
                title_label="⚠️ 기존 알레르기 함유 물질 (원재료 함유 기준, 필수)",
                options=OLD_ALLERGENS,
                current_selected=cur_item.get("old_alg", []),
                key_prefix=f"prod_oa_{i}",
                none_option_label=NONE_OPTION,
                grid_cols=2,
                help_text="이 제품 원재료에 직접 함유된 기존 알레르기 물질을 모두 체크한 뒤 [확인]을 눌러주세요."
            )
            if changed_poa:
                save_item_field(i, "old_alg", p_old_alg)
                st.rerun()

            p_new_alg, changed_pna = render_checkbox_confirm_selector(
                title_label="🚨 신규 알레르기(4종) 함유 물질 (원재료 함유 기준, 필수)",
                options=NEW_ALLERGENS,
                current_selected=cur_item.get("new_alg", []),
                key_prefix=f"prod_na_{i}",
                none_option_label=NONE_OPTION,
                grid_cols=2,
                help_text="이 제품 원재료에 직접 함유된 신규 4종(참깨·들깨·아몬드·캐슈넛)을 체크한 뒤 [확인]을 눌러주세요."
            )
            if changed_pna:
                save_item_field(i, "new_alg", p_new_alg)
                st.rerun()

        auto_contain_str = build_combined_contain_display(p_old_alg, p_new_alg)
        st.caption(f"📌 **자동 조합된 이 제품의 알레르기 함유 표시:** `{auto_contain_str}`")

        # 실시간 원재료명 키워드 누락 참고 알림
        if p_ingredients.strip():
            suspected = detect_allergens_in_ingredients(p_ingredients)
            selected_set = {x for x in (p_old_alg + p_new_alg) if "해당없음" not in str(x)}
            unselected_suspects = [f"{alg}({', '.join(kws)})" for alg, kws in suspected if alg not in selected_set]
            if unselected_suspects:
                st.warning(
                    f"💡 [작성 참고] 입력하신 원재료명에 **{', '.join(unselected_suspects)}** 관련 단어가 포함되어 있습니다. "
                    f"실제 함유 대상인 경우 우측 알레르기 함유 칸에서 체크 후 [확인]을 눌러주세요."
                )

        items_payload.append({
            "name": p_name.strip(),
            "type": p_type,
            "ingredients": p_ingredients.strip(),
            "old_alg": p_old_alg,
            "new_alg": p_new_alg,
            "contain_display": auto_contain_str
        })

        st.markdown("<hr style='border:1px dashed #ccc'>", unsafe_allow_html=True)

    col_sub_btn, col_rst_btn = st.columns([8, 2])
    with col_sub_btn:
        submit_btn = st.button("📤 작성한 내용 제출하기", type="primary", use_container_width=True)
    with col_rst_btn:
        if st.button("🗑️ 전체 초기화", use_container_width=True):
            reset_all_form()
            st.rerun()

    if submit_btn:
        has_err = False

        if not vendor_name.strip():
            st.error("❌ [1번 항목] 외부 생산업체명을 반드시 입력해 주세요.")
            has_err = True

        if not st.session_state.factory_new4_items:
            st.error("❌ [1번 항목] 신규 4종 중 귀사 공장 내 사용/추가 물질을 체크 후 [확인]을 눌러주세요. (없으면 '해당없음')")
            has_err = True
        elif NONE_OPTION in st.session_state.factory_new4_items and len(st.session_state.factory_new4_items) > 1:
            st.error("❌ [1번 항목] 신규 4종 선택에서 '해당없음'과 실제 알레르기 물질을 동시에 선택할 수 없습니다.")
            has_err = True

        if not detail_plan.strip():
            st.error("❌ [1번 항목] 세부 진행 계획 또는 포장재 적용 예정 시기를 한 줄로 적어주세요.")
            has_err = True

        for label_nm, sel_vals in [
            ("1. 기존 혼입 항목", st.session_state.cross_1_old),
            ("2. 신규(4종) 추가 혼입 항목", st.session_state.cross_2_add),
            ("3. 제거 혼입 항목", st.session_state.cross_3_rem)
        ]:
            if not sel_vals:
                st.error(f"❌ [2번 공통 혼입문구] '{label_nm}' 버튼을 열어 체크 후 [확인]을 눌러주세요. (없으면 '해당없음' 선택)")
                has_err = True
            elif CROSS_NONE_OPTION in sel_vals and len(sel_vals) > 1:
                st.error(f"❌ [2번 공통 혼입문구] '{label_nm}'에서 '해당없음'과 다른 알레르기 물질을 중복 선택할 수 없습니다.")
                has_err = True

        final_cross_clean = cross_final_text.strip() or build_standard_cross_phrase(computed_cross_items)

        for idx, item in enumerate(items_payload):
            if not item["name"] or item["type"] == "선택하세요 (검색 가능)" or not item["ingredients"]:
                st.error(f"❌ [생산 제품 {idx + 1}] 필수 항목(제품명, 식품유형, 제품에 표시하는 원재료명)이 누락되었습니다.")
                has_err = True

            if not item["old_alg"]:
                st.error(f"❌ [생산 제품 {idx + 1}] 기존 알레르기 함유 여부를 체크 후 [확인]을 눌러주세요. (없으면 '해당없음')")
                has_err = True
            elif NONE_OPTION in item["old_alg"] and len(item["old_alg"]) > 1:
                st.error(f"❌ [생산 제품 {idx + 1}] 기존 알레르기에서 '해당없음'과 다른 물질을 중복 선택할 수 없습니다.")
                has_err = True

            if not item["new_alg"]:
                st.error(f"❌ [생산 제품 {idx + 1}] 신규 알레르기(4종) 함유 여부를 체크 후 [확인]을 눌러주세요. (없으면 '해당없음')")
                has_err = True
            elif NONE_OPTION in item["new_alg"] and len(item["new_alg"]) > 1:
                st.error(f"❌ [생산 제품 {idx + 1}] 신규 알레르기(4종)에서 '해당없음'과 다른 물질을 중복 선택할 수 없습니다.")
                has_err = True

        if not has_err:
            submitted_vendor = vendor_name.strip()
            now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            f_new4_str = format_allergen_list(st.session_state.factory_new4_items)
            c1_str = format_allergen_list(st.session_state.cross_1_old)
            c2_str = format_allergen_list(st.session_state.cross_2_add)
            c3_str = format_allergen_list(st.session_state.cross_3_rem)

            rows_to_append = []
            for item in items_payload:
                # 구글 시트 '제출내역' A~O열 (15개 컬럼):
                # A:외부생산업체명, B:신규4종_공장사용물질, C:신규4종_진행상태, D:신규4종_세부계획,
                # E:공통혼입_1기존, F:공통혼입_2신규4종추가, G:공통혼입_3제거, H:공통혼입_최종표기문구,
                # I:제품명, J:식품유형, K:원재료명(표시사항),
                # L:기존알레르기_함유, M:신규알레르기_함유, N:최종알레르기_함유표시, O:제출일시
                rows_to_append.append([
                    submitted_vendor,
                    f_new4_str,
                    progress_status,
                    detail_plan.strip(),
                    c1_str,
                    c2_str,
                    c3_str,
                    final_cross_clean,
                    item["name"],
                    item["type"],
                    item["ingredients"],
                    format_allergen_list(item["old_alg"]),
                    format_allergen_list(item["new_alg"]),
                    item["contain_display"],
                    now_str
                ])

            with st.spinner(f"총 {len(rows_to_append)}개 제품의 표시사항 데이터를 저장 중입니다..."):
                res = append_rows_to_sheet(rows_to_append)

            if res is True:
                load_submission_data.clear()
                reset_all_form()
                st.session_state["submit_success_msg"] = (
                    f"🎉 [{submitted_vendor}] 총 {len(rows_to_append)}개 제품의 표시사항 및 공통 혼입문구가 정상 제출되었습니다! 협조해 주셔서 감사합니다."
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
        st.title("🛡️ 외부생산(OEM) 표시사항·혼입문구 취합 현황 대시보드")
    with col_adm_refresh:
        st.markdown("<div style='margin-top: 22px;'></div>", unsafe_allow_html=True)
        if st.button("🔄 최신 시트 데이터 새로고침", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    raw_df = load_submission_data()
    vendor_master_df = load_vendor_master_data()

    # 제출 데이터 정리 (이전 테스트 시트 헤더와도 하위 호환 보장)
    sub_df = pd.DataFrame()
    if not raw_df.empty:
        sub_df = raw_df.copy()
        if "공통혼입_2신규4종추가" not in sub_df.columns and "공통혼입_2신규추가" in sub_df.columns:
            sub_df["공통혼입_2신규4종추가"] = sub_df["공통혼입_2신규추가"]
        if "신규4종_세부계획" not in sub_df.columns and "신규4종_공장변경내역" in sub_df.columns:
            sub_df["신규4종_세부계획"] = sub_df["신규4종_공장변경내역"]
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
            new4_prod_cnt = sum(1 for _, r in grp.iterrows() if has_any_new4(r.get("신규알레르기_함유", "")))
            sub_vendor_summary_list.append({
                "외부생산업체명": rep_v,
                "생산 제품 수": len(grp),
                "고유 제품명 수": len(unique_prods),
                "신규4종 함유 제품 수": new4_prod_cnt,
                "신규4종_공장사용물질": latest.get("신규4종_공장사용물질", ""),
                "신규4종_진행상태": latest.get("신규4종_진행상태", ""),
                "신규4종_세부계획": latest.get("신규4종_세부계획", ""),
                "1. 기존 혼입": latest.get("공통혼입_1기존", ""),
                "2. 신규(4종) 추가": latest.get("공통혼입_2신규4종추가", ""),
                "3. 제거 항목": latest.get("공통혼입_3제거", ""),
                "최종 공통 혼입 표시문구": latest.get("공통혼입_최종표기문구", ""),
                "생산 제품 목록": ", ".join(unique_prods),
                "최근 제출일시": latest.get("제출일시", "")
            })

    sub_vendor_summary_df = pd.DataFrame(sub_vendor_summary_list)

    admin_tab1, admin_tab2, admin_tab3 = st.tabs([
        "📊 1. 업체 제출 현황 및 진행률 (미제출 확인)",
        "📦 2. 업체별 생산 제품 수 & 전체 제품 명단",
        "🔄 3. 업체별 공통 혼입문구 & 진행계획 한눈에 보기"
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
                sum(1 for _, r in sub_vendor_summary_df.iterrows() if has_any_new4(r.get("2. 신규(4종) 추가", "")) or has_any_new4(r.get("신규4종_공장사용물질", "")))
                if not sub_vendor_summary_df.empty else 0
            )
            c1.metric("🟢 현재까지 제출한 업체 수", f"{sub_v_cnt}개사")
            c2.metric("📦 총 등록된 생산 제품 수", f"{sub_p_cnt}개")
            c3.metric("🚨 신규 4종 해당(사용/추가) 업체", f"{new4_v_cnt}개사")

            if not sub_vendor_summary_df.empty:
                st.markdown("#### 🟢 현재 제출 완료 업체 목록")
                st.dataframe(
                    sub_vendor_summary_df[["외부생산업체명", "생산 제품 수", "신규4종_진행상태", "최종 공통 혼입 표시문구", "생산 제품 목록", "최근 제출일시"]],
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
                        "신규4종 진행상태": latest_r.get("신규4종_진행상태", ""),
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
    # [탭 2] 업체별 생산 제품 수 요약 & 전체 제품 명단 쭉 보기
    # ==========================================================
    with admin_tab2:
        if sub_df.empty:
            st.info("아직 협력업체에서 제출한 제품 데이터가 없습니다.")
        else:
            st.markdown("### 🏢 업체별 생산 제품 수 현황 (어느 업체가 몇 개를 생산하는지 한눈에 보기)")
            count_view_df = sub_vendor_summary_df[[
                "외부생산업체명",
                "생산 제품 수",
                "신규4종 함유 제품 수",
                "신규4종_진행상태",
                "생산 제품 목록",
                "최근 제출일시"
            ]].sort_values(by=["생산 제품 수", "외부생산업체명"], ascending=[False, True]).reset_index(drop=True)

            st.dataframe(count_view_df, use_container_width=True, hide_index=True)

            st.markdown("---")
            st.markdown(f"### 📋 전체 외부생산 제품 표시사항 명단 (총 {len(sub_df)}개 제품)")

            f_c1, f_c2 = st.columns([3.5, 6.5])
            with f_c1:
                vendor_opts = ["전체 업체 보기"] + count_view_df["외부생산업체명"].tolist()
                sel_v_tab2 = st.selectbox("🏢 특정 업체 생산 제품만 모아보기:", options=vendor_opts)
            with f_c2:
                kw_tab2 = st.text_input("🔍 제품명 · 원재료명 · 알레르기 성분 검색 (쉼표로 다중 검색 가능, 예: 참깨, 아몬드, 두유):")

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
                    prod_view_df["원재료명(표시사항)"].astype(str).str.contains(pat, regex=True, na=False) |
                    prod_view_df["최종알레르기_함유표시"].astype(str).str.contains(pat, regex=True, na=False) |
                    prod_view_df["공통혼입_최종표기문구"].astype(str).str.contains(pat, regex=True, na=False)
                ]

            export_prod_df = prod_view_df[SUBMISSION_HEADERS].copy()

            html_prod_df = prod_view_df.copy()
            html_prod_df["기존알레르기_함유"] = html_prod_df["기존알레르기_함유"].apply(clean_allergen_text)
            html_prod_df["신규알레르기_함유"] = html_prod_df["신규알레르기_함유"].apply(clean_allergen_text).apply(highlight_new_allergens)
            html_prod_df["최종알레르기_함유표시"] = html_prod_df["최종알레르기_함유표시"].apply(highlight_new_allergens)
            html_prod_df["공통혼입_최종표기문구"] = html_prod_df["공통혼입_최종표기문구"].apply(highlight_new_allergens)

            disp_cols = [
                "외부생산업체명",
                "제품명",
                "식품유형",
                "원재료명(표시사항)",
                "기존알레르기_함유",
                "신규알레르기_함유",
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
                label=f"📥 조회된 제품별 표시사항 전체 명단 다운로드 ({len(export_prod_df)}건 / CSV)",
                data=convert_df_to_csv(export_prod_df),
                file_name="외부생산업체_전체제품_표시사항_명단.csv",
                mime="text/csv"
            )

    # ==========================================================
    # [탭 3] 업체별 공통 혼입문구 & 신규 4종 진행계획 한눈에 보기
    # ==========================================================
    with admin_tab3:
        st.markdown("### 🔄 업체별 공통 혼입문구(기존 / 신규 4종 / 제거) 및 진행계획 비교표")
        st.caption("각 외부생산업체가 공통 혼입문구를 어떻게 표기하는지, 신규 4종 추가·제거 내역과 변경 일정을 업체당 1줄로 한눈에 확인합니다.")

        if sub_vendor_summary_df.empty:
            st.info("아직 제출된 업체 데이터가 없습니다.")
        else:
            cross_filter = st.radio(
                "조회 필터:",
                options=[
                    f"전체 제출 업체 ({len(sub_vendor_summary_df)}개사)",
                    "신규 4종(참깨·들깨·아몬드·캐슈넛) 추가·사용 업체만 보기",
                    "표시사항 변경 진행 중 / 검토 중인 업체만 보기"
                ],
                horizontal=True
            )

            c_view = sub_vendor_summary_df.copy()
            if cross_filter.startswith("신규 4종"):
                c_view = c_view[
                    c_view["2. 신규(4종) 추가"].apply(has_any_new4) |
                    c_view["신규4종_공장사용물질"].apply(has_any_new4) |
                    c_view["최종 공통 혼입 표시문구"].apply(has_any_new4)
                ]
            elif cross_filter.startswith("표시사항 변경"):
                c_view = c_view[
                    c_view["신규4종_진행상태"].astype(str).str.contains("진행 중|검토 중", regex=True, na=False)
                ]

            cross_cols = [
                "외부생산업체명",
                "생산 제품 수",
                "신규4종_공장사용물질",
                "신규4종_진행상태",
                "신규4종_세부계획",
                "1. 기존 혼입",
                "2. 신규(4종) 추가",
                "3. 제거 항목",
                "최종 공통 혼입 표시문구",
                "최근 제출일시"
            ]

            export_cross_df = c_view[cross_cols].copy()

            html_cross_df = export_cross_df.copy()
            html_cross_df["신규4종_공장사용물질"] = html_cross_df["신규4종_공장사용물질"].apply(clean_allergen_text).apply(highlight_new_allergens)
            html_cross_df["1. 기존 혼입"] = html_cross_df["1. 기존 혼입"].apply(clean_allergen_text)
            html_cross_df["2. 신규(4종) 추가"] = html_cross_df["2. 신규(4종) 추가"].apply(clean_allergen_text).apply(highlight_new_allergens)
            html_cross_df["3. 제거 항목"] = html_cross_df["3. 제거 항목"].apply(clean_allergen_text)
            html_cross_df["최종 공통 혼입 표시문구"] = html_cross_df["최종 공통 혼입 표시문구"].apply(highlight_new_allergens)

            st.markdown(
                f'<div class="oem-list-wrap">{html_cross_df.to_html(classes="oem-list-tbl", index=False, escape=False)}</div>',
                unsafe_allow_html=True
            )

            st.download_button(
                label=f"📥 업체별 공통 혼입문구 & 진행계획 비교표 다운로드 ({len(export_cross_df)}개사 / CSV)",
                data=convert_df_to_csv(export_cross_df),
                file_name="외부생산업체별_공통혼입문구_및_진행계획.csv",
                mime="text/csv"
            )
