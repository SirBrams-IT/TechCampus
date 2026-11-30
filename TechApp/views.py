import json
import pytz
import logging
import traceback
from django.http import FileResponse
from django.db import transaction
from django.utils import timezone
import requests
from django.core.cache import cache
from django.conf import settings
from decimal import Decimal
from django.db.models import Q 
from datetime import timedelta
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.urls import reverse
from django.db.models import Prefetch
from django.contrib.auth.hashers import check_password
from django.core.mail import send_mail
from django.core.mail import EmailMultiAlternatives
from django.http import HttpResponse, JsonResponse
from requests.auth import HTTPBasicAuth
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.decorators import login_required
from TechApp.credentials import MpesaAccessToken, LipanaMpesaPpassword
from django.shortcuts import  redirect,render, get_object_or_404
from django.contrib.auth import logout, authenticate
from django.contrib import messages
from TechApp.forms import  StudentForm,StudentEditForm, MentorEditForm,AdminForm, CourseForm, ModuleForm, LessonForm
from TechApp.models import Course,User , Enrollment,LessonProgress, Contact, Module, Lesson,Topic, Subtopic
from django.template.loader import render_to_string
from xhtml2pdf import pisa
import random
from django.views.decorators.csrf import csrf_protect
from django.contrib.auth.hashers import make_password
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.colors import Color, black, white, darkblue, lightgrey
from reportlab.lib.units import inch
from reportlab.lib.utils import ImageReader
import os
from django.utils.html import strip_tags
from django.db.models import Sum, Count

logger = logging.getLogger(__name__)

#home page
def home(request):
    """Public landing page. Live numbers only appear once they are meaningful."""
    from . import site_content
    stats, courses = [], []
    try:
        counts = {
            "students": User.objects.filter(role="student").count(),
            "mentors": User.objects.filter(role__in=["mentor", "admin"]).count(),
            "courses": Course.objects.count(),
        }
        labels = {"students": "Learners enrolled", "courses": "Courses available", "mentors": "Mentors guiding you"}
        for key in ("students", "courses", "mentors"):
            if counts[key] >= site_content.STAT_THRESHOLDS.get(key, 10):
                stats.append({"value": counts[key], "label": labels[key]})
        courses = list(Course.objects.select_related("mentor").order_by("-created_at")[:3])
    except Exception:
        stats, courses = [], []
    return render(request, 'index.html', {
        "stats": stats if len(stats) >= 2 else [],
        "featured_courses": courses,
        "stories": site_content.LEARNER_STORIES,
    })


def pwa_manifest(request):
    return render(request, 'manifest.json', content_type='application/manifest+json')


def pwa_service_worker(request):
    resp = render(request, 'service-worker.js', content_type='application/javascript')
    resp['Service-Worker-Allowed'] = '/'
    resp['Cache-Control'] = 'no-cache'
    return resp


def offline_page(request):
    return render(request, 'offline.html')

#about page
def about(request):
    return render(request, 'about.html')

def services(request):
    return render(request, 'services.html')

# ---------- OTP helper ----------
def generate_otp_code():
    return str(random.randint(100000, 999999))

def send_otp_email(email, name, otp, subject="OTP Verification"):
    current_time = timezone.localtime(timezone.now()).strftime("%d-%m-%Y at %I:%M %p")
    html_content = f"""
    <html>
    <body style="font-family: Arial, sans-serif; background-color: #f4f4f4; padding: 20px; text-align: center;">
        <div style="max-width: 600px; margin: auto; background-color: #ffffff; padding: 30px; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); text-align: center;">
            <div style="margin-bottom: 20px;">
             <img src="https://res.cloudinary.com/dbkuxm0jo/image/upload/v1759413687/profile_images/ztqvzdv1ajimw4894t7h.png" alt="SirBrams-logo" style="height: 60px;"> </div>
            <h2 style="color: #2c3e50; margin-bottom: 10px;">Hello, {name} 👋</h2>
            <p style="font-size: 16px; color: #555;">Use the OTP below to verify your email and continue registration:</p>
            <div style="margin: 20px auto; display: inline-block; background-color: #eef4ff; color: #1e3a8a; font-size: 32px; font-weight: bold; padding: 15px 30px; border-radius: 10px; letter-spacing: 4px;">{otp}</div>
            <p style="font-size: 14px; color: #555; margin-top: 20px;"><strong>This OTP will expire in 10 minutes</strong></p>
            <ul style="list-style-type: none; padding: 0; font-size: 14px; color: #555;">
                <li>📧 <strong>Email:</strong> {email}</li>
                <li>⏳ <strong>Time:</strong> {current_time}</li>
            </ul>
            <p style="font-size: 14px; color: #777; margin-top: 20px;">If you didn't request this OTP, please ignore this email.</p>
            <p style="font-size: 14px; margin-top: 30px; color: #333;">Best regards, <br><strong>SirBrams Tech Virtual Campus Support Team</strong></p>
        </div>
    </body>
    </html>
    """
    text_content = strip_tags(html_content)
    email_message = EmailMultiAlternatives(subject, text_content, settings.DEFAULT_FROM_EMAIL, [email])
    email_message.attach_alternative(html_content, "text/html")
    email_message.send()

# ----------------register view-----------------------
def register(request):
    if request.method == "POST":
        step = request.POST.get("step")

        # ---------------- STEP 1: BASIC INFO + OTP ----------------
        if step == "basic_info":
            full_name = request.POST.get("name")
            email = request.POST.get("email")
            username = request.POST.get("username")

            if not all([full_name, email, username]):
                messages.error(request, "All fields are required.")
                return redirect("register")

            if User.objects.filter(email=email).exists():
                messages.error(request, "Email is already registered.")
                return redirect("register")

            if User.objects.filter(username=username).exists():
                messages.error(request, "Username is already taken.")
                return redirect("register")
            

            otp = generate_otp_code()
            request.session["register_data"] = {
                "name": full_name,
                "email": email,
                "username": username,
                "step": "otp_verification"
            }
            request.session["otp_code"] = otp
            request.session["otp_attempts"] = 0
            request.session["otp_expiry"] = (timezone.now() + timedelta(minutes=10)).isoformat()

            try:
                send_otp_email(email, full_name, otp)
                messages.success(request, "OTP sent. Please verify to continue.")
            except Exception as e:
                messages.error(request, f"Error sending OTP: {str(e)}")
                request.session.pop("register_data", None)
                return redirect("register")

            return redirect("register")

        # ---------------- STEP 2: OTP VERIFICATION ----------------
        elif step == "verify_otp":
            otp_input = request.POST.get("otp")
            register_data = request.session.get("register_data")
            if not register_data:
                messages.error(request, "Session expired. Start over.")
                return redirect("register")

            otp_session = request.session.get("otp_code")
            otp_expiry = request.session.get("otp_expiry")
            otp_attempts = request.session.get("otp_attempts", 0)

            if otp_attempts >= 3:
                messages.error(request, "Too many failed attempts. Request a new OTP.")
                return redirect("register")

            if not otp_session or timezone.now() > timezone.datetime.fromisoformat(otp_expiry):
                messages.error(request, "OTP expired. Request a new one.")
                return redirect("register")

            if otp_input != otp_session:
                request.session["otp_attempts"] = otp_attempts + 1
                messages.error(request, f"Invalid OTP. {3 - (otp_attempts + 1)} attempts left.")
                return redirect("register")

            # OTP valid → Step 3
            register_data["step"] = "personal_details"
            request.session["register_data"] = register_data
            request.session["otp_verified"] = True
            for key in ["otp_code", "otp_expiry", "otp_attempts"]:
                request.session.pop(key, None)

            messages.success(request, "Email verified! Continue with personal details.")
            return redirect("register")

        # ---------------- STEP 3: PERSONAL DETAILS ----------------
        elif step == "personal_details":
            register_data = request.session.get("register_data")
            if not register_data or register_data.get("step") != "personal_details":
                messages.error(request, "Complete email verification first.")
                return redirect("register")

            phone = request.POST.get("phone")
            id_number = request.POST.get("id_number")
            date_of_birth = request.POST.get("date")
            gender = request.POST.get("gender")

            if not all([phone, id_number, date_of_birth, gender]):
                messages.error(request, "All personal details are required.")
                return redirect("register")

            if User.objects.filter(id_number=id_number).exists():
                messages.error(request, "ID number is already registered.")
                return redirect("register")

            register_data.update({
                "phone": phone,
                "id_number": id_number,
                "date_of_birth": date_of_birth,
                "gender": gender,
                "step": "security"
            })
            request.session["register_data"] = register_data
            messages.success(request, "Personal details saved. Continue with security settings.")
            return redirect("register")

        # ---------------- STEP 4: FINAL SUBMIT ----------------
        elif step == "final_submit":
            register_data = request.session.get("register_data")
            if not register_data or register_data.get("step") != "security":
                messages.error(request, "Complete previous steps first.")
                return redirect("register")

            password = request.POST.get("password")
            confirm_password = request.POST.get("c_password")
            profile_image = request.FILES.get("profile_image")

            # Validate password
            if not password or not confirm_password:
                messages.error(request, "Password fields cannot be empty.")
                return redirect("register")

            if password != confirm_password:
                messages.error(request, "Passwords do not match.")
                return redirect("register")

            if len(password) < 8:
                messages.error(request, "Password must be at least 8 characters.")
                return redirect("register")

            try:
                # Check for duplicates just before saving
                if User.objects.filter(username=register_data["username"]).exists():
                    messages.error(request, "Username already exists.")
                    return redirect("register")
                if User.objects.filter(email=register_data["email"]).exists():
                    messages.error(request, "Email already registered.")
                    return redirect("register")
                if User.objects.filter(id_number=register_data["id_number"]).exists():
                    messages.error(request, "ID number already registered.")
                    return redirect("register")

                # Create user
                new_user = User(
                    name=register_data["name"],
                    email=register_data["email"],
                    username=register_data["username"],
                    phone=register_data["phone"],
                    id_number=register_data["id_number"],
                    date_of_birth=register_data["date_of_birth"],
                    gender=register_data["gender"],
                    password=make_password(password),
                    profile_image=profile_image,
                    is_active=True,
                    email_verified=True
                )
                new_user.save()

                # Clear session
                for key in ["register_data", "otp_verified"]:
                    request.session.pop(key, None)

                messages.success(request, "Account created successfully!")
                return redirect("login")

            except Exception as e:
                # Print full traceback to console for debugging
                print("Error creating user:", traceback.format_exc())
                messages.error(request, f"Error creating account: {str(e)}")
                return redirect("register")

        # ---------------- RESEND OTP ----------------
        elif step == "resend_otp":
            register_data = request.session.get("register_data")
            if not register_data:
                messages.error(request, "Session expired. Start over.")
                return redirect("register")

            otp = generate_otp_code()
            request.session["otp_code"] = otp
            request.session["otp_attempts"] = 0
            request.session["otp_expiry"] = (timezone.now() + timedelta(minutes=10)).isoformat()
            register_data["step"] = "otp_verification"
            request.session["register_data"] = register_data

            try:
                send_otp_email(register_data["email"], register_data["name"], otp)
                messages.success(request, "New OTP sent to your email.")
            except Exception as e:
                print("Error resending OTP:", traceback.format_exc())
                messages.error(request, f"Error resending OTP: {str(e)}")

            return redirect("register")

    # ---------- GET request ----------
    register_data = request.session.get("register_data", {})
    current_step = register_data.get("step", "basic_info")

    # Debug: Print session data to console
    print(f"Session data: {dict(request.session)}")
    print(f"Current step: {current_step}")

    context = {
        "current_step": current_step,
        "register_data": register_data,
    }
    return render(request, "register.html", context)

