# Social Media Backend (FastAPI + SQLite)

دا د ټولنیزې شبکې لومړنی Backend دی. پکې Register/Login، پروفایل، پوسټ، تصویر/ویډیو اپلوډ، Like، Comment، Share، Follow او Notifications شامل دي.

## 1) نصب

Python 3.10 یا نوې نسخه نصب کړئ. د پروژې فولډر کې ترمینل خلاص کړئ:

```bash
python -m venv venv
```

Windows:
```bash
venv\Scripts\activate
```

Linux / macOS:
```bash
source venv/bin/activate
```

بیا:
```bash
pip install -r requirements.txt
```

## 2) سرور چالانول

```bash
uvicorn main:app --reload
```

په براوزر کې دا پاڼه خلاصه کړئ:
- API: http://127.0.0.1:8000
- د API ازموینې او اسناد: http://127.0.0.1:8000/docs

د لومړي ځل په چالانېدو سره `social_media.db` ډیټابېس په خپله جوړېږي.

## 3) د Login طریقه

لومړی د `POST /auth/register` له لارې حساب جوړ کړئ. بیا `POST /auth/login` ته فورم ډاټا ولېږئ:
- `username`: د کارن نوم
- `password`: پاسورډ

له Login وروسته `access_token` ترلاسه کوئ. په `/docs` کې د **Authorize** تڼۍ کې دا Token ولیکئ. د Frontend له JavaScript څخه یې په Header کې داسې ولېږئ:

`Authorization: Bearer YOUR_ACCESS_TOKEN`

## 4) مهم API مسیرونه

| Method | Endpoint | کار |
|---|---|---|
| POST | `/auth/register` | نوی حساب |
| POST | `/auth/login` | Login |
| GET | `/users/me` | خپل پروفایل |
| PATCH | `/users/me` | د پروفایل معلومات بدلول |
| POST | `/users/me/profile-image` | پروفایل تصویر |
| GET | `/users?q=ali` | د کارن لټون |
| POST | `/posts` | متن او اختیاري تصویر/ویډیو پوسټ |
| GET | `/posts` | د پوسټونو Feed |
| GET | `/posts/{id}` | یو پوسټ |
| DELETE | `/posts/{id}` | خپل پوسټ حذفول |
| POST | `/posts/{id}/like` | لایک |
| DELETE | `/posts/{id}/like` | Unlike |
| POST | `/posts/{id}/comments` | کمنټ |
| GET | `/posts/{id}/comments` | د کمنټونو لست |
| DELETE | `/comments/{id}` | کمنټ حذفول |
| POST | `/posts/{id}/share` | Share |
| POST | `/users/{id}/follow` | Follow |
| DELETE | `/users/{id}/follow` | Unfollow |
| GET | `/notifications` | خبرتیاوې |

## 5) د پوسټ جوړولو یادونه

`POST /posts` د `multipart/form-data` غوښتنه ده:
- `text`: د پوسټ متن (اختیاري که فایل وي)
- `file`: تصویر یا ویډیو (اختیاري که متن وي)

د تصویرونو حد 100MB او د پروفایل تصویر حد 5MB دی. د ویډیو لپاره MP4، WebM او MOV منل کېږي.

## 6) مهم امنیتي یادښتونه

- په `main.py` کې `SECRET_KEY` د واقعي تصادفي اوږده راز سره بدل کړئ، په ځانګړي ډول د انټرنېټ پر سر د خپرولو مخکې.
- دا د زده‌کړې او لومړني Prototype نسخه ده؛ د Production لپاره HTTPS، محدود CORS، د فایلونو ژوره اعتبارسنجونه، rate limiting، migrations، backups او د لویو ویډیوګانو لپاره جلا storage ته اړتیا ده.
- SQLite د پیل لپاره مناسب دی؛ د ډېرو هم‌مهاله کاروونکو او لوی سیستم لپاره وروسته PostgreSQL ته انتقال غوره دی.
- د Share اوس د اصلي پوسټ د شریکولو ثبت او لینک ورکوي؛ د نورو خلکو په Feed کې د repost ښودلو ځانګړی سیستم په راتلونکې مرحله کې ورزیاتېدای شي.
