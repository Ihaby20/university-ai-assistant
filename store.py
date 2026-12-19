"""Every query uses the user's JWT and database RLS; no service-role key."""
from supabase import create_client
from urllib.parse import urlsplit
from config import secret, supabase_public_key


def client():
    url, key = secret('SUPABASE_URL'), supabase_public_key()
    if not url or not key:
        raise ValueError('Configure SUPABASE_URL and SUPABASE_ANON_KEY in server secrets.')
    parsed = urlsplit(str(url).strip())
    if parsed.scheme != 'https' or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError('SUPABASE_URL must be the HTTPS project URL, without credentials.')
    if parsed.path.rstrip('/') not in ('', '/rest/v1', '/auth/v1') or parsed.query or parsed.fragment:
        raise ValueError('SUPABASE_URL must be the project root URL.')
    return create_client(f'https://{parsed.netloc}', key)


def authentication_error(error):
    code = getattr(error, 'code', None)
    known = {
        'invalid_credentials': 'Email or password is incorrect. Create an account first if you have not registered.',
        'email_not_confirmed': 'Confirm your email using the link Supabase sent, then sign in.',
        'user_already_exists': 'This email already has an account. Choose Sign in.',
        'email_exists': 'This email already has an account. Choose Sign in.',
        'signup_disabled': 'Account registration is disabled in Supabase authentication settings.',
        'email_provider_disabled': 'Email authentication is disabled in Supabase authentication settings.',
        'email_address_invalid': 'Enter a valid email address.',
        'email_address_not_authorized': 'Supabase email delivery is restricted for this address. Configure your own SMTP provider.',
        'weak_password': 'Choose a stronger password that meets the Supabase password requirements.',
        'over_email_send_rate_limit': 'Supabase has temporarily limited confirmation emails. Wait before trying again; repeated attempts extend the problem.',
        'over_request_rate_limit': 'Too many authentication attempts. Wait before trying again.',
        'unexpected_failure': 'Supabase could not finish registration. Check the authentication logs for a database or email delivery error.',
    }
    if code in known:
        return known[code]
    if isinstance(error, ValueError) or type(error).__name__ == 'SupabaseException':
        return 'Workspace authentication configuration is invalid. Check the Supabase project URL and publishable key.'
    status = getattr(error, 'status', getattr(error, 'status_code', None))
    if status in (401, 403):
        return 'Supabase rejected the configured public key. Confirm it belongs to this project and was saved correctly.'
    if status == 429:
        return 'Supabase temporarily limited authentication requests. Wait before retrying.'
    if status == 404:
        return 'Supabase authentication endpoint was not found. Check the project URL.'
    safe_code = code if isinstance(code, str) and code.replace('_', '').isalnum() and len(code) < 80 else 'unavailable'
    safe_status = status if isinstance(status, int) else 'unavailable'
    return f'Authentication could not complete ({type(error).__name__}; code {safe_code}; status {safe_status}). No credentials are displayed. Check Supabase authentication logs.'


class Store:
    def __init__(self, session):
        self.db = client()
        self.db.auth.set_session(session.access_token, session.refresh_token)
        self.session = self.db.auth.get_session()
        self.uid = self.session.user.id

    def rows(self, table, **filters):
        q = self.db.table(table).select('*')
        for key, value in filters.items():
            q = q.eq(key, value)
        result = []
        offset = 0
        while True:
            page = q.order('user_id' if table == 'preferences' else 'id').range(offset, offset + 499).execute().data
            result.extend(page)
            if len(page) < 500:
                return result
            offset += 500

    def save(self, table, row):
        return self.db.table(table).upsert(row).execute().data

    def insert(self, table, row):
        return self.db.table(table).insert(row).execute().data

    def delete(self, table, id):
        self.db.table(table).delete().eq('id', id).execute()

    def update(self, table, id, values):
        self.db.table(table).update(values).eq('id', id).execute()

    def admin_config(self):
        from config import DEFAULT_ADMIN
        rows = self.rows('admin_settings', id=1)
        return {**DEFAULT_ADMIN, **(rows[0]['config'] if rows else {})}
