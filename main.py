import re
import io
import numpy as np
import pandas as pd
import streamlit as st
import altair as alt

st.set_page_config(page_title="인바디 분석 대시보드", layout="wide")
st.title("인바디 분석 대시보드")

# -----------------------------
# 1. 유틸 함수
# -----------------------------
SHAPES = ["C자", "D자", "I자", "J자", "/자"]

def extract_shapes(text: str):
    if not isinstance(text, str):
        return []
    # 쉼표, 공백, 슬래시 모두 구분자로 처리
    parts = re.split(r"[,\s/]+", text.strip())
    found = set()
    for p in parts:
        for s in SHAPES:
            if s in p:
                found.add(s)
    # 전체 문장에서 재확인
    for s in SHAPES:
        if s in text:
            found.add(s)
    return list(found)

def extract_last_bodyfat(text: str):
    """문자열에서 마지막 등장하는 (괄호 포함) 체지방률 수치 추출"""
    if not isinstance(text, str):
        return np.nan
    nums = re.findall(r"([0-9]+(?:[.,][0-9]+)?)\s*%?", text)
    if not nums:
        return np.nan
    # 뒤에서부터 3~60% 사이 값 찾기
    for n in nums[::-1]:
        try:
            v = float(n.replace(",", ""))
            if 3 <= v <= 60:
                return v
        except:
            pass
    # 없으면 마지막 숫자 반환
    try:
        return float(nums[-1].replace(",", ""))
    except:
        return np.nan

def auto_pick(keys, fallback=None):
    """컬럼 자동 감지: 주어진 키워드가 컬럼명에 포함되어 있으면 반환"""
    keys = [str(k).lower() for k in keys]
    for c in df.columns:
        cl = str(c).lower()
        if any(k in cl for k in keys):
            return c
    return fallback

# -----------------------------
# 2. 파일 업로드
# -----------------------------
st.sidebar.header("데이터 업로드")
f = st.sidebar.file_uploader("엑셀(.xlsx) 또는 CSV 업로드", type=["xlsx", "csv"])
sheet = st.sidebar.text_input("엑셀 시트명 (비우면 첫 시트)", "")

if not f:
    st.info("엑셀 또는 CSV 파일을 업로드하세요.")
    st.stop()

# 파일 읽기
try:
    if f.name.lower().endswith(".xlsx"):
        df = pd.read_excel(f, sheet_name=sheet.strip() if sheet else None)
    else:
        df = pd.read_csv(f)
except Exception as e:
    st.error(f"파일 읽기 오류: {e}")
    st.stop()

st.subheader("원본 데이터 미리보기")
st.dataframe(df.head(), use_container_width=True)

# -----------------------------
# 3. 컬럼 매핑
# -----------------------------
with st.expander("열 매핑(필요 시 수정)"):
    cols = list(df.columns)
    score_col = st.selectbox("인바디 점수 열", ["(자동감지)"] + cols, index=0)
    shape_col = st.selectbox("체형 기호 열", ["(자동감지/없음)"] + cols, index=0)
    fat_col   = st.selectbox("체지방률(%) 열", ["(자동감지/없음)"] + cols, index=0)
    text_col  = st.selectbox("문장형 기록 열", ["(자동감지/없음)"] + cols, index=0)

if score_col == "(자동감지)":
    score_col = auto_pick(["점수", "score"])
if shape_col == "(자동감지/없음)":
    shape_col = auto_pick(["체형", "기호", "shape"])
if fat_col == "(자동감지/없음)":
    fat_col = auto_pick(["체지방", "체지방률", "body", "fat", "%"])
if text_col == "(자동감지/없음)":
    text_col = auto_pick(["측정결과", "결과", "메모", "inbody"])

# -----------------------------
# 4. 데이터 정제
# -----------------------------
work = df.copy()

# 인바디 점수
if score_col:
    work["인바디 점수"] = pd.to_numeric(work[score_col], errors="coerce")
else:
    work["인바디 점수"] = np.nan

# 체지방률
if fat_col:
    work["체지방률(%)"] = pd.to_numeric(
        work[fat_col].astype(str).str.replace("%", "", regex=False), errors="coerce"
    )
elif text_col:
    work["체지방률(%)"] = work[text_col].apply(extract_last_bodyfat)
else:
    work["체지방률(%)"] = np.nan

# 체형 기호
if shape_col:
    work["체형기호_raw"] = work[shape_col].astype(str).apply(lambda s: ", ".join(extract_shapes(s)) if s else np.nan)
elif text_col:
    work["체형기호_raw"] = work[text_col].astype(str).apply(lambda s: ", ".join(extract_shapes(s)) if s else np.nan)
