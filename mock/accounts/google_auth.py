"""Sign in with Google: the OpenID Connect authorization-code flow, with state, nonce and PKCE."""
import base64
import functools
import hashlib
import secrets
from urllib.parse import urlencode

import requests
from django.conf import settings
from google.auth.transport.requests import Request
from google.oauth2 import id_token

AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
TIMEOUT_SECONDS = 10


class GoogleSignInError(Exception):
    """Google's answer could not be trusted or used."""


def is_configured():
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def new_flow():
    """One-time secrets for one sign-in attempt; kept in the session until Google sends the user back."""
    return {'state': secrets.token_urlsafe(32), 'nonce': secrets.token_urlsafe(32),
            'verifier': secrets.token_urlsafe(64)}


def authorization_url(flow, redirect_uri):
    digest = hashlib.sha256(flow['verifier'].encode()).digest()
    return f'{AUTH_URL}?' + urlencode({
        'client_id': settings.GOOGLE_CLIENT_ID,
        'redirect_uri': redirect_uri,
        'response_type': 'code',
        'scope': 'openid email profile',
        'state': flow['state'],
        'nonce': flow['nonce'],
        'code_challenge': base64.urlsafe_b64encode(digest).rstrip(b'=').decode(),
        'code_challenge_method': 'S256',
        'prompt': 'select_account',
    })


def fetch_identity(code, flow, redirect_uri):
    """Exchange the code and return {'id', 'email', 'name'} for a Google account with a verified email."""
    try:
        response = requests.post(TOKEN_URL, timeout=TIMEOUT_SECONDS, data={
            'code': code,
            'client_id': settings.GOOGLE_CLIENT_ID,
            'client_secret': settings.GOOGLE_CLIENT_SECRET,
            'redirect_uri': redirect_uri,
            'grant_type': 'authorization_code',
            'code_verifier': flow['verifier'],
        })
        response.raise_for_status()
        # Checks the signature, audience, issuer and expiry.
        claims = id_token.verify_oauth2_token(
            response.json()['id_token'], functools.partial(Request(), timeout=TIMEOUT_SECONDS),
            settings.GOOGLE_CLIENT_ID, clock_skew_in_seconds=10)
    except Exception as e:
        # Only the type: the message could contain the code or token.
        raise GoogleSignInError(type(e).__name__) from None
    if not secrets.compare_digest(str(claims.get('nonce', '')), flow['nonce']):
        raise GoogleSignInError('nonce mismatch')
    if not claims.get('email') or claims.get('email_verified') is not True:
        raise GoogleSignInError('email not verified')
    return {'id': claims['sub'], 'email': claims['email'], 'name': claims.get('name', '')}
