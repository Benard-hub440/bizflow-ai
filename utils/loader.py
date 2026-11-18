from utils.database import get_connection

def load_products(business_id):

    connection = get_connection()

    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT *
        FROM products
        WHERE business_id = %s
        ORDER BY name
        """,
        (business_id,)
    )

    products = cursor.fetchall()

    cursor.close()
    connection.close()

    return products


# ==========================================
# Find Business
# ==========================================

def find_business(whatsapp_number):

    connection = get_connection()

    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT *
        FROM businesses
        WHERE whatsapp_number = %s
        """,
        (whatsapp_number,)
    )

    business = cursor.fetchone()

    cursor.close()
    connection.close()

    return business