else:
    work["체형기호_raw"] = np.nan

work["체형기호_주요"] = work["체형기호_raw"].apply(
    lambda x: re.split(r"\s*,\s*", x)[0] if isinstance(x, str) and x.strip() else np.nan
)

# -----------------------------
# 5. 분석 파라미터
# -----------------------------
st.sidebar.header("분석 설정")
bf_high = st.sidebar.number_input("고체지방 기준(%)", min_value=3.0, max_value=60.0, value=25.0)
score_bins = st.sidebar.text_input("점수 구간 경계 (콤마로 입력)", "0,50,70,90,100")
score_edges = sorted(set([float(s) for s in score_bins.split(",") if s.strip()]))

# -----------------------------
# 6. 체지방률 중심 분석
# -----------------------------
st.markdown("## 1️⃣ 체지방률 중심 분석")

bf = work["체지방률(%)"]
score = work["인바디 점수"]

if bf.notna().any():
    st.write(f"- 평균: {bf.mean():.2f}%  /  중앙값: {bf.median():.2f}%  /  범위: {bf.min():.2f}–{bf.max():.2f}%")

    # 고체지방 그룹
    high_mask = bf >= bf_high
    n_all = bf.notna().sum()
    n_high = high_mask.sum()
    st.write(f"- 고체지방(≥ {bf_high:.1f}%): {n_high}명 / {n_all}명 ({n_high/n_all*100:.1f}%)")

    # 산점도 + 상관계수
    sc = work.dropna(subset=["체지방률(%)", "인바디 점수"])
    if len(sc) > 1:
        r = np.corrcoef(sc["체지방률(%)"], sc["인바디 점수"])[0, 1]
        st.write(f"- 체지방률과 인바디 점수 상관계수 r = {r:.3f}")
        chart = alt.Chart(sc).mark_point().encode(
            x="체지방률(%):Q", y="인바디 점수:Q"
        )
        trend = chart.transform_regression("체지방률(%)", "인바디 점수").mark_line(color="red")
        st.altair_chart(chart + trend, use_container_width=True)
else:
    st.warning("체지방률 데이터가 없습니다.")

# -----------------------------
# 7. 체형 기호별 비교
# -----------------------------
st.markdown("## 2️⃣ 체형 기호별 비교")

shape_counts = work["체형기호_주요"].value_counts(dropna=False).rename_axis("체형").reset_index(name="명수")
st.write("### 체형 분포")
st.bar_chart(shape_counts.set_index("체형")["명수"])

st.write("### 체형별 평균 체지방률 및 점수")
grp = work.groupby("체형기호_주요", dropna=False).agg(
    인원수=("체형기호_주요","size"),
    체지방률_평균=("체지방률(%)","mean"),
    점수_평균=("인바디 점수","mean")
).reset_index().rename(columns={"체형기호_주요":"체형"})
st.dataframe(grp, use_container_width=True)

# -----------------------------
# 8. 점수와 건강 위험 지표
# -----------------------------
st.markdown("## 3️⃣ 인바디 점수와 건강 위험 지표")

if len(score_edges) >= 2:
    bins = pd.IntervalIndex.from_breaks(score_edges, closed="left")
    work["점수구간"] = pd.cut(work["인바디 점수"], bins)
    by_bin = work.groupby("점수구간").agg(
        인원수=("인바디 점수","size"),
        체지방률_평균=("체지방률(%)","mean")
    ).reset_index()
    st.write("### 점수 구간별 비교")
    st.dataframe(by_bin, use_container_width=True)

    # 저점수 고위험군
    risk = work[(work["인바디 점수"] <= 60) & (work["체지방률(%)"] >= 30)]
    st.write(f"### 저점수(≤60) & 고체지방(≥30%) 학생: {len(risk)}명")
    st.dataframe(risk, use_container_width=True)
else:
    st.warning("점수 구간 경계를 2개 이상 입력해 주세요.")

# -----------------------------
# 9. 다운로드
# -----------------------------
st.markdown("## 결과 다운로드")
buf = io.BytesIO()
with pd.ExcelWriter(buf, engine="xlsxwriter") as writer:
    work.to_excel(writer, index=False, sheet_name="정제데이터")
    grp.to_excel(writer, index=False, sheet_name="체형별집계")
    if len(score_edges) >= 2:
        by_bin.to_excel(writer, index=False, sheet_name="점수구간비교")
st.download_button(
    "분석 결과 엑셀 다운로드",
    data=buf.getvalue(),
    file_name="inbody_analysis.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)

st.success("분석 완료! 사이드바 설정으로 기준을 조정해보세요.")
streamlit
pandas
numpy
altair
openpyxl
xlsxwriter
