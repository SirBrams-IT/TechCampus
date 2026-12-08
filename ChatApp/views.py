"""Messaging API + page.

Security model: every endpoint requires a logged-in user and derives identity
from ``request.user``.  Legacy clients may still send ``user_id`` / ``sender_id``
/ ``user_type`` params; they are accepted but must match the session user.
"""
import json

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from TechApp.models import Conversation, Enrollment, Message, User

MAX_LEN = 4000
PAGE_SIZE = 60
STAFF_ROLES = ("mentor", "admin")


# ------------------------------------------------------------------ helpers
def _is_staff(user):
    return user.is_superuser or getattr(user, "role", "") in STAFF_ROLES


def _presence(user):
    if not user or not getattr(user, 'last_seen', None):
        return False, 'offline'
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    now = timezone.now()
    if (now - user.last_seen) <= timedelta(seconds=90):
        return True, 'Online'
    eat = ZoneInfo('Africa/Nairobi')
    seen_eat = user.last_seen.astimezone(eat)
    now_eat = now.astimezone(eat)
    t_str = seen_eat.strftime('%I:%M %p').lstrip('0')
    if seen_eat.date() == now_eat.date():
        return False, f'last seen today at {t_str}'
    if seen_eat.date() == (now_eat - timedelta(days=1)).date():
        return False, f'last seen yesterday at {t_str}'
    return False, f'last seen {seen_eat.strftime("%d %b")} at {t_str}'


def _display(user):
    return user.name or user.username


def _json_body(request):
    try:
        return json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return {}


def _legacy_identity_ok(request, data=None):
    """Optional legacy params must equal the session user (if supplied)."""
    for source in (request.GET, data or {}):
        for key in ("user_id", "sender_id"):
            val = source.get(key) if hasattr(source, "get") else None
            if val not in (None, "") and str(val) != str(request.user.id):
                return False
    return True


def _member_of(conversation, user):
    return (
        conversation.participants.filter(id=user.id).exists()
        or conversation.admin_participants.filter(id=user.id).exists()
    )


def _user_conversations(user):
    return Conversation.objects.filter(
        Q(participants=user) | Q(admin_participants=user)
    ).distinct()


def _serialize_message(msg, user):
    sender = msg.sender
    return {
        "id": msg.id,
        "content": msg.content,
        "sender_id": sender.id if sender else None,
        "sender_name": _display(sender) if sender else "Unknown",
        "sender_type": getattr(sender, "role", "user") if sender else "user",
        "timestamp": msg.timestamp.isoformat(),
        "is_own": bool(sender and sender.id == user.id),
        "read": msg.read,
    }


def _broadcast(conversation_id, msg):
    """Push an HTTP-sent message to websocket listeners (best effort)."""
    try:
        layer = get_channel_layer()
        if layer is None:
            return
        sender = msg.sender
        async_to_sync(layer.group_send)(
            f"chat_{conversation_id}",
            {
                "type": "chat_message",
                "payload": {
                    "id": msg.id,
                    "message": msg.content,
                    "sender_type": sender.role,
                    "sender_id": sender.id,
                    "sender_name": _display(sender),
                    "timestamp": msg.timestamp.isoformat(),
                    "is_own": False,
                },
            },
        )
    except Exception:
        pass


def _err(message, status=400):
    return JsonResponse({"error": message}, status=status)


# --------------------------------------------------------------------- page
@login_required
def messages_page(request):
    user = request.user
    staff = _is_staff(user)
    if user.role == "student":
        base_template, ctx = "student-main.html", {"studentinfo": user}
    elif staff:
        base_template, ctx = "admin_main.html", {"admininfo": user}
    else:
        return redirect("login")
    ctx.update(
        base_template=base_template,
        chat_me={"id": user.id, "name": _display(user), "role": user.role, "staff": staff},
        open_conversation=request.GET.get("c", ""),
    )
    return render(request, "messages.html", ctx)


