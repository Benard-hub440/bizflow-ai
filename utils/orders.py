from utils.database import get_connection


def get_customer_orders(business_id, customer_id, limit=5):
    """Return the customer's newest orders from the database."""
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT o.id, p.name AS product, o.quantity, p.unit, p.currency,
                   o.total_price, o.status, o.ordered_at
            FROM orders AS o
            JOIN products AS p ON p.id = o.product_id
            WHERE o.business_id = %s AND o.customer_id = %s
            ORDER BY o.ordered_at DESC, o.id DESC
            LIMIT %s
            """,
            (business_id, customer_id, limit),
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def save_order(business_id, customer_id, product_id, quantity):
    """Create an order against the current, locked catalogue record.

    Prices and stock are read inside the transaction rather than trusting the
    earlier catalogue snapshot that was provided to the language model.
    """
    quantity = int(quantity)
    if quantity < 1:
        raise ValueError("Order quantity must be at least one.")

    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        connection.start_transaction()
        cursor.execute(
            """
            SELECT id, name, category, unit, currency, price, stock, available
            FROM products
            WHERE id = %s AND business_id = %s
            FOR UPDATE
            """,
            (product_id, business_id),
        )
        product = cursor.fetchone()
        if not product or not product["available"]:
            raise ValueError("That product is no longer available.")
        if product["stock"] < quantity:
            raise ValueError(
                f"Only {product['stock']} {product['unit']}(s) of "
                f"{product['name']} are available."
            )

        total = product["price"] * quantity
        cursor.execute(
            """
            INSERT INTO orders
              (business_id, customer_id, product_id, quantity, unit_price, total_price)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (business_id, customer_id, product["id"], quantity, product["price"], total),
        )
        order_id = cursor.lastrowid
        cursor.execute(
            "UPDATE products SET stock = stock - %s WHERE id = %s",
            (quantity, product["id"]),
        )
        connection.commit()
        return {
            "id": order_id,
            "product": product["name"],
            "unit": product["unit"],
            "currency": product["currency"],
            "quantity": quantity,
            "unit_price": product["price"],
            "total_price": total,
            "status": "pending",
        }
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()
