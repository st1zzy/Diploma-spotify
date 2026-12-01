# Analytics Specification (Phase 1)

## Goals
- Добавить production-подобный analytics слой для дипломного проекта.
- Обеспечить быстрые ответы API за счет SQL оптимизации и Redis cache.
- Устранить зависимость от шумных stream-метрик.

## API Contracts

Base prefix: `/api/v1/analytics`

### 1) GET `/top-tracks`
Query params:
- `window`: `24h | 7d | 30d` (default `7d`)
- `limit`: `1..100` (default `20`)
- `genre`: optional string

Response:
```json
{
  "window": "7d",
  "generated_at": "2026-03-16T12:00:00Z",
  "items": [
    {
      "track_id": "uuid",
      "title": "Track",
      "artist_name": "Artist",
      "plays": 12345,
      "unique_users": 2345,
      "avg_listen_ratio": 0.71
    }
  ]
}
```

### 2) GET `/top-artists`
Query params:
- `window`: `24h | 7d | 30d`
- `limit`: `1..100`
- `genre`: optional

Response:
```json
{
  "window": "7d",
  "items": [
    {
      "artist_id": "uuid",
      "name": "Artist",
      "plays": 8899,
      "unique_listeners": 1500,
      "tracks_in_top": 8
    }
  ]
}
```

### 3) GET `/trending`
Query params:
- `window`: `3h | 24h` (default `24h`)
- `limit`: `1..100`

Response:
```json
{
  "window": "24h",
  "algorithm_version": "v1",
  "items": [
    {
      "track_id": "uuid",
      "title": "Track",
      "artist_name": "Artist",
      "trend_score": 243.7,
      "plays_24h": 1500,
      "growth_vs_prev_24h": 1.63
    }
  ]
}
```

### 4) GET `/user-stats`
Query params:
- `days`: `7..365` (default `30`)

Response:
```json
{
  "days": 30,
  "totals": {
    "listening_seconds": 123456,
    "listens": 1789,
    "unique_tracks": 456,
    "likes": 112,
    "playlists": 14
  },
  "top_genres": [{"genre": "rock", "count": 123}],
  "top_artists": [{"artist_id": "uuid", "name": "Artist", "count": 85}],
  "activity_daily": [{"date": "2026-03-16", "count": 34, "duration": 9021}]
}
```

### 5) GET `/genre-distribution`
Query params:
- `window`: `24h | 7d | 30d`
- `scope`: `global | user` (default `global`)

Response:
```json
{
  "window": "7d",
  "scope": "global",
  "items": [
    {"genre": "pop", "plays": 5000, "share": 0.22}
  ]
}
```

## SQL Strategies

### Top Tracks (windowed aggregate)
```sql
WITH window_events AS (
  SELECT h.track_id, h.user_id, h.duration_listened
  FROM user_listening_history h
  WHERE h.listened_at >= now() - interval '7 day'
)
SELECT
  t.id AS track_id,
  t.title,
  a.name AS artist_name,
  count(*) AS plays,
  count(DISTINCT we.user_id) AS unique_users,
  avg(
    CASE
      WHEN t.duration > 0 THEN LEAST(we.duration_listened / t.duration, 1.0)
      ELSE 0
    END
  ) AS avg_listen_ratio
FROM window_events we
JOIN tracks t ON t.id = we.track_id
JOIN artists a ON a.id = t.artist_id
GROUP BY t.id, t.title, a.name
ORDER BY plays DESC
LIMIT :limit;
```

### Trending (velocity score)
```sql
WITH cur AS (
  SELECT track_id, count(*) AS plays_cur, count(DISTINCT user_id) AS users_cur
  FROM user_listening_history
  WHERE listened_at >= now() - interval '24 hour'
  GROUP BY track_id
),
prev AS (
  SELECT track_id, count(*) AS plays_prev
  FROM user_listening_history
  WHERE listened_at >= now() - interval '48 hour'
    AND listened_at < now() - interval '24 hour'
  GROUP BY track_id
)
SELECT
  t.id AS track_id,
  t.title,
  a.name AS artist_name,
  (cur.plays_cur * 1.0 + cur.users_cur * 1.5) / GREATEST(COALESCE(prev.plays_prev, 1), 1) AS trend_score,
  cur.plays_cur AS plays_24h,
  (cur.plays_cur::numeric / GREATEST(COALESCE(prev.plays_prev, 1), 1)) AS growth_vs_prev_24h
FROM cur
JOIN tracks t ON t.id = cur.track_id
JOIN artists a ON a.id = t.artist_id
LEFT JOIN prev ON prev.track_id = cur.track_id
ORDER BY trend_score DESC
LIMIT :limit;
```

### User Stats (fewer round-trips)
- Текущий `stats.py` делает несколько независимых запросов.
- Рекомендуется использовать CTE + `FILTER` агрегаты для totals в одном SQL.
- Daily activity и top lists оставлять отдельными запросами с индексной поддержкой.

## Redis Cache Plan

### Keys
- `analytics:top-tracks:{window}:{limit}:{genre}`
- `analytics:top-artists:{window}:{limit}:{genre}`
- `analytics:trending:{window}:{algo_version}:{limit}`
- `analytics:user-stats:{user_id}:{days}`
- `analytics:genre-distribution:{scope}:{window}:{user_id?}`

### TTL
- `trending`: 60-90 sec
- `top-tracks`, `top-artists`: 5-10 min
- `genre-distribution`: 10-30 min
- `user-stats`: 2-5 min

### Invalidation
- On new listening event: selective invalidate by window buckets.
- On like/unlike: invalidate `user-stats` and optional user-scoped analytics.
- On backfill/reprocessing: bump `algo_version` in key namespace.

## Metrics and SLO

### API SLO
- `p95` analytics endpoint latency < 250 ms (cache hit)
- `p95` analytics endpoint latency < 1200 ms (cache miss)
- Error rate < 1%

### Data Quality
- Cache freshness lag < TTL
- Event duplication rate < 0.5%
- Share sum for genre distribution in [0.99, 1.01]

### Product Metrics
- Daily active listeners
- Avg listening ratio
- Trending shelf CTR
- Recommendation-to-play conversion

## Implementation Notes (Phase 1)
- New module: `backend/app/api/analytics.py`
- Shared SQL helpers: `backend/app/services/analytics_service.py`
- Cache client wrapper: `backend/app/services/cache_service.py`
- DTO schemas: `backend/app/schemas/analytics.py`
- Existing `backend/app/api/stats.py` can be preserved and gradually re-routed.
