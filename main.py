import os
import json
import logging
import asyncio
from flask import Request, jsonify
import functions_framework

# Import core project modules
from src.config import get_cached_config
from src.database import get_database
from src.orchestrator import ChatOrchestrator

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global instances to reuse across invocations (Warm Start)
_orchestrator = None

def get_orchestrator():
    """
    Lazy initialization of the Orchestrator to ensure faster cold starts
    and reuse of connections in warm instances.
    """
    global _orchestrator
    if _orchestrator:
        return _orchestrator

    try:
        logger.info("Initializing ChatOrchestrator...")
        config = get_cached_config()
        
        # Initialize Database
        db = get_database(config)
        
        # Initialize Orchestrator
        # We pass None for email_sender for now in this cloud function context
        # unless we specifically configure SMTP in env vars.
        _orchestrator = ChatOrchestrator(
            gemini_api_key=config.gemini.api_key,
            db_client=db,
            config=config,
            email_sender=None 
        )
        logger.info("ChatOrchestrator initialized successfully.")
        return _orchestrator
    except Exception as e:
        logger.error(f"Failed to initialize Orchestrator: {e}")
        raise

async def process_telegram_update(update: dict):
    """
    Extracts data from Telegram update and feeds it to the Orchestrator.
    """
    try:
        message = update.get("message", {})
        
        # Handle cases like edited_message if needed, for now focus on 'message'
        if not message:
            return None

        chat_id = str(message.get("chat", {}).get("id"))
        user = message.get("from", {})
        text = message.get("text")
        
        if not chat_id or not text:
            return None

        logger.info(f"Processing message from chat_id={chat_id}: {text}")

        # Construct User Data Snapshot
        user_data = {
            "userId": chat_id, # Telegram ID maps to System User ID
            "name": f"{user.get('first_name', '')} {user.get('last_name', '')}".strip(),
            "username": user.get("username"),
            "platform": "telegram"
        }

        # Get the Orchestrator
        orchestrator = get_orchestrator()

        # Run the full processing loop
        response_text = await orchestrator.process_message(
            chat_id=chat_id,
            user_message=text,
            user_data=user_data
        )

        # Log the response
        logger.info(f"Generated response: {response_text[:50]}...")

        return {
            "method": "sendMessage",
            "chat_id": chat_id,
            "text": response_text
        }

    except Exception as e:
        logger.error(f"Error in process_telegram_update: {e}", exc_info=True)
        return {
            "method": "sendMessage",
            "chat_id": chat_id if 'chat_id' in locals() else None,
            "text": "I encountered an internal error. Please try again later."
        }

@functions_framework.http
def telegram_webhook(request: Request):
    """
    Entry point for the Cloud Function.
    """
    # 1. Method Check
    if request.method != "POST":
        return "Only POST allowed", 405

    # 2. Parse Payload
    try:
        update = request.get_json(silent=True)
        if not update:
            return "Invalid JSON", 400
            
        # 3. Async Execution
        # We run the async process_telegram_update synchronously here
        response_payload = asyncio.run(process_telegram_update(update))

        if response_payload and response_payload.get("chat_id"):
            return jsonify(response_payload)
        
        return "OK", 200

    except Exception as e:
        logger.error(f"Global error in webhook: {e}", exc_info=True)
        return "Internal Error", 500