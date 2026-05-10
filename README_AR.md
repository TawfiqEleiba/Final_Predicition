# نظام التنبؤ بأسعار المنتجات - دليل الاستخدام

## الملفات المهمة بس

السيستم كله شغال من ملف واحد بس:

```
main.py              ← ده الـ entry point (تشغيل السيستم كله)
config.yaml          ← إعدادات السيستم
inference_pipeline.py ← بتاع التنبؤ بالأسعار
retrain_models.py     ← بتاع تدريب الموديلز
scraper.py           ← بتاع جلب البيانات
```

---

## إزاي أشغل الـ Pipeline؟

### 1. أول مرة (Setup)

```bash
python main.py --setup
```

ده هيجهز الداتا ويوزع الموديلز ويحفظهم.

---

### 2. تشغيل السيستم العادي (تنبؤ بس)

```bash
python main.py --input carrefour_products-2026-04-28.csv --output predictions.csv
```

أو بكل بساطة:

```bash
python main.py
```

وهياخد أحدث ملف موجود تلقائي.

---

### 3. تشغيل السيستم مع إعادة تدريب (Retraining)

```bash
python main.py --retrain
```

ده هيشغل التنبؤ وبعدين يدرب الموديلز تاني على الداتا الجديدة.

---

### 4. جلب بيانات جديدة (Scraping)

```bash
python main.py --skip-scraping  # يتجاهل الـ scraping
python main.py                    # بيشغل الـ scraping تلقائي
```

---

## إزاي أدي النتائج للـ Backend (.NET)؟

### شكل الـ Output (CSV)

السيستم بيعمل ملف `predictions_output.csv` بالشكل ده:

| product_name_clean | current_price | predicted_price | price_change | change_percentage | trend_label |
|-------------------|---------------|-----------------|--------------|-------------------|--------------|
| لانشون حلواني | 87.49 | 89.50 | +2.01 | 2.30% | UP |
| تركي مدخن | 141.49 | 139.00 | -2.49 | -1.76% | DOWN |

### أو (JSON) للـ API

ممكن تستخدم الـ CSV وتحوله لـ JSON كده:

```python
import pandas as pd
import json

df = pd.read_csv('predictions_output.csv')
json_output = df.to_json(orient='records', force_ascii=False)
print(json_output)
```

---

## Request/Response Flow للـ Backend

### 1. الـ Backend بيبعت Request:

```json
POST /api/predict
{
  "data_file": "carrefour_products-2026-04-28.csv"
}
```

### 2. السيستم بيشغل الـ Pipeline وبيجهز النتائج

### 3. الـ Backend بيستلم الـ Response:

```json
[
  {
    "product_name_clean": "لانشون حلواني",
    "current_price": 87.49,
    "predicted_price": 89.50,
    "price_change": 2.01,
    "change_percentage": 2.30,
    "trend_label": "UP"
  },
  {
    "product_name_clean": "تركي مدخن",
    "current_price": 141.49,
    "predicted_price": 139.00,
    "price_change": -2.49,
    "change_percentage": -1.76,
    "trend_label": "DOWN"
  }
]
```

---

## إزاي أعمل Schedule للسيستم؟

### Windows Task Scheduler:

```bash
python scheduler.py --setup-windows
```

ده هيجدول السيستم إنه يشتغل كل يوم جمعة الساعة 1:00 ص.

### أو Manual:

```bash
python main.py --retrain  # كل أسبوع
```

---

## ملاحظات مهمة للـ Backend Developer

1. **الـ Output دايماً جاهز**: الملف اللي السيستم بيطلعه `predictions_output.csv` ده جاهز للاستخدام المباشر.

2. **الـ Trend Label**:
   - `UP` = السعر هيزيد
   - `DOWN` = السعر هيقل
   - `STABLE` = السعر ثابت

3. **الـ Threshold**: لو الفرق أقل من 1.0 جنيه، بيحط `STABLE`.

4. **الـ Ensemble**: بنستخدم 3 موديلز (XGBoost, LightGBM, CatBoost) وبناخد متوسط تنبؤهم.

---

## تشغيل سريع (Quick Start)

```bash
# جلب بيانات + تنبؤ + تدريب
python main.py --retrain

# أو تنبؤ بس
python main.py --input carrefour_products-2026-04-28.csv
```

---

## الملفات اللي مش محتاجها (تقدر تمسحها)

عايز تخفف المجلد؟ امسح الملفات دي:

- `preprocess.py` (مستبدلناه بـ `inference_pipeline.py`)
- `preprocessing_v2.py` (مستبدلناه)
- `weekly_orchestrator.py` (مستبدلناه بـ `main.py`)
- `production_orchestrator.py` (مستبدلناه بـ `main.py`)
- `data_manager.py` (مندمجتش حالياً)

---

## Support

لو حصلت مشكلة:

```bash
python main.py 2>&1 | tee logs.txt
```

وهتلاقي الـ logs في مجلد `logs`.
