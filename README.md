# Music Streaming Service

Полнофункциональный музыкальный стриминговый сервис с системой рекомендаций, анализом текстов песен и распознаванием аудио.

## Архитектура

```
├── backend/              # FastAPI + Python
│   ├── app/
│   │   ├── api/          # REST API роутеры
│   │   ├── core/         # Конфигурация, безопасность, зависимости
│   │   ├── db/           # Database setup
│   │   ├── models/       # SQLAlchemy модели
│   │   ├── schemas/      # Pydantic схемы
│   │   ├── ml/           # ML модули (NLP, рекомендации, fingerprinting)
│   │   └── services/     # Внешние сервисы (S3)
│   ├── alembic/          # Миграции
│   └── tests/            # Тесты
├── mobile/               # Flutter клиент
│   └── lib/
│       ├── core/         # Тема, роутер, DI, константы
│       ├── data/         # API клиент, модели, репозитории
│       └── presentation/ # BLoC, экраны, виджеты
└── docker-compose.yml    # Инфраструктура
```

## Стек технологий

### Backend
- **FastAPI** — асинхронный REST API
- **PostgreSQL 16** — основная БД
- **SQLAlchemy 2.0** (async) — ORM
- **Alembic** — миграции
- **Redis** — кэш + брокер Celery
- **MinIO** — S3-совместимое хранилище аудиофайлов
- **Celery** — фоновые задачи (анализ текстов, генерация отпечатков)
- **JWT** (access + refresh) — аутентификация

### ML / AI
- **Transformers** — sentiment analysis (`cardiffnlp/twitter-roberta-base-sentiment`)
- **KeyBERT** — извлечение ключевых слов
- **Scikit-learn** — content-based рекомендации (TF-IDF, cosine similarity)
- **Chromaprint / fpcalc** — аудио отпечатки (Shazam-like распознавание)
- **librosa** — обработка аудио

### Mobile (Flutter)
- **flutter_bloc** — управление состоянием
- **go_router** — навигация
- **dio** — HTTP клиент с JWT interceptor
- **just_audio** — аудио плеер
- **record** — запись с микрофона
- **get_it** — dependency injection

## Основные фичи

1. **Аудио стриминг** — HTTP Range requests, потоковое воспроизведение
2. **Гибридные рекомендации** — content-based + collaborative filtering
3. **NLP анализ текстов** — sentiment, темы, ключевые слова, эмоции
4. **Распознавание песен** — запись фрагмента → поиск по аудио отпечаткам
5. **Полнотекстовый поиск** — PostgreSQL tsvector (RU + EN)
6. **Плейлисты** — CRUD, добавление/удаление треков
7. **Рекомендации по настроению** — happy, sad, energetic, chill, romantic, dark

## Быстрый старт

### Требования
- Docker + Docker Compose
- Flutter SDK 3.x+

### Запуск backend

```bash
# Клонировать и запустить
docker-compose up -d --build

# Проверить
curl http://localhost:8000/health

# Выполнить миграцию
docker-compose exec backend alembic upgrade head
```

Сервисы:
- **API**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs
- **MinIO Console**: http://localhost:9001 (admin/admin123)
- **PostgreSQL**: localhost:5432
- **Redis**: localhost:6379

### Запуск Flutter

```bash
cd mobile
flutter pub get
flutter run
```

> Для работы на Android эмуляторе API по умолчанию доступен через `10.0.2.2:8000`.
> Для iOS — `localhost:8000`.

## API Endpoints

### Auth
| Метод | URL | Описание |
|-------|-----|----------|
| POST | `/api/v1/auth/register` | Регистрация |
| POST | `/api/v1/auth/login` | Вход |
| POST | `/api/v1/auth/refresh` | Обновление токена |
| GET | `/api/v1/auth/me` | Текущий пользователь |

### Tracks
| Метод | URL | Описание |
|-------|-----|----------|
| GET | `/api/v1/tracks` | Список треков |
| GET | `/api/v1/tracks/{id}` | Трек по ID |
| POST | `/api/v1/tracks` | Загрузить трек |
| GET | `/api/v1/tracks/{id}/stream` | Стриминг аудио |
| POST | `/api/v1/tracks/{id}/like` | Лайк |

