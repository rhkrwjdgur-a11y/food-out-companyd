import streamlit as st
import google.generativeai as genai
import gspread
import pandas as pd
import datetime
import json
import re
from functools import lru_cache
from google.oauth2.credentials import Credentials

# ==========================================
# 1. 시스템 및 API 설정
# ==========================================
st.set_page_config(page_title="외부생산업체 알레르기 및 표시사항 취합 시스템", layout="wide")

try:
    SHEET_ID = st.secrets["GOOGLE_SHEET_ID"]
except KeyError as e:
    st.error(f"⚠️ 시스템 설정 오류: Streamlit Secrets에 {e} 값이 설정되지 않았습니다.")
    st.stop()

GEMINI_API_KEY = st.secrets.get("GEMINI_API_KEY", "")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
MODEL_NAME = "gemini-3.8-flash"

ADMIN_PASSWORD = "2082"

SUBMISSION_SHEET_NAME = "제출내역"
MASTER_SHEET_NAME = "외부제품 명단"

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

ALL_CROSS_ALLERGENS = [CROSS_NONE_OPTION] + OLD_ALLERGENS[1:] + NEW_ALLERGENS[1:]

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
# 2. 구글 시트 통신 함수 (파일 첨부 제외 · 시트 전용)
# ==========================================
SUBMISSION_HEADERS = [
    "제품코드",
    "외부생산업체명",
    "신규4종_공장변경내역",
    "공통혼입_1기존",
    "공통혼입_2신규추가",
    "공통혼입_3제거",
    "공통혼입_최종표기문구",
    "제품명",
    "식품유형",
    "원재료명(표시사항)",
    "기존알레르기_함유",
    "신규알레르기_함유",
    "최종알레르기_함유표시",
    "제출일시",
    "검증상태",
    "검증메모"
]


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
    """여러 제품 제출 데이터를 단 1회 API 호출로 구글 시트에 일괄 저장합니다."""
    try:
        creds = get_google_creds()
        gc = gspread.authorize(creds)
        sh = gc.open_by_key(SHEET_ID)
        worksheet = get_submission_worksheet(sh)
        worksheet.append_rows(rows_data, value_input_option="USER_ENTERED")
        return True
    except Exception as e:
        return str(e)


def update_row_data(row_index_str, update_dict):
    """A~P열 구글 시트 순서 매핑 후 단 1회 batch_update API 호출로 일괄 업데이트합니다."""
    try:
        creds = get_google_creds()
        gc = gspread.authorize(creds)
        sh = gc.open_by_key(SHEET_ID)
        worksheet = get_submission_worksheet(sh)

        col_map = {
            '제품코드': 'A',
            '외부생산업체명': 'B',
            '신규4종_공장변경내역': 'C',
            '공통혼입_1기존': 'D',
            '공통혼입_2신규추가': 'E',
            '공통혼입_3제거': 'F',
            '공통혼입_최종표기문구': 'G',
            '제품명': 'H',
            '식품유형': 'I',
            '원재료명(표시사항)': 'J',
            '기존알레르기_함유': 'K',
            '신규알레르기_함유': 'L',
            '최종알레르기_함유표시': 'M',
            '제출일시': 'N',
            '검증상태': 'O',
            '검증메모': 'P'
        }

        batch_payload = []
        for key, val in update_dict.items():
            if key in col_map:
                batch_payload.append({
                    'range': f'{col_map[key]}{row_index_str}',
                    'values': [[str(val)]]
                })

        if batch_payload:
            worksheet.batch_update(batch_payload)
        return True
    except Exception as e:
        return str(e)


@st.cache_data(ttl=120)
def load_sheet_data():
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


def clean_code_str(val):
    """제품코드 문자열 정제 (소수점 .0 등 제거)."""
    if pd.isna(val):
        return ""
    s = str(val).strip()
    if s.endswith(".0"):
        s = s[:-2]
    return s


def standardize_master_columns(df_m):
    """'외부제품 명단' 시트의 다양한 컬럼명(품목코드/제품코드, 거래처명/업체명/제조원 등)을 자동 표준화합니다."""
    if df_m is None or df_m.empty:
        return pd.DataFrame()
    df_m = df_m.copy()
    df_m.columns = [str(c).strip() for c in df_m.columns]

    # 코드 컬럼 매핑
    if '제품코드' not in df_m.columns:
        for cand in ('품목코드', '완제품코드', '코드', '품번'):
            if cand in df_m.columns:
                df_m['제품코드'] = df_m[cand]
                break
    if '제품코드' not in df_m.columns:
        df_m['제품코드'] = [f"OEM-{idx+1:03d}" for idx in range(len(df_m))]

    # 제품명 컬럼 매핑
    if '제품명' not in df_m.columns:
        for cand in ('품목명', '완제품명', '상품명', '품명'):
            if cand in df_m.columns:
                df_m['제품명'] = df_m[cand]
                break
    if '제품명' not in df_m.columns:
        df_m['제품명'] = ""

    # 업체명 컬럼 매핑
    if '업체명' not in df_m.columns:
        for cand in ('외부생산업체명', '제조원', '제조업체', '제조사', '생산처', '거래처명', '협력업체명', '업체'):
            if cand in df_m.columns:
                df_m['업체명'] = df_m[cand]
                break
    if '업체명' not in df_m.columns:
        df_m['업체명'] = ""

    if '식품유형' not in df_m.columns:
        for cand in ('유형', '품목유형'):
            if cand in df_m.columns:
                df_m['식품유형'] = df_m[cand]
                break
    if '식품유형' not in df_m.columns:
        df_m['식품유형'] = ""

    if '비고' not in df_m.columns:
        df_m['비고'] = ""

    df_m['제품코드'] = df_m['제품코드'].apply(clean_code_str)
    df_m['제품명'] = df_m['제품명'].fillna('').astype(str).str.strip()
    df_m['업체명'] = df_m['업체명'].fillna('').astype(str).str.strip()
    df_m['식품유형'] = df_m['식품유형'].fillna('').astype(str).str.strip()
    df_m['비고'] = df_m['비고'].fillna('').astype(str).str.strip()

    # 제품명 또는 제품코드가 존재하는 유효 행만 필터링
    valid_mask = (df_m['제품명'] != '') | (df_m['제품코드'] != '')
    df_m = df_m[valid_mask].reset_index(drop=True)
    return df_m


@st.cache_data(ttl=300)
def load_master_data():
    try:
        creds = get_google_creds()
        gc = gspread.authorize(creds)
        sh = gc.open_by_key(SHEET_ID)
        worksheet = sh.worksheet(MASTER_SHEET_NAME)
        df_m = pd.DataFrame(worksheet.get_all_records())
        return standardize_master_columns(df_m)
    except Exception:
        return pd.DataFrame()


# ==========================================
# 3. 공용 헬퍼 함수 (범용 상호·품목 정규화 & 제형 기반 마스터 매칭 — 무축약 전체 룰 보존)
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

