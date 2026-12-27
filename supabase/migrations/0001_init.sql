-- TillPoint cloud schema.
-- One shop per row in `shops`. Owners read everything and send a small set of
-- commands. The shop's sync agent (a service login, role 'agent') writes data.
-- Cashiers have no cloud account, so they never touch this database.

create type member_role as enum ('owner', 'agent');

create table shops (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  timezone text not null default 'Africa/Lagos',
  created_at timestamptz not null default now()
);

create table shop_members (
  shop_id uuid not null references shops(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  role member_role not null,
  created_at timestamptz not null default now(),
  primary key (shop_id, user_id)
);

create function is_member(s uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from shop_members where shop_id = s and user_id = auth.uid());
$$;

create function is_owner(s uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from shop_members where shop_id = s and user_id = auth.uid() and role = 'owner');
$$;

create function is_agent(s uuid) returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from shop_members where shop_id = s and user_id = auth.uid() and role = 'agent');
$$;

-- Data that the shop agent syncs up. local_id is the id used in the shop's own database.

create table items (
  shop_id uuid not null references shops(id) on delete cascade,
  local_id integer not null,
  barcode text,
  name text not null,
  category text,
  cost_price numeric(15,2) not null,
  selling_price numeric(15,2) not null,
  quantity integer not null default 0,
  reorder_level integer not null default 5,
  expiry_date date,
  updated_at timestamptz not null default now(),
  primary key (shop_id, local_id)
);
create index items_name_idx on items (shop_id, name);

create table cashiers (
  shop_id uuid not null references shops(id) on delete cascade,
  local_id integer not null,
  username text not null,
  is_active boolean not null default true,
  is_archived boolean not null default false,
  last_login timestamptz,
  primary key (shop_id, local_id)
);

create table customers (
  shop_id uuid not null references shops(id) on delete cascade,
  local_id integer not null,
  name text not null,
  phone text,
  total_purchases numeric(15,2) not null default 0,
  primary key (shop_id, local_id)
);

create table sales (
  shop_id uuid not null references shops(id) on delete cascade,
  local_id integer not null,
  invoice_id text not null,
  cashier_local_id integer,
  customer_local_id integer,
  subtotal numeric(15,2) not null,
  discount numeric(15,2) not null default 0,
  grand_total numeric(15,2) not null,
  amount_paid numeric(15,2) not null,
  change_given numeric(15,2) not null default 0,
  voided boolean not null default false,
  sold_at timestamptz not null,
  primary key (shop_id, local_id),
  unique (shop_id, invoice_id)
);
create index sales_time_idx on sales (shop_id, sold_at);

create table sale_items (
  shop_id uuid not null references shops(id) on delete cascade,
  sale_local_id integer not null,
  line_no integer not null,
  item_local_id integer,
  item_name text not null,
  quantity integer not null,
  unit_price numeric(15,2) not null,
  total_price numeric(15,2) not null,
  cost_price numeric(15,2),
  primary key (shop_id, sale_local_id, line_no)
);

create table payments (
  shop_id uuid not null references shops(id) on delete cascade,
  sale_local_id integer not null,
  method text not null check (method in ('cash', 'pos', 'transfer', 'unspecified')),
  amount numeric(15,2) not null,
  primary key (shop_id, sale_local_id, method)
);

create table cash_ups (
  shop_id uuid not null references shops(id) on delete cascade,
  local_id integer not null,
  cashier_local_id integer,
  expected numeric(15,2) not null,
  counted numeric(15,2) not null,
  difference numeric(15,2) not null,
  closed_at timestamptz not null,
  primary key (shop_id, local_id)
);

create table activity (
  shop_id uuid not null references shops(id) on delete cascade,
  local_id integer not null,
  username text not null,
  action text not null,
  details text,
  at timestamptz not null,
  primary key (shop_id, local_id)
);
create index activity_time_idx on activity (shop_id, at desc);

create table price_changes (
  shop_id uuid not null references shops(id) on delete cascade,
  local_id integer not null,
  item_local_id integer,
  field_name text not null default 'selling_price',
  old_price numeric(15,2) not null,
  new_price numeric(15,2) not null,
  changed_at timestamptz not null,
  primary key (shop_id, local_id)
);

create table sync_state (
  shop_id uuid primary key references shops(id) on delete cascade,
  last_seen timestamptz not null default now(),
  agent_version text
);

-- Things the owner asks the shop to do. The agent applies them and reports back.

create table commands (
  id uuid primary key default gen_random_uuid(),
  shop_id uuid not null references shops(id) on delete cascade,
  kind text not null check (kind in ('set_price', 'approve_cashier')),
  payload jsonb not null,
  status text not null default 'pending' check (status in ('pending', 'done', 'failed')),
  result text,
  created_by uuid not null default auth.uid(),
  created_at timestamptz not null default now(),
  done_at timestamptz
);
create index commands_pending_idx on commands (shop_id, status);

-- Row level security

alter table shops enable row level security;
alter table shop_members enable row level security;
alter table commands enable row level security;

create policy "members read shop" on shops for select using (is_member(id));
create policy "owners rename shop" on shops for update using (is_owner(id)) with check (is_owner(id));
create policy "read own membership" on shop_members for select using (user_id = auth.uid());

create policy "members read commands" on commands for select using (is_member(shop_id));
create policy "owners add commands" on commands for insert
  with check (is_owner(shop_id) and status = 'pending' and created_by = auth.uid());
create policy "agent finishes commands" on commands for update
  using (is_agent(shop_id)) with check (is_agent(shop_id));

do $$
declare t text;
begin
  foreach t in array array['items','cashiers','customers','sales','sale_items','payments',
                           'cash_ups','activity','price_changes','sync_state'] loop
    execute format('alter table %I enable row level security', t);
    execute format('create policy "members read" on %I for select using (is_member(shop_id))', t);
    execute format('create policy "agent insert" on %I for insert with check (is_agent(shop_id))', t);
    execute format('create policy "agent update" on %I for update using (is_agent(shop_id)) with check (is_agent(shop_id))', t);
    execute format('grant select, insert, update on %I to authenticated', t);
  end loop;
end $$;

grant select, update (name) on shops to authenticated;
grant select on shop_members to authenticated;
grant select, insert (shop_id, kind, payload) on commands to authenticated;
grant update (status, result, done_at) on commands to authenticated;

-- Setting up a shop

create function create_shop(p_name text) returns uuid
language plpgsql security definer set search_path = public as $$
declare s uuid;
begin
  if auth.uid() is null then raise exception 'sign in first'; end if;
  insert into shops (name) values (p_name) returning id into s;
  insert into shop_members (shop_id, user_id, role) values (s, auth.uid(), 'owner');
  return s;
end $$;

create function add_agent(p_shop uuid, p_email text) returns void
language plpgsql security definer set search_path = public as $$
declare u uuid;
begin
  if not is_owner(p_shop) then raise exception 'only the owner can do this'; end if;
  select id into u from auth.users where lower(email) = lower(p_email);
  if u is null then raise exception 'no account with that email'; end if;
  insert into shop_members (shop_id, user_id, role) values (p_shop, u, 'agent')
    on conflict (shop_id, user_id) do update set role = 'agent';
end $$;

revoke all on function create_shop(text), add_agent(uuid, text) from public;
grant execute on function create_shop(text), add_agent(uuid, text) to authenticated;
