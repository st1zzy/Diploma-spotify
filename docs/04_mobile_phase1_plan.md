# Flutter Phase 1 Plan (Analytics + Mobile Priority)

## Goal
- Повысить надежность mobile-клиента для production-подобного поведения.
- Убрать критичные риски в auth/player.
- Стабилизировать UX и производительность без большого рефакторинга всего приложения.

## Phase 1 Scope (1-2 weeks)

### Stream A: Auth Refresh Robustness
Target files:
- `mobile/lib/data/api/auth_interceptor.dart`
- `mobile/lib/core/router/app_router.dart`
- `mobile/lib/presentation/blocs/auth/auth_bloc.dart`

Tasks:
1. Ввести single-flight refresh:
   - mutex/completer для одного refresh на все параллельные 401.
   - очередь pending запросов на время refresh.
2. Исключить рекурсивные retry сценарии:
   - refresh-запрос не должен проходить через тот же retry-контур.
3. Единый failover:
   - при refresh failure -> logout event + deterministic redirect на login.
4. Telemetry:
   - счетчики `refresh_success`, `refresh_failed`, `retry_count`.

Acceptance criteria:
- Нет каскадных 401/refresh storm при истечении токена.
- После logout/login роутинг стабилен и воспроизводим.

### Stream B: Player State and Performance
Target files:
- `mobile/lib/presentation/blocs/player/player_bloc.dart`
- `mobile/lib/presentation/widgets/mini_player.dart`
- `mobile/lib/presentation/screens/track/track_detail_screen.dart`

Tasks:
1. Управление подписками:
   - хранить `StreamSubscription` для position/playerState streams.
   - гарантированная отмена в `close()`.
2. Emission strategy:
   - перестать эмитить тяжелый state без throttle на каждую микропозицию.
   - перейти к event-driven update с throttling (например 200-500 ms).
3. UI rebuild reduction:
   - `BlocSelector`/селективные подписки для progress/time-only widgets.
4. Seek strategy:
   - использовать `onChangeEnd` для реального seek запроса;
   - локальный preview progress при drag.

Acceptance criteria:
- Снижение лишних rebuild в mini player/detail screen.
- Smooth seek без фризов при быстрой перемотке.

### Stream C: UX and State Consistency
Target files:
- `mobile/lib/presentation/screens/home/home_screen.dart`
- `mobile/lib/presentation/screens/recognition/recognition_screen.dart`
- `mobile/lib/data/api/api_client.dart`
- `mobile/lib/data/repositories/music_repository.dart`

Tasks:
1. Обработки ошибок:
   - заменить сырые `e.toString()` на user-friendly messages + retry CTA.
2. Image performance:
   - стандартизировать `CachedNetworkImage` для обложек/аватаров.
3. Playback analytics hook:
   - корректно отправлять `recordListeningEvent` по milestone событиям.
4. Mood taxonomy fix:
   - синхронизировать mood names с backend словарем.

Acceptance criteria:
- Меньше визуальных дерганий на изображениях.
- События прослушивания отражают реальный playback lifecycle.

## Refactoring Boundaries (Not in Phase 1)
- Полный переход всех экранов на BLoC.
- Введение полноценного domain слоя.
- Offline download manager и продвинутая queue orchestration.

## Risks
- Изменение player emission логики может повлиять на поведение прогресс-бара.
- Auth interceptor refactor затрагивает все API-вызовы.
- Нужны regression tests на login/refresh/playback.

## Testing Plan
- Unit tests:
  - auth interceptor single-flight behavior
  - player bloc subscriptions and seek events
- Widget/integration:
  - token expiry during active app session
  - playback start/pause/seek/next flow
  - recognition screen cancellation and errors

## Deliverables
1. Stabilized auth refresh flow.
2. Player bloc lifecycle-safe subscriptions.
3. Reduced UI rebuild pressure in player surfaces.
4. Improved user-facing error handling and image loading behavior.
