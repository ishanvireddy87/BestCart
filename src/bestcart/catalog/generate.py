"""Builds the synthetic catalog from a fixed seed. Integer arithmetic only; no real data.

Regenerate the committed file with:
    python -c "from bestcart.catalog.generate import write_catalog; write_catalog()"
"""

import hashlib
import json
import re
from pathlib import Path

from bestcart.catalog.models import Catalog, CatalogListing, Product, Section

SEED = 20261221
DEFAULT_PATH = Path("data") / "catalog" / "catalog.json"
PLATFORMS = ("Instamart", "Swiggy", "Toing", "Zepto", "Zomato")
PREFIX = {"Instamart": "imt", "Swiggy": "swg", "Toing": "tng", "Zepto": "zpt", "Zomato": "zmt"}
# Each platform's price level against the base price, in basis points (10000 = same).
PRICE_BPS = {"Instamart": 10000, "Swiggy": 10300, "Toing": 10100, "Zepto": 9900, "Zomato": 10400}
# Chance (percent) that a platform stocks a given product.
STOCK_PERCENT = {"Instamart": 92, "Swiggy": 88, "Toing": 78, "Zepto": 94, "Zomato": 70}
UNAVAILABLE_PERCENT = 4
NOTE = (
    "SYNTHETIC DATA. Product and brand names are real-world names used only for realism. "
    "Every price and stock status is generated from a fixed seed for development and testing; "
    "none of it comes from any platform."
)

SECTIONS = (
    ("chips", "Chips & Snacks"),
    ("chocolates", "Chocolates"),
    ("drinks", "Drinks & Juices"),
    ("dairy", "Dairy & Eggs"),
    ("ice-cream", "Ice Cream"),
    ("breakfast", "Noodles & Breakfast"),
    ("staples", "Pantry Staples"),
    ("biscuits", "Biscuits & Cookies"),
)

# (section, brand, name, size, base price in paise)
PRODUCTS = (
    ("chips", "Lay's", "Lay's Classic Salted", "52 g", 2000),
    ("chips", "Lay's", "Lay's Magic Masala", "52 g", 2000),
    ("chips", "Kurkure", "Kurkure Masala Munch", "90 g", 2000),
    ("chips", "Bingo", "Bingo Mad Angles Achaari Masti", "72 g", 2000),
    ("chips", "Pringles", "Pringles Original", "107 g", 11000),
    ("chips", "Doritos", "Doritos Nacho Cheese", "70 g", 4000),
    ("chips", "Haldiram's", "Haldiram's Aloo Bhujia", "200 g", 5500),
    ("chocolates", "Cadbury", "Cadbury Dairy Milk Silk", "60 g", 8300),
    ("chocolates", "Cadbury", "Cadbury Dairy Milk", "52 g", 5000),
    ("chocolates", "Cadbury", "Cadbury Dairy Milk Fruit & Nut", "40 g", 4500),
    ("chocolates", "Nestle", "KitKat", "37 g", 3000),
    ("chocolates", "Mars", "Snickers", "45 g", 4500),
    ("chocolates", "Nestle", "Nestle Munch", "23 g", 1000),
    ("chocolates", "Ferrero", "Ferrero Rocher", "4 pcs", 24900),
    ("drinks", "Coca-Cola", "Coca-Cola Soft Drink", "750 ml", 3800),
    ("drinks", "Coca-Cola", "Coca-Cola Soft Drink", "2 L", 9500),
    ("drinks", "Pepsi", "Pepsi", "750 ml", 3800),
    ("drinks", "Sprite", "Sprite", "750 ml", 3800),
    ("drinks", "Thums Up", "Thums Up", "750 ml", 3800),
    ("drinks", "Red Bull", "Red Bull Energy Drink", "250 ml", 12500),
    ("drinks", "Tropicana", "Tropicana Orange Juice", "1 L", 12500),
    ("drinks", "Real", "Real Fruit Power Mixed Fruit Juice", "1 L", 11000),
    ("drinks", "Bisleri", "Bisleri Mineral Water", "1 L", 2000),
    ("dairy", "Amul", "Amul Gold Milk", "500 ml", 3400),
    ("dairy", "Mother Dairy", "Mother Dairy Toned Milk", "500 ml", 2800),
    ("dairy", "Amul", "Amul Butter", "100 g", 5800),
    ("dairy", "Amul", "Amul Cheese Slices", "200 g", 14000),
    ("dairy", "Amul", "Amul Masti Dahi", "400 g", 4500),
    ("dairy", "Epigamia", "Epigamia Greek Yogurt", "90 g", 6500),
    ("dairy", "Amul", "Amul Fresh Paneer", "200 g", 9500),
    ("dairy", "Farm Fresh", "Farm Fresh Eggs", "6 pcs", 4800),
    ("ice-cream", "Amul", "Amul Vanilla Ice Cream", "1 L", 27500),
    ("ice-cream", "Amul", "Amul Vanilla Ice Cream", "500 ml", 14900),
    ("ice-cream", "Kwality Wall's", "Kwality Wall's Cornetto Double Chocolate", "120 ml", 7800),
    ("ice-cream", "Magnum", "Magnum Classic", "80 ml", 9500),
    ("ice-cream", "Vadilal", "Vadilal Kesar Pista", "500 ml", 17500),
    ("ice-cream", "Wonka", "Wonka Nerds Ice Cream Cup", "100 ml", 24500),
    ("breakfast", "Maggi", "Maggi 2-Minute Masala Noodles", "70 g", 1500),
    ("breakfast", "Maggi", "Maggi 2-Minute Masala Noodles Pack of 4", "280 g", 5500),
    ("breakfast", "Sunfeast", "Sunfeast Yippee Magic Masala", "70 g", 1400),
    ("breakfast", "Top Ramen", "Top Ramen Curry Noodles", "70 g", 1400),
    ("breakfast", "Kellogg's", "Kellogg's Corn Flakes", "475 g", 22000),
    ("breakfast", "Kellogg's", "Kellogg's Chocos", "375 g", 21000),
    ("breakfast", "Quaker", "Quaker Oats", "1 kg", 20000),
    ("staples", "Tata", "Tata Salt", "1 kg", 2800),
    ("staples", "Aashirvaad", "Aashirvaad Whole Wheat Atta", "5 kg", 27500),
    ("staples", "India Gate", "India Gate Basmati Rice", "1 kg", 17000),
    ("staples", "Fortune", "Fortune Sunflower Oil", "1 L", 17500),
    ("staples", "Tata Sampann", "Tata Sampann Toor Dal", "1 kg", 19000),
    ("staples", "Madhur", "Madhur Pure Sugar", "1 kg", 5200),
    ("staples", "Tata Tea", "Tata Tea Gold", "250 g", 14500),
    ("staples", "Nescafe", "Nescafe Classic Coffee", "50 g", 24000),
    ("biscuits", "Parle", "Parle-G Gold Biscuits", "800 g", 7000),
    ("biscuits", "Britannia", "Britannia Good Day Cashew Cookies", "75 g", 3500),
    ("biscuits", "Oreo", "Oreo Chocolate Sandwich Biscuits", "120 g", 3500),
    ("biscuits", "Britannia", "Britannia Marie Gold", "250 g", 3500),
    ("biscuits", "Sunfeast", "Sunfeast Dark Fantasy Choco Fills", "75 g", 4000),
    ("biscuits", "McVitie's", "McVitie's Digestive Biscuits", "250 g", 8000),
    ("biscuits", "Parle", "Parle Hide & Seek Chocolate Chip Cookies", "100 g", 3500),
)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower().replace("'", "")).strip("-")


