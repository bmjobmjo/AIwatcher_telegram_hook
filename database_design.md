# AIWatcher Database Design Document

## 1. Overview
This document outlines the database schema for the **AIWatcher** application. The system uses a NoSQL document-oriented structure, compatible with both **Google Cloud Firestore** (production) and a local JSON-based database (development).

The database is designed to manage users, their IoT devices (cameras), AI-driven automation rules (prompts), event logs, and system configuration.

## 2. Collections Summary

| Collection Name | Description | Key Identifier |
| :--- | :--- | :--- |
| **`users`** | Stores user profiles and account status. | `userId` |
| **`devices`** | IoT devices (cameras) associated with users. | `deviceId` |
| **`prompts`** | Automation rules and natural language prompts. | `promptId` |
| **`events`** | Logs of events triggered by devices/AI. | `eventId` |
| **`user_states`** | Persists chat session history and context. | `chatId` |
| **`registration_requests`** | Manages OTP flows and device registration requests. | `requestId` / `email` |
| **`api_keys`** | Management of external service keys (e.g., Gemini). | `keyName` / `_id` |

---

## 3. Collection Details

### 3.1 `users`
Stores user identity and global account status.

| Field | Type | Description |
| :--- | :--- | :--- |
| `_id` | String | Unique identifier (Same as `userId`). |
| `userId` | String | Unique user identifier (e.g., `user_1` or phone number). |
| `name` | String | Display name of the user. |
| `email` | String | Contact email (optional, verified via OTP). |
| `status` | String | Account status: `active`, `new`, `suspended`. |
| `created_at` | Timestamp | Account creation time (ISO 8601 String in LocalDB). |
| `updated_at` | Timestamp | Last update time. |

### 3.2 `devices`
Represents physical devices (e.g., cameras) owned by users.

| Field | Type | Description |
| :--- | :--- | :--- |
| `_id` | String | Unique identifier (Same as `deviceId`). |
| `deviceId` | String | Unique device ID (e.g., `dev_c1dc230a`). |
| `userId` | String | **Foreign Key** to `users`. Owner of the device. |
| `name` | String | User-friendly name (e.g., "Living Room Camera"). |
| `type` | String | Device type: `camera`, `sensor`. |
| `location` | String | Physical location description. |
| `status` | String | Connection status: `online`, `offline`. |
| `last_seen` | Timestamp | Last heartbeat timestamp. |

### 3.3 `prompts`
Stores the "intelligence" logic. These are natural language rules converted into structured monitoring tasks.

| Field | Type | Description |
| :--- | :--- | :--- |
| `_id` | String | Unique identifier (Same as `promptId`). |
| `promptId` | String | Unique ID (e.g., `prompt_419bb...`). |
| `deviceId` | String | **Foreign Key** to `devices`. Target device. |
| `prompt_text` | String | The natural language rule (e.g., "Notify if a dog is found"). |
| `is_active` | Boolean | Master switch for the rule. |
| `status` | String | Logic status: `active`, `paused`, `deleted`. |
| `active_days` | Array<String> | Days of week (e.g., `["monday", "tuesday"]`). |
| `start_time` | String | Start time in `HH:MM` format. |
| `end_time` | String | End time in `HH:MM` format. |
| `detection_method` | String | `motion_detection` or `periodic`. |
| `detection_frequency` | Integer | Frequency in minutes (if periodic). |
| `priority` | String | Alert priority: `low`, `medium`, `high`. |

### 3.4 `events`
A log of all detections and status changes triggered by devices or prompts.

| Field | Type | Description |
| :--- | :--- | :--- |
| `_id` | String | Unique identifier (Same as `eventId`). |
| `eventId` | String | Unique event ID. |
| `deviceId` | String | **Foreign Key** to `devices`. Source device. |
| `type` | String | Event type: `status_change`, `detection`, `alert`. |
| `data` | Map | Flexible payload. E.g., `{"value": 26}` or `{"label": "person", "confidence": 0.98}`. |
| `detected_at` | Timestamp | When the event occurred. |
| `processed` | Boolean | Whether the event has been handled/notified. |

### 3.5 `user_states`
Stores the "Chat Memory" for the AI Agent. This allows the conversation to persist across sessions.

| Field | Type | Description |
| :--- | :--- | :--- |
| `_id` | String | Unique identifier (Same as `chatId`). |
| `chatId` | String | The chat session ID (often same as `userId`). |
| `history` | Array<Map> | List of message objects `{"role": "user/assistant", "content": "..."}`. |
| `userData` | Map | A cached snapshot of the user's profile for quick access. |
| `registration_status` | String | Current flow state: `new`, `otp_sent`, `active`. |
| `context` | Map | Temporary scratchpad for multi-turn flows (e.g., `{"pending_email": "..."}`). |
| `lastMessageAt` | Timestamp | Timestamp of the last interaction. |

### 3.6 `registration_requests`
Handles temporary states for OTP verification and new device claims.

| Field | Type | Description |
| :--- | :--- | :--- |
| `_id` | String | Unique Key (often Email or Request ID). |
| `email` | String | Email address being verified. |
| `otp` | String | The hashed or plain OTP code. |
| `verified` | Boolean | Verification status. |
| `otp_expires_at` | Timestamp | Expiration time. |
| `otp_attempts` | Integer | Security counter for failed attempts. |

### 3.7 `api_keys`
Stores configuration for external services.

| Field | Type | Description |
| :--- | :--- | :--- |
| `_id` | String | Unique Key ID. |
| `service` | String | Service name (e.g., `gemini`). |
| `apiKey` | String | The actual API credential. (Note: May appear as `apikey` or `api_key` in legacy data). |
| `is_active` | Boolean | Whether this key is enabled. |
| `usage` | Map | Usage statistics `{"total_requests": 123, ...}`. |

---

## 4. Design Notes

### 4.1 Timestamp Handling
*   **Firestore:** Uses native `Timestamp` (and `DatetimeWithNanoseconds` in Python client).
*   **LocalDB:** Uses ISO 8601 Strings (e.g., `"2025-12-08T12:00:00Z"`).
*   **Application Logic:** The application layer must handle serialization (via custom JSON encoders) when sending data to the UI or LLM context to ensure compatibility.

### 4.2 Data Consistency
*   The `users` collection is the source of truth for profile data.
*   The `user_states.userData` field is a *cache*. The Orchestrator re-hydrates this cache from the `users` collection at the start of every turn to ensure consistency.