# ---------- Unified Manual Login ----------
def login(request):
    if request.method == "POST":
        identifier = request.POST.get("username")  # username OR email
        password = request.POST.get("password")

        # Try to find user by username
        user = User.objects.filter(username=identifier).first()
        if not user:
            # Try to find user by email
            user = User.objects.filter(email=identifier).first()

        # User not found
        if not user:
            messages.error(request, "❌ User with this username/email does not exist.")
            return redirect("login")

        # Check password
        if not check_password(password, user.password):
            messages.error(request, "❌ Incorrect password.")
            return redirect("login")

        # Log in the user
        auth_login(request, user)

        # Determine redirect URL based on role
        if user.is_superuser:
            redirect_url = reverse("admin:index")  # superuser admin panel
            messages.success(request, f"✅ Welcome {user.username}! Redirecting to Admin Panel...")
        elif user.role == "mentor":
            redirect_url = reverse("admin_dashboard")  # mentor shares admin dashboard
            messages.success(request, f"✅ Welcome {user.username}! Redirecting to Mentor Dashboard...")
        else:
            redirect_url = reverse("student_dashboard")  # student dashboard
            messages.success(request, f"✅ Welcome {user.username}! Redirecting to Student Dashboard...")

        # Render login page with JS auto-redirect
        return render(request, "login.html", {"redirect_url": redirect_url})

    # GET request
    return render(request, "login.html")


# ---------- Post-login Role Redirect (manual + Google) ----------
@login_required
def post_login_redirect(request):
    user = request.user

    if user.is_superuser:
        messages.success(request, f"Welcome {user.username}! Redirecting to  Admin Panel...")
        return redirect("/admin/")

    elif user.role == "mentor":
        messages.success(request, f"Welcome {user.username}! Redirecting to Mentor Dashboard...")
        return redirect("admin_dashboard")  # ✅ mentors share admin_dashboard

    elif user.role == "student":
        messages.success(request, f"Welcome {user.username}! Redirecting to Student Dashboard...")
        return redirect("student_dashboard")

    else:
        messages.error(request, "Your account has no valid role assigned. Contact admin.")
        return redirect("login")


# ---------- Logout ----------
def logout_view(request):
    auth_logout(request)
    messages.success(request, "✅ You have been logged out.")
    return redirect("login")

# student_dashboard
@login_required
def student_dashboard(request):
    if request.user.role != "student":
        messages.error(request, "Access denied! You are not a student.")
        return redirect("login")

    studentinfo = request.user

    enrolled_courses = Enrollment.objects.filter(student=studentinfo)
    enrolled_courses_count = enrolled_courses.count()
    active_courses_count = enrolled_courses.filter(status="approved").count()

    mentors = User.objects.filter(role="mentor")

    # ✅ Profile completion progress
    profile_percent = studentinfo.profile_completion()

    # ✅ Show modal only once per session
    show_modal = False
    if not request.session.get("profile_modal_shown", False) and profile_percent < 100:
        show_modal = True
        request.session["profile_modal_shown"] = True

    context = {
        'studentinfo': studentinfo,
        'mentors': mentors,
        'enrolled_courses': enrolled_courses,
        'enrolled_courses_count': enrolled_courses_count,
        'active_courses_count': active_courses_count,
        'profile_percent': profile_percent,
        'show_modal': show_modal,
    }

    return render(request, "student_dashboard.html", context)

#-----------Admin/mentor dashboard view-----------
@login_required
def admin_dashboard(request):
    # ✅ Allow only superuser or mentor (if mentors share admin dashboard)
    if not (request.user.is_superuser or request.user.role == "mentor"):
        messages.error(request, "Access denied! You are not an admin or mentor.")
        return redirect("login")

    admininfo = request.user  # current logged-in user

    # Students
    member = User.objects.filter(role="student")  # only students
    total_students = member.count()
    today = timezone.now().date()
    new_today = member.filter(created_at__date__gte=today).count()

    # Courses
    courses = Course.objects.all()
    total_courses = courses.count()

    # Courses added this week
    start_week = today - timedelta(days=today.weekday())  # Monday of this week
    new_this_week = courses.filter(created_at__date__gte=start_week).count()

    return render(request, "admin_dashboard.html", {
        "admininfo": admininfo,
        "member": member,
        "total_students": total_students,
        "new_today": new_today,
        "total_courses": total_courses,
        "new_this_week": new_this_week,
    })

#courses view page
def courses(request):
        return render(request, 'login.html')

#main page view
def main(request):
    return render(request, 'main.html')
#contact page view
def contact(request):
    return render(request, 'contact.html')

# Reset Password Request
def reset_request(request):
    if request.method == "POST":
        email = request.POST.get("email")
        user = User.objects.filter(email=email).first()

        if user:
            user.generate_otp()  # Generate OTP and set expiry

            # Send OTP using HTML email
            send_otp_email(email=user.email, name=user.username, otp=user.otp_code, subject="Password Reset OTP")

            messages.success(request, "OTP has been sent to your email. Check your inbox.")
            return redirect("reset-password", username=user.username)
        else:
            messages.error(request, "Email does not exist.")
            return redirect("reset-request")

    return render(request, "reset_request.html")


# Reset Password
def reset_password(request, username):
    user = get_object_or_404(User, username=username)

    if request.method == "POST":
        otp_code = request.POST.get("otp_code")
        new_password = request.POST.get("new_password")
        confirm_password = request.POST.get("confirm_password")

        # Validate OTP
        if not user.otp_code or not user.otp_expires_at:
            messages.error(request, "OTP is missing. Request a new one.")
            return redirect("reset-request")

        if user.otp_code != otp_code:
            messages.error(request, "Invalid OTP. Try again.")
            return redirect("reset-password", username=username)

        if user.otp_expires_at < timezone.now():
            messages.error(request, "OTP has expired. Request a new one.")
            return redirect("reset-request")

        # Validate passwords
        if new_password != confirm_password:
            messages.error(request, "Passwords do not match.")
            return redirect("reset-password", username=username)

        # Update password
        user.password = make_password(new_password)
        user.otp_code = None
        user.otp_expires_at = None
        user.save()

        messages.success(request, "Password reset successful! You can now log in.")
        return redirect("login")

    return render(request, "reset_password.html", {"username": username})


#add student
def add_student(request, user_id):
    admininfo = get_object_or_404(User, id=user_id)  # Fetch the admin info

    if request.method == 'POST':
        # Extracting form data
        name = request.POST.get('name')
        email = request.POST.get('email')
        username = request.POST.get('username')
        phone = request.POST.get('phone')
        id_number = request.POST.get('id_number')
        date_of_birth = request.POST.get('date')
        gender = request.POST.get('gender')

        # Validation for unique fields
        if User.objects.filter(email=email).exists():
            messages.error(request, "Email is already taken.")
            return redirect('add_student', user_id=user_id)
        elif User.objects.filter(username=username).exists():
            messages.error(request, "Username is already taken.")
            return redirect('add_student', user_id=user_id)
        elif User.objects.filter(phone=phone).exists():
            messages.error(request, "Phone number is already taken.")
            return redirect('add_student', user_id=user_id)
        elif User.objects.filter(id_number=id_number).exists():
            messages.error(request, "ID number is already taken.")
            return redirect('add_student', user_id=user_id)

        # Default password setup (hashed)
        default_password = "student1234"
        hashed_password = make_password(default_password)

        # Save student
        student = User(
            name=name,
            username=username,
            email=email,
            phone=phone,
            id_number=id_number,
            date_of_birth=date_of_birth,
            gender=gender,
            password=hashed_password,
        )
        student.save()

        messages.success(request, "Student added successfully with default password: student1234")
        return redirect('admin_dashboard')  # Pass user_id to the 'records' URL

    return render(request, 'add_student.html', {'admininfo': admininfo})

def delete_account_view(request, id):
    studentinfo = get_object_or_404(User, id=id)
    studentinfo.delete()

    messages.success(request, "Account Deleted Successfully")  # Success message

    return redirect('register')

# available courses
def available_courses(request, user_id):
    studentinfo = get_object_or_404(User, id=user_id)
    courses = Course.objects.select_related("mentor").all()

    # get enrolled course IDs for this student
    enrolled_ids = Enrollment.objects.filter(
        student=studentinfo
    ).values_list("course_id", flat=True)

    return render(request, 'available_courses.html', {
        'studentinfo': studentinfo,
        'courses': courses,
        'enrolled_ids': set(enrolled_ids),  # pass set for fast lookup
    })