def _roll(seed: int, *parts: str) -> int:
    """A repeatable whole number from the seed and some labels (a hash, so it never changes)."""
    digest = hashlib.sha256(":".join((str(seed), *parts)).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def _price(seed: int, product_id: str, platform: str, base: int) -> int:
    scaled = (base * PRICE_BPS[platform] + 5000) // 10000
    rupees = (scaled + 50) // 100 * 100
    span = 1 if base < 5000 else 2 if base < 20000 else 5
    jitter = (_roll(seed, product_id, platform, "price") % (2 * span + 1) - span) * 100
    return max(rupees + jitter, 100)


def _listings(seed: int, product_id: str, base: int) -> tuple[CatalogListing, ...]:
    scores = {name: _roll(seed, product_id, name, "stock") % 100 for name in PLATFORMS}
    stocked = {name for name in PLATFORMS if scores[name] < STOCK_PERCENT[name]}
    if len(stocked) < 2:
        stocked |= set(sorted(PLATFORMS, key=lambda name: scores[name])[:2])
    return tuple(
        CatalogListing(
            platform=name,
            listing_id=f"cat-{PREFIX[name]}-{product_id}",
            price_paise=_price(seed, product_id, name, base),
            available=_roll(seed, product_id, name, "avail") % 100 >= UNAVAILABLE_PERCENT,
        )
        for name in PLATFORMS
        if name in stocked
    )


def build_catalog(seed: int = SEED) -> Catalog:
    products = []
    for section, brand, name, size, base in PRODUCTS:
        product_id = slug(f"{name} {size}")
        products.append(
            Product(
                id=product_id,
                name=name,
                brand=brand,
                size_label=size,
                section=section,
                listings=_listings(seed, product_id, base),
            )
        )
    return Catalog(
        synthetic=True,
        note=NOTE,
        seed=seed,
        platforms=PLATFORMS,
        sections=tuple(Section(id=key, name=label) for key, label in SECTIONS),
        products=tuple(products),
    )


def write_catalog(path: Path = DEFAULT_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(build_catalog().model_dump(mode="json"), indent=1, ensure_ascii=False)
    path.write_bytes((text + "\n").encode("utf-8"))
