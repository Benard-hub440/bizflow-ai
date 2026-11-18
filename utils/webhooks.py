from utils.database import get_connection


def claim_message(business_id, message_sid):
    """Claim a Twilio message once so webhook retries cannot create two orders."""
    if not message_sid:
        return True
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            "INSERT INTO inbound_messages (business_id, message_sid) VALUES (%s, %s)",
            (business_id, message_sid),
        )
        connection.commit()
        return True
    except Exception as exc:
        if getattr(exc, "errno", None) == 1062:  # MySQL duplicate-key error
            connection.rollback()
            return False
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def save_message_response(business_id, message_sid, reply):
    if not message_sid:
        return
    connection = get_connection()
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            UPDATE inbound_messages
            SET reply = %s, completed_at = CURRENT_TIMESTAMP
            WHERE business_id = %s AND message_sid = %s
            """,
            (reply, business_id, message_sid),
        )
        connection.commit()
    finally:
        cursor.close()
        connection.close()


def get_message_response(business_id, message_sid):
    if not message_sid:
        return None
    connection = get_connection()
    cursor = connection.cursor(dictionary=True)
    try:
        cursor.execute(
            "SELECT reply FROM inbound_messages WHERE business_id = %s AND message_sid = %s",
            (business_id, message_sid),
        )
        row = cursor.fetchone()
        return row["reply"] if row else None
    finally:
        cursor.close()
        connection.close()
