-- Phase 20: optional read-only reports; apply after edge_reads.sql.
-- A separate function name makes mixed-version rollout safe: an old database
-- has no function, so new Workers fall back rather than treating it as 401.
begin;
create or replace function tracker_private.edge_report(p_hash text, p_route text, p_allowed text[])
returns jsonb
language plpgsql stable security definer
set search_path = pg_catalog, tracker_private
as $$
declare
    auth jsonb;
    gen tracker_private.sync_runs%rowtype;
    report_name text;
    header_cells jsonb;
    raw_rows jsonb;
    records jsonb;
    payload jsonb;
begin
    report_name := case p_route when 'insights' then 'Job Insights'
        when 'analytics' then 'Application Analytics' when 'audit' then 'Discovery Audit'
        when 'unknown' then 'Unknown Posting Date' else null end;
    if report_name is null then return jsonb_build_object('status',503); end if;
    auth := tracker_private.edge_read(p_hash,'session',p_allowed);
    if coalesce(auth->>'status','503') <> '200' then return jsonb_build_object('status',coalesce(auth->'status','503'::jsonb)); end if;

    select * into gen from tracker_private.sync_runs order by id desc limit 1;
    if not found or gen.completed_at<=now()-interval '8 hours' or gen.sheet_count<=0 then
        return jsonb_build_object('status',503);
    end if;
    if gen.sheet_count<>(select count(*) from tracker_private.snapshots where imported_at=gen.completed_at) then
        return jsonb_build_object('status',503);
    end if;
    -- Bound both raw and resulting JSON, including unusually large cells.
    select s.headers,s.rows into header_cells,raw_rows from tracker_private.snapshots s
        where s.sheet_name=report_name and s.imported_at=gen.completed_at
          and s.row_count<=2000 and octet_length(s.headers::text)+octet_length(s.rows::text)<=262144;
    if not found then return jsonb_build_object('status',503); end if;
    if exists(select 1 from jsonb_array_elements(header_cells) h where jsonb_typeof(h)<>'string')
       or exists(select 1 from jsonb_array_elements(raw_rows) r where jsonb_typeof(r)<>'array') then
        return jsonb_build_object('status',503);
    end if;
    if exists(select 1 from jsonb_array_elements(raw_rows) r
        cross join lateral jsonb_array_elements(r) c where jsonb_typeof(c)<>'string') then
        return jsonb_build_object('status',503);
    end if;
    -- Equivalent to Python dict(zip(headers,row)) for nonempty string rows:
    -- preserve source row order, short rows and last duplicate header value.
    select coalesce(jsonb_agg(obj.row_object order by r.ordinality),'[]'::jsonb)
    into records
    from jsonb_array_elements(raw_rows) with ordinality r(value,ordinality)
    cross join lateral (
        select coalesce(jsonb_object_agg(h.value #>> '{}',c.value order by h.ordinality),'{}'::jsonb) as row_object
        from jsonb_array_elements(header_cells) with ordinality h(value,ordinality)
        join jsonb_array_elements(r.value) with ordinality c(value,ordinality)
          on h.ordinality=c.ordinality
    ) obj
    where exists(select 1 from jsonb_array_elements(r.value) c where c<>'""'::jsonb);
    payload := jsonb_build_object('columns',header_cells,'rows',records,'source','postgresql','updated_at',now());
    if octet_length(payload::text)>262144 then return jsonb_build_object('status',503); end if;
    return jsonb_build_object('status',200,'data',payload);
end;
$$;
revoke all on function tracker_private.edge_report(text,text,text[]) from public, anon, authenticated;
grant execute on function tracker_private.edge_report(text,text,text[]) to tracker_edge_reader;
commit;
