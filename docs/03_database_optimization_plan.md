# PostgreSQL Optimization Plan (Millions-Scale)

## Objectives
- Ускорить hot queries для streaming/recommendations/analytics/search.
- Подготовить схему к росту до миллионов треков и сотен миллионов listening events.
- Повысить качество связей и целостности данных.

## Current Gaps
- Недостаток композитных индексов под временные/агрегационные выборки.
- Отсутствует партиционирование `user_listening_history`.
- `feature_vector` хранится как JSONB без ANN индекса.
- Поиск смешивает `ILIKE`/FTS без trigram индексов для title/name.

## Index Package (Phase 1)

### Listening / Analytics
```sql
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_ulh_user_listened_at
  ON user_listening_history (user_id, listened_at DESC);

CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_ulh_track_listened_at
  ON user_listening_history (track_id, listened_at DESC);

CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_ulh_listened_at
  ON user_listening_history (listened_at DESC);
```

### Recommendation / Likes
```sql
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_user_likes_track_id
  ON user_likes (track_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_user_likes_user_created_at
  ON user_likes (user_id, created_at DESC);
```

### Ranking / Catalog
```sql
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_tracks_play_count_desc
  ON tracks (play_count DESC);

CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_tracks_like_count_desc
  ON tracks (like_count DESC);

CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_tracks_artist_created
  ON tracks (artist_id, created_at DESC);
```

### Search (trigram)
```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_tracks_title_trgm
  ON tracks USING gin (title gin_trgm_ops);

CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_artists_name_trgm
  ON artists USING gin (name gin_trgm_ops);

CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_albums_title_trgm
  ON albums USING gin (title gin_trgm_ops);
```

## Query Optimization Recommendations

### 1) User Stats
- Свести scalar метрики в 1 SQL с CTE/FILTER.
- Daily activity и топы оставить отдельными запросами.
- Критерий: уменьшить round-trips с 7-9 до 3-4.

### 2) Recommendations
- Для `content_based_recommend` убрать full-scan vectors на request path.
- Target: pgvector + ANN retrieval.
- Временно: precomputed candidate pools per user segment.

### 3) Recognition
- Не грузить весь `audio_fingerprints`.
- Добавить candidate table/key-space для coarse filtering.
- Final matching запускать только на top-K candidates.

### 4) Search
- Разделить режимы:
  - короткие запросы/префиксы -> trigram
  - полнотекстовый смысл -> tsvector
- Добавить rank ordering (`ts_rank_cd`) в lyrics search.

## Relationship and Integrity Improvements

### Constraints
- Добавить ограничение уникальности fingerprint версии на трек:
```sql
ALTER TABLE audio_fingerprints
  ADD COLUMN IF NOT EXISTS fp_version smallint NOT NULL DEFAULT 1;

CREATE UNIQUE INDEX CONCURRENTLY IF NOT EXISTS uq_audio_fingerprint_track_version
  ON audio_fingerprints (track_id, fp_version);
```

### Event Quality
- Ввести отдельную event таблицу (Phase 2):
  - `play_start`, `play_30s`, `play_complete`, `skip`.
- Не использовать range-request как источник truth для play_count.

## Partitioning Strategy

### Primary candidate: `user_listening_history`
- Partition key: `listened_at` by month.
- Причина: time-window queries доминируют в analytics/trending.

Example:
```sql
-- Base partitioned table (Phase 2 migration)
CREATE TABLE user_listening_history_v2 (
  id uuid NOT NULL,
  user_id uuid NOT NULL,
  track_id uuid NOT NULL,
  listened_at timestamptz NOT NULL,
  duration_listened double precision NOT NULL DEFAULT 0,
  listen_count integer NOT NULL DEFAULT 1
) PARTITION BY RANGE (listened_at);
```

Partition policy:
- Hot partitions: последние 3 месяца.
- Warm: 3-12 месяцев.
- Cold/archive: >12 месяцев (cheap storage / compressed exports).

## Scale Targets
- `tracks`: 1M+
- `user_listening_history`: 500M+ events
- `audio_fingerprints`: 50M+ entries

Required practices:
- `EXPLAIN (ANALYZE, BUFFERS)` для каждого hot query.
- Autovacuum tuning for high-write tables.
- Periodic REINDEX for heavily updated indexes.
- Read replica for analytics-heavy traffic (Phase 3).

## Migration Plan
1. Добавить индексы CONCURRENTLY.
2. Включить query benchmarks до/после.
3. Добавить rolling cache на analytics endpoints.
4. Подготовить партиционирование v2 (dual-write optional).
5. Перевести analytics/trending на partition-aware queries.
