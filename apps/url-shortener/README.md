# مُقصِّر الروابط — Pegasus URL Shortener

تطبيق ويب لتقصير الروابط مبني فوق **Apache Pegasus** (قاعدة بيانات Key-Value موزعة).

## البنية

```
main.py        واجهة REST API (FastAPI)
store.py       طبقة التخزين: PegasusStore (حقيقي) أو MemoryStore (محاكاة)
tests/         اختبارات API
```

**نموذج البيانات في Pegasus:**

| hash_key   | sort_key (الكود) | value (JSON)                          |
|------------|------------------|---------------------------------------|
| shortener  | `aB3xK9z`        | `{"url": "...", "created_at": "...", "clicks": 0}` |

## التشغيل السريع (وضع المحاكاة)

لا يحتاج عنقود Pegasus — البيانات في الذاكرة فقط:

```bash
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

## التشغيل مع عنقود Pegasus حقيقي

1. شغّل عنقود محلي (onebox) من جذر المشروع:

```bash
./run.sh start_onebox
./run.sh shell -c 127.0.0.1:34601
```

2. أنشئ جدولاً داخل الـ shell:

```
create app shortener -p 8
exit
```

3. شغّل التطبيق مع متغيرات البيئة:

```bash
PEGASUS_META_LIST=127.0.0.1:34601,127.0.0.1:34602,127.0.0.1:34603 \
PEGASUS_TABLE=shortener \
uvicorn main:app --port 8000
```

## واجهة الـ API

| الطريقة | المسار                | الوظيفة                          |
|---------|-----------------------|----------------------------------|
| GET     | `/health`             | فحص الصحة واسم الخلفية المستخدمة |
| POST    | `/api/links`          | إنشاء رابط قصير جديد             |
| GET     | `/api/links/{code}`   | إحصائيات الرابط (عدد النقرات)    |
| DELETE  | `/api/links/{code}`   | حذف الرابط                       |
| GET     | `/{code}`             | التحويل للرابط الأصلي            |

### مثال

```bash
curl -X POST http://localhost:8000/api/links -H "Content-Type: application/json" \
     -d '{"url": "https://pegasus.apache.org/"}'
# {"code": "aB3xK9z", ...}

curl -i http://localhost:8000/aB3xK9z
# 307 -> https://pegasus.apache.org/
```

## الاختبارات

```bash
pip install httpx pytest
pytest tests/ -v
```

## ملاحظة

عدّاد النقرات يتم عبر قراءة ثم كتابة (read-modify-write)، وهو كافٍ للعرض
التوضيحي. لبيئات الإنتاج عالية التزامن يُفضّل استغلال ميزة CAS أو عمليات
الذرّية المتاحة في المستوى الأدنى من Pegasus.
