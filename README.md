# Brotherhood Bot — Jay Fisher Social

Stripe → Telegram paid access pipeline with auto-kick for unpaid members.

## How It Works

```
Customer pays $50 on Stripe
        ↓
Stripe fires webhook → /webhook/stripe
        ↓
Server generates a one-time Telegram invite link (expires 7 days)
        ↓
Invite link emailed to customer
        ↓
Customer joins via link → Bot verifies payment → Welcome DM sent
        ↓
Every 6 hours: Auto-kick anyone who joined without paying (24h grace period)
```

## Setup — Step by Step

### 1. Create Your Telegram Bot
1. Open Telegram → search `@BotFather`
2. Send `/newbot` → follow prompts
3. Copy the bot token → save as `TELEGRAM_BOT_TOKEN`
4. Add the bot as an **admin** of your Brotherhood group
5. Give it permissions: Invite Users, Ban Users, Send Messages

### 2. Get Your Telegram Group ID
1. Add `@getidsbot` to your Brotherhood group
2. It will post the group's chat ID (a negative number like `-1001234567890`)
3. Save as `TELEGRAM_GROUP_ID`
4. Remove `@getidsbot` after

### 3. Set Up Stripe
1. Go to [dashboard.stripe.com](https://dashboard.stripe.com)
2. Create a Payment Link: Products → Create Product → "Brotherhood Access" → $50 one-time
3. Copy your **Secret Key** from API Keys → save as `STRIPE_SECRET_KEY`
4. After deploying, create a Webhook endpoint:
   - URL: `https://your-app.railway.app/webhook/stripe`
   - Event: `checkout.session.completed`
   - Copy the signing secret → save as `STRIPE_WEBHOOK_SECRET`

### 4. Set Up Gmail App Password (for invite emails)
1. Enable 2FA on your Gmail account
2. Go to [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)
3. Create an App Password for "Mail"
4. Save as `EMAIL_PASSWORD`, your Gmail address as `EMAIL_FROM`

### 5. Deploy to Railway
1. Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub
2. Select the `brotherhood-bot` repo
3. Add all environment variables from `.env.example`
4. Deploy — Railway gives you a public URL

### 6. Register the Telegram Webhook (one-time)
After deploying, set `PUBLIC_URL` in Railway to your app's URL, then visit:
```
https://your-app.railway.app/setup
```
This registers your server as the Telegram webhook endpoint.

### 7. Update the Landing Page Button
Change the "Join the Brotherhood" button on jaysocial.club to point to your Stripe Payment Link URL.

---

## Environment Variables

| Variable | Description |
|---|---|
| `STRIPE_SECRET_KEY` | Stripe secret key (sk_live_...) |
| `STRIPE_WEBHOOK_SECRET` | Stripe webhook signing secret (whsec_...) |
| `TELEGRAM_BOT_TOKEN` | Your bot token from BotFather |
| `TELEGRAM_GROUP_ID` | Your group's chat ID (negative number) |
| `TG_WEBHOOK_SECRET` | Any secret string to secure the Telegram webhook |
| `PUBLIC_URL` | Your Railway app's public URL |
| `EMAIL_FROM` | Gmail address to send invite emails from |
| `EMAIL_PASSWORD` | Gmail App Password |
| `COACHING_URL` | Your coaching apply URL (default: jaysocial.club/#apply) |

---

## Auto-Kick Logic

- Member joins via a valid one-time invite link → **verified instantly**
- Member joins via any other means → added to unverified queue + DM warning
- Every 6 hours: anyone unverified for **24+ hours** is banned then immediately unbanned
  (ban removes them; unban lets them rejoin once they pay)
