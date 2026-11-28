from supabase import create_client, Client
from config.settings import settings

supabase_user: Client = create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)
supabase_anon: Client = supabase_user

supabase_admin: Client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)

# Backward-compatible name for existing imports.
supabase_service: Client = supabase_admin


def create_anon_client() -> Client:
    """Create a fresh anon-key client for public/auth operations."""
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_ANON_KEY)


def create_admin_client() -> Client:
    """Create a fresh service-role client for trusted backend operations."""
    return create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)


def create_user_client(access_token: str | None = None) -> Client:
    """Create an anon-key client, optionally scoped to the logged-in user's JWT."""
    client: Client = create_anon_client()

    if access_token:
        client.postgrest.auth(access_token)

    return client
