from flask import Flask, jsonify, request, send_from_directory
import json
import time
import re
from serpapi import GoogleSearch
from config import SERPAPI_KEY, ANTHROPIC_API_KEY
import anthropic
from concurrent.futures import ThreadPoolExecutor

app = Flask(__name__, static_folder="static")

claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

FEATURED_PRODUCTS = [
    "AirPods Pro 2",
    "Nintendo Switch",
    "PlayStation 5",
    "iPad 10th generation",
    "Instant Pot",
    "Xbox Series X",
    "Apple Watch Series 10",
    "Samsung Galaxy Buds",
    "Kindle Paperwhite",
    "Dyson V8 Vacuum",
    "Sony WH-1000XM5",
    "Ninja Air Fryer",
    "Meta Quest 3",
    "GoPro Hero 12",
    "Roomba Robot Vacuum",
]

featured_cache = {"data": None, "last_updated": 0}
CACHE_DURATION_SECONDS = 6 * 60 * 60  # refresh every 6 hours


def filter_matching_product(titles):
    numbered_list = "\n".join(f"{i}: {t}" for i, t in enumerate(titles))

    prompt = f"""Here is a list of product listing titles, numbered starting at 0.
The first listing (0) is the reference product.

Return ONLY a JSON array of index numbers that refer to the SAME product
as listing 0 — same product line, same generation/model number, AND the
same quantity/pack size/size (e.g. a single item vs. a multi-pack, or a
small bag vs. a family size bag, should NOT be considered a match even if
the product name is otherwise identical).

{numbered_list}

Respond with nothing but the JSON array, e.g. [0, 2, 5]"""

    response = claude.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1000,
        messages=[{"role": "user", "content": prompt}]
    )

    text = response.content[0].text.strip()

    match = re.search(r"\[[\d,\s]*\]", text)
    if not match:
        print("Claude did not return a JSON array:", text)
        return []

    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        print("Failed to parse matched array:", match.group(0))
        return []


def get_price_data(product_name):
    params = {
        "engine": "google_shopping",
        "q": product_name,
        "api_key": SERPAPI_KEY,
    }
    search = GoogleSearch(params)
    results = search.get_dict()

    listings = results.get("shopping_results", [])

    titles = []
    prices = []
    links = []
    conditions = []
    thumbnails = []
    for item in listings:
        title = item.get("title")
        price = item.get("extracted_price")
        link = item.get("product_link") or item.get("link")
        thumbnail = item.get("thumbnail")
        is_used = "second_hand_condition" in item
        if title and price:
            titles.append(title)
            prices.append(price)
            links.append(link)
            conditions.append("refurbished" if is_used else "new")
            thumbnails.append(thumbnail)

    if not prices:
        return None

    matching_indexes = filter_matching_product(titles)

    def build_listings(target_condition):
        selected = [
            (titles[i], prices[i], links[i], thumbnails[i])
            for i in matching_indexes
            if i < len(prices) and conditions[i] == target_condition
        ]
        if len(selected) < 2:
            return selected
        sorted_prices = sorted(p for _, p, _, _ in selected)
        median = sorted_prices[len(sorted_prices) // 2]
        return [(t, p, l, th) for t, p, l, th in selected if p >= median * 0.5]

    new_listings = build_listings("new")
    refurb_listings = build_listings("refurbished")

    if not new_listings and not refurb_listings:
        return None

    return {"new_listings": new_listings, "refurbished_listings": refurb_listings}


def evaluate_deal(current_price, all_prices):
    average = sum(all_prices) / len(all_prices)
    lowest = min(all_prices)

    if current_price <= lowest:
        verdict = "Great deal — this is the lowest price found!"
    elif current_price < average * 0.95:
        verdict = "Good deal — below average price."
    elif current_price <= average * 1.05:
        verdict = "Average price — not a notable deal."
    else:
        verdict = "Not a great time to buy — price is above average."

    return {
        "verdict": verdict,
        "average_price": round(average, 2),
        "lowest_price": lowest,
    }


@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/api/check")
def check_price():
    product = request.args.get("product", "")
    user_price = request.args.get("price", type=float)
    condition = request.args.get("condition", "new")

    if not product:
        return jsonify({"error": "Missing product name"}), 400
    if user_price is None:
        return jsonify({"error": "Missing price"}), 400

    data = get_price_data(product)
    if data is None:
        return jsonify({"error": "No results found for that product"}), 404

    key = "new_listings" if condition == "new" else "refurbished_listings"
    listings = data.get(key, [])

    if not listings:
        return jsonify({"error": f"No {condition} listings found for comparison"}), 404

    market_prices = [p for _, p, _, _ in listings]
    result = evaluate_deal(user_price, market_prices)

    return jsonify({
        "product": product,
        "condition": condition,
        "your_price": user_price,
        **result,
        "listings": sorted(
            [{"title": t, "price": p, "link": l, "thumbnail": th} for t, p, l, th in listings],
            key=lambda item: item["price"]
        )[:10],
    })


def get_featured_deals():
    now = time.time()
    if featured_cache["data"] and (now - featured_cache["last_updated"]) < CACHE_DURATION_SECONDS:
        return featured_cache["data"]

    def check_one(product):
        data = get_price_data(product)
        if not data:
            return None

        listings = data["new_listings"] or data["refurbished_listings"]
        if len(listings) < 2:
            return None

        prices = [p for _, p, _, _ in listings]
        cheapest = min(prices)
        average = sum(prices) / len(prices)

        if average == 0:
            return None

        discount_percent = round((1 - cheapest / average) * 100)
        if discount_percent < 10:
            return None

        best = min(listings, key=lambda x: x[1])
        return {
            "product": product,
            "price": best[1],
            "average_price": round(average, 2),
            "discount_percent": discount_percent,
            "link": best[2],
            "thumbnail": best[3],
        }

    with ThreadPoolExecutor(max_workers=len(FEATURED_PRODUCTS)) as executor:
        results = list(executor.map(check_one, FEATURED_PRODUCTS))

    deals = [d for d in results if d is not None]
    deals.sort(key=lambda d: d["discount_percent"], reverse=True)

    featured_cache["data"] = deals
    featured_cache["last_updated"] = now
    return featured_cache["data"]


@app.route("/api/featured")
def featured():
    return jsonify(get_featured_deals())


if __name__ == "__main__":
    app.run(debug=True, port=5000)