
from django.contrib.auth import authenticate, login
from django.contrib import messages
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth import logout
from django.http import JsonResponse
from APPGROUP.models import *
import json
from datetime import timedelta
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt  # Optional: only if calling from outside Django

def test(request):
    locations = list(LocationLog.objects.all().values())
    return JsonResponse({'test':locations})


@csrf_exempt
@require_POST
def auto_log_location(request):
    try:
        # 1. Parse the JSON payload sent by your API/fetch
        data = json.loads(request.body)

        # 2. Extract the variables
        user_val = data.get('user', '')
        place_name = ''
        status_val = 'Page-Invoke'
        visibility = 10
        remarks = data.get('remarks', '')
        latitude = data.get('latitude')
        longitude = data.get('longitude')

        # 3. Basic Validation (Check before using coordinates)
        # if not user_val:
        #     return JsonResponse({'status': 'error', 'message': 'User identifier is required'}, status=400)

        if not latitude or not longitude:
            return JsonResponse({'status': 'error', 'message': 'Missing coordinates'}, status=400)

        # 4. Safely build the map URL after validation
        map_url = f"https://maps.google.com/?q={latitude},{longitude}"

        # 5. One-Hour Log Condition Check
        one_hour_ago = timezone.now() - timedelta(hours=1)
        recent_log_exists = LocationLog.objects.filter(
            user=user_val,
            timestamp__gte=one_hour_ago,
            status='Page-Invoke'
        ).exists()

        if recent_log_exists:
            # Return success, but skip database creation to prevent spam
            return JsonResponse({
                'status': 'ignored',
                'message': 'Location already logged within the last hour.'
            }, status=200)

        # 6. Create and save the record to the database
        log = LocationLog.objects.create(
            user=user_val,
            place_name=place_name,
            status=status_val,
            visibility=int(visibility),
            remarks=remarks,
            latitude=str(latitude),
            longitude=str(longitude),
            map_url=map_url
        )

        return JsonResponse({
            'status': 'success',
            'message': 'Location logged successfully',
            'log_id': log.uid
        }, status=201)

    except json.JSONDecodeError:
        return JsonResponse({'status': 'error', 'message': 'Invalid JSON format'}, status=400)
    except ValueError:
        return JsonResponse({'status': 'error', 'message': 'Invalid data type for visibility'}, status=400)
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=500)


def login_view(request):
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect("home")
        else:
            messages.error(request, "Invalid credentials")

    return render(request, "Login_Page.html")


@login_required
def home(request):
    return render(request, "Home.html")

def logout_view(request):
    logout(request)
    return redirect("login")  # redirect to login page

import json
import uuid
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet, InvalidToken
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
# from django.contrib.auth.decorators import login_required

# ==============================================================================
# DEV HARDCODED CONFIG (move to .env / settings.py before pushing to prod)
# ==============================================================================
EMQX_BROKER_URL = "wss://n5179195.ala.asia-southeast1.emqxsl.com:8084/mqtt"
EMQX_COMMAND_TOPIC = "aura/comm1/query"
EMQX_RESPONSE_TOPIC = "aura/comm1/response"
EMQX_USERNAME = "AuraMQTT"
EMQX_PASSWORD = "IamIronman"

# Must match AURA_CRYPTO_KEY in local brain.py
AURA_CRYPTO_KEY = "fg_cgrbzzGgeOLC15mdX4REyMbwAfInGtSfYWSZgtjY="

ALLOWED_CALL_TYPES = {"conversation", "health_check"}
ALLOWED_INPUT_TYPES = {"text", "audio"}
ALLOWED_OUTPUT_TYPES = {"text", "audio", "text-audio"}
ALLOWED_CHANNELS = {"web_ui", "mobile", "cli"}

CONVERSATION_TTL_SEC = 600   # 10 min
HEALTH_CHECK_TTL_SEC = 60    # 1 min


# ==============================================================================
# HELPERS
# ==============================================================================
def _get_fernet() -> Fernet:
    if not AURA_CRYPTO_KEY or AURA_CRYPTO_KEY == "PASTE_YOUR_FERNET_KEY_HERE":
        raise ValueError("Set AURA_CRYPTO_KEY in views.py first.")
    return Fernet(AURA_CRYPTO_KEY.encode("utf-8"))


