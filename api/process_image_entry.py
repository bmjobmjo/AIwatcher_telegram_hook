import base64
import json
import os
import uuid
from datetime import date, datetime

import functions_framework
import pytz
import requests
from google.cloud import firestore
from google.cloud import storage

# Initialize Clients Lazily
db = None
storage_client = None


def get_db():
    global db
    if db is None:
        db = firestore.Client()
    return db


def get_storage():
    global storage_client
    if storage_client is None:
        storage_client = storage.Client()
    return storage_client


def json_serial(obj):
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    return str(obj)


def upload_image_to_bucket(file_obj, project_id: str):
    client = get_storage()
    bucket_name = os.getenv("BUCKET_NAME", f"aiwatcher-images-{project_id}")
    try:
        bucket = client.get_bucket(bucket_name)
    except Exception:
        bucket = client.create_bucket(bucket_name)

    filename = f"{uuid.uuid4()}.jpg"
    blob = bucket.blob(filename)
    file_obj.seek(0)
    blob.upload_from_file(file_obj, content_type="image/jpeg")
    return filename, bucket_name


def get_active_prompts_logic(device_id: str, timezone_str: str = "Asia/Kolkata"):
    """
    Fetch active prompts for a device.

    Convention enforced by app:
      - devices: doc.id == deviceId
      - prompts: doc.id == promptId and prompts.deviceId links to devices.deviceId
    """
    client = get_db()
    try:
        tz = pytz.timezone(timezone_str)
    except Exception:
        tz = pytz.timezone("Asia/Kolkata")

    now = datetime.now(tz)
    current_day = now.strftime("%A").lower()
    current_time = now.strftime("%H:%M:%S")

    print(f"Looking for prompts for deviceId={device_id}")

    prompts_ref = client.collection("prompts")
    docs = list(
        prompts_ref.where("deviceId", "==", device_id)
        .where("is_active", "==", True)
        .stream()
    )

    # Fallback for legacy snake_case (avoid breaking older datasets)
    if not docs:
        docs = list(
            prompts_ref.where("device_id", "==", device_id)
            .where("is_active", "==", True)
            .stream()
        )

    active_prompts = []
    for doc in docs:
        data = doc.to_dict()

        # Day check (missing/empty => active)
        active_days = data.get("active_days")
        if active_days and isinstance(active_days, list):
            days_lower = [str(d).lower() for d in active_days if d is not None]
            if current_day not in days_lower:
                continue

        # Time check (missing => active)
        start = data.get("start_time")
        end = data.get("end_time")
        if start and end:
            start_str = str(start)
            end_str = str(end)
            if not (start_str <= current_time <= end_str):
                continue

        # Enforce promptId == doc.id in the returned payload
        data["promptId"] = doc.id
        active_prompts.append(data)

    print(f"Found {len(active_prompts)} active prompts.")
    return active_prompts, tz


def get_recent_events_str(device_id: str, limit: int = 10):
    """
    Fetch recent events for a device.

    Current convention:
      - events: store deviceId/promptId and doc.id == eventId (this function writes that way)
    Legacy fallback: device_id field.
    """
    client = get_db()
    try:
        events_ref = client.collection("events")

        docs = list(events_ref.where("deviceId", "==", device_id).limit(50).stream())
        if not docs:
            docs = list(events_ref.where("device_id", "==", device_id).limit(50).stream())

        if not docs:
            return "No recent history."

        docs.sort(key=lambda x: x.to_dict().get("timestamp", ""), reverse=True)
        recent_docs = docs[:limit]

        history_list = []
        for doc in recent_docs:
            d = doc.to_dict()
            history_list.append(
                {
                    "event_time": d.get("timestamp", ""),
                    "prompt_text": d.get("prompt_name", "") or d.get("promptId", "") or d.get("prompt_id", ""),
                    "description": d.get("description", "Unknown event"),
                    "detailed_desc": d.get("detailed_desc", ""),
                }
            )

        return json.dumps(history_list, indent=2)
    except Exception as e:
        print(f"Failed to fetch history: {e}")
        return f"Unavailable ({str(e)})"


def call_gemini(image_bytes, prompts, timezone_obj, device_id: str, trigger_reason: str):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return {}, "API Key Missing"

    b64_image = base64.b64encode(image_bytes).decode("utf-8")

    try:
        with open("prompt_template.txt", "r", encoding="utf-8") as f:
            template = f.read()
    except Exception:
        template = "Instructions: {{user_instructions}}. JSON Response only."

    current_time_str = datetime.now(timezone_obj).strftime("%Y-%m-%d %H:%M:%S")
    time_zone_str = str(timezone_obj)
    instructions_json = json.dumps(prompts, default=json_serial, indent=2)
    last_events_str = get_recent_events_str(device_id, limit=10)

    final_prompt = template.replace("{{current_time}}", current_time_str)
    final_prompt = final_prompt.replace("{{time_zone}}", time_zone_str)
    final_prompt = final_prompt.replace("{{last_events}}", last_events_str)
    final_prompt = final_prompt.replace("{{user_instructions}}", instructions_json)
    final_prompt = final_prompt.replace("{{trigger_reason}}", trigger_reason)

    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={api_key}"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": final_prompt},
                    {"inline_data": {"mime_type": "image/jpeg", "data": b64_image}},
                ]
            }
        ]
    }

    try:
        resp = requests.post(
            url,
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=30,
        )
        data = resp.json()

        if "candidates" not in data:
            return {"error": "No candidates", "raw": data}, final_prompt

        raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
        raw_text = raw_text.replace("```json", "").replace("```", "").strip()
        return json.loads(raw_text), final_prompt

    except Exception as e:
        print(f"Gemini Logic Error: {e}")
        return {"error": str(e)}, final_prompt


