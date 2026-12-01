import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import '../../../core/utils/auth_guard.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../core/theme/app_theme.dart';
import '../../blocs/auth/auth_bloc.dart';
import '../../widgets/mini_player.dart';

class MainScreen extends StatelessWidget {
  final Widget child;

  const MainScreen({super.key, required this.child});

  int _currentIndex(BuildContext context) {
    final location = GoRouterState.of(context).matchedLocation;
    if (location.startsWith('/search')) return 1;
    if (location.startsWith('/library') || location.startsWith('/liked')) {
      return 2;
    }
    if (location.startsWith('/profile')) return 3;
    return 0;
  }

  @override
  Widget build(BuildContext context) {
    final index = _currentIndex(context);

    return Scaffold(
      body: GestureDetector(
        behavior: HitTestBehavior.translucent,
        onHorizontalDragEnd: (details) {
          final velocity = details.primaryVelocity ?? 0;
          if (index == 0 && velocity > 350) {
            context.push('/chat');
          }
        },
        child: child,
      ),
      bottomNavigationBar: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const MiniPlayer.detached(),
          const SizedBox(height: 6),
          NavigationBar(
            selectedIndex: index,
            onDestinationSelected: (i) {
              switch (i) {
                case 0:
                  context.go('/home');
                case 1:
                  context.go('/search');
                case 2:
                  context.go('/library');
                case 3:
                  final isLoggedIn =
                      context.read<AuthBloc>().state is AuthAuthenticated;
                  if (isLoggedIn) {
                    context.go('/profile');
                  } else {
                    showAuthRequiredDialog(
                      context,
                      message: context.t.signInToOpenProfile,
                    );
                  }
              }
            },
            backgroundColor: AppColors.cardBackground,
            indicatorColor: AppColors.primary.withValues(alpha: 0.15),
            labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
            destinations: [
              NavigationDestination(
                icon: const Icon(
                  Icons.home_outlined,
                  color: AppColors.textSecondary,
                ),
                selectedIcon:
                    const Icon(Icons.home_rounded, color: AppColors.primary),
                label: context.t.home,
              ),
              NavigationDestination(
                icon: const Icon(
                  Icons.search_outlined,
                  color: AppColors.textSecondary,
                ),
                selectedIcon:
                    const Icon(Icons.search_rounded, color: AppColors.primary),
                label: context.t.search,
              ),
              NavigationDestination(
                icon: const Icon(
                  Icons.library_music_outlined,
                  color: AppColors.textSecondary,
                ),
                selectedIcon: const Icon(
                  Icons.library_music_rounded,
                  color: AppColors.primary,
                ),
                label: context.t.library,
              ),
              NavigationDestination(
                icon: const Icon(
                  Icons.person_outlined,
                  color: AppColors.textSecondary,
                ),
                selectedIcon:
                    const Icon(Icons.person_rounded, color: AppColors.primary),
                label: context.t.profile,
              ),
            ],
          ),
        ],
      ),
    );
  }
}