# Payment form
def payment(request, user_id, course_id):
    studentinfo = get_object_or_404(User, id=user_id)
    course = get_object_or_404(Course, id=course_id)

    # ✅ Check if enrollment already exists
    existing_enrollment = Enrollment.objects.filter(
        student=studentinfo, course=course,
    ).first()

    if existing_enrollment:
    # Fetch all enrollments for consistency
       enrollments = Enrollment.objects.filter(student=studentinfo).select_related("course")
    
       return render(request, "enrolled_courses.html", {
        "studentinfo": studentinfo,
        "enrollments": enrollments,
        "message": f"You are already enrolled in {course.title}."
       })

    # If not enrolled, continue to payment page
    return render(request, "payment.html", {
        "studentinfo": studentinfo,
        "course": course,
        "user_id": user_id,
        "course_id": course_id
    })

def enrolled_courses(request, user_id):
    studentinfo = get_object_or_404(User, id=user_id)

    # ✅ Ensure only the logged-in student can access this
    if request.user.id != studentinfo.id or request.user.role != "student":
        messages.error(request, "Access denied! Only students can access this page.")
        return redirect("login")

    # ✅ Show all enrollments related to this student
    enrollments = Enrollment.objects.filter(
        student=studentinfo
    ).select_related("course").order_by('-id')
    
    # ✅ Get Nairobi timezone
    nairobi_tz = pytz.timezone('Africa/Nairobi')
    
    # ✅ Add formatted dates to each enrollment
    for enrollment in enrollments:
        # Convert created_at to Nairobi timezone
        if enrollment.created_at:
            # If the datetime is naive, make it aware (assume UTC)
            if not timezone.is_aware(enrollment.created_at):
                created_at_aware = timezone.make_aware(enrollment.created_at, timezone.utc)
            else:
                created_at_aware = enrollment.created_at
            
            # Convert to Nairobi timezone
            nairobi_time = created_at_aware.astimezone(nairobi_tz)
            
            # Add formatted dates to the enrollment object
            enrollment.nairobi_date = nairobi_time.strftime("%Y-%m-%d %H:%M")
            enrollment.nairobi_date_full = nairobi_time.strftime("%B %d, %Y at %H:%M")
            enrollment.nairobi_date_short = nairobi_time.strftime("%d/%m/%Y")
    
    # ✅ Get current Nairobi time for display
    current_nairobi = timezone.now().astimezone(nairobi_tz)
    current_nairobi_str = current_nairobi.strftime("%Y-%m-%d %H:%M")

    return render(request, 'enrolled_courses.html', {
        'studentinfo': studentinfo,
        'enrollments': enrollments,
        'current_nairobi': current_nairobi_str,
    })

#learning view
def learning(request, student_id, course_id):
    student = get_object_or_404(User, id=student_id)
    course = get_object_or_404(Course, id=course_id)

    # ✅ Ensure the logged-in user matches the student and has a student role
    if request.user.id != student.id or request.user.role != "student":
        messages.error(request, "Access denied! Only students can access this page.")
        return redirect("login")

    # ✅ Check for approved enrollment
    enrollment = Enrollment.objects.filter(
        student=student, course=course, status="approved"
    ).first()

    if not enrollment:
        return render(request, "available_courses.html", {
            "course": course, 
            "student": student
        })

    # ✅ Prefetch related module data
    modules = course.modules.prefetch_related("topics__subtopics", "lessons").all()

    # Calculate progress per module
    for module in modules:
        total_lessons = module.lessons.count()
        completed_lessons = LessonProgress.objects.filter(
            lesson__module=module,
            student=student,
            completed=True
        ).count()

        module.progress_percentage = (
            (completed_lessons / total_lessons * 100) if total_lessons > 0 else 0
        )
        module.is_completed = completed_lessons == total_lessons
        module.is_accessible = True  # Optional: lock logic later

        # ✅ Attach lesson-level progress
        for lesson in module.lessons.all():
            progress = LessonProgress.objects.filter(
                lesson=lesson, student=student, completed=True
            ).exists()
            lesson.is_completed = progress
            lesson.is_accessible = True
            lesson.is_current = False  # Add logic later if needed

    # ✅ Course-level progress
    total_modules = modules.count()
    completed_modules = sum(1 for m in modules if m.is_completed)
    enrollment.progress_percentage = (
        (completed_modules / total_modules * 100) if total_modules > 0 else 0
    )
    enrollment.completed_modules_count = completed_modules

    return render(request, "learning_page.html", {
        "student": student,
        "studentinfo": student,
        "course": course,
        "modules": modules,
        "enrollment": enrollment,
    })

# STK push - Add more logging
def stk(request, user_id, course_id):
    student = get_object_or_404(User, id=user_id)
    course = get_object_or_404(Course, id=course_id)

    if request.method == "POST":
        phone = request.POST.get("phone")
        amount = int(float(course.amount)) if course.amount else 1
        
        logger.info(f"=== STK PUSH INITIATED ===")
        logger.info(f"Student: {student.id}, Course: {course.id}, Amount: {amount}, Phone: {phone}")

        # Get access token
        access_token = MpesaAccessToken.get_access_token()
        
        if not access_token:
            error_msg = "Failed to get M-Pesa access token. Check your credentials."
            logger.error(error_msg)
            
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'error': error_msg}, status=500)
            else:
                messages.error(request, error_msg)
                return redirect("payment", user_id=student.id, course_id=course.id)

        # Get password details
        password_data = LipanaMpesaPpassword.get_password()
        if not password_data:
            error_msg = "Failed to generate M-Pesa password."
            logger.error(error_msg)
            
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'error': error_msg}, status=500)
            else:
                messages.error(request, error_msg)
                return redirect("payment", user_id=student.id, course_id=course.id)

        # Build callback                      

        if settings.DEBUG:
            callback_url = f"http://localhost:8000/mpesa/callback/?student_id={student.id}&course_id={course.id}"
        else:
            callback_url = f"https://techcampus-r82w.onrender.com/mpesa/callback/?student_id={student.id}&course_id={course.id}"

        api_url = "https://sandbox.safaricom.co.ke/mpesa/stkpush/v1/processrequest"
        headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"}

        payment_request = {
            "BusinessShortCode": password_data['business_shortcode'],
            "Password": password_data['password'],
            "Timestamp": password_data['timestamp'],
            "TransactionType": "CustomerPayBillOnline",
            "Amount": amount,
            "PartyA": phone,
            "PartyB": password_data['business_shortcode'],
            "PhoneNumber": phone,
            "CallBackURL": callback_url,
            "AccountReference": f"SirBrams Tech Virtual Campus.For Name: {student.name}| Student No: {student.student_number} | Course: {course.title}",
            "TransactionDesc": f"Payment for {course.title}-{course.code}",
        }

        logger.info(f"Payment request prepared for phone: {phone}")

        try:
            response = requests.post(api_url, json=payment_request, headers=headers, timeout=30)
            logger.info(f"STK Push HTTP Status: {response.status_code}")
            
            # Check if response is valid JSON
            try:
                response_data = response.json()
                logger.info(f"STK Push API Response: {response_data}")
            except json.JSONDecodeError:
                logger.error(f"Invalid JSON response: {response.text}")
                error_msg = "Invalid response from M-Pesa. Please try again."
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'error': error_msg}, status=500)
                else:
                    messages.error(request, error_msg)
                return redirect("payment", user_id=student.id, course_id=course.id)

            # ✅ FIXED: Properly check for success
            checkout_id = response_data.get("CheckoutRequestID") or response_data.get("checkoutRequestID")
            response_code = response_data.get("ResponseCode") or response_data.get("responseCode")
            response_description = response_data.get('ResponseDescription') or response_data.get('responseDescription') or ''
            error_message = response_data.get('errorMessage') or response_data.get('error_message') or ''

            # ✅ SUCCESS CONDITIONS: ResponseCode 0 OR success message
            is_success = (
                response_code == 0 or 
                "success" in response_description.lower() or
                "request accepted for processing" in response_description.lower()
            )

            if is_success and checkout_id:
                # Store session data
                request.session["checkout_id"] = checkout_id
                request.session["stk_student_id"] = user_id
                request.session["stk_course_id"] = course_id
                request.session["stk_timestamp"] = str(timezone.now())
                request.session["stk_phone"] = phone
                request.session["stk_amount"] = amount
                
                logger.info(f"✅ STK Push Successful - CheckoutID: {checkout_id}")
                logger.info(f"✅ Response Description: {response_description}")
                
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': 'Payment initiated successfully! Check your phone to complete the payment.',
                        'redirect_url': reverse('payment_status', kwargs={'user_id': user_id, 'course_id': course_id})
                    })
                else:
                    return redirect("payment_status", user_id=user_id, course_id=course_id)
            else:
                # ✅ IMPROVED ERROR HANDLING
                logger.error(f"❌ STK Push Failed")
                logger.error(f"❌ Response Code: {response_code}")
                logger.error(f"❌ Response Description: {response_description}")
                logger.error(f"❌ Error Message: {error_message}")
                logger.error(f"❌ Full response: {response_data}")
                
                # User-friendly error messages
                if "insufficient" in error_message.lower() or "insufficient" in response_description.lower():
                    user_error_msg = "Insufficient balance in your M-Pesa account."
                elif "timeout" in error_message.lower():
                    user_error_msg = "Payment request timed out. Please try again."
                elif "invalid" in error_message.lower() or "invalid" in response_description.lower():
                    user_error_msg = "Invalid phone number or transaction details."
                elif "cancelled" in error_message.lower() or "cancelled" in response_description.lower():
                    user_error_msg = "Payment was cancelled. Please try again."
                else:
                    user_error_msg = f"Payment initiation failed: {response_description or error_message or 'Unknown error'}"
                
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({'error': user_error_msg}, status=400)
                else:
                    messages.error(request, user_error_msg)
                
        except requests.exceptions.Timeout:
            logger.error("❌ STK Push request timed out")
            error_msg = "Payment request timed out. Please try again."
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'error': error_msg}, status=500)
            else:
                messages.error(request, error_msg)
                
        except requests.exceptions.ConnectionError:
            logger.error("❌ STK Push connection error")
            error_msg = "Network connection error. Please check your internet and try again."
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'error': error_msg}, status=500)
            else:
                messages.error(request, error_msg)
                
        except Exception as e:
            logger.error(f"❌ STK Push Exception: {str(e)}")
            error_msg = "An unexpected error occurred. Please try again."
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'error': error_msg}, status=500)
            else:
                messages.error(request, error_msg)

        return redirect("payment", user_id=student.id, course_id=course.id)

    return render(request, "payment.html", {"student": student, "course": course})

