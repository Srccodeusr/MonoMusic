"""Crypto + password engine + TOTP. No secrets are ever hard-coded."""
import base64, hashlib, hmac, math, os, re, secrets, struct, time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class Keys:
    """One 64-hex-char (256-bit) master key -> independent sub-keys via HMAC."""
    def __init__(self, master_hex: str):
        if not re.fullmatch(r"[0-9a-fA-F]{64}", master_hex or ""):
            raise RuntimeError("APP_MASTER_KEY must be exactly 64 hex characters (256 bits)")
        m = bytes.fromhex(master_hex)
        d = lambda label: hmac.new(m, label.encode(), hashlib.sha256).digest()
        self.enc, self.idx, self.pepper, self.sign = d("enc/v1"), d("blind-index/v1"), d("pepper/v1"), d("sign/v1")

    # AES-256-GCM field encryption. AAD binds ciphertext to its table/column/row (no swapping rows)
    def encrypt(self, text: str, aad: str) -> bytes:
        nonce = os.urandom(12)
        return b"\x01" + nonce + AESGCM(self.enc).encrypt(nonce, text.encode(), aad.encode())

    def decrypt(self, blob: bytes, aad: str) -> str:
        if not blob or blob[:1] != b"\x01":
            raise ValueError("bad ciphertext")
        return AESGCM(self.enc).decrypt(blob[1:13], blob[13:], aad.encode()).decode()

    def blind_index(self, value: str) -> str:
        """Keyed deterministic hash: lets us look up an encrypted email without storing it in clear."""
        return hmac.new(self.idx, value.strip().lower().encode(), hashlib.sha256).hexdigest()

    def sign_token(self, payload: str, ttl: int) -> str:
        exp = str(int(time.time()) + ttl)
        sig = hmac.new(self.sign, f"{payload}.{exp}".encode(), hashlib.sha256).hexdigest()[:32]
        return f"{payload}.{exp}.{sig}"

    def verify_token(self, tok: str):
        try:
            payload, exp, sig = tok.rsplit(".", 2)
            good = hmac.new(self.sign, f"{payload}.{exp}".encode(), hashlib.sha256).hexdigest()[:32]
            if hmac.compare_digest(sig, good) and int(exp) > time.time():
                return payload
        except Exception:
            pass
        return None


# ---------------- passwords (scrypt + server-side pepper) ----------------
_N, _R, _P = 2 ** 15, 8, 1
_MAXMEM = 128 * 1024 * 1024

def _pre(pw: str, keys: Keys) -> bytes:
    return hmac.new(keys.pepper, pw.encode(), hashlib.sha256).digest()

def hash_password(pw: str, keys: Keys) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(_pre(pw, keys), salt=salt, n=_N, r=_R, p=_P, maxmem=_MAXMEM, dklen=32)
    return f"s1${_N.bit_length()-1}${_R}${_P}${base64.b64encode(salt).decode()}${base64.b64encode(h).decode()}"

def verify_password(pw: str, stored: str, keys: Keys) -> bool:
    try:
        _, ln, r, p, salt, h = stored.split("$")
        got = hashlib.scrypt(_pre(pw, keys), salt=base64.b64decode(salt), n=2 ** int(ln), r=int(r), p=int(p),
                             maxmem=_MAXMEM, dklen=32)
        return hmac.compare_digest(got, base64.b64decode(h))
    except Exception:
        return False

def needs_rehash(stored: str) -> bool:
    return not stored.startswith(f"s1${_N.bit_length()-1}${_R}${_P}$")

_COMMON = set("""password password1 password123 123456 12345678 123456789 1234567890 qwerty qwerty123 qwertyuiop
iloveyou admin admin123 letmein welcome welcome1 monkey dragon football baseball abc123 111111 000000 passw0rd
changeme secret princess sunshine master login starwars whatever trustno1 zaq12wsx 1q2w3e4r 1qaz2wsx""".split())
_WALKS = ["qwertyuiop", "asdfghjkl", "zxcvbnm", "0123456789", "abcdefghijklmnopqrstuvwxyz"]

def entropy_bits(pw: str) -> float:
    pool = (26 if re.search("[a-z]", pw) else 0) + (26 if re.search("[A-Z]", pw) else 0) + \
           (10 if re.search(r"\d", pw) else 0) + (33 if re.search(r"[^A-Za-z0-9]", pw) else 0)
    bits = len(set(pw)) * math.log2(max(pool, 2)) * 0.8 + (len(pw) - len(set(pw))) * 0.5
    low = pw.lower()
    for w in _WALKS:
        for i in range(len(w) - 3):
            if w[i:i + 4] in low or w[i:i + 4][::-1] in low:
                bits -= 6
    return max(bits, 0)

def password_errors(pw: str, email: str = "", name: str = "") -> list:
    e = []
    if len(pw) < 10: e.append("Use at least 10 characters.")
    if len(pw) > 128: e.append("Use at most 128 characters.")
    low = pw.lower()
    if low in _COMMON or re.sub(r"\d+$", "", low) in _COMMON: e.append("That password is too common.")
    if re.search(r"(.)\1{3,}", pw): e.append("Avoid long runs of the same character.")
    local = email.split("@")[0].lower()
    if (len(local) >= 4 and local in low) or (len(name) >= 4 and name.lower() in low):
        e.append("Don't include your name or email in the password.")
    if not e and entropy_bits(pw) < 40: e.append("That password is too predictable. Mix in more unrelated words or characters.")
    return e

def pwned(pw: str) -> bool:
    """Have I Been Pwned range API (k-anonymity: only 5 hash chars leave the server). Fails open."""
    try:
        import requests
        sha = hashlib.sha1(pw.encode()).hexdigest().upper()
        r = requests.get(f"https://api.pwnedpasswords.com/range/{sha[:5]}", timeout=3, headers={"Add-Padding": "true"})
        return any(l.split(":")[0] == sha[5:] and int(l.split(":")[1]) > 0 for l in r.text.splitlines())
    except Exception:
        return False


# ---------------- tokens / TOTP ----------------
def new_token(n: int = 32) -> str: return secrets.token_urlsafe(n)
def hash_token(t: str) -> str: return hashlib.sha256(t.encode()).hexdigest()
def new_id() -> str: return secrets.token_hex(16)          # 128-bit random ids: not guessable/enumerable

def totp_secret() -> str: return base64.b32encode(os.urandom(20)).decode().rstrip("=")

def totp_at(secret: str, t: float) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    h = hmac.new(key, struct.pack(">Q", int(t // 30)), hashlib.sha1).digest()
    o = h[-1] & 15
    return f"{(struct.unpack('>I', h[o:o+4])[0] & 0x7fffffff) % 10**6:06d}"

def totp_ok(secret: str, code: str) -> bool:
    code = (code or "").strip()
    return code.isdigit() and any(hmac.compare_digest(totp_at(secret, time.time() + d * 30), code) for d in (-1, 0, 1))
