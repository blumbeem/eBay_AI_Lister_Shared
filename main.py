from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Body, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn
from typing import List, Optional
import uuid
import os
import json
import base64
import requests
import io
import urllib.parse
from PIL import Image, ImageOps
from dotenv import load_dotenv
from google import genai
from google.genai import types
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from schemas import format_gemini_output_for_ebay

# Load environment variables from .env file
load_dotenv(".env", override=True)

# Client Configuration
api_key = os.environ.get("GEMINI_API_KEY")
EBAY_ENV = os.environ.get("EBAY_ENV", "production").lower()

if EBAY_ENV == "production":
    EBAY_APP_ID = os.environ.get("EBAY_PROD_APP_ID")
    EBAY_CERT_ID = os.environ.get("EBAY_PROD_CERT_ID")
    EBAY_RU_NAME = os.environ.get("EBAY_PROD_RU_NAME")
    EBAY_OAUTH_URL = "https://auth.ebay.com/oauth2/authorize"
    EBAY_TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
    EBAY_API_BASE = "https://api.ebay.com"
else:
    EBAY_APP_ID = os.environ.get("EBAY_SANDBOX_APP_ID")
    EBAY_CERT_ID = os.environ.get("EBAY_SANDBOX_CERT_ID")
    EBAY_RU_NAME = os.environ.get("EBAY_SANDBOX_RU_NAME")
    EBAY_OAUTH_URL = "https://auth.sandbox.ebay.com/oauth2/authorize"
    EBAY_TOKEN_URL = "https://api.sandbox.ebay.com/identity/v1/oauth2/token"
    EBAY_API_BASE = "https://api.sandbox.ebay.com"

EBAY_SCOPES = "https://api.ebay.com/oauth/api_scope https://api.ebay.com/oauth/api_scope/sell.inventory https://api.ebay.com/oauth/api_scope/sell.account.readonly"

app = FastAPI(title="eBay AI Lister", description="Automated eBay listings with Gemini API")

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.mount("/static", StaticFiles(directory="static"), name="static")

# --- Helper Functions ---

def fetch_wikimedia_image(search_term: str) -> str:
    """Queries Wikimedia public API for a fallback image matching the title."""
    try:
        words = search_term.replace("-", " ").replace("&", " ").split()
        stop_words = ["vintage", "rare", "new", "used", "working", "tested", "bundle", "with", "and", "controller", "console", "game", "system"]
        core_words = [w for w in words if w.lower() not in stop_words]
        query = " ".join(core_words[:2]) if core_words else " ".join(words[:2])
        
        url = "https://en.wikipedia.org/w/api.php"
        params = {
            "action": "query", "format": "json", "prop": "pageimages",
            "generator": "search", "gsrsearch": query, "gsrlimit": 3, "pithumbsize": 1000
        }
        headers = {"User-Agent": "eBay_AI_Lister/1.0"}
        response = requests.get(url, params=params, headers=headers, timeout=5)
        data = response.json()
        pages = data.get("query", {}).get("pages", {})
        for page_id in pages:
            thumbnail = pages[page_id].get("thumbnail", {}).get("source")
            if thumbnail: return thumbnail
    except Exception as e:
        print(f"Wikimedia fetch failed: {e}")
    return "https://via.placeholder.com/1000x1000.png?text=No+Image+Provided"

