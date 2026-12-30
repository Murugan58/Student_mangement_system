import json

from django.contrib import messages
from django.contrib.auth import login as auth_login, logout as auth_logout, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import (
    PasswordResetCompleteView,
    PasswordResetConfirmView,
    PasswordResetDoneView,
    PasswordResetView,
)
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import (
    CustomLoginForm,
    ProfileUpdateForm,
    StyledPasswordChangeForm,
    StyledPasswordResetForm,
    StyledSetPasswordForm,
    UserUpdateForm,
)
from .models import ActivityLog


def get_client_ip(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def login_view(request):
    """Unified login view with Remember Me and role-based dashboard redirect."""
    if request.user.is_authenticated:
        return redirect(request.user.get_dashboard_url_name())

    form = CustomLoginForm(request, data=request.POST or None)

    if request.method == 'POST' and form.is_valid():
        user = form.get_user()
        auth_login(request, user)

        # Session persistence based on Remember Me checkbox
        if form.cleaned_data.get('remember_me'):
            request.session.set_expiry(60 * 60 * 24 * 14)  # 14 days
        else:
            request.session.set_expiry(0)  # Expire on browser close

        ActivityLog.objects.create(
            user=user,
            action='login',
            description=f"{user.display_name} signed in ({user.get_role_display()}).",
            target_model='User',
            ip_address=get_client_ip(request),
        )

        next_url = request.POST.get('next') or request.GET.get('next')
        if next_url and url_has_allowed_host_and_scheme(
            url=next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        ):
            return redirect(next_url)

        messages.success(request, f"Welcome back, {user.display_name}!")
        return redirect(user.get_dashboard_url_name())

    return render(request, 'accounts/login.html', {
        'form': form,
        'next': request.GET.get('next', ''),
    })


@login_required
@require_POST
def logout_view(request):
    user = request.user
    ActivityLog.objects.create(
        user=user,
        action='logout',
        description=f"{user.display_name} signed out.",
        target_model='User',
        ip_address=get_client_ip(request),
    )
    auth_logout(request)
    messages.info(request, 'You have been signed out safely.')
    return redirect('accounts:login')


@login_required
def profile_view(request):
    """View and update personal user profile and change password."""
    user = request.user
    profile = user.profile

    user_form = UserUpdateForm(instance=user)
    profile_form = ProfileUpdateForm(instance=profile)
    password_form = StyledPasswordChangeForm(user=user)

    if request.method == 'POST':
        form_type = request.POST.get('form_type', 'profile')
        if form_type == 'password':
            password_form = StyledPasswordChangeForm(user=user, data=request.POST)
            if password_form.is_valid():
                password_form.save()
                update_session_auth_hash(request, password_form.user)
                ActivityLog.objects.create(
                    user=user,
                    action='update',
                    description='Changed account password.',
                    target_model='User',
                    ip_address=get_client_ip(request),
                )
                messages.success(request, 'Your password has been updated successfully.')
                return redirect('accounts:profile')
        else:
            user_form = UserUpdateForm(request.POST, request.FILES, instance=user)
            profile_form = ProfileUpdateForm(request.POST, instance=profile)
            if user_form.is_valid() and profile_form.is_valid():
                saved_user = user_form.save()
                profile_form.save()
                # Sync avatar to Student/Faculty photo if uploaded
                if 'avatar' in request.FILES:
                    if hasattr(saved_user, 'student_profile'):
                        saved_user.student_profile.photo = saved_user.avatar
                        saved_user.student_profile.save(update_fields=['photo'])
                    elif hasattr(saved_user, 'faculty_profile'):
                        saved_user.faculty_profile.photo = saved_user.avatar
                        saved_user.faculty_profile.save(update_fields=['photo'])
                ActivityLog.objects.create(
                    user=user,
                    action='update',
                    description='Updated personal profile information.',
                    target_model='UserProfile',
                    ip_address=get_client_ip(request),
                )
                messages.success(request, 'Profile updated successfully.')
                return redirect('accounts:profile')

    return render(request, 'accounts/profile.html', {
        'user_form': user_form,
        'profile_form': profile_form,
        'password_form': password_form,
    })


@login_required
@require_POST
def toggle_theme(request):
    """Persist dark/light mode preference for the signed-in user."""
    try:
        data = json.loads(request.body.decode('utf-8')) if request.body else {}
        dark = bool(data.get('dark_mode', not request.user.dark_mode))
    except (ValueError, TypeError):
        dark = not request.user.dark_mode
    request.user.dark_mode = dark
    request.user.save(update_fields=['dark_mode'])
    return JsonResponse({'dark_mode': request.user.dark_mode})


class CustomPasswordResetView(PasswordResetView):
    template_name = 'accounts/password_reset.html'
    form_class = StyledPasswordResetForm
    email_template_name = 'accounts/password_reset_email.txt'
    subject_template_name = 'accounts/password_reset_subject.txt'
    success_url = reverse_lazy('accounts:password_reset_done')


class CustomPasswordResetDoneView(PasswordResetDoneView):
    template_name = 'accounts/password_reset_done.html'


class CustomPasswordResetConfirmView(PasswordResetConfirmView):
    template_name = 'accounts/password_reset_confirm.html'
    form_class = StyledSetPasswordForm
    success_url = reverse_lazy('accounts:password_reset_complete')


class CustomPasswordResetCompleteView(PasswordResetCompleteView):
    template_name = 'accounts/password_reset_complete.html'
