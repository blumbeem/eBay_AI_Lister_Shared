# eBay AI Lister

An AI-powered eBay listing assistant that generates SEO-optimized titles, descriptions, and category suggestions from images and notes using Google's Gemini API.

## Features
- **AI Analysis**: Captures item details directly from photos or barcodes using Google Gemini.
- **Automated Metadata**: Generates eBay-compliant aspects, conditions, and categories.
- **Smart Category Resolution**: Automatically resolves non-leaf category IDs via eBay's Taxonomy API.
- **Aspect Sanitization**: Enforces eBay's single-value and 65-char limits on Item Specifics.
- **Direct Publishing**: One-click listing to your eBay account via the Inventory API.
- **Error Transparency**: Shows actual eBay API errors on publish failure for easy debugging.
- **Mobile Friendly**: Designed to be used on your phone via a web browser.

---

## Setup Guide

### 1. Prerequisites
- Python 3.9+
- A Google Cloud account (for Gemini)
- An eBay Developer account

### 2. eBay Developer Account Setup
1. Go to the [eBay Developers Program](https://developer.ebay.com/) and sign in.
2. Create a set of **Production Keys** (App ID, Cert ID, Dev ID).
3. Under "User Tokens", click on "Get a User Token". 
4. Configure your **RuName (Redirect URL Name)**. This is usually your domain name or a specific eBay-provided string if you use their default redirect.
5. In your `.env` file, fill in the corresponding `EBAY_PROD_*` fields.

### 3. Gemini API Account Setup
1. Go to [Google AI Studio](https://aistudio.google.com/).
2. Click on "Get API Key" and create a new key.
3. Add this key to your `.env` file as `GEMINI_API_KEY`.

### 4. eBay Business Policies
eBay requires you to stay within your "Business Policies" for shipping and payments.
1. Navigate to your **eBay Account Settings > Business Policies**.
2. **Easy Way**: Once the app is running and you've logged in via "Login with eBay", you can click the **"Load from eBay"** link in the review section. This will pull your active policy IDs directly from your account.
3. **Manual Way**: Enter the numeric IDs directly into the app's UI or your `.env` file.

### 5. Local Installation
1. Clone this repository.
2. Create a virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Copy `example.env` to `.env` and fill in your keys:
   ```bash
   cp example.env .env
   ```

### 6. Linking and Running
1. Start the server:
   ```bash
   python main.py
   ```
2. Open `http://localhost:8000` in your browser.
3. Click "Login with eBay" to authorize the app. This will save an `ebay_tokens.json` file locally.
4. **Important**: Never share your `ebay_tokens.json` or `.env` files.

---

## How It Works

1. **Capture**: Take a photo or upload images of your item, add notes.
2. **Generate**: Gemini analyzes the image and generates a complete eBay listing (title, description, category, price, item specifics).
3. **Review**: Edit any field in the review form before publishing.
4. **Publish**: The backend validates aspects (single-value enforcement, 65-char limits), auto-resolves non-leaf categories via eBay Taxonomy API, then publishes through the Inventory API pipeline (Create Inventory Item → Create Offer → Publish).

## Technical Details
This app uses:
- **FastAPI**: Backend web framework.
- **Google GenAI SDK (Gemini)**: For image analysis and text generation.
- **eBay Inventory API**: For creating and publishing listings.
- **eBay Taxonomy API**: For automatic leaf category resolution.
- **eBay Picture Services (EPS)**: For image hosting.
- **SlowAPI**: For basic rate limiting.
