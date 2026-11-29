from pathlib import Path
import pandas as pd
import streamlit as st
from app.services.assistant import ResearchTools, route, format_answer
from app.services.risk import MODELS

ROOT=Path(__file__).resolve().parents[1]

@st.cache_resource
def engine():
    from app.services.prediction import PredictionEngine
    return PredictionEngine(ROOT/'models')

@st.cache_data
def base_history():
    from app.services.prediction import normalize_market
    return normalize_market(pd.read_csv(ROOT/'data/market_data.csv'))

@st.cache_data(show_spinner=False)
def run_forecast(history):
    table,mu=engine().forecast(history)
    return table,mu,str(history.index[-1].date())

st.title('Trợ lý VN-Risk AI')
st.caption('Trợ lý nghiên cứu VN-Index · mô hình đã lưu · không huấn luyện lại')
st.info('Chế độ nội bộ không cần API. Chế độ AI tùy chọn gửi câu hỏi và kết quả công cụ tới OpenAI. Không nhập thông tin cá nhân hoặc dữ liệu bí mật.')
mode=st.radio('Chế độ',['Nội bộ (miễn phí)','AI (OpenAI API)'],horizontal=True)
key=''; api_model=''
if mode.startswith('AI'):
    key=st.sidebar.text_input('OpenAI API key',type='password',key='risk_ai_key')
    api_model=st.sidebar.text_input('Tên mô hình API',value='gpt-4.1-mini')
    st.sidebar.caption('API có thể phát sinh phí riêng; cần quyền truy cập mô hình. Không lưu key vào source code.')
    consent=st.sidebar.checkbox('Đồng ý gửi câu hỏi và kết quả công cụ tới OpenAI')
else: consent=False
with st.expander('Thiết lập dữ liệu và tham số mặc định',expanded=True):
    col1,col2,col3=st.columns(3)
    model=col1.selectbox('Mô hình',['ALL',*MODELS],format_func=lambda x:'Tất cả mô hình' if x=='ALL' else x)
    confidence=col2.radio('Độ tin cậy',[95,99],index=1,horizontal=True)
    capital=col3.number_input('Vốn mô phỏng (VND)',min_value=0,max_value=10**15,value=100_000_000,step=10_000_000)
    split=st.radio('Tập đánh giá',['Test','Validation'],horizontal=True)
    metric=st.radio('Thước đo',['MSE','MAE'],horizontal=True)
    try:
        from app.services.prediction import append_new,read_upload
        history=base_history()
        f=st.file_uploader('Bổ sung phiên mới (CSV/XLSX sheet Index)',type=['csv','xlsx'],key='assistant_upload')
        if f is not None: history=append_new(history,read_upload(f))
        cutoff=st.date_input('Dữ liệu đã biết đến hết ngày',value=history.index[-1].date(),min_value=pd.Timestamp('2024-06-13').date(),max_value=history.index[-1].date())
        history=history.loc[:pd.Timestamp(cutoff)]
        actual_cutoff=str(history.index[-1].date())
        st.caption(f'Ngày dữ liệu cuối thực tế: {actual_cutoff}. Dữ liệu upload tại trang này độc lập với T1 Forecast. Hãy bảo đảm đủ các phiên liên tiếp.')
    except Exception as exc:
        st.error(f'Lỗi dữ liệu: {exc}'); st.stop()
research=ResearchTools(ROOT,lambda:run_forecast(history))
defaults=dict(model=model,confidence=confidence,capital=capital,split=split,metric=metric,cutoff=actual_cutoff)
# Reset the chat when mode or data/controls change to avoid mixing results from different cutoffs.
import hashlib
fingerprint=hashlib.sha256(pd.util.hash_pandas_object(history,index=True).values.tobytes()).hexdigest()
context=(mode,model,confidence,capital,split,metric,actual_cutoff,fingerprint,api_model)
if st.session_state.get('risk_chat_context')!=context:
    st.session_state['risk_chat_context']=context
    st.session_state['risk_chat_messages']=[]
messages=st.session_state['risk_chat_messages']
if st.button('Xóa cuộc trò chuyện'):
    messages.clear(); st.rerun()
st.subheader('Hỏi về kết quả nghiên cứu')
examples=['Mô hình nào có MSE tốt nhất trên Test?','Volatility T+1 của GRU-FIAPARCH là bao nhiêu?','VaR 99% của GRU-FIAPARCH với vốn 500 triệu là bao nhiêu?','So sánh backtesting VaR 99% của FIAPARCH và GRU','Residual và Lambda trong Hybrid có ý nghĩa gì?','Kết quả kiểm định Diebold-Mariano và Holm?']
chosen=None
with st.expander('Câu hỏi gợi ý', expanded=not messages):
    for i,q in enumerate(examples):
        if st.button(q,key=f'risk_example_{i}',use_container_width=True): chosen=q
for m in messages:
    with st.chat_message(m['role']):
        st.markdown(m['content'])
        if m.get('evidence'):
            with st.expander('Dữ liệu công cụ đã sử dụng'):
                st.json(m['evidence'])
question=st.chat_input('Nhập câu hỏi về VN-Index, volatility, VaR...') or chosen
if question:
    if len(question)>3000: st.warning('Câu hỏi quá dài. Tối đa 3000 ký tự.'); st.stop()
    if mode.startswith('AI') and (not key or not api_model or not consent):
        st.warning('Nhập API key, tên mô hình và đồng ý gửi dữ liệu trước khi dùng AI.'); st.stop()
    old=[dict(role=m['role'],content=m['content']) for m in messages]
    messages.append({'role':'user','content':question})
    with st.chat_message('user'): st.markdown(question)
    with st.chat_message('assistant'):
        evidence=[]
        try:
            with st.spinner('Đang truy vấn mô hình và dữ liệu...'):
                if mode.startswith('AI'):
                    from app.services.assistant_llm import ask_llm
                    answer,evidence=ask_llm(key,api_model,question,research,defaults,old)
                else:
                    args=route(question,model,confidence,capital,split,metric)
                    if args is None:
                        answer='Chế độ nội bộ chưa hiểu hoặc không hỗ trợ câu hỏi này. Hãy chọn câu mẫu, nhập vốn và mô hình ở phần thiết lập, hoặc sử dụng chế độ AI. Hệ thống không dự báo chiều giá hay mặc định dự báo thị trường hôm nay.'
                    else:
                        result=research.run(**args); evidence=[result]; answer=format_answer(result)
            st.markdown(answer)
            if evidence:
                with st.expander('Dữ liệu công cụ đã sử dụng'): st.json(evidence)
        except Exception as exc:
            # Avoid exposing credentials in upstream exception text.
            answer=f'Không thể xử lý ({type(exc).__name__}). Kiểm tra dữ liệu, thư viện, API key/quota/tên mô hình nếu dùng AI, rồi thử lại.'
            st.error(answer)
        messages.append({'role':'assistant','content':answer,'evidence':evidence})
