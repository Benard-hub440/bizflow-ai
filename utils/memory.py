from utils.database import get_connection


# ==========================================
# Save Conversation Message
# ==========================================

def store_message(
    business_id,
    customer_id,
    role,
    message
):

    connection = get_connection()

    cursor = connection.cursor()

    cursor.execute(
        """
        INSERT INTO conversations
        (
            business_id,
            customer_id,
            role,
            message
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
            customer_id,
            role,
            message
        )
    )

    connection.commit()

    cursor.close()
    connection.close()


# ==========================================
# Load Conversation History
# ==========================================

def get_history(
    business_id,
    customer_id,
    limit=20
):

    connection = get_connection()

    cursor = connection.cursor(dictionary=True)

    cursor.execute(
        """
        SELECT role, message
        FROM (
            SELECT id, role, message
            FROM conversations
            WHERE business_id = %s AND customer_id = %s
            ORDER BY id DESC
            LIMIT %s
        ) AS recent_messages
        ORDER BY id ASC
        """,
        (
            business_id,
            customer_id,
            limit
        )
    )

    rows = cursor.fetchall()

    cursor.close()
    connection.close()

    history = []

    for row in rows:

        history.append(
            {
                "role": row["role"],
                "content": row["message"]
            }
        )

    return history
