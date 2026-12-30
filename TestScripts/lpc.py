import json
import ssl
import uuid
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from cryptography.fernet import Fernet, InvalidToken

# ==============================================================================
# EMQX CLOUD CONFIG (TLS 8883)
# ==============================================================================
EMQX_HOST = "n5179195.ala.asia-southeast1.emqxsl.com"
EMQX_PORT = 8883
EMQX_USERNAME = "AuraMQTT"
EMQX_PASSWORD = "IamIronman"

COMMAND_TOPIC = "aura/comm1/query"
RESPONSE_TOPIC = "aura/comm1/response"

# MUST match AURA_CRYPTO_KEY in Django views.py
AURA_CRYPTO_KEY = "fg_cgrbzzGgeOLC15mdX4REyMbwAfInGtSfYWSZgtjY="

CONVERSATION_TTL_SEC = 600
HEALTH_CHECK_TTL_SEC = 60

if AURA_CRYPTO_KEY == "PASTE_YOUR_FERNET_KEY_HERE":
    raise RuntimeError("Set AURA_CRYPTO_KEY in brain.py before running.")
if EMQX_PASSWORD == "YOUR_LOCAL_BRAIN_PASSWORD":
    raise RuntimeError("Set EMQX_PASSWORD in brain.py before running.")

fernet = Fernet(AURA_CRYPTO_KEY.encode("utf-8"))


