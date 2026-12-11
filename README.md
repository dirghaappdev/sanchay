# Sanchay — Cosmetic, General & Gift Shoppee Billing & Inventory

**Live Web App & API:** https://sanchay-billing-api.onrender.com/  
**Swagger API Docs:** https://sanchay-billing-api.onrender.com/docs

A full-stack multi-tenant **Billing, Inventory & Analytics** platform tailored for a **General, Cosmetic & Gift Shoppee**, built with:
- **Android Client:** Kotlin + Jetpack Compose (Material 3) + Retrofit + ViewModel (Login/Signup, Shop Profile Setup, Vibrant Rose–Plum Light/Dark theme, English / हिन्दी / मराठी)
- **Live Web App (served by FastAPI at `/`):** Dynamic frontend connected directly to FastAPI + MongoDB with persistent JWT auth (`localStorage`) and zero hardcoded/temporary data
- **Backend API:** Python FastAPI + Pydantic v2 + PBKDF2-SHA256 / HS256 JWT auth
- **Database:** MongoDB (`motor` async driver)
- **Hosting:** Docker + `render.yaml` ready for **MongoDB Atlas** + **Render / Railway / Fly.io**

---

## Project Structure

```text
sanchay/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI app, CORS, health check, serves web app at /
│   │   ├── config.py            # Environment settings (MONGODB_URI, JWT_SECRET)
│   │   ├── database.py          # Motor async MongoDB connection & multi-tenant indexes
│   │   ├── security.py          # PBKDF2 password hashing, HS256 JWT tokens, shop guard
│   │   ├── utils.py             # ObjectId parsing, UTC date helpers, serializers
│   │   ├── static/index.html    # Dynamic Web POS & Inventory UI wired to FastAPI
│   │   ├── models/schemas.py    # Auth, Shop, Product, Order, Analytics schemas
│   │   └── routers/
│   │       ├── auth.py          # Signup, Login, /me
│   │       ├── shop.py          # Get/Save Shop Profile (name, address, UPI, gift wrap fee)
│   │       ├── products.py      # Shop-scoped CRUD, search, stock +/- ledger
│   │       ├── orders.py        # Billing, atomic stock deduction, gift wrap, cancel
│   │       └── analytics.py     # Daily revenue, demand ranking, trend, stock ledger
│   ├── tests/test_api.py        # End-to-end multi-tenant API tests
│   ├── requirements.txt
│   ├── Dockerfile
│   └── .env.example
├── android/                     # Kotlin + Jetpack Compose Android app
└── render.yaml                  # Render blueprint for FastAPI + Web App hosting
```

---

## 1. Run Locally with Real MongoDB Persistence

1. **Get a MongoDB connection string** (either local MongoDB `mongodb://localhost:27017` or a free **MongoDB Atlas M0** cluster URI).
2. **Start the FastAPI backend:**

```powershell
cd C:\Users\atish\.gemini\antigravity\scratch\sanchay\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
# Edit .env and set MONGODB_URI and JWT_SECRET
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

3. **Open the live dynamic Web App or API Docs:**
   - Live Web App (saves everything to MongoDB): `http://localhost:8000/`
   - Swagger API Docs: `http://localhost:8000/docs`

4. **Run the automated tests:**

```powershell
cd C:\Users\atish\.gemini\antigravity\scratch\sanchay\backend
python -m unittest discover -s tests
```

---

## 2. Run the Android App

1. Open `C:\Users\atish\.gemini\antigravity\scratch\sanchay\android` in **Android Studio**.
2. In `android/app/build.gradle.kts`, set `API_BASE_URL`:
   - Android Emulator -> local FastAPI: `"http://10.0.2.2:8000/"`
   - Physical phone or hosted server: `"https://your-service.onrender.com/"`
3. Sync Gradle and Run.

---

## 3. Host Online (MongoDB Atlas + Render)

1. Create a free **MongoDB Atlas M0** cluster and database user; allow `0.0.0.0/0` in Network Access.
2. Push `sanchay/` to GitHub.
3. On **Render**, click **New -> Blueprint** and select your repo (`render.yaml` is auto-detected).
4. Set `MONGODB_URI` in Render's environment variables.
5. Once deployed, both your **Live Web App** (`https://sanchay-billing-api.onrender.com/`) and **Android API** (`https://sanchay-billing-api.onrender.com/api/...`) will run dynamically against MongoDB!
