from .services import get_unread_notification_count, get_user_notifications


def global_ui_context(request):
    """Inject unread notification count and recent notifications into all templates."""
    if not request.user.is_authenticated:
        return {}
    recent = get_user_notifications(request.user, limit=5)
    unread_count = get_unread_notification_count(request.user)
    return {
        'nav_notifications': recent,
        'unread_notifications_count': unread_count,
    }
