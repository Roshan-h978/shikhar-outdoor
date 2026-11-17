# Google sign-in setup

The code is already in place:
- **Frontend:** "Continue with Google" on the sign-in page, plus Google One Tap on the home page for signed-out visitors.
- **Backend:** `/api/google-login/` checks the Google token and creates or signs in the account.

You only need a Google **Client ID**. The same ID goes in both places.

## 1. Create the Client ID (about 5 minutes)

1. Go to https://console.cloud.google.com/ and create a project named **Shikhar Outdoor**.
2. **APIs & Services → OAuth consent screen**
   - User type: **External** → Create
   - App name: `Shikhar Outdoor`, support email: yours, logo: `brand/shikhar-mark-4096.png` (optional)
   - Scopes: leave the defaults (email, profile, openid)
   - Click **Publish app** when you go live, so any Google account can sign in. While it is in *Testing*, only the test users you add can sign in.
3. **APIs & Services → Credentials → Create credentials → OAuth client ID**
   - Application type: **Web application**
   - Name: `Shikhar web`
   - **Authorised JavaScript origins**, add each one:
     ```
     http://localhost
     http://localhost:5173
     https://shikhar-outdoor.vercel.app
     https://shikharoutdoor.com
     https://www.shikharoutdoor.com
     ```
     (Use your real Vercel URL and domain. No trailing slash.)
   - Redirect URIs: leave empty, they're not needed.
4. Click **Create** and copy the **Client ID**. It looks like `123456789-abc123.apps.googleusercontent.com`. You do **not** need the client secret.

## 2. Put the ID in both places

**Backend:** `backend\.env` locally, Render → Environment in production:
```
GOOGLE_CLIENT_ID=123456789-abc123.apps.googleusercontent.com
```

**Frontend:** `frontend\.env` locally, Vercel → Settings → Environment Variables in production:
```
VITE_API_BASE_URL=http://127.0.0.1:8000/api/
VITE_GOOGLE_CLIENT_ID=123456789-abc123.apps.googleusercontent.com
```

Restart both servers (`python manage.py runserver` and `npm run dev`). On Vercel, redeploy after adding the variable, because Vite bakes it in at build time.

## 3. Test it

1. Open **http://localhost:5173/login**. Use `localhost`, not `127.0.0.1`; Google rejects the IP form.
2. Click **Continue with Google** and pick your account. You land on your account page, signed in.
3. Sign out and open the home page. After about a second Google offers One Tap in the corner.
4. To make your Google account an admin: Django admin → Custom users → your email → Role `admin`.

## Problems

| What you see | Fix |
|---|---|
| Button says Google sign-in "switches on once the shop is connected" | `VITE_GOOGLE_CLIENT_ID` or `VITE_API_BASE_URL` is missing in `frontend\.env`. Restart `npm run dev`. |
| Google popup: "The given origin is not allowed" | Add that exact address under Authorised JavaScript origins. It can take a few minutes to apply. |
| "Google sign-in is not set up on this server" | `GOOGLE_CLIENT_ID` is missing in `backend\.env` or on Render. |
| "Google sign-in failed" | Backend and frontend have different Client IDs. Use the same one in both. |
| "Access blocked: app is in testing" | Add your email as a test user on the consent screen, or publish the app. |
| One Tap doesn't appear | It only shows when signed out, and Google hides it for a while after someone closes it. The button on `/login` always works. |