@functions_framework.http
def process_image_entry(request):
    headers = {
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "POST",
        "Access-Control-Allow-Headers": "Content-Type",
    }
    if request.method == "OPTIONS":
        return ("", 204, headers)
    if request.method != "POST":
        return ("Method not allowed", 405, headers)

    try:
        serial_number = request.form.get("serialNumber")
        api_key = request.form.get("apiKey")
        trigger_reason = request.form.get("triggerReason", "Periodic/Unknown")
        uploaded_file = request.files.get("image")

        if not serial_number or not api_key or not uploaded_file:
            return (json.dumps({"status": "error", "message": "Missing fields"}), 400, headers)

        client = get_db()

        # Auth check
        key_docs = list(client.collection("appkeys").where("key", "==", api_key).limit(1).stream())
        if not key_docs or key_docs[0].to_dict().get("status") != "active":
            return (json.dumps({"status": "error", "message": "Invalid/Inactive API Key"}), 401, headers)

        # Device lookup by serial
        print(f"Searching for device with serial: {serial_number}")
        dev_docs = list(
            client.collection("devices").where("serialnumber", "==", serial_number).limit(1).stream()
        )
        if not dev_docs:
            dev_docs = list(
                client.collection("devices").where("serial_number", "==", serial_number).limit(1).stream()
            )

        if not dev_docs:
            print(f"Device NOT Found for Serial: {serial_number}")
            return (json.dumps({"status": "error", "message": "Device not found"}), 401, headers)

        device_snapshot = dev_docs[0]
        device_data = device_snapshot.to_dict()

        # Canonical id: enforce doc.id == deviceId (use doc.id as source of truth)
        device_id = device_snapshot.id
        if device_data.get("deviceId") and device_data.get("deviceId") != device_id:
            print(f"WARNING: deviceId field mismatch (field={device_data.get('deviceId')} doc={device_id})")

        print(f"Resolved deviceId={device_id}")

        # Device status check (support both old and new flags)
        is_active = device_data.get("is_active")
        status = device_data.get("status")
        if (is_active is False) or (not is_active and status not in ("registered", "active")):
            return (json.dumps({"status": "error", "message": "Device inactive"}), 403, headers)

        # Prompts by deviceId
        active_prompts, tz_obj = get_active_prompts_logic(
            device_id, device_data.get("timezone", "Asia/Kolkata")
        )

        # Upload Image
        image_bytes = uploaded_file.read()
        project_id = os.environ.get("GOOGLE_CLOUD_PROJECT")
        filename, bucket_name = upload_image_to_bucket(uploaded_file, project_id)

        # Call Gemini
        ai_result, used_prompt = call_gemini(image_bytes, active_prompts, tz_obj, device_id, trigger_reason)

        # Log processing (this collection is not part of the strict id linking)
        image_url = f"https://storage.cloud.google.com/{bucket_name}/{filename}"
        try:
            client.collection("camera-image-processing-log").add(
                {
                    "deviceId": device_id,
                    "mac_id": serial_number,
                    "timestamp": datetime.utcnow().isoformat() + "Z",
                    "image_filename": filename,
                    "image_url": image_url,
                    "result_json": ai_result,
                    "generated_prompt": used_prompt,
                    "trigger_reason": trigger_reason,
                    "prompt_count": len(active_prompts),
                }
            )
        except Exception as e:
            print(f"Logging Error: {e}")

        # Save Events (STRICT: doc.id == eventId field)
        events_saved = 0
        for det in ai_result.get("detections", []) if isinstance(ai_result, dict) else []:
            if not isinstance(det, dict) or not det.get("detected"):
                continue

            event_id = f"event_{uuid.uuid4().hex[:12]}"
            event_doc = {
                "eventId": event_id,
                "deviceId": device_id,
                "mac_id": serial_number,
                "promptId": det.get("promptId") or det.get("prompt_id"),
                "prompt_name": det.get("prompt_text"),
                "description": det.get("description"),
                "detailed_desc": det.get("detailed_desc", ""),
                "trigger_reason": trigger_reason,
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "image_file": filename,
            }
            client.collection("events").document(event_id).set(event_doc, merge=True)
            events_saved += 1

        return (
            json.dumps(
                {
                    "status": "success",
                    "events_processed": events_saved,
                    "instructions": {
                        "next_interval": ai_result.get("next_image_interval", 60)
                        if isinstance(ai_result, dict)
                        else 60,
                        "motion": ai_result.get("motion_detected", False)
                        if isinstance(ai_result, dict)
                        else False,
                        "immediate": ai_result.get("immediate_capture", False)
                        if isinstance(ai_result, dict)
                        else False,
                    },
                }
            ),
            200,
            headers,
        )

    except Exception as e:
        print(f"Critical: {e}")
        return (json.dumps({"status": "error", "message": str(e)}), 500, headers)