# ==============================================================================
# HELPERS
# ==============================================================================
def iso_utc_now() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def parse_iso_utc(raw_ts: str | None) -> datetime | None:
    if not raw_ts or not isinstance(raw_ts, str):
        return None
    try:
        return datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def encrypt_text(value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return fernet.encrypt(text.encode("utf-8")).decode("utf-8")


def decrypt_text(token: str | None, ttl: int) -> str | None:
    if token is None or token == "":
        return None
    if not isinstance(token, str):
        raise ValueError("Encrypted field must be a string or null.")
    return fernet.decrypt(token.encode("utf-8"), ttl=ttl).decode("utf-8")


def normalize_link(link_value: str | list[str] | tuple[str, ...] | None) -> str | None:
    if link_value is None:
        return None
    if isinstance(link_value, (list, tuple)):
        items = [str(u).strip() for u in link_value if str(u).strip()]
        return ", ".join(items) if items else None
    text = str(link_value).strip()
    return text if text else None


def print_payload_pair(label: str, first_title: str, first_obj: dict, second_title: str, second_obj: dict) -> None:
    print("\n" + "=" * 68, flush=True)
    print(f"[{label}] {first_title}:", flush=True)
    print(json.dumps(first_obj, indent=2, ensure_ascii=False), flush=True)
    print(f"[{label}] {second_title}:", flush=True)
    print(json.dumps(second_obj, indent=2, ensure_ascii=False), flush=True)
    print("=" * 68 + "\n", flush=True)


# ==============================================================================
# COMMAND HANDLER (Plug in Ollama / ollmcp / JARVIS Core here)
# Return (response_text, optional_link_or_comma_separated_links)
# ==============================================================================
def process_command(plain_query: dict) -> tuple[str, str | list[str] | None]:
    command = (plain_query.get("command") or "").strip()
    call_type = plain_query.get("Call_type", "conversation")
    user = plain_query.get("user") or "Sanjay"
    source = plain_query.get("source") or "Aura"

    # Active listener ping: Abraka -> Dabra
    if call_type == "health_check" or command.lower() == "abraka":
        return "Dabra", None

    # Dev example returning comma-separated links
    if command.lower() == "test links":
        return (
            f"[{source}] Here are two sample links for {user}.",
            "https://example.com/status, https://example.com/logs",
        )

    # TODO: Replace with your Ollama (qwen3.5:4b) / ollmcp call
    return f"[{source}] Received from {user}: {command}", None


# ==============================================================================
# MQTT CALLBACKS
# ==============================================================================
def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print(f"[BRAIN] Connected to EMQX TLS ({EMQX_HOST}:{EMQX_PORT})", flush=True)
        client.subscribe(COMMAND_TOPIC, qos=1)
        print(f"[BRAIN] Subscribed to: {COMMAND_TOPIC}", flush=True)
    else:
        print(f"[BRAIN] Connection failed (reason_code={reason_code})", flush=True)


def on_disconnect(client, userdata, disconnect_flags, reason_code, properties):
    print(f"[BRAIN] Disconnected from EMQX (reason_code={reason_code})", flush=True)


def on_message(client, userdata, msg):
    if msg.topic != COMMAND_TOPIC:
        return

    # 1) Parse outer JSON
    try:
        encrypted_query = json.loads(msg.payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"[BRAIN] Dropped invalid JSON on {msg.topic}: {exc}", flush=True)
        return

    if not isinstance(encrypted_query, dict) or encrypted_query.get("enc") != "fernet":
        print("[BRAIN] Dropped message: missing or unsupported 'enc' field.", flush=True)
        return

    instance_id = encrypted_query.get("instance_id")
    if not instance_id:
        print("[BRAIN] Dropped message: missing 'instance_id'.", flush=True)
        return

    # 2) Enforce expires_at before executing
    expires_dt = parse_iso_utc(encrypted_query.get("expires_at"))
    if expires_dt and datetime.now(timezone.utc) > expires_dt:
        print(f"[BRAIN] Dropped expired command (instance_id={instance_id}).", flush=True)
        return

    call_type = str(encrypted_query.get("Call_type") or "conversation").strip().lower()
    ttl_sec = HEALTH_CHECK_TTL_SEC if call_type == "health_check" else CONVERSATION_TTL_SEC

    # 3) Decrypt incoming user & command
    try:
        dec_user = decrypt_text(encrypted_query.get("user"), ttl_sec) or "Sanjay"
        dec_command = decrypt_text(encrypted_query.get("command"), ttl_sec) or ""
    except (InvalidToken, ValueError) as exc:
        print(f"[BRAIN] Decryption failed (instance_id={instance_id}): {exc}", flush=True)
        return

    source = str(encrypted_query.get("source") or "Aura").strip() or "Aura"
    meta = encrypted_query.get("Meta") if isinstance(encrypted_query.get("Meta"), dict) else {}

    plain_query = {
        "instance_id": instance_id,
        "source": source,
        "Meta": meta,
        "Call_type": call_type,
        "enc": "fernet",
        "user": dec_user,
        "command": dec_command,
        "requested_at": encrypted_query.get("requested_at"),
        "expires_at": encrypted_query.get("expires_at"),
    }

    print_payload_pair(
        "BRAIN IN",
        "ENCRYPTED MQTT QUERY",
        encrypted_query,
        "DECRYPTED QUERY PAYLOAD",
        plain_query,
    )

    # 4) Execute command
    try:
        reply_text, raw_link = process_command(plain_query)
        reply_link = normalize_link(raw_link)
        status = "SUCCESS"
        error_text = None
    except Exception as exc:
        reply_text = "Error processing command on local PC."
        reply_link = None
        status = "ERROR"
        error_text = str(exc)

    responded_at = iso_utc_now()

    plain_reply = {
        "instance_id": instance_id,
        "source": source,       # Exact echo of input source (instance name)
        "Meta": meta,           # Exact echo of input Meta
        "Call_type": call_type,
        "enc": "fernet",
        "status": status,
        "user": dec_user,
        "command": dec_command,
        "response": reply_text,
        "link": reply_link,
        "error": error_text,
        "requested_at": encrypted_query.get("requested_at"),
        "expires_at": encrypted_query.get("expires_at"),
        "responded_at": responded_at,
    }

    # Re-encrypt all sensitive fields (fresh Fernet timestamps on reply)
    encrypted_reply = {
        "instance_id": instance_id,
        "source": source,
        "Meta": meta,
        "Call_type": call_type,
        "enc": "fernet",
        "status": status,
        "user": encrypt_text(dec_user),
        "command": encrypt_text(dec_command),
        "response": encrypt_text(reply_text),
        "link": encrypt_text(reply_link),
        "error": encrypt_text(error_text),
        "requested_at": encrypted_query.get("requested_at"),
        "expires_at": encrypted_query.get("expires_at"),
        "responded_at": responded_at,
    }

    print_payload_pair(
        "BRAIN OUT",
        "PLAIN REPLY PAYLOAD",
        plain_reply,
        "ENCRYPTED MQTT REPLY",
        encrypted_reply,
    )

    info = client.publish(
        RESPONSE_TOPIC,
        json.dumps(encrypted_reply),
        qos=1,
        retain=False,
    )
    if info.rc != mqtt.MQTT_ERR_SUCCESS:
        print(f"[BRAIN] Publish failed (rc={info.rc})", flush=True)


def main():
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"aura_local_brain_{uuid.uuid4().hex[:6]}",
    )
    client.username_pw_set(EMQX_USERNAME, EMQX_PASSWORD)
    client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
    client.reconnect_delay_set(min_delay=1, max_delay=30)

    client.on_connect = on_connect
    client.on_disconnect = on_disconnect
    client.on_message = on_message

    client.connect(EMQX_HOST, EMQX_PORT, keepalive=60)
    client.loop_forever()


if __name__ == "__main__":
    main()