FORM_CATEGORIES = {
    "flavor": ("향료제제", "합성향료", "천연향료", "후레이바", "에센스", "향료", "향", "flavor", "flavour", "essence"),
    "paste": ("페이스트", "버터", "퓨레", "매스", "paste", "puree"),
    "concentrate": ("농축과즙", "농축액", "착즙액", "추출농축액", "추출액", "과즙", "주스농축액", "쥬스농축액", "농추액", "conc", "concentrate"),
    "syrup": ("당시럽", "시럽", "올리고당", "물엿", "syrup"),
    "oil": ("기름", "오일", "대두유", "옥배유", "해바라기유", "유지", "어유", "oil"),
    "powder": ("추출물분말", "추출분말", "혼합분말", "분말", "파우더", "powder")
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


def convert_kor_model_code(s):
    """한글 알파벳 발음+숫자 모델코드를 영문 모델코드로 범용 변환합니다."""
    pron_pat = "|".join(k for k, _ in KOR_PRON_TO_ENG)
    def repl(m):
        kor_part = m.group(1)
        num_part = m.group(2)
        out = kor_part
        for k, v in KOR_PRON_TO_ENG:
            out = out.replace(k, v)
        return out + num_part
    return re.sub(rf'((?:{pron_pat}){{1,3}})(\+?\d+)', repl, s)


@lru_cache(maxsize=32768)
def normalize_food_item(text):
    """완제품명·용량·이명·철자 변이를 표준화합니다."""
    s = re.sub(r'^(제품명|품목명|완제품명)\s*[:：]\s*', '', str(text).strip().lower())
    s = re.sub(r'\s+', '', s)
    s = convert_kor_model_code(s)
    replacements = [
        ("연세유업", "연세"),
        ("초코렛", "초코"),
        ("초콜렛", "초코"),
        ("초콜릿", "초코"),
        ("흑임자", "검은깨"),
        ("검은참깨", "검은깨"),
        ("메론", "멜론"),
        ("쥬스", "주스"),
        ("농추액", "농축액"),
        ("파우더", "분말"),
        ("요구르트", "요거트"),
        ("비타민-", "비타민"),
    ]
    for k, v in replacements:
        s = s.replace(k, v)
    return s


@lru_cache(maxsize=32768)
def detect_item_form(item_name, food_type=""):
    """품목명 및 식품유형에서 제형을 판별합니다."""
    base = re.sub(r'\([^)]*\)', ' ', str(item_name)).lower().strip()
    ft = str(food_type).lower().strip()
    if ft in ("향료", "향료제제"):
        return "flavor"
    for cat in ("paste", "concentrate", "syrup", "oil", "powder"):
        for kw in FORM_CATEGORIES[cat]:
            if kw in base:
                return cat
    return None


def calc_name_similarity(a, b):
    """핵심 제품명 바이그램 유사도를 계산합니다."""
    s1 = re.sub(r'[^가-힣a-z0-9+#&]', '', normalize_food_item(str(a)))
    s2 = re.sub(r'[^가-힣a-z0-9+#&]', '', normalize_food_item(str(b)))
    if not s1 or not s2:
        return 0.0
    if s1 == s2:
        return 1.0

    # 용량 표기(190ml, 1000ml 등) 제외 핵심명 비교
    c1 = re.sub(r'\d+(?:ml|l|g|kg|입|팩|개입)', '', s1)
    c2 = re.sub(r'\d+(?:ml|l|g|kg|입|팩|개입)', '', s2)

    if c1 and c2 and c1 == c2:
        return 0.94
    if c1 and c2 and len(c1) >= 3 and len(c2) >= 3 and (c1 in c2 or c2 in c1):
        return 0.85

    g1 = {s1[i:i+2] for i in range(max(1, len(s1) - 1))}
    g2 = {s2[i:i+2] for i in range(max(1, len(s2) - 1))}
    base_sim = len(g1 & g2) / max(1, len(g1 | g2))

    if c1 and c2:
        cg1 = {c1[i:i+2] for i in range(max(1, len(c1) - 1))}
        cg2 = {c2[i:i+2] for i in range(max(1, len(c2) - 1))}
        core_sim = len(cg1 & cg2) / max(1, len(cg1 | cg2))
        return (base_sim * 0.4) + (core_sim * 0.6)
    return base_sim


@lru_cache(maxsize=32768)
def extract_item_segments(name, vendor_name=""):
    """제품명의 괄호 밖 본명칭과 괄호 안 세부 명칭을 분리 추출합니다."""
    raw = str(name).strip()
    segs = {normalize_food_item(raw)}
    outside = re.sub(r'\([^)]*\)', ' ', raw).strip()
    if outside:
        segs.add(normalize_food_item(outside))

    v_clean = re.sub(r'[^가-힣a-z0-9]', '', normalize_food_item(str(vendor_name)))
    noise_pattern = re.compile(r'^(?:\d+kg|\d+g|\d+ml|\d+l|\d+입|\d+팩|냉장|상온|멸균|수출용|내수용)$')
    for grp in re.findall(r'\(([^)]+)\)', raw):
        for part in re.split(r'[,/]', grp):
            p_norm = normalize_food_item(part)
            p_alnum = re.sub(r'[^가-힣a-z0-9+#&]', '', p_norm)
            if not p_alnum or len(p_alnum) < 2:
                continue
            if v_clean and p_alnum == v_clean:
                continue
            if noise_pattern.match(p_alnum):
                continue
            segs.add(p_norm)
    return frozenset(re.sub(r'[^가-힣a-z0-9+#&]', '', x) for x in segs if re.sub(r'[^가-힣a-z0-9+#&]', '', x))


@lru_cache(maxsize=65536)
def smart_item_match_score(sub_name, master_name, vendor_name="", sub_food_type=""):
    """제품명 유사도 및 핵심 세그먼트 일치 점수를 반환합니다."""
    s_n = "" if pd.isna(sub_name) else str(sub_name)
    m_n = "" if pd.isna(master_name) else str(master_name)
    v_n = "" if pd.isna(vendor_name) else str(vendor_name)

    sub_segs = extract_item_segments(s_n, v_n)
    mst_segs = extract_item_segments(m_n, v_n)
    if not sub_segs or not mst_segs:
        return 0.0

    if sub_segs & mst_segs:
        return 1.0

    best = 0.0
    for ss in sub_segs:
        for ms in mst_segs:
            if len(ss) >= 4 and len(ms) >= 4 and (ss in ms or ms in ss):
                best = max(best, 0.88)
            sim = calc_name_similarity(ss, ms)
            if sim > best:
                best = sim
    return best


# ==========================================
# 4. 알레르기·혼입문구 계산 및 체크박스 팝오버 UI 헬퍼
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


def render_allergen_badge_summary(selected_list):
    """확정된 알레르기 항목을 한눈에 보이도록 배지 형태의 요약 문자열로 반환합니다."""
    if not selected_list:
        return "⚪ 아직 선택되지 않음 (위 버튼을 눌러 체크 후 [확인]을 눌러주세요)"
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
    드롭다운을 열면 옆에 체크박스가 나열되고, 연속으로 여러 개를 끊김 없이 체크한 뒤
    [✅ 선택 확인 / 적용] 버튼을 눌렀을 때 한 번에 반영되는 체크박스 폼 선택기입니다.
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

    # Streamlit popover 지원 시 깔끔한 드롭다운 팝오버로 렌더링 (구버전 호환 fallback 포함)
    container_ctx = (
        st.popover(btn_text, use_container_width=True)
        if hasattr(st, "popover")
        else st.expander(btn_text, expanded=False)
    )

    with container_ctx:
        # st.form 내부의 체크박스는 연속 클릭해도 서버 리런(끊김)이 전혀 발생하지 않으며,
        # 하단의 [확인 / 적용] 버튼을 누를 때만 한 번에 적용됩니다.
        with st.form(key=f"chk_form_{key_prefix}", border=False):
            st.caption("💡 해당 항목을 모두 체크한 뒤 아래 **[✅ 확인 (선택 적용)]** 버튼을 눌러주세요.")

            is_none_default = (none_option_label in current_selected)
            none_checked = st.checkbox(
                none_option_label,
                value=is_none_default,
                key=f"chk_{key_prefix}_none"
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
                        key=f"chk_{key_prefix}_{idx_opt}"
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
                    # 실제 알레르기 물질을 새로 체크한 경우 기존 '해당없음' 체크가 남아 있어도 실제 물질을 우선 적용
                    if is_none_default:
                        updated_selection = picked_real
                    else:
                        # 둘 다 동시에 새로 체크한 경우 중복 검증이 잡을 수 있도록 그대로 전달하되 안내 표시
                        updated_selection = [none_option_label] + picked_real
                elif none_checked:
                    updated_selection = [none_option_label]
                else:
                    updated_selection = picked_real

    st.caption(render_allergen_badge_summary(updated_selection))
    return updated_selection, (updated_selection != list(current_selected))


def parse_allergen_str_to_set(text):
    """쉼표 구분 알레르기 문자열을 집합(set)으로 변환합니다."""
    if pd.isna(text) or not str(text).strip():
        return set()
    items = set()
    for tok in str(text).split(','):
        t = re.sub(r'[🟩⚠️🚨]', '', tok).strip()
        if t and "해당없음" not in t and t != "-":
            items.add(t)
    return items


def compute_final_cross_allergens(old_list, add_list, remove_list):
    """(1. 기존 + 2. 신규추가 - 3. 제거) 순서로 최종 공통 혼입 대상 물질 리스트를 산출합니다."""
    ordered_base = OLD_ALLERGENS[1:] + NEW_ALLERGENS[1:]
    old_set = {x for x in old_list if "해당없음" not in str(x)}
    add_set = {x for x in add_list if "해당없음" not in str(x)}
    rem_set = {x for x in remove_list if "해당없음" not in str(x)}
    final_set = (old_set | add_set) - rem_set
    return [a for a in ordered_base if a in final_set]


def build_standard_cross_phrase(final_allergen_list):
    """산출된 최종 혼입 알레르기 항목으로 식약처 표준 주의문구 예시를 자동 생성합니다."""
    if not final_allergen_list:
        return "해당없음 (공통 혼입 표시문구 없음)"
    joined = ", ".join(final_allergen_list)
    return f"이 제품은 {joined}을(를) 사용한 제품과 같은 제조시설에서 제조하고 있습니다."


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


def detect_allergens_in_ingredients(ingredients_text):
    """원재료명 텍스트에서 의심되는 알레르기 유발물질을 자동 탐지합니다."""
    text = str(ingredients_text or "").strip()
    if not text:
        return []
    detected = []
    for allergen, keywords in ALLERGEN_KEYWORD_RULES.items():
        matched_kws = [kw for kw in keywords if kw in text]
        # '굴' 단독 글자는 '감귤' 등과 겹치지 않도록 별도 경계 검사
        if allergen == "조개류(굴, 전복, 홍합 포함)" and not matched_kws:
            if re.search(r'(?:^|[,(\s/])굴(?:[,)\s/]|추출|농축|분말|$)', text):
                matched_kws.append("굴")
        if matched_kws:
            detected.append((allergen, matched_kws))
    return detected


def run_rule_based_audit(row_dict):
    """원재료명 ↔ 알레르기 함유 ↔ 공통 혼입문구(1.기존/2.신규/3.제거/최종문구) 정합성을 자동 점검합니다."""
    issues = []
    notes = []

    ing_text = str(row_dict.get('원재료명(표시사항)', '')).strip()
    old_set = parse_allergen_str_to_set(row_dict.get('기존알레르기_함유', ''))
    new_set = parse_allergen_str_to_set(row_dict.get('신규알레르기_함유', ''))
    declared_contain = old_set | new_set

    # 1. 원재료명 내 키워드 vs 함유 알레르기 누락 점검
    detected_in_ing = detect_allergens_in_ingredients(ing_text)
    missing_from_contain = []
    for alg, kws in detected_in_ing:
        if alg not in declared_contain:
            missing_from_contain.append(f"{alg}(원재료 키워드: {', '.join(kws)})")
    if missing_from_contain:
        issues.append(f"[원재료명 대비 알레르기 함유 누락 의심] {', '.join(missing_from_contain)}")

    # 2. 공통 혼입 1.기존 + 2.신규 - 3.제거 vs 최종 혼입문구 일치 점검
    c_old = parse_allergen_str_to_set(row_dict.get('공통혼입_1기존', ''))
    c_add = parse_allergen_str_to_set(row_dict.get('공통혼입_2신규추가', ''))
    c_rem = parse_allergen_str_to_set(row_dict.get('공통혼입_3제거', ''))
    c_phrase = str(row_dict.get('공통혼입_최종표기문구', '')).strip()

    expected_cross = (c_old | c_add) - c_rem
    missing_in_phrase = []
    for alg in expected_cross:
        short_key = alg.split("(")[0].strip()
        if short_key and short_key not in c_phrase and "혼입 가능성 있음" not in c_phrase:
            missing_in_phrase.append(alg)
    if missing_in_phrase:
        issues.append(f"[공통 혼입문구 내 항목 누락 의심] (1.기존+2.신규-3.제거) 결과 중 최종문구 미표기: {', '.join(missing_in_phrase)}")

    still_in_phrase = []
    for alg in c_rem:
        short_key = alg.split("(")[0].strip()
        if short_key and short_key in c_phrase:
            still_in_phrase.append(alg)
    if still_in_phrase:
        issues.append(f"[제거 항목 잔존 주의] 3.제거로 기재했으나 최종 혼입문구에 남아 있음: {', '.join(still_in_phrase)}")

    # 3. 제품 자체 함유 알레르기가 공통 혼입문구에 중복 기재된 경우 참고 안내
    overlap_contain_cross = sorted(list(declared_contain & expected_cross))
    if overlap_contain_cross:
        notes.append(
            f"참고: 해당 제품에 직접 함유된 알레르기({', '.join(overlap_contain_cross)})가 공장 공통 혼입 항목에도 포함되어 있습니다. "
            f"(실제 패키지 인쇄 시 원재료 함유 알레르기는 혼입 주의문구에서 제외 표기하는지 확인 권장)"
        )

    return issues, notes


def count_vendor_matched_items(master_df, vendor_name):
    """외부제품 명단 내 업체명 일치 품목 수를 반환합니다."""
    if master_df.empty or '제품코드' not in master_df.columns or not str(vendor_name).strip():
        return 0
    unique_vendors = master_df['업체명'].dropna().astype(str).unique()
    strict_set = {mv for mv in unique_vendors if is_same_company(vendor_name, mv, allow_stem=False)}
    target_set = strict_set if strict_set else {mv for mv in unique_vendors if is_same_company(vendor_name, mv, allow_stem=True)}
    if not target_set:
        return 0
    matched_rows = master_df[
        (master_df['업체명'].astype(str).isin(target_set)) &
        (master_df['제품코드'].apply(clean_code_str) != '')
    ]
    return len(matched_rows[['제품코드', '제품명', '업체명']].drop_duplicates())


def filter_master_candidates(master_df, vendor_name, product_name):
    """외부제품 명단에서 1순위(동일 생산업체 제품) 및 2순위(제품명 유사 후보)를 추출합니다."""
    if master_df.empty or '제품코드' not in master_df.columns:
        return {"업체_일치_제품": [], "제품명_유사_참고후보": []}, pd.DataFrame()

    work_df = master_df[['제품코드', '제품명', '업체명', '식품유형']].copy()
    work_df['제품코드'] = work_df['제품코드'].apply(clean_code_str)
    work_df = work_df[work_df['제품코드'] != '']

    vendor_mask = work_df['업체명'].apply(lambda mv: is_same_company(vendor_name, mv, allow_stem=False))
    if not vendor_mask.any():
        vendor_mask = work_df['업체명'].apply(lambda mv: is_same_company(vendor_name, mv, allow_stem=True))
    vendor_matched_df = work_df[vendor_mask].drop_duplicates()

    work_df['_sim'] = work_df.apply(
        lambda r: smart_item_match_score(product_name, r['제품명'], r['업체명']), axis=1
    )
    sim_limit = 15 if not vendor_matched_df.empty else 35
    similar_df = work_df[~vendor_mask].sort_values(by='_sim', ascending=False).head(sim_limit)
    similar_df = similar_df[similar_df['_sim'] > 0][['제품코드', '제품명', '업체명', '식품유형']].drop_duplicates()

    payload = {
        "업체_일치_제품": vendor_matched_df.to_dict(orient='records'),
        "제품명_유사_참고후보": similar_df.to_dict(orient='records')
    }
    return payload, vendor_matched_df


def extract_recommended_code(ai_text):
    """AI 응답 텍스트에서 추천매칭코드 값만 정제하여 반환합니다."""
    for line in str(ai_text).split('\n'):
        if "추천매칭코드" in line and ":" in line:
            raw = line.split(":", 1)[1].strip()
            raw = re.sub(r'[\[\]\(\)\'\"`]', '', raw).strip()
            if not raw or "없음" in raw:
                return "없음"
            return raw.split()[0].strip()
    return "없음"


def verify_submission_data(row_dict, candidates_payload):
    """룰 기반 1차 점검 + Gemini AI 텍스트 정밀 교차검증 및 외부제품 명단 코드 매칭을 수행합니다."""
    rule_issues, rule_notes = run_rule_based_audit(row_dict)

    # 로컬 스마트 매칭 기본 추천코드 산출
    fallback_code = "없음"
    fallback_reason = "외부제품 명단이 비어 있거나 일치하는 제품 후보를 찾지 못했습니다."
    best_sc = 0.0
    for item in candidates_payload.get("업체_일치_제품", []):
        sc = smart_item_match_score(row_dict.get('제품명', ''), item.get('제품명', ''), item.get('업체명', ''))
        if sc > best_sc:
            best_sc = sc
            if sc >= 0.55:
                fallback_code = clean_code_str(item.get('제품코드', '')) or "없음"
                fallback_reason = f"동일 업체 제품 중 '{item.get('제품명', '')}' ({item.get('업체명', '')}) 항목과 명칭이 일치합니다."

    if not GEMINI_API_KEY:
        verdict = "[확인요망]" if rule_issues else "[적합]"
        detail = " / ".join(rule_issues) if rule_issues else "원재료명 대비 알레르기 함유 및 공통 혼입문구(기존+신규-제거) 구성에 특이 모순이 없습니다."
        if rule_notes:
            detail += " | " + " ".join(rule_notes)
        return (
            f"판정: {verdict}\n"
            f"상세코멘트: {detail}\n"
            f"매칭근거: {fallback_reason}\n"
            f"추천매칭코드: {fallback_code}"
        )

    candidates_json = json.dumps(candidates_payload, ensure_ascii=False)
    rule_summary = " / ".join(rule_issues + rule_notes) if (rule_issues or rule_notes) else "1차 키워드 룰 점검 이상 없음"

    prompt = f"""
    당신은 연세유업 식품안전팀의 외부생산(OEM) 표시사항 및 알레르기 검증 전문 AI입니다.
    외부 생산업체가 제출한 아래 텍스트 데이터를 식약처 식품 등의 표시기준(신규 알레르기 4종: 참깨, 들깨, 아몬드, 캐슈넛 추가 포함)에 따라 정밀 검수하고 사내 제품코드를 매칭하세요.

    [제출 데이터]
    - 외부생산업체명(제조원): {row_dict.get('외부생산업체명', '')}
    - 신규 4종 추가에 따른 공장 변경내역: {row_dict.get('신규4종_공장변경내역', '')}
    - 공통 혼입문구 변경내역:
      1) 기존: {row_dict.get('공통혼입_1기존', '')}
      2) 신규추가: {row_dict.get('공통혼입_2신규추가', '')}
      3) 제거: {row_dict.get('공통혼입_3제거', '')}
      => 최종 공통 혼입문구: {row_dict.get('공통혼입_최종표기문구', '')}
    - 제품명: {row_dict.get('제품명', '')}
    - 식품유형: {row_dict.get('식품유형', '')}
    - 제품에 표시하는 원재료명: {row_dict.get('원재료명(표시사항)', '')}
    - 기존 알레르기 함유: {row_dict.get('기존알레르기_함유', '')}
    - 신규 알레르기(4종) 함유: {row_dict.get('신규알레르기_함유', '')}
    - 최종 알레르기 함유 표시: {row_dict.get('최종알레르기_함유표시', '')}
    - 시스템 1차 룰 점검 참고: {rule_summary}

    [검수 지침]
    1. '제품에 표시하는 원재료명'에 적힌 모든 원료(복합원재료 괄호 안 성분 포함, 흑임자=참깨, 들기름/임자=들깨, 유청/카제인/유당=우유 등)를 스캔하여 알레르기 함유 누락이나 오기재가 없는지 검증하세요.
    2. 공통 혼입문구에서 (1.기존 + 2.신규추가 - 3.제거) 항목이 '최종 공통 혼입문구'에 정확히 반영되었는지, 제거하기로 한 물질이 문구에 남아 있지 않은지 검증하세요.
    3. 해당 제품에 원재료로 직접 '함유'된 알레르기 물질이 공통 혼입문구에도 중복으로 들어가 있다면 패키지 인쇄 시 제외 표기 여부를 확인하도록 코멘트에 안내하세요.
    4. 아래 '사내 외부제품 후보 명단(JSON)'에서 업체명과 제품명이 일치하는 `제품코드`를 찾으세요 (`업체_일치_제품` 최우선, 불확실하거나 명단이 비어 있으면 '없음' 기재).
    - 사내 외부제품 후보 명단(JSON): {candidates_json}

    [출력 형식] (반드시 아래 4줄 양식을 지켜 순수 텍스트로만 출력하세요)
    판정: [적합] 또는 [확인요망] (사유: 핵심 요약)
    상세코멘트: (원재료명 대조, 신규 4종 반영 여부, 공통 혼입 1·2·3 대조 결과 상세 작성)
    매칭근거: (선택한 사내 제품명·업체명 및 매칭 판단 근거 요약)
    추천매칭코드: (찾아낸 제품코드만 정확히 기재. 명단에 없거나 불확실하면 '없음'으로 기재)
    """
    try:
        model = genai.GenerativeModel(MODEL_NAME)
        response = model.generate_content(prompt)
        res_text = response.text
        if "추천매칭코드" in res_text:
            return res_text
    except Exception as e:
        err_short = str(e).splitlines()[0][:100]
        rule_notes.append(f"(AI 호출 참고: {err_short})")

    verdict = "[확인요망]" if rule_issues else "[적합]"
    detail = " / ".join(rule_issues) if rule_issues else "원재료명 대비 알레르기 함유 및 공통 혼입문구 구성에 특이 모순이 없습니다."
    if rule_notes:
        detail += " | " + " ".join(rule_notes)
    return (
        f"판정: {verdict}\n"
        f"상세코멘트: {detail}\n"
        f"매칭근거: {fallback_reason}\n"
        f"추천매칭코드: {fallback_code}"
    )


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


# ==========================================
# 5. 화면 라우팅 (관리자 vs 외부 생산 협력업체)
# ==========================================
with st.sidebar:
    st.markdown("### 🔐 식품안전팀 관리자 로그인")
    user_pw = st.text_input("접속 암호를 입력하세요:", type="password")

is_admin = (user_pw == ADMIN_PASSWORD)

if not is_admin:
    # ----------------------------------------------------
    # [프론트엔드] 외부 생산 협력업체(OEM) 표시사항 & 혼입문구 등록 폼
    # ----------------------------------------------------
    st.title("🏭 외부생산업체 신규 알레르기(4종) 및 제품별 표시사항 등록 시스템")

    st.markdown("""
    <div style="background-color: #f0f7ff; padding: 16px 18px; border-radius: 8px; border-left: 5px solid #0056b3; margin-bottom: 20px; line-height: 1.6;">
    <strong>📢 [안내] 신규 알레르기 유발물질 4종 추가에 따른 외부생산 완제품 표시사항 및 혼입문구 조사</strong><br>
    식약처 표시기준 개정에 따라 알레르기 유발물질 의무 표시 대상에 <strong>신규 4종(참깨, 들깨, 아몬드, 캐슈넛)</strong>이 추가됩니다.<br>
    연세유업 제품을 생산하시는 각 협력업체(제조원)에서는 아래 순서에 따라 <strong>① 신규 4종 관련 귀사 변경사항 및 공통 혼입문구(1. 기존 / 2. 신규 / 3. 제거 — 상단 1회 작성)</strong>와 <strong>② 생산하시는 당사 각 제품별 표시 원재료명 및 알레르기 함유 물질</strong>을 정확히 기재해 주시기 바랍니다. <em>(별도 파일 첨부 없음)</em>
    </div>
    """, unsafe_allow_html=True)

    # 세션 상태 초기화
    if "item_count" not in st.session_state:
        st.session_state.item_count = 1
    if "oem_vendor_name" not in st.session_state:
        st.session_state.oem_vendor_name = ""
    if "factory_new4_items" not in st.session_state:
        st.session_state.factory_new4_items = []
    if "factory_change_plan" not in st.session_state:
        st.session_state.factory_change_plan = ""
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

    def save_item_field(idx, key, val):
        st.session_state.oem_items[idx][key] = val

    def reset_all_form():
        st.session_state.item_count = 1
        st.session_state.oem_vendor_name = ""
        st.session_state.factory_new4_items = []
        st.session_state.factory_change_plan = ""
        st.session_state.cross_1_old = []
        st.session_state.cross_2_add = []
        st.session_state.cross_3_rem = []
        st.session_state.cross_final_phrase = ""
        st.session_state.oem_items = [{} for _ in range(100)]
        for k in list(st.session_state.keys()):
            if k.startswith(("p_name_", "p_type_", "p_ing_", "p_custom_cross_chk_", "p_custom_cross_txt_", "chk_")):
                del st.session_state[k]

    # ----------------------------------------------------
    # STEP 1: 업체 기본 정보 및 신규 4종 추가에 따른 변경 내역 (1회 작성)
    # ----------------------------------------------------
    st.markdown("### 1️⃣ 외부 생산업체(제조원) 정보 및 신규 알레르기 4종 반영 계획 (1회 작성)")
    col_v1, col_v2 = st.columns([2, 3])
    with col_v1:
        vendor_name = st.text_input(
            "🏢 외부 생산업체명 (사업자등록증 / 제품 표시사항 제조원명 기준, 필수)",
            value=st.session_state.oem_vendor_name,
            placeholder="예: ㈜OO식품 제1공장"
        )
        st.session_state.oem_vendor_name = vendor_name

        factory_new4, changed_f4 = render_checkbox_confirm_selector(
            title_label="🚨 신규 4종(참깨·들깨·아몬드·캐슈넛) 중 귀사 제조시설 내 사용/추가 물질 (필수)",
            options=NEW_ALLERGENS,
            current_selected=st.session_state.factory_new4_items,
            key_prefix="factory_new4",
            none_option_label=NONE_OPTION,
            grid_cols=2,
            help_text="신규 4종 중 귀사 공장에서 사용하거나 추가되는 항목을 모두 체크한 뒤 [확인]을 눌러주세요."
        )
        if changed_f4:
            st.session_state.factory_new4_items = factory_new4
            st.rerun()

    with col_v2:
        factory_plan = st.text_area(
            "📋 신규 알레르기 4종 추가에 따른 귀사 변경·추가 적용 내역 (필수)",
            value=st.session_state.factory_change_plan,
            height=138,
            placeholder=(
                "신규 4종 추가에 따라 귀사에서 어떤 항목을 추가·변경하시는지 구체적으로 적어주세요.\n"
                "예1) 타사 제품에 아몬드·참깨 원료 사용 중으로 공통 혼입문구에 '아몬드, 참깨' 신규 추가 예정\n"
                "예2) 공장 내 신규 4종(참깨, 들깨, 아몬드, 캐슈넛) 일체 미사용으로 기존 표시사항 변동 없음"
            )
        )
        st.session_state.factory_change_plan = factory_plan

    st.markdown("<hr style='border:1px solid #e0e0e0'>", unsafe_allow_html=True)

    # ----------------------------------------------------
    # STEP 2: 공장 공통 혼입(교차오염) 표시문구 (1.기존 / 2.신규 / 3.제거 — 체크박스 일괄 확인 방식)
    # ----------------------------------------------------
    st.markdown("### 2️⃣ 공통 알레르기 혼입 가능성 표시사항 (공통 1회 작성)")
    st.caption("💡 각 항목 버튼을 누르면 체크박스 목록이 열립니다. **해당 항목을 연속으로 모두 체크하신 뒤 [✅ 확인 (선택 적용)]을 누르면 끊김 없이 한 번에 반영됩니다.**")

    c_col1, c_col2, c_col3 = st.columns(3)
    with c_col1:
        cross_old, changed_c1 = render_checkbox_confirm_selector(
            title_label="1. 기존 (현재 표시 중인 혼입 알레르기, 필수)",
            options=ALL_CROSS_ALLERGENS,
            current_selected=st.session_state.cross_1_old,
            key_prefix="cross_1_old",
            none_option_label=CROSS_NONE_OPTION,
            grid_cols=2,
            help_text="개정 전 현재 포장지 혼입문구에 표기하고 있는 알레르기 항목을 모두 체크한 뒤 [확인]을 누르세요."
        )
        if changed_c1:
            st.session_state.cross_1_old = cross_old
            st.rerun()

    with c_col2:
        cross_add, changed_c2 = render_checkbox_confirm_selector(
            title_label="2. 신규 (이번에 새로 추가하는 혼입 알레르기, 필수)",
            options=ALL_CROSS_ALLERGENS,
            current_selected=st.session_state.cross_2_add,
            key_prefix="cross_2_add",
            none_option_label=CROSS_NONE_OPTION,
            grid_cols=2,
            help_text="신규 4종 도입 또는 라인 변경 등으로 이번에 새로 추가하는 혼입 알레르기 항목을 체크한 뒤 [확인]을 누르세요."
        )
        if changed_c2:
            st.session_state.cross_2_add = cross_add
            st.rerun()

    with c_col3:
        cross_rem, changed_c3 = render_checkbox_confirm_selector(
            title_label="3. 제거 (이번 변경·추가 시 없애는 혼입 알레르기, 필수)",
            options=ALL_CROSS_ALLERGENS,
            current_selected=st.session_state.cross_3_rem,
            key_prefix="cross_3_rem",
            none_option_label=CROSS_NONE_OPTION,
            grid_cols=2,
            help_text="라인 분리, 원료 단종 등으로 이번 변경과 함께 혼입문구에서 삭제(제거)하는 항목을 체크한 뒤 [확인]을 누르세요."
        )
        if changed_c3:
            st.session_state.cross_3_rem = cross_rem
            st.rerun()

    computed_cross_items = compute_final_cross_allergens(
        st.session_state.cross_1_old,
        st.session_state.cross_2_add,
        st.session_state.cross_3_rem
    )
    auto_phrase_preview = build_standard_cross_phrase(computed_cross_items)

    st.markdown(
        f"""
        <div style="background-color: #fff8e6; padding: 12px 16px; border-radius: 6px; border-left: 4px solid #ff9800; margin: 8px 0 12px 0; font-size: 14px;">
        <strong>🔄 [1. 기존 + 2. 신규 - 3. 제거] 자동 계산된 최종 혼입 대상 물질 ({len(computed_cross_items)}종):</strong>
        <span style="color: #b35900; font-weight: bold;"> {', '.join(computed_cross_items) if computed_cross_items else '없음 (해당없음)'}</span>
        </div>
        """,
        unsafe_allow_html=True
    )

    col_ph_btn, col_ph_hint = st.columns([2.5, 7.5])
    with col_ph_btn:
        if st.button("✨ 위 항목으로 표준 혼입문구 자동 채우기", type="secondary", use_container_width=True):
            st.session_state.cross_final_phrase = auto_phrase_preview
            st.session_state["cross_phrase_widget"] = auto_phrase_preview
            st.rerun()
    with col_ph_hint:
        st.caption(f"표준 예시: {auto_phrase_preview}")

    cross_final_text = st.text_area(
        "📌 최종 공통 혼입 표시문구 (실제 제품 포장지에 인쇄할 최종 문구 전문, 필수)",
        value=st.session_state.cross_final_phrase,
        height=80,
        key="cross_phrase_widget",
        placeholder="예: 이 제품은 난류, 메밀, 땅콩, 밀, 아몬드, 참깨를 사용한 제품과 같은 제조시설에서 제조하고 있습니다."
    )
    st.session_state.cross_final_phrase = cross_final_text

    st.markdown("<hr style='border:2px solid #ddd'>", unsafe_allow_html=True)

    # ----------------------------------------------------
    # STEP 3: 생산 제품별 원재료명 & 알레르기 함유 입력 (다중 품목)
    # ----------------------------------------------------
    st.markdown("### 3️⃣ 연세유업 생산 제품별 표시사항 입력 (원재료명 · 알레르기 함유)")
    col_num1, col_num2, col_num3 = st.columns([3, 2, 5])
    with col_num1:
        new_count = st.number_input(
            "귀사에서 생산 중인 연세유업 제품 개수를 입력하세요 (제한 없음)",
            min_value=1,
            value=int(st.session_state.item_count),
            step=1
        )
    with col_num2:
        st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
        if st.button("제품 입력칸 개수 적용", type="secondary", use_container_width=True):
            st.session_state.item_count = int(new_count)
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
                key=f"p_name_{i}"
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
                key=f"p_type_{i}"
            )
            save_item_field(i, "type", p_type)

        p_col3, p_col4 = st.columns([3, 2])
        with p_col3:
            p_ingredients = st.text_area(
                "📝 제품에 표시하는 원재료명 (포장지에 인쇄되는 원재료명 및 복합원재료 괄호 표기 전체, 필수)",
                value=cur_item.get("ingredients", ""),
                height=145,
                placeholder="포장지 한글표시사항의 '원재료명' 칸에 실제로 표시하는 내용을 축약 없이 그대로 기재해 주세요.",
                key=f"p_ing_{i}"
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

        # 실시간 원재료명 키워드 누락 참고 알림 (업체 작성 실수 사전 방지)
        if p_ingredients.strip():
            suspected = detect_allergens_in_ingredients(p_ingredients)
            selected_set = {x for x in (p_old_alg + p_new_alg) if "해당없음" not in str(x)}
            unselected_suspects = [f"{alg}({', '.join(kws)})" for alg, kws in suspected if alg not in selected_set]
            if unselected_suspects:
                st.warning(
                    f"💡 [작성 참고] 입력하신 원재료명에 **{', '.join(unselected_suspects)}** 관련 단어가 포함되어 있습니다. "
                    f"실제 함유 대상인 경우 우측 알레르기 함유 칸에서 체크 후 [확인]을 눌러주세요."
                )

        # 예외 라인 개별 혼입문구 지원 (기본은 상단 공통 혼입문구 100% 자동 적용)
        use_custom_cross = st.checkbox(
            "이 제품만 별도 제조라인(동·실 분리 등)에서 생산되어 상단 공통 혼입문구와 다르게 표시되는 경우에만 체크하세요",
            value=cur_item.get("use_custom_cross", False),
            key=f"p_custom_cross_chk_{i}"
        )
        save_item_field(i, "use_custom_cross", use_custom_cross)

        if use_custom_cross:
            p_final_cross_phrase = st.text_input(
                "이 제품에만 예외 적용되는 최종 혼입 표시문구 입력:",
                value=cur_item.get("custom_cross_phrase", cross_final_text),
                key=f"p_custom_cross_txt_{i}"
            )
            save_item_field(i, "custom_cross_phrase", p_final_cross_phrase)
        else:
            p_final_cross_phrase = cross_final_text

        items_payload.append({
            "name": p_name.strip(),
            "type": p_type,
            "ingredients": p_ingredients.strip(),
            "old_alg": p_old_alg,
            "new_alg": p_new_alg,
            "contain_display": auto_contain_str,
            "final_cross_phrase": p_final_cross_phrase.strip()
        })

        st.markdown("<hr style='border:1px dashed #ccc'>", unsafe_allow_html=True)

    col_sub_btn, col_rst_btn = st.columns([8, 2])
    with col_sub_btn:
        submit_btn = st.button("📤 작성한 공통 혼입문구 및 전체 제품 표시사항 제출하기", type="primary", use_container_width=True)
    with col_rst_btn:
        if st.button("🗑️ 전체 초기화", use_container_width=True):
            reset_all_form()
            st.rerun()

    if submit_btn:
        has_err = False

        # 1) 상단 공통 영역 검증
        if not vendor_name.strip():
            st.error("❌ [1번 항목] 외부 생산업체명을 반드시 입력해 주세요.")
            has_err = True

        if not st.session_state.factory_new4_items:
            st.error("❌ [1번 항목] 신규 4종 중 귀사 제조시설 내 사용/추가되는 물질을 체크 후 [확인]을 눌러주세요. (없으면 '해당없음')")
            has_err = True
        elif NONE_OPTION in st.session_state.factory_new4_items and len(st.session_state.factory_new4_items) > 1:
            st.error("❌ [1번 항목] 신규 4종 선택에서 '해당없음'과 실제 알레르기 물질을 동시에 선택할 수 없습니다.")
            has_err = True

        if not factory_plan.strip():
            st.error("❌ [1번 항목] 신규 알레르기 4종 추가에 따른 귀사 변경·추가 적용 내역을 적어주세요.")
            has_err = True

        for label_nm, sel_vals in [
            ("1. 기존 혼입 항목", st.session_state.cross_1_old),
            ("2. 신규 추가 혼입 항목", st.session_state.cross_2_add),
            ("3. 제거 혼입 항목", st.session_state.cross_3_rem)
        ]:
            if not sel_vals:
                st.error(f"❌ [2번 공통 혼입문구] '{label_nm}' 버튼을 열어 항목 체크 후 [확인]을 눌러주세요. (없으면 '해당없음' 선택)")
                has_err = True
            elif CROSS_NONE_OPTION in sel_vals and len(sel_vals) > 1:
                st.error(f"❌ [2번 공통 혼입문구] '{label_nm}'에서 '해당없음'과 다른 알레르기 물질을 중복 선택할 수 없습니다.")
                has_err = True

        overlap_add_rem = (
            {x for x in st.session_state.cross_2_add if "해당없음" not in str(x)} &
            {x for x in st.session_state.cross_3_rem if "해당없음" not in str(x)}
        )
        if overlap_add_rem:
            st.error(f"❌ [2번 공통 혼입문구] 동일 물질({', '.join(overlap_add_rem)})을 '2. 신규 추가'와 '3. 제거'에 동시에 선택할 수 없습니다.")
            has_err = True

        if not cross_final_text.strip():
            st.error("❌ [2번 공통 혼입문구] 실제 포장지에 표기할 '최종 공통 혼입 표시문구'를 입력해 주세요. (혼입 표시가 없는 경우 '해당없음' 기재)")
            has_err = True

        # 2) 제품별 개별 영역 검증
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

            if not item["final_cross_phrase"]:
                st.error(f"❌ [생산 제품 {idx + 1}] 최종 혼입 표시문구가 비어 있습니다.")
                has_err = True

        if not has_err:
            now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            factory_change_combined = f"[신규4종 해당: {format_allergen_list(st.session_state.factory_new4_items)}] {factory_plan.strip()}"
            c1_str = format_allergen_list(st.session_state.cross_1_old)
            c2_str = format_allergen_list(st.session_state.cross_2_add)
            c3_str = format_allergen_list(st.session_state.cross_3_rem)

            rows_to_append = []
            for item in items_payload:
                rows_to_append.append([
                    "",
                    vendor_name.strip(),
                    factory_change_combined,
                    c1_str,
                    c2_str,
                    c3_str,
                    item["final_cross_phrase"],
                    item["name"],
                    item["type"],
                    item["ingredients"],
                    format_allergen_list(item["old_alg"]),
                    format_allergen_list(item["new_alg"]),
                    item["contain_display"],
                    now_str,
                    "대기중",
                    "검증전"
                ])

            with st.spinner(f"총 {len(rows_to_append)}개 제품의 표시사항 데이터를 전송 중입니다..."):
                res = append_rows_to_sheet(rows_to_append)

            if res is True:
                st.success(f"🎉 [{vendor_name.strip()}] 총 {len(rows_to_append)}개 제품의 표시사항 및 혼입문구가 정상 제출되었습니다! 협조해 주셔서 감사합니다.")
                load_sheet_data.clear()
                reset_all_form()
                st.balloons()
            else:
                st.error(f"⚠️ 시트 저장 중 오류가 발생했습니다: {res}")

else:
    # ----------------------------------------------------
    # [백엔드] 식품안전팀 관리자 대시보드
    # ----------------------------------------------------
    st.title("🛡️ 식품안전팀 외부생산(OEM) 표시사항·알레르기 통합 관제 대시보드")

    admin_tab1, admin_tab2, admin_tab3, admin_tab4 = st.tabs([
        "📊 1. 미제출·수취 현황판",
        "🤖 2. 표시사항·혼입문구 검증 및 코드 승인",
        "🔍 3. 승인 완제품 DB 검색·다운로드",
        "🔄 4. 업체별 공통 혼입문구(기존/신규/제거) 요약"
    ])

    df = load_sheet_data()
    master_df = load_master_data()

    # 제출 데이터 기본 컬럼 보장
    valid_sub_df = pd.DataFrame()
    if not df.empty:
        valid_sub_df = df.copy()
        for col in SUBMISSION_HEADERS:
            if col not in valid_sub_df.columns:
                valid_sub_df[col] = ""
        non_empty = (
            (valid_sub_df['제품명'].astype(str).str.strip() != '') |
            (valid_sub_df['외부생산업체명'].astype(str).str.strip() != '')
        )
        valid_sub_df = valid_sub_df[non_empty].copy()
        valid_sub_df['제품코드'] = valid_sub_df['제품코드'].apply(clean_code_str)
        valid_sub_df['검증상태'] = valid_sub_df['검증상태'].astype(str).str.strip()

    # ------------------ [탭 1: 외부제품 명단 대조 미제출·수취 현황판] ------------------
    with admin_tab1:
        col_t1_h, col_t1_b = st.columns([8, 2])
        with col_t1_h:
            st.markdown("### 📈 외부생산업체 제출 현황 및 누락 제품 추적")
            st.caption("구글 시트의 `외부제품 명단` 탭과 `제출내역` 탭을 자동 대조하여 미제출 업체 및 일부 누락 제품을 실시간 추적합니다.")
        with col_t1_b:
            st.markdown("<div style='margin-top: 14px;'></div>", unsafe_allow_html=True)
            if st.button("🔄 최신 시트 불러오기", key="btn_ref_t1", use_container_width=True):
                st.cache_data.clear()
                st.rerun()

        if master_df.empty:
            st.info(
                "💡 아직 구글 시트의 **`외부제품 명단`** 탭에 등록된 제품 리스트가 없습니다. "
                "`외부제품 명단` 탭에 `[제품코드 | 제품명 | 업체명 | 식품유형 | 비고]`를 붙여넣으시면 미제출 업체 및 누락 제품 대조표가 즉시 활성화됩니다."
            )
            c_s1, c_s2, c_s3 = st.columns(3)
            sub_vendor_cnt = valid_sub_df['외부생산업체명'].nunique() if not valid_sub_df.empty else 0
            pending_cnt = int((valid_sub_df['검증상태'] == '대기중').sum()) if not valid_sub_df.empty else 0
            approved_cnt = int((valid_sub_df['검증상태'] == '승인완료').sum()) if not valid_sub_df.empty else 0
            c_s1.metric("🏢 현재 제출한 업체 수", f"{sub_vendor_cnt}개사")
            c_s2.metric("📦 총 접수 제품 건수", f"{len(valid_sub_df)}건")
            c_s3.metric("🔵 검수 대기 / 🟢 승인완료", f"{pending_cnt}건 / {approved_cnt}건")
            if not valid_sub_df.empty:
                st.dataframe(
                    valid_sub_df[['검증상태', '외부생산업체명', '제품명', '식품유형', '최종알레르기_함유표시', '공통혼입_최종표기문구', '제출일시']],
                    use_container_width=True,
                    hide_index=True
                )
        else:
            m_view = master_df.copy().reset_index(drop=True)
            m_view['업체_표시명'] = m_view['업체명'].apply(lambda x: x if str(x).strip() else "(업체 미기재)")

            # 동일 법인 클러스터링
            unique_v = m_view['업체_표시명'].unique().tolist()
            parent = {i: i for i in range(len(unique_v))}
            def find_r(i):
                while parent[i] != i:
                    parent[i] = parent[parent[i]]
                    i = parent[i]
                return i

            for i in range(len(unique_v)):
                for j in range(i + 1, len(unique_v)):
                    if unique_v[i] == "(업체 미기재)" or unique_v[j] == "(업체 미기재)":
                        continue
                    if is_same_company(unique_v[i], unique_v[j], allow_stem=False):
                        ri, rj = find_r(i), find_r(j)
                        if ri != rj:
                            parent[rj] = ri

            v_group_map = {}
            group_aliases = {}
            for idx, vn in enumerate(unique_v):
                rep = unique_v[find_r(idx)]
                v_group_map[vn] = rep
                group_aliases.setdefault(rep, []).append(vn)

            m_view['통합업체명'] = m_view['업체_표시명'].map(v_group_map)
            all_groups = [g for g in group_aliases.keys() if g != "(업체 미기재)"]

            vendor_items_map = {
                gv: grp['제품명'].astype(str).tolist()
                for gv, grp in m_view.groupby('통합업체명', sort=False)
            }
            vendor_codes_map = {
                gv: set(grp['제품코드'].astype(str).tolist())
                for gv, grp in m_view.groupby('통합업체명', sort=False)
            }

            def match_sub_to_vendor(s_row):
                s_code = clean_code_str(s_row.get('제품코드', ''))
                s_prod = str(s_row.get('제품명', '')).strip()
                s_comp = str(s_row.get('외부생산업체명', '')).strip()
                if not s_comp:
                    return None
                matched_gvs = [
                    gv for gv in all_groups
                    if any(is_same_company(s_comp, al, allow_stem=False) for al in group_aliases[gv])
                ]
                if not matched_gvs:
                    matched_gvs = [
                        gv for gv in all_groups
                        if any(is_same_company(s_comp, al, allow_stem=True) for al in group_aliases[gv])
                    ]
                if not matched_gvs:
                    return None
                if len(matched_gvs) == 1:
                    return matched_gvs[0]
                if s_code:
                    code_hits = [gv for gv in matched_gvs if s_code in vendor_codes_map.get(gv, set())]
                    if len(code_hits) == 1:
                        return code_hits[0]
                best_gv, best_sc = matched_gvs[0], -1.0
                for gv in matched_gvs:
                    scs = [smart_item_match_score(s_prod, it, gv) for it in vendor_items_map.get(gv, [])]
                    mx = max(scs) if scs else 0.0
                    if mx > best_sc:
                        best_sc = mx
                        best_gv = gv
                return best_gv

            if not valid_sub_df.empty:
                valid_sub_df['_매칭업체'] = valid_sub_df.apply(match_sub_to_vendor, axis=1)
                unmatched_subs = valid_sub_df[valid_sub_df['_매칭업체'].isna()].copy()
            else:
                unmatched_subs = pd.DataFrame()

            m_view['승인여부'] = False
            m_view['제출여부'] = False
            m_view['매칭된_제출제품명'] = ""
            m_view['미매칭_추가제출_참고'] = ""

            for gv, grp in m_view.groupby('통합업체명', sort=False):
                m_idxs = grp.index.tolist()
                v_subs = valid_sub_df[valid_sub_df['_매칭업체'] == gv].copy() if not valid_sub_df.empty else pd.DataFrame()
                if v_subs.empty:
                    continue

                used_s = set()
                matched_m = set()

                # 1단계: 승인 코드 기준 매칭
                coded = v_subs[v_subs['제품코드'] != '']
                for s_idx, s_row in coded.iterrows():
                    sc = s_row['제품코드']
                    for idx in m_idxs:
                        if m_view.loc[idx, '제품코드'] == sc:
                            m_view.loc[idx, '승인여부'] = True
                            m_view.loc[idx, '제출여부'] = True
                            m_view.loc[idx, '매칭된_제출제품명'] = str(s_row.get('제품명', ''))
                            matched_m.add(idx)
                            used_s.add(s_idx)

                # 2단계: 미승인 대기건 제품명 유사도 1:1 매칭
                unapproved = v_subs[(v_subs['제품코드'] == '') & (~v_subs.index.isin(used_s))]
                rem_m = [idx for idx in m_idxs if idx not in matched_m]

                if rem_m and not unapproved.empty:
                    pairs = []
                    for idx in rem_m:
                        mn = m_view.loc[idx, '제품명']
                        for s_idx, s_row in unapproved.iterrows():
                            sn = str(s_row.get('제품명', ''))
                            sc_val = smart_item_match_score(sn, mn, gv)
                            if sc_val >= 0.58:
                                pairs.append((sc_val, idx, s_idx, sn))
                    pairs.sort(key=lambda x: x[0], reverse=True)
                    for _, idx, s_idx, sn in pairs:
                        if idx not in matched_m and s_idx not in used_s:
                            m_view.loc[idx, '제출여부'] = True
                            m_view.loc[idx, '매칭된_제출제품명'] = sn
                            matched_m.add(idx)
                            used_s.add(s_idx)

                leftover = v_subs[(v_subs['제품코드'] == '') & (~v_subs.index.isin(used_s))]
                if not leftover.empty:
                    l_names = ", ".join(leftover['제품명'].astype(str).tolist())
                    for idx in m_idxs:
                        if not m_view.loc[idx, '제출여부']:
                            m_view.loc[idx, '미매칭_추가제출_참고'] = f"타명칭 제출건 확인필요: {l_names}"

            zero_vendors = []
            partial_rows = []
            for gv, grp in m_view.groupby('통합업체명', sort=False):
                sub_cnt = int(grp['제출여부'].sum())
                miss_grp = grp[grp['제출여부'] == False]
                if len(miss_grp) == 0:
                    continue
                if sub_cnt == 0:
                    prod_str = ", ".join([f"[{r['제품코드']}] {r['제품명']}" for _, r in miss_grp.iterrows()])
                    zero_vendors.append({
                        '업체명': gv,
                        '미제출 제품수': len(miss_grp),
                        '받아야 할 제품 목록': prod_str
                    })
                else:
                    for _, mr in miss_grp.iterrows():
                        partial_rows.append(mr)

            zero_df = pd.DataFrame(zero_vendors)
            part_df = pd.DataFrame(partial_rows)

            tot_cnt = len(m_view)
            sub_tot = int(m_view['제출여부'].sum())
            app_tot = int(m_view['승인여부'].sum())
            rem_tot = tot_cnt - sub_tot
            zero_item_cnt = int(zero_df['미제출 제품수'].sum()) if not zero_df.empty else 0
            part_item_cnt = len(part_df)
            part_v_cnt = part_df['통합업체명'].nunique() if not part_df.empty else 0
            pending_cnt = int((valid_sub_df['검증상태'] == '대기중').sum()) if not valid_sub_df.empty else 0

            sub_pct = round((sub_tot / tot_cnt) * 100, 1) if tot_cnt > 0 else 0.0
            app_pct = round((app_tot / tot_cnt) * 100, 1) if tot_cnt > 0 else 0.0

            k1, k2, k3, k4, k5 = st.columns(5)
            k1.metric("🔴 전면 미제출 업체", f"{len(zero_df)}개사 / {zero_item_cnt}건")
            k2.metric("🟡 일부 누락 제품", f"{part_item_cnt}건", f"{part_v_cnt}개사")
            k3.metric("🎯 남은 수취 대상", f"{rem_tot}건", f"전체 {tot_cnt}건 중")
            k4.metric("🔵 검수 대기중", f"{pending_cnt}건")
            k5.metric("🟢 코드 승인완료", f"{app_tot} / {tot_cnt}건", f"승인율 {app_pct}%")

            st.progress(min(1.0, sub_pct / 100.0))
            st.markdown(f"**전체 외부생산 목표 {tot_cnt}건 중 {sub_tot}건 접수 확인 ({sub_pct}%) · 잔여 미제출 {rem_tot}건**")
            st.markdown("---")

            st1, st2, st3 = st.tabs([
                f"🔴 1. 전면 미제출 업체 ({len(zero_df)}개사 · {zero_item_cnt}건)",
                f"🟡 2. 일부 누락 제품 ({part_item_cnt}건 · {part_v_cnt}개사)",
                f"⚖️ 3. 전체 대조표 & 미매칭 제출 점검 ({len(unmatched_subs)}건)"
            ])

            with st1:
                if zero_df.empty:
                    st.success("🎉 전면 미제출 외부생산업체가 모두 해소되었습니다!")
                else:
                    q_z = st.text_input("🔍 미제출 업체명 또는 제품명 검색:", key="q_zero_oem")
                    vz = zero_df.copy()
                    if q_z.strip():
                        vz = vz[
                            vz['업체명'].astype(str).str.contains(q_z.strip(), case=False, na=False) |
                            vz['받아야 할 제품 목록'].astype(str).str.contains(q_z.strip(), case=False, na=False)
                        ]
                    st.dataframe(vz.sort_values(by=['미제출 제품수', '업체명'], ascending=[False, True]), use_container_width=True, hide_index=True)
                    st.download_button(
                        f"📥 전면 미제출 업체 명단 다운로드 ({len(vz)}개사 / CSV)",
                        data=convert_df_to_csv(vz),
                        file_name="외부생산업체_전면미제출_명단.csv",
                        mime="text/csv"
                    )

            with st2:
                if part_df.empty:
                    st.success("🎉 일부 누락된 제품이 없습니다!")
                else:
                    vp = part_df[['제품코드', '제품명', '통합업체명', '식품유형', '비고', '미매칭_추가제출_참고']].rename(columns={'통합업체명': '업체명'})
                    st.dataframe(vp.sort_values(by=['업체명', '제품코드']), use_container_width=True, hide_index=True)
                    st.download_button(
                        f"📥 일부 누락 제품 리스트 다운로드 ({len(vp)}건 / CSV)",
                        data=convert_df_to_csv(vp),
                        file_name="외부생산업체_일부누락_제품리스트.csv",
                        mime="text/csv"
                    )

                    sel_pv = st.selectbox("🔎 업체별 [누락 제품 vs 실제 제출 제품] 1:1 비교:", options=["선택하세요"] + sorted(vp['업체명'].unique().tolist()))
                    if sel_pv != "선택하세요":
                        cc1, cc2 = st.columns(2)
                        with cc1:
                            st.error(f"🔴 [{sel_pv}] 미제출 누락 제품")
                            st.dataframe(vp[vp['업체명'] == sel_pv][['제품코드', '제품명', '식품유형']], use_container_width=True, hide_index=True)
                        with cc2:
                            st.info(f"📥 [{sel_pv}] 제출내역 시트 접수 건")
                            v_sub_rows = valid_sub_df[valid_sub_df['_매칭업체'] == sel_pv]
                            st.dataframe(v_sub_rows[['검증상태', '제품코드', '제품명', '최종알레르기_함유표시', '제출일시']], use_container_width=True, hide_index=True)

            with st3:
                full_disp = m_view[['제품코드', '제품명', '통합업체명', '식품유형', '제출여부', '승인여부', '매칭된_제출제품명', '비고']].rename(columns={'통합업체명': '업체명'})
                st.dataframe(full_disp, use_container_width=True, hide_index=True)
                if not unmatched_subs.empty:
                    st.warning(f"⚠️ `외부제품 명단`의 업체명과 자동 매칭되지 않은 제출 건 ({len(unmatched_subs)}건)")
                    st.dataframe(unmatched_subs[['검증상태', '제품코드', '외부생산업체명', '제품명', '제출일시']], use_container_width=True, hide_index=True)

    # ------------------ [탭 2: 표시사항·알레르기·혼입문구 검증 및 승인] ------------------
    with admin_tab2:
        col_t2_h, col_t2_b = st.columns([8, 2])
        with col_t2_h:
            st.markdown("### 🤖 대기열 표시사항·혼입문구 검증 및 제품코드 확정")
            st.caption("원재료명 내 숨은 알레르기 누락 여부와 공통 혼입문구(1.기존 + 2.신규 - 3.제거 = 최종문구) 정합성을 자동 검수합니다.")
        with col_t2_b:
            st.markdown("<div style='margin-top: 14px;'></div>", unsafe_allow_html=True)
            if st.button("🔄 대기열 새로고침", key="btn_ref_t2", use_container_width=True):
                load_sheet_data.clear()
                st.rerun()

        master_select_options = ["직접 입력 / 추천값 유지"]
        master_code_lookup = {}
        if not master_df.empty and '제품코드' in master_df.columns:
            for _, m_row in master_df.iterrows():
                mc = clean_code_str(m_row.get('제품코드', ''))
                mn = str(m_row.get('제품명', '')).strip()
                mv = str(m_row.get('업체명', '')).strip()
                if mc:
                    lbl = f"[{mc}] {mn} | {mv}"
                    if lbl not in master_code_lookup:
                        master_select_options.append(lbl)
                        master_code_lookup[lbl] = mc
                    if mc not in master_code_lookup:
                        master_code_lookup[mc] = f"[{mc}] {mn} ({mv})"

        if df.empty or '검증상태' not in df.columns:
            st.info("아직 제출된 데이터가 없습니다.")
        else:
            pending_all = df[df['검증상태'].astype(str).str.strip() == '대기중'].reset_index()
            if pending_all.empty:
                st.success("🎉 현재 대기 중인 검수 건이 없습니다. 모든 제출 건이 승인되었습니다!")
            else:
                pending_all['_업체표시'] = pending_all['외부생산업체명'].fillna('').astype(str).str.strip().apply(lambda x: x if x else "(업체 미기재)")
                v_counts = pending_all['_업체표시'].value_counts()
                v_opts = [f"전체 업체 ({len(pending_all)}건)"] + [f"{vn} ({cnt}건)" for vn, cnt in v_counts.items()]
                v_map = {f"{vn} ({cnt}건)": vn for vn, cnt in v_counts.items()}

                def reset_p2():
                    st.session_state["oem_t2_page"] = 1

                fc1, fc2, fc3 = st.columns([3.5, 3.5, 3])
                with fc1:
                    sel_vf = st.selectbox("🏢 외부생산업체별 모아보기", options=v_opts, key="oem_t2_vf", on_change=reset_p2)
                with fc2:
                    kw_f = st.text_input("🔍 대기 제품명 검색", placeholder="제품명 키워드...", key="oem_t2_kw", on_change=reset_p2)

                filt = pending_all
                if sel_vf in v_map:
                    filt = filt[filt['_업체표시'] == v_map[sel_vf]]
                if kw_f.strip():
                    filt = filt[filt['제품명'].astype(str).str.contains(kw_f.strip(), case=False, na=False)]

                tot_f = len(filt)
                PAGE_SIZE = 10
                tot_pages = max(1, (tot_f + PAGE_SIZE - 1) // PAGE_SIZE)
                if "oem_t2_page" not in st.session_state:
                    st.session_state["oem_t2_page"] = 1
                st.session_state["oem_t2_page"] = max(1, min(st.session_state["oem_t2_page"], tot_pages))

                with fc3:
                    st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
                    b_prev, b_txt, b_next = st.columns([1, 1.6, 1])
                    with b_prev:
                        if st.button("◀ 이전", disabled=(st.session_state["oem_t2_page"] <= 1), key="oem_prev", use_container_width=True):
                            st.session_state["oem_t2_page"] -= 1
                            st.rerun()
                    with b_txt:
                        st.markdown(f"<div style='text-align:center; padding-top:7px; font-weight:bold;'>{st.session_state['oem_t2_page']} / {tot_pages} 페이지</div>", unsafe_allow_html=True)
                    with b_next:
                        if st.button("다음 ▶", disabled=(st.session_state["oem_t2_page"] >= tot_pages), key="oem_next", use_container_width=True):
                            st.session_state["oem_t2_page"] += 1
                            st.rerun()

                cur_p = st.session_state["oem_t2_page"]
                s_i = (cur_p - 1) * PAGE_SIZE
                e_i = min(s_i + PAGE_SIZE, tot_f)
                page_rows = filt.iloc[s_i:e_i]

                st.warning(f"⚠️ 전체 대기 {len(pending_all)}건 중 조건 일치 {tot_f}건 — 현재 **{s_i + 1}~{e_i}번째 ({len(page_rows)}건)** 표시 중")

                for _, row in page_rows.iterrows():
                    excel_row_idx = int(row['index']) + 2
                    p_title = row.get('제품명', '')
                    v_title = row.get('외부생산업체명', '')
                    sub_dt = row.get('제출일시', '')
                    is_open = (st.session_state.get("oem_active_row") == excel_row_idx)

                    with st.expander(f"📦 [대기중] {p_title} | 생산업체: {v_title} ({sub_dt})", expanded=is_open):
                        col_l, col_r = st.columns([5, 5])

                        with col_l:
                            st.markdown("#### 🏭 업체 공통 변경내역 & 혼입문구 (인라인 수정 가능)")
                            e_vendor = st.text_input("외부생산업체명", value=str(row.get('외부생산업체명', '')), key=f"ev_{excel_row_idx}")
                            e_plan = st.text_area("신규 4종 공장 변경내역", value=str(row.get('신규4종_공장변경내역', '')), height=80, key=f"ep_{excel_row_idx}")
                            cc_a, cc_b, cc_c = st.columns(3)
                            with cc_a:
                                e_c1 = st.text_input("1. 기존 혼입", value=str(row.get('공통혼입_1기존', '')), key=f"ec1_{excel_row_idx}")
                            with cc_b:
                                e_c2 = st.text_input("2. 신규 추가", value=str(row.get('공통혼입_2신규추가', '')), key=f"ec2_{excel_row_idx}")
                            with cc_c:
                                e_c3 = st.text_input("3. 제거 항목", value=str(row.get('공통혼입_3제거', '')), key=f"ec3_{excel_row_idx}")
                            e_cfinal = st.text_area("최종 공통 혼입 표시문구", value=str(row.get('공통혼입_최종표기문구', '')), height=75, key=f"ecf_{excel_row_idx}")

                        with col_r:
                            st.markdown("#### 🏷️ 제품별 표시 원재료명 & 알레르기 함유 (수정 가능)")
                            pr_a, pr_b = st.columns([3, 2])
                            with pr_a:
                                e_pname = st.text_input("제품명", value=str(row.get('제품명', '')), key=f"epn_{excel_row_idx}")
                            with pr_b:
                                e_ptype = st.text_input("식품유형", value=str(row.get('식품유형', '')), key=f"ept_{excel_row_idx}")

                            e_ing = st.text_area("원재료명(표시사항)", value=str(row.get('원재료명(표시사항)', '')), height=110, key=f"eing_{excel_row_idx}")

                            al_a, al_b, al_c = st.columns(3)
                            with al_a:
                                e_old_a = st.text_input("기존 알레르기 함유", value=str(row.get('기존알레르기_함유', '')), key=f"eoa_{excel_row_idx}")
                            with al_b:
                                e_new_a = st.text_input("신규 4종 함유", value=str(row.get('신규알레르기_함유', '')), key=f"ena_{excel_row_idx}")
                            with al_c:
                                e_fin_a = st.text_input("최종 함유 표시", value=str(row.get('최종알레르기_함유표시', '')), key=f"efa_{excel_row_idx}")

                        current_edit_dict = {
                            '외부생산업체명': e_vendor,
                            '신규4종_공장변경내역': e_plan,
                            '공통혼입_1기존': e_c1,
                            '공통혼입_2신규추가': e_c2,
                            '공통혼입_3제거': e_c3,
                            '공통혼입_최종표기문구': e_cfinal,
                            '제품명': e_pname,
                            '식품유형': e_ptype,
                            '원재료명(표시사항)': e_ing,
                            '기존알레르기_함유': e_old_a,
                            '신규알레르기_함유': e_new_a,
                            '최종알레르기_함유표시': e_fin_a,
                            '제출일시': sub_dt
                        }

                        # 즉시 1차 룰 점검 결과 상시 표시
                        r_issues, r_notes = run_rule_based_audit(current_edit_dict)
                        if r_issues:
                            st.error("🚨 **자동 룰 점검 주의사항:**\n- " + "\n- ".join(r_issues))
                        else:
                            st.success("✅ **자동 룰 점검:** 원재료명 키워드 ↔ 알레르기 함유 및 공통 혼입(1+2-3=최종) 논리 일치")
                        if r_notes:
                            st.caption("ℹ️ " + " / ".join(r_notes))

                        matched_cnt = count_vendor_matched_items(master_df, e_vendor)
                        if matched_cnt > 0:
                            st.caption(f"📌 `외부제품 명단` 내 '{e_vendor}' 일치 업체 제품 {matched_cnt}건 확인됨")

                        if st.button("🔍 AI 정밀 교차검증 및 제품코드 자동 매칭 실행", key=f"btn_ai_oem_{excel_row_idx}"):
                            st.session_state["oem_active_row"] = excel_row_idx
                            with st.spinner("원재료명·혼입문구 정밀 검수 및 사내 외부제품 코드 매칭 중..."):
                                cand_payload, _ = filter_master_candidates(master_df, e_vendor, e_pname)
                                ai_res = verify_submission_data(current_edit_dict, cand_payload)
                                rec_c = extract_recommended_code(ai_res)
                                st.session_state[f"oem_ai_res_{excel_row_idx}"] = ai_res
                                st.session_state[f"oem_rec_code_{excel_row_idx}"] = rec_c
                                if rec_c and rec_c != "없음":
                                    st.session_state[f"oem_final_code_{excel_row_idx}"] = rec_c

                        if f"oem_ai_res_{excel_row_idx}" in st.session_state:
                            ai_txt = st.session_state[f"oem_ai_res_{excel_row_idx}"]
                            if "[확인요망]" in ai_txt:
                                st.markdown(
                                    f'<div style="background-color: #fff3cd; padding: 12px; border-radius: 6px; border-left: 5px solid #ff9800; color: #856404; white-space: pre-wrap;">{ai_txt}</div>',
                                    unsafe_allow_html=True
                                )
                            else:
                                st.info(ai_txt)

                        st.markdown("---")
                        ap_c1, ap_c2, ap_c3 = st.columns([4, 3, 3])
                        with ap_c1:
                            def on_sel_master(r_idx=excel_row_idx):
                                st.session_state["oem_active_row"] = r_idx
                                sv = st.session_state.get(f"oem_sel_m_{r_idx}", "")
                                if sv in master_code_lookup:
                                    st.session_state[f"oem_final_code_{r_idx}"] = master_code_lookup[sv]

                            st.selectbox(
                                "🔎 외부제품 명단에서 직접 선택 (선택 시 우측 코드칸 자동 입력):",
                                options=master_select_options,
                                key=f"oem_sel_m_{excel_row_idx}",
                                on_change=on_sel_master
                            )

                        with ap_c2:
                            if f"oem_final_code_{excel_row_idx}" not in st.session_state:
                                default_c = clean_code_str(row.get('제품코드', '')) or st.session_state.get(f"oem_rec_code_{excel_row_idx}", "")
                                if default_c == "없음":
                                    default_c = ""
                                st.session_state[f"oem_final_code_{excel_row_idx}"] = default_c

                            final_code_in = st.text_input(
                                "확정 제품코드 (명단 미사용 시 '승인' 또는 관리번호 입력 가능):",
                                key=f"oem_final_code_{excel_row_idx}"
                            )
                            clean_fc = str(final_code_in).strip()
                            if clean_fc in master_code_lookup:
                                st.caption(f"✅ 매핑 확인: {master_code_lookup[clean_fc]}")

                        with ap_c3:
                            st.markdown("<div style='margin-top: 28px;'></div>", unsafe_allow_html=True)
                            if st.button("✅ 승인 완료 및 DB 저장", type="primary", key=f"btn_app_oem_{excel_row_idx}", use_container_width=True):
                                save_code = clean_fc if (clean_fc and clean_fc != "없음") else ("미지정" if master_df.empty else "")
                                if not save_code:
                                    st.error("`외부제품 명단`이 등록되어 있으므로 매칭할 제품코드를 입력하거나 선택해 주세요.")
                                else:
                                    memo_txt = st.session_state.get(
                                        f"oem_ai_res_{excel_row_idx}",
                                        " / ".join(r_issues) if r_issues else "관리자 육안 검수 승인완료"
                                    )
                                    upd = dict(current_edit_dict)
                                    upd['제품코드'] = save_code
                                    upd['검증상태'] = '승인완료'
                                    upd['검증메모'] = memo_txt
                                    res_u = update_row_data(excel_row_idx, upd)
                                    if res_u is True:
                                        if st.session_state.get("oem_active_row") == excel_row_idx:
                                            st.session_state["oem_active_row"] = None
                                        load_sheet_data.clear()
                                        st.rerun()
                                    else:
                                        st.error(f"저장 오류: {res_u}")

    # ------------------ [탭 3: 승인 DB 검색 및 엑셀(CSV) 다운로드] ------------------
    with admin_tab3:
        st.markdown("### 🔍 외부생산 완제품 표시사항 DB 검색 및 다운로드")
        if valid_sub_df.empty:
            st.info("제출된 데이터가 없습니다.")
        else:
            status_filter = st.radio(
                "조회 범위 선택:",
                options=["승인완료 건만 보기", "전체 제출 건 보기 (대기중 포함)"],
                horizontal=True
            )
            target_df = (
                valid_sub_df[valid_sub_df['검증상태'] == '승인완료'].copy()
                if status_filter.startswith("승인완료")
                else valid_sub_df.copy()
            )

            sq = st.text_input("🔍 업체명, 제품명, 제품코드 또는 알레르기 성분 다중 검색 (쉼표 구분, 예: 아몬드, 참깨, 두유):")
            if sq.strip():
                qs = [q.strip() for q in sq.split(',') if q.strip()]
                pat = '|'.join(re.escape(q) for q in qs)
                target_df = target_df[
                    target_df['외부생산업체명'].astype(str).str.contains(pat, regex=True, na=False) |
                    target_df['제품명'].astype(str).str.contains(pat, regex=True, na=False) |
                    target_df['제품코드'].astype(str).str.contains(pat, regex=True, na=False) |
                    target_df['원재료명(표시사항)'].astype(str).str.contains(pat, regex=True, na=False) |
                    target_df['신규알레르기_함유'].astype(str).str.contains(pat, regex=True, na=False) |
                    target_df['공통혼입_최종표기문구'].astype(str).str.contains(pat, regex=True, na=False)
                ]

            raw_export_df = target_df.copy()

            disp_df = target_df.copy()
            disp_df['기존알레르기_함유'] = disp_df['기존알레르기_함유'].apply(clean_allergen_text)
            disp_df['신규알레르기_함유'] = disp_df['신규알레르기_함유'].apply(clean_allergen_text).apply(highlight_new_allergens)
            disp_df['공통혼입_2신규추가'] = disp_df['공통혼입_2신규추가'].apply(clean_allergen_text).apply(highlight_new_allergens)
            disp_df['공통혼입_최종표기문구'] = disp_df['공통혼입_최종표기문구'].apply(highlight_new_allergens)

            show_cols = [
                '검증상태', '제품코드', '외부생산업체명', '제품명', '식품유형',
                '원재료명(표시사항)', '기존알레르기_함유', '신규알레르기_함유', '최종알레르기_함유표시',
                '공통혼입_1기존', '공통혼입_2신규추가', '공통혼입_3제거', '공통혼입_최종표기문구'
            ]

            st.markdown(
                """
                <style>
                .oem-table-wrap { max-height: 580px; overflow-y: auto; border: 1px solid #ddd; border-radius: 6px; margin-bottom: 16px; }
                .oem-table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
                .oem-table th, .oem-table td { border: 1px solid #ddd; padding: 8px; text-align: left; vertical-align: top; }
                .oem-table th { background-color: #f2f4f8; font-weight: bold; position: sticky; top: 0; z-index: 1; }
                </style>
                """,
                unsafe_allow_html=True
            )
            html_tbl = disp_df[show_cols].to_html(classes="oem-table", index=False, escape=False)
            st.markdown(f'<div class="oem-table-wrap">{html_tbl}</div>', unsafe_allow_html=True)

            if not raw_export_df.empty:
                st.download_button(
                    label=f"📥 조회된 제품별 표시사항 전체 다운로드 ({len(raw_export_df)}건 / CSV)",
                    data=convert_df_to_csv(raw_export_df[SUBMISSION_HEADERS]),
                    file_name="외부생산업체_제품별_표시사항_취합결과.csv",
                    mime="text/csv"
                )

    # ------------------ [탭 4: 업체별 공통 혼입문구(1.기존 / 2.신규 / 3.제거) 변경 요약표] ------------------
    with admin_tab4:
        st.markdown("### 🔄 외부생산업체별 신규 4종 반영 계획 및 공통 혼입문구 변경 요약")
        st.caption("업체 단위로 묶어 **신규 4종 공장 변경내역**과 **공통 혼입문구(1. 기존 / 2. 신규 추가 / 3. 제거 / 최종 표기문구)**를 한눈에 검토합니다.")

        if valid_sub_df.empty:
            st.info("제출된 데이터가 없습니다.")
        else:
            summary_rows = []
            for v_nm, grp in valid_sub_df.groupby('외부생산업체명', sort=False):
                latest = grp.iloc[-1]
                prod_list = ", ".join(grp['제품명'].astype(str).tolist())
                summary_rows.append({
                    '외부생산업체명': v_nm,
                    '제출 제품 수': len(grp),
                    '신규4종_공장변경내역': latest.get('신규4종_공장변경내역', ''),
                    '1. 기존 혼입': latest.get('공통혼입_1기존', ''),
                    '2. 신규 추가': latest.get('공통혼입_2신규추가', ''),
                    '3. 제거 항목': latest.get('공통혼입_3제거', ''),
                    '최종 공통 혼입 표시문구': latest.get('공통혼입_최종표기문구', ''),
                    '생산 제품 목록': prod_list,
                    '최근 제출일시': latest.get('제출일시', '')
                })
            sum_df = pd.DataFrame(summary_rows)
            st.dataframe(sum_df, use_container_width=True, hide_index=True)
            st.download_button(
                label=f"📥 업체별 공통 혼입문구 변경 요약표 다운로드 ({len(sum_df)}개사 / CSV)",
                data=convert_df_to_csv(sum_df),
                file_name="외부생산업체별_공통혼입문구_변경요약.csv",
                mime="text/csv"
            )