def _encrypt_text(fernet: Fernet, value: str | None) -> str | None:
    if value is None:
        return None
    text = str(value)
    if text == "":
        return None
    return fernet.encrypt(text.encode("utf-8")).decode("utf-8")


def _decrypt_text(fernet: Fernet, token: str | None, ttl: int) -> str | None:
    if token is None or token == "":
        return None
    if not isinstance(token, str):
        raise ValueError("Encrypted field must be a string or null.")
    return fernet.decrypt(token.encode("utf-8"), ttl=ttl).decode("utf-8")


def _iso_utc(dt: datetime) -> str:
    return (
        dt.astimezone(timezone.utc)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def _normalize_meta(raw_meta, call_type: str) -> dict:
    meta = raw_meta if isinstance(raw_meta, dict) else {}

    ai = str(meta.get("ai") or "Aura").strip() or "Aura"
    input_type = str(meta.get("input_type") or "text").strip().lower()
    output_type = str(meta.get("output_type") or "text").strip().lower()
    channel = str(meta.get("channel") or "web_ui").strip().lower()
    lang = str(meta.get("lang") or "en-US").strip() or "en-US"

    if input_type not in ALLOWED_INPUT_TYPES:
        input_type = "text"
    if output_type not in ALLOWED_OUTPUT_TYPES:
        output_type = "text"
    if channel not in ALLOWED_CHANNELS:
        channel = "web_ui"

    # Keep health checks silent unless explicitly overridden later
    if call_type == "health_check":
        input_type = "text"
        output_type = "text"

    return {
        "ai": ai,
        "input_type": input_type,
        "output_type": output_type,
        "channel": channel,
        "lang": lang,
    }


def _print_payload_pair(label: str, first_title: str, first_obj: dict, second_title: str, second_obj: dict) -> None:
    print("\n" + "=" * 68, flush=True)
    print(f"[{label}] {first_title}:", flush=True)
    print(json.dumps(first_obj, indent=2, ensure_ascii=False), flush=True)
    print(f"[{label}] {second_title}:", flush=True)
    print(json.dumps(second_obj, indent=2, ensure_ascii=False), flush=True)
    print("=" * 68 + "\n", flush=True)


# ==============================================================================
# OPTIONAL TEMPLATE VIEW (ensures CSRF cookie is set on initial page load)
# ==============================================================================

@login_required
@require_GET
@ensure_csrf_cookie
def jarvis_ui(request):
    return render(request, "jarvis_core.html", {
        "cnext": request.user.get_username(),
    })

# ==============================================================================
# 1) OUTBOUND: Browser -> Django -> returns { mqtt, payload }
# ==============================================================================
# @login_required  # Enable before exposing publicly since EMQX creds are returned
@require_POST
def prepare_aura_command(request):
    try:
        body = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    if not isinstance(body, dict):
        return JsonResponse({"error": "JSON body must be an object."}, status=400)

    command = str(body.get("command") or "").strip()
    if not command:
        return JsonResponse({"error": "Command cannot be empty."}, status=400)

    if not EMQX_BROKER_URL or not EMQX_USERNAME or not EMQX_PASSWORD or EMQX_PASSWORD == "YOUR_EMQX_PASSWORD":
        return JsonResponse({"error": "Set EMQX_USERNAME and EMQX_PASSWORD in views.py."}, status=500)

    raw_call_type = str(body.get("Call_type") or "conversation").strip().lower()
    if raw_call_type not in ALLOWED_CALL_TYPES:
        return JsonResponse(
            {"error": f"Invalid Call_type '{raw_call_type}'. Use 'conversation' or 'health_check'."},
            status=400,
        )

    user_name = str(body.get("user") or "Sanjay").strip() or "Sanjay"
    source = str(body.get("source") or "Aura").strip() or "Aura"  # instance name echoed end-to-end
    meta = _normalize_meta(body.get("Meta"), raw_call_type)

    instance_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    ttl_sec = HEALTH_CHECK_TTL_SEC if raw_call_type == "health_check" else CONVERSATION_TTL_SEC
    expires_at = now + timedelta(seconds=ttl_sec)

    try:
        fernet = _get_fernet()
        enc_user = _encrypt_text(fernet, user_name)
        enc_command = _encrypt_text(fernet, command)
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=500)

    # Plain representation (for logging / debugging only)
    plain_payload = {
        "instance_id": instance_id,
        "source": source,
        "Meta": meta,
        "Call_type": raw_call_type,
        "enc": "fernet",
        "user": user_name,
        "command": command,
        "requested_at": _iso_utc(now),
        "expires_at": _iso_utc(expires_at),
    }

    # Actual payload published to aura/comm1/query
    encrypted_payload = {
        "instance_id": instance_id,
        "source": source,
        "Meta": meta,
        "Call_type": raw_call_type,
        "enc": "fernet",
        "user": enc_user,
        "command": enc_command,
        "requested_at": plain_payload["requested_at"],
        "expires_at": plain_payload["expires_at"],
    }

    _print_payload_pair(
        "DJANGO OUT",
        "PLAIN PAYLOAD",
        plain_payload,
        "ENCRYPTED MQTT PAYLOAD",
        encrypted_payload,
    )

    return JsonResponse(
        {
            "mqtt": {
                "url": EMQX_BROKER_URL,
                "command_topic": EMQX_COMMAND_TOPIC,
                "response_topic": EMQX_RESPONSE_TOPIC,
                "username": EMQX_USERNAME,
                "password": EMQX_PASSWORD,
                "qos": 1,
                "retain": False,
            },
            "payload": encrypted_payload,
        }
    )


