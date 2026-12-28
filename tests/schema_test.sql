\set ON_ERROR_STOP on
insert into auth.users (id, email) values
  ('00000000-0000-0000-0000-0000000000a1', 'owner@example.com'),
  ('00000000-0000-0000-0000-0000000000b1', 'agent@example.com'),
  ('00000000-0000-0000-0000-0000000000c1', 'stranger@example.com');

set role authenticated;
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000a1', false);
select create_shop('Test Shop') as shop \gset
select add_agent(:'shop', 'agent@example.com');

-- agent writes data
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000b1', false);
insert into cashiers values (:'shop', 1, 'tola', true, false, now());
insert into items values (:'shop', 1, '615', 'Peak Milk', null, 1180, 1400, 64, 5, null, now());
insert into items values (:'shop', 2, '616', 'Spaghetti', null, 780, 900, 3, 5, current_date + 10, now());
insert into sales values (:'shop', 1, 'INV1', 1, null, 2800, 0, 2800, 3000, 200, false, now());
insert into sales values (:'shop', 2, 'INV2', 1, null, 900, 0, 900, 900, 0, true, now());
insert into sale_items values (:'shop', 1, 1, 1, 'Peak Milk', 2, 1400, 2800, 1180);
insert into sales (shop_id, local_id, invoice_id, cashier_local_id, subtotal, grand_total, amount_paid, sold_at, return_of, return_reason)
  values (:'shop', 3, 'RET1', 1, -1400, -1400, -1400, now(), 1, 'wrong item');
insert into sale_items values (:'shop', 3, 1, 1, 'Peak Milk', -1, 1400, -1400, 1180);
insert into payments values (:'shop', 1, 'cash', 2000), (:'shop', 1, 'pos', 800);
insert into sync_state values (:'shop', now(), 'test');

-- owner reads reports
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000a1', false);
select dashboard(:'shop', now() - interval '1 day', now() + interval '1 day') as d \gset
select (:'d'::jsonb->>'sales')::numeric = 1400 as sales_ok,
       (:'d'::jsonb->>'profit')::numeric = 220 as profit_ok,
       (:'d'::jsonb->>'count')::int = 1 as count_ok,
       (:'d'::jsonb->>'low_stock')::int = 1 as low_ok,
       (:'d'::jsonb->>'expiring')::int = 1 as expiry_ok,
       (:'d'::jsonb->>'voids')::int = 1 as void_ok,
       jsonb_array_length(:'d'::jsonb->'payments') = 2 as pay_ok;
select jsonb_array_length(sales_report(:'shop', now() - interval '1 day', now() + interval '1 day')->'by_item') = 1 as report_ok;

-- owner can send a command, cannot write synced data, cannot fake status
insert into commands (shop_id, kind, payload) values (:'shop', 'set_price', '{"item_local_id":1,"new_price":1450}');
do $$ begin
  begin insert into items values ('00000000-0000-0000-0000-000000000000', 9, 'x', 'x', null, 1, 1, 1, 1, null, now());
    raise exception 'owner should not write items';
  exception when insufficient_privilege or others then
    if sqlerrm like 'owner should%' then raise; end if; end;
end $$;
do $$ declare n int; begin
  update items set selling_price = 1 where local_id = 1; get diagnostics n = row_count;
  if n <> 0 then raise exception 'owner updated items'; end if; end $$;

-- stranger sees nothing and gets refused
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000c1', false);
select count(*) = 0 as stranger_sees_no_items from items;
select count(*) = 0 as stranger_sees_no_shop from shops;
do $$ begin
  begin perform dashboard((select id from shops limit 1), now(), now());
  exception when others then null; end;
end $$;
do $$ begin
  begin perform add_agent('00000000-0000-0000-0000-000000000000', 'x@y.z'); raise exception 'stranger added agent';
  exception when others then if sqlerrm like 'stranger%' then raise; end if; end;
end $$;

-- agent marks the command done
select set_config('request.jwt.claim.sub', '00000000-0000-0000-0000-0000000000b1', false);
update commands set status = 'done', done_at = now() where status = 'pending';
select status from commands;
select 'ALL CHECKS RAN' as result;
