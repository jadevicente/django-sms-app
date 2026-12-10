<!--
=============================================================================
OWNER: M3 (Integration / QA) leads this file. Each member writes/checks the
part about their own area (M1 backend, M2 frontend, M3 TextBee + testing).
=============================================================================
-->

# Django SMS Sender (IT 120)

A Django web app that sends SMS to Philippine mobile numbers through the
[TextBee](https://textbee.dev) SMS gateway, using an Android phone as the gateway.
Logged-in group members type a recipient number and a message, the app checks
the input, hands the message to TextBee, and shows clear, color-coded feedback.
Every attempt is saved in an SMS History page with status tracking.

**Course:** IT 120 – Integrative Programming and Technologies

## Group members and responsibilities

| Member | Name | Responsibilities |
| --- | --- | --- |
| M1 – Backend | _Jade_ | Django project and settings, .env loading, SMSMessage model, views, URLs, login and access rules, daily limit, Django admin, video |
| M2 – Frontend / UX & Gateway Setup | _Candylyn_ | Send form and validation rules, templates, Bootstrap layout, CSS, JavaScript (counter, preview, spinner), status badges and colors; TextBee account, QR code / API key pairing on gateway phone, live gateway testing, video |
| M3 – Integration / QA | _Chique_ |TextBee service code, error and status mapping, connection check, automated tests, .env.example, README, video |

## Main features

- **Send SMS form:** recipient number, message, and a Send button
- **Input validation:** PH mobile numbers only (`09XXXXXXXXX`, `+639XXXXXXXXX`, `639XXXXXXXXX`, with or without spaces or dashes), all saved as `+639XXXXXXXXX`; the message is required and limited to 459 characters
- **TextBee integration:** the API key and device ID are read from `.env`
- **Error handling:** wrong or missing API key, no gateway phone, limit reached, no internet or timeout, provider rejection. Users see friendly messages; keys are never shown.
- **Status tracking:** Submitted → Sent → Delivered (or Failed). "Submitted" only means TextBee accepted the message. The app never claims delivery until the carrier confirms it.
- **Color-coded badges and alerts**, each with an icon and a word:
  - blue = Submitted
  - teal = Sent
  - green = Delivered
  - amber = Unknown
  - red = Failed / Not sent
- **SMS History:**
  - dashboard cards (Total, Delivered, Sent, Waiting, Failed)
  - status filter and number search
  - Refresh status button
  - Resend button for failed messages
  - an amber "phone may be offline" warning
- **Login and roles:**
  - no public sign-up
  - the admin sees every member's history; members see only their own
  - automatic logout after 30 minutes of inactivity
- **Daily limit per user:** 15 by default, with a "sends left today" indicator
- **UX extras:**
  - character counter with SMS parts (160 per SMS, 70 with emoji)
  - live phone preview
  - spinner and lock on the Send button (prevents double sends)
  - phone-friendly layout
 
## How it works

1. The user logs in and opens the Send page.
2. The user enters a recipient number and a message.
3. Django checks the input (`forms.py`).
4. The view checks the daily limit and calls TextBee (`services/textbee.py`).
5. The result is saved as an SMSMessage (`models.py`).
6. A colored alert shows on the page, and the History badge updates later (Submitted → Sent → Delivered).

## Technologies and dependencies

- Python 3.10 or newer, Django 5.2 LTS
- `requests` (calls the TextBee API), `python-dotenv` (reads `.env`), `whitenoise` (serves CSS/JS)
- Bootstrap 5.3 and Bootstrap Icons (loaded from a CDN)
- SQLite (built into Django)
- TextBee Android app on an OPPO CPH2637 (gateway phone)

Exact versions are in `requirements.txt`.

## Project structure (owner of each part)

```
sms_project/            M1  settings.py, urls.py (project config)
sms_app/
  models.py             M1  SMSMessage table + daily limit helpers
  views.py              M1  Send, History, Refresh status, Resend
  urls.py, admin.py     M1
  forms.py              M2  form + PH number / message rules
  templatetags/sms_ui.py M2 status badges, field error styling
  templates/            M2  base, login, send, history pages
  static/sms_app/       M2  style.css, app.js
  services/textbee.py   M3  TextBee API calls and error mapping
  context_processors.py M3  green/red TextBee connection dot
  tests.py              M3  automated tests
.env.example            M3  safe placeholder config
requirements.txt, .gitignore, manage.py   M1
```

## Installation and setup

```bash
# 1. Get the code
git clone <https://github.com/jadevicente/django-sms-app.git>
cd <django-sms-app>

# 2. Create and turn on a virtual environment
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 3. Install the packages
pip install -r requirements.txt

# 4. Create your own .env from the example, then fill it in (see below)
cp .env.example .env               # Windows: copy .env.example .env

# 5. Create the database tables
python manage.py migrate

# 6. Create the admin account (used to log in and to create member accounts)
python manage.py createsuperuser
```

## Configuring the SMS provider (TextBee)

1. On [textbee.dev](https://textbee.dev), create an account, verify your email, and add a device so you can scan its pairing QR code and generate an API key (do not share or expose the key).
2. On the gateway phone (OPPO CPH2637), install the TextBee Android APK, allow SMS permission, and scan the QR code from the dashboard to pair the device.
   - On Android 15 or 16, if the app was installed from an APK, first turn on **Allow restricted settings** for it.
   - Set TextBee's battery usage to **Unrestricted**.
   - Keep network connectivity active and make sure the active SIM has load.
3. Copy your device ID and API key from the TextBee dashboard into `.env` (never in GitHub, screenshots or the video):

```
TEXTBEE_API_KEY=your-textbee-api-key
TEXTBEE_DEVICE_ID=your-textbee-device-id
TEXTBEE_SIM_SLOT=            # blank = default SIM, 0 = SIM 1, 1 = SIM 2
```

4. Make a Django secret key and put it in `DJANGO_SECRET_KEY`:

```bash
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

## Running the app

```bash
python manage.py runserver
```

Open http://127.0.0.1:8000, log in, and send an SMS to an approved group member's number.
The admin creates member accounts at http://127.0.0.1:8000/admin/ (Users → Add user).

## Testing

### Automated tests

```bash
python manage.py test
```

The tests use fake TextBee replies, so no real SMS is sent. They cover:

- number and message rules
- every TextBee error (401, 400, 429, timeout, no internet, missing key)
- status mapping
- login redirect and wrong password
- member privacy and admin view
- the daily limit, refresh and resend

**Result: 35 tests, all passing.**

### Manual tests (with the real gateway phone)

| # | Test | Expected result | Result |
| --- | --- | --- | --- |
| 1 | Valid number and message | Green alert; History shows Submitted, then Sent or Delivered | Passed — message submitted (14 of 15 sends left today) and shown as Delivered in History and Admin |
| 2 | Empty number | Red error under the field; nothing sent | Passed — blocked send, showed "Enter the recipient's mobile number." in red under the field, and kept quota at 14 of 15 sends left today |
| 3 | Empty message | Red error under the field; nothing sent | Passed — blocked send, showed "Write a message before sending." in red under the field, and kept quota at 14 of 15 sends left today |
| 4 | Invalid number (`0917abc`, `02 8123 4567`) | Matching red error | Passed — entering non-numeric input (0909 ab26101) displayed "Numbers only, please." in red under the field and blocked sending |
| 5 | Wrong API key in `.env` | "SMS service isn't set up correctly"; key not shown | Passed — showed "SMS service isn't set up correctly. Contact the admin." in red, the key was not shown, and History logged Not sent |
| 6 | Missing API key | "SMS service isn't set up"; app does not crash | Passed — showed "SMS service isn't set up. Contact the admin." in red, the app did not crash, the navbar dot turned red, and History logged Not sent |
| 7 | No internet | "Couldn't reach the SMS service" | Passed — showed "Couldn't reach the SMS service. Check your connection.", kept quota at 13 of 15 sends left today, and logged Not sent with Resend in History |
| 8 | Gateway phone offline | Submitted, then amber "still waiting" note | Passed — hello, test 8 messages started in Waiting (2 waiting) and updated to Delivered (0 waiting, 4 delivered) after turning Wi-Fi back on |
| 9 | Refresh status | Badge changes to Sent / Delivered | Passed — status badges and summary cards updated to Delivered (4 delivered, 0 waiting) after reconnecting and refreshing |
| 10 | Daily limit reached | Send disabled; red "limit reached" | Covered by automated tests |
| 11 | Logged out, open a page | Redirected to login | Passed — opening /history/ while logged out redirected to /login/?next=/history/ and showed "Please log in to continue." |
| 12 | Member opens History | Sees only their own messages | Covered by automated tests |

## Security

- Secrets live only in `.env`, which `.gitignore` keeps out of GitHub. `.env.example` has placeholders only.
- Every form has Django's CSRF token.
- Every page requires login. Logout needs a POST.
- Error messages never show keys or raw TextBee replies.
- Set `DJANGO_DEBUG=False` for the final demo.
- Test only with the group's own numbers.
- If a key is ever committed by mistake, revoke it in TextBee right away.

## Known limitations

- "Delivered" depends on the carrier sending delivery reports, so some messages may stay at "Sent".
- Sending works only while the gateway phone is on, online and running TextBee.
- TextBee's free plan limits messages per day and per month.
- Statuses update on page load or Refresh. There are no live webhooks, because the app runs on a laptop.
- Only Philippine mobile numbers are supported.