# ==============================================================================
# 2) INBOUND: Browser forwards raw aura/comm1/response -> Django decrypts
# ==============================================================================
# @login_required
@require_POST
def decrypt_aura_reply(request):
    try:
        encrypted_reply = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    if not isinstance(encrypted_reply, dict):
        return JsonResponse({"error": "Reply payload must be a JSON object."}, status=400)

    if encrypted_reply.get("enc") != "fernet":
        return JsonResponse({"error": "Unsupported or missing 'enc' (expected 'fernet')."}, status=400)

    required_keys = ("instance_id", "user", "command", "response")
    missing = [k for k in required_keys if k not in encrypted_reply]
    if missing:
        return JsonResponse({"error": f"Missing required reply fields: {', '.join(missing)}"}, status=400)

    call_type = str(encrypted_reply.get("Call_type") or "conversation").strip().lower()
    ttl_sec = HEALTH_CHECK_TTL_SEC if call_type == "health_check" else CONVERSATION_TTL_SEC

    try:
        fernet = _get_fernet()
        dec_user = _decrypt_text(fernet, encrypted_reply.get("user"), ttl_sec)
        dec_command = _decrypt_text(fernet, encrypted_reply.get("command"), ttl_sec)
        dec_response = _decrypt_text(fernet, encrypted_reply.get("response"), ttl_sec)
        dec_link = _decrypt_text(fernet, encrypted_reply.get("link"), ttl_sec)
        dec_error = _decrypt_text(fernet, encrypted_reply.get("error"), ttl_sec)
    except InvalidToken:
        return JsonResponse(
            {"error": "Decryption failed (wrong key, tampered token, or token expired)."},
            status=400,
        )
    except ValueError as exc:
        return JsonResponse({"error": str(exc)}, status=400)

    decrypted_reply = {
        "instance_id": encrypted_reply.get("instance_id"),
        "source": encrypted_reply.get("source") or "Aura",
        "Meta": encrypted_reply.get("Meta") if isinstance(encrypted_reply.get("Meta"), dict) else {},
        "Call_type": call_type,
        "enc": "fernet",
        "status": encrypted_reply.get("status") or "SUCCESS",
        "user": dec_user,
        "command": dec_command,
        "response": dec_response,
        "link": dec_link,
        "error": dec_error,
        "requested_at": encrypted_reply.get("requested_at"),
        "expires_at": encrypted_reply.get("expires_at"),
        "responded_at": encrypted_reply.get("responded_at"),
    }

    _print_payload_pair(
        "DJANGO IN",
        "ENCRYPTED MQTT REPLY",
        encrypted_reply,
        "DECRYPTED REPLY PAYLOAD",
        decrypted_reply,
    )

    return JsonResponse(decrypted_reply)