from django.shortcuts import render, HttpResponse, redirect
from django.contrib.auth import login, authenticate
from django.contrib.auth.forms import UserCreationForm
from .models import User
from .forms import SignupForm

# Create your views here.
# endpoints: login/, signup/, home/ (contains user profile), settings/, logout/

def signup(request):
    if request.method == "POST":
        form = SignupForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("/")
    else:
        form = SignupForm()

    return render(request, "accounts/signup.html", {"form": form})

def home(response):
    return render(response, "accounts/home.html", {})
