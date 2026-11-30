# VN-Risk AI

[English](README.md) · **Tiếng Việt**

### Web demo: **https://tuanpham2004.github.io/vnindex**

Demo đồ án tốt nghiệp Fintech: **dự báo độ biến động (sigma) phiên kế tiếp của VN-Index** bằng 8 mô hình và dùng dự báo đó để tính **Value at Risk (VaR) một phiên**. Mọi con số trên web đều lấy từ mô hình và kết quả đã lưu của luận văn; ứng dụng không huấn luyện lại.

Giao diện tiếng Việt. Dữ liệu gồm bộ nghiên cứu 04/01/2010 – 31/12/2025, cộng các phiên mới được bổ sung tự động mỗi ngày giao dịch.

![Dashboard Dự báo T+1](docs/screenshots/04_forecast.png)

---

## Mục lục

1. [Web làm được gì](#web-làm-được-gì)
   - [Trang Dự báo lịch sử và Quản trị rủi ro: tập Test và sau Test](#trang-dự-báo-lịch-sử-và-quản-trị-rủi-ro-tập-test-và-sau-test)
   - [Ảnh chụp màn hình](#ảnh-chụp-màn-hình)
2. [Phương pháp](#phương-pháp)
3. [Huấn luyện (notebook luận văn)](#huấn-luyện-notebook-luận-văn)
4. [Kết quả chính](#kết-quả-chính)
5. [Kiến trúc](#kiến-trúc)
6. [Chu kỳ cập nhật dữ liệu](#chu-kỳ-cập-nhật-dữ-liệu)
7. [Pipeline và lịch chạy](#pipeline-và-lịch-chạy)
8. [MLOps: giữ số liệu luận văn luôn đúng](#mlops-giữ-số-liệu-luận-văn-luôn-đúng)
9. [Trợ lý AI (Beta)](#trợ-lý-ai-beta)
10. [Chạy trên máy](#chạy-trên-máy)
11. [Thiết lập repo (chủ repo, làm một lần)](#thiết-lập-repo-chủ-repo-làm-một-lần)
12. [Cấu trúc dự án](#cấu-trúc-dự-án)
13. [Hạn chế và lưu ý](#hạn-chế-và-lưu-ý)
14. [Tài nguyên bên thứ ba](#tài-nguyên-bên-thứ-ba)

---

## Web làm được gì

| Trang | Nội dung |
|---|---|
| **Tổng quan** | KPI chính, VN-Index 12 tháng gần nhất, các kết quả chính của luận văn |
| **Thị trường** | Giá VN-Index, khối lượng, lợi suất log và volatility proxy. Bốn biểu đồ đồng bộ con trỏ và khung thời gian |
| **Phương pháp** | Quy trình có hiệu ứng chuyển động. **"Hành trình của một phiên"** chạy một phiên Test thật từ đầu đến cuối: nến → biến mục tiêu Garman–Klass → cửa sổ đặc trưng 60×8 → mô hình → so với thực tế → VaR và vi phạm. Bước huấn luyện được ghi rõ là sơ đồ minh hoạ ([cách huấn luyện](#huấn-luyện-notebook-luận-văn)) |
| **Dự báo T+1** | Dashboard liên kết cho phiên kế tiếp: so sánh 8 mô hình, dự báo tại 60 ngày cutoff gần nhất, phân rã Hybrid, mô phỏng VaR, bảng chi tiết. Chọn một mô hình thì mọi khung cùng làm nổi bật mô hình đó; bấm một ngày thì cả trang chuyển về cutoff đó; khung nào cũng phóng to được |
| **Dự báo lịch sử** | Dự báo một phiên trước so với `Sigma_Target` từ đầu tập Test đến phiên mới nhất (tập Test của luận văn và các phiên sau đó), kèm MSE/MAE theo cửa sổ và các nút Toàn bộ / Tập Test / Sau Test. Mặc định mở 3 tháng gần nhất |
| **Quản trị rủi ro** | VaR 95%/99% kèm vi phạm, kiểm định Binomial/Kupiec/Christoffersen, mô phỏng một phiên (Lãi/Lỗ theo màu), xuất CSV, phân rã Hybrid. Giai đoạn backtest: Toàn bộ (mặc định), Tập Test (kết quả luận văn) hoặc Sau Test |
| **Đánh giá mô hình** | MSE/MAE (Validation, Test), backtest VaR đã lưu, kiểm định Diebold–Mariano một phía có hiệu chỉnh Holm |
| **Trợ lý AI** `BETA` | Hỏi đáp tiếng Việt. Chế độ nội bộ cho kết quả cố định; chế độ AI (Beta) diễn giải cùng các số liệu đó bằng ngôn ngữ tự nhiên ([chi tiết](#trợ-lý-ai-beta)) |

Biểu đồ chuỗi thời gian tương tác giống TradingView:
- cuộn để zoom, kéo để di chuyển, kéo trục giá để giãn dọc, nhấp đúp để đặt lại;
- nút khung thời gian (1T / 3T / 6T / 1N / Tất cả), chú giải cập nhật theo con trỏ;
- rê chuột lên một mục chú giải để làm nổi bật chuỗi đó, bấm để ẩn/hiện;
- tải ảnh PNG.

Màu thể hiện nhóm mô hình (kinh tế lượng = xanh thép, học sâu = xanh rêu, hybrid = cam đất). Trong cùng một nhóm, các mô hình được phân biệt bằng kiểu nét.

### Trang Dự báo lịch sử và Quản trị rủi ro: tập Test và sau Test

Ý tưởng cốt lõi: **mô hình T+1 tính ra sigma, rồi sigma được đưa vào công thức VaR để ra ngưỡng.** Hai trang này áp dụng đúng quy trình đó cho mọi phiên đã qua, từ đầu tập Test đến phiên mới nhất, nên mỗi điểm là một dự báo ngoài mẫu thật. Dự báo chỉ dùng thông tin đến phiên liền trước, rồi được so với kết quả thực tế của phiên.

| Giai đoạn | Phiên | Số liệu lấy từ đâu |
|---|---|---|
| **Tập Test** (luận văn) | 14/06/2024 – 31/12/2025, 390 phiên | `results/test_predictions.csv`, giữ nguyên. Đây là kết quả của luận văn |
| **Sau Test** | 05/01/2026 – phiên mới nhất (tăng thêm mỗi ngày giao dịch) | Tính lúc build cho từng phiên trong `data/updates/`:<ul><li>sigma từ bộ mô hình đã lưu (`PredictionEngine.replay`, không huấn luyện lại);</li><li>`Actual_Return` = lợi suất log của phiên;</li><li>`Sigma_Target` = k · sigma_GK;</li><li>`rolling_mean` (μ) = trung bình 60 lợi suất trước đó.</li></ul>Mọi cột được tính đúng như các dòng Test đã lưu. μ cũng chính là μ mà trang T+1 dùng |

Cách dùng:
- **Dự báo lịch sử**:
  - Nút **Cửa sổ** chọn khoảng xem: *Toàn bộ* (đầu Test → mới nhất), *Tập Test*, *Sau Test*, *6 tháng cuối*, *3 tháng cuối*. Cũng có thể tự nhập ngày.
  - Bảng MSE/MAE tính theo cửa sổ đang chọn.
  - Mũi tên "Sau Test" trên biểu đồ đánh dấu phiên đầu tiên ngoài tập Test.
- **Quản trị rủi ro**:
  - Nút **Giai đoạn backtest** chọn giai đoạn: *Toàn bộ* (mặc định), *Tập Test* hoặc *Sau Test*. *Tập Test* cho đúng kết quả luận văn; dùng chế độ này khi trích dẫn.
  - Số vi phạm, kiểm định Kupiec / Christoffersen, bảng so sánh 8 mô hình và file CSV đều tính theo giai đoạn đang chọn.
  - Tab Hybrid chọn được mọi phiên.
  - Bấm một ngày trên biểu đồ VaR để xem mô phỏng Lãi/Lỗ của phiên đó.
  - Zoom chỉ đổi vùng hiển thị, không đổi kết quả kiểm định.
- **Các trang không đổi:** *Đánh giá mô hình*, hành trình phiên ở *Phương pháp* và trợ lý vẫn dùng tập Test của luận văn.
- **Phiên kế tiếp:** VaR cho phiên kế tiếp (chưa giao dịch) nằm ở trang **Dự báo T+1**.

API: `GET /api/historical` trả thêm `test_start`, `test_end`, `live_start`, `data_end`, `test_sessions`, `live_sessions`. `GET /api/risk` và `GET /api/risk/export` nhận `period=all|test|live` (mặc định `all`).

### Ảnh chụp màn hình

<details>
<summary>Cả 8 trang (bấm để mở)</summary>

| | |
|---|---|
| ![Tổng quan](docs/screenshots/01_overview.png) | ![Thị trường](docs/screenshots/02_market.png) |
| ![Phương pháp](docs/screenshots/03_methodology.png) | ![Dự báo T+1](docs/screenshots/04_forecast.png) |
| ![Dự báo lịch sử](docs/screenshots/05_historical.png) | ![Quản trị rủi ro](docs/screenshots/06_risk.png) |
| ![Đánh giá mô hình](docs/screenshots/07_evaluation.png) | ![Trợ lý AI](docs/screenshots/08_assistant.png) |

</details>

Chụp lại bằng `scripts/screenshots.py` (xem [Chạy trên máy](#chạy-trên-máy)).

## Phương pháp

| Hạng mục | Giá trị |
|---|---|
| Dữ liệu | OHLCV hằng ngày của VN-Index, 04/01/2010 – 31/12/2025 (3.992 phiên), cộng phiên mới (xem [cập nhật](#chu-kỳ-cập-nhật-dữ-liệu)) |
| Biến mục tiêu | `sigma_target = k · sigma_GK`: Garman–Klass mở rộng, hệ số Fiszeder `k` ước lượng trên Train. Đây là proxy, không phải volatility quan sát trực tiếp |
| Đầu vào (mô hình học sâu) | Cửa sổ 60 phiên × 8 đặc trưng (`abs_r`, `EMA20_Distance`, `Hist`, `DLog_volume`, `RSI14`, `StochK14`, `BB_PctB20`, `BB_Width20`), StandardScaler fit trên Train |
| Mô hình | GARCH, APARCH, FIAPARCH · LSTM, GRU · GRU-GARCH, GRU-APARCH, GRU-FIAPARCH |
| Hybrid | `sigma = max(sigma_baseline + λ · residual_GRU, sigma_min)`, λ chọn trên Validation (λ = 1 cho cả ba) |
| VaR | `q = μ + Φ⁻¹(α) · σ̂` (μ = trung bình 60 lợi suất log gần nhất); `VaR = V · max(0, −(e^q − 1))` |
| Chia dữ liệu | Train 25/05/2010 – 16/11/2022 (3.119) · Validation – 13/06/2024 (390) · Test – 31/12/2025 (390). Theo thời gian, không xáo trộn |

## Huấn luyện (notebook luận văn)

![Hành trình của một phiên: hiệu ứng ở trang Phương pháp](docs/screenshots/methodology_journey.gif)

*Trình phát "Hành trình của một phiên" ở trang Phương pháp, phiên 31/12/2025: dữ liệu phiên → cửa sổ đặc trưng → huấn luyện (minh hoạ) → suy luận 8 mô hình → so với thực tế → VaR.*

Việc huấn luyện được làm **một lần**, trong notebook nghiên cứu `Volatility_Final.ipynb` (TensorFlow/Keras, seed 42). Notebook không nằm trong repo này, và ứng dụng không bao giờ huấn luyện. Web chỉ nạp các kết quả đã lưu trong `models/`. Keras 3 chạy backend torch tái tạo đúng 390 dự báo Test với sai số ≤ 1e-7 (xem [MLOps](#mlops-giữ-số-liệu-luận-văn-luôn-đúng)).

| # | Bước | Chi tiết |
|---|---|---|
| 1 | Mẫu dữ liệu | Mỗi mẫu là 60 phiên **trước** phiên mục tiêu × 8 đặc trưng; đặc trưng được lùi một phiên. Nhãn là `sigma_target` của phiên đó. Phiên chưa đủ cửa sổ (giai đoạn khởi tạo chỉ báo) bị loại |
| 2 | Chia tập | Theo thời gian 80 % / 10 % / 10 %, không xáo trộn: Train 3.119 (25/05/2010 – 16/11/2022), Validation 390 (17/11/2022 – 13/06/2024), Test 390 (14/06/2024 – 31/12/2025) |
| 3 | Thang biến mục tiêu | Hệ số Fiszeder `k = √mean(r²) / √mean(sigma_GK²)` trên Train = **1,119741**, nên `sigma_target = k · sigma_GK` |
| 4 | GARCH(1,1), APARCH(1,1,1) | Thư viện `arch`: trung bình hằng số, sai số chuẩn, MLE trên lợi suất Train (đơn vị %), tối đa 600 vòng lặp, bắt buộc hội tụ. Sau đó cố định tham số và chạy trên toàn chuỗi để ra sigma một bước trước |
| 5 | FIAPARCH(1,d,1) | Tự viết Gaussian MLE cho (ω, β, φ, d, γ, δ), 252 lag khi ước lượng, 2 điểm xuất phát (cả hai hội tụ về cùng một giá trị loss). Miền tham số: d ∈ [0,05; 0,90], δ ∈ [0,8; 3], γ ∈ [−0,8; 0,8]. Khi triển khai giữ số lag hữu hạn đã lưu (3.991) |
| 6 | Chuẩn hoá | `StandardScaler` fit trên các cửa sổ đặc trưng của Train. Nhãn của mô hình học sâu được chia cho sigma trung bình trên Train (0,010036) |
| 7 | LSTM, GRU | Kiến trúc: `Input(60, 8) → LSTM/GRU(64, dropout 0,2) → Dense(32, ReLU) → Dropout(0,2) → Dense(1)`. Huấn luyện: Adam (lr 1e-3), loss MSE, batch 32, tối đa 50 epoch, không xáo trộn, EarlyStopping (val_loss, patience 10, khôi phục trọng số tốt nhất), ReduceLROnPlateau (×0,5, patience 3, min 1e-5). Epoch tốt nhất: LSTM 28, GRU 19 |
| 8 | GRU dự báo phần dư (Hybrid) | Phần dư = `sigma_target − sigma_baseline` (GARCH, APARCH hoặc FIAPARCH), chuẩn hoá z-score bằng trung bình và độ lệch chuẩn của Train. Huấn luyện cùng kiến trúc GRU trên phần dư này, EarlyStopping patience 10; epoch tốt nhất là 3 cho cả ba |
| 9 | λ (Validation) | Lưới 0 → 1, bước 0,02 (51 giá trị). Với mỗi hybrid, chọn λ cho MSE Validation nhỏ nhất của `max(sigma_baseline + λ · residual, sigma_min)`. Kết quả: **λ = 1** cho cả ba. MSE Validation 1,46–1,49e-05, so với 1,87–3,06e-05 khi chỉ dùng baseline |
| 10 | Test | Mọi thứ ở trên được khoá lại. MSE/MAE, backtest VaR và kiểm định DM chỉ tính một lần trên 390 phiên Test ([Kết quả chính](#kết-quả-chính)) |

Các artifact đã lưu mà ứng dụng dùng:

| File | Bước |
|---|---|
| `models/model_config.json` | đặc trưng, lookback, `k`, thang nhãn, `min_sigma`, mốc chia tập, số lag FIAPARCH (2–6) |
| `models/econometric_params.csv` | tham số GARCH / APARCH / FIAPARCH (4–5) |
| `models/feature_scaler.pkl` | StandardScaler (6) |
| `models/LSTM.keras`, `models/GRU.keras` | mô hình học sâu (7) |
| `models/GRU_GARCH.keras`, `GRU_APARCH.keras`, `GRU_FIAPARCH.keras`, `models/residual_params.csv` | GRU dự báo phần dư và trung bình/độ lệch chuẩn Train (8) |
| `models/lambda_params.csv` | λ và MSE Validation (9) |
| `results/*.csv` | dự báo Test, sai số, backtest VaR, kiểm định DM (10) |

<details>
<summary>6 bước của hiệu ứng, từng bước một</summary>

| | |
|---|---|
| ![1 · Dữ liệu phiên](docs/screenshots/journey_1.png) | ![2 · Cửa sổ đặc trưng](docs/screenshots/journey_2.png) |
| ![3 · Huấn luyện (minh hoạ)](docs/screenshots/journey_3.png) | ![4 · Suy luận 8 mô hình](docs/screenshots/journey_4.png) |
| ![5 · So với thực tế](docs/screenshots/journey_5.png) | ![6 · VaR và backtest](docs/screenshots/journey_6.png) |

1. **Dữ liệu phiên**: nến OHLC và giá đóng cửa phiên trước → phương sai Garman–Klass → `sigma_target`.
2. **Cửa sổ đặc trưng**: cửa sổ 60 × 8, tô màu theo độ lệch so với trung bình Train.
3. **Huấn luyện (minh hoạ)**: Train → Validation (chọn λ) → Test, kèm λ đã lưu.
4. **Suy luận 8 mô hình**: ba nhóm mô hình; hybrid = baseline + λ × phần dư.
5. **So với thực tế**: 8 dự báo đặt cạnh `sigma_target` thực tế.
6. **VaR và backtest**: ngưỡng VaR 95 % / 99 % và phiên đó có vi phạm hay không.

![Quy trình ở trang Phương pháp](docs/screenshots/methodology_pipeline.png)

</details>

## Kết quả chính

Tập Test của luận văn, 390 phiên; đọc từ `results/`. Ở trang Quản trị rủi ro, chọn **Tập Test** để xem đúng các số này. *Toàn bộ* và *Sau Test* có thêm các phiên sau Test ([chi tiết](#trang-dự-báo-lịch-sử-và-quản-trị-rủi-ro-tập-test-và-sau-test)).

| Mô hình | MSE | MAE | Vi phạm VaR 99% (kỳ vọng 3,9) | Vi phạm VaR 95% (kỳ vọng 19,5) |
|---|---|---|---|---|
| GRU | 2,732e-05 | 0,00337 | 13 | 28 |
| LSTM | 2,815e-05 | 0,00341 | 13 | 28 |
| GRU-FIAPARCH | 2,928e-05 | 0,00361 | 13 | 27 |
| GRU-APARCH | 2,970e-05 | 0,00369 | 13 | 25 |
| GRU-GARCH | 3,063e-05 | 0,00373 | 14 | 26 |
| APARCH | 3,505e-05 | 0,00429 | 9 | 21 |
| GARCH | 3,827e-05 | 0,00448 | 9 | 20 |
| FIAPARCH | 4,083e-05 | 0,00517 | 6 | 16 |

- **Diebold–Mariano (Holm, 5%)**: cả 3 mô hình hybrid đều tốt hơn baseline kinh tế lượng tương ứng. Khác biệt giữa GRU và từng hybrid không có ý nghĩa thống kê.
- **VaR 99%**: FIAPARCH gần tỷ lệ danh nghĩa 1% nhất và là mô hình duy nhất có kiểm định Kupiec không bác bỏ H0. Ở mức 95%, Kupiec không bác bỏ H0 với mọi mô hình.

## Kiến trúc

```
                         ┌───────────────────────── Repo GitHub ─────────────────────────────┐
                         │ data/ models/ results/ (artifact luận văn, cố định) · app/ · scripts/ │
                         └───────────────┬───────────────────────────────┬────────────────────┘
                                         │ GitHub Actions                │
   16:45 thứ 2–6 ──► Update prices ──────┤ (lấy giá · kiểm tra · commit) │ push lên main
   nút trên web ─┐                       ▼                               ▼
                 │                   Site: chạy code luận văn ─► tính sẵn JSON ─► kiểm tra đối chiếu ─► GitHub Pages
                 │                                                                                      │
   Trình duyệt ◄─┴──── Cloudflare Worker (giữ token GitHub; Workers AI cho trợ lý Beta) ◄──────────── web tĩnh
```

- **Web công khai:** file tĩnh trên GitHub Pages; không có server chạy khi người dùng truy cập. Mọi kết quả được tính trước trong GitHub Actions bằng chính code Python của bản đầy đủ (`app/services/`) rồi lưu thành JSON. Trình duyệt chỉ lọc dữ liệu, nhân số tiền theo vốn và áp công thức VaR.
- **Bản đầy đủ (chạy trên máy / Docker):** FastAPI dùng cùng bộ template, có thêm upload CSV và chế độ OpenAI. `scripts/build_static.py` dựng web tĩnh bằng cách gọi API của chính bản này, nên hai phiên bản dùng chung một mã nguồn.
- **Cloudflare Worker** (`worker/`, gói miễn phí) là "backend" duy nhất của web tĩnh, làm hai việc:
  - chuyển yêu cầu của nút "Cập nhật giá mới nhất" tới GitHub (giữ token bí mật, tối đa 1 lần mỗi 5 phút);
  - trả lời câu hỏi của trợ lý AI Beta bằng Workers AI.

## Chu kỳ cập nhật dữ liệu

| Khi nào | Diễn ra gì | Hiện trên web |
|---|---|---|
| **16:45 thứ 2–6** (giờ Việt Nam, theo lịch) | `Update prices` lấy giá ngày của VNINDEX từ endpoint công khai của VNDirect và đối chiếu giá đóng cửa ở các phiên trùng với dữ liệu đã lưu. Sau đó quy đổi theo quy ước của dữ liệu gốc, kiểm tra bằng chính `normalize_market` / `append_new` của luận văn, chạy thử dự báo, rồi commit `data/updates/vnindex_updates.csv` | khoảng 5–8 phút sau |
| Nút **"Cập nhật giá mới nhất"** (trang *Dự báo T+1*) | Cùng workflow trên, chạy ngay qua Worker. Trang hiện tiến trình và tự tải dữ liệu mới khi bản dựng mới đã lên. Không có phiên mới thì báo luôn | khoảng 1 phút (không có dữ liệu mới) / 5–8 phút (có dữ liệu mới) |
| Cuối tuần, ngày lễ | Không có phiên mới, không thay đổi gì | — |
| Trước 15:30 | Bỏ qua phiên đang giao dịch dở trong ngày | — |

Lưu ý:
- `data/market_data.csv` không bao giờ bị sửa. Phiên mới chỉ nằm trong `data/updates/` và được ghép vào khi nạp dữ liệu.
- Dữ liệu VNDirect được quy đổi theo quy ước của dữ liệu nghiên cứu:
  - Open = giá đóng cửa phiên trước;
  - High/Low được mở rộng để bao giá đóng cửa phiên trước;
  - Volume làm tròn đến 10.000.

  Trên phần dữ liệu trùng năm 2025, cách quy đổi này khớp tuyệt đối Close và Open, khớp High/Low ở 95–99% số ngày. Thay bằng dữ liệu VNDirect đã quy đổi làm sigma T+1 lệch dưới 0,04% (tương đối).
- Nếu nguồn đổi định dạng hoặc lệch với dữ liệu đã lưu, workflow báo lỗi và web giữ nguyên dữ liệu tốt gần nhất.
- Lịch chạy có thể trễ 5–15 phút vào giờ cao điểm. GitHub tạm dừng lịch nếu repo không có hoạt động trong 60 ngày; các commit dữ liệu hằng ngày giúp tránh điều này.

## Pipeline và lịch chạy

Toàn bộ hệ thống chạy bằng bốn workflow GitHub Actions. Không cần server hay máy chạy cron; thành phần duy nhất luôn hoạt động là Cloudflare Worker, và nó chỉ làm nhiệm vụ chuyển tiếp yêu cầu.

### Tổng quan

```mermaid
flowchart LR
  S([Lịch<br/>16:45 thứ 2–6]) --> U
  B([Nút trên web<br/>qua Worker]) --> U
  M([Chạy tay]) --> U
  U[Update prices] -- có phiên mới --> C1[(commit<br/>data/updates)]
  C1 --> SITE
  C1 --> DEP
  P([Push lên main]) --> CI[CI]
  P --> SITE[Site]
  CI -- thành công --> DEP[Deploy]
  SITE --> PAGES[(GitHub Pages)]
  SITE --> WK[(Cloudflare Worker)]
  DEP --> GHCR[(Image GHCR)]
```

### Lịch và trigger

| Workflow | Theo lịch | Trigger khác | Concurrency | Timeout |
|---|---|---|---|---|
| **Update prices** (`update-prices.yml`) | `cron: "45 9 * * 1-5"` = **16:45 giờ Việt Nam (UTC+7), thứ 2–6** | Nút trên web (qua Worker), tab Actions, `gh workflow run` | nhóm `update-prices`, lượt đang chạy không bị huỷ; chỉ giữ lượt chờ mới nhất | 20 phút |
| **Site** (`site.yml`) | — | push lên `main`; được *Update prices* gọi khi có dữ liệu mới; chạy tay | nhóm `pages`, lượt đang chạy không bị huỷ; chỉ giữ lượt chờ mới nhất | 40 phút (job build) |
| **CI** (`ci.yml`) | — | push lên `main`, pull request, chạy tay | — | 30 phút |
| **Deploy** (`deploy.yml`) | — | sau khi *CI* thành công trên `main`; được *Update prices* gọi; chạy tay | — | mặc định |

Lưu ý về lịch chạy:
- Cron của GitHub tính theo giờ UTC. `45 9` UTC là 16:45 ở Việt Nam, sau giờ đóng cửa 15:00, nên dữ liệu phiên trong ngày đã chốt.
- Lượt chạy theo lịch có thể trễ 5–15 phút khi GitHub quá tải.
- GitHub tạm dừng workflow theo lịch sau 60 ngày repo không có hoạt động. Các commit dữ liệu hằng ngày giữ repo luôn hoạt động; nếu lịch bị dừng, bật lại trong tab Actions.
- Commit đẩy lên bằng `GITHUB_TOKEN` có sẵn không tự kích hoạt workflow khác. Vì vậy *Update prices* gọi trực tiếp *Site* và *Deploy* bằng `gh workflow run`.

### Pipeline 1: Update prices (nạp dữ liệu)

| Bước | Làm gì | Dừng / lỗi khi |
|---|---|---|
| 1. Checkout, cài Python 3.13 | Cache pip theo `requirements.txt` | — |
| 2. Cài thư viện | Bản CPU của torch 2.15.0, rồi `requirements.txt` | lỗi cài đặt |
| 3. Lấy và kiểm tra (`scripts/update_prices.py`) | Lấy giá ngày của VNINDEX từ VNDirect, từ 14 ngày trước phiên đã lưu cuối cùng đến hôm nay. Bỏ phiên trong ngày nếu trước 15:30. Sau đó:<ul><li>đối chiếu giá đóng cửa ở các phiên trùng với dữ liệu đã lưu;</li><li>quy đổi phiên mới theo quy ước của dữ liệu gốc;</li><li>kiểm tra bằng `normalize_market` / `append_new`;</li><li>chạy thử 8 mô hình một lần.</li></ul>Ghi ra các output `changed`, `added`, `end` | không kết nối được nguồn hoặc nguồn từ chối; giá đóng cửa không khớp; phiên không hợp lệ; dự báo không hữu hạn. Khi đó không ghi gì |
| 4. Commit dữ liệu | Commit `data/updates/vnindex_updates.csv` dưới tên `github-actions[bot]` | chỉ chạy khi `changed == true` |
| 5. Dựng lại web | `gh workflow run site.yml` và `gh workflow run deploy.yml` | chỉ chạy khi `changed == true` |
| 6. Tóm tắt | Ghi số phiên mới và ngày dữ liệu cuối vào run summary | — |

Quyền: `contents: write` (để commit), `actions: write` (để gọi workflow khác). Chỉ dùng token có sẵn của GitHub Actions.

### Pipeline 2: Site (build, kiểm tra, publish)

| Job / bước | Làm gì | Dừng / lỗi khi |
|---|---|---|
| **worker** · Deploy Worker | Ghi `REPO`, `ALLOWED_ORIGIN` vào `worker/wrangler.toml`, deploy bằng wrangler và tải `DISPATCH_TOKEN` lên làm secret của Worker. Trả ra URL của Worker (hoặc biến `WORKER_URL`) | lỗi wrangler (bỏ qua nếu chưa có `CLOUDFLARE_API_TOKEN`) |
| **build** · Kiểm tra sai số | `scripts/verify.py --models --risk`: chạy lại 390 phiên Test (sai số ≤ 1e-7) và tính lại backtest VaR | có bất kỳ chỗ lệch nào |
| **build** · Dựng web | `scripts/build_static.py`. Khởi động ứng dụng FastAPI ngay trong tiến trình rồi lưu phản hồi API thành JSON: meta, tổng quan, thị trường, lịch sử, đánh giá, rủi ro (8 mô hình × 2 mức), hybrid, dữ liệu trợ lý, hành trình phiên, và dự báo T+1 cho mọi ngày cutoff. Dự báo theo cutoff được dùng lại từ `forecast.json` của web đang chạy nếu fingerprint khớp, nên chỉ tính thêm các ngày mới. Sau đó render 8 trang với `base=/vnindex` và chép tài nguyên tĩnh | lỗi API |
| **build** · Kiểm tra đối chiếu | `scripts/check_static.py`: chạy web vừa dựng, mở bằng Chrome không giao diện và so sánh 249 request với ứng dụng FastAPI | có bất kỳ khác biệt nào |
| **build** · Tải artifact | `actions/upload-pages-artifact` | — |
| **deploy** · Publish | `actions/deploy-pages` lên môi trường `github-pages` | chưa bật Pages |

Nếu một bước bất kỳ lỗi, không có gì được publish và phiên bản web trước đó vẫn chạy.

Quyền: `contents: read`, `pages: write`, `id-token: write`. Secret: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `DISPATCH_TOKEN`.

Thời gian thường gặp: khoảng 3 phút khi dùng lại được dự báo; khoảng 5–6 phút khi phải tính lại cả 614 ngày cutoff (máy GitHub khác loại CPU, hoặc mô hình/code thay đổi).

### Pipeline 3: CI (kiểm thử)

Cài môi trường đã ghim phiên bản (torch bản CPU), rồi chạy `scripts/verify.py` (mọi kiểm tra) và `pytest` (62 test: kiểm tra sai số, mọi endpoint API kể cả các giai đoạn Test / sau Test, bộ cập nhật giá, làm mới dữ liệu, hành trình phiên). CI chỉ báo kết quả, không tự chặn việc publish; chính bước kiểm tra sai số cũng chạy lại trong *Site*.

### Pipeline 4: Deploy (Docker image)

Build Dockerfile (ứng dụng FastAPI đầy đủ với torch bản CPU), dùng cache của GitHub Actions, rồi đẩy `ghcr.io/tuanpham2004/vnindex:latest` và `:<commit sha>`. Chỉ chạy sau khi *CI* thành công trên `main`, khi được *Update prices* gọi, hoặc khi chạy tay.

### Các "scheduler" chạy bên trong ứng dụng

| Ở đâu | Làm gì | Vì sao |
|---|---|---|
| Ứng dụng FastAPI, lúc khởi động | Nạp mô hình ở luồng nền, rồi **tính sẵn 60 dự báo T+1 gần nhất** (mới nhất trước). Tắt bằng `VNRISK_WARMUP=0` | Trang *Dự báo T+1* mở ra là có ngay |
| Ứng dụng FastAPI, lúc tắt | Dừng việc tính sẵn và chờ luồng nạp mô hình kết thúc | Tránh tắt torch khi đang tính |
| Cloudflare Worker | Kích hoạt *Update prices* tối đa 1 lần mỗi 5 phút (kiểm tra các lượt chạy gần đây trên GitHub, không cần lưu trữ riêng) | Chống bấm liên tục |
| Cloudflare Worker | AI Beta: 15 câu hỏi mỗi 10 phút cho mỗi người dùng; lượt miễn phí của Workers AI làm mới lúc 00:00 UTC | Giữ lượt miễn phí cho mọi người |
| Trình duyệt (web tĩnh) | Sau khi bấm "Cập nhật giá mới nhất", kiểm tra trạng thái mỗi 5 giây; nếu có dữ liệu mới, kiểm tra `data/meta.json` mỗi 10 giây đến khi bản dựng mới lên (tối đa 15 phút) | Trang tự cập nhật, không cần tải lại tay |

### Chạy hoặc theo dõi pipeline thủ công

Trong tab **Actions** của repo: chọn workflow → **Run workflow** (nhánh `main`).

Bằng GitHub CLI:

```powershell
gh workflow run update-prices.yml -R tuanpham2004/vnindex     # lấy phiên mới ngay
gh workflow run site.yml -R tuanpham2004/vnindex              # dựng lại và publish web
gh run list -R tuanpham2004/vnindex --limit 10                # các lượt chạy gần đây và trạng thái
gh run watch <run-id> -R tuanpham2004/vnindex                 # theo dõi một lượt chạy
gh run view <run-id> -R tuanpham2004/vnindex --log-failed     # log của các bước lỗi
```

Mỗi lượt *Update prices* ghi kết quả (số phiên mới, ngày dữ liệu cuối) vào run summary. Mỗi lượt *Site* ghi số ngày cutoff được dùng lại và kết quả đối chiếu (`PASS: static site matches the server on N requests`).

## MLOps: giữ số liệu luận văn luôn đúng

Các mô hình là **artifact cố định**: `models/` chứa 5 mạng Keras, scaler và các file tham số CSV; `results/` chứa kết quả của luận văn. Ứng dụng chỉ chạy suy luận. Các cơ chế sau bảo đảm số liệu giống nhau ở mọi nơi:

1. **Kiểm tra sai số hồi quy** (`scripts/verify.py`, chạy trong CI và trước mỗi lần dựng web):
   - chạy lại toàn bộ 390 phiên Test qua engine suy luận; kết quả phải khớp `results/test_predictions.csv` trong sai số **1e-7** với cả 8 mô hình;
   - tính lại backtest VaR, phải khớp `results/var_backtest.csv`;
   - kiểm tra cấu trúc dữ liệu và chạy bộ câu hỏi mẫu của trợ lý.
2. **Môi trường ghim phiên bản:** `requirements.txt` ghim numpy, pandas, scipy, scikit-learn 1.6.1, keras 3.13.2 và torch 2.15.0 (đúng các phiên bản dùng khi lưu artifact).
3. **Kiểm tra đối chiếu** (`scripts/check_static.py`): mở web tĩnh vừa dựng bằng trình duyệt thật và so sánh **249 request** với ứng dụng FastAPI. Các request gồm dự báo ở nhiều ngày cutoff, rủi ro cho mọi mô hình × độ tin cậy với nhiều mức vốn, hybrid, cửa sổ lịch sử, VaR, hành trình phiên và câu trả lời của trợ lý. Lệch bất kỳ chỗ nào thì không publish.
4. **Kiểm tra dữ liệu trước khi dùng:**
   - phiên mới phải khớp hoàn toàn ở các phiên trùng với dữ liệu đã lưu;
   - phải qua đúng bước kiểm tra của luận văn;
   - 8 mô hình phải vẫn cho dự báo hữu hạn.
5. **Tính sẵn có thể tái lập:** dự báo T+1 cho mọi ngày cutoff được lưu lại giữa các lần dựng và chỉ được dùng lại khi fingerprint khớp. Fingerprint gồm dữ liệu đến ngày cutoff đó, file mô hình, code suy luận, requirements đã ghim, và **tập lệnh CPU / bản build torch**. Mạng neural float32 có thể lệch ở vài chữ số cuối giữa các loại CPU, nên kết quả từ máy khác loại sẽ được tính lại thay vì dùng lại.
6. **Không huấn luyện trên production:** huấn luyện lại nằm ngoài phạm vi. Nếu có mô hình mới, mô hình đó phải đến từ notebook nghiên cứu và thay artifact cũ qua một commit được review; khi đó mọi bước kiểm tra trên sẽ chạy lại.

## Trợ lý AI (Beta)

| Chế độ | Cách hoạt động | Chi phí / giới hạn |
|---|---|---|
| **Nội bộ** (mặc định) | Cho kết quả cố định. Chuyển câu hỏi tới một "công cụ" cố định (điểm số, backtest, DM, λ, dự báo, VaR, ghi chú phương pháp) và in số liệu thật kèm nguồn. Logic này chạy bằng Python (bản đầy đủ) và bằng JavaScript (web tĩnh); bước kiểm tra đối chiếu bảo đảm hai bên khớp nhau | Miễn phí, không cần internet |
| **AI `BETA`** (web tĩnh) | Trình duyệt gom **ngữ cảnh** gọn từ kết quả thật: dự báo T+1 và VaR theo thiết lập, điểm số, backtest, DM, λ, ghi chú phương pháp liên quan. Câu hỏi và ngữ cảnh được gửi tới Worker; Worker hỏi **Cloudflare Workers AI** (Llama 3.3 70B, dự phòng Llama 3.1 8B). Mô hình chỉ được dùng số liệu trong ngữ cảnh và phải ghi tên mục đã dùng. Ngữ cảnh hiện ngay dưới mỗi câu trả lời. Số vốn và độ tin cậy ghi trong câu hỏi được ưu tiên | Lượt miễn phí của Cloudflare (10.000 neurons/ngày); tối đa 15 câu mỗi 10 phút cho mỗi người dùng |
| **AI (OpenAI)** (chỉ bản đầy đủ) | Dùng tool calling trên cùng các kết quả nội bộ; cần `OPENAI_API_KEY` trong `.env` | Do chủ key trả phí |

Nếu AI không dùng được (hết lượt, bị giới hạn, lỗi mạng), web tự trả lời bằng chế độ nội bộ và báo rõ. Người dùng phải tick ô đồng ý trước khi câu hỏi được gửi tới dịch vụ AI.

## Chạy trên máy

Cần Windows PowerShell và Python 3.13.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\run.ps1
```

Lệnh trên mở `http://127.0.0.1:8000`. Bản đầy đủ có thêm upload file CSV/XLSX phiên mới và chế độ OpenAI (chép `.env.example` thành `.env`). Mô hình được nạp ở luồng nền, ngay sau đó các dự báo T+1 gần nhất được tính sẵn.

Các lệnh khác:

```powershell
.\.venv\Scripts\python.exe scripts\verify.py                  # kiểm tra sai số
.\.venv\Scripts\python.exe -m pytest -q                       # chạy test
.\.venv\Scripts\python.exe scripts\update_prices.py           # lấy phiên mới ngay
.\.venv\Scripts\python.exe scripts\build_static.py --out site # dựng web tĩnh
.\.venv\Scripts\python.exe scripts\check_static.py --site site # kiểm tra đối chiếu (cần Playwright + Edge/Chrome)
.\.venv\Scripts\python.exe scripts\screenshots.py            # ảnh cho README; cần server đang chạy (Playwright, Pillow cho GIF)
docker run -p 7860:7860 ghcr.io/tuanpham2004/vnindex:latest    # chạy bản đầy đủ từ image đã publish
```

## Thiết lập repo (chủ repo, làm một lần)

1. **Settings → Pages → Source: GitHub Actions.**
2. **Settings → Secrets and variables → Actions → Secrets:**

| Secret | Là gì |
|---|---|
| `DISPATCH_TOKEN` | Fine-grained token GitHub. Repository access: chỉ repo này. Quyền: **Actions: Read and write**. Cho phép Worker kích hoạt `Update prices` |
| `CLOUDFLARE_API_TOKEN` | API token Cloudflare tạo từ mẫu *Edit Cloudflare Workers* |
| `CLOUDFLARE_ACCOUNT_ID` | Account ID của Cloudflare |

Tuỳ chọn: đặt biến `WORKER_URL` của repo để thay URL Worker mà bước deploy trả về.

Gói Cloudflare miễn phí không cần thẻ. Chỉ cần chọn subdomain `workers.dev` một lần trong dashboard. Workers AI được dùng qua binding `AI` của Worker nên không cần thêm key.

## Cấu trúc dự án

```
app/
  main.py                 ứng dụng FastAPI (khởi động, xử lý lỗi)
  config.py               đường dẫn và cấu hình từ .env
  services/               logic luận văn: prediction, risk, assistant, data, market_updates (không có code web)
  api/                    JSON API (/api/...), route cập nhật dữ liệu, trạng thái engine và cache
  web/pages.py            route HTML (dùng chung cho bản dựng tĩnh)
  templates/              trang Jinja2
  static/                 CSS, JS (biểu đồ, lớp dữ liệu tĩnh, trợ lý nội bộ), thư viện đóng gói sẵn
data/market_data.csv      dữ liệu nghiên cứu (chỉ đọc)
data/updates/             các phiên được Update prices bổ sung
models/  results/         artifact luận văn cố định (chỉ đọc)
scripts/                  verify, update_prices, build_static, check_static, screenshots
tests/                    pytest: kiểm tra sai số, API, bộ cập nhật giá
docs/screenshots/         ảnh cho README: 8 trang, hiệu ứng trang Phương pháp (GIF + 6 bước)
worker/                   Cloudflare Worker (chuyển tiếp cập nhật + trợ lý Workers AI)
.github/workflows/        CI, Update prices, Site, Deploy
Dockerfile                image của bản đầy đủ
```

## Hạn chế và lưu ý

- `sigma_target` là proxy dựa trên biên độ giá, không phải volatility quan sát trực tiếp.
- VaR giả định lợi suất có phân phối chuẩn có điều kiện, cho một khoản đầu tư bám theo VN-Index. VaR **không** phải khoản lỗ tối đa.
- Hệ thống dự báo độ lớn biến động, không dự báo chiều tăng/giảm và không đưa ra tín hiệu mua bán.
- Phiên mới lấy từ một nguồn công khai không chính thức và được quy đổi theo quy ước của dữ liệu nghiên cứu (xem trên).
- Trợ lý AI là tính năng **Beta**: câu trả lời có thể chưa chính xác, hãy đối chiếu với các trang số liệu.
- Các phiên sau Test được dự báo bằng mô hình đã khoá từ cuối 2025. Độ chính xác có thể giảm khi thị trường thay đổi, và hệ thống không tự huấn luyện lại.
- Kết quả trên tập Test lịch sử không bảo đảm hiệu quả trong tương lai. "Không bác bỏ H0" không có nghĩa là H0 đúng.
- Đây là nguyên mẫu nghiên cứu, không phải khuyến nghị đầu tư.

## Tài nguyên bên thứ ba

Được đóng gói sẵn trong `app/static/vendor/`; nội dung giấy phép nằm trong `app/static/vendor/licenses/`.

| Tài nguyên | Phiên bản | Giấy phép |
|---|---|---|
| TradingView Lightweight Charts™ | 4.2.3 | Apache-2.0 (ghi công trên biểu đồ và ở chân trang) |
| Motion | 11.11.17 | MIT |
| Apache ECharts | 5.5.1 | Apache-2.0 |
| Alpine.js | 3.14.1 | MIT |
| Inter (variable) | Fontsource 5.1.0 | SIL OFL 1.1 |
| Source Serif 4 (variable) | Fontsource 5.1.0 | SIL OFL 1.1 |
| Lucide icons | 0.468.0 | ISC |
