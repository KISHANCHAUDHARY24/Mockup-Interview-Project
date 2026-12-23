from django.urls import path

from .views import google, login, password_reset, profile

urlpatterns = [
    path('signup/', login.signup_view, name='signup'),
    path('login/', login.login_view, name='login'),
    path('logout/', login.logout_view, name='logout'),
    path('validate-email/', login.validate_email, name='validate_email'),
    path('accounts/google/', google.google_login, name='google_login'),
    path('accounts/google/callback/', google.google_callback, name='google_callback'),
    path('forgot-password/', password_reset.ForgotPasswordView.as_view(), name='password_reset'),
    path('forgot-password/sent/', password_reset.ForgotPasswordDoneView.as_view(), name='password_reset_done'),
    path('reset-password/<uidb64>/<token>/', password_reset.NewPasswordView.as_view(), name='password_reset_confirm'),
    path('profile/', profile.profile_view, name='profile'),
    path('profile/photo/', profile.profile_photo, name='profile_photo'),
    path('profile/delete/', profile.delete_account, name='delete_account'),
    path('profile/settings/', profile.settings_view, name='settings'),
]
