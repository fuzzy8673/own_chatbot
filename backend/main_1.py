import os
from fastapi.responses import StreamingResponse   #lets FastAPI send pieces of a response as they're generated.
import json   #lets us encode each piece as a structured event that React can read reliably.
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from groq import Groq
from database import get_connection, init_db
# from database import get_connection, init_db, create_conversation
from database import (
    get_connection,
    init_db,
    create_conversation,
    get_conversations,
    get_conversation_messages,
    update_conversation_title,
    delete_conversation,
)


# --------------------------------------------------
# Load environment variables from .env
# --------------------------------------------------

load_dotenv()

groq_api_key = os.getenv("GROQ_API_KEY")

if not groq_api_key:
    raise RuntimeError("GROQ_API_KEY is not set in the .env file")


# --------------------------------------------------
# Create Groq client
# --------------------------------------------------

client = Groq(api_key=groq_api_key)


# --------------------------------------------------
# Create FastAPI application
# --------------------------------------------------

app = FastAPI()

# Initialize SQLite database when the backend starts.
init_db()


# --------------------------------------------------
# CORS configuration
# Allows our React frontend to communicate
# with the FastAPI backend.
# --------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------
# Request model
# --------------------------------------------------


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    messages: list[ChatMessage]
    conversation_id: int | None = None



class RenameConversationRequest(BaseModel):
    title: str


# --------------------------------------------------
# Home endpoint
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "message": "AI Chatbot Backend is running!"
    }





# test db endpoint
@app.get("/db-test")
def database_test():
    with get_connection() as connection:
        result = connection.execute(
            "SELECT COUNT(*) AS count FROM conversations"
        ).fetchone()

    return {
        "database": "connected",
        "conversation_count": result["count"]
    }


# --------------------------------------------------
# conversations endpoint
# --------------------------------------------------

@app.get("/conversations")
def list_conversations():
    """Return all saved conversations."""

    conversations = get_conversations()

    return {
        "conversations": conversations
    }

# --------------------------------------------------
# conversations ID endpoint
# --------------------------------------------------

@app.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: int):
    """Return a conversation and all its messages."""

    # Check whether the conversation exists.
    with get_connection() as connection:
        conversation = connection.execute(
            """
            SELECT id, title, created_at, updated_at
            FROM conversations
            WHERE id = ?
            """,
            (conversation_id,)
        ).fetchone()

    if conversation is None:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    messages = get_conversation_messages(conversation_id)

    return {
        "conversation": dict(conversation),
        "messages": messages
    }


# --------------------------------------------------
# Rename conversation endpoint
# --------------------------------------------------

@app.patch("/conversations/{conversation_id}")
def rename_conversation(
    conversation_id: int,
    request: RenameConversationRequest
):
    """Rename a saved conversation."""
    title = request.title.strip()

    if not title:
        raise HTTPException(
            status_code=400,
            detail="Conversation title cannot be empty"
        )

    if len(title) > 100:
        raise HTTPException(
            status_code=400,
            detail="Conversation title must be 100 characters or fewer"
        )

    updated = update_conversation_title(conversation_id, title)

    if not updated:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    return {
        "message": "Conversation renamed successfully",
        "conversation_id": conversation_id,
        "title": title
    }


# --------------------------------------------------
# Delete conversation endpoint
# --------------------------------------------------

@app.delete("/conversations/{conversation_id}")
def remove_conversation(conversation_id: int):
    """Delete a conversation and its associated messages."""
    deleted = delete_conversation(conversation_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found"
        )

    return {
        "message": "Conversation deleted successfully",
        "conversation_id": conversation_id
    }


# --------------------------------------------------
# Chat endpoint
# --------------------------------------------------


# @app.post("/chat")
# def chat(request: ChatRequest):

#     # ---------------------------------------------------------
#     # 1. Create a conversation if this is the first message.
#     # ---------------------------------------------------------

#     print("CHAT ENDPOINT CALLED")

