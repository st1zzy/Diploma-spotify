# Multi-Phase Roadmap (After Phase 1)

## Planning Assumptions
- Phase 1 закрывает `analytics + mobile hardening`.
- Дальше фокус смещается на масштаб, ML-качество и эксплуатационную зрелость.
- Горизонт: 6-10 недель (Phase 2 + Phase 3).

## Roadmap Overview

```mermaid
flowchart LR
  phase1[Phase1AnalyticsMobile] --> phase2[Phase2CoreScale]
  phase2 --> phase3[Phase3MLDepthOps]
  phase3 --> defense[DiplomaDefenseReady]
```

## Phase 2: Core Scale and Serving (Weeks 3-6)

### 2.1 Backend and Streaming
Tasks:
- Перевести streaming на signed URL/short-lived token flow.
- Подключить CDN слой перед S3/MinIO (или эмуляцию через edge reverse proxy).
- Убрать heavy sync I/O из async-request path.

Done criteria:
- `p95` stream start latency < 400 ms (cache warm).
- API bandwidth load на streaming endpoint снижен минимум на 70%.

### 2.2 Event Quality and Data Contracts
Tasks:
- Ввести event types: `play_start`, `play_30s`, `play_complete`, `skip`.
- Перестроить инкремент play_count только на валидных playback milestones.
- Ввести idempotency key для событий.

Done criteria:
- Дубликаты listening events < 0.5%.
- Метрики analytics/recsys стабильны при повторных запросах/seek.

### 2.3 Recommendation Retrieval Upgrade
Tasks:
- Миграция хранения embeddings к `pgvector`.
- ANN retrieval top-K + lightweight ranker.
- Redis cache для rec shelves.

Done criteria:
- `p95` `/recommendations` < 250 ms (cache hit), < 900 ms (miss).
- Каталог 1M треков обслуживается без O(N) деградации.

### 2.4 Recognition Pipeline Improvement
Tasks:
- Candidate generation перед fine matching.
- Параллелизация matching и ограничение top-K candidates.
- Нормализация/денойзинг query audio.

Done criteria:
- `p95` recognition latency < 2 sec на целевом наборе.
- Recall@1/Recall@5 лучше baseline на контрольном тестсете.

## Phase 3: ML Depth, Ingestion, and Ops (Weeks 7-10)

### 3.1 NLP Production Pipeline
Tasks:
- Async orchestration (Celery queues by workload type).
- BERTopic + KeyBERT versioned outputs.
- language detection + cleaning normalization chain.
- model/feature version columns in DB.

Done criteria:
- Повторяемость NLP результатов по `model_version`.
- Очереди NLP не блокируют остальные задачи.

### 3.2 Dataset Builder (`yt-dlp`) Pipeline
Tasks:
- Automated ingestion service:
  1) search sources
  2) download audio (`yt-dlp`)
  3) normalize/convert to mp3
  4) metadata extract
  5) upload to MinIO
  6) lyrics fetch
  7) save to Postgres
  8) trigger NLP + fingerprint tasks
- Retry + dead-letter strategy.

Done criteria:
- End-to-end ingestion success rate > 90% на batch jobs.
- Полный аудиторский лог pipeline run с traceable statuses.

### 3.3 Experimentation and Evaluation
Tasks:
- Offline metrics: Recall@K, NDCG@K, diversity, novelty, coverage.
- Online experiment framework (A/B assignment + exposure logging).
- Drift мониторинг для ключевых признаков NLP/recsys.

Done criteria:
- Есть регулярный eval report per model version.
- Запущен минимум один controlled experiment.

### 3.4 Production Operations and Security
Tasks:
- Secrets management (no secrets in repo/compose).
- Structured logging + tracing + metrics dashboards.
- Health/readiness checks for DB/Redis/S3/Celery.
- Alerting for queue lag, API error spikes, recognition latency.

Done criteria:
- SLO dashboard доступен и содержит ключевые сервисные метрики.
- Incident playbook для 3 критичных сценариев.

## What to Simplify (Avoid Overengineering)
- Не строить отдельный microservice на каждую ML-функцию на этом этапе.
- Не внедрять сложный feature store до стабилизации event contract.
- Не добавлять deep models в ранжирование до появления reliable offline/online eval.
- Сначала deterministic pipelines и quality gates, затем advanced modeling.

## Defense-Oriented Deliverables
1. Архитектурная диаграмма as-is vs to-be.
2. Метрики до/после (latency, error rate, rec quality, recognition latency).
3. SQL optimization evidence (`EXPLAIN ANALYZE` snapshots).
4. Демо сценарии:
   - streaming seek
   - mood/personalized recs
   - lyrics NLP insights
   - song recognition
   - analytics dashboards

## Final Readiness Checklist
- Backend scale path подтвержден и частично реализован.
- Analytics API production-like и кэшируется.
- Recsys и recognition не имеют явных O(N) bottlenecks на request path.
- Mobile UX устойчив к токенам/сети/плееру.
- Есть четкий narrative для дипломной защиты: проблема -> архитектура -> метрики -> результат.
