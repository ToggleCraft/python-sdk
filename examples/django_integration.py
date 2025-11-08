"""Django integration example for ToggleCraft Python SDK."""

# ========================================
# settings.py
# ========================================

import os
from togglecraft import ToggleCraftClient

# Initialize ToggleCraft client
TOGGLECRAFT_CLIENT = ToggleCraftClient(
    sdk_key=os.environ.get('TOGGLECRAFT_SDK_KEY'),
    enable_cache=True,
    cache_adapter='memory',
    debug=os.environ.get('DEBUG', False)
)

# Connect on Django startup
TOGGLECRAFT_CLIENT.connect()

# ========================================
# apps.py (Optional: using AppConfig)
# ========================================

from django.apps import AppConfig
from django.conf import settings

class MyAppConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'myapp'

    def ready(self):
        """Ensure ToggleCraft is connected on app ready."""
        # Client is already connected in settings.py
        # But you can add event listeners here
        client = settings.TOGGLECRAFT_CLIENT

        def on_flags_updated(flags):
            print(f'[ToggleCraft] Flags updated: {len(flags)} flags loaded')

        client.on('flags_updated', on_flags_updated)

# ========================================
# views.py
# ========================================

from django.shortcuts import render
from django.conf import settings
from django.http import JsonResponse

def dashboard_view(request):
    """Example dashboard view with feature flags."""
    client = settings.TOGGLECRAFT_CLIENT

    # Build evaluation context from request
    context = {
        'user': {
            'id': str(request.user.id) if request.user.is_authenticated else None,
            'email': request.user.email if request.user.is_authenticated else None,
        },
        'request': {
            'ip': request.META.get('REMOTE_ADDR'),
        }
    }

    # Check if premium dashboard is enabled
    if client.is_enabled('premium-dashboard', context):
        return render(request, 'dashboard/premium.html')
    else:
        return render(request, 'dashboard/standard.html')

def feature_check_api(request):
    """API endpoint to check feature flags."""
    client = settings.TOGGLECRAFT_CLIENT

    context = {
        'user': {
            'id': str(request.user.id) if request.user.is_authenticated else None,
        }
    }

    features = {
        'darkMode': client.is_enabled('dark-mode', context),
        'newCheckout': client.is_enabled('new-checkout', context),
        'betaFeatures': client.is_in_percentage('beta-features', context),
    }

    return JsonResponse(features)

# ========================================
# middleware.py (Optional)
# ========================================

from django.conf import settings

class ToggleCraftMiddleware:
    """Middleware to add ToggleCraft client to request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Add ToggleCraft client to request
        request.togglecraft = settings.TOGGLECRAFT_CLIENT

        # Add helper method for easy flag checking
        request.is_feature_enabled = lambda flag_key, default=False: (
            request.togglecraft.is_enabled(
                flag_key,
                {'user': {'id': str(request.user.id)}} if request.user.is_authenticated else {},
                default
            )
        )

        response = self.get_response(request)
        return response

# ========================================
# template_tags.py (Optional: Template Tags)
# ========================================

from django import template
from django.conf import settings

register = template.Library()

@register.simple_tag(takes_context=True)
def feature_enabled(context, flag_key, default=False):
    """Template tag to check if feature is enabled."""
    request = context.get('request')
    client = settings.TOGGLECRAFT_CLIENT

    eval_context = {}
    if request and request.user.is_authenticated:
        eval_context = {
            'user': {
                'id': str(request.user.id),
                'email': request.user.email,
            }
        }

    return client.is_enabled(flag_key, eval_context, default)

# Usage in template:
# {% load togglecraft_tags %}
# {% feature_enabled 'dark-mode' as dark_mode_enabled %}
# {% if dark_mode_enabled %}
#   <div class="dark-theme">...</div>
# {% endif %}

# ========================================
# management/commands/togglecraft_status.py
# ========================================

from django.core.management.base import BaseCommand
from django.conf import settings

class Command(BaseCommand):
    help = 'Show ToggleCraft connection status'

    def handle(self, *args, **options):
        client = settings.TOGGLECRAFT_CLIENT

        self.stdout.write(self.style.SUCCESS('ToggleCraft Status:'))
        self.stdout.write(f'  Connected: {client.is_connected()}')
        self.stdout.write(f'  Ready: {client.is_ready()}')

        flags = client.get_all_flag_keys()
        self.stdout.write(f'  Flags loaded: {len(flags)}')

        if flags:
            self.stdout.write('\n  Available flags:')
            for flag_key in sorted(flags):
                metadata = client.get_flag_metadata(flag_key)
                flag_type = metadata.get('type', 'unknown') if metadata else 'unknown'
                self.stdout.write(f'    - {flag_key} ({flag_type})')