#     conversation_id = request.conversation_id

#     if conversation_id is None:

#         # Find the first user message.
#         first_user_message = next(
#             (
#                 message
#                 for message in request.messages
#                 if message.role == "user"
#             ),
#             None
#         )

#         # Use the first user message as the conversation title.
#         if first_user_message:
#             title = first_user_message.content.strip()

#             # Keep titles reasonably short.
#             if len(title) > 50:
#                 title = title[:50].rstrip() + "..."
#         else:
#             title = "New Chat"

#         conversation_id = create_conversation(title)

#         # ---------------------------------------------------------
#         # 2. Get the latest user message.
#         # ---------------------------------------------------------

#         latest_user_message = next(
#             (
#                 message
#                 for message in reversed(request.messages)
#                 if message.role == "user"
#             ),
#             None
#         )

#         # ---------------------------------------------------------
#         # 3. Save the user message to SQLite.
#         # ---------------------------------------------------------

#         if latest_user_message:
#             with get_connection() as connection:
#                 connection.execute(
#                     """
#                     INSERT INTO messages
#                         (conversation_id, role, content)
#                     VALUES (?, ?, ?)
#                     """,
#                     (
#                         conversation_id,
#                         latest_user_message.role,
#                         latest_user_message.content
#                     )
#                 )

#         # ---------------------------------------------------------
#         # 4. Build the conversation for Groq.
#         # ---------------------------------------------------------

#         conversation = [
#             {
#                 "role": "system",
#                 "content": (
#                     "You are a helpful AI assistant. "
#                     "Give clear, accurate and concise answers. "
#                     "Use Markdown when it improves readability."
#                 )
#             }
#         ]

#         conversation.extend(
#             [
#                 {
#                     "role": message.role,
#                     "content": message.content
#                 }
#                 for message in request.messages
#             ]
#         )

#         # ---------------------------------------------------------
#         # 5. Generate and stream the AI response.
#         # ---------------------------------------------------------

#         def generate_response():

#             try:
#                 print("Starting Groq request...")
#                 stream = client.chat.completions.create(
#                     model="openai/gpt-oss-120b",
#                     messages=conversation,
#                     stream=True
#                 )
#                 print("Groq stream created successfully")

#                 # Send the conversation ID to the frontend.
#                 yield f'data: {json.dumps({"conversation_id": conversation_id})}\n\n'

#                 # Keep the complete response in memory.
#                 full_response = ""

#                 for chunk in stream:
#                     print("Received chunk:", chunk)
#                     content = chunk.choices[0].delta.content

#                     if content:

#                         # Add token to complete response.
#                         full_response += content

#                         # Immediately send token to frontend.
#                         event = json.dumps({
#                             "token": content
#                         })

#                         yield f"data: {event}\n\n"

#                 # -------------------------------------------------
#                 # 6. Save the assistant response ONLY after
#                 #    the complete stream finishes successfully.
#                 # -------------------------------------------------

#                 if full_response:

#                     with get_connection() as connection:

#                         connection.execute(
#                             """
#                             INSERT INTO messages
#                                 (conversation_id, role, content)
#                             VALUES (?, ?, ?)
#                             """,
#                             (
#                                 conversation_id,
#                                 "assistant",
#                                 full_response
#                             )
#                         )

#                         # Update conversation timestamp.
#                         connection.execute(
#                             """
#                             UPDATE conversations
#                             SET updated_at = CURRENT_TIMESTAMP
#                             WHERE id = ?
#                             """,
#                             (conversation_id,)
#                         )

#                 # Tell frontend that streaming is complete.
#                 yield 'data: {"done": true}\n\n'

#             except Exception as e:

#                 print("Groq streaming error:", str(e))

#                 event = json.dumps({
#                     "error": "The AI response was interrupted. Please try again."
#                 })

#                 yield f"data: {event}\n\n"