### Search & Recommendations
| Метод | URL | Описание |
|-------|-----|----------|
| GET | `/api/v1/search?q=...` | Поиск |
| GET | `/api/v1/recommendations` | Персональные рекомендации |
| GET | `/api/v1/recommendations/mood?mood=happy` | По настроению |
| GET | `/api/v1/recommendations/similar/{id}` | Похожие треки |

### Lyrics & Recognition
| Метод | URL | Описание |
|-------|-----|----------|
| GET | `/api/v1/tracks/{id}/lyrics` | Текст песни |
| GET | `/api/v1/tracks/{id}/lyrics/analysis` | NLP анализ |
| POST | `/api/v1/recognition/identify` | Распознать аудио |

## Переменные окружения

Основные переменные задаются в `docker-compose.yml`:

```env
DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/musicdb
REDIS_URL=redis://redis:6379/0
S3_ENDPOINT=http://minio:9000
S3_ACCESS_KEY=minioadmin
S3_SECRET_KEY=minioadmin123
JWT_SECRET_KEY=your-secret-key-change-in-prod
```

## Структура ML

### Рекомендации
- **Feature Vector** (34-мерный): жанр (one-hot), BPM, sentiment, темы, длительность
- **Content-based**: косинусное сходство профиля пользователя и треков
- **Collaborative**: overlap-based user similarity
- **Hybrid**: адаптивный α (cold start → content-based, активные → 50/50)

### NLP Анализ
- **Sentiment**: positive / neutral / negative (transformers pipeline)
- **Keywords**: KeyBERT extraction (top-10)
- **Topics**: rule-based detection (10 категорий)
- **Emotions**: 8 базовых эмоций (joy, sadness, anger, fear, love, surprise, disgust, anticipation)

### Audio Fingerprinting
- **Спектральные пики (Shazam-like)** — основной метод: STFT → локальные максимумы спектрограммы → хэши пар пиков `(f1, f2, Δt)` → голосование по согласованному сдвигу во времени
- Решение о совпадении: ≥ 8 согласованных голосов и отрыв от второго кандидата минимум в 3 раза (иначе «не распознано», без угадывания)
- **Chromaprint/fpcalc** — запасной метод (Hamming distance с выравниванием)

Устойчивость к шуму (`scripts/benchmark_recognition.py`: 15 реальных треков, 10-секундные фрагменты: 550 запросов к 11 трекам в индексе и 200 запросов незнакомых треков для оценки ложных срабатываний):

| Условие записи | Было | Стало |
|---|---|---|
| Чистая запись | 96% | 100% |
| Белый шум, SNR 5 дБ | 18% | 95% |
| Белый шум, SNR 0 дБ | 4% | 62% |
| Розовый шум, SNR 0 дБ | 18% | 89% |
| Фоновая музыка, SNR 0 дБ | 29% | 84% |
| Телефонная полоса + шум 10 дБ | 58% | 100% |
| Комната (реверберация) + шум 5 дБ | 0% | 93% |
| **Среднее по 10 условиям** | **38%** | **92%** |

Неверных ответов и ложных срабатываний на незнакомых треках: 0 в обоих вариантах.

После изменения параметров отпечатков нужно пересчитать индекс:

```bash
cd backend && python -m scripts.reindex_spectral_hashes
```

## Тесты

```bash
cd backend
python -m pytest                              # unit + end-to-end тесты (нужен ffmpeg)
python -m scripts.benchmark_recognition       # бенчмарк распознавания под шумом
```

- `tests/test_spectral_fingerprint.py` — матчинг хэшей, распознавание синтетических треков с шумом
- `tests/test_chromaprint_matching.py` — Chromaprint-матчинг, слияние кандидатов
- `tests/test_recommender.py` — векторы признаков, content-based (precision@k), collaborative, hybrid, «Моя волна»
