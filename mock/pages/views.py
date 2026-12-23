"""Pages that only show a template."""
from django.conf import settings
from django.shortcuts import redirect, render
from django.views.decorators.csrf import ensure_csrf_cookie


def landing(request):
    return render(request, 'pages/landing.html')


def about(request):
    return render(request, 'pages/about.html')


def blog(request):
    return render(request, 'pages/blog.html')


@ensure_csrf_cookie
def contact(request):
    return render(request, 'pages/contact.html')


def faq(request):
    return render(request, 'pages/faq.html')


def guide(request):
    return render(request, 'pages/guide.html')


def pricing(request):
    return render(request, 'pages/pricing.html', {'daily_limit': settings.DAILY_INTERVIEW_LIMIT})


def privacy(request):
    return render(request, 'pages/privacy.html')


def terms(request):
    return render(request, 'pages/terms.html')


def testimonials(request):
    """There are no real user reviews yet, so old links go to the home page."""
    return redirect('landing')
