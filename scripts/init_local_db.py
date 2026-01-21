"""Initialize local database with sample data for testing.

This script creates sample data files in the local_data/ directory.
It is idempotent and safe to run multiple times.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, timedelta

# Add parent directory to path to import src modules
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database.local_db import LocalDB


def get_timestamp(days_ago=0, hours_ago=0, minutes_ago=0):
    """Generate ISO timestamp with offset from now."""
    dt = datetime.utcnow() - timedelta(days=days_ago, hours=hours_ago, minutes=minutes_ago)
    return dt.isoformat() + "Z"


async def init_users(db: LocalDB):
    """Initialize sample users."""
    print("Initializing users...")

    users = [
        {
            "userName": "testuser",
            "mobile": "9074106437",
            "email": "testuser@example.com",
            "status": "active",
            "role": "user",
            "updated_at": get_timestamp(days_ago=5)
        },
        {
            "userName": "demouser",
            "mobile": "9876543210",
            "email": "demouser@example.com",
            "status": "active",
            "role": "admin",
            "updated_at": get_timestamp(days_ago=10)
        }
    ]

    for i, user_data in enumerate(users, 1):
        await db.set('users', f'user{i}', user_data)
        print(f"  Created user: {user_data['userName']}")


async def init_devices(db: LocalDB):
    """Initialize sample devices linked to users."""
    print("\nInitializing devices...")

    devices = [
        {
            "deviceId": "ESP32_001",
            "deviceName": "Living Room Sensor",
            "userId": "user1",
            "userName": "testuser",
            "deviceType": "ESP32",
            "status": "online",
            "lastSeen": get_timestamp(hours_ago=2),
            "ipAddress": "192.168.1.101",
            "firmware": "v1.2.3",
            "capabilities": ["motion", "temperature", "light"],
            "location": {
                "room": "Living Room",
                "floor": "Ground"
            },
            "registered_at": get_timestamp(days_ago=30),
            "updated_at": get_timestamp(hours_ago=2)
        },
        {
            "deviceId": "ESP32_002",
            "deviceName": "Bedroom Camera",
            "userId": "user2",
            "userName": "demouser",
            "deviceType": "ESP32-CAM",
            "status": "online",
            "lastSeen": get_timestamp(minutes_ago=15),
            "ipAddress": "192.168.1.102",
            "firmware": "v1.2.1",
            "capabilities": ["camera", "motion", "sound"],
            "location": {
                "room": "Bedroom",
                "floor": "First"
            },
            "registered_at": get_timestamp(days_ago=15),
            "updated_at": get_timestamp(minutes_ago=15)
        }
    ]

    for device_data in devices:
        await db.set('devices', device_data['deviceId'], device_data)
        print(f"  Created device: {device_data['deviceName']} ({device_data['deviceId']})")


async def init_prompts(db: LocalDB):
    """Initialize sample prompts for AI responses."""
    print("\nInitializing prompts...")

    prompts = [
        {
            "name": "motion_detection_alert",
            "category": "security",
            "template": "Motion detected by {device_name} in {location} at {timestamp}. Please review the alert.",
            "description": "Alert message for motion detection events",
            "variables": ["device_name", "location", "timestamp"],
            "active": True,
            "priority": "high",
            "created_at": get_timestamp(days_ago=60),
            "updated_at": get_timestamp(days_ago=20)
        },
        {
            "name": "temperature_warning",
            "category": "environment",
            "template": "Temperature alert: {device_name} reports {temperature}°C in {location}. This is {condition} the normal range.",
            "description": "Warning message for abnormal temperature readings",
            "variables": ["device_name", "temperature", "location", "condition"],
            "active": True,
            "priority": "medium",
            "created_at": get_timestamp(days_ago=60),
            "updated_at": get_timestamp(days_ago=30)
        },
        {
            "name": "device_offline",
            "category": "system",
            "template": "{device_name} ({device_id}) has been offline since {timestamp}. Last known status: {last_status}.",
            "description": "Notification when a device goes offline",
            "variables": ["device_name", "device_id", "timestamp", "last_status"],
            "active": True,
            "priority": "high",
            "created_at": get_timestamp(days_ago=60),
            "updated_at": get_timestamp(days_ago=10)
        }
    ]

    for i, prompt_data in enumerate(prompts, 1):
        await db.set('prompts', f'prompt{i}', prompt_data)
        print(f"  Created prompt: {prompt_data['name']} ({prompt_data['category']})")


async def init_registration_requests(db: LocalDB):
    """Initialize sample registration requests."""
    print("\nInitializing registration requests...")

    requests = [
        {
            "deviceId": "ESP32_003",
            "deviceName": "Kitchen Sensor",
            "deviceType": "ESP32",
            "requestedBy": "user1",
            "mobile": "9074106437",
            "status": "pending",
            "requestData": {
                "macAddress": "AA:BB:CC:DD:EE:03",
                "ipAddress": "192.168.1.103",
                "firmware": "v1.2.3",
                "capabilities": ["motion", "temperature", "humidity"]
            },
            "requested_at": get_timestamp(hours_ago=5),
            "updated_at": get_timestamp(hours_ago=5)
        },
        {
            "deviceId": "ESP32_004",
            "deviceName": "Garage Door Sensor",
            "deviceType": "ESP32",
            "requestedBy": "user2",
            "mobile": "9876543210",
            "status": "pending",
            "requestData": {
                "macAddress": "AA:BB:CC:DD:EE:04",
                "ipAddress": "192.168.1.104",
                "firmware": "v1.1.9",
                "capabilities": ["door", "motion"]
            },
            "requested_at": get_timestamp(days_ago=1),
            "updated_at": get_timestamp(days_ago=1)
        }
    ]

    for i, request_data in enumerate(requests, 1):
        await db.set('registration_requests', f'request{i}', request_data)
        print(f"  Created registration request: {request_data['deviceName']} ({request_data['status']})")


async def init_user_states(db: LocalDB):
    """Initialize sample user conversation states."""
    print("\nInitializing user states...")

    states = [
        {
            "userId": "user1",
            "userName": "testuser",
            "chatId": "123456789",
            "state": "awaiting_command",
            "context": {
                "last_command": "status",
                "last_device": "ESP32_001",
                "conversation_topic": "device_monitoring"
            },
            "history": [
                {
                    "timestamp": get_timestamp(hours_ago=3),
                    "message": "Show me device status",
                    "response": "Living Room Sensor is online"
                },
                {
                    "timestamp": get_timestamp(hours_ago=2),
                    "message": "Any alerts?",
                    "response": "No active alerts"
                }
            ],
            "last_interaction": get_timestamp(hours_ago=2),
            "updated_at": get_timestamp(hours_ago=2)
        },
        {
            "userId": "user2",
            "userName": "demouser",
            "chatId": "987654321",
            "state": "in_configuration",
            "context": {
                "last_command": "configure",
                "configuring_device": "ESP32_002",
                "configuration_step": "alert_settings"
            },
            "history": [
                {
                    "timestamp": get_timestamp(minutes_ago=30),
                    "message": "Configure bedroom camera",
                    "response": "Starting configuration for Bedroom Camera"
                },
                {
                    "timestamp": get_timestamp(minutes_ago=25),
                    "message": "Set motion detection on",
                    "response": "Motion detection enabled"
                }
            ],
            "last_interaction": get_timestamp(minutes_ago=25),
            "updated_at": get_timestamp(minutes_ago=25)
        }
    ]

    for state_data in states:
        await db.set('user_states', state_data['userId'], state_data)
        print(f"  Created user state: {state_data['userName']} (state: {state_data['state']})")


async def init_events(db: LocalDB):
    """Initialize sample detected events."""
    print("\nInitializing events...")

    events = [
        {
            "eventType": "motion_detected",
            "deviceId": "ESP32_001",
            "deviceName": "Living Room Sensor",
            "userId": "user1",
            "severity": "medium",
            "status": "acknowledged",
            "eventData": {
                "confidence": 0.95,
                "duration": 12,
                "location": "Living Room"
            },
            "message": "Motion detected in Living Room",
            "detected_at": get_timestamp(hours_ago=6),
            "acknowledged_at": get_timestamp(hours_ago=5, minutes_ago=50),
            "updated_at": get_timestamp(hours_ago=5, minutes_ago=50)
        },
        {
            "eventType": "temperature_high",
            "deviceId": "ESP32_001",
            "deviceName": "Living Room Sensor",
            "userId": "user1",
            "severity": "low",
            "status": "resolved",
            "eventData": {
                "temperature": 28.5,
                "threshold": 26.0,
                "location": "Living Room"
            },
            "message": "Temperature above normal threshold",
            "detected_at": get_timestamp(hours_ago=10),
            "resolved_at": get_timestamp(hours_ago=8),
            "updated_at": get_timestamp(hours_ago=8)
        },
        {
            "eventType": "motion_detected",
            "deviceId": "ESP32_002",
            "deviceName": "Bedroom Camera",
            "userId": "user2",
            "severity": "high",
            "status": "active",
            "eventData": {
                "confidence": 0.89,
                "duration": 8,
                "location": "Bedroom",
                "snapshot": "base64_image_data_here"
            },
            "message": "Motion detected in Bedroom",
            "detected_at": get_timestamp(minutes_ago=30),
            "updated_at": get_timestamp(minutes_ago=30)
        },
        {
            "eventType": "device_offline",
            "deviceId": "ESP32_001",
            "deviceName": "Living Room Sensor",
            "userId": "user1",
            "severity": "medium",
            "status": "resolved",
            "eventData": {
                "offline_duration": 180,
                "last_seen": get_timestamp(days_ago=1, hours_ago=2)
            },
            "message": "Device went offline unexpectedly",
            "detected_at": get_timestamp(days_ago=1),
            "resolved_at": get_timestamp(days_ago=1, minutes_ago=-120),
            "updated_at": get_timestamp(days_ago=1, minutes_ago=-120)
        },
        {
            "eventType": "sound_detected",
            "deviceId": "ESP32_002",
            "deviceName": "Bedroom Camera",
            "userId": "user2",
            "severity": "low",
            "status": "acknowledged",
            "eventData": {
                "volume": 65,
                "duration": 5,
                "location": "Bedroom"
            },
            "message": "Sound detected in Bedroom",
            "detected_at": get_timestamp(hours_ago=1),
            "acknowledged_at": get_timestamp(minutes_ago=50),
            "updated_at": get_timestamp(minutes_ago=50)
        }
    ]

    for i, event_data in enumerate(events, 1):
        await db.set('events', f'event{i}', event_data)
        print(f"  Created event: {event_data['eventType']} - {event_data['deviceName']} ({event_data['status']})")


async def init_api_keys(db: LocalDB):
    """Initialize sample API keys."""
    print("\nInitializing API keys...")

    api_keys = [
        {
            "service": "gemini",
            "keyName": "default",
            "apiKey": "AIzaSyDEMO_KEY_12345_SAMPLE_NOT_REAL",
            "status": "active",
            "usage": {
                "total_requests": 1523,
                "last_request": get_timestamp(hours_ago=2),
                "monthly_quota": 100000,
                "used_this_month": 1523
            },
            "rateLimit": {
                "requests_per_minute": 60,
                "requests_per_day": 1500
            },
            "created_at": get_timestamp(days_ago=90),
            "updated_at": get_timestamp(hours_ago=2)
        }
    ]

    for i, key_data in enumerate(api_keys, 1):
        await db.set('api_keys', f'key{i}', key_data)
        print(f"  Created API key: {key_data['service']} - {key_data['keyName']} ({key_data['status']})")


async def main():
    """Main function to initialize all sample data."""
    print("=" * 60)
    print("Initializing Local Database with Sample Data")
    print("=" * 60)

    # Create LocalDB instance (will create directory if needed)
    db = LocalDB('./local_data')

    # Initialize all collections
    await init_users(db)
    await init_devices(db)
    await init_prompts(db)
    await init_registration_requests(db)
    await init_user_states(db)
    await init_events(db)
    await init_api_keys(db)

    print("\n" + "=" * 60)
    print("Database Initialization Complete!")
    print("=" * 60)

    # Display summary
    print("\nSummary:")
    collections = db.list_collections()
    for collection in sorted(collections):
        count = await db.count(collection)
        print(f"  {collection}: {count} documents")

    print(f"\nData directory: {db.data_dir}")
    print("Script is idempotent - safe to run multiple times.")


if __name__ == '__main__':
    asyncio.run(main())
