# Architecture Audit Report (As-Is)

## Scope
- Backend: FastAPI, Celery, Redis, MinIO integration
- Data: PostgreSQL schema, indexes, query patterns
- ML: recommendations, NLP pipeline, fingerprinting
- Streaming and recognition paths
- Mobile app architecture and player lifecycle

## Executive Summary
- Текущая система уже демонстрирует хороший дипломный уровень по широте: streaming, recsys, NLP, recognition, mobile.
- Главные блокеры production-grade уровня: качество событий прослушивания, streaming-through-backend, O(N) алгоритмы на горячих путях, недостаток observability и security hardening.
- Приоритет первой итерации выбран верно: `analytics + mobile` дают максимальный эффект в качестве продукта и презентации.

## As-Is Architecture

```mermaid
flowchart LR
  mobileClient[FlutterMobile] --> apiGateway[FastAPIApp]
  apiGateway --> pg[(PostgreSQL)]
  apiGateway --> redis[(Redis)]
  apiGateway --> minio[(MinIOS3)]
  apiGateway --> celeryQueue[CeleryBroker]
  celeryQueue --> workers[CeleryWorkers]
  workers --> mlPipeline[MLPipelines]
  mlPipeline --> pg
  mlPipeline --> minio
```

Key paths:
- API entrypoint: `backend/app/main.py`
- Streaming: `backend/app/api/streaming.py`
- Recsys: `backend/app/ml/recommender.py`
- NLP: `backend/app/ml/nlp_analyzer.py`
- Fingerprinting: `backend/app/ml/fingerprint.py`
- Recognition endpoint: `backend/app/api/recognition.py`
- Async jobs: `backend/app/celery_app.py`
- DB migration baseline: `backend/alembic/versions/001_initial.py`
- Mobile player/auth: `mobile/lib/presentation/blocs/player/player_bloc.dart`, `mobile/lib/data/api/auth_interceptor.dart`

## Findings by Priority

### P0 (Critical)
1. **Секреты в репозитории/compose**
   - `docker-compose.yml` содержит пароли/ключи/секреты.
   - Риск: компрометация среды, несоответствие best practices.
2. **Streaming bottleneck через backend**
   - Streaming path в `backend/app/api/streaming.py` проксирует S3 через API.
   - Риск: API становится узким местом по bandwidth/latency.
3. **Некорректная метрика прослушиваний**
   - `play_count` и history увеличиваются на stream/range запросах.
   - Риск: аналитика и рекомендации учатся на шумных данных.
4. **Recognition full-scan**
   - `backend/app/api/recognition.py` загружает все fingerprints и матчинг выполняется в Python.
   - Риск: деградация latency на росте каталога.
5. **Mobile auth race**
   - В refresh токен-потоке возможны параллельные refresh-сценарии.
   - Риск: каскадные 401, нестабильный UX.

### P1 (High)
1. **O(N) scoring в recommendations**
   - `backend/app/ml/recommender.py` сканирует все vectors при запросе.
2. **Смешение async/sync I/O**
   - Sync boto3 + блокирующие операции в async-пути.
3. **Неполный range handling**
   - Упрощенный parser в streaming endpoint.
4. **Low observability**
   - Нет метрик/трейсинга/correlation-id/readiness checks.
5. **Мобильный state management mixed style**
   - Сочетание BLoC и setState в критичных экранах.

### P2 (Medium)
1. **Техдолг зависимостей**
   - Есть пакеты, не используемые полноценно (`implicit`, `aioboto3`, `aioredis`).
2. **Feature/version governance**
   - Недостаточно MLOps-атрибутов (model_version, feature_version, run_id).
3. **UX полировка**
   - Нужны улучшения player UX, retry policies, image caching consistency.

## Over-Engineering / Under-Engineering Balance

### Over-Engineering Signals
- Заявлен ALS в описании рекомендатора, но фактически используется более простая эвристика overlap.
- Тяжелый ML stack подключен в одном backend контуре без четкого resource isolation.

### Under-Engineering Signals
- Нет формализованного analytics слоя под high-scale запросы.
- Нет единых событий playback quality (`play_start`, `play_30s`, `play_complete`, `skip`).
- Нет A/B и offline/online evaluation контура.

## Performance Bottlenecks
- Streaming через API процесс и sync read loop.
- Recognition matching O(N * window) в Python.
- Recsys retrieval O(N) по трекам на request path.
- Search смешивает `ILIKE` и FTS без trigram стратегии для массовых запросов.

## Missing Features (High-Impact for Diploma Defense)
- Полноценный analytics API suite (`top-tracks`, `top-artists`, `trending`, `genre-distribution`).
- A/B testing и experiment registry для recommender.
- Offline evaluation dashboard (Recall@K, NDCG@K, coverage, diversity).
- Drift monitoring для NLP и rec features.
- Data ingestion orchestrator (`yt-dlp` pipeline) с quality gates.

## Recommended Target Principles
- Разделить hot-path serving и heavy processing.
- Перейти к event-driven метрикам слушания.
- Ввести cache-first analytics.
- Для recsys: two-stage retrieval/ranking.
- Для mobile: единый state contract + robust auth refresh.

## Acceptance Criteria for This Audit
- Есть подтвержденный список рисков P0/P1/P2.
- Риски привязаны к конкретным файлам и runtime эффектам.
- Определен вектор первой итерации (`analytics + mobile`) с измеримым impact.
