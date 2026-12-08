"""Course journey, mentor -> student:

    Mentor builds course (modules, lessons)  ->  sets assignments
    Student browses -> pays -> mentor approves -> learns lesson by lesson (progress saved)
    Student submits assignments -> mentor grades with feedback -> both sides track progress.
"""
import logging
import os
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.conf import settings
from django.db.models import Avg, Count, Max, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from TechApp.models import (
    Assignment, Course, Enrollment, Lesson, LessonProgress, Module, Payment, Submission, User,
)

logger = logging.getLogger(__name__)
NAIROBI = ZoneInfo("Africa/Nairobi")
MAX_UPLOAD = 10 * 1024 * 1024
ALLOWED_EXT = {
    ".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".csv", ".txt", ".md", ".zip", ".rar", ".7z",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".py", ".js", ".ts", ".html", ".css", ".java", ".c", ".cpp", ".php", ".ipynb", ".json", ".sql",
}


# ----------------------------------------------------------------- helpers
def _is_mentor(u):
    return u.is_authenticated and (u.is_superuser or getattr(u, "role", "") in ("mentor", "admin"))


def _deny(request, msg="Access denied."):
    messages.error(request, msg)
    return redirect("login")


def _my_courses(user):
    qs = Course.objects.all()
    return qs if user.is_superuser else qs.filter(mentor=user)


def _check_upload(f):
    if not f:
        return None
    if f.size > MAX_UPLOAD:
        return "That file is larger than 10 MB."
    if os.path.splitext(f.name)[1].lower() not in ALLOWED_EXT:
        return "That file type isn't supported. Try PDF, DOCX, ZIP, an image or a code file."
    return None


def _mail(user, subject, body):
    if user and getattr(user, "email", None):
        try:
            send_mail(subject, body + "\n\nSirBrams Tech Virtual Campus", settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
        except Exception:  # pragma: no cover
            logger.exception("mail failed")


def _parse_local_dt(value):
    """<input type=datetime-local> is entered in Nairobi time."""
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M").replace(tzinfo=NAIROBI)
    except ValueError:
        return None


def _course_card_qs():
    return Course.objects.select_related("mentor").annotate(
        lesson_total=Count("modules__lessons", distinct=True),
        module_total=Count("modules", distinct=True),
        learners=Count("enrollments", filter=Q(enrollments__status="approved"), distinct=True),
    )


# ----------------------------------------------------------------- public catalogue
def courses(request):
    """Public courses page: newest first, searchable. The home page links here."""
    q = (request.GET.get("q") or "").strip()
    sort = request.GET.get("sort", "new")
    qs = _course_card_qs()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(code__icontains=q) | Q(mentor__name__icontains=q))
    qs = qs.order_by({"new": "-created_at", "low": "amount", "high": "-amount", "popular": "-learners"}.get(sort, "-created_at"), "-created_at")
    page = Paginator(qs, 12).get_page(request.GET.get("page"))
    states = {}
    if request.user.is_authenticated and getattr(request.user, "role", "") == "student":
        states = dict(Enrollment.objects.filter(student=request.user).values_list("course_id", "status"))
    return render(request, "courses.html", {
        "page_obj": page, "q": q, "sort": sort, "total": page.paginator.count, "states": states,
    })


def course_detail(request, course_id):
    course = get_object_or_404(_course_card_qs(), id=course_id)
    modules = course.modules.prefetch_related("lessons").all()
    state = None
    if request.user.is_authenticated and getattr(request.user, "role", "") == "student":
        state = Enrollment.objects.filter(student=request.user, course=course).values_list("status", flat=True).first()
    more = _course_card_qs().exclude(id=course.id).order_by("-created_at")[:3]
    return render(request, "course_detail.html", {
        "course": course, "modules": modules, "state": state, "more_courses": more,
        "assignment_count": course.assignments.filter(is_published=True).count(),
    })


