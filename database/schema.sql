-- Private shadow database for the single shared tracker. Run in Supabase SQL editor.
-- No public API access; the trusted server connects via PostgreSQL.
create schema if not exists tracker_private;
revoke all on schema tracker_private from public, anon, authenticated;
create table if not exists tracker_private.snapshots (
    sheet_name text primary key,
    headers jsonb not null,
    rows jsonb not null,
    row_count integer not null check (row_count >= 0),
    digest text not null,
    imported_at timestamptz not null default now(),
    check (jsonb_typeof(headers) = 'array'),
    check (jsonb_typeof(rows) = 'array'),
    check (jsonb_array_length(rows) = row_count)
);
create table if not exists tracker_private.jobs (
    company text not null,
    job_key text not null,
    payload jsonb not null,
    imported_at timestamptz not null default now(),
    primary key (company, job_key)
);
create table if not exists tracker_private.applications (
    job_key text primary key,
    payload jsonb not null,
    imported_at timestamptz not null default now()
);
create table if not exists tracker_private.sessions (
    token_hash text primary key,
    email text not null,
    expires_at timestamptz not null,
    created_at timestamptz not null default now()
);
create index if not exists tracker_sessions_expiry on tracker_private.sessions(expires_at);
create table if not exists tracker_private.sync_runs (
    id bigint generated always as identity primary key,
    completed_at timestamptz not null default now(),
    sheet_count integer not null,
    job_count integer not null,
    application_count integer not null,
    payload_bytes bigint not null
);
-- Generation membership and age-based history cleanup use narrow B-tree indexes.
create index if not exists tracker_snapshots_generation on tracker_private.snapshots(imported_at);
create index if not exists tracker_sync_runs_completed on tracker_private.sync_runs(completed_at);
alter table tracker_private.snapshots enable row level security;
alter table tracker_private.jobs enable row level security;
alter table tracker_private.applications enable row level security;
alter table tracker_private.sessions enable row level security;
alter table tracker_private.sync_runs enable row level security;
revoke all on all tables in schema tracker_private from public, anon, authenticated;
revoke all on all sequences in schema tracker_private from public, anon, authenticated;
