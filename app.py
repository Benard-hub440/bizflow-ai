import hmac
import os
import secrets
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, Response, abort, redirect, render_template, request, session, url_for
from twilio.request_validator import RequestValidator
from twilio.twiml.messaging_response import MessagingResponse


PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
load_dotenv(dotenv_path=os.path.join(PROJECT_ROOT, ".env"), override=False)

from utils.ai import ask_ai
from utils.admin import (
    add_product_stock,
    get_business,
    list_businesses,
    list_orders,
    list_products,
    update_order_status,
    update_product_stock,
)
from utils.customers import get_or_create_customer
from utils.loader import find_business, load_products
from utils.memory import get_history, store_message
from utils.orders import get_customer_orders, save_order
from utils.prompts import build_messages
from utils.validator import find_product
from utils.webhooks import claim_message, get_message_response, save_message_response
from werkzeug.security import check_password_hash


app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("FLASK_SECRET_KEY"),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("FLASK_SESSION_COOKIE_SECURE", "1") == "1",
)
MODEL = (os.getenv("GEMMA_MODEL") or os.getenv("OLLAMA_MODEL") or "gemma-4-26b-a4b-it").strip().strip("\"'")


def _shopkeeper_configured():
    return bool(app.config["SECRET_KEY"] and os.getenv("SHOPKEEPER_PASSWORD_HASH"))


