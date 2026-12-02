"""建表语句。"""

SCHEMA_STATEMENTS = [
    """
    create table if not exists threads (
        thread_id text primary key,
        user_id text not null,
        title text,
        preview text,
        created_at timestamptz not null default now(),
        updated_at timestamptz not null default now(),
        archived_at timestamptz,
        title_source text not null default 'auto'
    )
    """,
    """
    create table if not exists thread_events (
        id bigserial primary key,
        thread_id text not null,
        turn int not null,
        seq int not null,
        name text not null,
        payload jsonb not null default '{}'::jsonb,
        created_at timestamptz not null default now()
    )
    """,
    """
    create index if not exists thread_events_thread_turn_idx
    on thread_events (thread_id, turn, seq)
    """,
]
