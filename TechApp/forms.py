from datetime import date

from django import forms
from TechApp.models import Course, Enrollment, User, Lesson,Module


class StudentForm(forms.ModelForm):
    class Meta:
        model = User
        fields= '__all__'
        exclude=['password','confirm_password']

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if User.objects.filter(email=email).exclude(id=self.instance.id).exists():
            raise forms.ValidationError("This email is already in use.")
        return email

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if User.objects.filter(username=username).exclude(id=self.instance.id).exists():
            raise forms.ValidationError("This username is already taken.")
        return username

    def clean_phone(self):
        phone = self.cleaned_data.get('phone')
        if User.objects.filter(phone=phone).exclude(id=self.instance.id).exists():
            raise forms.ValidationError("This phone number is already registered.")
        return phone

    def clean_id_number(self):
        id_number = self.cleaned_data.get('id_number')
        if User.objects.filter(id_number=id_number).exclude(id=self.instance.id).exists():
            raise forms.ValidationError("This ID number is already in use.")
        return id_number

class RegistrationForm(forms.ModelForm):
    class Meta:
        model = User
        fields = '__all__'


class AdminForm(forms.ModelForm):
    profile_image = forms.ImageField(required=False)

    class Meta:
        model = User
        exclude = ['password']

    def __init__(self, *args, **kwargs):
        super(AdminForm, self).__init__(*args, **kwargs)

        # Make ID, email, and phone read-only
        self.fields['id_number'].widget.attrs['readonly'] = True
        self.fields['email'].widget.attrs['readonly'] = True
        self.fields['phone'].widget.attrs['readonly'] = True
        self.fields['username'].widget.attrs['readonly'] = True

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get('date_of_birth')
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

        if age < 30 or age > 75:
            raise forms.ValidationError("Age must be between 30 and 75 years.")

        return dob    

# course form
class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ["title", "description", "amount", "duration", "course_images"]

        widgets = {
            "title": forms.Select(choices=[
                ("", "-- Select Course --"),
                ("Web Development", "Web Development"),
                ("Android Development", "Android Development"),
                ("IT Support", "IT Support"),
                ("Graphic Design", "Graphic Design"),
                ("Cybersecurity", "Cybersecurity"),
                ("Advanced Excel", "Advanced Excel"),
                ("CCTV Installation", "CCTV Installation"),
                ("Project Management System", "Project Management System"),
                ("AI", "AI"),
                ("Cloud Computing", "Cloud Computing"),
            ], attrs={"class": "form-select", "required": True}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 4, "required": True}),
            "amount": forms.NumberInput(attrs={"class": "form-control", "placeholder": "Enter fee in KES", "required": True}),
            "duration": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g. 3 months", "required": True}),
            "course_images": forms.ClearableFileInput(attrs={"class": "form-control"}),
        }


class ModuleForm(forms.ModelForm):
    class Meta:
        model = Module
        fields = ["course", "title", "order"]

    def __init__(self, *args, **kwargs):
        mentor = kwargs.pop("mentor", None)
        super().__init__(*args, **kwargs)
        if mentor:
            self.fields["course"].queryset = Course.objects.filter(mentor=mentor)


class LessonForm(forms.ModelForm):
    class Meta:
        model = Lesson
        exclude = ["module", "links"]
        fields = "__all__"

    def clean_links(self):
        links_text = self.data.getlist("links[]")
        return [link.strip() for link in links_text if link.strip()] or None
    
# Student_edit form
class StudentEditForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['name', 'email', 'username', 'phone', 'id_number', 'profile_image','date_of_birth']

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if User.objects.exclude(pk=self.instance.pk).filter(email=email).exists():
            raise forms.ValidationError("Email already exists.")
        return email

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if User.objects.exclude(pk=self.instance.pk).filter(username=username).exists():
            raise forms.ValidationError("Username already taken.")
        return username

    def clean_phone(self):
        phone = self.cleaned_data.get('phone')
        if User.objects.exclude(pk=self.instance.pk).filter(phone=phone).exists():
            raise forms.ValidationError("Phone number already in use.")
        return phone

    def clean_id_number(self):
        id_number = self.cleaned_data.get('id_number')
        if User.objects.exclude(pk=self.instance.pk).filter(id_number=id_number).exists():
            raise forms.ValidationError("ID number already registered.")
        return id_number

    def clean_date_of_birth(self):
        dob = self.cleaned_data['date_of_birth']
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

        if age < 18 or age > 80:
            raise forms.ValidationError("Age must be between 18 and 80 years.")

        return dob
    

