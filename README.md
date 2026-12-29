# My Business Padi — WhatsApp Sales Tracker

A Python + FastAPI backend that connects **Meta WhatsApp Cloud API** to **Google Sheets** so you can log sales via WhatsApp (using quick commands or natural language) and retrieve live reports anytime.

---

## Features

- **Log Sales via Command or Natural Language:**
  - Command: `sale 2 Sneakers $120` or `sale 2 Sneakers @ $60 via Card to John`
  - Pipe format: `sale Coffee | 3 | @5 | Cash | Walk-in | Morning order`
  - Natural language (with Gemini API key): _"Sold 2 hoodies to Mike for $90 via Zelle"_
- **Retrieve Data Instantly in WhatsApp:**
  - `today`, `week`, `month`, `all` — Revenue, unit count, top items, and payment breakdown
  - `recent` / `recent 10` — Latest transactions
  - `search <item or customer>` — Filter matching sales
  - `undo` — Remove the last logged sale
- **All Fields Tracked in Google Sheets:**
  - `Date | Time | Item | Quantity | Unit Price | Total | Payment Method | Customer | Notes | Logged By`
- **US Defaults:** `$` currency symbol and `America/New_York` timezone (configurable in `.env`).

---

## Setup Guide

### 1. Create a Virtual Environment & Install Dependencies
```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Google Sheets Setup (Service Account)
1. Go to [Google Cloud Console](https://console.cloud.google.com/) and create/select a project.
2. Enable the **Google Sheets API**.
3. Create a **Service Account**, generate a JSON key, and save it as `service_account.json` in the project root.
4. Create a new Google Sheet, copy its **Spreadsheet ID** from the URL (`https://docs.google.com/spreadsheets/d/<SPREADSHEET_ID>/edit`).
5. **Share** the Google Sheet with the Service Account's `client_email` (give it **Editor** access).

### 3. Meta WhatsApp Cloud API Setup
1. Go to [Meta for Developers](https://developers.facebook.com/), create an App, and add the **WhatsApp** product.
2. Copy your **Temporary/Permanent Access Token**, **Phone Number ID**, and **App Secret**.
3. Configure `.env`:
   ```bash
   cp .env.example .env
   ```
   Fill in `WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `GOOGLE_SHEET_ID`, and optionally `GEMINI_API_KEY`.

### 4. Run Locally & Expose Webhook
```bash
uvicorn app.main:app --reload --port 8000
```
In another terminal, expose port `8000` with `ngrok` (or Cloudflare Tunnel):
```bash
ngrok http 8000
```
In Meta Developer Dashboard → **WhatsApp > Configuration > Webhook**:
- **Callback URL:** `https://<your-ngrok-domain>/webhook`
- **Verify Token:** the `WHATSAPP_VERIFY_TOKEN` from your `.env`
- Subscribe to the **`messages`** webhook field.

---

## Running Tests
```bash
pytest
```