def upload_to_eps(jpeg_bytes: bytes) -> Optional[str]:
    """Uploads a JPEG image to eBay Picture Services."""
    try:
        if not os.path.exists("ebay_tokens.json"): return None
        with open("ebay_tokens.json", "r") as f:
            tokens = json.load(f)
        access_token = tokens.get("access_token")
        if not access_token: return None
        
        xml_payload = """<?xml version="1.0" encoding="utf-8"?>
<UploadSiteHostedPicturesRequest xmlns="urn:ebay:apis:eBLBaseComponents">
  <ExtensionInDays>30</ExtensionInDays>
</UploadSiteHostedPicturesRequest>"""

        files = {
            'XML Payload': (None, xml_payload, 'text/xml'),
            'dummy': ('image.jpg', jpeg_bytes, 'image/jpeg')
        }
        headers = {
            "X-EBAY-API-SITEID": "0",
            "X-EBAY-API-COMPATIBILITY-LEVEL": "967",
            "X-EBAY-API-CALL-NAME": "UploadSiteHostedPictures",
            "X-EBAY-API-IAF-TOKEN": access_token
        }
        resp = requests.post("https://api.ebay.com/ws/api.dll", headers=headers, files=files, timeout=30)
        if resp.status_code == 200 and "<FullURL>" in resp.text:
            return resp.text.split("<FullURL>")[1].split("</FullURL>")[0]
    except Exception as e:
        print(f"EPS Upload Failed: {e}")
    return None

def resolve_leaf_category(category_id: str, title: str, headers: dict) -> str:
    """
    Checks if a category is a leaf via eBay Taxonomy API.
    If not, uses get_category_suggestions with the title to find the correct leaf.
    Returns the resolved leaf category ID, or the original if already a leaf or lookup fails.
    """
    TREE_ID = "0"  # eBay US category tree
    try:
        cat_url = f"{EBAY_API_BASE}/commerce/taxonomy/v1/category_tree/{TREE_ID}/get_category_subtree?category_id={category_id}"
        cat_resp = requests.get(cat_url, headers={"Authorization": headers["Authorization"], "Accept": "application/json"}, timeout=5)
        if cat_resp.status_code == 200:
            root = cat_resp.json().get("categorySubtreeNode", {})
            if not root.get("childCategoryTreeNodes"):
                return category_id
            print(f"[taxonomy] Category {category_id} ({root.get('category', {}).get('categoryName', '?')}) is not a leaf.")

        if title:
            suggest_url = f"{EBAY_API_BASE}/commerce/taxonomy/v1/category_tree/{TREE_ID}/get_category_suggestions?q={urllib.parse.quote(title[:100])}"
            suggest_resp = requests.get(suggest_url, headers={"Authorization": headers["Authorization"], "Accept": "application/json"}, timeout=5)
            if suggest_resp.status_code == 200:
                suggestions = suggest_resp.json().get("categorySuggestions", [])
                if suggestions:
                    leaf = suggestions[0]["category"]
                    print(f"[taxonomy] Resolved to leaf: {leaf['categoryId']} ({leaf['categoryName']})")
                    return leaf["categoryId"]
    except Exception as e:
        print(f"[taxonomy] Lookup failed (non-fatal): {e}")
    return category_id

def refresh_ebay_token():
    """Attempts to refresh the eBay OAuth access token."""
    try:
        if not os.path.exists("ebay_tokens.json"): return
        with open("ebay_tokens.json", "r") as f:
            tokens = json.load(f)
        refresh_token = tokens.get("refresh_token")
        if not refresh_token: return
        
        auth_str = f"{EBAY_APP_ID}:{EBAY_CERT_ID}"
        b64_auth = base64.b64encode(auth_str.encode()).decode()
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Authorization": f"Basic {b64_auth}"
        }
        payload = {"grant_type": "refresh_token", "refresh_token": refresh_token}
        response = requests.post(EBAY_TOKEN_URL, headers=headers, data=payload)
        if response.status_code == 200:
            new_tokens = response.json()
            tokens["access_token"] = new_tokens["access_token"]
            if "refresh_token" in new_tokens: tokens["refresh_token"] = new_tokens["refresh_token"]
            with open("ebay_tokens.json", "w") as f: json.dump(tokens, f)
    except Exception as e:
        print(f"Error during auto-refresh: {e}")

# --- API Routes ---

@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    refresh_ebay_token()
    try:
        with open("templates/index.html", "r") as f:
            return HTMLResponse(content=f.read())
    except FileNotFoundError:
        return HTMLResponse(content="<h1>Error: templates/index.html not found</h1>", status_code=404)

