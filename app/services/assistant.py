"""VN-Risk assistant: deterministic tools and notebook-derived knowledge."""
import json
import re
import unicodedata
from pathlib import Path
from statistics import NormalDist
import pandas as pd
from app.services.risk import MODELS, load_predictions, compare_models, P_COLS, test_decision


def plain(s):
    return ''.join(c for c in unicodedata.normalize('NFD',s.lower().replace('đ','d')) if unicodedata.category(c)!='Mn')

# Small retrieval corpus, not the full thesis. Sources are zero-based notebook cell indices.
NOTES = [
 ('target','volatility sigma target proxy garman klass gk fiszeder muc tieu', 'Biến mục tiêu là sigma (độ lệch chuẩn), không phải phương sai hay chiều giá. GK mở rộng: v = log(O/C_trước)^2 + 0.5 log(H/L)^2 − (2 ln 2 − 1) log(C/O)^2; sigma_GK = sqrt(max(v,0)). Sigma_target = hệ số Fiszeder × sigma_GK; hệ số là tỷ số RMS lợi suất/RMS sigma_GK trên Train. Đây là proxy, không phải volatility thật quan sát trực tiếp. [Notebook cell 2, 5]'),
 ('features','feature scaler lookback 60 dau vao leakage rsi macd train validation', 'Mỗi tensor đầu vào gồm 60 phiên trước ngày mục tiêu và 8 đặc trưng. StandardScaler fit chỉ trên Train. Target numeric scale là max(mean sigma Train, MIN_SIGMA). Các tập được chia theo thời gian. Những biện pháp này hạn chế leakage; không tự chúng chứng minh toàn bộ nghiên cứu không leakage. [Notebook cell 4, 5, 10]'),
 ('hybrid','hybrid residual phan du lambda gru garch aparch fiaparch hieu chinh', 'Residual = sigma_target − sigma_baseline. GRU học residual đã Z-score theo mean/std Train, sau đó inverse scale. Sigma_hybrid = max(sigma_baseline + lambda × residual dự báo, MIN_SIGMA). Lambda chọn bằng MSE Validation trên lưới 0 đến 1. Lambda được đọc từ file mô hình, không được tối ưu trên Test. [Notebook cell 19–22]'),
 ('econometrics','garch aparch fiaparch d gamma delta beta alpha long memory bat doi xung', 'GARCH mô hình hóa phương sai có điều kiện; APARCH cho phép lũy thừa delta và bất đối xứng gamma. FIAPARCH bổ sung tích phân phân số d để mô tả tính dai dẳng dài hạn. Trong notebook, tham số FIAPARCH được nhập từ ước lượng R. Đầu ra các mô hình được quy đổi về sigma dạng thập phân. [Notebook cell 7–9]'),
 ('var','var value at risk kupiec binomial independence conditional coverage rui ro vi pham', 'VaR ngưỡng log-return = mu + Phi^(-1)(alpha) × sigma; mu là trung bình 60 lợi suất đã biết trước ngày dự báo. Vi phạm khi lợi suất thực tế thấp hơn ngưỡng. Binomial/Kupiec kiểm tra tỷ lệ; Independence kiểm tra tính độc lập; Conditional Coverage kiểm tra cả hai. p < 0.05: bác bỏ H0; p ≥ 0.05: không bác bỏ, không chứng minh H0 đúng. VaR không phải lỗ tối đa; giả định chuẩn có điều kiện. [Notebook cell 15–16, 24]'),
 ('dm','diebold mariano dm holm mse mae kiem dinh so sanh', 'DM một phía so sánh chênh lệch loss tham chiếu trừ loss mô hình được giả định tốt hơn. Notebook cell 26 có Newey-West HAC 5 lag, hiệu chỉnh HLN, h=1 và Holm theo từng metric. Chỉ kết luận theo p-value đã hiệu chỉnh có trong file; không bác bỏ không đồng nghĩa hai mô hình tương đương. [Notebook cell 26]'),
 ('limits','han che du bao gia mua ban thi truong hien tai overfitting', 'Hệ thống dự báo độ lớn biến động, không dự báo hướng tăng/giảm, không đưa tín hiệu mua bán. Dự báo T+1 là phiên liền sau ngày dữ liệu cuối, không mặc định là hôm nay. Kết quả Test lịch sử không bảo đảm hiệu quả tương lai. [Notebook cell 14, 16, 23–24; thiết kế triển khai]'),
]


def retrieve(question):
    words=set(re.findall(r'[a-z0-9]+',plain(question)))
    ranked=sorted(NOTES,key=lambda n:len(words & set(n[1].split())),reverse=True)
    return [n[2] for n in ranked[:3] if words & set(n[1].split())] or [NOTES[-1][2]]