# Student_edit form
class MentorEditForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ['name', 'email', 'username', 'phone', 'id_number', 'profile_image','date_of_birth']

    def clean_email(self):
        email = self.cleaned_data.get('email')
        if User.objects.exclude(pk=self.instance.pk).filter(email=email).exists():
            raise forms.ValidationError("Email already exists.")
        return email

    def clean_username(self):
        username = self.cleaned_data.get('username')
        if User.objects.exclude(pk=self.instance.pk).filter(username=username).exists():
            raise forms.ValidationError("Username already taken.")
        return username

    def clean_phone(self):
        phone = self.cleaned_data.get('phone')
        if User.objects.exclude(pk=self.instance.pk).filter(phone=phone).exists():
            raise forms.ValidationError("Phone number already in use.")
        return phone

    def clean_id_number(self):
        id_number = self.cleaned_data.get('id_number')
        if User.objects.exclude(pk=self.instance.pk).filter(id_number=id_number).exists():
            raise forms.ValidationError("ID number already registered.")
        return id_number

    def clean_date_of_birth(self):
        dob = self.cleaned_data['date_of_birth']
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

        if age < 18 or age > 80:
            raise forms.ValidationError("Age must be between 18 and 80 years.")

        return dob

# ---------------------------------------------------------------------------
# Forced profile completion (Google sign-up and any incomplete account)
# ---------------------------------------------------------------------------
PROFILE_REQUIRED_FIELDS = ("name", "phone", "id_number", "date_of_birth", "gender")


def profile_is_complete(user):
    """True when every field we require before using the platform is filled."""
    return all(getattr(user, f, None) for f in PROFILE_REQUIRED_FIELDS)


class CompleteProfileForm(forms.ModelForm):
    """The optional photo is handled in the view so an existing image is never wiped."""

    class Meta:
        model = User
        fields = ["name", "username", "phone", "id_number", "date_of_birth", "gender"]
        widgets = {"date_of_birth": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for f in PROFILE_REQUIRED_FIELDS + ("username",):
            self.fields[f].required = True
        self.fields["gender"].choices = [("", "Select…")] + [c for c in User._meta.get_field("gender").choices]
        self.fields["date_of_birth"].input_formats = ["%Y-%m-%d"]

    def _unique(self, field, value, message):
        if User.objects.exclude(pk=self.instance.pk).filter(**{field: value}).exists():
            raise forms.ValidationError(message)
        return value

    def clean_name(self):
        name = " ".join((self.cleaned_data.get("name") or "").split())
        if len(name) < 3 or " " not in name:
            raise forms.ValidationError("Please enter your full name (first and last name).")
        return name

    def clean_username(self):
        username = (self.cleaned_data.get("username") or "").strip()
        return self._unique("username", username, "That username is already taken.")

    def clean_phone(self):
        raw = (self.cleaned_data.get("phone") or "").strip()
        digits = "".join(ch for ch in raw if ch.isdigit())
        if not 9 <= len(digits) <= 13:
            raise forms.ValidationError("Enter a valid phone number, e.g. 0712 345 678.")
        phone = ("+" if raw.startswith("+") else "") + digits
        return self._unique("phone", phone, "That phone number is already registered.")

    def clean_id_number(self):
        id_number = (self.cleaned_data.get("id_number") or "").strip()
        if not id_number.isdigit() or not 5 <= len(id_number) <= 12:
            raise forms.ValidationError("Enter your ID number using digits only.")
        return self._unique("id_number", id_number, "That ID number is already registered.")

    def clean_date_of_birth(self):
        dob = self.cleaned_data["date_of_birth"]
        today = date.today()
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
        if age < 16 or age > 90:
            raise forms.ValidationError("Please enter a valid date of birth.")
        return dob
