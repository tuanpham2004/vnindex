from pathlib import Path
import streamlit as st
import pandas as pd
import plotly.express as px
from core.prediction import PredictionEngine, normalize_market, append_new, read_upload, calculate_var

st.set_page_config(page_title='Dự báo T+1 | VN-Risk AI',page_icon='📈',layout='wide')
ROOT=Path(__file__).resolve().parents[1]

@st.cache_resource
def get_engine():
    return PredictionEngine(ROOT/'models')

@st.cache_data
def get_history():
    return normalize_market(pd.read_csv(ROOT/'data/market_data.csv'))

st.title('Dự báo biến động phiên T+1')
st.caption('Inference từ 8 mô hình đã lưu — không huấn luyện lại.')
try:
    history=get_history()
    st.write(f'Dữ liệu gốc: {history.index[0].date()} – {history.index[-1].date()} ({len(history):,} phiên).')
    file=st.file_uploader('Bổ sung các phiên mới (CSV hoặc Excel sheet Index)',type=['csv','xlsx'])
    if file is not None:
        history=append_new(history,read_upload(file))
        st.success('Đã ghép dữ liệu mới. Hãy bảo đảm không bỏ sót phiên giao dịch và Volume cùng đơn vị.')
    else:
        st.info('Chế độ dữ liệu lịch sử, không phải dữ liệu thị trường hiện tại.')
    engine=get_engine()
    cutoff=st.date_input('Dữ liệu đã biết đến hết ngày',value=history.index[-1].date(),min_value=pd.Timestamp(engine.config['validation_end']).date(),max_value=history.index[-1].date())
    history=history.loc[:pd.Timestamp(cutoff)]
    st.caption(f'Dự báo phiên giao dịch liền sau {history.index[-1].date()}; không suy đoán ngày nghỉ/lễ.')
    with st.spinner('Đang chạy inference...'):
        forecast,mu=engine.forecast(history)
    chart=forecast.assign(Volatility_pct=forecast.Sigma*100)
    st.plotly_chart(px.bar(chart,x='Model',y='Volatility_pct',labels={'Volatility_pct':'Volatility dự báo (%)'},title='So sánh 8 mô hình'),use_container_width=True)
    st.dataframe(forecast.style.format({'Sigma':'{:.4%}','Baseline':'{:.4%}','Residual':'{:.4%}','Lambda':'{:.2f}'},na_rep='—'),use_container_width=True)
    st.caption('Residual là phần hiệu chỉnh theo đơn vị điểm phần trăm; Lambda lấy từ Validation.')
    st.subheader('Mô phỏng VaR một phiên')
    model=st.selectbox('Mô hình',engine.names,index=engine.names.index('GRU'))
    capital=st.number_input('Giá trị khoản đầu tư mô phỏng bám VN-Index (VND)',min_value=0,value=100_000_000,step=10_000_000)
    confidence=st.radio('Độ tin cậy',[95,99],horizontal=True)
    sigma=float(forecast.set_index('Model').loc[model,'Sigma'])
    q,money=calculate_var(sigma,mu,capital,confidence/100)
    c1,c2,c3=st.columns(3)
    c1.metric('Volatility',f'{sigma:.3%}')
    c2.metric('Ngưỡng log-return',f'{q:.3%}')
    c3.metric('VaR khoản đầu tư',f'{money:,.0f} VND')
    st.caption('Giả định phân phối chuẩn; VaR không phải khoản lỗ tối đa. Không dự báo chiều giá.')
except Exception as exc:
    st.error(f'Không thể dự báo: {exc}')
    st.stop()
