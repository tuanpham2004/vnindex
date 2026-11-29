from pathlib import Path
import json
import numpy as np
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
from core.risk import MODELS, P_COLS, load_predictions, historical_var, compare_models, test_decision

st.set_page_config(page_title='Quản trị rủi ro | VN-Risk AI', page_icon='🛡️', layout='wide')
ROOT = Path(__file__).resolve().parents[1]

@st.cache_data
def load_inputs():
    df=load_predictions(ROOT/'results/test_predictions.csv')
    cfg=json.loads((ROOT/'models/model_config.json').read_text(encoding='utf-8'))
    lam=pd.read_csv(ROOT/'models/lambda_params.csv').set_index('Hybrid')['Lambda']
    return df,cfg,lam

st.title('Quản trị rủi ro VN-Index')
st.caption('Phân tích ngoài mẫu Test • VaR một phiên • Giả định lợi suất log có phân phối chuẩn có điều kiện')
try:
    data,config,lambdas=load_inputs()
except Exception as exc:
    st.error(f'Không đọc được dữ liệu: {exc}')
    st.stop()
minimum=float(config['min_sigma'])
st.info(f'Dữ liệu Test: {data.Date.min().date()} – {data.Date.max().date()} ({len(data)} phiên). Đây không phải dự báo thị trường hiện tại. Dự báo mới và VaR T+1 nằm ở trang T1 Forecast.')

with st.container():
    a,b,c=st.columns(3)
    model=a.selectbox('Mô hình',MODELS,index=MODELS.index('GRU-FIAPARCH'))
    confidence=b.radio('Độ tin cậy VaR',[95,99],index=1,horizontal=True)
    capital=c.number_input('Vốn mô phỏng (VNĐ)',min_value=0,value=100_000_000,step=10_000_000)
alpha=(100-confidence)/100
risk=historical_var(data,model,alpha,minimum,capital)
comparison=compare_models(data,alpha,minimum)
summary=comparison.set_index('Model').loc[model]
tab1,tab2,tab3=st.tabs(['VaR & vi phạm','Kiểm định & so sánh','Phân tích Hybrid'])

with tab1:
    st.subheader('Backtesting trên toàn bộ tập Test')
    a,b,c,d=st.columns(4)
    a.metric('Số lần vi phạm',f'{int(summary.Hits)} / {int(summary.N)}')
    b.metric('Số lần kỳ vọng',f'{summary.Expected_Hits:.1f}')
    c.metric('Tỷ lệ vi phạm',f'{summary.Hit_Rate:.2%}')
    d.metric('Tỷ lệ danh nghĩa',f'{alpha:.0%}')
    if summary.Kupiec_p < .05:
        st.warning('Kupiec: bác bỏ H0 ở mức ý nghĩa 5%; tỷ lệ vi phạm khác tỷ lệ danh nghĩa có ý nghĩa thống kê. Đây là cảnh báo từ backtest, không phải tín hiệu giao dịch.')
    else:
        st.info('Kupiec: không bác bỏ H0 ở mức ý nghĩa 5%. Điều này không chứng minh mô hình luôn chính xác.')
    st.caption('Bộ lọc ngày bên dưới chỉ thay đổi biểu đồ, không thay đổi các kiểm định trên toàn bộ tập Test.')
    dates=st.date_input('Khoảng ngày hiển thị',value=(data.Date.min().date(),data.Date.max().date()),min_value=data.Date.min().date(),max_value=data.Date.max().date())
    if len(dates)==2:
        view=risk.loc[risk.Date.between(pd.Timestamp(dates[0]),pd.Timestamp(dates[1]))]
        if view.empty:
            st.warning('Không có phiên trong khoảng ngày đã chọn.')
        else:
            v=view.loc[view.Violation]
            fig=go.Figure()
            fig.add_scatter(x=view.Date,y=view.Actual_Return,name='Lợi suất thực tế',mode='lines',line=dict(color='#64748b',width=1))
            fig.add_scatter(x=view.Date,y=view.VaR_Threshold,name=f'Ngưỡng VaR {confidence}%',mode='lines',line=dict(color='#2563eb',width=2))
            fig.add_scatter(x=v.Date,y=v.Actual_Return,name='Vi phạm VaR',mode='markers',marker=dict(color='#dc2626',size=8))
            fig.update_layout(yaxis_tickformat='.1%',xaxis_title='Ngày',yaxis_title='Log-return',hovermode='x unified')
            st.plotly_chart(fig,use_container_width=True)
            st.caption(f'{len(v)} vi phạm trong {len(view)} phiên đang hiển thị.')
    st.subheader('Mô phỏng tại một phiên Test')
    chosen=st.selectbox('Ngày dự báo lịch sử',risk.Date.dt.date.tolist(),index=len(risk)-1)
    row=risk.loc[risk.Date.dt.date==chosen].iloc[0]
    a,b,c,d=st.columns(4)
    a.metric('Volatility dự báo',f'{row.Sigma:.3%}')
    b.metric('Ngưỡng log-return',f'{row.VaR_Threshold:.3%}')
    c.metric('VaR bằng tiền',f'{row.VaR_VND:,.0f} đ')
    d.metric('Lỗ thực tế (âm = lãi)',f'{row.Actual_Loss_VND:,.0f} đ')
    (st.warning if row.Violation else st.info)('Phiên này '+('vi phạm' if row.Violation else 'không vi phạm')+' ngưỡng VaR theo lợi suất log.')
    st.caption('Giả định đầu tư bám sát VN-Index, vốn cố định cho mỗi phiên. VaR không phải mức lỗ tối đa; không phải rủi ro danh mục cổ phiếu tùy ý.')
    st.download_button('Tải bảng VaR theo phiên (CSV)',risk.to_csv(index=False).encode('utf-8-sig'),f'var_{model}_{confidence}.csv','text/csv')