# ----------------------------------------------------------------- student: browse / learn
@login_required(login_url="login")
def available_courses(request, user_id):
    if request.user.id != user_id or getattr(request.user, "role", "") != "student":
        return _deny(request, "Access denied! Only students can access this page.")
    q = (request.GET.get("q") or "").strip()
    qs = _course_card_qs().order_by("-created_at")
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(description__icontains=q) | Q(code__icontains=q) | Q(mentor__name__icontains=q))
    states = dict(Enrollment.objects.filter(student=request.user).values_list("course_id", "status"))
    return render(request, "available_courses.html", {
        "studentinfo": request.user, "courses": qs, "states": states, "enrolled_ids": set(states), "q": q,
    })


@login_required(login_url="login")
def enrolled_courses(request, user_id):
    if request.user.id != user_id or getattr(request.user, "role", "") != "student":
        return _deny(request, "Access denied! Only students can access this page.")
    rows = []
    for e in Enrollment.objects.filter(student=request.user).select_related("course", "course__mentor").order_by("-created_at"):
        done, total, pct = e.progress_summary()
        e.done, e.total, e.pct = done, total, pct
        nxt = None
        if e.has_access:
            done_ids = set(LessonProgress.objects.filter(student=request.user, completed=True, lesson__module__course=e.course).values_list("lesson_id", flat=True))
            nxt = Lesson.objects.filter(module__course=e.course).exclude(id__in=done_ids).order_by("module__order", "order").first()
        e.next_lesson = nxt
        e.open_assignments = Assignment.objects.filter(course=e.course, is_published=True).exclude(submissions__student=request.user).count() if e.has_access else 0
        rows.append(e)
    return render(request, "enrolled_courses.html", {
        "studentinfo": request.user, "enrollments": rows,
        "active_count": sum(1 for e in rows if e.has_access),
        "waiting_count": sum(1 for e in rows if e.is_paid and not e.has_access),
    })


@login_required(login_url="login")
def learning(request, student_id, course_id):
    if request.user.id != student_id or getattr(request.user, "role", "") != "student":
        return _deny(request, "Access denied! Only students can access this page.")
    student = request.user
    course = get_object_or_404(Course.objects.select_related("mentor"), id=course_id)
    enrollment = Enrollment.objects.filter(student=student, course=course).first()
    if not enrollment or not enrollment.has_access:
        if enrollment and enrollment.is_paid:
            messages.info(request, "Payment received. Your mentor will approve your enrolment shortly.")
            return redirect("mycourses", user_id=student.id)
        messages.info(request, "Enrol in this course to start learning.")
        return redirect("payment", user_id=student.id, course_id=course.id)

    modules = list(course.modules.prefetch_related("lessons").all())
    done_ids = set(LessonProgress.objects.filter(student=student, completed=True, lesson__module__course=course).values_list("lesson_id", flat=True))
    flat = []
    for m in modules:
        m.lesson_list = list(m.lessons.all())
        m.done_count = sum(1 for l in m.lesson_list if l.id in done_ids)
        m.total = len(m.lesson_list)
        for l in m.lesson_list:
            l.done = l.id in done_ids
            flat.append(l)

    current = None
    wanted = request.GET.get("lesson")
    if wanted and wanted.isdigit():
        current = next((l for l in flat if l.id == int(wanted)), None)
    if current is None:
        current = next((l for l in flat if not l.done), flat[0] if flat else None)
    idx = flat.index(current) if current in flat else -1
    for m in modules:
        m.is_open = any(l is current for l in m.lesson_list) or (current is None and m is modules[0])
        for l in m.lesson_list:
            l.is_current = l is current

    total, done = len(flat), len(done_ids & {l.id for l in flat})
    assignments = list(Assignment.objects.filter(course=course, is_published=True))
    subs = {s.assignment_id: s for s in Submission.objects.filter(student=student, assignment__course=course)}
    for a in assignments:
        a.sub = subs.get(a.id)

    return render(request, "learning_page.html", {
        "studentinfo": student, "student": student, "course": course, "enrollment": enrollment,
        "modules": modules, "lesson": current,
        "prev_lesson": flat[idx - 1] if idx > 0 else None,
        "next_lesson": flat[idx + 1] if 0 <= idx < len(flat) - 1 else None,
        "lesson_number": idx + 1, "lesson_total": total,
        "done": done, "total": total, "percent": int(round(done * 100 / total)) if total else 0,
        "assignments": assignments, "mentor": course.mentor,
        "finished": bool(total and done == total),
    })


