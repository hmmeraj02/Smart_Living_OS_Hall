# -*- coding: utf-8 -*-
"""Shared constants and pure mathematical algorithms for Multi-Hall Cleaning Roster."""

BN_DIGITS = ['০', '১', '২', '৩', '৪', '৫', '৬', '৭', '৮', '৯']

WEEKDAYS = [
    ('Saturday', 'শনিবার (Saturday)'),
    ('Sunday', 'রবিবার (Sunday)'),
    ('Monday', 'সোমবার (Monday)'),
    ('Tuesday', 'মঙ্গলবার (Tuesday)'),
    ('Wednesday', 'বুধবার (Wednesday)'),
    ('Thursday', 'বৃহস্পতিবার (Thursday)'),
    ('Friday', 'শুক্রবার (Friday)'),
]

DAY_BN = {
    'Saturday': 'শনিবার',
    'Sunday': 'রবিবার',
    'Monday': 'সোমবার',
    'Tuesday': 'মঙ্গলবার',
    'Wednesday': 'বুধবার',
    'Thursday': 'বৃহস্পতিবার',
    'Friday': 'শুক্রবার',
}

DAY_SHORT_BN = {
    'Saturday': 'শনি',
    'Sunday': 'রবি',
    'Monday': 'সোম',
    'Tuesday': 'মঙ্গল',
    'Wednesday': 'বুধ',
    'Thursday': 'বৃহঃ',
    'Friday': 'শুক্র',
}

DAY_ORDER = ['Saturday', 'Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday']

MONTH_BN_SHORT = {
    1: 'জানু', 2: 'ফেব্রু', 3: 'মার্চ', 4: 'এপ্রিল', 5: 'মে', 6: 'জুন',
    7: 'জুলাই', 8: 'আগস্ট', 9: 'সেপ্টে', 10: 'অক্টো', 11: 'নভে', 12: 'ডিসে',
}

MONTH_BN_FULL = {
    1: 'জানুয়ারি', 2: 'ফেব্রুয়ারি', 3: 'মার্চ', 4: 'এপ্রিল', 5: 'মে', 6: 'জুন',
    7: 'জুলাই', 8: 'আগস্ট', 9: 'সেপ্টেম্বর', 10: 'অক্টোবর', 11: 'নভেম্বর', 12: 'ডিসেম্বর',
}

ORDINAL_BN = {
    1: '১ম তলা', 2: '২য় তলা', 3: '৩য় তলা', 4: '৪র্থ তলা', 5: '৫ম তলা',
    6: '৬ষ্ঠ তলা', 7: '৭ম তলা', 8: '৮ম তলা', 9: '৯ম তলা', 10: '১০ম তলা',
}


def to_bn_num(val):
    return ''.join(BN_DIGITS[int(ch)] if ch.isdigit() else ch for ch in str(val or ''))


def floor_bn_label(floor_key):
    if floor_key == 'G':
        return 'গ্রাউন্ড ফ্লোর'
    if floor_key == 'EXT_FRONT':
        return 'সামনের অংশ'
    if floor_key == 'EXT_BACK':
        return 'পেছনের অংশ'
    if str(floor_key).startswith('REL_'):
        return f"রিলিভার-{to_bn_num(str(floor_key)[4:])}"
    if str(floor_key).startswith('SQUAD_'):
        return f"সহায়ক কর্মী-{to_bn_num(str(floor_key)[6:])}"
    try:
        n = int(floor_key)
        return ORDINAL_BN.get(n, f"{to_bn_num(n)}তম তলা")
    except (TypeError, ValueError):
        return str(floor_key or '')


def format_date_bn(dt, full_month=True, with_year=True):
    m_map = MONTH_BN_FULL if full_month else MONTH_BN_SHORT
    d_str = to_bn_num(f"{dt.day:02d}")
    m_str = m_map.get(dt.month, str(dt.month))
    if with_year:
        return f"{d_str} {m_str} {to_bn_num(dt.year)}"
    return f"{d_str} {m_str}"


def format_period_bn(start_dt, end_dt):
    if not start_dt or not end_dt:
        return ''
    return f"{format_date_bn(start_dt, True, True)} হতে {format_date_bn(end_dt, True, True)} পর্যন্ত"