# ---------------------------------------------------------------- send
@login_required
@require_http_methods(["POST"])
def send_message(request, conversation_id):
    data = _json_body(request)
    if not _legacy_identity_ok(request, data):
        return _err("Not authorized", 403)
    content = (data.get("content") or "").strip()
    if not content:
        return _err("Message is empty")
    if len(content) > MAX_LEN:
        return _err(f"Message too long (max {MAX_LEN} characters)")

    conversation = get_object_or_404(Conversation, id=conversation_id)
    if not _member_of(conversation, request.user):
        return _err("Not authorized", 403)

    message = Message.objects.create(
        conversation=conversation, sender=request.user, content=content
    )
    conversation.updated_at = timezone.now()
    conversation.save(update_fields=["updated_at"])
    _broadcast(conversation.id, message)

    return JsonResponse(
        {
            "success": True,
            "message_id": message.id,
            "timestamp": message.timestamp.isoformat(),
            "message": _serialize_message(message, request.user),
        }
    )


# ------------------------------------------------------------ read thread
@login_required
@require_http_methods(["GET"])
def get_conversation_messages(request, conversation_id):
    if not _legacy_identity_ok(request):
        return _err("Not authorized", 403)
    conversation = get_object_or_404(Conversation, id=conversation_id)
    user = request.user
    if not _member_of(conversation, user):
        return _err("Not authorized", 403)

    qs = conversation.messages.select_related("sender").order_by("id")
    after, before = request.GET.get("after"), request.GET.get("before")
    has_more = False
    if after and after.isdigit():
        qs = qs.filter(id__gt=int(after))
        items = list(qs[:200])
    else:
        if before and before.isdigit():
            qs = qs.filter(id__lt=int(before))
        total = qs.count()
        items = list(qs[max(total - PAGE_SIZE, 0):])
        has_more = total > PAGE_SIZE

    conversation.messages.exclude(sender=user).filter(read=False).update(read=True)
    is_online, status_text = False, ""
    if conversation.conversation_type == "dm":
        on_staff = conversation.admin_participants.filter(id=user.id).exists()
        pool = conversation.participants.all() if on_staff else conversation.admin_participants.all()
        other = pool.first()
        is_online, status_text = _presence(other)
    is_online, status_text = False, ""
    if conversation.conversation_type == "dm":
        on_staff = conversation.admin_participants.filter(id=user.id).exists()
        pool = conversation.participants.all() if on_staff else conversation.admin_participants.all()
        other = pool.first()
        is_online, status_text = _presence(other)

    is_online, status_text = False, ""
    if conversation.conversation_type == "dm":
        on_staff = conversation.admin_participants.filter(id=user.id).exists()
        pool = conversation.participants.all() if on_staff else conversation.admin_participants.all()
        other = pool.first()
        is_online, status_text = _presence(other)
    return JsonResponse(
        {
            "messages": [_serialize_message(m, user) for m in items],
            "has_more": has_more,
            "is_online": is_online,
            "status_text": status_text,
            "is_online": is_online,
            "status_text": status_text,
            "is_online": is_online,
            "status_text": status_text,
        }
    )


# --------------------------------------------------------------- start DM
@login_required
@require_http_methods(["POST"])
def start_dm(request):
    data = _json_body(request)
    me = request.user
    if me.role == "student":
        other_id = data.get("mentor_id")
        if data.get("student_id") not in (None, "") and str(data["student_id"]) != str(me.id):
            return _err("Not authorized", 403)
        if not other_id:
            return _err("Missing mentor ID")
        student = me
        staff = get_object_or_404(User, id=other_id, role__in=STAFF_ROLES)
    elif _is_staff(me):
        other_id = data.get("student_id")
        if data.get("mentor_id") not in (None, "") and str(data["mentor_id"]) != str(me.id):
            return _err("Not authorized", 403)
        if not other_id:
            return _err("Missing student ID")
        staff = me
        student = get_object_or_404(User, id=other_id, role="student")
    else:
        return _err("Not authorized", 403)

    existing = (
        Conversation.objects.filter(conversation_type="dm", participants=student)
        .filter(admin_participants=staff)
        .first()
    )
    if existing:
        return JsonResponse({"conversation_id": existing.id})
    dm = Conversation.objects.create(conversation_type="dm")
    dm.participants.add(student)
    dm.admin_participants.add(staff)
    return JsonResponse({"conversation_id": dm.id})


