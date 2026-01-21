import asyncio
import sys
import os
from pathlib import Path
from dotenv import load_dotenv

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.config import get_config
from src.tools.email_tools import SendOtpEmailTool

async def test_email():
    # Load environment variables (simulating app startup)
    load_dotenv(".env.local")
    
    print("Loading configuration...")
    try:
        config = get_config()
    except Exception as e:
        print(f"Error loading config: {e}")
        return

    print(f"SMTP Config: {config.email.smtp_server}:{config.email.smtp_port}")
    print(f"User: {config.email.smtp_username}")
    
    tool = SendOtpEmailTool(
        smtp_server=config.email.smtp_server,
        smtp_port=config.email.smtp_port,
        email_address=config.email.smtp_username,
        email_password=config.email.smtp_password,
        use_tls=config.email.use_tls
    )
    
    to_email = "bmjobmjo@gmail.com"
    print(f"Attempting to send OTP to {to_email}...")
    
    try:
        result = await tool.execute(
            email=to_email,
            otp="123456"
        )
        
        if result.get("success"):
            print("\nSUCCESS: Email sent!")
            print(result)
        else:
            print("\nFAILURE: Email not sent.")
            print(result)
            
    except Exception as e:
        print(f"\nEXCEPTION: {e}")

if __name__ == "__main__":
    asyncio.run(test_email())
