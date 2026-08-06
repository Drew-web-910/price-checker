from flask import Flask, jsonify, request, send_from_directory
import random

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
    key = product_name.lower().strip()
    if key in MOCK_PRODUCTS:
        return MOCK_PRODUCTS[key]
    base = round(random.uniform(20, 300), 2)
    history = [round(base * random.uniform(0.85, 1.25), 2) for _ in range(5)]
    return {"current_price": base, "price_history": history
    }

def evaluate_deal(current_price, price_history):
    average = sum(price_history) / len(price_history)
    lowest = min(price_history)

    if current_price <= lowest:
        verdict = "Great deal — this is the lowest it's been!"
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
    result = evaluate_deal(data["current_price"], data["price_history"])

    return jsonify({
        "product": product,
        "current_price": data["current_price"],
        "price_history": data["price_history"],
        **result,
    })

if __name__ == "__main__":
    app.run(debug=True, port=5000)