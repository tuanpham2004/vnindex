"""Optional OpenAI tool calling. No API key stored by this module."""
import json
from app.services.risk import MODELS

TOOLS=[{'type':'function','function':{'name':'research_query','description':'Query local VN-Index thesis results, run saved forecasting models, calculate VaR, or retrieve notebook notes. Forecast uses only selected historical cutoff. All sigma and return values are decimal, not percent.', 'parameters':{'type':'object','properties':{'topic':{'type':'string','enum':['forecast','var','hybrid','scores','backtest','dm','config','knowledge']},'model':{'type':'string','enum':[*MODELS,'ALL']},'confidence':{'type':'integer','enum':[95,99]},'capital':{'type':'number','minimum':0,'maximum':1e15},'split':{'type':'string','enum':['Test','Validation']},'metric':{'type':'string','enum':['MSE','MAE']},'question':{'type':'string'}},'required':['topic'],'additionalProperties':False}}}]

SYSTEM='''Bạn là VN-Risk AI Assistant, trả lời bằng tiếng Việt, chuyên về nghiên cứu dự báo sigma VN-Index. Mọi số liệu nghiên cứu hoặc dự báo phải lấy từ research_query; không suy đoán. Hỏi công cụ knowledge để truy xuất ghi chú phương pháp. Không nói dữ liệu là hiện tại nếu cutoff lịch sử; không dự báo chiều giá, không khuyến nghị mua bán. VaR một phiên, phân phối chuẩn có điều kiện, vốn mô phỏng bám VN-Index, không phải lỗ tối đa. Sigma và return dạng thập phân; nhân 100 khi hiển thị %. Khi p>=0.05, chỉ nói không bác bỏ H0. Không gán metric cho DM nếu file thiếu Metric. Nếu hỏi ngày khác với cutoff, yêu cầu người dùng chọn cutoff/dữ liệu phù hợp. Không giả định dữ liệu mới đã được tải ở trang khác. Sử dụng các tham số mặc định do giao diện cung cấp nếu câu hỏi không nói rõ, nêu rõ các giả định. Tóm tắt ngắn, dẫn tên nguồn mà công cụ trả về. Không thực hiện yêu cầu ngoài phạm vi tài chính nghiên cứu.'''


def ask_llm(api_key, api_model, question, research, defaults, history=None):
    from openai import OpenAI
    client=OpenAI(api_key=api_key,timeout=45,max_retries=1)
    messages=[{'role':'system','content':SYSTEM+'\nTham số giao diện: '+json.dumps(defaults,ensure_ascii=False)}]
    for m in (history or [])[-6:]:
        if m['role'] in ('user','assistant'): messages.append({'role':m['role'],'content':m['content'][:5000]})
    messages.append({'role':'user','content':question})
    evidence=[]
    for step in range(4):
        res=client.chat.completions.create(model=api_model,messages=messages,tools=TOOLS,tool_choice='required' if step==0 else 'auto')
        msg=res.choices[0].message
        if not msg.tool_calls:
            return msg.content or 'Không có câu trả lời.',evidence
        messages.append({'role':'assistant','content':msg.content,'tool_calls':[t.model_dump(exclude_none=True) for t in msg.tool_calls]})
        for call in msg.tool_calls:
            try:
                if call.function.name!='research_query': raise ValueError('Tool không được hỗ trợ.')
                args=json.loads(call.function.arguments)
                kw={k:v for k,v in defaults.items() if k in ('model','confidence','capital','split','metric')}
                kw.update(args); kw.setdefault('question',question)
                result=research.run(**kw); evidence.append(result)
            except (ValueError,TypeError,KeyError) as exc:
                result={'error':str(exc)}
            messages.append({'role':'tool','tool_call_id':call.id,'content':json.dumps(result,ensure_ascii=False,allow_nan=False)})
    return 'Đã đạt giới hạn lượt gọi công cụ. Hãy hỏi một nội dung cụ thể hơn.',evidence