def require_shopkeeper_login(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not _shopkeeper_configured():
            abort(503, "Shopkeeper authentication is not configured.")
        if not session.get("shopkeeper_authenticated"):
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def require_csrf(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        token = request.form.get("csrf_token", "")
        if not hmac.compare_digest(token, session.get("csrf_token", "")):
            abort(400, "Invalid CSRF token.")
        return view(*args, **kwargs)

    return wrapped


app.jinja_env.globals["csrf_token"] = csrf_token


def valid_twilio_request():
    auth_token = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
    webhook_url = os.getenv("TWILIO_WEBHOOK_URL", "").strip()
    if not auth_token or not webhook_url:
        app.logger.error("Twilio webhook validation is not configured")
        return False
    return RequestValidator(auth_token).validate(
        webhook_url,
        request.form.to_dict(flat=True),
        request.headers.get("X-Twilio-Signature", ""),
    )


def twiml(message):
    response = MessagingResponse()
    response.message(message)
    return Response(str(response), mimetype="text/xml")


def order_reply(order):
    return (
        f"Thanks! Your order has been received.\n\n"
        f"Order number: #{order['id']}\n"
        f"Product: {order['product']}\n"
        f"Quantity: {order['quantity']} {order['unit']}(s)\n"
        f"Unit price: {order['currency']} {order['unit_price']}\n"
        f"Total: {order['currency']} {order['total_price']}\n"
        f"Status: {order['status']}"
    )


def is_order_history_request(message):
    text = " ".join(message.casefold().split())
    phrases = (
        "my order", "my orders", "order status", "track order", "track my",
        "where is my order", "previous order", "past order", "order history",
    )
    return any(phrase in text for phrase in phrases)


def order_history_reply(orders):
    if not orders:
        return "I could not find any orders for this WhatsApp number yet. How can I help you today?"

    lines = ["Here are your most recent orders:"]
    for order in orders:
        lines.append(
            f"#{order['id']} — {order['product']} × {order['quantity']} "
            f"({order['unit']}); {order['currency']} {order['total_price']}; "
            f"status: {order['status']}"
        )
    return "\n".join(lines) + "\n\nPlease let me know if you need anything else."


@app.route("/login", methods=["GET", "POST"])
def login():
    if not _shopkeeper_configured():
        abort(503, "Shopkeeper authentication is not configured.")
    if request.method == "POST":
        password_hash = os.environ["SHOPKEEPER_PASSWORD_HASH"]
        if check_password_hash(password_hash, request.form.get("password", "")):
            session.clear()
            session["shopkeeper_authenticated"] = True
            csrf_token()
            return redirect(url_for("shopkeeper_index"))
        return render_template("login.html", error="Invalid password."), 401
    return render_template("login.html")


@app.post("/logout")
@require_shopkeeper_login
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.post("/whatsapp")
def whatsapp():
    if not valid_twilio_request():
        return Response(status=403)
    customer_phone = (request.form.get("From") or "").strip()
    business_phone = (request.form.get("To") or "").strip()
    message = (request.form.get("Body") or "").strip()
    message_sid = (request.form.get("MessageSid") or "").strip()
    if not customer_phone or not business_phone or not message:
        return twiml("Sorry, I could not read that message. Please send it again.")

    business = None
    try:
        business = find_business(business_phone)
        if not business:
            return twiml("Sorry, this business is not registered.")

        if not claim_message(business["id"], message_sid):
            previous_reply = get_message_response(business["id"], message_sid)
            return twiml(previous_reply or "Your message is still being processed.")

        customer = get_or_create_customer(business["id"], customer_phone)
        store_message(business["id"], customer["id"], "user", message)

        if is_order_history_request(message):
            reply = order_history_reply(get_customer_orders(business["id"], customer["id"]))
        else:
            products = load_products(business["id"])
            history = get_history(business["id"], customer["id"])
            decision = ask_ai(MODEL, build_messages(business, products, history))
            reply = decision["reply"]

            if decision["intent"] == "order":
                product = find_product(products, decision["product"])
                if not product:
                    reply = "I want to make sure I get this right—please tell me the exact product name you would like to order."
                elif not product["available"]:
                    reply = f"Sorry, {product['name']} is currently unavailable. Is there another product I can help with?"
                elif decision["quantity"] < 1:
                    reply = "Of course—how many items would you like to order?"
                else:
                    try:
                        reply = order_reply(save_order(
                            business["id"], customer["id"], product["id"], decision["quantity"]
                        ))
                    except ValueError as exc:
                        reply = f"Sorry, {exc} Please let me know if you would like another option."

        store_message(business["id"], customer["id"], "assistant", reply)
        save_message_response(business["id"], message_sid, reply)
        return twiml(reply)
    except Exception as exc:
        app.logger.exception("WhatsApp webhook failed: %s", exc)
        reply = "Sorry, something went wrong. Please try again shortly."
        if business and message_sid:
            try:
                save_message_response(business["id"], message_sid, reply)
            except Exception:
                app.logger.exception("Could not record failed webhook response")
        return twiml(reply)


@app.get("/shopkeeper")
@require_shopkeeper_login
def shopkeeper_index():
    businesses = list_businesses()
    return Response(
        app.jinja_env.get_template("shopkeeper.html").render(
            businesses=businesses,
            business=None,
            products=None,
            orders=None,
            messages=[],
        ),
        mimetype="text/html",
    )


@app.get("/shopkeeper/<int:business_id>")
@require_shopkeeper_login
def shopkeeper_view(business_id):
    business = get_business(business_id)
    if not business:
        return Response("Business not found", status=404)

    products = list_products(business_id)
    orders = list_orders(business_id)
    return Response(
        app.jinja_env.get_template("shopkeeper.html").render(
            businesses=None,
            business=business,
            products=products,
            orders=orders,
            messages=[],
        ),
        mimetype="text/html",
    )


@app.post("/shopkeeper/<int:business_id>/product/<int:product_id>")
@require_shopkeeper_login
@require_csrf
def update_product_stock_route(business_id, product_id):
    business = get_business(business_id)
    if not business:
        return Response("Business not found", status=404)

    try:
        stock = int(request.form.get("stock", "0"))
        low_stock_threshold = int(request.form.get("low_stock_threshold", "5"))
    except ValueError:
        return Response("Stock and restock limit must be whole numbers.", status=400)
    if stock < 0 or low_stock_threshold < 0:
        return Response("Stock and restock limit cannot be negative.", status=400)
    available = bool(request.form.get("available"))
    update_product_stock(business_id, product_id, stock, available, low_stock_threshold)

    products = list_products(business_id)
    orders = list_orders(business_id)
    return Response(
        app.jinja_env.get_template("shopkeeper.html").render(
            businesses=None,
            business=business,
            products=products,
            orders=orders,
            messages=["Product inventory updated."],
        ),
        mimetype="text/html",
    )


@app.post("/shopkeeper/<int:business_id>/product/<int:product_id>/restock")
@require_shopkeeper_login
@require_csrf
def restock_product_route(business_id, product_id):
    business = get_business(business_id)
    if not business:
        return Response("Business not found", status=404)

    try:
        quantity = int(request.form.get("quantity", "0"))
        if quantity < 1:
            raise ValueError
        add_product_stock(business_id, product_id, quantity)
    except ValueError as exc:
        message = str(exc) or "Enter a quantity greater than zero."
        return Response(message, status=400)

    products = list_products(business_id)
    orders = list_orders(business_id)
    return Response(
        app.jinja_env.get_template("shopkeeper.html").render(
            businesses=None,
            business=business,
            products=products,
            orders=orders,
            messages=[f"Added {quantity} to stock."],
        ),
        mimetype="text/html",
    )


@app.post("/shopkeeper/<int:business_id>/order/<int:order_id>")
@require_shopkeeper_login
@require_csrf
def update_order_status_route(business_id, order_id):
    business = get_business(business_id)
    if not business:
        return Response("Business not found", status=404)

    status = request.form.get("status", "pending").strip()
    try:
        update_order_status(business_id, order_id, status)
    except ValueError as exc:
        return Response(str(exc), status=400)

    products = list_products(business_id)
    orders = list_orders(business_id)
    return Response(
        app.jinja_env.get_template("shopkeeper.html").render(
            businesses=None,
            business=business,
            products=products,
            orders=orders,
            messages=["Order status updated."],
        ),
        mimetype="text/html",
    )


@app.get("/health")
def health():
    return {"status": "ok", "model": MODEL}


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5001")), debug=os.getenv("FLASK_DEBUG") == "1")
