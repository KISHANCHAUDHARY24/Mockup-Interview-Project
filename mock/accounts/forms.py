import re

# for email domain validation
import dns.resolver
from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError


def check_password_rules(password):
    """Our own rules, used at signup and when resetting a password."""
    if len(password) < 8:
        raise ValidationError("Password must be at least 8 characters long.")
    if not re.search(r'[A-Z]', password):
        raise ValidationError("Password must contain at least one uppercase letter.")
    if not re.search(r'[0-9]', password):
        raise ValidationError("Password must contain at least one number.")
    if not re.search(r'[^A-Za-z0-9]', password):
        raise ValidationError("Password must contain at least one special character.")


class SignupForm(forms.Form):
    full_name = forms.CharField(
        max_length=255,
        required=True,
        widget=forms.TextInput(attrs={
            'placeholder': 'John Doe',
            'autocomplete': 'name',
            'class': 'input-with-icon',
        }),
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'placeholder': 'you@example.com',
            'autocomplete': 'email',
            'class': 'input-with-icon',
        })
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={
            'placeholder': '••••••••',
            'autocomplete': 'new-password',
            'class': 'input-with-icon'
        }),
        required=True
    )
    agree_to_terms = forms.BooleanField(
        required=True,
        error_messages={'required': 'You must agree to the Terms of Service and Privacy Policy.'}
    )

    def clean_full_name(self):
        full_name = self.cleaned_data.get('full_name').strip()
        if len(full_name) < 2:
            raise ValidationError("Full name must be at least 2 characters.")
        return full_name

    def clean_email(self):
        email = self.cleaned_data.get('email').strip()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("This email has already been used. Please use a different email or log in.")
        try:
            domain = email.split('@')[1]
            dns.resolver.resolve(domain, 'MX')
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers):
            raise ValidationError("This email domain does not exist. Please use a valid email address.") from None
        except Exception:
            raise ValidationError("Unable to verify email domain. Please try again later.") from None
        return email

    def clean_password(self):
        password = self.cleaned_data.get('password')
        check_password_rules(password)
        # Also run Django's AUTH_PASSWORD_VALIDATORS (common passwords, similarity to email/name, ...)
        password_validation.validate_password(
            password,
            User(username=self.cleaned_data.get('email', ''), email=self.cleaned_data.get('email', ''),
                 first_name=self.cleaned_data.get('full_name', '')),
        )
        return password
    

class LoginForm(forms.Form):
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={'placeholder': 'you@example.com', 'class': 'input-with-icon',
                                       'autocomplete': 'username'})
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={'placeholder': '••••••••', 'class': 'input-with-icon',
                                          'autocomplete': 'current-password'})
    )
    remember_me = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput()
    )

    def clean_email(self):
        # No "email does not exist" check here: the login view answers with one generic
        # message so attackers can't find out which emails are registered.
        return self.cleaned_data.get('email').strip()


class ForgotPasswordForm(PasswordResetForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['email'].widget.attrs.update({'placeholder': 'you@example.com', 'class': 'input-with-icon'})

    def get_users(self, email):
        # Unlike Django, include accounts without a password, so Google users can set one.
        return User.objects.filter(email__iexact=email, is_active=True)


class NewPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.update({'placeholder': '••••••••', 'class': 'input-with-icon'})

    def clean_new_password1(self):
        password = self.cleaned_data['new_password1']
        check_password_rules(password)
        return password
