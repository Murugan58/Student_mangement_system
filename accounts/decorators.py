from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*allowed_roles):
    """Restrict a view to authenticated users having one of the specified roles."""
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def _wrapped(request, *args, **kwargs):
            user = request.user
            if user.is_superuser and 'admin' in allowed_roles:
                return view_func(request, *args, **kwargs)
            if user.role in allowed_roles:
                return view_func(request, *args, **kwargs)
            raise PermissionDenied('You do not have permission to access this page.')
        return _wrapped
    return decorator


def admin_required(view_func):
    return role_required('admin')(view_func)


def faculty_or_admin_required(view_func):
    return role_required('admin', 'faculty')(view_func)


def student_required(view_func):
    return role_required('student')(view_func)
