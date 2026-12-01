import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import '../../presentation/blocs/auth/auth_bloc.dart';
import '../../presentation/blocs/home/home_cubit.dart';
import '../../presentation/blocs/search/search_cubit.dart';
import '../di/injection.dart';
import '../../presentation/screens/auth/login_screen.dart';
import '../../presentation/screens/auth/register_screen.dart';
import '../../presentation/screens/main/main_screen.dart';
import '../../presentation/screens/home/home_screen.dart';
import '../../presentation/screens/search/search_screen.dart';
import '../../presentation/screens/search/genre_tracks_screen.dart';
import '../../presentation/screens/library/library_screen.dart';
import '../../presentation/screens/library/liked_tracks_screen.dart';
import '../../presentation/screens/profile/profile_screen.dart';
import '../../presentation/screens/settings/settings_screen.dart';
import '../../presentation/screens/track/track_detail_screen.dart';
import '../../presentation/screens/artist/artist_screen.dart';
import '../../presentation/screens/album/album_screen.dart';
import '../../presentation/screens/recognition/recognition_screen.dart';
import '../../presentation/screens/playlist/playlist_screen.dart';
import '../../presentation/screens/profile/listening_history_screen.dart';
import '../../presentation/screens/profile/stats_screen.dart';
import '../../presentation/screens/chat/chat_screen.dart';

final _rootNavigatorKey = GlobalKey<NavigatorState>();
final _shellNavigatorKey = GlobalKey<NavigatorState>();

final appRouter = GoRouter(
  navigatorKey: _rootNavigatorKey,
  initialLocation: '/home',
  redirect: (context, state) {
    final authState = context.read<AuthBloc>().state;
    final isLoggedIn = authState is AuthAuthenticated;
    final isAuthRoute = state.matchedLocation == '/login' ||
        state.matchedLocation == '/register';
    if (isLoggedIn && isAuthRoute) {
      return '/home';
    }
    return null;
  },
  routes: [
    // Auth routes
    GoRoute(
      path: '/login',
      builder: (context, state) => const LoginScreen(),
    ),
    GoRoute(
      path: '/register',
      builder: (context, state) => const RegisterScreen(),
    ),

    // Main shell with bottom navigation
    ShellRoute(
      navigatorKey: _shellNavigatorKey,
      builder: (context, state, child) => MainScreen(child: child),
      routes: [
        GoRoute(
          path: '/home',
          pageBuilder: (context, state) => NoTransitionPage(
            child: BlocProvider(
              create: (_) => getIt<HomeCubit>(),
              child: const HomeScreen(),
            ),
          ),
        ),
        GoRoute(
          path: '/search',
          pageBuilder: (context, state) => NoTransitionPage(
            child: BlocProvider(
              create: (_) => getIt<SearchCubit>(),
              child: const SearchScreen(),
            ),
          ),
        ),
        GoRoute(
          path: '/library',
          pageBuilder: (context, state) => const NoTransitionPage(
            child: LibraryScreen(),
          ),
        ),
        GoRoute(
          path: '/profile',
          pageBuilder: (context, state) => const NoTransitionPage(
            child: ProfileScreen(),
          ),
        ),
        GoRoute(
          path: '/settings',
          pageBuilder: (context, state) => const NoTransitionPage(
            child: SettingsScreen(),
          ),
        ),
        GoRoute(
          path: '/liked',
          pageBuilder: (context, state) => const NoTransitionPage(
            child: LikedTracksScreen(),
          ),
        ),
      ],
    ),

    // Detail routes
    GoRoute(
      path: '/track/:id',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => TrackDetailScreen(
        trackId: state.pathParameters['id']!,
      ),
    ),
    GoRoute(
      path: '/artist/:id',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => ArtistScreen(
        artistId: state.pathParameters['id']!,
      ),
    ),
    GoRoute(
      path: '/album/:id',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => AlbumScreen(
        albumId: state.pathParameters['id']!,
      ),
    ),
    GoRoute(
      path: '/playlist/:id',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => PlaylistScreen(
        playlistId: state.pathParameters['id']!,
      ),
    ),
    GoRoute(
      path: '/recognition',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => const RecognitionScreen(),
    ),
    GoRoute(
      path: '/listening-history',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => const ListeningHistoryScreen(),
    ),
    GoRoute(
      path: '/stats',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => const StatsScreen(),
    ),
    GoRoute(
      path: '/chat',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => const ChatScreen(),
    ),
    GoRoute(
      path: '/genre/:name',
      parentNavigatorKey: _rootNavigatorKey,
      builder: (context, state) => GenreTracksScreen(
        genre: Uri.decodeComponent(state.pathParameters['name']!),
      ),
    ),
  ],
);