# ------------------------------------------------------ conversation list
@login_required
@require_http_methods(["GET"])
def get_user_conversations(request):
    if not _legacy_identity_ok(request):
        return _err("Not authorized", 403)
    user = request.user
    out = []
    qs = _user_conversations(user).order_by("-updated_at").prefetch_related(
        "participants", "admin_participants"
    )
    for conv in qs:
        last = conv.messages.order_by("-id").first()
        unread = conv.messages.filter(read=False).exclude(sender=user).count()
        other_role, is_online, status_text = "", False, ""
        if conv.conversation_type == "dm":
            on_staff_side = conv.admin_participants.filter(id=user.id).exists()
            pool = conv.participants.all() if on_staff_side else conv.admin_participants.all()
            other = pool[0] if pool else None
            name = _display(other) if other else "Unknown"
            other_role = other.role if other else ""
            is_online, status_text = _presence(other)
            is_online, status_text = _presence(other)
            is_online, status_text = _presence(other)
        else:
            name = conv.name or "Unnamed forum"
        out.append(
            {
                "id": conv.id,
                "name": name,
                "type": conv.conversation_type,
                "conversation_type": conv.conversation_type,
                "other_role": other_role,
                "is_online": is_online,
                "status_text": status_text,
                "is_online": is_online,
                "status_text": status_text,
                "is_online": is_online,
                "status_text": status_text,
                "last_message": last.content if last else "",
                "last_message_time": (last.timestamp if last else conv.updated_at).isoformat(),
                "last_is_own": bool(last and last.sender_id == user.id),
                "unread_count": unread,
            }
        )
    return JsonResponse({"conversations": out})


# ------------------------------------------------------------------ forums
@login_required
@require_http_methods(["POST"])
def create_forum(request):
    if not _is_staff(request.user):
        return _err("Only mentors can create forums", 403)
    data = _json_body(request)
    name = (data.get("name") or "").strip()
    if not name:
        return _err("Forum name is required")
    if len(name) > 120:
        return _err("Forum name is too long")
    forum = Conversation.objects.create(conversation_type="forum", name=name)
    forum.admin_participants.add(request.user)
    forum.participants.add(*User.objects.filter(role="student", is_active=True))
    return JsonResponse({"forum_id": forum.id})


# --------------------------------------------------------- people pickers
@login_required
@require_http_methods(["GET"])
def get_available_mentors(request):
    mentors = User.objects.filter(role__in=STAFF_ROLES, is_active=True).exclude(id=request.user.id)
    return JsonResponse(
        {
            "mentors": [
                {"id": m.id, "name": _display(m), "username": m.username, "email": m.email}
                for m in mentors
            ]
        }
    )


@login_required
@require_http_methods(["GET"])
def get_available_students(request):
    if not _is_staff(request.user):
        return _err("Not authorized", 403)
    enrolled_ids = set(
        Enrollment.objects.filter(course__mentor=request.user).values_list("student_id", flat=True)
    )
    students = User.objects.filter(role="student", is_active=True, is_deleted=False).order_by("name", "username")
    rows = [
        {
            "id": s.id,
            "name": _display(s),
            "username": s.username,
            "email": s.email,
            "enrolled": s.id in enrolled_ids,
        }
        for s in students
    ]
    rows.sort(key=lambda r: (not r["enrolled"], r["name"].lower()))
    return JsonResponse({"students": rows})


# ------------------------------------------------------------------ unread
@login_required
@require_http_methods(["GET"])
def unread_count(request):
    count = (
        Message.objects.filter(conversation__in=_user_conversations(request.user))
        .exclude(sender=request.user)
        .filter(read=False)
        .count()
    )
    return JsonResponse({"count": count})
