import json
import os
import uuid
from datetime import datetime, timedelta
from pathlib import Path
import random

DATA_DIR = Path("local_data")
DATA_DIR.mkdir(parents=True, exist_ok=True)

def save_json(filename, data):
    with open(DATA_DIR / filename, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, default=str)
    print(f"Generated {filename}")

def generate_data():
    # 1. Users
    users = {}
    user_list = [
        {"id": "user_1", "name": "Alice Smith", "email": "alice@example.com"},
        {"id": "user_2", "name": "Bob Jones", "email": "bob@example.com"}
    ]
    
    for u in user_list:
        users[u["id"]] = {
            "userId": u["id"],
            "name": u["name"],
            "email": u["email"],
            "created_at": datetime.utcnow().isoformat() + "Z",
            "status": "active"
        }
    save_json("users.json", users)

    # 2. Devices
    devices = {}
    device_types = ["camera", "sensor", "thermostat"]
    locations = ["Living Room", "Kitchen", "Garage", "Bedroom"]
    
    device_list = []
    
    for user_id in users.keys():
        # Each user gets 2-3 devices
        num_devices = random.randint(2, 3)
        for i in range(num_devices):
            dev_id = f"dev_{uuid.uuid4().hex[:8]}"
            dev_type = random.choice(device_types)
            loc = random.choice(locations)
            
            device = {
                "deviceId": dev_id,
                "userId": user_id,
                "name": f"{loc} {dev_type.capitalize()}",
                "type": dev_type,
                "location": loc,
                "status": "online",
                "last_seen": datetime.utcnow().isoformat() + "Z",
                "created_at": datetime.utcnow().isoformat() + "Z"
            }
            devices[dev_id] = device
            device_list.append(device)
            
    save_json("devices.json", devices)

    # 3. Prompts
    prompts = {}
    for dev in device_list:
        # 50% chance a device has a prompt
        if random.choice([True, False]):
            prompt_id = f"prompt_{uuid.uuid4().hex[:8]}"
            prompts[prompt_id] = {
                "promptId": prompt_id,
                "deviceId": dev["deviceId"],
                "prompt_text": f"Alert if motion detected in {dev['location']}",
                "detection_method": "motion",
                "active_days": ["monday", "tuesday", "wednesday", "thursday", "friday"],
                "start_time": "09:00",
                "end_time": "17:00",
                "status": "active",
                "is_active": True,
                "category": "security",
                "priority": "high",
                "created_at": datetime.utcnow().isoformat() + "Z"
            }
    save_json("prompts.json", prompts)

    # 4. Events
    events = {}
    for dev in device_list:
        # Generate 5-10 random events for each device over the last 48 hours
        num_events = random.randint(5, 10)
        for _ in range(num_events):
            event_id = f"evt_{uuid.uuid4().hex[:12]}"
            # Random time in last 48h
            delta = timedelta(
                days=random.randint(0, 1), 
                hours=random.randint(0, 23), 
                minutes=random.randint(0, 59)
            )
            detected_at = (datetime.utcnow() - delta).isoformat() + "Z"
            
            events[event_id] = {
                "eventId": event_id,
                "deviceId": dev["deviceId"],
                "type": "motion_detected" if dev["type"] == "camera" else "status_change",
                "data": {"value": random.randint(0, 100)},
                "detected_at": detected_at,
                "processed": True
            }
    save_json("events.json", events)
    
    # 5. User States (Optional, for testing persistence)
    states = {}
    for u_id in users.keys():
         states[u_id] = {
            "chatId": u_id, # Simulating chat ID as user ID for simplicity
            "state": "awaiting_command",
            "context": {"userId": u_id},
            "history": [],
            "last_interaction": datetime.utcnow().isoformat() + "Z"
         }
    save_json("user_states.json", states)

if __name__ == "__main__":
    generate_data()
