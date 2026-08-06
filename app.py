from flask import Flask, jsonify, request, send_from_directory
import random
from serpapi import GoogleSearch
from config import SERPAPI_KEY

app = Flask(__name__, static_folder="static")

MOCK_PRODUCTS = {
    "airpods pro": {
        "current_price": 189.99,
        "price_history": [249.99, 229.99, 199.99, 219.99, 189.99],
    },
    "nintendo switch": {
        "current_price": 299.99,
        "price_history": [299.99, 299.99, 279.99, 299.99, 299.99],
    },
    "instant pot": {
        "current_price": 59.99,
        "price_history": [99.99, 89.99, 79.99, 69.99, 59.99],
    },
}

def get_price_data(product_name):
    params = {
        "engine": "google_shopping",
        "q": product_name,
        "api_key": SERPAPI_KEY,
    }
    search = GoogleSearch(params)
    results = search.get_dict()

    listings = results.get("shopping_results", [])

    prices = []
    for item in listings:
        price_str = item.get("extracted_price")
        if price_str:
            prices.append(price_str)

    if not prices:
        return None

    current_price = prices[0]
    return {"current_price": current_price, "all_prices": prices}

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
    if not product:
        return jsonify({"error": "Missing product name"}), 400

    data = get_price_data(product)
    if data is None:
        return jsonify({"error": "No results found for that product"}), 404

    result = evaluate_deal(data["current_price"], data["all_prices"])

    return jsonify({
        "product": product,
        "current_price": data["current_price"],
        "all_prices": data["all_prices"],
        **result,
    })

if __name__ == "__main__":
    app.run(debug=True, port=5000)