@login_required(login_url="login")
@require_POST
def lesson_toggle(request, lesson_id):
    lesson = get_object_or_404(Lesson.objects.select_related("module__course"), id=lesson_id)
    course = lesson.module.course
    if getattr(request.user, "role", "") != "student" or not Enrollment.objects.filter(student=request.user, course=course, status="approved").exists():
        return JsonResponse({"error": "Not allowed"}, status=403)
    completed = request.POST.get("completed", "true").lower() in ("1", "true", "on", "yes")
    lp, _ = LessonProgress.objects.get_or_create(student=request.user, lesson=lesson)
    lp.completed = completed
    lp.completed_at = timezone.now() if completed else None
    lp.save()
    total = Lesson.objects.filter(module__course=course).count()
    done = LessonProgress.objects.filter(student=request.user, completed=True, lesson__module__course=course).count()
    return JsonResponse({
        "ok": True, "completed": completed, "done": done, "total": total,
        "percent": int(round(done * 100 / total)) if total else 0,
        "module_done": LessonProgress.objects.filter(student=request.user, completed=True, lesson__module=lesson.module).count(),
    })


# ----------------------------------------------------------------- student: assignments
def _student_assignment_rows(student):
    course_ids = Enrollment.objects.filter(student=student, status="approved").values_list("course_id", flat=True)
    subs = {s.assignment_id: s for s in Submission.objects.filter(student=student)}
    rows = []
    for a in Assignment.objects.filter(course_id__in=course_ids, is_published=True).select_related("course", "module"):
        a.sub = subs.get(a.id)
        a.state = "graded" if a.sub and a.sub.status == "graded" else "returned" if a.sub and a.sub.status == "returned" else "submitted" if a.sub else ("late" if a.is_overdue else "todo")
        rows.append(a)
    far = timezone.now() + timedelta(days=3650)
    rows.sort(key=lambda a: (a.state in ("graded", "submitted"), a.due_date or far))
    return rows


@login_required(login_url="login")
def student_assignments(request):
    if getattr(request.user, "role", "") != "student":
        return _deny(request, "Access denied! Only students can access this page.")
    rows = _student_assignment_rows(request.user)
    tab = request.GET.get("s", "all")
    counts = {k: sum(1 for a in rows if a.state in v) for k, v in {"todo": ("todo", "late", "returned"), "submitted": ("submitted",), "graded": ("graded",)}.items()}
    shown = rows if tab == "all" else [a for a in rows if a.state in {"todo": ("todo", "late", "returned"), "submitted": ("submitted",), "graded": ("graded",)}.get(tab, ())]
    return render(request, "student_assignments.html", {"studentinfo": request.user, "assignments": shown, "tab": tab, "counts": counts, "all_count": len(rows)})


