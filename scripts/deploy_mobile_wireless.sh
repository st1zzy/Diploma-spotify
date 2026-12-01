#!/usr/bin/env bash
# Собрать и установить APK на подключенный (даже через Wi-Fi) Android-телефон.
# После установки приложение работает автономно по LAN — кабель больше не нужен.
#
# Первый запуск (с кабелем, один раз):
#   bash scripts/deploy_mobile_wireless.sh
#
# Далее можно настроить wireless ADB (телефон на USB):
#   adb tcpip 5555
#   adb connect <IP_ТЕЛЕФОНА>:5555
#   # Отключаете кабель — ADB работает по Wi-Fi
#   bash scripts/deploy_mobile_wireless.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MOBILE="$ROOT/mobile"

LAN_IP=$(hostname -I 2>/dev/null | awk '{print $1}')
if [ -z "$LAN_IP" ]; then
  echo "Не удалось определить LAN IP. Укажите вручную:"
  echo "  API_IP=192.168.x.x bash $0"
  exit 1
fi
API_IP="${API_IP:-$LAN_IP}"
API_URL="http://${API_IP}:8000/api/v1"

echo "==> LAN IP: ${API_IP}"
echo "==> API URL: ${API_URL}"
echo ""

echo "==> Проверяю доступность backend..."
if ! curl -sf "http://${API_IP}:8000/api/v1/tracks/genres" >/dev/null 2>&1; then
  echo "ВНИМАНИЕ: backend не отвечает на http://${API_IP}:8000"
  echo "Убедитесь, что docker compose up -d выполнен."
fi

echo "==> Сборка APK..."
cd "$MOBILE"
flutter build apk --dart-define="API_BASE_URL=${API_URL}" 2>&1 | tail -5

APK="$MOBILE/build/app/outputs/flutter-apk/app-release.apk"
if [ ! -f "$APK" ]; then
  echo "Ошибка: APK не найден — $APK"
  exit 1
fi

echo ""
echo "==> Установка на устройство..."
adb install -r "$APK"

echo ""
echo "Готово! Приложение установлено."
echo "Теперь можете отключить USB — приложение работает по Wi-Fi."
echo ""
echo "Для wireless ADB в будущем (один раз с кабелем):"
echo "  adb tcpip 5555"
echo "  adb connect <IP_телефона>:5555"
echo "  # Далее кабель не нужен даже для установки новых сборок"
