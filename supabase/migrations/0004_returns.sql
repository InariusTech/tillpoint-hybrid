-- Returns are saved by the shop as negative sales. Sums net out by themselves,
-- so only the transaction counts need to skip them.

alter table sales add column if not exists return_of integer;
alter table sales add column if not exists return_reason text;

-- Report functions used by the owner web app. They run as the caller, so row
-- level security still applies, and they also check shop membership.

create or replace function dashboard(p_shop uuid, p_from timestamptz, p_to timestamptz)
returns jsonb language plpgsql stable set search_path = public as $$
declare
  tz text;
  out jsonb;
begin
  if not is_member(p_shop) then raise exception 'not allowed'; end if;
  select timezone into tz from shops where id = p_shop;

  with s as (
    select * from sales
    where shop_id = p_shop and not voided and sold_at >= p_from and sold_at < p_to
  ),
  lines as (
    select si.*, s.sold_at from sale_items si join s
      on s.shop_id = si.shop_id and s.local_id = si.sale_local_id
  ),
  totals as (
    select coalesce(sum(grand_total), 0) as sales, count(*) filter (where grand_total > 0) as count from s
  ),
  profit as (
    select coalesce(sum(total_price - quantity * coalesce(cost_price, 0)), 0) as profit from lines
  )
  select jsonb_build_object(
    'sales', (select sales from totals),
    'count', (select count from totals),
    'profit', (select profit from profit),
    'hourly', coalesce((
      select jsonb_agg(jsonb_build_object('hour', h, 'total', t) order by h)
      from (select extract(hour from sold_at at time zone tz)::int as h, sum(grand_total) as t
            from s group by 1) x), '[]'::jsonb),
    'payments', coalesce((
      select jsonb_agg(jsonb_build_object('method', method, 'amount', amount))
      from (select p.method, sum(p.amount) as amount from payments p join s
              on s.shop_id = p.shop_id and s.local_id = p.sale_local_id
            where p.shop_id = p_shop group by p.method) y), '[]'::jsonb),
    'top_items', coalesce((
      select jsonb_agg(jsonb_build_object('name', name, 'sold', sold, 'sales', sales, 'profit', profit)
                       order by sales desc)
      from (select item_name as name, sum(quantity) as sold, sum(total_price) as sales,
                   sum(total_price - quantity * coalesce(cost_price, 0)) as profit
            from lines group by item_name order by sum(total_price) desc limit 5) z), '[]'::jsonb),
    'cashiers', coalesce((
      select jsonb_agg(jsonb_build_object('name', coalesce(c.username, 'Unknown'), 'count', n, 'total', total)
                       order by total desc)
      from (select cashier_local_id, count(*) filter (where grand_total > 0) as n, sum(grand_total) as total from s group by 1) q
      left join cashiers c on c.shop_id = p_shop and c.local_id = q.cashier_local_id), '[]'::jsonb),
    'low_stock', (select count(*) from items where shop_id = p_shop and quantity <= reorder_level),
    'expiring', (select count(*) from items where shop_id = p_shop
                   and expiry_date is not null and expiry_date <= current_date + 30),
    'voids', (select count(*) from sales where shop_id = p_shop and voided
                and sold_at >= p_from and sold_at < p_to),
    'last_seen', (select last_seen from sync_state where shop_id = p_shop)
  ) into out;
  return out;
end $$;

create or replace function sales_report(p_shop uuid, p_from timestamptz, p_to timestamptz)
returns jsonb language plpgsql stable set search_path = public as $$
declare tz text; out jsonb;
begin
  if not is_member(p_shop) then raise exception 'not allowed'; end if;
  select timezone into tz from shops where id = p_shop;

  with s as (
    select * from sales
    where shop_id = p_shop and not voided and sold_at >= p_from and sold_at < p_to
  ),
  lines as (
    select si.*, (s.sold_at at time zone tz)::date as day, s.cashier_local_id
    from sale_items si join s on s.shop_id = si.shop_id and s.local_id = si.sale_local_id
  )
  select jsonb_build_object(
    'daily', coalesce((
      select jsonb_agg(jsonb_build_object('day', day, 'sales', sales, 'cost', cost, 'profit', sales - cost)
                       order by day)
      from (select day, sum(total_price) as sales, sum(quantity * coalesce(cost_price, 0)) as cost
            from lines group by day) d), '[]'::jsonb),
    'by_item', coalesce((
      select jsonb_agg(jsonb_build_object('name', name, 'sold', sold, 'sales', sales, 'cost', cost,
                                          'profit', sales - cost) order by sales desc)
      from (select item_name as name, sum(quantity) as sold, sum(total_price) as sales,
                   sum(quantity * coalesce(cost_price, 0)) as cost
            from lines group by item_name) i), '[]'::jsonb),
    'by_cashier', coalesce((
      select jsonb_agg(jsonb_build_object('name', coalesce(c.username, 'Unknown'), 'count', n, 'sales', total)
                       order by total desc)
      from (select cashier_local_id, count(*) filter (where grand_total > 0) as n, sum(grand_total) as total from s group by 1) q
      left join cashiers c on c.shop_id = p_shop and c.local_id = q.cashier_local_id), '[]'::jsonb),
    'payments', coalesce((
      select jsonb_agg(jsonb_build_object('method', method, 'amount', amount))
      from (select p.method, sum(p.amount) as amount from payments p join s
              on s.shop_id = p.shop_id and s.local_id = p.sale_local_id
            where p.shop_id = p_shop group by p.method) y), '[]'::jsonb)
  ) into out;
  return out;
end $$;

grant execute on function dashboard(uuid, timestamptz, timestamptz),
                          sales_report(uuid, timestamptz, timestamptz) to authenticated;
revoke execute on function dashboard(uuid, timestamptz, timestamptz),
                           sales_report(uuid, timestamptz, timestamptz) from anon, public;