@login_required(login_url="login")
def assignment_detail(request, assignment_id):
    a = get_object_or_404(Assignment.objects.select_related("course", "course__mentor", "module"), id=assignment_id, is_published=True)
    user = request.user
    if getattr(user, "role", "") != "student" or not Enrollment.objects.filter(student=user, course=a.course, status="approved").exists():
        return _deny(request, "You need an active enrolment in this course to open its assignments.")
    sub = Submission.objects.filter(assignment=a, student=user).first()
    locked = bool(sub and sub.status == "graded")
    closed = bool(a.is_overdue and not a.allow_late and not sub)

    if request.method == "POST":
        if locked:
            messages.info(request, "This work has already been graded.")
        elif closed:
            messages.error(request, "The deadline has passed and late work isn't accepted.")
        else:
            answer = (request.POST.get("answer") or "").strip()[:20000]
            link = (request.POST.get("link") or "").strip()[:500]
            f = request.FILES.get("file")
            err = _check_upload(f)
            if err:
                messages.error(request, err)
            elif not (answer or link or f or (sub and sub.file)):
                messages.error(request, "Add an answer, a link or a file before submitting.")
            else:
                sub = sub or Submission(assignment=a, student=user)
                sub.answer, sub.link = answer, link
                if f:
                    sub.file = f
                sub.is_late = a.is_overdue
                sub.status = "submitted"
                sub.save()
                _mail(a.course.mentor, f"New submission - {a.title}",
                      f"{user.name or user.username} submitted '{a.title}' ({a.course.title}). Grade it in Assignments.")
                messages.success(request, "Submitted. Your mentor will review it.")
                return redirect("assignment_detail", assignment_id=a.id)
    return render(request, "assignment_detail.html", {"studentinfo": user, "a": a, "sub": sub, "locked": locked, "closed": closed})


# ----------------------------------------------------------------- mentor: assignments
@login_required(login_url="login")
def mentor_assignments(request):
    if not _is_mentor(request.user):
        return _deny(request, "Access denied! Mentors only.")
    courses_qs = _my_courses(request.user)
    cid = request.GET.get("course")
    items = Assignment.objects.filter(course__in=courses_qs).select_related("course", "module").annotate(
        sub_total=Count("submissions", distinct=True),
        sub_pending=Count("submissions", filter=Q(submissions__status="submitted"), distinct=True),
        sub_graded=Count("submissions", filter=Q(submissions__status="graded"), distinct=True),
    )
    if cid and cid.isdigit():
        items = items.filter(course_id=int(cid))
    roster = {c.id: c.enrollments.filter(status="approved").count() for c in courses_qs}
    items = list(items)
    for a in items:
        a.roster = roster.get(a.course_id, 0)
    return render(request, "mentor_assignments.html", {
        "admininfo": request.user, "assignments": items, "courses": courses_qs, "course_filter": int(cid) if cid and cid.isdigit() else None,
        "pending_total": sum(a.sub_pending for a in items),
    })


@login_required(login_url="login")
def assignment_form(request, assignment_id=None):
    if not _is_mentor(request.user):
        return _deny(request, "Access denied! Mentors only.")
    courses_qs = _my_courses(request.user)
    a = get_object_or_404(Assignment, id=assignment_id, course__in=courses_qs) if assignment_id else None
    modules = Module.objects.filter(course__in=courses_qs).select_related("course")
    initial_course = request.GET.get("course")

    if request.method == "POST":
        course = courses_qs.filter(id=request.POST.get("course") or 0).first()
        title = (request.POST.get("title") or "").strip()
        f = request.FILES.get("attachment")
        err = _check_upload(f) or ("Choose a course." if not course else "") or ("Give the assignment a title." if not title else "")
        try:
            max_score = int(request.POST.get("max_score") or 100)
            if not 1 <= max_score <= 1000:
                raise ValueError
        except ValueError:
            err = err or "Max score must be between 1 and 1000."
            max_score = 100
        if err:
            messages.error(request, err)
        else:
            is_new = a is None
            a = a or Assignment(created_by=request.user)
            a.course, a.title = course, title
            a.instructions = (request.POST.get("instructions") or "").strip()
            a.module = modules.filter(id=request.POST.get("module") or 0, course=course).first()
            a.due_date = _parse_local_dt(request.POST.get("due_date"))
            a.max_score = max_score
            a.allow_late = request.POST.get("allow_late") == "on"
            a.is_published = request.POST.get("is_published") == "on"
            if f:
                a.attachment = f
            a.save()
            if is_new and a.is_published:
                for e in Enrollment.objects.filter(course=course, status="approved").select_related("student"):
                    _mail(e.student, f"New assignment - {a.title}", f"Your mentor posted '{a.title}' in {course.title}." + (f" Due {a.due_date.astimezone(NAIROBI):%d %b %Y, %H:%M}." if a.due_date else ""))
            messages.success(request, "Assignment saved.")
            return redirect("assignment_submissions", assignment_id=a.id) if not is_new else redirect("mentor_assignments")
    return render(request, "assignment_form.html", {"admininfo": request.user, "a": a, "courses": courses_qs, "modules": modules, "initial_course": initial_course})


