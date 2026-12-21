# Owner Manual — your AI salesperson, day to day

Your bot, "Ada" by default, chats with customers on Telegram day and night. It knows your products, today's gold rates and your shop's rules. It **always asks you** before it does anything that needs a human.

You can manage it from two places:
- **the dashboard** in your browser (works on a phone too)
- **your own Telegram chat** with the bot

**Getting around:**
- On first use, the **Dashboard** shows a *Get your shop ready* checklist. Each step links straight to the right page.
- Press **Ctrl K** (⌘K on Mac) or tap the 🔍 icon on your phone, type a few letters such as "fees" or "bank", and press Enter to jump there.
- On a phone, the bottom bar has Home, Rates, Products and Chats. **More** opens everything else.

---

## Every morning: set today's gold rates (1 minute)

Prices for "calculated" products use **today's** rate. If you forget, the bot will not guess. It tells customers you will confirm the price, and it reminds you.

**From the dashboard:** open **Gold rates**, type the price per gram for each karat, then press **Save today's rates**.
- If a rate moved more than 10% since yesterday, the dashboard asks you to confirm. This catches typos such as 9500 instead of 95000.
- The chart shows how rates have moved over time.

**From Telegram:** send the bot one message for each karat:

```
/rate 21k 95000
/rate 18k 81000
```

Send `/rates` to see today's rates.

At **8am** the bot reminds you if today's rates are missing.

---

## Adding and editing products

Go to **Products → Add product**.

1. Give the product a name, category and karat. Add tags such as "wedding" or "chain".
2. Choose how it is priced:
   - **Calculated:** weight (g) × today's rate + workmanship fee. This updates by itself every day.
   - **Fixed price:** you set the exact price.
   - **Price on request:** the bot never quotes a price. It asks you instead.
3. You can also set:
   - a **sale price** with an end date
   - a **floor price**, the lowest you will ever accept (the bot never reveals it)
   - a **stock** count
4. Add **up to 6 photos**. Drag them to change the order. The first photo is the one customers see first.
5. Watch the **live price preview** on the right. It is exactly what the bot will quote today.
6. The **Preview** button (bot icon) shows how Ada will describe the product.

Other tools:
- **Bulk actions:** select several products to change price, stock or category, or to archive them.
- **CSV import/export:** edit many products in a spreadsheet, then import them back.
- **Duplicate:** a quick start for a similar item.
- **Catalogue PDF:** downloads a customer catalogue with your products grouped by category (rings, chains, earrings…), with photos and **today's** prices. Set today's gold rates first: without them, calculated items show "Ask us for today's price". Sold-out and archived items are left out. Your floor prices and AI notes never appear in it.

When something you sell comes **back in stock**, customers who asked about it are messaged automatically.

---

## Teaching the AI

Open **Teach the AI**.
- **Knowledge sections:** about the shop, opening hours, location, delivery, payment, authenticity, policies, and **things the bot must never say**. Write them in plain sentences, as you would explain them to a new staff member.
- **FAQs:** a question and the exact answer you want. Drag them to change the order.

Then open **AI settings & test**. There you can change:
- the bot's name and tone
- whether it replies in Pidgin when the customer does
- opening hours and the after-hours message
- the **maximum automatic discount**
- which orders always need you
- follow-up timing
- **voice notes:** whether the bot listens to customers' voice notes, whether it answers voice notes with a voice note, which voice it uses, and the longest voice note it will listen to

