-- ============================================================================
-- LuckyGo 社群贈券牆 (CouponShare 模式) — Supabase 免費方案完整資料庫結構
-- 執行方式：登入 Supabase Dashboard -> SQL Editor -> 貼上全文執行即可
-- ============================================================================

-- 1. 使用者公開檔案與貢獻值積分
create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text not null default '好心網友',
  avatar_url text,
  contribution_score integer not null default 0,
  daily_claim_count integer not null default 0,
  last_claim_date date,
  created_at timestamptz not null default now()
);

alter table public.profiles enable row level security;

create policy "公開讀取使用者基本資料與貢獻值"
  on public.profiles for select
  using (true);

create policy "使用者可更新自己的暱稱"
  on public.profiles for update
  using (auth.uid() = id)
  with check (auth.uid() = id);

-- 新會員註冊（Google / Email 登入）時自動建立 Profile
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer set search_path = public
as $$
begin
  insert into public.profiles (id, display_name, avatar_url)
  values (
    new.id,
    coalesce(new.raw_user_meta_data->>'full_name', new.raw_user_meta_data->>'name', split_part(new.email, '@', 1), '好心網友'),
    new.raw_user_meta_data->>'avatar_url'
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute procedure public.handle_new_user();

-- 2. 公開票券清單（不含機密序號與條碼圖片，確保安全）
create table if not exists public.coupons (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.profiles(id) on delete cascade,
  brand text not null,
  title text not null,
  description text default '',
  coupon_type text not null default 'gift' check (coupon_type in ('gift', 'exchange')),
  wanted_note text default '',
  expiry_date date not null,
  status text not null default 'open' check (status in ('open', 'claimed', 'cancelled')),
  claimed_by uuid references public.profiles(id) on delete set null,
  created_at timestamptz not null default now()
);

alter table public.coupons enable row level security;

create policy "任何人皆可瀏覽開放中的票券或自己相關票券"
  on public.coupons for select
  using (status = 'open' or auth.uid() = owner_id or auth.uid() = claimed_by);

create policy "登入會員可發布票券"
  on public.coupons for insert
  with check (auth.uid() = owner_id);

create policy "分享者可下架自己的票券"
  on public.coupons for update
  using (auth.uid() = owner_id)
  with check (auth.uid() = owner_id);

-- 3. 票券機密內容表（序號／兌換連結／條碼路徑）— 僅分享者與核准得主可讀！
create table if not exists public.coupon_secrets (
  coupon_id uuid primary key references public.coupons(id) on delete cascade,
  secret_code text default '',
  image_path text default '',
  created_at timestamptz not null default now()
);

alter table public.coupon_secrets enable row level security;

create policy "僅分享者與核准領取者可查看序號與條碼"
  on public.coupon_secrets for select
  using (
    exists (
      select 1 from public.coupons c
      where c.id = coupon_id
        and (c.owner_id = auth.uid() or c.claimed_by = auth.uid())
    )
  );

create policy "僅分享者可寫入票券機密"
  on public.coupon_secrets for insert
  with check (
    exists (
      select 1 from public.coupons c
      where c.id = coupon_id and c.owner_id = auth.uid()
    )
  );

-- 4. 申請領取紀錄表
create table if not exists public.coupon_requests (
  id uuid primary key default gen_random_uuid(),
  coupon_id uuid not null references public.coupons(id) on delete cascade,
  requester_id uuid not null references public.profiles(id) on delete cascade,
  message text not null default '希望能領取使用，謝謝分享！',
  status text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
  created_at timestamptz not null default now(),
  unique (coupon_id, requester_id)
);

alter table public.coupon_requests enable row level security;

create policy "申請者與分享者可查看申請紀錄"
  on public.coupon_requests for select
  using (
    auth.uid() = requester_id
    or exists (
      select 1 from public.coupons c
      where c.id = coupon_id and c.owner_id = auth.uid()
    )
  );

create policy "登入會員可送出領取申請（不可申請自己的券）"
  on public.coupon_requests for insert
  with check (
    auth.uid() = requester_id
    and exists (
      select 1 from public.coupons c
      where c.id = coupon_id and c.status = 'open' and c.owner_id <> auth.uid()
    )
  );

-- 5. 原子化核准發券函式（含每日領券上限 3 張與貢獻值 +1）
create or replace function public.approve_coupon_request(target_request_id uuid)
returns void
language plpgsql
security definer set search_path = public
as $$
declare
  v_req public.coupon_requests%rowtype;
  v_coupon public.coupons%rowtype;
  v_requester public.profiles%rowtype;
  v_today date := (now() at time zone 'Asia/Taipei')::date;
begin
  select * into v_req from public.coupon_requests where id = target_request_id;
  if not found then
    raise exception '找不到此申請紀錄';
  end if;

  select * into v_coupon from public.coupons where id = v_req.coupon_id for update;
  if not found or v_coupon.owner_id <> auth.uid() then
    raise exception '無權限操作此票券';
  end if;

  if v_coupon.status <> 'open' then
    raise exception '此票券已被領取或已下架';
  end if;

  -- 檢查申請者今日領取上限（每日最多 3 張，防囤積）
  select * into v_requester from public.profiles where id = v_req.requester_id for update;
  if v_requester.last_claim_date = v_today and v_requester.daily_claim_count >= 3 then
    raise exception '對方今日領券已達上限（每日最多 3 張）';
  end if;

  -- 更新票券為已領取
  update public.coupons
  set status = 'claimed', claimed_by = v_req.requester_id
  where id = v_coupon.id;

  -- 核准選中申請，拒絕其餘申請
  update public.coupon_requests set status = 'approved' where id = v_req.id;
  update public.coupon_requests set status = 'rejected'
  where coupon_id = v_coupon.id and id <> v_req.id;

  -- 分享者貢獻值 +1
  update public.profiles
  set contribution_score = contribution_score + 1
  where id = v_coupon.owner_id;

  -- 領取者今日次數 +1
  update public.profiles
  set
    daily_claim_count = case when last_claim_date = v_today then daily_claim_count + 1 else 1 end,
    last_claim_date = v_today
  where id = v_req.requester_id;
end;
$$;

-- 5b. 站長專屬會員管理 RPC（僅限站長 Email 呼叫：調整貢獻值或重設今日領券次數）
create or replace function public.admin_update_member(
  target_user_id uuid,
  score_delta integer default 0,
  reset_daily_claim boolean default false
)
returns void
language plpgsql
security definer set search_path = public
as $$
declare
  v_email text := lower(coalesce(auth.jwt()->>'email', ''));
begin
  if v_email <> 'sheldonchuang@gmail.com' then
    raise exception '僅限站長帳號執行此操作';
  end if;

  update public.profiles
  set
    contribution_score = greatest(0, contribution_score + coalesce(score_delta, 0)),
    daily_claim_count = case when reset_daily_claim then 0 else daily_claim_count end
  where id = target_user_id;
end;
$$;

-- 6. 條碼截圖私有儲存空間 (Storage Bucket)
insert into storage.buckets (id, name, public)
values ('coupon-barcodes', 'coupon-barcodes', false)
on conflict (id) do nothing;

create policy "登入會員可上傳自己的票券條碼"
  on storage.objects for insert
  with check (bucket_id = 'coupon-barcodes' and auth.role() = 'authenticated');

create policy "僅分享者與核准領取者可讀取條碼圖片"
  on storage.objects for select
  using (
    bucket_id = 'coupon-barcodes'
    and exists (
      select 1 from public.coupon_secrets s
      join public.coupons c on c.id = s.coupon_id
      where s.image_path = name
        and (c.owner_id = auth.uid() or c.claimed_by = auth.uid())
    )
  );

-- ============================================================================
-- 7. 社群開獎結果回報表（學獎一下：網友回報中獎名單連結＋站長審核）
-- ============================================================================
create table if not exists public.lottery_results (
  id uuid primary key default gen_random_uuid(),
  event_id text not null,
  event_title text not null default '',
  reporter_id uuid not null references public.profiles(id) on delete cascade,
  result_url text not null,
  note text default '',
  status text not null default 'pending' check (status in ('pending', 'verified', 'rejected')),
  created_at timestamptz not null default now()
);

alter table public.lottery_results enable row level security;

create policy "公開讀取已核准開獎結果，站長與回報者可讀待審紀錄"
  on public.lottery_results for select
  using (
    status = 'verified'
    or auth.uid() = reporter_id
    or lower(coalesce(auth.jwt()->>'email', '')) = 'sheldonchuang@gmail.com'
  );

create policy "登入會員可回報開獎結果"
  on public.lottery_results for insert
  with check (auth.uid() = reporter_id);

create policy "僅站長可審核開獎結果狀態"
  on public.lottery_results for update
  using (lower(coalesce(auth.jwt()->>'email', '')) = 'sheldonchuang@gmail.com')
  with check (lower(coalesce(auth.jwt()->>'email', '')) = 'sheldonchuang@gmail.com');

-- ============================================================================
-- 8. 個人活動收藏清單（Phase 2：跨裝置雲端同步收藏與截止日追蹤）
-- ============================================================================
create table if not exists public.user_favorites (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  event_id text not null,
  event_title text not null default '',
  brand text not null default '',
  deadline text not null default '',
  activity_url text not null default '',
  created_at timestamptz not null default now(),
  unique (user_id, event_id)
);

alter table public.user_favorites enable row level security;

create policy "使用者僅能讀取自己的收藏清單"
  on public.user_favorites for select
  using (auth.uid() = user_id);

create policy "使用者僅能新增自己的收藏"
  on public.user_favorites for insert
  with check (auth.uid() = user_id);

create policy "使用者僅能移除自己的收藏"
  on public.user_favorites for delete
  using (auth.uid() = user_id);

-- ============================================================================
-- 9. 網友情報投稿與站長審核表（Phase 2：UGC 投稿＋防詐審核上架）
-- ============================================================================
create table if not exists public.user_submissions (
  id uuid primary key default gen_random_uuid(),
  submitter_id uuid not null references public.profiles(id) on delete cascade,
  brand text not null,
  title text not null,
  prize text not null default '',
  deadline text not null default '',
  activity_url text not null,
  qualification text default '',
  entry_type text not null default '免消費',
  tags text[] not null default array['免消費即抽']::text[],
  status text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
  created_at timestamptz not null default now()
);

alter table public.user_submissions enable row level security;

create policy "公開讀取已核准投稿，站長與投稿者可讀待審紀錄"
  on public.user_submissions for select
  using (
    status = 'approved'
    or auth.uid() = submitter_id
    or lower(coalesce(auth.jwt()->>'email', '')) = 'sheldonchuang@gmail.com'
  );

create policy "登入會員可投稿新抽獎情報"
  on public.user_submissions for insert
  with check (auth.uid() = submitter_id);

create policy "僅站長可審核網友投稿狀態"
  on public.user_submissions for update
  using (lower(coalesce(auth.jwt()->>'email', '')) = 'sheldonchuang@gmail.com')
  with check (lower(coalesce(auth.jwt()->>'email', '')) = 'sheldonchuang@gmail.com');

-- ============================================================================
-- 10. 角色權限授權（必備：PostgREST 需先具備表級權限，RLS 規則才會生效）
-- ============================================================================
grant usage on schema public to anon, authenticated;

grant select on public.profiles to anon, authenticated;
grant update on public.profiles to authenticated;

grant select on public.coupons to anon, authenticated;
grant insert, update on public.coupons to authenticated;

grant select, insert on public.coupon_secrets to authenticated;
grant select, insert on public.coupon_requests to authenticated;

grant select on public.lottery_results to anon, authenticated;
grant insert, update on public.lottery_results to authenticated;

grant select, insert, delete on public.user_favorites to authenticated;

grant select on public.user_submissions to anon, authenticated;
grant insert, update on public.user_submissions to authenticated;

grant execute on function public.approve_coupon_request(uuid) to authenticated;
grant execute on function public.admin_update_member(uuid, integer, boolean) to authenticated;

-- ============================================================================
-- 11. 週報訂閱名單表（Email / LINE 通知週報訂閱）
-- ============================================================================
create table if not exists public.newsletter_subscribers (
  id uuid primary key default gen_random_uuid(),
  email text unique,
  channel text not null default 'email' check (channel in ('email', 'line', 'both')),
  line_token text default '',
  preferences text[] not null default array['抽獎活動', '買一送一', '行動支付', '免費好康']::text[],
  frequency text not null default 'weekly' check (frequency in ('weekly', 'daily')),
  is_active boolean not null default true,
  user_id uuid references public.profiles(id) on delete set null,
  created_at timestamptz not null default now()
);

alter table public.newsletter_subscribers enable row level security;

create policy "任何人皆可訂閱週報"
  on public.newsletter_subscribers for insert
  with check (true);

create policy "站長與訂閱者本人可查詢訂閱紀錄"
  on public.newsletter_subscribers for select
  using (
    auth.uid() = user_id
    or lower(coalesce(auth.jwt()->>'email', '')) = 'sheldonchuang@gmail.com'
  );

create policy "站長與訂閱者本人可更新訂閱設定"
  on public.newsletter_subscribers for update
  using (
    auth.uid() = user_id
    or lower(coalesce(auth.jwt()->>'email', '')) = 'sheldonchuang@gmail.com'
  )
  with check (
    auth.uid() = user_id
    or lower(coalesce(auth.jwt()->>'email', '')) = 'sheldonchuang@gmail.com'
  );

grant select, insert, update on public.newsletter_subscribers to anon, authenticated;
grant all on public.newsletter_subscribers to service_role;

-- ============================================================================
-- 12. 活動卡片網友即時回報／防雷標籤（Crowdsourced Status）
-- ============================================================================
create table if not exists public.event_feedback_votes (
  id uuid primary key default gen_random_uuid(),
  event_id text not null,
  vote_type text not null check (vote_type in ('good', 'invalid', 'verified')),
  voter_key text not null,
  created_at timestamptz not null default now(),
  unique(event_id, vote_type, voter_key)
);

create index if not exists idx_event_feedback_votes_event_id
  on public.event_feedback_votes(event_id);

alter table public.event_feedback_votes enable row level security;

create or replace function public.get_event_feedback_counts()
returns table (
  event_id text,
  good_count bigint,
  invalid_count bigint,
  verified_count bigint
)
language sql
security definer
set search_path = public
as $$
  select
    v.event_id,
    count(*) filter (where v.vote_type = 'good') as good_count,
    count(*) filter (where v.vote_type = 'invalid') as invalid_count,
    count(*) filter (where v.vote_type = 'verified') as verified_count
  from public.event_feedback_votes v
  group by v.event_id;
$$;

create or replace function public.toggle_event_feedback(
  p_event_id text,
  p_vote_type text,
  p_voter_key text
)
returns table (
  event_id text,
  good_count bigint,
  invalid_count bigint,
  verified_count bigint,
  active boolean
)
language plpgsql
security definer
set search_path = public
as $$
declare
  v_deleted integer := 0;
  v_active boolean := false;
begin
  if p_vote_type not in ('good', 'invalid', 'verified') then
    raise exception 'Invalid vote_type: %', p_vote_type;
  end if;
  if coalesce(trim(p_event_id), '') = '' or coalesce(trim(p_voter_key), '') = '' then
    raise exception 'event_id and voter_key are required';
  end if;

  delete from public.event_feedback_votes
  where event_feedback_votes.event_id = p_event_id
    and event_feedback_votes.vote_type = p_vote_type
    and event_feedback_votes.voter_key = p_voter_key;
  get diagnostics v_deleted = row_count;

  if v_deleted = 0 then
    insert into public.event_feedback_votes (event_id, vote_type, voter_key)
    values (p_event_id, p_vote_type, p_voter_key)
    on conflict (event_id, vote_type, voter_key) do nothing;
    v_active := true;
  else
    v_active := false;
  end if;

  return query
  select
    p_event_id as event_id,
    coalesce(count(*) filter (where v.vote_type = 'good'), 0) as good_count,
    coalesce(count(*) filter (where v.vote_type = 'invalid'), 0) as invalid_count,
    coalesce(count(*) filter (where v.vote_type = 'verified'), 0) as verified_count,
    v_active as active
  from public.event_feedback_votes v
  where v.event_id = p_event_id;
end;
$$;

grant execute on function public.get_event_feedback_counts() to anon, authenticated;
grant execute on function public.toggle_event_feedback(text, text, text) to anon, authenticated;

-- ============================================================================
-- 13. 中獎曬單／吸歐氣牆（Lucky Wins & Luck Boost）
-- ============================================================================
create table if not exists public.lucky_wins (
  id uuid primary key default gen_random_uuid(),
  nickname text not null default '匿名幸運星',
  prize_title text not null,
  source_brand text default '',
  message text default '',
  luck_count bigint not null default 0,
  user_id uuid references public.profiles(id) on delete set null,
  created_at timestamptz not null default now()
);

create index if not exists idx_lucky_wins_created_at
  on public.lucky_wins(created_at desc);

alter table public.lucky_wins enable row level security;

create policy "任何人皆可瀏覽中獎曬單"
  on public.lucky_wins for select
  using (true);

create policy "任何人皆可張貼中獎曬單"
  on public.lucky_wins for insert
  with check (
    coalesce(trim(prize_title), '') <> ''
  );

create or replace function public.increment_lucky_win_luck(p_win_id uuid)
returns bigint
language plpgsql
security definer
set search_path = public
as $$
declare
  v_new_count bigint;
begin
  update public.lucky_wins
  set luck_count = luck_count + 1
  where id = p_win_id
  returning luck_count into v_new_count;
  return coalesce(v_new_count, 0);
end;
$$;

grant select, insert on public.lucky_wins to anon, authenticated;
grant execute on function public.increment_lucky_win_luck(uuid) to anon, authenticated;

-- ============================================================================
-- 14. 全站每日進站流量與熱門點擊統計（取代限流 30/10s 的 Abacus 計數器）
-- ============================================================================
create table if not exists public.daily_traffic (
  stat_date date primary key,
  pv bigint not null default 0,
  uv bigint not null default 0,
  threads bigint not null default 0,
  dev_mobile bigint not null default 0,
  dev_desktop bigint not null default 0,
  dev_tablet bigint not null default 0,
  os_ios bigint not null default 0,
  os_android bigint not null default 0,
  os_windows bigint not null default 0,
  os_macos bigint not null default 0,
  os_other bigint not null default 0,
  updated_at timestamptz not null default now()
);

alter table public.daily_traffic enable row level security;

drop policy if exists "允許公開讀取每日流量統計" on public.daily_traffic;
create policy "允許公開讀取每日流量統計"
  on public.daily_traffic for select
  using (true);

create table if not exists public.event_click_stats (
  stat_key text primary key,
  clicks bigint not null default 0,
  updated_at timestamptz not null default now()
);

alter table public.event_click_stats enable row level security;

drop policy if exists "允許公開讀取活動點擊熱度" on public.event_click_stats;
create policy "允許公開讀取活動點擊熱度"
  on public.event_click_stats for select
  using (true);

create or replace function public.record_site_visit(
  p_stat_date date,
  p_is_uv boolean default false,
  p_is_threads boolean default false,
  p_device text default 'desktop',
  p_os text default 'other'
)
returns void
language plpgsql
security definer
set search_path = public
as $$
declare
  v_uv integer := case when coalesce(p_is_uv, false) then 1 else 0 end;
  v_th integer := case when coalesce(p_is_threads, false) then 1 else 0 end;
  v_mob integer := case when p_device = 'mobile' then 1 else 0 end;
  v_desk integer := case when p_device = 'desktop' then 1 else 0 end;
  v_tab integer := case when p_device = 'tablet' then 1 else 0 end;
  v_ios integer := case when p_os = 'ios' then 1 else 0 end;
  v_and integer := case when p_os = 'android' then 1 else 0 end;
  v_win integer := case when p_os = 'windows' then 1 else 0 end;
  v_mac integer := case when p_os = 'macos' then 1 else 0 end;
  v_oth integer := case when p_os not in ('ios', 'android', 'windows', 'macos') then 1 else 0 end;
begin
  if p_stat_date is null or p_stat_date < date '2026-11-01' or p_stat_date > (current_date + 2) then
    return;
  end if;

  insert into public.daily_traffic (
    stat_date, pv, uv, threads,
    dev_mobile, dev_desktop, dev_tablet,
    os_ios, os_android, os_windows, os_macos, os_other, updated_at
  )
  values (
    p_stat_date, 1, v_uv, v_th,
    v_mob, v_desk, v_tab,
    v_ios, v_and, v_win, v_mac, v_oth, now()
  )
  on conflict (stat_date) do update set
    pv = public.daily_traffic.pv + 1,
    uv = public.daily_traffic.uv + v_uv,
    threads = public.daily_traffic.threads + v_th,
    dev_mobile = public.daily_traffic.dev_mobile + v_mob,
    dev_desktop = public.daily_traffic.dev_desktop + v_desk,
    dev_tablet = public.daily_traffic.dev_tablet + v_tab,
    os_ios = public.daily_traffic.os_ios + v_ios,
    os_android = public.daily_traffic.os_android + v_and,
    os_windows = public.daily_traffic.os_windows + v_win,
    os_macos = public.daily_traffic.os_macos + v_mac,
    os_other = public.daily_traffic.os_other + v_oth,
    updated_at = now();
end;
$$;

create or replace function public.record_click_stat(p_keys text[])
returns void
language plpgsql
security definer
set search_path = public
as $$
declare
  v_key text;
  v_cnt integer := 0;
begin
  if p_keys is null then
    return;
  end if;
  foreach v_key in array p_keys loop
    v_key := left(trim(coalesce(v_key, '')), 64);
    if v_key <> '' then
      insert into public.event_click_stats (stat_key, clicks, updated_at)
      values (v_key, 1, now())
      on conflict (stat_key) do update set
        clicks = public.event_click_stats.clicks + 1,
        updated_at = now();
      v_cnt := v_cnt + 1;
      exit when v_cnt >= 10;
    end if;
  end loop;
end;
$$;

grant select on public.daily_traffic to anon, authenticated;
grant select on public.event_click_stats to anon, authenticated;
grant execute on function public.record_site_visit(date, boolean, boolean, text, text) to anon, authenticated;
grant execute on function public.record_click_stat(text[]) to anon, authenticated;

-- 匯入 2026-11-25 至 2026-12-03 既有 Abacus 歷史數據（使用 GREATEST 保護既有累加值）
insert into public.daily_traffic (
  stat_date, pv, uv, threads,
  dev_mobile, dev_desktop, dev_tablet,
  os_ios, os_android, os_windows, os_macos, os_other
) values
  ('2026-11-25', 28, 18, 10, 0, 0, 0, 0, 0, 0, 0, 0),
  ('2026-11-26', 11, 11, 4, 0, 0, 0, 0, 0, 0, 0, 0),
  ('2026-11-27', 103, 38, 10, 0, 0, 0, 0, 0, 0, 0, 0),
  ('2026-11-28', 100, 72, 60, 1, 0, 0, 0, 1, 0, 0, 0),
  ('2026-11-29', 95, 60, 59, 26, 2, 0, 18, 8, 1, 1, 0),
  ('2026-11-30', 47, 32, 23, 28, 18, 0, 18, 8, 3, 16, 1),
  ('2026-12-01', 93, 56, 26, 53, 40, 1, 43, 11, 4, 34, 2),
  ('2026-12-02', 50, 38, 17, 20, 30, 0, 12, 8, 13, 17, 0),
  ('2026-12-03', 1, 1, 0, 1, 0, 0, 1, 0, 0, 0, 0)
on conflict (stat_date) do update set
  pv = greatest(public.daily_traffic.pv, excluded.pv),
  uv = greatest(public.daily_traffic.uv, excluded.uv),
  threads = greatest(public.daily_traffic.threads, excluded.threads),
  dev_mobile = greatest(public.daily_traffic.dev_mobile, excluded.dev_mobile),
  dev_desktop = greatest(public.daily_traffic.dev_desktop, excluded.dev_desktop),
  dev_tablet = greatest(public.daily_traffic.dev_tablet, excluded.dev_tablet),
  os_ios = greatest(public.daily_traffic.os_ios, excluded.os_ios),
  os_android = greatest(public.daily_traffic.os_android, excluded.os_android),
  os_windows = greatest(public.daily_traffic.os_windows, excluded.os_windows),
  os_macos = greatest(public.daily_traffic.os_macos, excluded.os_macos),
  os_other = greatest(public.daily_traffic.os_other, excluded.os_other),
  updated_at = now();

-- ============================================================================
-- 15. 近 7 天逐筆訪客瀏覽明細（含時間、頁面路徑、來源、裝置與自動清理）
-- ============================================================================
create table if not exists public.visit_logs (
  id bigserial primary key,
  visited_at timestamptz not null default now(),
  stat_date date not null,
  page_path text not null default '/',
  device text not null default 'desktop',
  os text not null default 'other',
  source text not null default 'direct',
  is_uv boolean not null default false
);

create index if not exists idx_visit_logs_visited_at
  on public.visit_logs(visited_at desc);

alter table public.visit_logs enable row level security;

drop policy if exists "允許公開讀取近期造訪明細" on public.visit_logs;
create policy "允許公開讀取近期造訪明細"
  on public.visit_logs for select
  using (true);

grant select on public.visit_logs to anon, authenticated;

drop function if exists public.record_site_visit(date, boolean, boolean, text, text);

create or replace function public.record_site_visit(
  p_stat_date date,
  p_is_uv boolean default false,
  p_is_threads boolean default false,
  p_device text default 'desktop',
  p_os text default 'other',
  p_page_path text default '/',
  p_source text default 'direct'
)
returns void
language plpgsql
security definer
set search_path = public
as $$
declare
  v_uv integer := case when coalesce(p_is_uv, false) then 1 else 0 end;
  v_th integer := case when coalesce(p_is_threads, false) then 1 else 0 end;
  v_mob integer := case when p_device = 'mobile' then 1 else 0 end;
  v_desk integer := case when p_device = 'desktop' then 1 else 0 end;
  v_tab integer := case when p_device = 'tablet' then 1 else 0 end;
  v_ios integer := case when p_os = 'ios' then 1 else 0 end;
  v_and integer := case when p_os = 'android' then 1 else 0 end;
  v_win integer := case when p_os = 'windows' then 1 else 0 end;
  v_mac integer := case when p_os = 'macos' then 1 else 0 end;
  v_oth integer := case when p_os not in ('ios', 'android', 'windows', 'macos') then 1 else 0 end;
  v_path text := coalesce(nullif(left(trim(coalesce(p_page_path, '')), 120), ''), '/');
  v_src text := coalesce(nullif(left(trim(coalesce(p_source, '')), 32), ''), 'direct');
begin
  if p_stat_date is null or p_stat_date < date '2026-11-01' or p_stat_date > (current_date + 2) then
    return;
  end if;

  insert into public.daily_traffic (
    stat_date, pv, uv, threads,
    dev_mobile, dev_desktop, dev_tablet,
    os_ios, os_android, os_windows, os_macos, os_other, updated_at
  )
  values (
    p_stat_date, 1, v_uv, v_th,
    v_mob, v_desk, v_tab,
    v_ios, v_and, v_win, v_mac, v_oth, now()
  )
  on conflict (stat_date) do update set
    pv = public.daily_traffic.pv + 1,
    uv = public.daily_traffic.uv + v_uv,
    threads = public.daily_traffic.threads + v_th,
    dev_mobile = public.daily_traffic.dev_mobile + v_mob,
    dev_desktop = public.daily_traffic.dev_desktop + v_desk,
    dev_tablet = public.daily_traffic.dev_tablet + v_tab,
    os_ios = public.daily_traffic.os_ios + v_ios,
    os_android = public.daily_traffic.os_android + v_and,
    os_windows = public.daily_traffic.os_windows + v_win,
    os_macos = public.daily_traffic.os_macos + v_mac,
    os_other = public.daily_traffic.os_other + v_oth,
    updated_at = now();

  insert into public.visit_logs (stat_date, page_path, device, os, source, is_uv)
  values (p_stat_date, v_path, left(coalesce(p_device, 'desktop'), 16), left(coalesce(p_os, 'other'), 16), v_src, coalesce(p_is_uv, false));

  delete from public.visit_logs where visited_at < now() - interval '7 days';
end;
$$;

grant execute on function public.record_site_visit(date, boolean, boolean, text, text, text, text) to anon, authenticated;

-- ============================================================================
-- 16. 推薦碼互助板（公開瀏覽、匿名投稿與使用次數統計）
-- ============================================================================
create table if not exists public.referral_codes (
  id bigserial primary key,
  category text not null default '生活日常',
  brand text not null,
  code text not null,
  reward text not null,
  url text not null default '',
  author_name text not null default '熱心脆友',
  use_count integer not null default 0,
  created_at timestamptz not null default now()
);

create index if not exists idx_referral_codes_created_at
  on public.referral_codes(created_at desc);

alter table public.referral_codes enable row level security;

drop policy if exists "允許公開讀取推薦碼" on public.referral_codes;
create policy "允許公開讀取推薦碼"
  on public.referral_codes for select
  using (true);

drop policy if exists "允許公開張貼推薦碼" on public.referral_codes;
create policy "允許公開張貼推薦碼"
  on public.referral_codes for insert
  with check (char_length(brand) between 1 and 40 and char_length(code) between 1 and 60);

grant select, insert on public.referral_codes to anon, authenticated;
grant usage, select on sequence public.referral_codes_id_seq to anon, authenticated;

create or replace function public.increment_referral_use(p_id bigint)
returns void
language plpgsql
security definer
set search_path = public
as $$
begin
  update public.referral_codes
  set use_count = use_count + 1
  where id = p_id;
end;
$$;

grant execute on function public.increment_referral_use(bigint) to anon, authenticated;

-- ============================================================================
-- 17. 使用者實測回報「我用過了」（免先登入填寫、成功率／平均省下／避雷備註）
-- ============================================================================
create table if not exists public.deal_reports (
  id bigserial primary key,
  event_id text not null,
  event_title text not null default '',
  used_date date not null default current_date,
  result text not null check (result in ('success', 'failed')),
  saved_amount integer check (saved_amount is null or (saved_amount >= 0 and saved_amount <= 500000)),
  spent_amount integer check (spent_amount is null or (spent_amount >= 0 and spent_amount <= 500000)),
  branch text not null default '',
  rating smallint check (rating is null or (rating between 1 and 5)),
  note text not null default '',
  created_at timestamptz not null default now()
);

create index if not exists idx_deal_reports_event_id
  on public.deal_reports(event_id, created_at desc);

alter table public.deal_reports enable row level security;

drop policy if exists "允許公開讀取實測回報" on public.deal_reports;
create policy "允許公開讀取實測回報"
  on public.deal_reports for select
  using (true);

drop policy if exists "允許公開新增實測回報" on public.deal_reports;
create policy "允許公開新增實測回報"
  on public.deal_reports for insert
  with check (
    char_length(event_id) between 1 and 100
    and result in ('success', 'failed')
    and char_length(branch) <= 60
    and char_length(note) <= 240
  );

grant select, insert on public.deal_reports to anon, authenticated;
grant usage, select on sequence public.deal_reports_id_seq to anon, authenticated;
