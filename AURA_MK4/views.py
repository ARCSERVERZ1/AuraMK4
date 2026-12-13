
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


from datetime import datetime, timedelta, timezone
import json
import os
import random
import time
import uuid

import requests
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

EMQX_BASE_URL = "https://n5179195.ala.asia-southeast1.emqxsl.com:8443/api/v5/"
EMQX_PUBLISH_URL = f"{EMQX_BASE_URL.rstrip('/')}/publish"
COMMAND_TOPIC = "aura/comm1/query"
DEFAULT_EXPIRY_SECONDS = 600


def generate_chat_id() -> int:
    """Generate a random 4-digit chat ID (1000 to 9999)."""
    return random.randint(1000, 9999)


@ensure_csrf_cookie
@require_GET
def aura_core_page(request):
    """Render the J.A.R.V.I.S. Solar Neural-Aura frontend and set the CSRF cookie."""
    return render(request, "jarvis_core.html")


from datetime import datetime, timedelta, timezone
import json
import os
import random
import time
import uuid

import requests
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

EMQX_BASE_URL = "https://n5179195.ala.asia-southeast1.emqxsl.com:8443/api/v5/"
EMQX_PUBLISH_URL = f"{EMQX_BASE_URL.rstrip('/')}/publish"
COMMAND_TOPIC = "aura/comm1/query"
DEFAULT_EXPIRY_SECONDS = 600


def generate_chat_id() -> int:
    """Generate a random 4-digit chat ID (1000 to 9999)."""
    return random.randint(1000, 9999)


@ensure_csrf_cookie
@require_GET
def aura_core_page(request):
    """Render the J.A.R.V.I.S. Solar Neural-Aura frontend and set the CSRF cookie."""
    return render(request, "jarvis_core.html")


@require_POST
def send_command_view(request):
    """Receive command payload from HTML frontend and publish to EMQX MQTT broker."""
    started_at = time.perf_counter()

    api_key = 'fd197a81'
    api_secret = 'RV_U4179waKXxIDR'
    if not api_key or not api_secret:
        return JsonResponse(
            {
                "status": "ERROR",
                "route": "CONFIG_ERR",
                "response": "Server missing EMQX_API_KEY or EMQX_API_SECRET.",
                "error": "Missing EMQX environment credentials",
                "time_sec": 0,
            },
            status=500,
        )

    try:
        body = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {
                "status": "ERROR",
                "route": "BAD_JSON",
                "response": "Invalid JSON payload received.",
                "error": "Invalid JSON body",
                "time_sec": 0,
            },
            status=400,
        )

    command_text = str(body.get("command") or body.get("message") or "").strip()
    if not command_text:
        return JsonResponse(
            {
                "status": "ERROR",
                "route": "EMPTY_CMD",
                "response": "Command text cannot be empty.",
                "error": "Empty command",
                "time_sec": 0,
            },
            status=400,
        )

    raw_chat_id = body.get("chat_id")
    try:
        parsed_chat_id = int(raw_chat_id) if raw_chat_id is not None else None
        active_chat_id = (
            parsed_chat_id
            if parsed_chat_id is not None and 1000 <= parsed_chat_id <= 9999
            else generate_chat_id()
        )
    except (TypeError, ValueError):
        active_chat_id = generate_chat_id()

    user_name = str(body.get("user") or "Sanjay").strip()
    meta_data = body.get("Meta") if isinstance(body.get("Meta"), dict) else {"AI": "Aura"}
    call_type = str(body.get("Call_type") or "conversation").strip()
    requested_output = str(body.get("output") or "TEXT").strip().upper()

    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=DEFAULT_EXPIRY_SECONDS)
    instance_id = str(uuid.uuid4())

    command_payload = {
        "instance_id": instance_id,
        "chat_id": active_chat_id,
        "user": user_name,
        "Meta": meta_data,
        "Call_type": call_type,
        "command": command_text,
        "requested_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
    }

    emqx_body = {
        "topic": COMMAND_TOPIC,
        "qos": 1,
        "retain": False,
        "payload": json.dumps(command_payload),
    }

    try:
        session = requests.Session()
        # Prevent Windows from picking up PythonAnywhere's proxy.server environment setting
        if os.name == "nt":
            session.trust_env = False

        emqx_res = session.post(
            EMQX_PUBLISH_URL,
            json=emqx_body,
            auth=(api_key, api_secret),
            timeout=10,
        )
        elapsed_sec = round(time.perf_counter() - started_at, 3)

        if not emqx_res.ok:
            return JsonResponse(
                {
                    "status": "ERROR",
                    "route": "EMQX_ERR",
                    "request_id": instance_id[:8],
                    "instance_id": instance_id,
                    "chat_id": active_chat_id,
                    "response": f"EMQX publish rejected ({emqx_res.status_code}).",
                    "error": emqx_res.text,
                    "time_sec": elapsed_sec,
                },
                status=502,
            )

        try:
            emqx_reply = emqx_res.json() if emqx_res.text else {}
        except ValueError:
            emqx_reply = {"raw": emqx_res.text}

        return JsonResponse(
            {
                "status": "SUCCESS",
                "route": "EMQX_MQTT",
                "request_id": instance_id[:8],
                "instance_id": instance_id,
                "chat_id": active_chat_id,
                "session_id": str(active_chat_id),
                "input": command_text,
                "output": requested_output,
                "response": f'Sent to Aura [Chat #{active_chat_id}]: "{command_text}"',
                "reprompt": True,
                "time_sec": elapsed_sec,
                "emqx_status": emqx_res.status_code,
                "emqx_response": emqx_reply,
                "mqtt_payload": command_payload,
                "error": None,
            }
        )

    except requests.exceptions.RequestException as exc:
        elapsed_sec = round(time.perf_counter() - started_at, 3)
        return JsonResponse(
            {
                "status": "ERROR",
                "route": "NETWORK_ERR",
                "request_id": instance_id[:8],
                "instance_id": instance_id,
                "chat_id": active_chat_id,
                "response": "Failed to reach EMQX Cloud broker.",
                "error": str(exc),
                "time_sec": elapsed_sec,
            },
            status=504,
        )