@login_required(login_url="login")
@require_POST
def assignment_delete(request, assignment_id):
    if not _is_mentor(request.user):
        return _deny(request)
    a = get_object_or_404(Assignment, id=assignment_id, course__in=_my_courses(request.user))
    a.delete()
    messages.success(request, "Assignment deleted.")
    return redirect("mentor_assignments")


@login_required(login_url="login")
def assignment_submissions(request, assignment_id):
    if not _is_mentor(request.user):
        return _deny(request, "Access denied! Mentors only.")
    a = get_object_or_404(Assignment.objects.select_related("course"), id=assignment_id, course__in=_my_courses(request.user))
    subs = {s.student_id: s for s in a.submissions.select_related("student")}
    rows = []
    for e in Enrollment.objects.filter(course=a.course, status="approved").select_related("student").order_by("student_name"):
        s = subs.get(e.student_id)
        rows.append({"student": e.student, "sub": s})
    rows.sort(key=lambda r: ({"submitted": 0, "returned": 2, "graded": 3}.get(r["sub"].status, 1) if r["sub"] else 4))
    graded = [r["sub"].score for r in rows if r["sub"] and r["sub"].score is not None]
    return render(request, "assignment_submissions.html", {
        "admininfo": request.user, "a": a, "rows": rows,
        "stats": {"roster": len(rows), "submitted": sum(1 for r in rows if r["sub"]), "graded": len(graded),
                  "avg": (sum(graded) / len(graded)) if graded else None},
    })


@login_required(login_url="login")
@require_POST
def grade_submission(request, submission_id):
    if not _is_mentor(request.user):
        return _deny(request)
    s = get_object_or_404(Submission.objects.select_related("assignment", "assignment__course", "student"), id=submission_id, assignment__course__in=_my_courses(request.user))
    back = redirect("assignment_submissions", assignment_id=s.assignment_id)
    feedback = (request.POST.get("feedback") or "").strip()[:5000]
    if request.POST.get("action") == "return":
        s.status, s.feedback, s.score = "returned", feedback, None
        s.graded_by, s.graded_at = request.user, timezone.now()
        s.save()
        _mail(s.student, f"Please revise - {s.assignment.title}", f"Your mentor asked for changes:\n\n{feedback or 'See your assignment page.'}")
        messages.success(request, "Returned to the student for rework.")
        return back
    try:
        score = Decimal(request.POST.get("score", ""))
    except InvalidOperation:
        messages.error(request, "Enter a numeric score.")
        return back
    if score < 0 or score > s.assignment.max_score:
        messages.error(request, f"Score must be between 0 and {s.assignment.max_score}.")
        return back
    s.score, s.feedback, s.status = score, feedback, "graded"
    s.graded_by, s.graded_at = request.user, timezone.now()
    s.save()
    _mail(s.student, f"Graded - {s.assignment.title}", f"You scored {score:g}/{s.assignment.max_score}.\n\n{feedback}")
    messages.success(request, f"Graded {s.student.name or s.student.username}.")
    return back


