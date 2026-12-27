-- Signed out visitors get nothing. Only signed in users can use the report functions.
revoke all on function dashboard(uuid, timestamptz, timestamptz), sales_report(uuid, timestamptz, timestamptz) from public, anon;
grant execute on function dashboard(uuid, timestamptz, timestamptz),
                          sales_report(uuid, timestamptz, timestamptz) to authenticated;
revoke all on all tables in schema public from anon;
