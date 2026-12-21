# Gold Seller AI — Sales System

An AI salesperson for a gold jewellery business. Customers chat with your **Telegram bot**; **Claude** (Anthropic's AI) answers questions, quotes prices from today's gold rate, sends photos, takes orders and asks **you** before doing anything that needs a human (bank details, discounts, big orders, custom quotes). You run everything from a **web dashboard**.

```
 Customers ──► Telegram bot ──► FastAPI backend ──► Claude (Sonnet 5.5, tool use)
                                    │    ▲
                    Postgres/SQLite ┘    └── Next.js admin dashboard (you)
```

| Folder | What it is |
|---|---|
| `backend/` | FastAPI API, Telegram bot, AI agent, pricing engine, scheduler, database migrations, tests |
| `admin/` | Next.js 16 dashboard (animated, mobile-friendly) |
| `docs/OWNER_MANUAL.md` | Day-to-day guide for the shop owner and staff |
| `docs/BACKUP_RESTORE.md` | How backups work and how to restore one |

---

## 1. What you need first (about 15 minutes)

1. **A Telegram bot token.** In Telegram, open **@BotFather**, send `/newbot`, choose a name and a username ending in `bot`. Copy the token it gives you (looks like `123456:ABC-...`).
2. **Your own Telegram chat ID.** Message **@userinfobot**. It replies with your numeric ID. The bot sends approvals, reminders and summaries here.
3. **Claude access.** Create an account at <https://console.anthropic.com>, add billing, then **API keys → Create key**. Copy the key (`sk-ant-...`).
   **Or use OpenRouter** instead of an Anthropic key. Create a key at <https://openrouter.ai> → Keys, then set these in `.env`:

   ```
   LLM_PROVIDER=openrouter
   OPENROUTER_API_KEY=sk-or-...
   OPENROUTER_MODEL=anthropic/claude-sonnet-5.5
   ```

   The bot sends the same Claude requests through OpenRouter's Anthropic-compatible endpoint. Tools, photos and approvals all work the same. Anthropic's automatic model fallback is not used through OpenRouter.

   **Or run free on Groq.** Create a free key at <https://console.groq.com> → API Keys, then set:

   ```
   LLM_PROVIDER=groq
   GROQ_API_KEY=gsk_...
   ```

   You can also skip the `.env` step and paste keys on the dashboard instead (**Settings → AI keys**). Keys there are stored encrypted, checked when added, and rotated automatically when one runs out. Keys in `.env` are used after them.

   The bot uses open models (`openai/gpt-oss-120b` first, then `qwen/qwen3.8-27b`, then `openai/gpt-oss-20b`) and replies in a few seconds. Groq's free tier gives each model about 100 requests a day and 8,000 tokens a minute. One customer message uses 1–3 requests, so expect roughly 100–200 messages a day across the three models. When one model is busy the next answers; if `OPENROUTER_API_KEY` is set too, OpenRouter is the last resort. Open models follow the sales rules less reliably than Claude, so check the bot in the test chat.
4. On your computer: **Python 3.12+** and **Node.js 20+** (for running locally), or **Docker** (for running on a server).

> The bot uses `claude-sonnet-5-5`. Chat replies use low effort, so they are fast and cheap.

---

## 2. Try it on your own computer

Locally the bot uses **polling mode**, so you need no domain or HTTPS.

### Backend (API and bot)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp ../.env.example .env
```

Edit `backend/.env` and set at least:

```
ENVIRONMENT=development
SECRET_KEY=any-long-random-text
TELEGRAM_BOT_TOKEN=<from BotFather>
TELEGRAM_MODE=polling
OWNER_TELEGRAM_CHAT_ID=<from userinfobot>
ANTHROPIC_API_KEY=<from console.anthropic.com>
PUBLIC_BASE_URL=http://localhost:8000
ADMIN_BASE_URL=http://localhost:3000
CORS_ORIGINS=http://localhost:3000
```

Delete the `DOMAIN=` and `POSTGRES_PASSWORD=` lines. Leave `DATABASE_URL` unset so it uses a local SQLite file.

> **Keep `ENVIRONMENT=development` on your laptop.** Production mode marks cookies "secure", so login only works over HTTPS.

Then:

```bash
python -m scripts.seed      # optional: creates the owner account from the terminal
# python -m scripts.seed --demo   # adds a made-up demo shop (fake products, prices, policies) — for trying things only
uvicorn app.main:app --port 8000
```

### Admin dashboard

In a second terminal:

```bash
cd admin
npm install
npm run dev                 # http://localhost:3000
```

If port 3000 is busy, run `npm run dev -- -p 3100` and set `ADMIN_BASE_URL` and `CORS_ORIGINS` to match.

Open <http://localhost:3000>. The **first-run setup** screen creates the owner account. It only appears once.

Now message your bot on Telegram. In the dashboard, **Conversations** shows the chat live, and **AI settings & test → Test chat** lets you try the bot without Telegram.

### Customer catalogue (PDF)

Click **Products → Catalogue PDF** in the dashboard, or run this from `backend/`:

```bash
python -m scripts.catalogue            # saves catalogues/catalogue-YYYY-MM-DD.pdf
python -m scripts.catalogue --sold-out # also lists out-of-stock items, marked "Sold out"
```

### Voice notes (free, on your own machine)

The bot understands customers' Telegram voice notes and can answer with a voice note. Nothing is paid and no audio leaves your server:

- **Hearing:** [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (`base` model, about 145 MB)
- **Speaking:** [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) (quantized, about 115 MB), sent as a Telegram voice note

Neither needs PyTorch, so the whole setup is about 350 MB on disk and about 1 GB of RAM while working. Download the models once, from `backend/`:

```bash
python -m scripts.voice_models
```

If you skip this, the first voice note downloads them, which can take a few minutes on a slow connection. Turn voice on or off, choose the bot's voice and set the longest voice note on **AI settings**. If Whisper mishears accents too often, set `WHISPER_MODEL=small` in `backend/.env` (about 330 MB more).

### Run the tests

```bash
cd backend && source .venv/bin/activate && pytest -q
```

The tests cover:
- the pricing engine
- login security (lockout, CSRF, 2FA, password reset)
- the approval flow, including the Telegram buttons
- a simulated customer chat, from enquiry through to paid order

They use a scripted fake of Claude, so they need no API key and cost nothing.

---

## 3. Put it online (VPS with Docker — recommended)

Any small Linux server works (1 GB RAM or more), for example DigitalOcean, Hetzner or Contabo.

1. **Point a domain at the server.** Create a DNS `A` record such as `shop.yourdomain.com` → your server's IP address.
2. **Install Docker** on the server: `curl -fsSL https://get.docker.com | sh`
3. **Copy this project** to the server (`git clone` or `scp`), then:

   ```bash
   cp .env.example .env
   nano .env
   ```

   Fill in every line marked REQUIRED, plus:

   ```
   DOMAIN=shop.yourdomain.com
   PUBLIC_BASE_URL=https://shop.yourdomain.com
   ADMIN_BASE_URL=https://shop.yourdomain.com
   CORS_ORIGINS=https://shop.yourdomain.com
   TELEGRAM_MODE=webhook
   TELEGRAM_WEBHOOK_SECRET=<random letters and numbers>
   POSTGRES_PASSWORD=<a strong password>
   ```

   To generate a `SECRET_KEY`, run `python3 -c "import secrets;print(secrets.token_urlsafe(48))"`.

4. **Start everything, with automatic HTTPS:**

   ```bash
   docker compose --profile https up -d --build
   # optional, for trying things only: docker compose exec api python -m scripts.seed --demo
   ```

5. Open `https://shop.yourdomain.com` and create the owner account.

On startup the API tells Telegram to send messages to `https://shop.yourdomain.com/telegram/webhook`. The dashboard forwards that path to the API, so one domain serves everything.

Useful commands:

```bash
docker compose logs -f api                    # watch the bot and AI
docker compose pull && docker compose up -d --build   # update after changing code
docker compose down                           # stop (data is kept in volumes)
```

### Other hosts (Railway, Render, Fly.io)

Deploy `backend/` and `admin/` as two services, each from its own Dockerfile, and add a managed Postgres.

- **API service:** set the variables from `.env.example`, set `DATABASE_URL=postgresql+psycopg://...`, and set `PUBLIC_BASE_URL` to the API's HTTPS URL.
- **Admin service:** set the build argument `BACKEND_URL` to the API's internal or public URL. It is read at **build** time.
- Run only **one** API instance. The bot and the scheduler must not run twice.
- Attach a persistent disk at `/data` for photos and backups, or set `STORAGE_BACKEND=s3` or `cloudinary`.

---

### Free hosting (Render) and the 15-minute sleep

Render's free plan puts the backend to sleep after 15 minutes without visitors. Three layers keep it awake:

1. **Built in:** on Render the backend visits its own `/api/health` every 10 minutes (automatic; set `KEEP_AWAKE=false` to stop it).
2. **GitHub backup:** `.github/workflows/keep-awake.yml` pings every 10 minutes. In the GitHub repo add the Actions variable `BACKEND_URL` (e.g. `https://your-backend.onrender.com`).
3. **Optional extra:** a free monitor on cron-job.org or UptimeRobot pointing at `https://your-backend.onrender.com/api/health`, every 5–10 minutes.

Use Telegram webhook mode (`TELEGRAM_MODE=webhook`) there, so a message also wakes the server if it ever does sleep. Render's free 750 hours a month covers one service running all month.

## 4. First day checklist

1. **Settings → Business:** shop name, karats, categories, delivery fees, price rounding.
   **AI settings & test:** bot name, tone, opening hours, maximum automatic discount, and which orders always need you.
2. **Settings → Bank details:** encrypted. The bot only sends them after you approve.
3. **Gold rates:** enter the rate per gram for each karat. You can also send `/rate 21k 95000` to the bot from your own Telegram.
4. **Products:** add items with photos. Pick a pricing mode for each:
   - *Calculated*: weight × today's rate + workmanship
   - *Fixed price*
   - *Price on request*
5. **Teach the AI:** about the shop, delivery, payment, authenticity, policies, FAQs, and things the bot must never say.
6. **AI settings & test → Test chat:** ask it what a real customer would ask.
7. Share your bot link (`t.me/YourBotName`) with customers.

Optional: **Telegram Business mode** lets the AI answer chats on your personal Telegram account. This requires Telegram Premium. Go to Telegram → Settings → Telegram Business → Chatbots and add your bot.

---

## 5. How it is built (for developers)

**Backend:** FastAPI, SQLAlchemy 2, Alembic, python-telegram-bot 22, APScheduler and the Anthropic SDK.

- **Pricing:** `app/pricing.py` → `get_price()` is the single source of truth for prices. The AI never does its own arithmetic. The floor price never leaves the server.
- **AI agent:** `app/ai/agent.py`.
  - It runs a manual tool-use loop of at most 8 rounds over 12 tools defined in `app/ai/tools.py`.
  - Each tool input is validated with Pydantic and runs inside a database savepoint.
  - The system prompt is split into rules, then the knowledge base (cached), then the customer's context.
  - The last 20 messages are sent as history.
  - On any failure the customer gets a polite fallback message and the owner is told.
- **Server-side checks:** `app/services/orders.py` and `approvals.py` enforce discount limits, the floor price, stock, and the large-order and bank-detail approvals. The AI cannot get around them.
- **Reliability:**
  - Limits on how many AI replies each customer can trigger per minute
  - SDK retries with backoff, plus optional server-side model fallback (`CLAUDE_FALLBACKS`)
  - One lock per customer, so messages are handled in order
  - JSON logs, with errors saved to the **Audit & errors** page
  - Nightly backups
- **Security:**
  - Passwords hashed with argon2
  - Lockout for 15 minutes after 5 failed logins
  - Server-side sessions in httpOnly cookies
  - Double-submit CSRF protection
  - Optional TOTP 2FA
  - Owner and Staff roles
  - Audit log of every change
  - Bank details encrypted with Fernet

**Admin:** Next.js 16 (App Router), React 19, Tailwind v4, Framer Motion, SWR and Recharts.

- Every `/api`, `/media` and `/telegram` request is forwarded to the backend. Because of this, cookies stay on the same site and CSRF protection works.
- Animations respect the operating system's "reduce motion" setting.

API docs: `http://localhost:8000/api/docs`.