# ----------------------------------------------------------------- mentor: track progress
@login_required(login_url="login")
def mentor_course_progress(request, course_id):
    if not _is_mentor(request.user):
        return _deny(request, "Access denied! Mentors only.")
    course = get_object_or_404(_my_courses(request.user), id=course_id)
    total_lessons = Lesson.objects.filter(module__course=course).count()
    assignments = list(course.assignments.filter(is_published=True))
    rows = []
    for e in Enrollment.objects.filter(course=course).select_related("student").order_by("-created_at"):
        st = e.student
        done = LessonProgress.objects.filter(student=st, completed=True, lesson__module__course=course).count()
        subs = Submission.objects.filter(student=st, assignment__course=course)
        last = LessonProgress.objects.filter(student=st, lesson__module__course=course).aggregate(m=Max("completed_at"))["m"]
        avg = subs.filter(status="graded").aggregate(a=Avg("score"))["a"]
        rows.append({
            "enrollment": e, "student": st, "done": done, "total": total_lessons,
            "pct": int(round(done * 100 / total_lessons)) if total_lessons else 0,
            "submitted": subs.count(), "graded": subs.filter(status="graded").count(), "avg": avg, "last": last,
        })
    active = [r for r in rows if r["enrollment"].has_access]
    return render(request, "mentor_course_progress.html", {
        "admininfo": request.user, "course": course, "rows": rows, "assignment_total": len(assignments), "lesson_total": total_lessons,
        "avg_pct": int(sum(r["pct"] for r in active) / len(active)) if active else 0, "active_count": len(active),
    })


# ----------------------------------------------------------------- dashboards (context builders)
def student_dashboard_context(student):
    enrollments = list(Enrollment.objects.filter(student=student).select_related("course", "course__mentor").order_by("-created_at"))
    active, waiting = [], []
    for e in enrollments:
        e.done, e.total, e.pct = e.progress_summary()
        (active if e.has_access else waiting if e.is_paid else []).append(e)
    cont = None
    if active:
        # resume the course touched most recently, else the first
        recent = LessonProgress.objects.filter(student=student, completed=True).order_by("-completed_at").values_list("lesson__module__course_id", flat=True).first()
        cont = next((e for e in active if e.course_id == recent), active[0])
        done_ids = set(LessonProgress.objects.filter(student=student, completed=True, lesson__module__course=cont.course).values_list("lesson_id", flat=True))
        cont.next_lesson = Lesson.objects.filter(module__course=cont.course).exclude(id__in=done_ids).order_by("module__order", "order").first()
    rows = _student_assignment_rows(student)
    todo = [a for a in rows if a.state in ("todo", "late", "returned")][:4]
    graded = [a.sub for a in rows if a.sub and a.sub.status == "graded" and a.sub.score is not None]
    return {
        "active": active, "waiting": waiting, "continue": cont, "todo": todo,
        "lessons_done": sum(e.done for e in active), "avg_score": (sum((s.score / s.assignment.max_score * 100) for s in graded) / len(graded)) if graded else None,
        "pending_pay": [e for e in enrollments if e.status in ("initiated", "failed")],
        "recent_payments": list(Payment.objects.filter(student=student).select_related("course")[:4]),
    }


def mentor_dashboard_context(user):
    courses_qs = _my_courses(user)
    enr = Enrollment.objects.filter(course__in=courses_qs)
    pending = enr.filter(status__in=["paid", "paid_pending_approval"]).select_related("student", "course").order_by("-created_at")
    revenue = Payment.objects.filter(course__in=courses_qs, status="succeeded").aggregate(t=Sum("amount"))["t"] or 0
    to_grade = Submission.objects.filter(assignment__course__in=courses_qs, status="submitted").select_related("student", "assignment").order_by("-submitted_at")
    cards = list(courses_qs.annotate(
        learners=Count("enrollments", filter=Q(enrollments__status="approved"), distinct=True),
        lessons=Count("modules__lessons", distinct=True),
    ).order_by("-created_at")[:6])
    return {
        "pending_enrollments": list(pending[:5]), "pending_count": pending.count(),
        "to_grade": list(to_grade[:5]), "to_grade_count": to_grade.count(),
        "active_learners": enr.filter(status="approved").values("student").distinct().count(),
        "revenue": revenue, "course_cards": cards, "course_count": courses_qs.count(),
    }