#payment status
def payment_status(request, user_id, course_id):
    studentinfo = get_object_or_404(User, id=user_id)
    course = get_object_or_404(Course, id=course_id)
    
    # Pass debug mode to template
    debug = settings.DEBUG

    return render(request, "payment_status.html", {
        "studentinfo": studentinfo,
        "user_id": studentinfo.id,
        "course": course,
        "course_id": course.id,
        "checkout_id": request.session.get("checkout_id"),
        "debug": debug,  # Pass debug flag to template
    })

#check payment status
def check_payment_status(request, user_id, course_id, checkout_id):
    """Check payment status with multiple verification methods"""
    logger.info(f"=== STATUS CHECK ===")
    logger.info(f"User: {user_id}, Course: {course_id}, Checkout: {checkout_id}")
    
    student = get_object_or_404(User, id=user_id)
    course = get_object_or_404(Course, id=course_id)

    # Method 1: Check Enrollment by checkout_id (primary method)
    enrollment = Enrollment.objects.filter(
        checkout_request_id=checkout_id,
        status__in=["paid", "approved", "paid_pending_approval"]
    ).first()
    
    if enrollment:
        logger.info(f"✅ Enrollment found via checkout_id - SUCCESS: {enrollment.id}")
        return JsonResponse({"status": "success", "enrollment_id": enrollment.id})

    # Method 2: Check Enrollment by student/course (fallback)
    enrollment = Enrollment.objects.filter(
        student=student,
        course=course,
        status__in=["paid", "approved", "paid_pending_approval"]
    ).first()
    
    if enrollment:
        logger.info(f"✅ Enrollment found via student/course - SUCCESS: {enrollment.id}")
        # Update with checkout_id if missing
        if not enrollment.checkout_request_id:
            enrollment.checkout_request_id = checkout_id
            enrollment.save()
        return JsonResponse({"status": "success", "enrollment_id": enrollment.id})

    # Method 3: Local testing - auto-complete after 30 seconds
    if settings.DEBUG:
        stk_timestamp = request.session.get("stk_timestamp")
        if stk_timestamp:
            try:
                stk_time = timezone.datetime.fromisoformat(stk_timestamp)
                elapsed = timezone.now() - stk_time
                
                if elapsed.total_seconds() > 30:
                    logger.info("🧪 LOCAL TESTING: Auto-completing payment after 30 seconds")
                    enrollment, created = Enrollment.objects.update_or_create(
                        student=student,
                        course=course,
                        defaults={
                            "mentor_name": getattr(course.mentor, 'name', '') if hasattr(course, 'mentor') and course.mentor else "",
                            "student_name": student.name,
                            "course_title": course.title,
                            "course_code": course.code,
                            "amount": course.amount,
                            "duration": getattr(course, 'duration', ''),
                            "checkout_request_id": checkout_id,
                            "status": "paid",
                        }
                    )
                    logger.info(f"🧪 Enrollment {'created' if created else 'updated'}: {enrollment.id}")
                    return JsonResponse({"status": "success", "enrollment_id": enrollment.id, "debug": True})
            except Exception as e:
                logger.error(f"Local testing error: {e}")

    # Method 4: Check if payment was recently made (within last 10 minutes)
    recent_enrollment = Enrollment.objects.filter(
        student=student,
        course=course,
        created_at__gte=timezone.now() - timezone.timedelta(minutes=10)
    ).first()
    
    if recent_enrollment:
        logger.info(f"🕒 Recent enrollment found - marking as paid: {recent_enrollment.id}")
        recent_enrollment.status = "paid"
        recent_enrollment.checkout_request_id = checkout_id
        recent_enrollment.save()
        return JsonResponse({"status": "success", "enrollment_id": recent_enrollment.id})

    logger.info("⏳ Payment still pending")
    return JsonResponse({"status": "pending"})


#mpesa_callback view
from django.core.mail import send_mail
from django.conf import settings

@csrf_exempt
def mpesa_callback(request):
    """Process M-Pesa callback"""
    logger.info("=== MPESA CALLBACK RECEIVED ===")
    
    try:
        payload = json.loads(request.body.decode('utf-8'))
        logger.info(f"Callback payload: {json.dumps(payload, indent=2)}")
        
        stk_callback = payload.get('Body', {}).get('stkCallback', {})
        checkout_id = stk_callback.get('CheckoutRequestID')
        result_code = stk_callback.get('ResultCode', 1)
        result_desc = stk_callback.get('ResultDesc', '')
        
        logger.info(f"Callback - CheckoutID: {checkout_id}, ResultCode: {result_code}, Desc: {result_desc}")
        
        # Get student/course from query params or AccountReference
        student_id = request.GET.get('student_id')
        course_id = request.GET.get('course_id')
        
        if not student_id or not course_id:
            items = stk_callback.get('CallbackMetadata', {}).get('Item', [])
            for item in items:
                if item.get('Name') == 'AccountReference':
                    account_ref = item.get('Value', '')
                    if '|' in account_ref:
                        student_id, course_id = account_ref.split('|')
                        break
        
        if student_id and course_id:
            student = User.objects.get(id=int(student_id))
            course = Course.objects.get(id=int(course_id))
            
            if result_code == 0:
                items = stk_callback.get('CallbackMetadata', {}).get('Item', [])
                mpesa_receipt = None
                amount = None
                
                for item in items:
                    if item.get('Name') == 'MpesaReceiptNumber':
                        mpesa_receipt = item.get('Value')
                    elif item.get('Name') == 'Amount':
                        amount = item.get('Value')
                
                enrollment, created = Enrollment.objects.update_or_create(
                    student=student,
                    course=course,
                    defaults={
                        "mentor_name": getattr(course.mentor, 'name', '') if course.mentor else "",
                        "student_name": student.name,
                        "course_title": course.title,
                        "course_code": course.code,
                        "amount": amount or course.amount,
                        "duration": getattr(course, 'duration', ''),
                        "checkout_request_id": checkout_id,
                        "transaction_code": mpesa_receipt or "",
                        "status": "paid",
                    }
                )
                logger.info(f"✅ Enrollment {'created' if created else 'updated'}: {enrollment.id}")

                # ✅ Send Email Notifications
                subject = f"Payment Successful - {course.title}"
                student_message = (
                    f"Hello {student.name},\n\n"
                    f"Your payment of KES {amount} for '{course.title}' was successful. "
                    f"Receipt No: {mpesa_receipt}.\n\n"
                    "You are now enrolled. Wait for Mentor to Approve. 🎉\n\n"
                    "Best regards,\nSirBrams Tech Virtual Campus"
                )
                mentor_message = (
                    f"Hello {course.mentor.name if course.mentor else 'Mentor'},\n\n"
                    f"{student.name} has successfully enrolled in '{course.title}'.\n"
                    f"Payment Receipt: {mpesa_receipt}, Amount: KES {amount}.\n\n"
                    "Please check your dashboard to approve the course.\n\n"
                    "Best regards,\nSirBrams Tech Virtual Campus"
                )

                try:
                    # Send to student
                    if student.email:
                        send_mail(subject, student_message, settings.DEFAULT_FROM_EMAIL, [student.email])
                    
                    # Send to mentor (if email exists)
                    if getattr(course.mentor, 'email', None):
                        send_mail(subject, mentor_message, settings.DEFAULT_FROM_EMAIL, [course.mentor.email])
                except Exception as e:
                    logger.error(f"❌ Email sending failed: {e}")

            else:
                logger.warning(f"❌ Payment failed: {result_desc}")
        
        return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})
        
    except Exception as e:
        logger.error(f"❌ Callback error: {str(e)}")
        return JsonResponse({"ResultCode": 0, "ResultDesc": "Accepted"})

