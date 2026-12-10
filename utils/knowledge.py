
"""MySQL operations for business knowledge documents."""

from mysql.connector import IntegrityError

from utils.database import get_connection


def create_document(business_id, filename, content_type, file_size, content_hash):
    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO knowledge_documents
            (business_id, filename, content_type, file_size, content_sha256)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (business_id, filename, content_type, file_size, content_hash),
        )
        connection.commit()
        return cursor.lastrowid

    except IntegrityError as exc:
        connection.rollback()
        if exc.errno == 1062:
            raise ValueError("This document has already been uploaded.") from exc
        raise

    finally:
        cursor.close()
        connection.close()


def save_document_chunks(document_id, business_id, chunks):
    connection = get_connection()
    cursor = connection.cursor()

    try:
        records = [
            (document_id, business_id, item["chunk_index"], item["vector_id"])
            for item in chunks
        ]

        if records:
            cursor.executemany(
                """
                INSERT INTO knowledge_chunks
                (document_id, business_id, chunk_index, vector_id)
                VALUES (%s, %s, %s, %s)
                """,
                records,
            )

        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        cursor.close()
        connection.close()


def update_document_status(document_id, status, error_message=None):
    if status not in {"pending", "processing", "ready", "failed"}:
        raise ValueError("Invalid document status.")

    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute(
            """
            UPDATE knowledge_documents
            SET status = %s, error_message = %s
            WHERE id = %s
            """,
            (status, error_message, document_id),
        )
        connection.commit()

    finally:
        cursor.close()
        connection.close()