#         # ---------------------------------------------------------
#         # IMPORTANT:
#         # StreamingResponse MUST be returned by chat(),
#         # NOT from inside generate_response().
#         # ---------------------------------------------------------

#         return StreamingResponse(
#             generate_response(),
#             media_type="text/event-stream",
#             headers={
#                 "Cache-Control": "no-cache",
#                 "X-Accel-Buffering": "no"
#             }
#         )


@app.post("/chat")
def chat(request: ChatRequest):

    # ---------------------------------------------------------
    # 1. Create a new conversation only if needed.
    # ---------------------------------------------------------

    print("CHAT ENDPOINT CALLED")

    conversation_id = request.conversation_id

    if conversation_id is None:

        # Find the first user message.
        first_user_message = next(
            (
                message
                for message in request.messages
                if message.role == "user"
            ),
            None
        )

        # Use the first user message as the conversation title.
        if first_user_message:
            title = first_user_message.content.strip()

            # Keep titles reasonably short.
            if len(title) > 50:
                title = title[:50].rstrip() + "..."
        else:
            title = "New Chat"

        conversation_id = create_conversation(title)

    # ---------------------------------------------------------
    # 2. Get the latest user message.
    # ---------------------------------------------------------

    latest_user_message = next(
        (
            message
            for message in reversed(request.messages)
            if message.role == "user"
        ),
        None
    )

    # ---------------------------------------------------------
    # 3. Save the latest user message to SQLite.
    # ---------------------------------------------------------

    if latest_user_message:
        with get_connection() as connection:
            connection.execute(
                """
                INSERT INTO messages
                    (conversation_id, role, content)
                VALUES (?, ?, ?)
                """,
                (
                    conversation_id,
                    latest_user_message.role,
                    latest_user_message.content
                )
            )

    # ---------------------------------------------------------
    # 4. Build the conversation for Groq.
    # ---------------------------------------------------------

    conversation = [
        {
            "role": "system",
            "content": (
                "You are a helpful AI assistant. "
                "Give clear, accurate and concise answers. "
                "Use Markdown when it improves readability."
            )
        }
    ]

    conversation.extend(
        [
            {
                "role": message.role,
                "content": message.content
            }
            for message in request.messages
        ]
    )

    # ---------------------------------------------------------
    # 5. Generate and stream the AI response.
    # ---------------------------------------------------------

    def generate_response():

        try:
            print("Starting Groq request...")

            stream = client.chat.completions.create(
                model="openai/gpt-oss-120b",
                messages=conversation,
                stream=True
            )

            print("Groq stream created successfully")

            # Send conversation ID to frontend.
            yield f'data: {json.dumps({"conversation_id": conversation_id})}\n\n'

            # Store complete response.
            full_response = ""

            for chunk in stream:

                print("Received chunk:", chunk)

                content = chunk.choices[0].delta.content

                if content:

                    full_response += content

                    event = json.dumps({
                        "token": content
                    })

                    yield f"data: {event}\n\n"

            # -------------------------------------------------
            # 6. Save assistant response after stream completes.
            # -------------------------------------------------

            if full_response:

                with get_connection() as connection:

                    connection.execute(
                        """
                        INSERT INTO messages
                            (conversation_id, role, content)
                        VALUES (?, ?, ?)
                        """,
                        (
                            conversation_id,
                            "assistant",
                            full_response
                        )
                    )

                    connection.execute(
                        """
                        UPDATE conversations
                        SET updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                        """,
                        (conversation_id,)
                    )

            # Tell frontend streaming is complete.
            yield 'data: {"done": true}\n\n'

        except Exception as e:

            print("Groq streaming error:", str(e))

            event = json.dumps({
                "error": "The AI response was interrupted. Please try again."
            })

            yield f"data: {event}\n\n"

    # ---------------------------------------------------------
    # 7. Return the StreamingResponse.
    # ---------------------------------------------------------

    return StreamingResponse(
        generate_response(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )


    