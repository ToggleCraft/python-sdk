"""Basic usage example for ToggleCraft Python SDK."""

from togglecraft import ToggleCraftClient

# Initialize client
client = ToggleCraftClient(
    sdk_key='your-sdk-key-here',
    debug=True  # Enable debug logging
)

# Connect and wait for flags to be ready
print("Connecting to ToggleCraft...")
client.connect()
client.wait_for_ready()
print("Client is ready!")

# Define evaluation context
context = {
    'user': {
        'id': 'user-123',
        'email': 'user@example.com',
        'plan': 'premium'
    }
}

# Evaluate boolean flag
if client.is_enabled('dark-mode', context):
    print("Dark mode is ENABLED")
else:
    print("Dark mode is DISABLED")

# Evaluate multivariate flag
checkout_variant = client.get_variant('checkout-flow', context, default='standard')
print(f"Checkout variant: {checkout_variant}")

if checkout_variant == 'one-page':
    print("Using one-page checkout")
elif checkout_variant == 'multi-step':
    print("Using multi-step checkout")
else:
    print("Using standard checkout")

# Evaluate percentage rollout
if client.is_in_percentage('new-algorithm', context):
    print("User is in the NEW algorithm rollout")
else:
    print("User is in the OLD algorithm")

# Get current percentage
percentage = client.get_percentage('new-algorithm')
print(f"New algorithm rollout is at {percentage}%")

# List all flags
all_flags = client.get_all_flag_keys()
print(f"\nTotal flags: {len(all_flags)}")
print(f"Flags: {', '.join(all_flags)}")

# Get flag metadata
metadata = client.get_flag_metadata('dark-mode')
if metadata:
    print(f"\nDark mode metadata: {metadata}")

# Listen for events
def on_flags_updated(flags):
    print(f"\nFlags updated! Now have {len(flags)} flags")

def on_disconnected():
    print("\nDisconnected from server - using cached flags")

def on_error(error):
    print(f"\nError occurred: {error}")

client.on('flags_updated', on_flags_updated)
client.on('disconnected', on_disconnected)
client.on('error', on_error)

print("\nListening for flag updates... (press Ctrl+C to exit)")

try:
    import time
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    print("\nShutting down...")
    client.destroy()
    print("Client destroyed. Goodbye!")
