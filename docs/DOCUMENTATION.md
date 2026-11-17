# Shikhar Outdoor: Full Project Documentation

Last updated: 7 November 2026

Shikhar Outdoor is an online store for trekking clothing made in Nepal. This document explains what has been built, how it is put together, every command the project uses, and what still needs to happen before and after the shop goes live.

**Current status:** the shop runs on your computer only. It is not deployed, and the project is not yet in Git. The database is empty and ready for real products: 1 admin account, 0 products, 0 orders, 0 stories, 0 hero images, 0 customer messages.

## Contents

1. [How the system works](#1-how-the-system-works)
2. [Technology we use](#2-technology-we-use)
3. [Folder structure](#3-folder-structure)
4. [Website pages](#4-website-pages)
5. [Features in detail](#5-features-in-detail)
6. [Admin dashboard guide](#6-admin-dashboard-guide)
7. [Database structure](#7-database-structure)
8. [API reference](#8-api-reference)
9. [Security](#9-security)
10. [Settings and secret values](#10-settings-and-secret-values)
11. [Design system](#11-design-system)
12. [Command reference](#12-command-reference)
13. [Testing](#13-testing)
14. [Where to change common things](#14-where-to-change-common-things)
15. [What we have done](#15-what-we-have-done)
16. [Known issues](#16-known-issues)
17. [What comes next](#17-what-comes-next)
18. [Going live checklist](#18-going-live-checklist)
19. [Troubleshooting](#19-troubleshooting)

---

## 1. How the system works

The project has three parts that run separately and talk to each other.

```text
Customer's browser
        |
        v
Frontend (React + Vite)        what people see and click
localhost:5173 on your computer
        |
        |  JSON requests to /api/...
        v
Backend (Django REST API)      rules, logins, orders, security
localhost:8000 on your computer
        |
        v
Database (PostgreSQL 14)       products, users, orders, messages
127.0.0.1:5433 on your computer
```

Uploaded pictures are saved in `backend/media/` on your computer. On live hosting they must go somewhere permanent, such as Cloudflare R2 (see [section 17](#17-what-comes-next)).

**Example: a customer places an order**

1. The browser sends the cart and delivery details to `POST /api/orders/`.
2. The backend checks the login, the stock, the phone number and the limits.
3. It locks the stock, so two people can't buy the last item.
4. It saves the order and lowers the stock.
5. The customer sees the order number and can follow its status in their account.
6. You change the status in the admin dashboard, and the customer sees the update.

---

## 2. Technology we use

### Frontend

| Tool | Version | What it does |
|---|---|---|
| React | 19 | Builds the pages and components |
| React Router | 7 | Handles page addresses such as `/shop` |
| Vite | 7 | Runs the site during development and builds it for release |
| Outfit, Archivo | Variable fonts | Body text and display headings |
| Plain CSS | n/a | All styling; no UI or chart library |

### Backend

| Tool | Version | What it does |
|---|---|---|
| Python | 3.14 locally | Language of the backend |
| Django | 6.0.8 | Main backend framework, plus the built-in admin site |
| Django REST Framework | 3.18.3 | Builds the API |
| Simple JWT | 5.5.1 | Login tokens, rotation and blacklist |
| argon2-cffi | 25.1.0 | Argon2 password hashing |
| django-cors-headers | 4.9.0 | Controls which websites may call the API |
| dj-database-url | 3.1.2 | Reads the database address from `DATABASE_URL` |
| python-dotenv | 1.2.2 | Loads secrets from `.env` |
| psycopg2-binary | 2.9.11 | Connects Django to PostgreSQL |
| Pillow | 13.0.0 | Checks that uploaded files are real pictures |
| google-auth, requests | 2.49.1, 2.33.0 | Google sign-in |
| django-storages, boto3 | 1.14.6, 1.42.67 | Optional picture storage on Cloudflare R2 |
| WhiteNoise | 6.11.0 | Serves the backend's static files when live |
| Gunicorn | 23.0.0 | Runs the backend on a live Linux server |

### Database and tools

| Tool | What it does |
|---|---|
| PostgreSQL 14 | The main database, on port 5433. PostgreSQL 18 is also installed on port 5432 but is not used |
| pgAdmin | Lets you look at the database in a window |
| Node.js 24, npm | Run the frontend tools |

---

## 3. Folder structure

```text
shikhar-outdoor/
├── README.md                 Short overview and setup guide
├── GOOGLE_LOGIN_SETUP.md     How to turn on Google sign-in
├── render.yaml               Ready-made setup for hosting on Render
├── .gitignore                Keeps secrets and generated files out of Git
├── docs/
│   └── DOCUMENTATION.md      This document
├── brand/                    Logo files, SVG and 4096 px PNG, black and white
├── backend/
│   ├── .env                  Real secrets. Never share or commit this file
│   ├── .env.example          Safe list of the settings, without real values
│   ├── build.sh              Build steps for Render
│   ├── manage.py             Runs all Django commands
│   ├── requirements.txt      Python packages
│   ├── db.sqlite3            Old local database, no longer used
│   ├── media/                Uploaded pictures. Not committed
│   ├── venv/                 Python packages for this project. Not committed
│   ├── shikharOutdoor/       Project settings
│   │   ├── settings.py       Database, security, JWT, CORS, rate limits
│   │   ├── urls.py           Sends /admin/ and /api/ to the right place
│   │   ├── wsgi.py, asgi.py  Entry points for live servers
│   └── shop/                 The shop itself
│       ├── models.py         Database tables
│       ├── views.py          API logic
│       ├── urls.py           API addresses
│       ├── serializers.py    Checks incoming data and shapes outgoing data
│       ├── permissions.py    Who is allowed to do what
│       ├── security.py       Login lockout, image checks, ending sessions
│       ├── admin.py          Django admin site setup
│       ├── tests.py          158 automated tests
│       └── migrations/       22 database change files
└── frontend/
    ├── .env                  Local API address. Not committed
    ├── .env.example          Safe list of the settings
    ├── index.html            The page shell
    ├── package.json          Frontend packages and scripts
    ├── vite.config.js        Build settings
    ├── vercel.json           Hosting rules and security headers for Vercel
    ├── public/               Favicon, app icons, Cloudflare redirect rule
    └── src/
        ├── main.jsx          Starts the app
        ├── App.jsx           Page routes and the global parts of the site
        ├── api/              Everything that talks to the backend
        ├── components/       Reusable parts of the screen
        ├── data/catalog.js   Brand facts, shop rules, size chart, colours
        ├── lib/              Helpers, including the chatbot's logic
        ├── pages/            One file for each page
        ├── state/            Shared data: login, cart, products, wishlist, toasts
        └── styles/           CSS files
```

### Frontend files

**`src/api/`**

| File | Purpose |
|---|---|
| `http.js` | Sends requests, adds login tokens, refreshes expired tokens, handles errors |
| `remote.js` | One function for each API action |
| `normalize.js` | Converts backend data into the shape the frontend uses |
| `constants.js` | Order stages |
| `index.js` | Exports the API as `api` |

**`src/components/`**

| File | Purpose |
|---|---|
| `Header.jsx`, `Footer.jsx` | Site navigation and footer |
| `SearchPanel.jsx` | Search popup (Ctrl+K or `/`) |
| `CartDrawer.jsx` | Sliding cart, shown as a backpack in the header |
| `ProductCard.jsx`, `Price.jsx`, `Media.jsx` | Product display; `Media` shows a photo or "No photo yet" |
| `HeroSlides.jsx`, `HeroGeometry.jsx` | Home picture slider, or animated shapes when there are no pictures |
| `BlogCard.jsx`, `AdminBlog.jsx` | Story card and the admin story editor |
| `ShopTheLook.jsx` | Complete outfits |
| `OrderCard.jsx` | Order status display |
| `GoogleSignIn.jsx` | Google sign-in button |
| `ChatBot.jsx` | Chat button and window, including the Guide tab |
| `ChatTeam.jsx` | Chat's Team tab for writing to the shop |
| `AdminMessages.jsx` | Admin inbox for customer messages |
| `WhatsAppButton.jsx` | WhatsApp button, hidden until a number is set |
| `PageState.jsx`, `ErrorBoundary.jsx` | Loading and error screens |
| `Icons.jsx`, `Logo.jsx` | Icons and logo |

**`src/lib/`**

| File | Purpose |
|---|---|
| `chatbot.js` | The Guide's answers and matching rules |
| `useSupport.js` | Sends and checks messages between customer and team |
| `format.js` | Money, dates and product links |
| `config.js` | Reads the API address |
| `features.js` | Splits product details into a title and text |
| `google.js` | Loads Google sign-in |

**`src/state/`**

| File | Purpose |
|---|---|
| `auth.jsx` | Who is logged in |
| `catalog.jsx` | Loads the products |
| `cart.jsx` | The cart |
| `wishlist.jsx` | Saved items |
| `toast.jsx` | Short pop-up messages |

**`src/styles/`**

| File | Purpose |
|---|---|
| `app.css` | Colour and spacing tokens, shared styles, shop, product, cart |
| `home.css`, `geometry.css` | Home page and animated shapes |
| `admin.css` | Admin dashboard and Messages inbox |
| `login.css` | Sign-in page |
| `search.css` | Search popup |
| `blog.css` | Blog pages |
| `chat.css` | Chat button and window |

---

## 4. Website pages

| Address | File | What it is | Who can use it |
|---|---|---|---|
| `/` | `Home.jsx` | Home page: hero, trust row, new items, categories, stories, brand story | Everyone |
| `/shop` | `Shop.jsx` | All products; supports category, altitude, search and sort | Everyone |
| `/product/:id/:slug` | `Product.jsx` | Product details, colours, sizes, reviews, "Add to pack" | Everyone |
| `/looks` | `Looks.jsx` | Complete outfits | Everyone |
| `/about` | `About.jsx` | Brand story, address and Google map | Everyone |
| `/blog` | `Blog.jsx` | Published stories | Everyone |
| `/blog/:slug` | `BlogPost.jsx` | One story | Everyone |
| `/help/:topic` | `Help.jsx` | `shipping`, `sizing`, `care`, `terms` (terms and privacy) | Everyone |
| `/checkout` | `Checkout.jsx` | Delivery details and placing the order | Signed-in customers |
| `/login` | `Login.jsx` | Sign in, register, Google sign-in when configured | Everyone |
| `/account` | `Account.jsx` | Orders, saved items, details, address | Signed-in customers |
| `/admin` | `Admin.jsx` | Shop dashboard | Admins only |
| Any other address | `App.jsx` | "Not found" page | Everyone |

The chat and WhatsApp buttons are hidden on `/login`, `/checkout` and `/admin`.

---

## 5. Features in detail

### Shopping

- Categories: Men, Women, Unisex.
- Sections: Jackets, Fleece, Base layers, Pants, Accessories.
- Altitude levels: Valley (0–2,500 m), Trail (2,500–4,000 m), High pass (4,000–5,500 m), Summit (5,500–9,000 m).
- A customer can buy up to 10 units of one product, across all its sizes and colours.
- Payment is cash or QR to the rider on delivery. eSewa and Khalti are planned, not built.
- Delivery costs Rs 150 and is free over Rs 5,000.
- An account can hold up to 5 open orders. This limits fake cash-on-delivery orders.

### Order stages

```text
Order Placed -> Confirmed -> Packed -> Out for Delivery -> Delivered
```

An order can also be Cancelled, which puts its stock back. A delivered order can't be cancelled.

### Customer accounts

Customers can register, sign in, view their orders, save items, edit their details and address, and change their password. Google sign-in is built, and turns on once a Google Client ID is set.

### Blog

You write stories in Admin → Blog. Each story has a title, short summary, content, optional cover photo, and a draft or published state. Only published stories appear on the site.

### Hero image slider

You can upload up to 8 pictures in Admin → Hero images. They slide on the home page. With no pictures, the home page shows animated mountain shapes.

### Search

Open it with the header search box, **Ctrl+K**, or `/`.

### Chatbot

The chat has two tabs.

**Guide tab**

This is a rule-based assistant, not AI. It answers right away and has no running cost. It handles:

- Order tracking, for signed-in customers
- Size advice from chest size in cm or inches
- Gear advice from a trek name, using live stock
- Product search
- Delivery, payment and exchange questions
- The shop address

If it doesn't understand a question, it offers to pass the customer to the team.

**Team tab**

This is real messaging between customers and you.

1. A guest gives a name and a phone number or email, then writes. A signed-in customer just writes.
2. The message appears in Admin → Messages within about 10 seconds.
3. Your reply appears in the customer's open chat within about 8 seconds.
4. If the chat is closed, its button shows a badge within about 30 seconds.

Limits to know:

- A customer's conversation is tied to the browser they used.
- The customer's browser only checks for replies while the page is visible.
- You don't get an email or phone alert yet.
- A customer can send 30 messages an hour. A conversation stops taking customer messages at 200 messages in total, and each message can be up to 1,000 characters.

### Map

The About page shows Google Maps at `P886+J22 Kathmandu, Bagmati Province 44600`. The address is set by `BRAND.address` in `frontend/src/data/catalog.js`.

### WhatsApp

Built, but hidden until you add your number to `BRAND.whatsapp` in `catalog.js`. Use digits with the country code, such as `97798XXXXXXXX`.

---

## 6. Admin dashboard guide

Open `http://localhost:5173/admin` and sign in with your admin account.

| Tab | What you can do |
|---|---|
| Overview | See sales, open orders, low stock and a 14-day sales chart |
| Hero images | Add or remove up to 8 home page pictures |
| Products | Add, edit and delete products and their photos |
| Orders | Filter orders, change their status, cancel them |
| Messages | Read customer messages, reply, use quick replies, delete conversations |
| Looks | Build complete outfits |
| Blog | Write, publish, edit and delete stories |
| Customers | View customers and delete an account |

**How to reply to a customer**

1. Open **Messages**. A number on the tab shows conversations with new messages.
2. Click a conversation.
3. Type a reply, or click a quick reply.
4. Press **Enter** to send. **Shift+Enter** starts a new line.

**Two admin areas exist**

- `/admin` on the website is the shop dashboard. Use this every day.
- `http://localhost:8000/admin/` is Django's technical admin. Use it for rare jobs such as changing a user's role.

**Token Blacklist in the Django admin**

These two lists are part of login security, and they fill up by themselves.

- **Outstanding Tokens** lists the long-life login passes that have been issued.
- **Blacklisted Tokens** lists passes that have been cancelled.

Don't delete blacklisted rows by hand, because that could make a cancelled pass work again.

---

## 7. Database structure

There are 18 shop tables. Django also keeps its own tables for login tokens, sessions and the cache.

```text
CustomUser ──1:1── UserProfile
     │
     ├──1:1── Cart ──1:many── CartItem ──> Product
     ├──1:many── Order ──1:many── OrderItem ──> Product
     ├──1:many── Review ──> Product
     └──1:many── SupportThread ──1:many── SupportMessage

Category, Section, SubSection, Badge ──> Product ──1:many── ProductImage

Separate tables: HeroImage, BlogPost, Look
```

| Table | What it stores |
|---|---|
| `CustomUser` | Login account, role (`user` or `admin`), whether the email is verified |
| `UserProfile` | Phone and delivery address |
| `Category` | Men, Women, Unisex |
| `Section`, `SubSection` | Product groups, such as Jackets |
| `Badge` | Product labels |
| `Product` | Name, description, price, stock, altitude rating, sizes, colours, features |
| `ProductImage` | Product photos and their order |
| `Review` | Customer rating and text |
| `Cart`, `CartItem` | The saved cart of a signed-in customer |
| `Order` | Number, status, totals, delivery details, payment method |
| `OrderItem` | A copy of what was bought, so history stays right if a product changes |
| `HeroImage` | Home page slider pictures |
| `BlogPost` | Stories |
| `Look` | Outfits and their pieces |
| `SupportThread` | One customer conversation, its private key, name, contact, unread state |
| `SupportMessage` | One message and whether it came from admin |

**When a customer is deleted:** their orders and message conversations stay, but no longer link to the account. Their profile, cart and reviews are deleted.

---

## 8. API reference

All addresses start with `/api/`. For example, `login/` means `http://localhost:8000/api/login/` on your computer.

Access levels:

- **Public:** no login needed
- **Customer:** must be signed in
- **Admin:** must be a shop admin
- **Public read:** anyone can read, only admins can change

### Accounts

| Method | Address | Purpose | Access |
|---|---|---|---|
| GET | `health/` | Checks that the server is running | Public |
| POST | `register/` | Create an account | Public |
| POST | `login/` | Sign in | Public |
| POST | `logout/` | Sign out and cancel the token | Customer |
| POST | `google-login/` | Sign in with Google | Public |
| POST | `token/refresh/` | Get a new access token | Public, with a valid refresh token |
| GET, PATCH | `profile/` | Read or change account details | Customer |
| GET, PATCH | `profile/extended/` | Read or change phone and address | Customer |
| POST | `change-password/` | Change password | Customer |
| GET | `users/` | List customers | Admin |
| DELETE | `users/<id>/` | Delete a customer | Admin |

### Products

| Method | Address | Purpose | Access |
|---|---|---|---|
| GET | `products/` | List products | Public |
| POST | `add-product/` | Add a product | Admin |
| GET | `products/<id>/` | One product | Public |
| PATCH, DELETE | `products/<id>/` | Edit or delete a product | Admin |
| POST, DELETE | `products/<id>/images/` | Add or remove photos | Admin |
| GET | `products/<id>/reviews/` | Read reviews | Public |
| POST | `products/<id>/reviews/` | Write a review | Customer |

### Cart and orders

| Method | Address | Purpose | Access |
|---|---|---|---|
| GET, DELETE | `cart/` | Read or empty the cart | Customer |
| POST | `cart/items/` | Add to the cart | Customer |
| GET | `orders/` | Own orders | Customer |
| POST | `orders/` | Place an order | Customer |
| GET | `admin/orders/` | All orders | Admin |
| PATCH | `admin/orders/<id>/` | Change order status | Admin |

### Site content

| Method | Address | Purpose | Access |
|---|---|---|---|
| GET, POST | `hero-images/` | Read or add hero images | Public read |
| DELETE | `hero-images/<id>/` | Remove one hero image | Admin |
| GET, POST | `blog/` | Read or add stories | Public read |
| GET, PATCH, DELETE | `blog/<slug>/` | Read, edit or delete a story | Public read |
| GET, POST | `looks/` | Read or add looks | Public read |
| PATCH, DELETE | `looks/<id>/` | Edit or delete a look | Admin |

### Customer messages

| Method | Address | Purpose | Access |
|---|---|---|---|
| POST | `support/` | Send a message; the first one creates a conversation | Public, rate limited |
| POST | `support/thread/` | Read a conversation with its private key | Public, needs the key |
| GET | `admin/support/` | List conversations | Admin |
| POST | `admin/support/<id>/` | Reply | Admin |
| PATCH | `admin/support/<id>/` | Mark as read | Admin |
| DELETE | `admin/support/<id>/` | Delete a conversation | Admin |

The authoritative list is `backend/shop/urls.py`, and each view's exact rules are in `backend/shop/views.py`.

---

## 9. Security

### Passwords

- New passwords are hashed with **Argon2**. Raw passwords are never stored.
- Older PBKDF2 hashes upgrade to Argon2 at the next sign-in.
- Passwords must have at least 8 characters, must not be common or all numbers, and must not resemble the user's details.

### Logins (JWT)

| Setting | Value |
|---|---|
| Algorithm | HS256 |
| Access token lifetime | 30 minutes |
| Refresh token lifetime | 14 days |
| Refresh token rotation | On; old tokens are blacklisted |
| Password change | Ends existing tokens |
| Signing key | `JWT_SIGNING_KEY`, kept in `.env` |

An account locks for 15 minutes after 10 failed sign-in attempts.

### Permissions

By default, anyone can read and only signed-in users can change data. Each view then tightens this as needed. Only shop admins can change products, orders, content and users. Customers can only see their own orders. A guest's chat can only be read with its long random key. The key is sent in the request body, so it stays out of web addresses and server logs.

### Rate limits

| Action | Limit |
|---|---|
| Any visitor | 120 requests a minute |
| Signed-in user | 600 requests a minute |
| Sign in | 5 a minute |
| Register | 10 an hour |
| Google sign-in | 10 a minute |
| Token refresh | 30 a minute |
| Checkout | 10 an hour |
| Send customer message | 30 an hour |
| Read customer conversation | 30 a minute |

### Other protections

- **CORS:** only listed websites can call the API. During local development, any localhost port is allowed.
- **Uploads:** JPG, PNG or WebP only, up to 5 MB, and checked as real pictures with Pillow.
- **Input checks:** serializers and views validate incoming data.
- **Stock safety:** checkout locks stock while placing an order.
- **Live mode:** with `DEBUG=False`, HTTPS redirect, HSTS and secure cookies are on.
- **Secrets:** they live in `.env` files, which `.gitignore` keeps out of Git.
- **Browser headers:** `vercel.json` sets a Content Security Policy, but only when hosted on Vercel. Other hosting must set the same headers.

### Rules to keep

- Never commit or share `.env`.
- Never paste real passwords or keys into chats, screenshots or tickets.
- Keep `DEBUG=False` on live hosting.
- Use different secrets for local and live.

---

## 10. Settings and secret values

These are names only. Real values stay in `.env` or on the hosting dashboard.

### `backend/.env`

| Name | Purpose | Needed |
|---|---|---|
| `DEBUG` | `True` locally, `False` live | Yes |
| `SECRET_KEY` | Django's main secret | Yes |
| `JWT_SIGNING_KEY` | Signs login tokens | Yes |
| `ALLOWED_HOSTS` | Domains the backend answers to | Live |
| `DATABASE_URL` | Database address and password. Empty means SQLite | Yes |
| `CORS_ALLOWED_ORIGINS` | Websites allowed to call the API | Live |
| `CSRF_TRUSTED_ORIGINS` | Trusted websites; defaults to the CORS list | Optional |
| `GOOGLE_CLIENT_ID` | Google sign-in | Optional |
| `NUM_PROXIES` | Number of proxies in front of the app; affects rate limits | Live, depends on hosting |
| `SECURE_SSL_REDIRECT` | Forces HTTPS when live; on by default | Optional |
| *(none for the admin)* | Create the super admin with `python manage.py createsuperuser` | Never put an admin password in `.env` or any other file |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET`, `R2_PUBLIC_DOMAIN` | Picture storage on Cloudflare R2 | Live, if using R2 |

### `frontend/.env`

| Name | Purpose | Needed |
|---|---|---|
| `VITE_API_BASE_URL` | Backend address, ending in `/api/`. The build fails without it | Yes |
| `VITE_GOOGLE_CLIENT_ID` | Same ID as the backend | Optional |
| `VITE_ROUTER` | `browser` by default, or `hash` for simple static hosts | Optional |

`VITE_` values are built into the public website, so never put a secret in one.

---

## 11. Design system

The look is a dark slate style with white text, set by tokens in the `:root` block at the top of `frontend/src/styles/app.css`. Keep these colours; they are the approved brand look.

| Token | Value or use |
|---|---|
| `--bg-top` | `#526569`, top of the page background |
| `--bg-bottom` | `#3a4a4f`, bottom of the page background |
| `--solid` | `#2f3d41`, solid panels |
| `--dark` | `#0b0f12`, darkest surfaces and text on white |
| `--surface`, `--well`, `--line` | Cards, input areas, borders |
| `--ink`, `--muted` | Main and quiet text |
| `--ok`, `--warn`, `--danger` | Status colours |
| `--font`, `--display` | Outfit and Archivo |
| `--maxw` | 1320px, widest page content |
| `--r` | 14px, corner radius |
| `--hdr-h` | 76px header, 62px on phones |

Pages are built to work on phones, tablets and desktops, and animation respects the reduced-motion setting.

---

## 12. Command reference

Run the commands from the folder shown. Commands marked **Windows** are for PowerShell. Commands marked **Git Bash** are for the Git Bash terminal.

### Every day: start the shop

You need two terminals, and PostgreSQL must be running. On this computer, PostgreSQL normally starts by itself.

**Terminal 1: backend**

```bash
cd backend
venv\Scripts\activate
python manage.py runserver 8000
```

**Terminal 2: frontend**

```bash
cd frontend
npm run dev
```

| What | Address |
|---|---|
| Website | `http://localhost:5173` |
| Shop dashboard | `http://localhost:5173/admin` |
| Backend health check | `http://localhost:8000/api/health/` |
| Django technical admin | `http://localhost:8000/admin/` |

Press **Ctrl+C** in a terminal to stop that server.

### First setup on a new computer

```bash
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python manage.py migrate
python manage.py createcachetable
python manage.py createsuperuser
```

```bash
cd frontend
npm install
copy .env.example .env
```

Fill in both `.env` files before starting. On macOS or Linux, use `source venv/bin/activate` and `cp` instead of `copy`.

### Backend commands

Run these inside `backend` with the virtual environment active.

| Command | What it does | When to use it |
|---|---|---|
| `python manage.py runserver 8000` | Starts the backend | Daily |
| `python manage.py check` | Checks the project for setup problems | After changes |
| `python manage.py check --deploy` | Checks live security settings | Before going live |
| `python manage.py makemigrations` | Creates database change files from `models.py` | After changing a model |
| `python manage.py makemigrations --check --dry-run` | Shows whether a migration is missing | Before release |
| `python manage.py migrate` | Applies database changes | After new migrations |
| `python manage.py showmigrations` | Lists which changes are applied | Checking the database |
| `python manage.py createcachetable` | Creates the table for rate limits and login lockouts | Once per new database |
| `python manage.py createsuperuser` | Creates an admin account | Once |
| `python manage.py changepassword USERNAME` | Changes a user's password | When needed |
| `python manage.py shell` | Opens a Python console inside the project | Advanced jobs |
| `python manage.py collectstatic --no-input` | Gathers backend static files | Live builds |
| `python manage.py flushexpiredtokens` | Clears expired login tokens | Regular upkeep |
| `pip install -r requirements.txt` | Installs Python packages | After setup or changes |
| `pip-audit -r requirements.txt` | Checks packages for known security problems | Regular upkeep; install `pip-audit` first |

### Run backend tests

Use Git Bash from the `backend` folder:

```bash
DATABASE_URL= ./venv/Scripts/python.exe -B manage.py test shop
```

The empty `DATABASE_URL=` makes the tests use a temporary SQLite database. They don't touch your real data. The `shikhar` PostgreSQL role can't create test databases, so a plain test run fails. In Windows PowerShell, setting the value to empty removes it, so use Git Bash for this command.

### Frontend commands

Run these inside `frontend`.

| Command | What it does | When to use it |
|---|---|---|
| `npm install` | Installs packages | First setup, or after package changes |
| `npm run dev` | Starts the website with live reload | Daily |
| `npm run build` | Builds the final website into `dist/` | Before release |
| `npm run preview` | Shows the built website locally | Checking a build |
| `npm audit` | Checks packages for known security problems | Regular upkeep |

### PostgreSQL commands

The tools are in `C:\Program Files\PostgreSQL\14\bin`. The `&` is needed in PowerShell because the path contains a space.

**Connect to the database**

```powershell
& "C:\Program Files\PostgreSQL\14\bin\psql.exe" -h 127.0.0.1 -p 5433 -U shikhar -d shikhar
```

**Useful commands inside `psql`**

| Command | What it does |
|---|---|
| `\l` | Lists databases |
| `\dt` | Lists tables |
| `\d shop_product` | Shows one table's columns |
| `SELECT count(*) FROM shop_product;` | Counts products |
| `\q` | Quits |

**Back up the database**

```powershell
& "C:\Program Files\PostgreSQL\14\bin\pg_dump.exe" -h 127.0.0.1 -p 5433 -U shikhar -F c -f shikhar-backup.dump shikhar
```

**Restore a backup**

This replaces existing data, so make a fresh backup first.

```powershell
& "C:\Program Files\PostgreSQL\14\bin\pg_restore.exe" -h 127.0.0.1 -p 5433 -U shikhar -d shikhar --clean --if-exists shikhar-backup.dump
```

**Create the database and role from scratch**

Run this as the `postgres` admin user in `psql` or pgAdmin, using your own strong password:

```sql
CREATE ROLE shikhar LOGIN PASSWORD 'choose-a-strong-password';
CREATE DATABASE shikhar OWNER shikhar;
```

### Create secret keys

Run this once for each key, then paste the result into `.env`. Never share the result.

```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

### Windows helper commands

| Command | What it does |
|---|---|
| `netstat -ano \| findstr :8000` | Shows what is using port 8000 |
| `netstat -ano \| findstr :5173` | Shows what is using port 5173 |
| `netstat -ano \| findstr :5433` | Checks that PostgreSQL is listening |
| `taskkill /PID 1234 /F` | Stops one program by its PID. Check the PID first |

### Git commands for later

The project is not in Git yet. Before the first commit, run `git status` and confirm no `.env` file is listed.

```bash
git init
git add .
git status
git commit -m "First commit of Shikhar Outdoor"
git branch -M main
git remote add origin https://github.com/YOUR-NAME/YOUR-REPO.git
git push -u origin main
```

| Daily command | What it does |
|---|---|
| `git status` | Shows changed files |
| `git add .` | Selects changes |
| `git commit -m "Message"` | Saves a version |
| `git push` | Sends saved versions to GitHub |
| `git pull` | Gets the latest version |
| `git log --oneline` | Shows recent versions |

### Live server commands

Render runs these through `render.yaml` and `backend/build.sh`. On your own Linux server, run them yourself:

```bash
pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py createcachetable
gunicorn shikharOutdoor.wsgi:application --workers 2
```

---

## 13. Testing

Results from the last full check on 6 November 2026. The backend tests were run again on 7 November:

| Check | Result |
|---|---|
| Backend automated tests | 158 of 158 pass |
| Security attack checks | 29 of 29 pass |
| Chatbot question check | 43 of 43 correct |
| Phone-size page sweep | 16 addresses, no crashes or sideways scrolling. Two show the Not found page: `/nope` on purpose, and `/help/privacy`, which is not a real address. `/help/terms` was not in the sweep |
| Customer journey (register to delivered order) | 15 of 16 pass; the 1 fail is an old test step for a removed `site/` address |
| Python and npm security audits | Clean when last run, before the chatbot work |

`backend/shop/tests.py` is the permanent test suite. The attack checks, journey check and CSS scan were temporary scripts and are not saved in this project.

Not tested yet: a physical phone, live hosting, real Google sign-in, and real email.

---

## 14. Where to change common things

| To change | Edit |
|---|---|
| Phone, email, WhatsApp, address, Instagram | `BRAND` in `frontend/src/data/catalog.js` |
| Delivery fee, free delivery level, max per product | `catalog.js` **and** the top of `backend/shop/views.py` |
| Size chart | `SIZE_CHART` in `catalog.js`; the Help page and chatbot both use it |
| Altitude levels | `BANDS` in `catalog.js` |
| Chatbot answers, trek names | `frontend/src/lib/chatbot.js` |
| Quick replies in admin | `QUICK` in `frontend/src/components/AdminMessages.jsx` |
| Delivery and returns wording | `frontend/src/pages/Help.jsx`; update `chatbot.js` too |
| About page text | `frontend/src/pages/About.jsx` |
| Colours and fonts | `:root` in `frontend/src/styles/app.css` |
| Rate limits | `DEFAULT_THROTTLE_RATES` in `backend/shikharOutdoor/settings.py` |
| Login lockout | Top of `backend/shop/security.py` |
| Products, stories, looks, hero images | The admin dashboard; no code needed |

---

## 15. What we have done

**Design**
- Built the storefront, product pages and cart from your references
- Replaced the home page with the editorial hero style and animated shapes
- Matched the whole site to the slate style
- Redesigned the shop, product, login, profile, search and admin screens
- Replaced the bag icon with a backpack and removed unused CSS

**Shop features**
- Added Unisex, altitude levels, looks, reviews and a wishlist
- Added a hero slider managed from admin
- Added the blog, Google map and WhatsApp button (hidden until a number is set)
- Added the chatbot and the two-way admin Messages inbox

**Admin**
- Built the dashboard with sales chart, products, orders, looks, blog, customers and messages
- Added customer deletion that keeps order records

**Backend and data**
- Moved from SQLite to PostgreSQL
- Removed demo data and hardcoded products
- Cleared all products so the shop starts clean

**Security**
- Completed a full security audit and fixes
- Moved passwords to Argon2 and JWT signing to its own secret
- Added rate limits, lockouts, upload checks and permission tests
- Confirmed the files prepared for publishing contain no secrets
- Added an audit log (sign-ins, failed sign-ins, password changes and every admin change), readable in Admin → Activity and read-only in Django admin
- Added the same lockout to the Django `/admin/` sign-in page, a rate limit on password changes, and an `ADMIN_URL` setting to move the Django admin path
- Only a super admin can delete another admin account
- HSTS raised to one year; admin cookies are HttpOnly, SameSite=Lax and last 8 hours

---

## 16. Known issues

| Issue | Impact | Fix |
|---|---|---|
| No "forgot password" feature | A customer who forgets a password has no way back on their own | Add password reset by email |
| No email sending | No order or message alerts | Set up an email service |
| Password sign-ups don't verify the email | A person could register with an address they don't own | Add verification before a big launch |
| `frontend/src/data/catalog.js` has a placeholder phone | The call option stays hidden | Add the real number |
| `backend/db.sqlite3` is an old database | Not used; Git ignores it | Delete it once you're sure you don't need it |
| Login tokens are kept in browser storage | A script injected into the site could read them; the strict CSP blocks that | Keep the CSP strict; never add `dangerouslySetInnerHTML` with user content |
| Delivery rules exist in both frontend and backend | They could drift if only one is changed | Always change both, or serve them from the API |
| Blog, hero and About text | The shop has no real content yet | Add your real content |

---

## 17. What comes next

### First: owner tasks

1. Change the admin password. It was shared during setup.
2. Change the PostgreSQL password and update `DATABASE_URL`.
3. Send the WhatsApp number and real phone number.
4. Confirm the map pin is your exact location.
5. Add real products, photos, hero images and stories.
6. Rewrite the About page in your own words.
7. Review the Delivery, Returns and Privacy pages.

### Before going live

1. Buy the domain, such as `shikharoutdoor.com` or `.com.np`.
2. Choose hosting.
3. Put the project in a **private** Git repository.
4. Add password reset and email sending.
5. Set up picture storage and database backups.
6. Fix the small items in [section 16](#16-known-issues).

### Hosting options

Whatever you pick must offer Python, PostgreSQL, HTTPS and permanent picture storage.

| Part | Ready-made setup | Your own server |
|---|---|---|
| Website | Vercel or Cloudflare Pages | Nginx serving `frontend/dist` |
| Backend | Render, using `render.yaml` | Gunicorn behind Nginx |
| Database | Render PostgreSQL | PostgreSQL on the server |
| Pictures | Cloudflare R2 | Permanent disk or R2 |

Notes:

- `render.yaml` uses free plans. Check each plan's current limits, and use a paid plan for a real shop.
- `render.yaml` pins Python 3.12.7, while this computer uses 3.14. Test the same version you deploy.
- The security headers in `vercel.json` only apply on Vercel. Other hosts need the same headers set up.
- Set `NUM_PROXIES` to match your host, or rate limits can see the wrong visitor address.

### Later improvements

**High priority**
- Email alerts for new orders and customer messages
- Order confirmation messages to customers
- Password reset and email verification
- eSewa and Khalti payments
- Automatic daily database backups
- Error monitoring and uptime alerts

**Good next steps**
- Discount codes
- Stock alerts for admins
- Search engine setup: sitemap, page descriptions and product data
- Website analytics with a privacy-friendly tool
- Nepali language support
- Saving customer chats across devices for signed-in users
- An AI version of the chatbot. This needs an API key on the backend and has a running cost

---

## 18. Going live checklist

**Secrets and settings**
- [ ] New `SECRET_KEY` and `JWT_SIGNING_KEY`, different from local
- [ ] `DEBUG=False`
- [ ] `ALLOWED_HOSTS` set to the real API domain
- [ ] `CORS_ALLOWED_ORIGINS` set to the real website address
- [ ] `DATABASE_URL` set to the live database
- [ ] `VITE_API_BASE_URL` set to the live API address
- [ ] `NUM_PROXIES` set to match the host
- [ ] Picture storage settings added

**Backend**
- [ ] `python manage.py check --deploy` reviewed
- [ ] Migrations applied
- [ ] `python manage.py createcachetable` run
- [ ] Strong admin account created
- [ ] `/api/health/` responds

**Safety**
- [ ] `git status` shows no `.env` file before the first push
- [ ] Repository is private
- [ ] Database backups run, and one restore has been tested
- [ ] HTTPS works on the website and the API
- [ ] Security headers are set on the host

**Final test on the live site**
- [ ] Register, sign in, sign out
- [ ] Add to cart and place an order
- [ ] Change the order status in admin
- [ ] Upload a picture, redeploy, and confirm it is still there
- [ ] Send a chat message and reply from admin
- [ ] Check the map and WhatsApp button
- [ ] Test on a real phone

---

## 19. Troubleshooting

| Problem | Likely cause | What to do |
|---|---|---|
| "Can't reach the shop server" | Backend is stopped | Start it with `python manage.py runserver 8000`, then open `/api/health/` |
| Website address won't open | Frontend is stopped | Run `npm run dev` in `frontend` |
| Backend can't connect to the database | PostgreSQL is stopped, or the password or port is wrong | Check with `netstat -ano \| findstr :5433`, then check `DATABASE_URL` |
| Port already in use | An old server is still running | Find it with `netstat`, then stop that one PID |
| Sign-in is blocked on live hosting | The website address isn't in `CORS_ALLOWED_ORIGINS` | Add the exact address, then restart the backend |
| Too many sign-in attempts | Lockout or rate limit | Wait 15 minutes |
| `npm run build` fails on the API address | `VITE_API_BASE_URL` is missing | Set it in `frontend/.env` or on the host |
| Tests fail creating a database | The tests are using PostgreSQL | Use the Git Bash test command in [section 12](#run-backend-tests) |
| `createsuperuser` says the username is taken | The account already exists | Use `python manage.py changepassword USERNAME` or pick another name |
| Rate limit or lockout errors about a missing table | The cache table doesn't exist | Run `python manage.py createcachetable` |
| Pictures vanish after deploying | The host doesn't keep uploaded files | Set up R2 or another permanent store |
| WhatsApp button is missing | No number is set | Set `BRAND.whatsapp` in `catalog.js` |
| New customer messages aren't appearing | The dashboard tab is hidden, or the backend is stopped | Bring the tab to the front; it checks every 10 seconds while visible |

---

## Admin two-step sign-in

Every admin signs in with Google or a password **and** a 6-digit code from an authenticator app
(Google Authenticator, Microsoft Authenticator or Authy). It is required in production
(`REQUIRE_ADMIN_MFA`, on by default when `DEBUG` is off).

- **First time:** sign in, and the admin panel shows the setup screen. Scan the QR code, type the code,
  then download the 8 recovery codes and keep them somewhere safe.
- **Lost phone:** on the sign-in code screen choose "Use a recovery code". Each works once.
  Then go to Admin › Security › "Turn off or move to a new phone" and set up the new phone.
- **Lost phone and recovery codes:** from your computer, with the live database address in `DATABASE_URL`, run
  `python manage.py reset_mfa you@example.com`. As a last resort set `REQUIRE_ADMIN_MFA=False` on Render,
  sign in, set it up again, then remove the setting.
- The Django admin page asks for the same code.

## Backing up the live database to your own PostgreSQL

One time (asks for your PostgreSQL `postgres` password):

    cd backend
    powershell -ExecutionPolicy Bypass -File scripts\backup-live-db.ps1 -Setup

Each backup: on render.com open **shikhar-db** and click **Copy** next to *External Database URL*, then run

    powershell -ExecutionPolicy Bypass -File scripts\backup-live-db.ps1

It saves `backend\backups\live-<date>.dump` (the 10 newest are kept) and restores it into the local
database `shikhar_live_backup`. Your development database is never touched. The backups contain
customer data and password hashes, so the folder is excluded from Git: keep it private.
