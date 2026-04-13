# Multiple Android Packages Implementation

## Changes Made

### 1. **proxy/settings.py** - Updated Package Configuration
Changed from single package to multiple packages support:

```python
# OLD (single package):
ANDROID_PACKAGE_NAME = os.getenv("ANDROID_PACKAGE_NAME", "")

# NEW (multiple packages):
ANDROID_PACKAGE_NAMES = [
    pkg.strip() for pkg in os.getenv("ANDROID_PACKAGE_NAMES", "").split(",") if pkg.strip()
]
# Fallback to single ANDROID_PACKAGE_NAME for backward compatibility
if not ANDROID_PACKAGE_NAMES:
    single_package = os.getenv("ANDROID_PACKAGE_NAME", "").strip()
    if single_package:
        ANDROID_PACKAGE_NAMES = [single_package]
```

**Features:**
- Supports comma-separated list in `ANDROID_PACKAGE_NAMES` env variable
- Backward compatible with old `ANDROID_PACKAGE_NAME` variable
- Automatically strips whitespace from package names
- Removes empty strings

### 2. **core/services/integrity.py** - Updated Verification Logic
Enhanced to try verification against ALL allowed packages:

```python
allowed_packages = getattr(settings, "ANDROID_PACKAGE_NAMES", [])
if not allowed_packages:
    raise RuntimeError(
        "No Android packages configured. Set ANDROID_PACKAGE_NAMES or ANDROID_PACKAGE_NAME env variable."
    )

# Try verification against each allowed package
for package_name in allowed_packages:
    url = INTEGRITY_API_URL.format(package_name)
    try:
        resp = await client.post(...)
        # If successful, return immediately
        return payload
    except httpx.HTTPError as e:
        # Continue to next package
        continue

# If no package succeeded, raise error with all attempted packages
```

## Environment Variable Configuration

### Option 1: Multiple Packages (Recommended for flexibility)
```bash
# Comma-separated package names
export ANDROID_PACKAGE_NAMES="com.example.app,com.example.app.beta,com.example.app.staging"
```

### Option 2: Single Package (Backward compatible)
```bash
# Old format still works
export ANDROID_PACKAGE_NAME="com.example.app"
```

### Example .env file
```
ANDROID_PACKAGE_NAMES=com.mycompany.app,com.mycompany.app.beta,com.mycompany.app.staging
GOOGLE_SERVICE_ACCOUNT_JSON=/path/to/service-account.json
OPENROUTER_API_KEY=sk-xxx
DEBUG=false
```

## Security Architecture

### ❓ Why Not Pass Package Name in Headers?

**Passing package name in client headers would be a SECURITY VULNERABILITY:**

1. **Headers are Client-Controlled**: Any client can modify headers
2. **Package Spoofing**: Attacker could claim to be from any package
3. **Bypass Verification**: Defeats the entire purpose of integrity checks

### ✅ Why Environment Variable is Better

1. **Server-Side Configuration**: Only admins set the allowed packages
2. **Immutable at Runtime**: Cannot be changed by client requests
3. **Defense in Depth**: Combined with Google Play Integrity verification
4. **Clear Audit Trail**: Deployment config is version-controlled

### 🔐 Security Flow

```
Client Request
    ↓
Integrity Token (Contains: package_name, nonce, device_id)
    ↓
Server receives token
    ↓
Server validates against ALL ALLOWED PACKAGES (from env)
    ↓
Google API verifies:
   - Package name matches the one in the token
   - Device integrity is good
   - Nonce is fresh
    ↓
Token is valid only if:
   1. Google API confirms the token came from the package
   2. AND that package is in our allowed list (env)
```

## How It Works

### Verification Process

1. Client sends `integrity_token` + `nonce` in request body
2. Server attempts to verify the token against each allowed package
3. For each package:
   - Calls Google Play Integrity API with package name
   - Google verifies the token belongs to that package
   - Checks device integrity status
4. **First successful match wins** - token is verified
5. If none succeed, returns detailed error

### Example Scenarios

**Scenario 1: Token from Production App**
```
Token contains: com.example.app, device_id=XYZ, nonce=ABC
Allowed packages: [com.example.app, com.example.app.beta, com.example.app.staging]

Verification:
  ✅ Try com.example.app → Google confirms match → SUCCESS
  (No need to try other packages)
```

**Scenario 2: Token from Beta App**
```
Token contains: com.example.app.beta, device_id=XYZ, nonce=ABC
Allowed packages: [com.example.app, com.example.app.beta, com.example.app.staging]

Verification:
  ❌ Try com.example.app → Google says wrong package
  ✅ Try com.example.app.beta → Google confirms match → SUCCESS
```

**Scenario 3: Token from Unauthorized App (BLOCKED)**
```
Token contains: com.evil.fake, device_id=XYZ, nonce=ABC
Allowed packages: [com.example.app, com.example.app.beta, com.example.app.staging]

Verification:
  ❌ Try com.example.app → Failed
  ❌ Try com.example.app.beta → Failed
  ❌ Try com.example.app.staging → Failed
  🚫 IntegrityError raised → Request rejected (403)
```

## Benefits

✅ **Multiple Package Support**: Handle production, staging, beta versions simultaneously
✅ **Backward Compatible**: Old `ANDROID_PACKAGE_NAME` still works
✅ **Flexible**: Add/remove packages by changing env variable
✅ **Secure**: Package list controlled by server admin only
✅ **Clear Errors**: Logs which packages were attempted
✅ **Efficient**: Stops verification on first success

## Testing

```python
# Test with multiple packages
os.environ['ANDROID_PACKAGE_NAMES'] = "com.app1,com.app2,com.app3"

# Test backward compatibility
os.environ['ANDROID_PACKAGE_NAME'] = "com.oldapp"
os.environ.pop('ANDROID_PACKAGE_NAMES', None)

# Token from com.app2 should succeed
token = get_token_for_package("com.app2")
result = await verify_integrity(token, nonce, client)
# ✅ Should return payload
```

## Migration Guide

### If You Currently Use `ANDROID_PACKAGE_NAME`
No changes needed! The system automatically falls back to it.

### If You Want Multiple Packages
1. Update your `.env` or deployment config:
   ```bash
   # OLD
   ANDROID_PACKAGE_NAME=com.example.app
   
   # NEW
   ANDROID_PACKAGE_NAMES=com.example.app,com.example.app.beta,com.example.app.staging
   ```
2. Restart the application
3. Done! No code changes needed on your side

