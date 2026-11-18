from utils.database import get_connection
from mysql.connector import IntegrityError


# ==========================================
# Find Customer
# ==========================================

def get_customer(business_id, phone):

    connection = get_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT *
        FROM customers
        WHERE business_id = %s
        AND phone = %s
        """,
        (business_id, phone)
    )

    customer = cursor.fetchone()

    cursor.close()
    connection.close()

    return customer


# ==========================================
# Create Customer
# ==========================================

def create_customer(
    business_id,
    phone,
    customer_name=None,
    email=None
):

    connection = get_connection()
    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        INSERT INTO customers
        (
            business_id,
            phone,
            customer_name,
            email
        )
        VALUES
        (
            %s,
            %s,
            %s,
            %s
        )
        """,
        (
            business_id,
            phone,
            customer_name,
            email
        )
    )

    connection.commit()

    customer_id = cursor.lastrowid

    cursor.close()
    connection.close()

    return customer_id


# ==========================================
# Get or Create Customer
# ==========================================

def get_or_create_customer(
    business_id,
    phone,
    customer_name=None,
    email=None
):

    customer = get_customer(
        business_id,
        phone
    )

    if customer is not None:

        print("Existing customer found.")
        return customer

    print("Creating new customer...")

    try:
        create_customer(
            business_id,
            phone,
            customer_name,
            email
        )
    except IntegrityError:
        # Another webhook for the same new sender may have won the race.
        pass

    customer = get_customer(
        business_id,
        phone
    )

    return customer
