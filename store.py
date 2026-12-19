"""Every query uses the user's JWT and database RLS; no service-role key."""
from supabase import create_client
from config import secret, supabase_public_key


def client():
    url, key = secret('SUPABASE_URL'), supabase_public_key()
    if not url or not key:
        raise ValueError('Configure SUPABASE_URL and SUPABASE_ANON_KEY in server secrets.')
    return create_client(url, key)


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
