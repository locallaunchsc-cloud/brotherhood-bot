"""
main.py — Jay Fisher Social Brotherhood Bot
FastAPI server handling:
  POST /webhook/stripe    — Stripe checkout.session.completed
  POST /webhook/telegram  — Telegram bot updates (new members + commands)
  GET  /health            — Health check
  GET  /setup             — One-time: registers Telegram webhook with this server's URL
"""

import os
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import stripe
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from database import Database
from email_service import send_invite_email
from telegram_api import TelegramAPI

# ── Config ───────────────────────────────────────────────────────────────────
STRIPE_SECRET_KEY      = os.environ["STRIPE_SECRET_KEY"]
STRIPE_WEBHOOK_SECRET  = os.environ["STRIPE_WEBHOOK_SECRET"]
TELEGRAM_BOT_TOKEN     = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_GROUP_ID      = int(os.environ["TELEGRAM_GROUP_ID"])
PUBLIC_URL             = os.environ.get("PUBLIC_URL", "")  # e.g. https://xxx.railway.app
TG_WEBHOOK_SECRET      = os.environ.get("TG_WEBHOOK_SECRET", "brotherhood-secret")
COACHING_URL           = os.environ.get("COACHING_URL", "https://jaysocial.club/#apply")

stripe.api_key = STRIPE_SECRET_KEY

db  = Database("brotherhood.db")
tg  = TelegramAPI(TELEGRAM_BOT_TOKEN)
scheduler = AsyncIOScheduler(timezone="UTC")


# ── Lifespan ─────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.init()
    # Run auto-kick every 6 hours
    scheduler.add_job(auto_kick_unverified, "interval", hours=6,
                      id="auto_kick", replace_existing=True)
    scheduler.start()
    print("[BOOT] Brotherhood Bot online.")
    yield
    scheduler.shutdown()


app = FastAPI(title="Brotherhood Bot", lifespan=lifespan)


# ── Stripe Webhook ────────────────────────────────────────────────────────────
@app.post("/webhook/stripe")
async def stripe_webhook(
    request: Request,
    stripe_signature: str = Header(None, alias="stripe-signature"),
):
    payload = await request.body()

    try:
        event = stripe.Webhook.construct_event(
            payload, stripe_signature, STRIPE_WEBHOOK_SECRET
        )
    except stripe.error.SignatureVerificationError:
        raise HTTPException(status_code=400, detail="Invalid Stripe signature")
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    if event["type"] == "checkout.session.completed":
        session        = event["data"]["object"]
        customer_email = (session.get("customer_details") or {}).get("email")
        customer_name  = (session.get("customer_details") or {}).get("name", "Brother")
        session_id     = session["id"]

        print(f"[STRIPE] Payment from {customer_email} | session {session_id}")

        if customer_email:
            # Create a one-time Telegram invite link (expires in 7 days)
            invite_link = await tg.create_invite_link(
                chat_id=TELEGRAM_GROUP_ID,
                name=f"Brotherhood-{session_id[:8]}",
                member_limit=1,
                expire_date=int(time.time()) + 86400 * 7,
            )

            if invite_link:
                await db.add_payment(
                    session_id=session_id,
                    email=customer_email,
                    name=customer_name,
                    invite_link=invite_link,
                )
                await send_invite_email(customer_email, customer_name, invite_link)
                print(f"[STRIPE] Invite sent to {customer_email}: {invite_link}")
            else:
                print(f"[STRIPE] ERROR: Failed to create invite link for {customer_email}")

    return JSONResponse({"status": "ok"})


