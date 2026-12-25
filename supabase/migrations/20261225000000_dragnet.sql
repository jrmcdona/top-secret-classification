-- Tables for the Dragnet back end. They live in their own schema, which Supabase's public Data API doesn't expose.
-- Only the back end reads and writes them.
create schema if not exists dragnet;

create table dragnet.items (
  id text primary key check (id like 'itm\_%'),
  arrival bigint generated always as identity,
  channel text not null check (channel in ('email','document','web','text','social','phone')),
  source text not null check (source in ('inbox','docs','calls','tips','stations')),
  office text, received_at timestamptz not null default now(), mime text not null,
  subject text, body text, language text, form text, messages int,
  content_hash text, case_hint text, contact text,
  urgent boolean not null default false,
  mark jsonb, route jsonb,
  status text not null default 'received' check (status in ('received','marked','routed','read','waiting','done','failed'))
);
-- The table is also the queue: the worker takes what is still "received", urgent items first.
create index items_queue on dragnet.items (urgent desc, arrival) where status = 'received';
create index items_hash on dragnet.items (content_hash, arrival);

create table dragnet.hops (
  seq bigint generated always as identity primary key,
  id text not null unique, at timestamptz not null default now(),
  item_id text not null references dragnet.items (id), case_id text,
  sender text not null, receiver text not null, kind text not null, says text not null
);

create table dragnet.releases (
  id text primary key check (id like 'rel\_%'),
  item_id text not null references dragnet.items (id), case_id text,
  receiver text not null, verdict text not null check (verdict in ('full','tearline')),
  rule text not null, human text not null check (human in ('before','after','none')),
  level text not null, body text not null, masked boolean not null,
  created_at timestamptz not null default now(),
  status text not null default 'waiting' check (status in ('waiting','approved','refused','sent')),   -- sent: needed no one's approval
  unique (item_id, receiver)
);
create index releases_waiting on dragnet.releases (created_at) where status = 'waiting';

-- Who approved what, and the exact text they saw. Only ever added to.
create table dragnet.decisions (
  release_id text primary key references dragnet.releases (id),
  approved boolean not null, decided_by text not null, decided_at timestamptz not null default now(),
  saw jsonb not null
);
create function dragnet.no_changes() returns trigger language plpgsql set search_path = '' as
$$ begin raise exception 'decisions are only ever added to'; end $$;
create trigger decisions_are_final before update or delete on dragnet.decisions
  for each row execute function dragnet.no_changes();

-- A second lock: with row level security on and no policies, other roles see nothing even if the schema is exposed by mistake.
alter table dragnet.items enable row level security;
alter table dragnet.hops enable row level security;
alter table dragnet.releases enable row level security;
alter table dragnet.decisions enable row level security;
