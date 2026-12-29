-- Shared photos on Supabase: run once in the project's SQL editor. Safe to run again.
-- Needs Authentication > Sign In / Providers > "Allow anonymous sign-ins" switched on: a visitor gets a nameless account the first time
-- they share, kept in their browser, and that account is what may rename or delete their photos later.
create table if not exists public.photos (
  id    text primary key check (id ~ '^photo-[a-z0-9]{6,20}$'),
  owner uuid not null default auth.uid(),
  name  text not null check (char_length(name) between 1 and 60),
  lng   double precision not null check (lng between 137.50 and 138.12),
  lat   double precision not null check (lat between 36.37 and 37.08),
  ele   integer check (ele between 0 and 4000),
  taken text not null default '' check (taken = '' or taken ~ '^\d{4}-\d\d-\d\dT\d\d:\d\d$'),
  acc   real check (acc >= 0),
  w     smallint not null check (w between 1 and 1000),
  h     smallint not null check (h between 1 and 1000),
  at    timestamptz not null default now()
);
-- who may remove anything: add your own browser's user id by hand
create schema if not exists private;
create table if not exists private.admins (uid uuid primary key);
alter table private.admins enable row level security;
create or replace function public.is_boss() returns boolean language sql stable security definer set search_path = '' as
  $$ select exists (select 1 from private.admins where uid = (select auth.uid())) $$;
revoke execute on function public.is_boss() from public, anon;
grant execute on function public.is_boss() to authenticated;
-- a ceiling, so nobody can fill the free gigabyte with entries
create or replace function private.photo_limit() returns trigger language plpgsql security definer set search_path = '' as
  $$ begin if (select count(*) from public.photos) >= 3000 then raise exception 'The map is full'; end if; return new; end $$;
drop trigger if exists photo_limit on public.photos;
create trigger photo_limit before insert on public.photos for each row execute function private.photo_limit();

alter table public.photos enable row level security;
revoke all on public.photos from anon, authenticated;
grant select on public.photos to anon, authenticated;
grant insert, delete, update (name) on public.photos to authenticated;
drop policy if exists "everyone sees photos" on public.photos;
drop policy if exists "add as yourself" on public.photos;
drop policy if exists "rename your own" on public.photos;
drop policy if exists "delete your own" on public.photos;
create policy "everyone sees photos" on public.photos for select to anon, authenticated using (true);
create policy "add as yourself" on public.photos for insert to authenticated with check (owner = (select auth.uid()));
create policy "rename your own" on public.photos for update to authenticated using (owner = (select auth.uid())) with check (owner = (select auth.uid()));
create policy "delete your own" on public.photos for delete to authenticated using (owner = (select auth.uid()) or (select public.is_boss()));

-- the pictures: photos/<owner>/<id>.jpg (1000 px) and <id>-s.jpg (132 px), JPEG only, 600 KB at most
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types) values ('photos', 'photos', true, 614400, array['image/jpeg'])
  on conflict (id) do update set public = true, file_size_limit = 614400, allowed_mime_types = array['image/jpeg'];
drop policy if exists "photo files: add to your folder" on storage.objects;
drop policy if exists "photo files: see your folder" on storage.objects;
drop policy if exists "photo files: delete from your folder" on storage.objects;
create policy "photo files: add to your folder" on storage.objects for insert to authenticated with check (bucket_id = 'photos' and (storage.foldername(name))[1] = (select auth.uid())::text);
create policy "photo files: see your folder" on storage.objects for select to authenticated using (bucket_id = 'photos' and ((storage.foldername(name))[1] = (select auth.uid())::text or (select public.is_boss())));
create policy "photo files: delete from your folder" on storage.objects for delete to authenticated using (bucket_id = 'photos' and ((storage.foldername(name))[1] = (select auth.uid())::text or (select public.is_boss())));
