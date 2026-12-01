import 'package:flutter/foundation.dart';
import 'package:get_it/get_it.dart';
import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import '../../data/api/api_client.dart';
import '../../data/api/auth_interceptor.dart';
import '../../data/repositories/auth_repository.dart';
import '../../data/repositories/music_repository.dart';
import '../../data/repositories/recommendation_repository.dart';
import '../../presentation/blocs/auth/auth_bloc.dart';
import '../../presentation/blocs/player/player_bloc.dart';
import '../../presentation/blocs/home/home_cubit.dart';
import '../../presentation/blocs/search/search_cubit.dart';
import '../constants/api_constants.dart';
import '../events/library_refresh_bus.dart';

final getIt = GetIt.instance;

Future<void> configureDependencies() async {
  // Storage
  getIt.registerLazySingleton<FlutterSecureStorage>(
    () => const FlutterSecureStorage(),
  );

  // Dio
  final dio = Dio(
    BaseOptions(
      baseUrl: ApiConstants.baseUrl,
      connectTimeout: const Duration(seconds: 15),
      receiveTimeout: const Duration(seconds: 60),
      headers: {'Content-Type': 'application/json'},
    ),
  );
  dio.interceptors.add(AuthInterceptor(getIt<FlutterSecureStorage>(), dio));
  dio.interceptors.add(
    LogInterceptor(
      requestBody: true,
      responseBody: true,
      logPrint: (obj) => debugPrint('$obj'), // Replace with logger in prod
    ),
  );
  getIt.registerLazySingleton<Dio>(() => dio);

  // API Client
  getIt.registerLazySingleton<ApiClient>(() => ApiClient(getIt<Dio>()));

  // Repositories
  getIt.registerLazySingleton<AuthRepository>(
    () => AuthRepository(getIt<ApiClient>(), getIt<FlutterSecureStorage>()),
  );
  getIt.registerLazySingleton<MusicRepository>(
    () => MusicRepository(getIt<ApiClient>()),
  );
  getIt.registerLazySingleton<RecommendationRepository>(
    () => RecommendationRepository(getIt<ApiClient>()),
  );

  // BLoCs
  getIt.registerFactory<AuthBloc>(
    () => AuthBloc(getIt<AuthRepository>()),
  );
  // Single global player — must be singleton so all screens share one AudioPlayer.
  getIt.registerLazySingleton<PlayerBloc>(
    () => PlayerBloc(musicRepository: getIt<MusicRepository>()),
  );
  getIt.registerFactory<HomeCubit>(
    () =>
        HomeCubit(getIt<RecommendationRepository>(), getIt<MusicRepository>()),
  );
  getIt.registerFactory<SearchCubit>(
    () => SearchCubit(getIt<MusicRepository>()),
  );

  // App events
  getIt.registerLazySingleton<LibraryRefreshBus>(LibraryRefreshBus.new);
}
