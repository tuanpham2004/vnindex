"""Unified navigation. Run from the project root: python -m streamlit run app.py."""
import streamlit as st

st.set_page_config(page_title="VN-Risk AI", page_icon="📈", layout="wide", initial_sidebar_state="expanded")
with st.sidebar:
    st.title("VN-Risk AI")
    st.caption("VN-INDEX · VOLATILITY & RISK")
    st.divider()

navigation = st.navigation({
    "Thị trường": [
        st.Page("pages/01_Overview.py", title="Tổng quan", icon="🏠", default=True),
        st.Page("pages/02_Market.py", title="Thị trường", icon="📊"),
    ],
    "Dự báo & rủi ro": [
        st.Page("pages/05_T1_Forecast.py", title="Dự báo T+1", icon="📈"),
        st.Page("pages/03_Historical.py", title="Dự báo lịch sử", icon="📉"),
        st.Page("pages/06_Risk_Management.py", title="Quản trị rủi ro", icon="🛡️"),
        st.Page("pages/04_Evaluation.py", title="Đánh giá mô hình", icon="📋"),
    ],
    "Trợ lý": [st.Page("pages/07_AI_Assistant.py", title="Trợ lý AI", icon="💬")],
})
with st.sidebar:
    st.divider()
    st.caption("Đồ án tốt nghiệp Fintech · Chế độ nghiên cứu")
    st.caption("Dữ liệu gốc đến 31/12/2025. Không phải bảng giá trực tuyến.")
    st.caption("Trợ lý nội bộ không cần API.")
navigation.run()