# Receipts
def enrollment_receipt(request, enrollment_id):
    enrollment = get_object_or_404(Enrollment, id=enrollment_id)

    # PDF response
    response = HttpResponse(content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="receipt_{enrollment.transaction_code or enrollment.id}.pdf"'

    # Setup PDF
    p = canvas.Canvas(response, pagesize=A4)
    width, height = A4

    # Colors
    primary_color = Color(0.2, 0.4, 0.6)  # Dark blue
    accent_color = Color(0.9, 0.1, 0.1)   # Red for important info
    header_color = Color(0.95, 0.95, 0.95)  # Light grey for headers

    # Add logo from cloud URL with better error handling
    logo_loaded = False
    try:
        import requests
        from io import BytesIO
        from reportlab.lib.utils import ImageReader
        from PIL import Image
        
        image_url = "https://res.cloudinary.com/dbkuxm0jo/image/upload/v1759413687/profile_images/ztqvzdv1ajimw4894t7h.png"
        
        # Download image with timeout
        response_logo = requests.get(image_url, timeout=10)
        if response_logo.status_code == 200:
            # Convert to PIL Image to ensure proper format
            img = Image.open(BytesIO(response_logo.content))
            
            # Convert to RGB if necessary
            if img.mode == 'RGBA':
                # Create blue background
                background = Image.new('RGB', img.size, (255,255, 255))
                background.paste(img, mask=img.split()[3] if img.mode == 'RGBA' else None)
                img = background
            elif img.mode != 'RGB':
                img = img.convert('RGB')
            
            # Save to BytesIO
            img_buffer = BytesIO()
            img.save(img_buffer, format='PNG')
            img_buffer.seek(0)
            
            # Create ImageReader
            logo = ImageReader(img_buffer)
            p.drawImage(logo, 50, height - 80, width=60, height=60, mask='auto')
            logo_loaded = True
            print("Logo loaded successfully from cloud")
    except Exception as e:
        print(f"Cloud logo load error: {e}")
        pass

    # Fallback to local logo if cloud image fails
    if not logo_loaded:
        try:
            logo_path = os.path.join(os.path.dirname(__file__), 'static', 'asset', 'img', 'logo.png')
            print(f"Looking for logo at: {logo_path}")
            if os.path.exists(logo_path):
                logo = ImageReader(logo_path)
                p.drawImage(logo, 50, height - 80, width=60, height=60, mask='auto')
                logo_loaded = True
                print("Logo loaded successfully from local")
            else:
                print(f"Logo not found at: {logo_path}")
        except Exception as e:
            print(f"Local logo load error: {e}")
            pass

    # If still no logo, draw a placeholder with white background
    if not logo_loaded:
        # Draw a placeholder rectangle with white background
        p.setFillColor(Color(1, 1, 1))  # White background
        p.setStrokeColor(Color(0.7, 0.7, 0.7))  # Light grey border
        p.rect(50, height - 80, 60, 60, stroke=1, fill=1)
        p.setFillColor(Color(0.5, 0.5, 0.5))  # Medium grey text
        p.setFont("Helvetica-Bold", 8)
        p.drawCentredString(80, height - 50, "LOGO")
        print("Using placeholder logo with white background")

    # Header Section
    p.setFillColor(primary_color)
    p.setFont("Helvetica-Bold", 24)
    p.drawString(130, height - 50, "SirBrams Tech Virtual Campus")
    
    p.setFillColor(black)
    p.setFont("Helvetica", 10)
    p.drawString(130, height - 70, "123 Tech Street, Nairobi, Kenya")
    p.drawString(130, height - 82, "Phone: +254 742 524 370 | Email: sirbrams.b@gmail.com")

    # Receipt Title
    p.setFillColor(accent_color)
    p.setFont("Helvetica-Bold", 20)
    p.drawCentredString(width / 2, height - 120, "PAYMENT RECEIPT")
    
    # Get current time in Nairobi timezone
    nairobi_tz = pytz.timezone('Africa/Nairobi')
    current_time_nairobi = timezone.now().astimezone(nairobi_tz)
    
    # Receipt Number and Date
    p.setFillColor(black)
    p.setFont("Helvetica", 10)
    p.drawString(width - 200, height - 140, f"Receipt No: RCPT{enrollment.id:06d}")
    p.drawString(width - 200, height - 155, f"Date: {current_time_nairobi.strftime('%Y-%m-%d %H:%M')}")

    # Main content box
    p.setStrokeColor(lightgrey)
    p.setLineWidth(1)
    p.rect(40, height - 400, width - 80, 280, stroke=1, fill=0)

    # Student Information Section
    y = height - 180
    p.setFillColor(header_color)
    p.rect(50, y - 25, width - 100, 25, stroke=0, fill=1)
    
    p.setFillColor(primary_color)
    p.setFont("Helvetica-Bold", 14)
    p.drawString(60, y - 18, "STUDENT INFORMATION")

    p.setFillColor(black)
    p.setFont("Helvetica", 11)
    y -= 45
    p.drawString(60, y, f"Full Name:")
    p.setFont("Helvetica-Bold", 11)
    p.drawString(150, y, f"{enrollment.student_name}")
    
    y -= 20
    p.setFont("Helvetica", 11)
    p.drawString(60, y, f"Phone Number:")
    p.setFont("Helvetica-Bold", 11)
    p.drawString(150, y, f"{getattr(enrollment.student, 'phone', 'N/A')}")
    
    y -= 20
    p.setFont("Helvetica", 11)
    p.drawString(60, y, f"Student ID:")
    p.setFont("Helvetica-Bold", 11)
    p.drawString(150, y, f"STU{enrollment.student.id:05d}")

    # Payment Details Section
    y -= 40
    p.setFillColor(header_color)
    p.rect(50, y - 25, width - 100, 25, stroke=0, fill=1)
    
    p.setFillColor(primary_color)
    p.setFont("Helvetica-Bold", 14)
    p.drawString(60, y - 18, "PAYMENT DETAILS")

    p.setFillColor(black)
    p.setFont("Helvetica", 11)
    y -= 45
    p.drawString(60, y, f"Course Title:")
    p.setFont("Helvetica-Bold", 11)
    p.drawString(150, y, f"{enrollment.course_title}")
    
    y -= 20
    p.setFont("Helvetica", 11)
    p.drawString(60, y, f"Course Code:")
    p.setFont("Helvetica-Bold", 11)
    p.drawString(150, y, f"{enrollment.course_code}")
    
    y -= 20
    p.setFont("Helvetica", 11)
    p.drawString(60, y, f"Mentor:")
    p.setFont("Helvetica-Bold", 11)
    p.drawString(150, y, f"{enrollment.mentor_name}")
    
    y -= 20
    p.setFont("Helvetica", 11)
    p.drawString(60, y, f"Duration:")
    p.setFont("Helvetica-Bold", 11)
    p.drawString(150, y, f"{enrollment.duration or 'Not specified'}")

    # Transaction Details Section
    y -= 40
    p.setFillColor(header_color)
    p.rect(50, y - 25, width - 100, 25, stroke=0, fill=1)
    
    p.setFillColor(primary_color)
    p.setFont("Helvetica-Bold", 14)
    p.drawString(60, y - 18, "TRANSACTION INFORMATION")

    p.setFillColor(black)
    p.setFont("Helvetica", 11)
    y -= 45
    p.drawString(60, y, f"Transaction ID:")
    p.setFont("Helvetica-Bold", 11)
    p.drawString(150, y, f"{enrollment.transaction_code or 'Pending'}")
    
    y -= 20
    p.setFont("Helvetica", 11)
    p.drawString(60, y, f"Payment Date:")
    p.setFont("Helvetica-Bold", 11)
    # Convert enrollment created_at to Nairobi timezone
    payment_date_nairobi = enrollment.created_at.astimezone(nairobi_tz)
    p.drawString(150, y, f"{payment_date_nairobi.strftime('%B %d, %Y at %H:%M')}")
    
    y -= 20
    p.setFont("Helvetica", 11)
    p.drawString(60, y, f"Payment Status:")
    p.setFont("Helvetica-Bold", 11)
    p.drawString(150, y, f"{enrollment.status.upper()}")

    # Amount Section (Highlighted)
    y -= 40
    p.setFillColor(accent_color)
    p.setFont("Helvetica-Bold", 16)
    p.drawString(60, y, f"TOTAL AMOUNT PAID:")
    p.drawString(width - 150, y, f"KES {enrollment.amount:,.2f}")

    # Footer Section
    p.setFillColor(lightgrey)
    p.rect(40, 30, width - 80, 60, stroke=0, fill=1)
    
    p.setFillColor(black)
    p.setFont("Helvetica-Oblique", 9)
    p.drawCentredString(width / 2, 70, "This is an official receipt from SirBrams Tech Virtual Campus")
    p.drawCentredString(width / 2, 55, "For any inquiries, please contact: sirbrams.b@gmail.com | +254 742 524 370")
    p.drawCentredString(width / 2, 40, "Thank you for choosing SirBrams Tech Virtual Campus!")

    # Add watermark for completed payments
    if enrollment.status == 'completed':
        p.setFillColor(Color(0.9, 0.9, 0.9, alpha=0.3))  # Light grey with transparency
        p.setFont("Helvetica-Bold", 60)
        p.rotate(45)
        p.drawString(250, -150, "PAID")
        p.rotate(-45)  # Reset rotation

    p.showPage()
    p.save()
    return response

#mentor Actions for student payments and enrollments
@login_required(login_url="login")
def manage_enrollments(request):
    # ✅ Restrict access to superuser or mentor
    if not (request.user.is_superuser or getattr(request.user, "role", "") == "mentor"):
        messages.error(request, "Access denied! You are not authorized to view this page.")
        return redirect("login")

    admininfo = request.user  # current logged-in mentor or admin

    search_query = request.GET.get("q", "")

    # ✅ Filter enrollments with student + course details for this mentor/admin
    enrollments = Enrollment.objects.select_related("student", "course").filter(course__mentor=admininfo)

    if search_query:
        enrollments = enrollments.filter(
            Q(student__name__icontains=search_query) |
            Q(student__phone__icontains=search_query) |
            Q(course__title__icontains=search_query) |
            Q(course__code__icontains=search_query) |
            Q(transaction_code__icontains=search_query) |
            Q(status__icontains=search_query)
        )

    # ✅ Get Nairobi timezone
    nairobi_tz = pytz.timezone('Africa/Nairobi')
    
    # ✅ Add formatted Nairobi dates to each enrollment
    for enrollment in enrollments:
        if enrollment.created_at:
            # If the datetime is naive, make it aware (assume UTC)
            if not timezone.is_aware(enrollment.created_at):
                created_at_aware = timezone.make_aware(enrollment.created_at, timezone.utc)
            else:
                created_at_aware = enrollment.created_at
            
            # Convert to Nairobi timezone
            nairobi_time = created_at_aware.astimezone(nairobi_tz)
            
            # Add formatted Nairobi date to the enrollment object
            enrollment.nairobi_date = nairobi_time.strftime("%Y-%m-%d %H:%M")
            enrollment.nairobi_date_display = nairobi_time.strftime("%b %d, %Y %H:%M")
            enrollment.nairobi_date_full = nairobi_time.strftime("%B %d, %Y at %H:%M")
    
    # ✅ Get current Nairobi time for display
    current_nairobi = timezone.now().astimezone(nairobi_tz)
    current_nairobi_str = current_nairobi.strftime("%Y-%m-%d %H:%M")

    # ✅ Paginate (10 per page)
    paginator = Paginator(enrollments, 10)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    context = {
        "page_obj": page_obj,
        "search_query": search_query,
        "admininfo": admininfo,
        "current_nairobi": current_nairobi_str,  # ✅ Add current Nairobi time
    }

    return render(request, "manage_enrollments.html", context)

# ✅ Approve Enrollment
def approve_enrollment(request, enrollment_id):
    enrollment = get_object_or_404(Enrollment, id=enrollment_id)
    enrollment.status = "approved"
    enrollment.save()

    # ✅ Send email to student
    subject = "Course Enrollment Approved"
    message = (
        f"Hello {enrollment.student.name},\n\n"
        f"Your enrollment for the course '{enrollment.course.title}' has been approved. 🎉\n"
        "You can now start learning.\n\n"
        "Best regards,\nSirBrams Tech Virtual Campus"
    )
    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [enrollment.student.email])

    messages.success(request, f"{enrollment.student.name}'s enrollment approved.")
    return redirect("manage_enrollments")


