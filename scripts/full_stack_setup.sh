#!/usr/bin/env bash
# Полный подъём backend + инфраструктуры и миграции БД.
# Использование: из корня репозитория: bash scripts/full_stack_setup.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "==> Docker Compose: сборка и запуск всех сервисов (API, Postgres, Redis, MinIO, Celery, pgAdmin)..."
docker compose up -d --build

echo "==> Ожидание готовности API..."
ok=0
for _ in $(seq 1 45); do
  if curl -sf "http://localhost:8000/health" >/dev/null 2>&1; then
    ok=1
    break
  fi
  sleep 2
done
if [[ "$ok" -ne 1 ]]; then
  echo "Ошибка: backend не ответил на http://localhost:8000/health за ~90 с. Смотрите: docker compose logs backend"
  exit 1
fi

echo "==> Миграции Alembic..."
docker compose exec -T backend alembic upgrade head

echo ""
LAN_IP=$(hostname -I 2>/dev/null | awk '{print $1}')
[ -z "$LAN_IP" ] && LAN_IP="<ваш_LAN_IP>"

echo "Готово. Сервисы:"
echo "  API:         http://localhost:8000/docs"
echo "  API (LAN):   http://${LAN_IP}:8000/docs"
echo "  MinIO UI:    http://localhost:9001  (minioadmin / minioadmin)"
echo "  pgAdmin:     http://localhost:5050  (admin@admin.com / admin)"
echo ""
echo "Чтобы работал ИИ-чат: создайте .env в корне с OPENROUTER_API_KEY=... и выполните:"
echo "  docker compose up -d backend"
echo ""
echo "Каталог и отпечатки для распознавания (если есть MP3 в backend/import-audio):"
echo "  docker compose exec backend python scripts/import_from_audio_folder.py"
echo ""
echo "=== Мобильный клиент без провода (телефон в одной Wi-Fi сети с ПК) ==="
echo ""
echo "1. Собрать APK с вашим LAN IP:"
echo "   cd mobile && flutter build apk --dart-define=API_BASE_URL=http://${LAN_IP}:8000/api/v1"
echo ""
echo "2. Установить на телефон:"
echo "   adb install build/app/outputs/flutter-apk/app-release.apk"
echo ""
echo "3. Или запустить в debug-режиме (горячая перезагрузка через Wi-Fi):"
echo "   cd mobile && flutter run --dart-define=API_BASE_URL=http://${LAN_IP}:8000/api/v1"
echo ""
echo "4. Проверить доступность API с телефона:"
echo "   curl http://${LAN_IP}:8000/api/v1/tracks/genres"
