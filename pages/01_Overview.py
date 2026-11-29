import streamlit as st
import numpy as np
import plotly.express as px
from app.services import data as d
import streamlit_compat as ui

st.title('VN-Risk AI')
st.caption('HỆ THỐNG DỰ BÁO BIẾN ĐỘNG VÀ QUẢN TRỊ RỦI RO VN-INDEX')
try:
    market, pred, scores, bt, lam = d.market(), d.predictions(), d.scores(), d.backtest(), d.lambdas()
    best = scores.loc[scores.Set.eq('Test')].sort_values('MSE').iloc[0]
    last = market.iloc[-1]
    b99 = bt.loc[np.isclose(bt.alpha, .01)].copy()
    b99['Gap'] = (b99.Hit_Rate-b99.alpha).abs()
    close99 = b99.sort_values('Gap').iloc[0]
except Exception as exc:
    st.error(f'Không đọc được dữ liệu: {exc}'); st.stop()
st.info(f'Dữ liệu nghiên cứu: {d.period(market)}. Tập Test: {d.period(pred)} ({len(pred):,} phiên). Không phải dữ liệu thị trường trực tuyến.')
a,b,c,e = st.columns(4)
a.metric('VN-Index cuối kỳ', f'{last.VN_Index:,.2f}')
b.metric('Volatility proxy cuối kỳ', f'{last.sigma_target:.2%}')
c.metric('Mô hình MSE thấp nhất (Test)', str(best.Model))
e.metric('Mô hình dự báo', len(d.MODELS), help=f'{len(market):,} phiên dữ liệu gốc')
left,right = st.columns([2,1])
with left:
    st.subheader('Diễn biến VN-Index')
    fig = px.line(market.tail(390),x='Date',y='VN_Index',labels={'Date':'Ngày','VN_Index':'Điểm'},color_discrete_sequence=['#2DD4BF'])
    st.plotly_chart(ui.chart_layout(fig,height=330),use_container_width=True)
    st.caption('390 phiên gần nhất trong dữ liệu gốc.')
with right:
    st.subheader('Kết quả nghiên cứu')
    st.metric('MSE thấp nhất trên Test', f'{best.MSE:.3e}')
    st.metric('VaR 99%: tỷ lệ vi phạm gần danh nghĩa nhất', str(close99.Model), help='Tiêu chí khoảng cách tuyệt đối giữa tỷ lệ vi phạm thực tế và 1%; không thay thế các kiểm định.')
    st.write(f'{int(close99.Hits)}/{int(close99.N)} vi phạm; kỳ vọng {close99.Expected_Hits:.1f}.')
    st.caption('MSE và VaR đo hai khía cạnh khác nhau. Không mặc định một mô hình tốt nhất cho mọi mục đích.')
st.subheader('Khám phá hệ thống')
a,b,c=st.columns(3)
with a:
    st.markdown('**01 · Dự báo biến động**')
    st.write('Chạy 8 mô hình đã lưu, thêm dữ liệu OHLCV mới và dự báo phiên kế tiếp.')
    st.page_link('pages/05_T1_Forecast.py',label='Mở dự báo T+1',icon='📈')
with b:
    st.markdown('**02 · Quản trị rủi ro**')
    st.write('VaR 95%/99%, vi phạm và kiểm định trên tập Test, giải thích hiệu chỉnh Hybrid.')
    st.page_link('pages/06_Risk_Management.py',label='Mở quản trị rủi ro',icon='🛡️')
with c:
    st.markdown('**03 · Trợ lý nghiên cứu**')
    st.write('Hỏi đáp tiếng Việt dựa trên dữ liệu và mô hình, không cần API ở chế độ nội bộ.')
    st.page_link('pages/07_AI_Assistant.py',label='Mở trợ lý',icon='💬')
st.divider()
st.subheader('Cấu hình Hybrid đã lưu')
st.dataframe(lam[['Hybrid','Lambda']],hide_index=True,use_container_width=True)
st.caption('Thông tin phục vụ nghiên cứu; volatility không dự báo hướng giá và VaR không phải khoản lỗ tối đa.')
