# Security Policy

## Supported Versions

We release patches for security vulnerabilities. Which versions are eligible for receiving such patches depends on the CVSS v3.0 Rating:

| Version | Supported          |
| ------- | ------------------ |
| 1.0.x   | :white_check_mark: |
| < 1.0   | :x:                |

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

Instead, please report them via email to: **security@togglecraft.io**

You should receive a response within 48 hours. If for some reason you do not, please follow up via email to ensure we received your original message.

Please include the following information in your report:

- Type of issue (e.g., buffer overflow, SQL injection, cross-site scripting, etc.)
- Full paths of source file(s) related to the manifestation of the issue
- The location of the affected source code (tag/branch/commit or direct URL)
- Any special configuration required to reproduce the issue
- Step-by-step instructions to reproduce the issue
- Proof-of-concept or exploit code (if possible)
- Impact of the issue, including how an attacker might exploit the issue

This information will help us triage your report more quickly.

## Preferred Languages

We prefer all communications to be in English.

## Security Best Practices

### SDK Key Protection

- **Never commit SDK keys** to version control
- Store SDK keys in environment variables
- Use different SDK keys for different environments (development, staging, production)
- Rotate SDK keys if compromised

```python
# ✅ Good - Using environment variables
import os
from togglecraft import ToggleCraftClient

client = ToggleCraftClient(sdk_key=os.environ['TOGGLECRAFT_SDK_KEY'])

# ❌ Bad - Hardcoding SDK keys
client = ToggleCraftClient(sdk_key='sdk-123-hardcoded')  # Don't do this!
```

### Context Data

- **Don't include sensitive data** in evaluation context
- Sanitize user input before including in context
- Be mindful of PII (Personally Identifiable Information)

```python
# ✅ Good - Only necessary data
context = {
    'user': {
        'id': 'user-123',  # Safe identifier
        'plan': 'premium'   # Non-sensitive attribute
    }
}

# ❌ Bad - Including sensitive data
context = {
    'user': {
        'password': 'secret123',  # Don't include passwords!
        'ssn': '123-45-6789',     # Don't include PII!
        'credit_card': '1234-5678-9012-3456'  # Don't include payment info!
    }
}
```

### Network Security

- Use HTTPS endpoints only (default in SDK)
- Verify SSL certificates in production
- Implement proper firewall rules

### Dependencies

- Keep the SDK updated to the latest version
- Regularly update dependencies (`requests`, `sseclient-py`)
- Use `pip-audit` to scan for vulnerabilities

```bash
# Check for vulnerabilities
pip install pip-audit
pip-audit
```

### Thread Safety

- The SDK is thread-safe by design
- Don't modify internal state directly
- Use the provided API methods only

### Caching

- Use Redis cache in production for better security
- Implement proper Redis authentication
- Use TLS for Redis connections in production

```python
# ✅ Good - Secure Redis configuration
import redis
from togglecraft import ToggleCraftClient

redis_client = redis.Redis(
    host='localhost',
    port=6379,
    password=os.environ['REDIS_PASSWORD'],
    ssl=True,
    ssl_cert_reqs='required'
)

client = ToggleCraftClient(
    sdk_key=os.environ['TOGGLECRAFT_SDK_KEY'],
    cache_adapter='redis',
    redis_client=redis_client
)
```

### Error Handling

- Always handle exceptions gracefully
- Don't expose stack traces to end users
- Log errors securely (avoid logging sensitive data)

```python
# ✅ Good - Proper error handling
try:
    client.connect()
except Exception as e:
    logger.error(f"ToggleCraft connection failed: {type(e).__name__}")
    # Use defaults or fallback behavior
```

## Disclosure Policy

When we receive a security bug report, we will:

1. Confirm the problem and determine the affected versions
2. Audit code to find any similar problems
3. Prepare fixes for all supported versions
4. Release new security patch versions as quickly as possible

## Comments on this Policy

If you have suggestions on how this process could be improved, please submit a pull request or open an issue to discuss.

## Security Updates

Subscribe to our GitHub releases to get notified of security updates:
https://github.com/togglecraft/python-sdk/releases

## Attribution

We would like to publicly thank the following people for responsibly disclosing security issues to us:

- (None yet - be the first!)

## Learn More

- [OWASP Top Ten](https://owasp.org/www-project-top-ten/)
- [Python Security Best Practices](https://python.readthedocs.io/en/stable/library/security_warnings.html)
- [Secure Coding Guidelines](https://wiki.sei.cmu.edu/confluence/display/seccode/SEI+CERT+Coding+Standards)