@app.get("/login/ebay")
async def login_ebay():
    if not EBAY_APP_ID or not EBAY_RU_NAME:
        raise HTTPException(status_code=500, detail="eBay Developer keys not configured in .env")
    scopes = urllib.parse.quote(EBAY_SCOPES)
    authorize_url = f"{EBAY_OAUTH_URL}?client_id={EBAY_APP_ID}&response_type=code&redirect_uri={EBAY_RU_NAME}&scope={scopes}&prompt=login"
    return RedirectResponse(url=authorize_url)

@app.get("/callback/ebay")
async def callback_ebay(code: str):
    auth_str = f"{EBAY_APP_ID}:{EBAY_CERT_ID}"
    b64_auth = base64.b64encode(auth_str.encode()).decode()
    headers = {"Content-Type": "application/x-www-form-urlencoded", "Authorization": f"Basic {b64_auth}"}
    payload = {"grant_type": "authorization_code", "code": code, "redirect_uri": EBAY_RU_NAME}
    response = requests.post(EBAY_TOKEN_URL, headers=headers, data=payload)
    if response.status_code == 200:
        with open("ebay_tokens.json", "w") as f: json.dump(response.json(), f)
        return {"status": "success", "message": "Authenticated. You may close this tab."}
    raise HTTPException(status_code=response.status_code, detail=f"Token exchange failed: {response.text}")

@app.get("/ebay-policies")
async def get_ebay_policies():
    if not os.path.exists("ebay_tokens.json"): return {"status": "error", "message": "Not authenticated"}
    with open("ebay_tokens.json", "r") as f: tokens = json.load(f)
    access_token = tokens.get("access_token")
    headers = {"Authorization": f"Bearer {access_token}", "Content-Language": "en-US", "Accept": "application/json"}
    policies = {"fulfillment": [], "payment": [], "return": []}
    try:
        for p_type in ["fulfillment", "payment", "return"]:
            res = requests.get(f"{EBAY_API_BASE}/sell/account/v1/{p_type}_policy?marketplace_id=EBAY_US", headers=headers, timeout=10)
            if res.status_code == 200: policies[p_type] = res.json().get(f"{p_type}Policies", [])
    except Exception as e: print(f"Failed to fetch policies: {e}")
    return {"status": "success", "policies": policies}

@app.post("/upload")
@limiter.limit("10/minute")
async def upload_item(request: Request, images: List[UploadFile] = File(...), notes: Optional[str] = Form(None)):
    if not os.environ.get("GEMINI_API_KEY"): raise HTTPException(status_code=500, detail="Gemini API Key missing")
    try:
        client = genai.Client()
        model_name = 'gemini-2.5-flash'
        prompt = f"""Analyze this item to create an eBay listing.
Notes: {notes or 'None'}
Return a JSON object with these keys:
- title: SEO-optimized eBay title (max 80 chars)
- description: HTML formatted description
- aspects: dict of string lists for eBay Item Specifics. Single-value fields (Brand, Color, Size, Material, Type) MUST have exactly ONE value. Each value ≤65 chars. Only include Certification for coins/bullion.
- condition: e.g. "USED_EXCELLENT", "NEW"
- conditionDescription: short text (never empty)
- categoryId: eBay LEAF category ID (most specific subcategory, not a parent)
- price: string like "150.00"
- quantity: 1
Return ONLY valid JSON."""
        contents = [prompt]
        eps_urls = []
        if images:
            for img in images:
                img_bytes = await img.read()
                try:
                    pil_img = ImageOps.exif_transpose(Image.open(io.BytesIO(img_bytes))).convert('RGB')
                    img_byte_arr = io.BytesIO()
                    pil_img.save(img_byte_arr, format='JPEG', quality=95)
                    eps_url = upload_to_eps(img_byte_arr.getvalue())
                    if eps_url: eps_urls.append(eps_url)
                    if len(eps_urls) == 1: contents.append(pil_img)
                except: pass
        final_contents = contents if len(contents) > 1 else contents[0]
        response = client.models.generate_content(model=model_name, contents=final_contents, config=types.GenerateContentConfig(response_mime_type="application/json"))
        gemini_data = json.loads(response.text)
        fallback_url = fetch_wikimedia_image(gemini_data.get("title", "")) if len(eps_urls) == 0 else None
        return {"status": "success", "gemini_data": gemini_data, "fallback_image_url": fallback_url, "eps_urls": eps_urls}
    except Exception as e: raise HTTPException(status_code=500, detail=f"Gemini processing failed: {e}")

