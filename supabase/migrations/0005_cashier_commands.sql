-- The owner can also add a cashier by name and suspend one from the phone.
alter table commands drop constraint commands_kind_check;
alter table commands add constraint commands_kind_check
  check (kind in ('set_price', 'approve_cashier', 'create_cashier', 'suspend_cashier'));
