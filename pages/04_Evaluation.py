import streamlit as st
import numpy as np
import plotly.express as px
from app.services import data as d
import streamlit_compat as ui

st.title('Đánh giá mô hình')
st.caption('Kết quả thực nghiệm đã xuất từ notebook · Lambda theo bộ file hiện tại')
try:
    scores,bt,dm,lam=d.scores(),d.backtest(),d.dm(),d.lambdas()
except Exception as exc:
    st.error(str(exc)); st.stop()
t1,t2,t3=st.tabs(['Sai số dự báo','Kiểm định VaR','Diebold–Mariano & Holm'])
with t1:
    a,b=st.columns(2)
    split=a.radio('Tập dữ liệu',['Test','Validation'],horizontal=True)
    metric=b.radio('Thước đo',['MSE','MAE'],horizontal=True)
    view=scores.loc[scores.Set.eq(split)].sort_values(metric)
    if not view.empty:
        st.metric(f'{metric} thấp nhất ({split})',view.iloc[0].Model,help='Xếp hạng theo sai số quan sát, không tự chứng minh khác biệt có ý nghĩa thống kê.')
        fig=px.bar(view,x=metric,y='Model',orientation='h',color='Model',color_discrete_map=ui.COLORS)
        fig.update_layout(showlegend=False,yaxis=dict(autorange='reversed'),xaxis_tickformat='.3e')
        st.plotly_chart(ui.chart_layout(fig,height=420),use_container_width=True)
        st.dataframe(view.style.format({'MSE':'{:.6e}','MAE':'{:.6f}'}),hide_index=True,use_container_width=True)
    st.caption('MSE/MAE được tính trên volatility dạng thập phân; càng thấp càng tốt. Đánh giá VaR là mục tiêu khác.')
with t2:
    confidence=st.radio('Độ tin cậy',[95,99],index=1,horizontal=True)
    alpha=(100-confidence)/100
    view=bt.loc[np.isclose(bt.alpha,alpha)]
    fig=px.bar(view,x='Model',y='Hit_Rate',color='Model',color_discrete_map=ui.COLORS,labels={'Hit_Rate':'Tỷ lệ vi phạm'})
    fig.add_hline(y=alpha,line_color='#F87171',line_dash='dash',annotation_text='Danh nghĩa')
    fig.update_layout(showlegend=False,yaxis_tickformat='.1%')
    st.plotly_chart(ui.chart_layout(fig,height=340),use_container_width=True)
    st.dataframe(view.style.format({'alpha':'{:.0%}','Hit_Rate':'{:.2%}','Expected_Hits':'{:.1f}',**{p:'{:.6g}' for p in ['Binomial_p','Kupiec_p','Independence_p','Conditional_Coverage_p']}},na_rep='—'),hide_index=True,use_container_width=True)
    st.caption('p-value < 0,05: bác bỏ H0; không bác bỏ H0 không có nghĩa chứng minh mô hình đúng.')
    st.page_link('pages/06_Risk_Management.py',label='Phân tích và tính lại kiểm định tại Risk Management',icon='🛡️')
with t3:
    if 'Metric' not in dm.columns:
        st.warning('File DM hiện tại không có cột Metric. Bảng giữ nguyên nội dung đã xuất, không tự gán kiểm định cho MSE hoặc MAE.')
    st.dataframe(dm,hide_index=True,use_container_width=True)
    st.caption('Kết luận phụ thuộc giả thuyết hướng so sánh và p-value hiệu chỉnh Holm trong file nguồn.')
    st.download_button('Tải kết quả DM (CSV)',dm.to_csv(index=False).encode('utf-8-sig'),'dm_results.csv','text/csv')
