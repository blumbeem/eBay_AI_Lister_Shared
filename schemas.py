from pydantic import BaseModel
from typing import List, Dict, Optional

# --- eBay Inventory Item Schemas (Payload 1) ---

class ShipToLocationAvailability(BaseModel):
    quantity: int

class Availability(BaseModel):
    shipToLocationAvailability: ShipToLocationAvailability

class Product(BaseModel):
    title: str
    description: str
    aspects: Dict[str, List[str]]
    imageUrls: List[str]

class Dimension(BaseModel):
    length: float
    width: float
    height: float
    unit: str = "INCH"

class Weight(BaseModel):
    value: float
    unit: str = "POUND"

class PackageWeightAndSize(BaseModel):
    dimensions: Optional[Dimension] = None
    packageType: str = "PACKAGE_THICK_ENVELOPE"
    weight: Optional[Weight] = None

class InventoryItem(BaseModel):
    product: Product
    condition: str
    conditionDescription: Optional[str] = None
    availability: Availability
    packageWeightAndSize: Optional[PackageWeightAndSize] = None

# --- eBay Offer Schemas (Payload 2) ---

class Price(BaseModel):
    value: str
    currency: str = "USD"

class PricingSummary(BaseModel):
    price: Price

class ListingPolicies(BaseModel):
    fulfillmentPolicyId: str
    paymentPolicyId: str
    returnPolicyId: str

class Offer(BaseModel):
    sku: str
    marketplaceId: str = "EBAY_US"
    format: str = "FIXED_PRICE"
    categoryId: str
    pricingSummary: PricingSummary
    listingPolicies: ListingPolicies
    merchantLocationKey: str

# --- Output Wrapper ---
class FormattedListing(BaseModel):
    inventory_item: InventoryItem
    offer: Offer

# --- Utility Function ---

def format_gemini_output_for_ebay(gemini_data: dict, sku: str, policies: dict, location_key: str, image_urls: List[str], format: str = "FIXED_PRICE", shipping_cost: str = "0.00", weight_lbs: int = 0, weight_oz: int = 0, dim_l: int = 1, dim_w: int = 1, dim_h: int = 1, certification: Optional[str] = None) -> FormattedListing:
    """
    Takes a dictionary of Gemini-generated item details and formats them into Pydantic models.
    
    gemini_data expected keys:
    - title
    - description 
    - aspects (dict)
    - condition (e.g., 'USED_EXCELLENT')
    - conditionDescription
    - price (e.g., '650.00')
    - categoryId (e.g., '31388')
    - quantity (int)
    """
    
    # Convert lbs & oz into total decimal pounds
    total_pounds = weight_lbs + (weight_oz / 16.0)
    
    # Coerce AI generated conditions to the most compatible base state (Used = 3000 = USED_EXCELLENT in Inventory API)
    cond = gemini_data.get("condition", "USED_EXCELLENT")
    if cond.startswith("USED_") and cond != "USED_EXCELLENT":
        cond = "USED_EXCELLENT"
        
    # Category is already resolved to a leaf by main.py's resolve_leaf_category()
    cat_id = str(gemini_data.get("categoryId", ""))
    is_coin_category = cat_id.startswith("39") or cat_id.startswith("1111")

    aspects = gemini_data.get("aspects", {})

    # eBay aspect rules:
    # - Some fields (Brand, Color, Size, etc.) must have exactly ONE value
    # - Multi-value fields (Compatible Model, Features, etc.) accept multiple but each ≤65 chars
    SINGLE_VALUE_ASPECTS = {
        "Brand", "Color", "Size", "Material", "Style", "Type", "MPN",
        "UPC", "Country/Region of Manufacture", "Department", "Season",
        "Pattern", "Closure", "Occasion", "Theme", "Character",
        "Vintage", "Customized", "Handmade", "Bundle Description",
    }

    for key in list(aspects.keys()):
        vals = aspects[key]
        if not isinstance(vals, list):
            vals = [str(vals)]
        vals = [str(v) for v in vals]

        if key in SINGLE_VALUE_ASPECTS and len(vals) > 1:
            joined = " / ".join(vals)
            aspects[key] = [joined[:65]]
        else:
            aspects[key] = [v[:65] for v in vals]

    # Only add Certification for coin/bullion categories
    if is_coin_category:
        user_cert_value = certification if certification and certification not in ("Uncertified / N/A", "Uncertified") else "Uncertified"
        aspects["Certification"] = [user_cert_value]

    # Validate image URLs
    valid_urls = []
    if image_urls:
        for url in image_urls:
            if url and isinstance(url, str) and url.startswith("http") and "127.0.0.1" not in url and "localhost" not in url:
                valid_urls.append(url)
    if not valid_urls:
        valid_urls = ["https://via.placeholder.com/1000x1000.png?text=No+Image+Provided"]
    image_urls = valid_urls

    inventory_item = InventoryItem(
        product=Product(
            title=gemini_data.get("title", "")[:80],
            description=gemini_data.get("description", ""),
            aspects=aspects,
            imageUrls=image_urls
        ),
        condition=cond,
        conditionDescription=gemini_data.get("conditionDescription") or None,
        availability=Availability(
            shipToLocationAvailability=ShipToLocationAvailability(
                quantity=gemini_data.get("quantity", 1)
            )
        ),
        packageWeightAndSize=PackageWeightAndSize(
            dimensions=Dimension(length=dim_l, width=dim_w, height=dim_h),
            weight=Weight(value=round(total_pounds, 2))
        ) if total_pounds > 0 else None
    )
    
    offer = Offer(
        sku=sku,
        marketplaceId="EBAY_US",
        format=format,
        categoryId=gemini_data.get("categoryId", ""),
        pricingSummary=PricingSummary(
            price=Price(
                value=str(gemini_data.get("price", "0.00")),
                currency="USD"
            )
        ),
        listingPolicies=ListingPolicies(
            fulfillmentPolicyId=policies.get("fulfillmentPolicyId", ""),
            paymentPolicyId=policies.get("paymentPolicyId", ""),
            returnPolicyId=policies.get("returnPolicyId", "")
        ),
        merchantLocationKey=location_key
    )
    
    return FormattedListing(inventory_item=inventory_item, offer=offer)
