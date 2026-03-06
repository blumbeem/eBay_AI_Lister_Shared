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
        
    # Map high-level parent categories to valid leaf categories
    cat_id = gemini_data.get("categoryId", "")
    if cat_id == "39":
        cat_id = "11116" # Coins: US
        gemini_data["categoryId"] = cat_id
        
    is_coin_category = cat_id.startswith("39") or cat_id.startswith("1111")
    user_cert_value = certification if certification and certification != "Uncertified / N/A" else "Uncertified"
    
    aspects = gemini_data.get("aspects", {})
    if is_coin_category or (certification and certification != "Uncertified / N/A"):
        # Overwrite whatever Gemini guessed with the user's explicit UI choice (or the required default)
        aspects["Certification"] = [user_cert_value]
        
    if not image_urls or len(image_urls) == 0:
        image_urls = ["https://via.placeholder.com/1000x1000.png?text=No+Image+Provided"]

    inventory_item = InventoryItem(
        product=Product(
            title=gemini_data.get("title", "")[:80],
            description=gemini_data.get("description", ""),
            aspects=aspects,
            imageUrls=image_urls
        ),
        condition=cond,
        conditionDescription=gemini_data.get("conditionDescription", ""),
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
