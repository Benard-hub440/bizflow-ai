import os

from utils.database import get_connection

ORDER_STATUSES = {"pending", "confirmed", "processing", "shipped", "completed", "cancelled"}


def list_businesses():
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT id, business_name, whatsapp_number, phone, email
            FROM businesses
            ORDER BY business_name
            """
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def get_business(business_id):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT id, business_name, whatsapp_number, phone, email
            FROM businesses
            WHERE id = %s
            """,
            (business_id,)
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def list_products(business_id):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT id, name, price, currency, stock, unit, available,
                   low_stock_threshold
            FROM products
            WHERE business_id = %s
            ORDER BY name
            """,
            (business_id,)
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def update_product_stock(business_id, product_id, stock, available, low_stock_threshold):
    stock = int(stock)
    low_stock_threshold = int(low_stock_threshold)
    if stock < 0 or low_stock_threshold < 0:
        raise ValueError("Stock and restock limit cannot be negative.")

    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            UPDATE products
            SET stock = %s, available = %s, low_stock_threshold = %s
            WHERE id = %s AND business_id = %s
            """,
            (stock, available, low_stock_threshold, product_id, business_id),
        )
        connection.commit()
        return cursor.rowcount
    finally:
        cursor.close()
        connection.close()


def add_product_stock(business_id, product_id, quantity):
    """Add a positive quantity to the current stock under a row lock."""
    quantity = int(quantity)
    if quantity < 1:
        raise ValueError("Enter a quantity greater than zero.")

    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        connection.start_transaction()
        cursor.execute(
            """
            SELECT stock
            FROM products
            WHERE id = %s AND business_id = %s
            FOR UPDATE
            """,
            (product_id, business_id),
        )
        product = cursor.fetchone()
        if not product:
            raise ValueError("Product not found.")

        new_stock = product["stock"] + quantity
        cursor.execute(
            """
            UPDATE products
            SET stock = %s
            WHERE id = %s AND business_id = %s
            """,
            (new_stock, product_id, business_id),
        )
        connection.commit()
        return new_stock
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def list_orders(business_id):
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            """
            SELECT o.id, o.customer_id, c.phone AS customer_phone,
                   p.name AS product, o.quantity, p.unit, p.currency,
                   o.unit_price, o.total_price, o.status, o.ordered_at
            FROM orders AS o
            LEFT JOIN customers AS c ON o.customer_id = c.id
            LEFT JOIN products AS p ON o.product_id = p.id
            WHERE o.business_id = %s
            ORDER BY o.ordered_at DESC, o.id DESC
            """,
            (business_id,)
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def update_order_status(business_id, order_id, status):
    if status not in ORDER_STATUSES:
        raise ValueError("Invalid order status.")

    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            UPDATE orders
            SET status = %s
            WHERE id = %s AND business_id = %s
            """,
            (status, order_id, business_id),
        )
        connection.commit()
        return cursor.rowcount
    finally:
        cursor.close()
        connection.close()