class ResearchTools:
    def __init__(self, root, forecast_loader=None):
        self.root=Path(root)
        self.config=json.loads((self.root/'models/model_config.json').read_text(encoding='utf-8'))
        self.forecast_loader=forecast_loader

    def forecast(self):
        if self.forecast_loader:
            return self.forecast_loader()
        from app.services.prediction import PredictionEngine, normalize_market
        h=normalize_market(pd.read_csv(self.root/'data/market_data.csv'))
        table,mu=PredictionEngine(self.root/'models').forecast(h)
        return table,mu,str(h.index[-1].date())

    def run(self, topic, model='ALL', confidence=99, capital=100000000, split='Test', metric='MSE', question=''):
        if model not in (*MODELS,'ALL') or confidence not in (95,99) or split not in ('Test','Validation') or metric not in ('MSE','MAE'):
            raise ValueError('Tham số không hợp lệ.')
        capital=float(capital)
        if not 0 <= capital <= 1e15:
            raise ValueError('Vốn phải từ 0 đến 10^15 VND.')
        if topic=='knowledge':
            return {'topic':topic,'notes':retrieve(question),'source':'Ghi chú truy xuất từ notebook, không phải toàn văn khóa luận.'}
        if topic=='scores':
            df=pd.read_csv(self.root/'results/model_scores.csv'); df=df[df.Set==split].sort_values(metric)
            if model!='ALL': df=df[df.Model==model]
            return {'topic':topic,'split':split,'metric':metric,'rows':records(df),'source':'results/model_scores.csv'}
        if topic=='backtest':
            df=load_predictions(self.root/'results/test_predictions.csv')
            result=compare_models(df,1-confidence/100,self.config['min_sigma'])
            if model!='ALL': result=result[result.Model==model]
            for p in P_COLS: result[p+'_Decision']=result[p].map(test_decision)
            return {'topic':topic,'confidence':confidence,'period':[str(df.Date.min().date()),str(df.Date.max().date())], 'rows':records(result),'source':'app/services/risk.py + results/test_predictions.csv (tính lại)'}
        if topic=='dm':
            df=pd.read_csv(self.root/'results/dm_results.csv')
            if 'Metric' in df: df=df[df.Metric==metric]
            if model!='ALL': df=df[(df.Reference==model)|(df.Better_Model==model)]
            return {'topic':topic,'rows':records(df),'note':('File không có cột Metric; không xác định được MSE hay MAE từ file này.' if 'Metric' not in df else f'Metric: {metric}'),'source':'results/dm_results.csv'}
        if topic=='config':
            df=pd.read_csv(self.root/'models/lambda_params.csv')
            return {'topic':topic,'config':self.config,'lambdas':records(df[['Hybrid','Lambda']]),'source':'models/model_config.json + lambda_params.csv'}
        if topic in ('forecast','var','hybrid'):
            import math
            table,mu,cutoff=self.forecast()
            if model!='ALL': table=table[table.Model==model].copy()
            if topic=='hybrid': table=table[table.Model.str.startswith('GRU-')].copy()
            if topic=='var':
                table=table.copy(); table['VaR_Threshold']=mu+NormalDist().inv_cdf(1-confidence/100)*table.Sigma
                table['VaR_VND']=table.VaR_Threshold.map(lambda q:capital*max(0,-math.expm1(q)))
            return {'topic':topic,'cutoff':cutoff,'mu':mu,'confidence':confidence,'capital':capital,'rows':records(table),'source':'app/services/prediction.py + models/ + data/market_data.csv hoặc dữ liệu bổ sung','note':'Dự báo phiên ngay sau cutoff; không dự báo chiều giá. VaR một phiên, giả định chuẩn, khoản đầu tư mô phỏng bám VN-Index.'}
        raise ValueError('Chức năng không hỗ trợ.')


def records(df):
    return json.loads(df.to_json(orient='records',double_precision=15))