When a customer sends a voice note, the bot writes down what they said (you'll see it with a 🎤 and a play button in **Conversations**) and answers. If voice replies are on, it answers straight back with a voice note. Very long answers also get the full text after the voice note, and if a voice note can't be made, the bot sends the answer as text instead. You can always read what it said in **Conversations**. The written-down version can have small mistakes, so the bot double-checks important details such as karat, weight and budget. To try it yourself, send `/customer` to the bot and record a voice note.

### How the bot bargains
Customers can haggle and the bot haggles back, always inside your limits:
- **Lowest price on an item:** its **floor price**, if you set one on the product. Otherwise today's price minus your **maximum automatic discount** (AI settings).
- **Price cuts are only for full payment.** The bot uses this as its lever ("pay in full and I can do ₦…").
- **It comes down in small steps** (for example ₦650,000 → ₦642,500 → ₦635,500 → its lowest) and only calls a price its "best price" when it really is.
- **It never goes below your limit and never mentions a floor price.** If a customer still wants less, it offers a cheaper piece or asks you for approval.
- **When someone says "I'll get back to you",** it asks what's holding them back and schedules a friendly follow-up.
- **When someone says "not interested",** it asks once what changed and makes one last tailored offer. If they say no again, it thanks them, marks them as lost and stops selling to them.

Use the **Test chat** on the same page to check the bot. Test chats never reach real customers.

---

## Approvals: the bot asks, you decide

The bot creates an approval request when:
- a customer is ready to pay and needs your **bank details**
- an order is **above your large-order limit**
- someone asks for a **discount**
- an item is **price on request** or needs a **custom quote**

You get a Telegram message with buttons:

| Button | What happens |
|---|---|
| ✅ **Approve** | The bot carries on. For example, it sends your bank details and the order moves to *awaiting payment*. |
| ❌ **Decline** | The bot politely tells the customer. |
| 💬 **I'll reply myself** | The bot pauses for that customer, and anything you type next goes straight to them. Send `/done` to hand back to the bot. |

The same requests appear on the dashboard under **Approvals**. Deciding in one place updates the other.

For a custom quote or price on request, type the **amount** before you approve.

---

## Taking over a conversation

Open **Conversations** and pick a customer to see the chat live.
- Turn on **Take over** to stop the AI for this customer. Then type your replies in the box, and they go out from the bot.
- Turn it off to hand back to the AI.
- The side panel shows:
  - the customer's stage: new, interested, negotiating, ordered or paid
  - their budget and favourite karat
  - their birthday
  - the notes the AI has saved about them

You can edit any of these.

---

## Orders and payments

**Orders** lists every order with its status.

1. The customer pays into your account. Check your bank app.
2. Open the order and press **Mark as paid**. This:
   - sends the customer a receipt
   - reduces stock
   - schedules a thank-you message
3. Move the order on to *ready*, *delivered* and *completed* as it progresses.

> The bot **never** marks anything as paid by itself. Only you can.

---

## Follow-ups (automatic)

| When | Message |
|---|---|
| 1 day and 3 days after a customer goes quiet | A friendly nudge, at most 2 per customer |
| A few days after delivery | A thank-you |
| A week before a saved birthday | A birthday message |
| An item comes back in stock | A note to customers who asked about it |

When a customer replies, any waiting nudges are cancelled. If a customer sends **STOP**, they get no more messages. They can send `/start` to receive them again.

You can see and cancel any upcoming follow-up under **Follow-ups**.

---

## Reports and the evening summary

- **Dashboard:** today's sales, active chats, waiting approvals, missing rates, and a 14-day chart.
- **Reports:** revenue, orders, conversion, top products and **questions the AI could not answer**. Add those questions to Teach the AI.
- At **9pm** the bot sends you a summary on Telegram. Send `/summary` to get one at any time.

---

## Your team and security

**Settings → Team:** add staff.
- **Staff** can chat with customers, manage products and handle orders.
- Only the **Owner** can:
  - change rates, bank details or settings
  - make approval decisions
  - see the audit log

**Settings → Account & security:** turn on **two-factor authentication**. Scan the QR code with Google Authenticator or Authy.

**Login protection:**
- After 5 wrong passwords, an account is locked for 15 minutes.
- If you forget your password, use **Forgot password**. The reset link goes to your email if email is set up, otherwise to your Telegram.

**Audit & errors** shows who changed what and when, and any technical errors.

---

## AI keys: when one runs out, paste another

The bot's AI needs a key from an AI provider (Groq is free). Free keys have daily limits. When one is used up, you don't need to touch any files:

1. Get a new key, for example at console.groq.com → API Keys.
2. On the dashboard, open **Settings → AI keys**.
3. Choose the provider, paste the key, and click **Check & add key**. The key is checked first, then used straight away. No restart is needed.

How it works:
- **Order:** the bot uses the first working key in the list, from top to bottom. New keys go to the top, and you can reorder them with the arrows.
- **Used-up keys:** the bot moves to the next key automatically. The used-up key shows "Used up for now" and is tried again once its limit resets.
- **Rejected keys** are skipped. Delete them, or click **Test** after fixing the problem.
- **Security:** keys are stored encrypted and only shown as their first and last four characters. Only the owner can see this tab.
- **Fresh limits:** a new key from the **same** Groq account shares that account's daily limit. For fresh limits, use a key from a different account.
- **Older keys:** keys in `backend/.env` still work and are tried after the dashboard keys.

---

## Telegram commands (from your own chat)

| Command | Does |
|---|---|
| `/rate 21k 95000` | Set today's rate for a karat |
| `/rates` | Show today's rates |
| `/summary` | Today's summary now |
| `/done` | Stop replying yourself and hand the chat back to the bot |
| `/customer` | Test mode: chat with the bot from your own Telegram as if you were a customer. Your owner chat normally doesn't get AI replies |
| `/owner` | Leave customer test mode |

---

## If something goes wrong

- **The bot is not replying:**
  1. Check **Audit & errors**.
  2. Check that today's rates are set.
  3. Check that the customer is not under **Take over**.

  If the AI service is down, customers receive a polite "we'll get back to you shortly" message and you are told.
- **A wrong price:** check today's rate, then the product's weight, workmanship fee and sale price. The live preview on the product page shows exactly what the bot uses.
- **Restoring data:** see [BACKUP_RESTORE.md](BACKUP_RESTORE.md).
