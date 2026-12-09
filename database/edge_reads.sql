-- Optional Phase 19: run as the existing database owner in Supabase SQL Editor.
-- Never expose tracker_private through the Supabase public REST API.
begin;
do $$ begin
  if not exists (select 1 from pg_roles where rolname='tracker_edge_reader') then
    create role tracker_edge_reader nologin noinherit nosuperuser nocreatedb nocreaterole noreplication;
  end if;
end $$;

create table if not exists tracker_private.edge_matches (
    singleton boolean primary key check (singleton),
    completed_at timestamptz not null,
    utc_day date not null,
    payload jsonb not null
);
alter table tracker_private.edge_matches enable row level security;
revoke all on tracker_private.edge_matches from public, anon, authenticated, tracker_edge_reader;
revoke all on all tables in schema tracker_private from tracker_edge_reader;
revoke all on all sequences in schema tracker_private from tracker_edge_reader;

-- The restricted role cannot enumerate sessions or fetch raw snapshots. Only
-- this fixed function can return a report, after a live session lookup.
create or replace function tracker_private.edge_read(p_hash text, p_route text, p_allowed text[])
returns jsonb
language plpgsql stable security definer
set search_path = pg_catalog, tracker_private
as $$
declare
    account text;
    gen tracker_private.sync_runs%rowtype;
    complete boolean;
    age_seconds bigint;
    payload jsonb;
    state text;
begin
    if p_route is null or p_route not in ('session','matches','sync-status') or p_hash !~ '^[0-9a-f]{64}$' or p_hash is null then
        return jsonb_build_object('status',401);
    end if;
    select s.email into account from tracker_private.sessions s
        where s.token_hash=p_hash and s.expires_at>now();
    if not found then return jsonb_build_object('status',401); end if;
    if not coalesce(lower(account)=any(p_allowed),false) then
        return jsonb_build_object('status',403);
    end if;
    if p_route='session' then
        return jsonb_build_object('status',200,'data',jsonb_build_object('email',account));
    end if;

    select * into gen from tracker_private.sync_runs order by id desc limit 1;
    if not found then
        if p_route='sync-status' then
            return jsonb_build_object('status',200,'data',jsonb_build_object(
                'last_snapshot_at',null,'mirror_status','no_snapshot','snapshot_age_seconds',null,
                'generation_complete',null,'recent_api',null));
        end if;
        return jsonb_build_object('status',503);
    end if;
    complete := gen.sheet_count>0 and gen.sheet_count=(select count(*) from tracker_private.snapshots where imported_at=gen.completed_at);
    age_seconds := greatest(0,floor(extract(epoch from now()-gen.completed_at)))::bigint;
    state := case when not complete then 'invalidated' when age_seconds>=28800 then 'stale'
                  when age_seconds>=14400 then 'aging' else 'current' end;
    if p_route='sync-status' then
        return jsonb_build_object('status',200,'data',jsonb_build_object(
            'last_snapshot_at',gen.completed_at,'mirror_status',state,'snapshot_age_seconds',age_seconds,
            'generation_complete',complete,'sheet_count',gen.sheet_count,'job_count',gen.job_count,
            'application_count',gen.application_count,'recent_api',null));
    end if;
    if not complete or age_seconds>=28800 then return jsonb_build_object('status',503); end if;
    select e.payload into payload from tracker_private.edge_matches e
        where e.singleton and e.completed_at=gen.completed_at
          and e.utc_day=(now() at time zone 'UTC')::date;
    if not found then return jsonb_build_object('status',503); end if;
    return jsonb_build_object('status',200,'data',payload||jsonb_build_object('updated_at',now()));
end;
$$;
revoke all on function tracker_private.edge_read(text,text,text[]) from public, anon, authenticated;
grant usage on schema tracker_private to tracker_edge_reader;
grant execute on function tracker_private.edge_read(text,text,text[]) to tracker_edge_reader;
commit;
-- Set LOGIN and a unique generated password separately; never commit it.