# ── Telegram Webhook ──────────────────────────────────────────────────────────
@app.post("/webhook/telegram")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str = Header(None),
):
    # Verify secret token
    if x_telegram_bot_api_secret_token != TG_WEBHOOK_SECRET:
        raise HTTPException(status_code=403, detail="Invalid secret token")

    update = await request.json()

    # ── New Member Joining ────────────────────────────────────────────────────
    if "chat_member" in update:
        cm         = update["chat_member"]
        new_member = cm.get("new_chat_member", {})
        new_status = new_member.get("status")
        user       = new_member.get("user", {})
        user_id    = user.get("id")
        username   = user.get("username", "")
        first_name = user.get("first_name", "Brother")
        invite_obj = cm.get("invite_link")
        invite_url = invite_obj.get("invite_link") if invite_obj else None

        if new_status == "member" and user_id:
            verified = False

            if invite_url:
                payment = await db.get_payment_by_invite(invite_url)
                if payment:
                    verified = True
                    await db.verify_member(
                        telegram_user_id=user_id,
                        email=payment["email"],
                        first_name=first_name,
                        username=username,
                        joined_at=datetime.now(timezone.utc),
                    )
                    await db.mark_invite_used(invite_url)
                    print(f"[TG] Verified new member: {first_name} ({user_id})")

                    # Welcome in group
                    await tg.send_message(
                        chat_id=TELEGRAM_GROUP_ID,
                        text=(
                            f"🔥 *{first_name} just joined the Brotherhood.*\n\n"
                            "Welcome. Get started:\n"
                            "→ /challenge — this week's mission\n"
                            "→ /rules — know the code\n\n"
                            "Post your first win this week. Don't lurk."
                        ),
                    )
                    # Private DM
                    try:
                        await tg.send_message(
                            chat_id=user_id,
                            text=(
                                f"Hey {first_name} — payment confirmed. You're verified. ✓\n\n"
                                "Quick start:\n"
                                "• /challenge — this week's social mission\n"
                                "• /rules — community code of conduct\n"
                                "• /coaching — ready to go deeper with Jay?\n\n"
                                "Don't lurk. Post your first win this week. That's your homework."
                            ),
                        )
                    except Exception:
                        pass  # User may have DMs disabled

            if not verified:
                # Joined without a valid invite — add to kick queue
                await db.add_unverified(
                    telegram_user_id=user_id,
                    username=username,
                    first_name=first_name,
                    joined_at=datetime.now(timezone.utc),
                )
                print(f"[TG] Unverified join: {first_name} ({user_id})")
                try:
                    await tg.send_message(
                        chat_id=user_id,
                        text=(
                            f"Hey {first_name} — we couldn't verify your payment.\n\n"
                            "If you paid, reply here with your receipt and we'll fix it.\n"
                            f"If you haven't paid yet: {COACHING_URL}\n\n"
                            "You have *24 hours* before you're removed automatically."
                        ),
                    )
                except Exception:
                    pass

    # ── Bot Commands ──────────────────────────────────────────────────────────
    if "message" in update:
        message    = update["message"]
        text       = message.get("text", "")
        chat_id    = message["chat"]["id"]
        first_name = message.get("from", {}).get("first_name", "Brother")

        cmd = text.split()[0].split("@")[0].lower() if text.startswith("/") else ""

        responses = {
            "/challenge": (
                "💪 *This Week's Challenge*\n\n"
                "Approach 3 strangers today. No opener, no line — just a direct, genuine "
                "observation. Hold eye contact for one beat longer than feels comfortable.\n\n"
                "Post your result here by Friday. Even if it crashed. "
                "*Especially* if it crashed.\n\n— Jay"
            ),
            "/rules": (
                "📋 *Brotherhood Code*\n\n"
                "1. No manipulation tactics or toxic game\n"
                "2. Post wins AND losses — both build the group\n"
                "3. Real feedback only — no empty hype\n"
                "4. No promo, spam, or link drops\n"
                "5. What's said here stays here\n"
                "6. Do the challenges — lurkers get nothing\n\n"
                "Break the code = removal. No warnings."
            ),
            "/coaching": (
                "🎯 *Work with Jay*\n\n"
                "• Foundations 1-on-1 — $150/month\n"
                "  30-min bi-weekly sessions, WhatsApp check-ins\n\n"
                "• Private 1-on-1 — $300/month\n"
                "  Weekly 60-min deep-dives, full curriculum, video review\n\n"
                "• Live Bootcamp — $2,000 / 3 days\n"
                "  In-field immersion, max 8 men, worldwide\n\n"
                f"Apply: {COACHING_URL}"
            ),
            "/bootcamp": (
                "🌍 *Live Bootcamp*\n\n"
                "3 days. Real world. Small group (max 8 men).\n\n"
                "Past locations: US, UK, Thailand, Brazil, UAE, Portugal.\n\n"
                "Next date: *Coming Soon* — Brotherhood members get first access.\n\n"
                f"Apply for waitlist: {COACHING_URL}"
            ),
            "/wins": (
                "🏆 *Drop Your Wins*\n\n"
                "Post your social win for the week — big or small.\n"
                "Started a conversation? Post it. Held eye contact? Post it. "
                "Got a number? Post it.\n\n"
                "Progress over perfection. Always."
            ),
            "/resources": (
                "📚 *Resources*\n\n"
                "YouTube: youtube.com/@JayFisherSocial\n"
                "Website: jaysocial.club\n\n"
                "More drops coming weekly. Stay active."
            ),
        }

        if cmd in ("/start", "/help"):
            await tg.send_message(
                chat_id=chat_id,
                text=(
                    "👊 *Brotherhood Commands*\n\n"
                    "/challenge — This week's social mission\n"
                    "/wins — Drop your wins\n"
                    "/rules — Community code\n"
                    "/coaching — Work with Jay\n"
                    "/bootcamp — Next live event\n"
                    "/resources — Links and guides\n"
                    "/help — This menu"
                ),
            )
        elif cmd in responses:
            await tg.send_message(chat_id=chat_id, text=responses[cmd])

    return JSONResponse({"status": "ok"})


# ── One-Time Setup Endpoint ────────────────────────────────────────────────────
@app.get("/setup")
async def setup_webhook():
    """
    Hit this URL once after deploying to register the Telegram webhook.
    Requires PUBLIC_URL env var to be set.
    """
    if not PUBLIC_URL:
        return JSONResponse({"error": "PUBLIC_URL not set"}, status_code=400)

    webhook_url = f"{PUBLIC_URL.rstrip('/')}/webhook/telegram"
    await tg.set_webhook(webhook_url, secret_token=TG_WEBHOOK_SECRET)
    me = await tg.get_me()
    return JSONResponse({
        "status": "webhook registered",
        "bot": me.get("username"),
        "webhook_url": webhook_url,
    })


# ── Health Check ──────────────────────────────────────────────────────────────
@app.get("/health")
async def health():
    return {
        "status": "alive",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# ── Auto-Kick Job ─────────────────────────────────────────────────────────────
async def auto_kick_unverified():
    """Runs every 6 hours. Kicks members who joined 24+ hours ago without payment."""
    cutoff  = datetime.now(timezone.utc) - timedelta(hours=24)
    members = await db.get_unverified_before(cutoff)

    if not members:
        print("[KICK] No unverified members to remove.")
        return

    print(f"[KICK] Removing {len(members)} unverified member(s).")
    for member in members:
        uid        = member["telegram_user_id"]
        first_name = member.get("first_name", "Member")
        success    = await tg.kick_member(TELEGRAM_GROUP_ID, uid)
        if success:
            await db.remove_unverified(uid)
            print(f"[KICK] Removed {first_name} ({uid})")
        else:
            print(f"[KICK] Failed to remove {first_name} ({uid})")
