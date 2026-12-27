-- Signed out visitors get nothing. Only signed in users can use the report functions.
revoke all on function dashboard(uuid, timestamptz, timestamptz), sales_report(uuid, timestamptz, timestamptz) from public, anon;
grant execute on function dashboard(uuid, timestamptz, timestamptz),
                          sales_report(uuid, timestamptz, timestamptz) to authenticated;
revoke all on all tables in schema public from anon;

revoke all on function is_member(uuid), is_owner(uuid), is_agent(uuid), create_shop(text), add_agent(uuid, text) from public, anon;
grant execute on function is_member(uuid), is_owner(uuid), is_agent(uuid), create_shop(text), add_agent(uuid, text) to authenticated;