with tab2:
    st.subheader('So sánh 8 mô hình — toàn bộ Test')
    fig=px.bar(comparison,x='Model',y='Hit_Rate',text_auto='.2%',labels={'Hit_Rate':'Tỷ lệ vi phạm'})
    fig.add_hline(y=alpha,line_dash='dash',line_color='#dc2626',annotation_text='Tỷ lệ danh nghĩa')
    fig.update_yaxes(tickformat='.1%')
    st.plotly_chart(fig,use_container_width=True)
    st.dataframe(comparison.style.format({'alpha':'{:.0%}','Hit_Rate':'{:.2%}','Expected_Hits':'{:.1f}',**{p:'{:.6g}' for p in P_COLS}},na_rep='—'),use_container_width=True,hide_index=True)
    tests=[('Binomial','Binomial_p','Tỷ lệ vi phạm bằng alpha'),('Kupiec','Kupiec_p','Tỷ lệ vi phạm bằng alpha'),('Christoffersen Independence','Independence_p','Các vi phạm độc lập theo thời gian'),('Conditional Coverage','Conditional_Coverage_p','Đúng tỷ lệ và độc lập')]
    decisions=pd.DataFrame([{'Kiểm định':n,'H0':h,'p-value':summary[p],'Kết luận (5%)':test_decision(summary[p])} for n,p,h in tests])
    st.subheader(f'Kết luận kiểm định — {model}')
    st.dataframe(decisions.style.format({'p-value':'{:.6g}'},na_rep='—'),use_container_width=True,hide_index=True)
    st.caption('Mức ý nghĩa 5% khác với alpha của VaR. Theo notebook, Independence và Conditional Coverage không được tính nếu ít hơn 30 phiên hoặc 5 vi phạm. Không bác bỏ H0 không đồng nghĩa chứng minh H0 đúng.')
    st.download_button('Tải kết quả backtesting (CSV)',comparison.to_csv(index=False).encode('utf-8-sig'),f'backtesting_{confidence}.csv','text/csv')

with tab3:
    st.subheader('Phân tích hiệu chỉnh của mô hình Hybrid')
    h=st.selectbox('Hybrid', [m for m in MODELS if m.startswith('GRU-')],index=2)
    base=h[4:]; lam=float(lambdas.loc[h])
    date=st.selectbox('Chọn phiên Test',data.Date.dt.date.tolist(),index=len(data)-1,key='hybrid_date')
    row=data.loc[data.Date.dt.date==date].iloc[0]
    baseline=float(row[base]); hybrid=float(row[h]); correction=hybrid-baseline
    a,b,c,d=st.columns(4)
    a.metric('Baseline',f'{baseline:.4%}')
    b.metric('Lambda',f'{lam:.2f}')
    c.metric('Hiệu chỉnh quan sát',f'{correction*100:+.4f} điểm %')
    d.metric('Hybrid',f'{hybrid:.4%}')
    fig=go.Figure(go.Waterfall(x=['Baseline','Hiệu chỉnh sau chặn','Hybrid'],measure=['absolute','relative','total'],y=[baseline*100,correction*100,hybrid*100],text=[f'{baseline:.4%}',f'{correction*100:+.4f} pp',f'{hybrid:.4%}'],textposition='outside'))
    fig.update_layout(yaxis_title='Volatility (%)',showlegend=False)
    st.plotly_chart(fig,use_container_width=True)
    st.caption('Hiệu chỉnh quan sát = Hybrid − Baseline. Chỉ bằng Lambda × residual dự báo nếu không bị chặn tại minimum sigma. Residual thô cho từng phiên dự báo mới được hiển thị tại T1 Forecast.')
    st.plotly_chart(px.line(data,x='Date',y=['Sigma_Target',base,h],labels={'value':'Volatility','variable':'Chuỗi'}).update_yaxes(tickformat='.1%'),use_container_width=True)
    st.caption('Sigma_Target là proxy volatility trong nghiên cứu, không phải volatility tiềm ẩn quan sát trực tiếp.')