# ✅ Reject Enrollment
def reject_enrollment(request, enrollment_id):
    enrollment = get_object_or_404(Enrollment, id=enrollment_id)
    enrollment.status = "rejected"
    enrollment.save()

    # ✅ Send email to student
    subject = "Course Enrollment Rejected"
    message = (
        f"Hello {enrollment.student.name},\n\n"
        f"Unfortunately, your enrollment for the course '{enrollment.course.title}' "
        "has been rejected. Please contact support for further assistance.\n\n"
        "Best regards,\nSirBrams Tech Virtual Campus"
    )
    send_mail(subject, message, settings.DEFAULT_FROM_EMAIL, [enrollment.student.email])

    messages.error(request, f"{enrollment.student.name}'s enrollment rejected.")
    return redirect("manage_enrollments")

 #print  

def print_enrollments(request):
    # ✅ Restrict access to superuser or mentor
    if not (request.user.is_superuser or getattr(request.user, "role", "") == "mentor"):
        messages.error(request, "Access denied! You are not authorized to view this page.")
        return redirect("login")

    admininfo = request.user
    enrollments = Enrollment.objects.select_related("student", "course").filter(course__mentor=admininfo)
    
    # ✅ Total amount from all enrollments
    total_amount = enrollments.aggregate(total=Sum("amount"))["total"] or 0
    # ✅ Count of approved enrollments (active courses)
    approved_count = enrollments.filter(status="approved").count()
    # ✅ Count of rejected enrollments
    rejected_count = enrollments.filter(status="rejected").count()
    # ✅ Unique students across enrollments
    total_student_count = enrollments.values("student").distinct().count()
    
    # ✅ Get Nairobi timezone
    nairobi_tz = pytz.timezone('Africa/Nairobi')
    
    # ✅ Add formatted Nairobi dates to each enrollment
    for enrollment in enrollments:
        if enrollment.created_at:
            # If the datetime is naive, make it aware (assume UTC)
            if not timezone.is_aware(enrollment.created_at):
                created_at_aware = timezone.make_aware(enrollment.created_at, timezone.utc)
            else:
                created_at_aware = enrollment.created_at
            
            # Convert to Nairobi timezone
            nairobi_time = created_at_aware.astimezone(nairobi_tz)
            
            # Add formatted Nairobi date to the enrollment object
            enrollment.nairobi_date = nairobi_time.strftime("%b %d, %Y %H:%M")
            enrollment.nairobi_date_full = nairobi_time.strftime("%B %d, %Y at %H:%M")
            enrollment.nairobi_date_short = nairobi_time.strftime("%d/%m/%Y %H:%M")
    
    # ✅ Get current Nairobi time for display
    current_nairobi = timezone.now().astimezone(nairobi_tz)
    current_nairobi_str = current_nairobi.strftime("%B %d, %Y %H:%M")
    
    context = {
        "enrollments": enrollments,
        "total_amount": total_amount,
        "approved_count": approved_count,
        "rejected_count": rejected_count,
        "total_student_count": total_student_count,
        "admininfo": admininfo,
        "current_nairobi": current_nairobi_str,
        "generated_date": current_nairobi.strftime("%B %d, %Y at %H:%M"),
    }

    html = render_to_string("print_enrollments.html", context)
    return HttpResponse(html)
   
 #records   
def records(request, user_id):
    allmembers = User.objects.all()
    admininfo = get_object_or_404(User, id=user_id)
    return render(request,'records.html',{'member':allmembers,'admininfo':admininfo})

#mentor update student info view
def updates(request, id):
    updatestudent = get_object_or_404(User, id=id)
    if request.method == 'POST':
        form = StudentForm(request.POST, request.FILES, instance=updatestudent)
        if form.is_valid():
            form.save()
            messages.success(request, "Student information updated successfully!")
            return redirect('admin_dashboard')
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = StudentForm(instance=updatestudent)

    return render(request, 'admin_dashboard.html', {'form': form, 'member_u': updatestudent})

# delete student
def delete_member(request, id):
     # ✅ Ensure only superuser or mentor can delete
    if not (request.user.is_superuser or request.user.role == "mentor"):
        messages.error(request, "Access denied! You are not allowed to delete student.")
        return redirect("registered_students")
    # ✅ Fetch only student
    member = get_object_or_404(User, id=id, role="student")
    member.delete()
    messages.success(request, "Student deleted successfully.")
    return redirect("registered_students")

def records_view(request):
    members = User.objects.filter(is_deleted=True)
    return render(request, 'records.html', {'members': members})

def restore_member(request, id):
    member = get_object_or_404(User, id=id)
    member.restore()
    return redirect('/records')

def delete_contact(request, id):
    contacts = get_object_or_404(Contact, id=id)
    contacts.delete()
    return redirect('contact_messages')

