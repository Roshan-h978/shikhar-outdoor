# Shikhar Outdoor — online store

Trekking clothing made in Nepal. Adventure with nature.
Founder & CEO: @pp_oudel · Designed & manufactured by @moonlightudhyog

**Full documentation, including every command:** [Word version](docs/Shikhar-Outdoor-Documentation.docx) or [text version](docs/DOCUMENTATION.md)

```
shikhar-outdoor/
├── frontend/   React + Vite storefront and admin panel  → deploy to Vercel (or Cloudflare Pages)
├── backend/    Django REST API                           → deploy to Render with PostgreSQL
├── brand/      Logo in SVG + 4096 px PNG (black and white versions)
└── render.yaml One-click Render setup (API + PostgreSQL)
```

## What's in the shop

- Home page: editorial hero with an admin-managed picture slider, then new pieces, shop by category, stories and the brand story
- **Altitude ratings**: every product has a rating (Valley, Trail, High pass, Summit) on its page, and the shop can sort warmest first
- **Shop the look**: complete outfits with each piece listed beside the photo, and one button that adds the whole look to the cart
- Product pages with colours, sizes, stock, details and trail reports (reviews)
- Cart, checkout with Nepal delivery details, cash on delivery, free delivery over Rs 5,000
- Journal at `/blog`: write, publish and edit stories in Admin, on the Blog tab
- Customer accounts with order tracking (Order placed → Confirmed → Packed → Out for delivery → Delivered)
- Chat help: an instant guide, plus two-way messages with the shop
- Admin panel at `/admin`: sales overview, low stock, hero images, products (with photo upload), orders (change status), messages, looks, blog, customers
- Works on phones, tablets and desktop; keyboard accessible; respects reduced motion

Products and looks are added in the admin panel, with their photos. The pictures at the top of the home page are set in Admin, on the Hero images tab.

## 1. Try it on your computer

**Frontend:**
```bash
cd frontend
npm install
npm run dev            # open http://localhost:5173
```
The frontend needs the backend running. Copy `frontend/.env.example` to `frontend/.env` and set `VITE_API_BASE_URL=http://localhost:8000/api/`.

**Backend:**
```bash
cd backend
python -m venv venv
venv\Scripts\activate            # Windows   (macOS/Linux: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env           # macOS/Linux: cp .env.example .env
# PostgreSQL: set DATABASE_URL in backend/.env first, e.g. postgresql://shikhar:PASSWORD@127.0.0.1:5433/shikhar
python manage.py migrate
python manage.py createcachetable # rate limits and login lockouts live here
python manage.py createsuperuser # your admin login
python manage.py runserver
```

## 2. Go live

### API + database on Render
1. Push this folder to GitHub.
2. On render.com: **New → Blueprint**, pick the repo. `render.yaml` creates the PostgreSQL database and the API.
3. Fill in `CORS_ALLOWED_ORIGINS` with your shop URL(s), e.g. `https://shikhar-outdoor.vercel.app,https://shikharoutdoor.com`.
5. Check `https://<your-api>.onrender.com/api/health/` returns `{"status": "ok"}`.

### Product photos on Cloudflare R2
Render deletes uploaded files on every deploy, so store photos in Cloudflare R2 (free tier is plenty):
1. Cloudflare dashboard → R2 → create bucket `shikhar-media`.
2. Create an R2 API token (Object Read & Write) and copy the keys.
3. Optional: connect a custom domain to the bucket, e.g. `media.shikharoutdoor.com`.
4. In Render add `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`, `R2_PUBLIC_DOMAIN`.

### Storefront on Vercel
1. vercel.com → **Add New Project** → import the repo, set **Root Directory** to `frontend`.
2. Environment variable: `VITE_API_BASE_URL=https://<your-api>.onrender.com/api/`. `npm run build` fails without it.
3. Deploy. `vercel.json` already handles page refreshes on any URL.
   (Cloudflare Pages works too: build `npm run build`, output `dist`; `public/_redirects` is included.)

### Your domain (.com or .com.np)
- Point `shikharoutdoor.com` at Vercel (Vercel → Domains shows the DNS records).
- Optionally point `api.shikharoutdoor.com` at Render and update `VITE_API_BASE_URL`.
- Add the final shop URL to `CORS_ALLOWED_ORIGINS` on Render.
- `.com.np` domains are free for Nepali citizens/companies via register.com.np.

### Google sign-in (optional)
Create an OAuth client ID in Google Cloud Console (type: Web, authorised origin = your shop URL).
Set it as `GOOGLE_CLIENT_ID` on Render and `VITE_GOOGLE_CLIENT_ID` on Vercel.

### Making someone an admin
Django admin (`https://<api>/admin/`) → Users → set **Role** to `admin` (or tick *Staff status*).

## Security changes made to the old backend
- Only admins can add, edit or delete products, photos and looks (before, any logged-in user could).
- Google sign-in accepts only Google ID tokens issued for this app; tokens from other apps are rejected.
- A password set on an account that never signed in is removed when the real owner signs in with Google (stops account pre-hijacking). Email verification for password sign-ups is still recommended before a big launch.
- Checkout locks stock so two buyers can't buy the last item; quantities are validated; phone numbers must be Nepali mobiles.
- Image uploads limited to JPG/PNG/WebP up to 5 MB.
- Production refuses to start without `SECRET_KEY`; DEBUG is off by default; HTTPS, HSTS and secure cookies are on.
- Short-lived access tokens (30 min) with rotating, blacklisted refresh tokens; API rate limiting.
- `requirements.txt` fixed (it was saved as UTF-16, so `pip install` failed).

## Editing brand text
- Brand facts, founder/maker handles, colours: `frontend/src/data/catalog.js`
- Shipping fee, free delivery threshold and the limit per product: change both `frontend/src/data/catalog.js` (what the shop shows) and the top of `backend/shop/views.py` (what live checkout charges and enforces)
- Our story page: `frontend/src/pages/About.jsx`  (placeholder copy — replace with your own words)
- Colours and fonts: the `:root` block at the top of `frontend/src/styles/app.css`
- Home page layout: `frontend/src/pages/Home.jsx` and `frontend/src/styles/home.css`
