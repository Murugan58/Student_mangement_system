"""URL configuration for sms_project."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = 'EduPulse SMS Administration'
admin.site.site_title = 'EduPulse Admin Portal'
admin.site.index_title = 'Student Management System Control Panel'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/', include('accounts.urls', namespace='accounts')),
    path('', include('academics.urls', namespace='academics')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATICFILES_DIRS[0])

handler403 = 'academics.views.error_403'
handler404 = 'academics.views.error_404'
handler500 = 'academics.views.error_500'