def seeded_rng(seed_str):
    """Deterministic FNV-1a + Murmur-style PRNG matching the reference JS shuffle."""
    h = 0x811c9dc5
    for ch in str(seed_str):
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF

    def next_rand():
        nonlocal h
        h = ((h ^ (h >> 15)) * 0x85ebca6b) & 0xFFFFFFFF
        h = ((h ^ (h >> 13)) * 0xc2b2ae35) & 0xFFFFFFFF
        h = (h ^ (h >> 16)) & 0xFFFFFFFF
        return h / 4294967296.0

    return next_rand


def hungarian_assign(cost_matrix):
    """Pure-Python O(n^3) Hungarian algorithm for optimal post rotation."""
    n = len(cost_matrix)
    if n == 0:
        return []
    inf = 1e18
    u = [0.0] * (n + 1)
    v = [0.0] * (n + 1)
    p = [0] * (n + 1)
    way = [0] * (n + 1)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = [inf] * (n + 1)
        used = [False] * (n + 1)
        while True:
            used[j0] = True
            i0 = p[j0]
            delta = inf
            j1 = 0
            for j in range(1, n + 1):
                if used[j]:
                    continue
                cur = cost_matrix[i0 - 1][j - 1] - u[i0] - v[j]
                if cur < minv[j]:
                    minv[j] = cur
                    way[j] = j0
                if minv[j] < delta:
                    delta = minv[j]
                    j1 = j
            for j in range(n + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break
    ans = [-1] * n
    for j in range(1, n + 1):
        if p[j]:
            ans[p[j] - 1] = j - 1
    return ans


def distribute_rooms_with_star(rooms, num_days, reg_per_day, offset=0):
    """Bipartite augmenting-path room scheduler: 3 regular + 1 star deep-clean per room, max 1 star/day."""
    num_rooms = len(rooms)
    regular = [[] for _ in range(num_days)]
    star = ['' for _ in range(num_days)]
    if not num_rooms or not num_days:
        return regular, star

    rotated = [rooms[(i + offset) % num_rooms] for i in range(num_rooms)]
    visits_per_room = max(1, min(4, (num_days * (reg_per_day + 1)) // num_rooms))
    total_slots = num_rooms * visits_per_room
    room_days = [[] for _ in range(num_rooms)]

    for slot in range(total_slots):
        r_idx = slot % num_rooms
        day_idx = (slot * num_days) // total_slots
        room_days[r_idx].append(day_idx)

    match_day = [-1] * num_days
    match_room = [-1] * num_rooms

    def ordered_days(r_idx):
        days = room_days[r_idx]
        shift = r_idx % len(days)
        return days[shift:] + days[:shift]

    def dfs(r_idx, visited):
        for d_idx in ordered_days(r_idx):
            if not visited[d_idx]:
                visited[d_idx] = True
                if match_day[d_idx] == -1 or dfs(match_day[d_idx], visited):
                    match_day[d_idx] = r_idx
                    match_room[r_idx] = d_idx
                    return True
        return False

    for r_idx in range(num_rooms):
        dfs(r_idx, [False] * num_days)

    for r_idx, room_code in enumerate(rotated):
        for d_idx in room_days[r_idx]:
            if match_room[r_idx] == d_idx:
                star[d_idx] = room_code
            else:
                regular[d_idx].append(room_code)

    room_order = {r: idx for idx, r in enumerate(rooms)}
    for day_list in regular:
        day_list.sort(key=lambda r: room_order.get(r, 999))

    return regular, star


def distribute_ground_stars(rooms, dates_meta):
    """Distribute common-hall star cleans evenly on non-dustbin days (not Sun/Wed)."""
    num_days = len(dates_meta)
    star = [''] * num_days
    if not rooms or not num_days:
        return star

    def is_dustbin_day(idx):
        return dates_meta[idx]['day_name_en'] in ('Sunday', 'Wednesday')

    for r_idx, room in enumerate(rooms):
        target = int((r_idx + 0.5) * num_days / len(rooms))
        placed = False
        for delta in range(num_days):
            for cand in (target + delta, target - delta):
                if 0 <= cand < num_days and not star[cand] and not is_dustbin_day(cand):
                    star[cand] = room
                    placed = True
                    break
            if placed:
                break
    return star
