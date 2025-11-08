"""Flask integration example for ToggleCraft Python SDK."""

import os
from flask import Flask, g, request, jsonify, render_template
from togglecraft import ToggleCraftClient

app = Flask(__name__)

# Initialize ToggleCraft client
togglecraft_client = ToggleCraftClient(
    sdk_key=os.environ.get('TOGGLECRAFT_SDK_KEY', 'your-sdk-key'),
    enable_cache=True,
    cache_adapter='memory',
    debug=app.config.get('DEBUG', False)
)

# Connect on app startup
togglecraft_client.connect()
togglecraft_client.wait_for_ready()

# Clean up on shutdown
@app.teardown_appcontext
def shutdown_togglecraft(exception=None):
    """Clean up ToggleCraft client on app shutdown."""
    if hasattr(g, 'togglecraft'):
        # Client is shared, don't destroy it
        pass

@app.before_request
def before_request():
    """Make ToggleCraft client available in request context."""
    g.togglecraft = togglecraft_client

    # Helper function for easy flag checking
    def is_feature_enabled(flag_key, default=False):
        context = {}
        # Add user context if available (depends on your auth setup)
        # if current_user.is_authenticated:
        #     context['user'] = {
        #         'id': str(current_user.id),
        #         'email': current_user.email
        #     }
        return g.togglecraft.is_enabled(flag_key, context, default)

    g.is_feature_enabled = is_feature_enabled

@app.route('/')
def index():
    """Home page with feature flag checks."""
    context = {
        'user': {
            # Replace with actual user from session/auth
            'id': 'demo-user-123'
        }
    }

    # Check various features
    features = {
        'dark_mode': g.togglecraft.is_enabled('dark-mode', context),
        'new_ui': g.togglecraft.is_enabled('new-ui', context),
        'beta_access': g.togglecraft.is_in_percentage('beta-features', context),
    }

    return render_template('index.html', features=features)

@app.route('/dashboard')
def dashboard():
    """Dashboard with conditional rendering based on feature flags."""
    context = {'user': {'id': 'demo-user-123'}}

    if g.togglecraft.is_enabled('premium-dashboard', context):
        return render_template('dashboard_premium.html')
    else:
        return render_template('dashboard_standard.html')

@app.route('/api/features')
def api_features():
    """API endpoint to get all feature flags for current user."""
    context = {
        'user': {
            'id': request.args.get('user_id', 'anonymous')
        }
    }

    # Get all flags
    all_flags = g.togglecraft.get_all_flag_keys()

    features = {}
    for flag_key in all_flags:
        metadata = g.togglecraft.get_flag_metadata(flag_key)
        if metadata:
            flag_type = metadata.get('type')

            if flag_type == 'boolean':
                features[flag_key] = g.togglecraft.is_enabled(flag_key, context)
            elif flag_type == 'multivariate':
                features[flag_key] = g.togglecraft.get_variant(flag_key, context)
            elif flag_type == 'percentage':
                features[flag_key] = g.togglecraft.is_in_percentage(flag_key, context)

    return jsonify(features)

@app.route('/api/togglecraft/status')
def togglecraft_status():
    """API endpoint to check ToggleCraft connection status."""
    return jsonify({
        'connected': g.togglecraft.is_connected(),
        'ready': g.togglecraft.is_ready(),
        'flags_count': len(g.togglecraft.get_all_flag_keys())
    })

# Template context processor to make feature flags available in all templates
@app.context_processor
def inject_features():
    """Inject feature flag checker into all templates."""
    def check_feature(flag_key, default=False):
        context = {'user': {'id': 'demo-user-123'}}  # Replace with actual user
        return g.togglecraft.is_enabled(flag_key, context, default)

    return dict(feature_enabled=check_feature)

# Example: Using feature flags in route logic
@app.route('/checkout')
def checkout():
    """Checkout page with A/B testing."""
    context = {'user': {'id': 'demo-user-123'}}

    # Get checkout flow variant
    variant = g.togglecraft.get_variant('checkout-flow', context, default='standard')

    if variant == 'one-page':
        return render_template('checkout_onepage.html')
    elif variant == 'multi-step':
        return render_template('checkout_multistep.html')
    else:
        return render_template('checkout_standard.html')

# Example: Feature flag decorator
from functools import wraps

def require_feature(flag_key):
    """Decorator to require a feature flag to be enabled."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            context = {'user': {'id': 'demo-user-123'}}  # Replace with actual user

            if not g.togglecraft.is_enabled(flag_key, context):
                return jsonify({'error': 'Feature not available'}), 403

            return f(*args, **kwargs)
        return decorated_function
    return decorator

@app.route('/beta-feature')
@require_feature('beta-features')
def beta_feature():
    """Route that requires beta-features flag to be enabled."""
    return jsonify({'message': 'Welcome to beta features!'})

if __name__ == '__main__':
    print("Starting Flask app with ToggleCraft integration...")
    print(f"ToggleCraft connected: {togglecraft_client.is_connected()}")
    print(f"ToggleCraft ready: {togglecraft_client.is_ready()}")
    print(f"Flags loaded: {len(togglecraft_client.get_all_flag_keys())}")

    app.run(debug=True)
