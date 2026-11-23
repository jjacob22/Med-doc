from django.shortcuts import render, HttpResponse, redirect
from django.contrib.auth import login, authenticate
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.decorators import login_required
from .models import User
from .forms import SignupForm

# Create your views here.
# endpoints: login/, signup/, home/ (contains user profile), settings/, logout/

def signup(request):
    """Signup View with custom sign up form"""
    if request.method == "POST":
        form = SignupForm(request.POST)
        if form.is_valid():
            # auto login user after signing up
            login(request, form.save())
            return redirect("/")
    else:
        form = SignupForm()

    return render(request, "accounts/signup.html", {"form": form})

@login_required
def settings(request):
    return render(request, "accounts/settings.html", {})

@login_required
def home(request):
    return render(request, "accounts/home.html", {})

@login_required
def patientHome(request):
    pass

@login_required
def providerHome(request):
    pass
