import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from app.services import data as d
import streamlit_compat as ui

st.title('Thị trường VN-Index')
try:
    market=d.market()
except Exception as exc:
    st.error(str(exc)); st.stop()
st.caption(f'Dữ liệu lịch sử · {d.period(market)} · {len(market):,} phiên')
start=market.Date.iloc[0].date(); end=market.Date.iloc[-1].date()
choice=st.date_input('Khoảng thời gian',value=(market.Date.iloc[max(0,len(market)-390)].date(),end),min_value=start,max_value=end)
if len(choice)!=2:
    st.info('Chọn cả ngày bắt đầu và kết thúc.'); st.stop()
view=market.loc[market.Date.between(pd.Timestamp(choice[0]),pd.Timestamp(choice[1]))]
if view.empty:
    st.warning('Không có phiên giao dịch trong khoảng này.'); st.stop()
last=view.iloc[-1]
a,b,c,e=st.columns(4)
a.metric('Giá đóng cửa',f'{last.VN_Index:,.2f}')
b.metric('Log-return',f'{last.r:.2%}' if pd.notna(last.r) else '—')
c.metric('Volatility proxy',f'{last.sigma_target:.2%}' if pd.notna(last.sigma_target) else '—')
e.metric('Khối lượng (đơn vị nguồn)',f'{last.Volume:,.0f}')
st.caption(f'Các KPI tại phiên cuối của khoảng chọn: {last.Date:%d/%m/%Y}.')
fig=go.Figure(go.Candlestick(x=view.Date,open=view.Open,high=view.High,low=view.Low,close=view.VN_Index,increasing_line_color='#2DD4BF',decreasing_line_color='#F87171'))
fig.update_layout(xaxis_rangeslider_visible=False,yaxis_title='Điểm',xaxis_title='Ngày')
st.plotly_chart(ui.chart_layout(fig,height=440),use_container_width=True)
a,b=st.columns(2)
with a:
    st.plotly_chart(ui.chart_layout(px.bar(view,x='Date',y='Volume',title='Khối lượng giao dịch',labels={'Date':'Ngày','Volume':'Khối lượng'},color_discrete_sequence=['#60A5FA']),height=290),use_container_width=True)
with b:
    st.plotly_chart(ui.chart_layout(px.line(view,x='Date',y='r',title='Lợi suất log',labels={'Date':'Ngày','r':'Lợi suất'},color_discrete_sequence=['#A78BFA']).update_yaxes(tickformat='.1%'),height=290),use_container_width=True)
st.subheader('Volatility mục tiêu (GK đã hiệu chỉnh)')
st.plotly_chart(ui.chart_layout(px.line(view,x='Date',y='sigma_target',labels={'Date':'Ngày','sigma_target':'Volatility proxy'},color_discrete_sequence=['#2DD4BF']).update_yaxes(tickformat='.1%'),height=320),use_container_width=True)
st.caption('Đây là biến đại diện trong nghiên cứu, không phải volatility tiềm ẩn quan sát trực tiếp.')
st.download_button('Tải dữ liệu khoảng đã chọn (CSV)',view.to_csv(index=False).encode('utf-8-sig'),'vnindex_history.csv','text/csv')