@app.post("/publish-ebay")
@limiter.limit("5/minute")
async def publish_to_ebay(request: Request, gemini_data: dict = Body(...), image_urls: List[str] = Body([]), format: str = Body("FIXED_PRICE"), shipping_cost: str = Body("0.00"), weight_lbs: int = Body(0), weight_oz: int = Body(0), dim_l: int = Body(1), dim_w: int = Body(1), dim_h: int = Body(1), fulfillment_policy_id: str = Body(None), payment_policy_id: str = Body(None), return_policy_id: str = Body(None), condition: str = Body(None), certification: str = Body(None)):
    if not os.path.exists("ebay_tokens.json"): raise HTTPException(status_code=401, detail="Not authenticated")
    with open("ebay_tokens.json", "r") as f: tokens = json.load(f)
    access_token = tokens.get("access_token")
    headers = {"Authorization": f"Bearer {access_token}", "Content-Language": "en-US", "Content-Type": "application/json"}
    sku = f"AI_LISTER_{uuid.uuid4().hex[:8].upper()}"
    policies = {
        "fulfillmentPolicyId": fulfillment_policy_id or os.environ.get("EBAY_FULFILLMENT_POLICY_ID", ""),
        "paymentPolicyId": payment_policy_id or os.environ.get("EBAY_PAYMENT_POLICY_ID", ""),
        "returnPolicyId": return_policy_id or os.environ.get("EBAY_RETURN_POLICY_ID", "")
    }
    if condition: gemini_data['condition'] = condition

    # Auto-resolve non-leaf category IDs via eBay Taxonomy API
    cat_id = str(gemini_data.get("categoryId", ""))
    if cat_id:
        resolved = resolve_leaf_category(cat_id, gemini_data.get("title", ""), headers)
        if resolved and resolved != cat_id:
            print(f"Category auto-resolved: {cat_id} -> {resolved}")
            gemini_data["categoryId"] = resolved

    try:
        location_key = os.environ.get("EBAY_MERCHANT_LOCATION_KEY", "default")
        payloads = format_gemini_output_for_ebay(gemini_data=gemini_data, sku=sku, policies=policies, location_key=location_key, image_urls=image_urls, format=format, shipping_cost=shipping_cost, weight_lbs=weight_lbs, weight_oz=weight_oz, dim_l=dim_l, dim_w=dim_w, dim_h=dim_h, certification=certification)
        
        # 1. Create Inventory Item
        res = requests.put(f"{EBAY_API_BASE}/sell/inventory/v1/inventory_item/{sku}", headers=headers, json=payloads.inventory_item.model_dump(exclude_none=True))
        if res.status_code not in (200, 201, 204): raise HTTPException(status_code=res.status_code, detail=res.text)
        
        # 2. Create Offer
        offer_payload = payloads.offer.model_dump(exclude_none=True)
        offer_payload['sku'] = sku
        res = requests.post(f"{EBAY_API_BASE}/sell/inventory/v1/offer", headers=headers, json=offer_payload)
        if res.status_code not in (200, 201): raise HTTPException(status_code=res.status_code, detail=res.text)
        offer_id = res.json().get("offerId")
        
        # 3. Publish
        res = requests.post(f"{EBAY_API_BASE}/sell/inventory/v1/offer/{offer_id}/publish", headers=headers)
        if res.status_code not in (200, 201): raise HTTPException(status_code=res.status_code, detail=res.text)
        return {"status": "success", "ebay_listing_id": res.json().get("listingId")}
    except Exception as e: raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
