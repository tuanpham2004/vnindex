import streamlit as st
import pandas as pd
import plotly.express as px
from app.services import data as d
import streamlit_compat as ui

st.title('Dự báo volatility lịch sử')
try:
    df=d.predictions()
except Exception as exc:
    st.error(str(exc)); st.stop()
st.info(f'Tập Test ngoài mẫu: {d.period(df)} · {len(df)} phiên. Các dự báo đã được lưu từ notebook; dự báo phiên mới nằm ở trang Dự báo T+1.')
models=st.multiselect('Mô hình so sánh',d.MODELS,default=['GRU','GRU-FIAPARCH'])
range_=st.date_input('Khoảng hiển thị',value=(df.Date.min().date(),df.Date.max().date()),min_value=df.Date.min().date(),max_value=df.Date.max().date())
if len(range_)!=2:
    st.info('Chọn cả hai ngày.'); st.stop()
view=df.loc[df.Date.between(pd.Timestamp(range_[0]),pd.Timestamp(range_[1]))]
if view.empty:
    st.warning('Không có phiên trong khoảng đã chọn.'); st.stop()
cols=['Sigma_Target',*models]
fig=px.line(view,x='Date',y=cols,color_discrete_map=ui.COLORS,labels={'Date':'Ngày','value':'Volatility','variable':'Chuỗi'})
fig.for_each_trace(lambda tr: tr.update(name='Volatility mục tiêu',line=dict(width=1.3,dash='dot')) if tr.name=='Sigma_Target' else tr.update(line=dict(width=1.9)))
fig.update_yaxes(tickformat='.1%')
st.plotly_chart(ui.chart_layout(fig,height=460),use_container_width=True)
if models:
    st.subheader('Sai số trên khoảng hiển thị')
    error=pd.DataFrame([{'Model':m,'MSE':((view[m]-view.Sigma_Target)**2).mean(),'MAE':(view[m]-view.Sigma_Target).abs().mean(),'N':len(view)} for m in models])
    st.dataframe(error.sort_values('MSE').style.format({'MSE':'{:.6e}','MAE':'{:.6f}'}),hide_index=True,use_container_width=True)
    st.caption('Sai số tính trên khoảng đang chọn, không thay thế kết quả Test đầy đủ trong trang Đánh giá mô hình.')
st.dataframe(view[['Date',*cols]].style.format({c:'{:.4%}' for c in cols}),hide_index=True,use_container_width=True)
st.download_button('Tải dự báo đã chọn (CSV)',view[['Date',*cols]].to_csv(index=False).encode('utf-8-sig'),'historical_forecast.csv','text/csv')