def route(question, model='ALL',confidence=99,capital=100000000,split='Test',metric='MSE'):
    q=plain(question).replace('–','-').replace('—','-')
    # Match longer names first; do not treat GRU-FIAPARCH as GRU + FIAPARCH.
    found=re.findall(r'(?<![a-z0-9])(?:gru\s*-\s*fiaparch|gru\s*-\s*aparch|gru\s*-\s*garch|fiaparch|aparch|garch|lstm|gru)(?![a-z0-9])',q)
    names=list(dict.fromkeys(re.sub(r'\s+','',x).upper() for x in found))
    if names: model=names[0] if len(names)==1 else 'ALL'
    if re.search(r'95\s*%?',q): confidence=95
    if re.search(r'99\s*%?',q): confidence=99
    money=re.search(r'(?<!\d)(\d+(?:[.,]\d+)?)\s*(ty|trieu|nghin|ngan)\b',q)
    if money: capital=float(money[1].replace(',','.'))*{'ty':1e9,'trieu':1e6,'nghin':1e3,'ngan':1e3}[money[2]]
    if 'validation' in q: split='Validation'
    if 'mae' in q: metric='MAE'
    # Never imply a current/live or dated forecast the selected data do not support.
    if any(x in q for x in ['mua hay','nen mua','nen ban','gia se tang','gia se giam','hom nay','hien tai','ngay mai','tuan toi','thang toi']) or re.search(r'\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}/\d{4}\b',q):
        return None
    if any(x in q for x in ['diebold','holm','kiem dinh dm','dm test']): topic='dm'
    elif any(x in q for x in ['backtest','vi pham','kupiec','binomial','independence','conditional coverage']) or ('var' in q and any(x in q for x in ['so sanh','tot hon','tai sao','phu hop','tot nhat'])): topic='backtest'
    elif 'var' in q and any(x in q for x in ['bao nhieu','tinh','von','dau tu','t+1','phien tiep','99','95']):
        # If question contains another numeric amount syntax, require sidebar input instead of silently guessing.
        if not money and re.search(r'\d[\d., ]*\s*(?:vnd|dong|vốn)',q): return None
        topic='var'
    elif any(x in q for x in ['mse','mae','tot nhat','chinh xac nhat','xep hang','diem so']): topic='scores'
    elif 'lambda' in q and any(x in q for x in ['bao nhieu','bang may','gia tri']): topic='config'
    elif any(x in q for x in ['hieu chinh','residual','phan du']) and any(x in q for x in ['bao nhieu','t+1','phien tiep']): topic='hybrid'
    elif any(x in q for x in ['t+1','phien tiep','du bao bao nhieu']) or ('volatility' in q and 'bao nhieu' in q): topic='forecast'
    elif any(set(re.findall(r'[a-z0-9]+',q)) & set(n[1].split()) for n in NOTES): topic='knowledge'
    else: return None
    return dict(topic=topic,model=model,confidence=confidence,capital=capital,split=split,metric=metric,question=question)


def fmt_pct(v): return '—' if v is None else f'{v:.4%}'


def format_answer(d):
    topic=d['topic']; rows=d.get('rows',[])
    lines=[]
    if topic=='knowledge': lines=d['notes']
    elif topic=='config':
        lines=['Lookback: '+str(d['config']['lookback'])+' phiên; '+str(len(d['config']['features']))+' đặc trưng.']+[f"- {r['Hybrid']}: λ = {r['Lambda']:.2f}" for r in d['lambdas']]
    elif topic=='scores':
        if rows: lines=[f"Tập {d['split']}, xếp theo {d['metric']} tăng dần (N={rows[0]['N']}). Mô hình đứng đầu trong phạm vi hiển thị: **{rows[0]['Model']}**."]+[f"- {r['Model']}: MSE={r['MSE']:.8g}; MAE={r['MAE']:.8g}" for r in rows]
        lines+=['Sai số thấp hơn không tự chứng minh khác biệt có ý nghĩa thống kê hay VaR tốt hơn.']
    elif topic=='backtest':
        lines=[f"VaR {d['confidence']}% trên Test {d['period'][0]}–{d['period'][1]}."]
        for r in rows:
            tests='; '.join(f"{p}: {r[p]:.6g} ({r[p+'_Decision']})" if r[p] is not None else f"{p}: không đủ điều kiện" for p in P_COLS)
            lines.append(f"- **{r['Model']}**: {r['Hits']}/{r['N']} vi phạm (kỳ vọng {r['Expected_Hits']:.1f}); {tests}.")
        lines+=['Không bác bỏ H0 không đồng nghĩa mô hình chắc chắn đúng.']
    elif topic=='dm':
        lines=[d['note']]+[f"- {r['Better_Model']} so với {r['Reference']}: DM={r['DM']:.4f}; Holm p={r['P_Holm']:.6g}; {'bác bỏ H0' if r['Significant'] else 'không bác bỏ H0'} (5%)." for r in rows]
    else:
        lines=[f"Dự báo phiên giao dịch liền sau **{d['cutoff']}**; mu = {fmt_pct(d['mu'])}."]
        if topic=='var': lines.append(f"VaR {d['confidence']}%, vốn mô phỏng {d['capital']:,.0f} VND.")
        for r in rows:
            line=f"- **{r['Model']}**: sigma={fmt_pct(r['Sigma'])}"
            if topic=='var': line+=f"; ngưỡng log-return={fmt_pct(r['VaR_Threshold'])}; VaR={r['VaR_VND']:,.0f} VND"
            if topic=='hybrid': line+=f"; baseline={fmt_pct(r['Baseline'])}; residual={fmt_pct(r['Residual'])} (điểm %); λ={r['Lambda']:.2f}"
            lines.append(line)
        lines.append(d['note']+' VaR không phải lỗ tối đa.')
    if not rows and topic in ('scores','dm','hybrid','backtest'): lines.append('Không có bản ghi phù hợp.')
    return '\n\n'.join(lines)+f"\n\n_Nguồn: {d['source']}_"
