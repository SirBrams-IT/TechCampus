from django.contrib.auth import views as auth_views
from django.contrib import admin
from django.urls import path
from TechApp import views, learning_views, payment_views
from .views import generate_pdf

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.home, name='index'),
    path('manifest.json', views.pwa_manifest, name='pwa_manifest'),
    path('service-worker.js', views.pwa_service_worker, name='pwa_service_worker'),
    path('offline/', views.offline_page, name='offline'),
    path('about/', views.about, name='about'),
    path('services/', views.services, name='services'),
    path('register/', views.register, name='register'),
    path('login/', views.login, name='login'),
    path('post-login/', views.post_login_redirect, name="post_login_redirect"),
    path('complete-profile/', views.complete_profile, name='complete_profile'),
    path('courses/', learning_views.courses, name='courses'),
    path('available_courses/<int:user_id>/',learning_views.available_courses, name='available_courses'),
    path("payment/<int:user_id>/<int:course_id>/", payment_views.payment, name="payment"), #payment
    path("stk/<int:user_id>/<int:course_id>/", payment_views.stk, name="stk"), #stk push
    path("payment-status/<int:user_id>/<int:course_id>/", payment_views.payment_status, name="payment_status"), #payment status
    path("check-status/<int:user_id>/<int:course_id>/<str:checkout_id>/", payment_views.check_payment_status, name="check_payment_status"),
    path("mpesa/callback/", payment_views.mpesa_callback, name="mpesa_callback"), # callback
    path("pay/cb/", payment_views.mpesa_callback, name="stk_callback"),  # neutral URL: Safaricom rejects callback URLs containing "mpesa"
    path('My courses/<int:user_id>/', learning_views.enrolled_courses, name='mycourses'), #enrolled courses
    path("enrollment/<int:enrollment_id>/receipt/", views.enrollment_receipt, name="enrollment_receipt"), #Receipt
    path('main/', views.main, name='main-page'),
    path('contact/', views.contact, name='contact'),
    path('contacts/', views.contacts, name='contacts'),
    path('dashbord/', views.admin_dashboard, name='admin_dashboard'),
    path('student_dashboard/', views.student_dashboard, name='student_dashboard'),
    path('records/<int:user_id>', views.records, name='records'),
    path('add_student/<int:user_id>/', views.add_student, name='add_student'),
    path('updates/<int:id>', views.updates, name='updates'),
    path('delete/<int:id>/', views.delete_member, name='delete_member'),
    path('restore/<int:id>/', views.restore_member, name='restore_member'),
    path('delete_contact/<int:id>/', views.delete_contact, name='delete_contact'),
    path('logout/', views.logout_view, name='logout_view'),
    path('download/pdf/', generate_pdf, name='generate_pdf'),
    path('settings/', views.settings_view, name='settings'),
    path('delete_account/<int:id>', views.delete_account_view, name='delete_account'),
    #--------reset password---------
    path('reset-request/', views.reset_request, name='reset-request'),
    path('reset-password/<str:username>/', views.reset_password, name='reset-password'),
    path('student-main/', views.student_main, name='student-main'),
    path('admin-_main/', views.admin_main, name='admin-main'),
    path("edit_student/", views.edit_student, name="edit_student"),
    path('course_list/', views.course_list, name='course_list'),
    path("learning/<int:student_id>/<int:course_id>/", learning_views.learning, name="learning"),
    path("courses/<int:user_id>/", views.mentor_courses, name="mentor_courses"),
    path("add_course/<int:user_id>/", views.add_course, name="add_course"),
    path("add_module", views.add_module, name="add_module"),
    path('course/<int:course_id>/modules/', views.get_course_modules, name='get_course_modules'),
    path('course/<int:course_id>/modules/', views.course_modules_view, name='course_modules'), 
    path("lessons/add/<int:module_id>/", views.add_lesson, name="add_lesson"),
    path("modules/<int:module_id>/lessons/", views.get_module_lessons, name="get_module_lessons"),
    path("lessons/<int:lesson_id>/download/", views.download_note, name="download_note"),

    # urls for profile-student
    path('profile/<int:studentinfo>/student', views.student_profile, name='student_profile'),
    path('profile/<int:id>/change-password/', views.change_password_s, name='change_password'),
    path('profile/<int:id>/delete/', views.delete_account_s, name='delete_account'),

    # urls for profile-mentor
    path('mentor/<int:admininfo>/profile', views.mentor_profile, name='mentor_profile'),
    path('mentor/<int:id>/change-password/', views.change_password_m, name='change-password'),
    path('mentor/<int:id>/delete/', views.delete_account_m, name='account'),

    #url for students
    path('registered-students/', views.registered_students, name='registered_students'),
     #contact message
    path('contact_messages/', views.contact_message, name='contact_messages'),
    
    #notification
    path('latest_messages', views.latest_messages, name='latest_messages'),

    # Manage Enrollments (mentor/admin view)
    path("manage_enrollments/", views.manage_enrollments, name="manage_enrollments"),
    path("enrollment/<int:enrollment_id>/approve/", views.approve_enrollment, name="approve_enrollment"),
    path("enrollment/<int:enrollment_id>/reject/", views.reject_enrollment, name="reject_enrollment"),
    # Print all Enrollments
    path("print-enrollments/", views.print_enrollments, name="print_enrollments"),

    # ---- Course detail (public) ----
    path("course/<int:course_id>/", learning_views.course_detail, name="course_detail"),

    # ---- Payments (multi-gateway; M-Pesa Daraja stays the default) ----
    path("pay/<int:user_id>/<int:course_id>/start/", payment_views.payment_start, name="payment_start"),
    path("pay/poll/<str:reference>/", payment_views.payment_poll, name="payment_poll"),
    path("pay/cancel/<str:reference>/", payment_views.payment_cancel, name="payment_cancel"),
    path("pay/return/<str:provider>/", payment_views.payment_return, name="payment_return"),
    path("pay/webhook/<str:provider>/", payment_views.payment_webhook, name="payment_webhook"),

    # ---- Lessons & progress ----
    path("lesson/<int:lesson_id>/complete/", learning_views.lesson_toggle, name="lesson_toggle"),

    # ---- Assignments: student ----
    path("assignments/", learning_views.student_assignments, name="student_assignments"),
    path("assignments/<int:assignment_id>/", learning_views.assignment_detail, name="assignment_detail"),

    # ---- Assignments & tracking: mentor ----
    path("mentor/assignments/", learning_views.mentor_assignments, name="mentor_assignments"),
    path("mentor/assignments/new/", learning_views.assignment_form, name="assignment_form"),
    path("mentor/assignments/<int:assignment_id>/edit/", learning_views.assignment_form, name="assignment_edit"),
    path("mentor/assignments/<int:assignment_id>/delete/", learning_views.assignment_delete, name="assignment_delete"),
    path("mentor/assignments/<int:assignment_id>/submissions/", learning_views.assignment_submissions, name="assignment_submissions"),
    path("mentor/submissions/<int:submission_id>/grade/", learning_views.grade_submission, name="grade_submission"),
    path("mentor/course/<int:course_id>/progress/", learning_views.mentor_course_progress, name="mentor_course_progress"),
]