def contacts(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        subject = request.POST.get('subject', 'Website Contact').strip()
        message = request.POST.get('message', '').strip()

        # Validate required fields
        if name and email and message:
            try:
                # 1. SAVE TO DATABASE
                mycontact = Contact.objects.create(
                    name=name,
                    email=email,
                    phone=phone,
                    message=message
                )

                logger.info(f"✅ Contact saved successfully: {mycontact.id}")

                # Get current Nairobi time
                current_time = timezone.localtime(timezone.now()).strftime("%d-%m-%Y at %I:%M %p")

                # 2. SEND HTML EMAIL NOTIFICATION TO YOU (Admin)
                admin_subject = f"New Website Enquiry: {subject}"
                
                admin_html = f"""
                <html>
                <body style="font-family: Arial, sans-serif; background-color: #f4f4f4; padding: 20px;">
                    <div style="max-width: 600px; margin: auto; background-color: #ffffff; padding: 30px; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">
                        <div style="text-align: center; margin-bottom: 20px;">
                            <img src="https://res.cloudinary.com/dbkuxm0jo/image/upload/v1759413687/profile_images/ztqvzdv1ajimw4894t7h.png" alt="SirBrams-logo" style="height: 60px;">
                        </div>
                        
                        <h2 style="color: #2c3e50; text-align: center;">📩 New Contact Form Submission</h2>
                        
                        <div style="background-color: #f8f9fa; padding: 20px; border-radius: 8px; margin: 20px 0;">
                            <table style="width: 100%; border-collapse: collapse;">
                                <tr>
                                    <td style="padding: 8px; font-weight: bold; color: #555;">Name:</td>
                                    <td style="padding: 8px; color: #333;">{name}</td>
                                </tr>
                                <tr>
                                    <td style="padding: 8px; font-weight: bold; color: #555;">Email:</td>
                                    <td style="padding: 8px; color: #333;">{email}</td>
                                </tr>
                                <tr>
                                    <td style="padding: 8px; font-weight: bold; color: #555;">Phone:</td>
                                    <td style="padding: 8px; color: #333;">{phone or 'N/A'}</td>
                                </tr>
                                <tr>
                                    <td style="padding: 8px; font-weight: bold; color: #555;">Subject:</td>
                                    <td style="padding: 8px; color: #333;">{subject}</td>
                                </tr>
                                
                            </table>
                        </div>
                        
                        <div style="background-color: #eef4ff; padding: 15px; border-radius: 8px; margin: 20px 0;">
                            <h4 style="color: #1e3a8a; margin-top: 0;">📝 Message:</h4>
                            <p style="color: #333; line-height: 1.6;">{message}</p>
                        </div>
                        
                        <div style="text-align: center; margin-top: 30px; padding-top: 20px; border-top: 1px solid #e0e0e0;">
                            <p style="color: #777; font-size: 14px;">
                                This email was sent from your website contact form.
                            </p>
                            <p style="color: #333; font-size: 14px;">
                                <strong>SirBrams Tech Virtual Campus</strong>
                            </p>
                        </div>
                    </div>
                </body>
                </html>
                """
                
                admin_text = strip_tags(admin_html)
                
                admin_email = EmailMultiAlternatives(
                    admin_subject,
                    admin_text,
                    settings.DEFAULT_FROM_EMAIL,
                    ['sirbrams.b@gmail.com']
                )
                admin_email.attach_alternative(admin_html, "text/html")
                admin_email.send()

                logger.info(f"📧 HTML Contact email sent successfully to sirbrams.b@gmail.com")

                # 3. SEND HTML AUTO-REPLY TO THE CLIENT
                client_subject = "Thank you for contacting SirBrams Tech Virtual Campus"
                
                client_html = f"""
                <html>
                <body style="font-family: Arial, sans-serif; background-color: #f4f4f4; padding: 20px;">
                    <div style="max-width: 600px; margin: auto; background-color: #ffffff; padding: 30px; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); text-align: center;">
                        <div style="margin-bottom: 20px;">
                            <img src="https://res.cloudinary.com/dbkuxm0jo/image/upload/v1759413687/profile_images/ztqvzdv1ajimw4894t7h.png" alt="SirBrams-logo" style="height: 60px;">
                        </div>
                        
                        <h2 style="color: #2c3e50;">Hello {name}! 👋</h2>
                        
                        <p style="font-size: 16px; color: #555; line-height: 1.6;">
                            Thank you for contacting <strong>SirBrams Tech Virtual Campus</strong>.
                        </p>
                        
                        <div style="background-color: #f8f9fa; padding: 15px; border-radius: 8px; margin: 20px 0; text-align: left;">
                            <p style="color: #555; margin: 5px 0;"><strong>Your Message:</strong></p>
                            <p style="color: #333; background: white; padding: 10px; border-radius: 5px; border-left: 3px solid #1e3a8a;">
                                {message}
                            </p>
                        </div>
                        
                        <div style="background-color: #e8f5e9; padding: 15px; border-radius: 8px; margin: 20px 0;">
                            <p style="color: #2e7d32; font-size: 14px;">
                                ✅ We have received your message and will get back to you within 24 hours.
                            </p>
                        </div>
                        
                        <p style="font-size: 14px; color: #777; margin-top: 20px;">
                            If you have any urgent inquiries, please call us at <strong>+254 742 524 370</strong>
                        </p>
                        
                        <p style="font-size: 14px; margin-top: 30px; color: #333;">
                            Best regards, <br>
                            <strong>SirBrams Tech Virtual Campus Support Team</strong>
                        </p>
                        
                        <div style="margin-top: 20px; padding-top: 20px; border-top: 1px solid #e0e0e0; font-size: 12px; color: #999;">
                            <p>This is an automated response. Please do not reply to this email.</p>
                        </div>
                    </div>
                </body>
                </html>
                """
                
                client_text = strip_tags(client_html)
                
                client_email = EmailMultiAlternatives(
                    client_subject,
                    client_text,
                    settings.DEFAULT_FROM_EMAIL,
                    [email]
                )
                client_email.attach_alternative(client_html, "text/html")
                client_email.send()

                logger.info(f"📧 HTML Auto-reply sent to {email}")

                # 4. SUCCESS MESSAGE
                messages.success(
                    request,
                    "Your message has been sent successfully ✅ We will get back to you shortly."
                )

            except Exception as e:
                logger.error(f"❌ Contact processing failed: {str(e)}", exc_info=True)
                messages.error(
                    request,
                    "Something went wrong. Please try again later."
                )

        else:
            messages.warning(
                request,
                "Please fill in all required fields."
            )

        return redirect('contacts')

    return render(request, 'contact.html')

def generate_pdf(request):
    members = User.objects.all()
    contacts = Contact.objects.all()

    context = {'member': members, 'allcontact': contacts}


    template_path = 'records.html'
    html = render_to_string(template_path, context)

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="sirbrams_data.pdf"'

    pisa_status = pisa.CreatePDF(html, dest=response)

    if pisa_status.err:
        return HttpResponse('We had an error generating the PDF', status=500)
    return response

def settings_view(request):
    if not request.user.is_authenticated:
        messages.error(request, "You need to log in to access settings.")
        return redirect("login")

    if request.method == "POST":
        current_password = request.POST.get("current_password")
        new_password = request.POST.get("new_password")
        confirm_password = request.POST.get("confirm_password")

        user = User.objects.get(username=request.user.username)

        # Check if current password is correct
        if not check_password(current_password, user.password):
            messages.error(request, "Current password is incorrect.")
            return redirect("settings")

        # Check if new passwords match
        if new_password != confirm_password:
            messages.error(request, "New passwords do not match.")
            return redirect("settings")

        # Update password
        user.password = make_password(new_password)
        user.save()

        messages.success(request, "Password changed successfully!")
        return redirect("settings")

    return render(request, "settings.html")

def student_main(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('/login')

    try:
        studentinfo = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return redirect('/login')

    return render(request, 'student-main.html', {'studentinfo': studentinfo})


def admin_main(request):
    user_id = request.session.get('user_id')
    if not user_id:
        return redirect('/mentor_login')

    try:
        admininfo = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return redirect('/mentor_login')

    return render(request, 'admin_main.html', {'admininfo': admininfo})


def edit_student(request):
    student_id = request.POST.get("student_id")
    student = get_object_or_404(User, id=student_id, role="student")  # ✅ Only students

    new_name = request.POST.get("name", "").strip()
    new_email = request.POST.get("email", "").strip()
    new_username = request.POST.get("username", "").strip()
    new_phone = request.POST.get("phone", "").strip()
    new_id_number = request.POST.get("id_number", "").strip()
    new_dob = request.POST.get("date_of_birth", "").strip()
    new_gender = request.POST.get("gender", "").strip()

    # ✅ Check uniqueness (excluding current student)
    if User.objects.filter(email=new_email).exclude(id=student.id).exists():
        return JsonResponse({"error": "Email is already taken by another student."}, status=400)

    if User.objects.filter(username=new_username).exclude(id=student.id).exists():
        return JsonResponse({"error": "Username is already taken by another student."}, status=400)

    if User.objects.filter(phone=new_phone).exclude(id=student.id).exists():
        return JsonResponse({"error": "Phone number is already taken by another student."}, status=400)

    if User.objects.filter(id_number=new_id_number).exclude(id=student.id).exists():
        return JsonResponse({"error": "ID number is already taken by another student."}, status=400)

    # ✅ Update fields safely
    student.name = new_name
    student.email = new_email
    student.username = new_username
    student.phone = new_phone
    student.id_number = new_id_number
    student.date_of_birth = new_dob or None
    student.gender = new_gender
    student.save()

    return JsonResponse({"success": "Student information updated successfully!"}, status=200)

def course_list(request):
    courses = Course.objects.all()
    return render(request, 'course_list.html', {'courses': courses})

def mentor_courses(request, user_id):
    admininfo = get_object_or_404(User, id=user_id)
    courses = Course.objects.filter(mentor=admininfo)

    if request.method == "POST" and "add_course" in request.POST:
        form = CourseForm(request.POST, request.FILES)
        if form.is_valid():
            course = form.save(commit=False)
            course.mentor = admininfo
            course.save()
            messages.success(request, "Course added successfully!")
        else:
            messages.error(request, "Please correct the errors below.")
        return redirect("mentor_courses", user_id=admininfo.id)

    form = CourseForm()
    return render(request, "upload_courses.html", {
        "courses": courses,
        "admininfo": admininfo,
        "user": admininfo,  # for admin_main.html
        "form": form,
    })

# Add a new course
def add_course(request, user_id):
    admininfo = get_object_or_404(User, id=user_id)

    if request.method == "POST":
        form = CourseForm(request.POST, request.FILES)
        if form.is_valid():
            course = form.save(commit=False)
            course.mentor = admininfo  # Assign logged-in mentor
            course.save()
            messages.success(request, "✅ Course added successfully!")
            return redirect("mentor_courses", user_id=admininfo.id)
    else:
        form = CourseForm()

    return render(request, "add_courses.html", {
        "form": form,
        "admininfo": admininfo
    })

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.urls import reverse
from django.db import transaction
from django.http import HttpResponseRedirect

@transaction.atomic
def add_module(request):
    if request.method != "POST":
        return redirect("mentor_courses", user_id=request.user.id)

    course_id = request.POST.get("course_id")
    module_title = (request.POST.get("module_title") or "").strip()
    order_str = request.POST.get("order")
    topics = [t.strip() for t in request.POST.getlist("topics[]") if t.strip()]

    course = get_object_or_404(Course, id=course_id)

    if not module_title or not topics:
        messages.error(request, "❌ Please fill in all required fields.")
        return redirect("mentor_courses", user_id=course.mentor.id)

    try:
        module_order = int(order_str) if order_str else 1
    except ValueError:
        module_order = 1

    module, module_created = Module.objects.get_or_create(
        course=course,
        title=module_title,
        defaults={"order": module_order},
    )

    if not module_created and module_order and module.order != module_order:
        module.order = module_order
        module.save(update_fields=["order"])

    topics_created, subtopics_created = 0, 0

    for idx, topic_title in enumerate(topics, start=1):
        sub_list = [s.strip() for s in request.POST.getlist(f"subtopics_{idx}[]") if s.strip()]

        topic_obj, topic_created = Topic.objects.get_or_create(
            module=module,
            title=topic_title,
            defaults={"order": (Topic.objects.filter(module=module).count() + 1)},
        )
        if topic_created:
            topics_created += 1

        for sub_title in sub_list:
            _, sub_created = Subtopic.objects.get_or_create(
                topic=topic_obj,
                title=sub_title,
                defaults={"order": (Subtopic.objects.filter(topic=topic_obj).count() + 1)},
            )
            if sub_created:
                subtopics_created += 1

    if module_created:
        msg = f"✅ Module '{module.title}' created. Added {topics_created} topic(s) and {subtopics_created} subtopic(s)."
    else:
        msg = f"ℹ️ Module '{module.title}' already existed. Added {topics_created} topic(s) and {subtopics_created} subtopic(s)."

    messages.success(request, msg)
    
    # Redirect back to the same page with the course selected
    redirect_url = reverse("mentor_courses", kwargs={"user_id": course.mentor.id})
    return HttpResponseRedirect(f"{redirect_url}?course={course_id}")


def get_course_modules(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    modules = course.modules.prefetch_related('topics__subtopics')
    context = {'course': course, 'modules': modules, 'admininfo': course.mentor}

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return render(request, 'partials/modules_section.html', context)
    return render(request, 'upload_courses.html', context)



def course_modules_view(request, course_id):
    course = get_object_or_404(Course, id=course_id)
    # Fetch all modules with topics and subtopics preloaded to avoid multiple queries
    modules = course.modules.prefetch_related('topics__subtopics')
    return render(request, 'course_modules.html', {
        'course': course,
        'modules': modules
    })

def add_lesson(request, module_id):
    module = get_object_or_404(Module, id=module_id)

    if request.method == "POST":
        form = LessonForm(request.POST, request.FILES)
        if form.is_valid():
            lesson = form.save(commit=False)
            lesson.module = module

            # Handle video type
            video_type = form.cleaned_data.get("video_type")
            if video_type == "youtube":
                lesson.youtube_url = form.cleaned_data.get("youtube_url")
                lesson.video = None
            elif video_type == "upload":
                lesson.video = request.FILES.get("video")
                lesson.youtube_url = None
            else:
                lesson.video = None
                lesson.youtube_url = None

            # Handle notes
            if request.FILES.get("notes"):
                lesson.notes = request.FILES["notes"]

            # Handle recording
            if request.FILES.get("recording"):
                lesson.recording = request.FILES["recording"]

            # Multiple links
            links = request.POST.getlist("links[]")
            lesson.links = links if links else None

            lesson.save()
            messages.success(request, "✅ Lesson added successfully!")

            return redirect("mentor_courses", user_id=module.course.mentor.id)  # ✅ success → go back
        else:
            # ❌ failure → stay on same page, re-render with errors
            lessons = Lesson.objects.filter(module=module).order_by("order")
            admininfo = module.course.mentor
            return render(
                request,
                "upload_courses.html",
                {
                    "form": form,
                    "module": module,
                    "lessons": lessons,
                    "admininfo": admininfo,
                    "open_modal": True,  # ✅ tell template to reopen modal
                }
            )

    # GET request
    return redirect("mentor_courses", user_id=module.course.mentor.id)


def get_module_lessons(request, module_id):
    module = get_object_or_404(Module, id=module_id)
    lessons = module.lessons.all()  # ordered by Meta.order
    context = {
        "module": module,
        "lessons": lessons,
        "course": module.course,
        "admininfo": module.course.mentor,
    }

    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return render(request, "partials/lessons_section.html", context)

    return render(request, "upload_courses.html", context)



import requests
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from cloudinary.utils import cloudinary_url
from .models import Lesson

def download_note(request, lesson_id):
    lesson = get_object_or_404(Lesson, id=lesson_id)

    if not lesson.notes:
        return HttpResponse("No notes available.", status=404)
    
    try:
        # Get the public_id - ensure it includes the file extension
        public_id = lesson.notes.public_id
        
        # If public_id doesn't have an extension, try to determine it
        if '.' not in public_id:
            # You might need to store the original filename separately
            public_id += '.pdf'  # Assuming PDF as default
        
        # Build signed URL
        file_url, options = cloudinary_url(
            public_id,
            resource_type="raw",
            type="authenticated",
            sign_url=True,
            secure=True
        )
        
        # For debugging - print the URL to console or log
        print(f"Cloudinary URL: {file_url}")
        
        # Option 1: Redirect directly to Cloudinary (most efficient)
        return HttpResponseRedirect(file_url)
        
        # Option 2: Proxy the content through your server (if you need access control)
        """
        response = requests.get(file_url, stream=True)
        if response.status_code != 200:
            return HttpResponse(
                "Notes are temporarily unavailable. Please try again later.",
                status=404
            )
        
        # Serve the file
        filename = public_id.split("/")[-1]
        django_response = HttpResponse(
            response.content,
            content_type=response.headers.get("Content-Type", "application/pdf")
        )
        django_response["Content-Disposition"] = f'inline; filename="{filename}"'
        return django_response
        """
        
    except Exception as e:
        # Log the error for debugging
        print(f"Error generating download URL: {str(e)}")
        return HttpResponse(
            "An error occurred while preparing the download. Please contact support.",
            status=500
        )

# student_profile
def student_profile(request, studentinfo):
    infos = get_object_or_404(User, id=studentinfo)

    if request.method == 'POST':
        form = StudentEditForm(request.POST, request.FILES, instance=infos)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully!")
            return redirect('student_profile', studentinfo=studentinfo)
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = StudentEditForm(instance=infos)

    return render(request, 'profiles/student_profile.html', {
        'form': form,
        'infos': infos,
        'studentinfo': infos, 
        
    })

# student change password
def change_password_s(request, id):
    infos = get_object_or_404(User, id=id)

    if request.method == "POST":
        current_password = request.POST.get("currentPassword")
        new_password = request.POST.get("newPassword")
        confirm_password = request.POST.get("confirmNewPassword")

        if not check_password(current_password, infos.password):
            messages.error(request, "Current password is incorrect.")
            return redirect("student_profile", studentinfo=id)

        if new_password != confirm_password:
            messages.error(request, "New passwords do not match.")
            return redirect("student_profile", studentinfo=id)

        infos.password = make_password(new_password)
        infos.save()

        messages.success(request, "Password updated successfully!")
        return redirect("student_profile", studentinfo=id)

    return redirect("student_profile", studentinfo=id)


@csrf_protect
def delete_account_s(request, id):
    infos = get_object_or_404(User, id=id)

    if request.method == "POST":
        email_input = request.POST.get("email")

        if not email_input:
            messages.error(request, "Please enter your email.")
            return redirect("student_profile", id=id)

        if email_input.strip().lower() != infos.email.lower():
            messages.error(request, "Email does not match. Account not deleted.")
            return redirect("student_profile", id=id)

        logout(request)

        infos.delete()

        messages.success(request, "Your account has been deleted successfully.")
        return redirect("register")  # Ensure 'register' is a valid URL name

    return redirect("student_profile", id=id)

# mentor profile

def mentor_profile(request, admininfo):
    infos = get_object_or_404(User, id=admininfo)

    if request.method == 'POST':
        form = MentorEditForm(request.POST, request.FILES, instance=infos)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully!")
            return redirect('mentor_profile', admininfo=admininfo)
        else:
            messages.error(request, "Please correct the errors below.")
    else:
        form = MentorEditForm(instance=infos)

    return render(request, 'profiles/mentor_profile.html', {
        'form': form,
        'infos': infos,
        'admininfo': infos  
    })

def change_password_m(request, id):
    infos = get_object_or_404(User, id=id)

    if request.method == "POST":
        current_password = request.POST.get("currentPassword")
        new_password = request.POST.get("newPassword")
        confirm_password = request.POST.get("confirmNewPassword")

        # 1. Check current password
        if not infos.check_password(current_password):
            messages.error(request, "❌ Current password is incorrect.")
            return redirect("mentor_profile", admininfo=id)

        # 2. Confirm new password match
        if new_password != confirm_password:
            messages.error(request, "⚠️ New passwords do not match.")
            return redirect("mentor_profile", admininfo=id)

        # 3. Prevent reusing the same password
        if infos.check_password(new_password):
            messages.warning(request, "⚠️ New password cannot be the same as current password.")
            return redirect("mentor_profile", admininfo=id)

        # 4. Save new hashed password
        infos.set_password(new_password)

        messages.success(request, "✅ Password updated successfully!")
        return redirect("mentor_profile", admininfo=id)

    messages.error(request, "Invalid request method.")
    return redirect("mentor_profile", admininfo=id)


@csrf_protect
def delete_account_m(request, id):
    infos = get_object_or_404(User, id=id)

    if request.method == "POST":
        email_input = request.POST.get("email")

        if not email_input:
            messages.error(request, "Please enter your email.")
            return redirect("mentor_profile", id=id)

        if email_input.strip().lower() != infos.email.lower():
            messages.error(request, "Email does not match. Account not deleted.")
            return redirect("mentor_profile", id=id)

        logout(request)

        infos.delete()

        messages.success(request, "Your account has been deleted successfully.")
        return redirect("index")  # Ensure 'register' is a valid URL name

    return redirect("mentor_profile", id=id)

#registered students view

def registered_students(request):
    # ✅ Check authentication first
    if not request.user.is_authenticated:
        return redirect("login")

    # ✅ Allow only superuser or mentor
    if not (request.user.is_superuser or request.user.role == "mentor"):
        messages.error(request, "Access denied! You are not an admin or mentor.")
        return redirect("login")

    admininfo = request.user  # ✅ current logged-in user

    # ✅ Search functionality
    query = request.GET.get("q")
    student_list = User.objects.filter(role="student").order_by("name")

    if query:
        student_list = student_list.filter(
            Q(name__icontains=query) |
            Q(username__icontains=query) |
            Q(email__icontains=query)
        )

    # ✅ Pagination
    paginator = Paginator(student_list, 10)  # 10 per page
    page = request.GET.get("page")

    try:
        page_obj = paginator.page(page)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)

    return render(request, "student_record/student.html", {
        "admininfo": admininfo,
        "role": admininfo.role,
        "page_obj": page_obj,
        "query": query,   # ✅ send back search term to template
    })


#contact messages
def contact_message(request):
    username = request.session.get('username')
    if not username:
        return redirect('admin_login')

    try:
        admininfo = User.objects.get(username=username)
    except User.DoesNotExist:
        messages.error(request, "User not found.")
        return redirect('admin_login')
    
    # Get search query
    search_query = request.GET.get('q', '')
    
    # Get sort option
    sort_option = request.GET.get('sort', 'newest')
    
    # Base queryset
    contact_list = Contact.objects.all()
    
    # Apply search filter if provided
    if search_query:
        contact_list = contact_list.filter(
            Q(name__icontains=search_query) | 
            Q(email__icontains=search_query) | 
            Q(message__icontains=search_query)
        )
    
    # Apply sorting
    if sort_option == 'oldest':
        contact_list = contact_list.order_by('id')
    else:  # newest first by default
        contact_list = contact_list.order_by('-id')
    
    # Pagination
    paginator = Paginator(contact_list, 10)  # Show 10 contacts per page
    page_number = request.GET.get('page')
    contacts = paginator.get_page(page_number)
    
    return render(request, 'contact_messages.html', {
        'admininfo': admininfo,
        'contacts': contacts,
        'search_query': search_query,
        'sort_option': sort_option,
        
    })

#notifications
def latest_messages(request):
    messages_count = Contact.objects.count()  # or filter for unread if you track it
    latest_messages = Contact.objects.order_by('-created_at')[:5]
    return {
        'messages_count': messages_count,
        'latest_messages': latest_messages,
    }

