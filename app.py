import requests
import urllib3
import pandas as pd
import streamlit as st
from datetime import datetime

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

st.set_page_config(
    page_title="Калькулятор будущей инфляции РФ | ОФЗ-ИН",
    page_icon="📈",
    layout="wide"
)

MOEX_URL = "".join([
    "https://", "iss", ".moex.com",
    "/iss/engines/stock/markets/bonds/boards/TQOB/securities.json?iss.meta=off"
])

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "application/json"
}

@st.cache_data(ttl=300)
def fetch_ofz_data() -> pd.DataFrame:
    response = requests.get(MOEX_URL, headers=HEADERS, timeout=15, verify=False)
    response.raise_for_status()
    data = response.json()

    df_sec = pd.DataFrame(data["securities"]["data"], columns=data["securities"]["columns"])
    df_mkt = pd.DataFrame(data["marketdata"]["data"], columns=data["marketdata"]["columns"])

    df = pd.merge(
        df_sec[["SECID", "SHORTNAME", "MATDATE", "YIELDATPREVWAPRICE"]],
        df_mkt[["SECID", "LAST", "YIELD"]],
        on="SECID"
    )
    df["ACTUAL_YIELD"] = df["YIELD"].fillna(df["YIELDATPREVWAPRICE"])
    df = df.dropna(subset=["ACTUAL_YIELD", "MATDATE"])
    df = df[df["ACTUAL_YIELD"] > 0]
    df["MATDATE"] = pd.to_datetime(df["MATDATE"])
    df["YEARS_TO_MAT"] = (df["MATDATE"] - pd.Timestamp.today()).dt.days / 365.25
    return df[df["YEARS_TO_MAT"] > 0.5]

def calculate_implied_inflation(df: pd.DataFrame) -> pd.DataFrame:
    ofz_in = df[df["SECID"].str.startswith("SU5200")].copy()
    ofz_pd = df[df["SECID"].str.startswith("SU262")].copy()

    results = []
    for _, row_in in ofz_in.iterrows():
        ofz_pd["DATE_DIFF"] = (ofz_pd["MATDATE"] - row_in["MATDATE"]).abs().dt.days
        closest_pd = ofz_pd.sort_values("DATE_DIFF").iloc[0]

        ytm_in = float(row_in["ACTUAL_YIELD"])
        ytm_pd = float(closest_pd["ACTUAL_YIELD"])
        implied_inf = ((1 + ytm_pd / 100) / (1 + ytm_in / 100) - 1) * 100

        results.append({
            "ОФЗ-ИН (линкер)": f"{row_in['SHORTNAME']} ({row_in['SECID']})",
            "Погашение": row_in["MATDATE"].strftime("%d.%m.%Y"),
            "Лет до погашения": round(row_in["YEARS_TO_MAT"], 1),
            "Реальная ставка (YTM ИН)": f"{ytm_in:.2f}%",
            "Эталон ОФЗ-ПД": f"{closest_pd['SHORTNAME']} ({closest_pd['SECID']})",
            "Номинальная ставка (YTM ПД)": f"{ytm_pd:.2f}%",
            "Ожидаемая инфляция": f"**{implied_inf:.2f}%**",
            "_raw_inf": implied_inf
        })
    return pd.DataFrame(results).sort_values("Лет до погашения")

# --- ШАПКА САЙТА ---
st.markdown("# 📈 Калькулятор будущей (вмененной) инфляции РФ")
st.markdown(
    "Сервис в реальном времени рассчитывает ожидания рынка по будущей инфляции на основе котировок "
    "**Московской биржи** (сравнение доходностей инфляционных **ОФЗ-ИН** и классических **ОФЗ-ПД** по формуле Фишера)."
)

try:
    df_all = fetch_ofz_data()
    df_result = calculate_implied_inflation(df_all)

    avg_inf = df_result["_raw_inf"].mean()
    st.markdown(f"### Средняя ожидаемая рынком инфляция: `{avg_inf:.2f}% годовых`")

    display_df = df_result.drop(columns=["_raw_inf"])
    st.markdown(display_df.to_markdown(index=False))

    with st.expander("ℹ️ Как читать эту таблицу?"):
        st.markdown("""
        * **Реальная ставка (YTM ИН)** — доходность инфляционной облигации *сверх* будущей инфляции.
        * **Номинальная ставка (YTM ПД)** — доходность обычной гособлигации на тот же срок.
        * **Ожидаемая инфляция** — консенсус-прогноз участников биржи, заложенный в цены бумаг.
        * *Данные обновляются автоматически каждые 5 минут.*
        """)

except Exception as e:
    st.error(f"Временная ошибка получения данных с Мосбиржи: {e}")

# --- БЛОК АВТОРСТВА (ФУТЕР) ---
st.markdown("---")
st.markdown(
    "**Автор проекта:** Ufkef | "
    "[Мой Telegram-канал](https://t.me/inflationCalc) • "
    "Данные: ISS API Московской биржи"
)
