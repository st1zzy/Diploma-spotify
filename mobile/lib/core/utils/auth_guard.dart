import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:go_router/go_router.dart';
import '../../presentation/blocs/auth/auth_bloc.dart';
import '../i18n/app_strings.dart';
import '../theme/app_theme.dart';

bool isUserAuthenticated(BuildContext context) {
  return context.read<AuthBloc>().state is AuthAuthenticated;
}

Future<void> showAuthRequiredDialog(
  BuildContext context, {
  String? message,
}) async {
  final strings = context.t;
  await showDialog<void>(
    context: context,
    builder: (dialogContext) {
      return AlertDialog(
        backgroundColor: AppColors.cardBackground,
        title: Text(
          strings.profile,
          style: const TextStyle(color: AppColors.textPrimary),
        ),
        content: Text(
          message ?? strings.signInRequired,
          style: const TextStyle(color: AppColors.textSecondary),
        ),
        actions: [
          TextButton(
            onPressed: () {
              Navigator.of(dialogContext).pop();
              context.go('/login');
            },
            child: Text(strings.signIn),
          ),
          ElevatedButton(
            onPressed: () {
              Navigator.of(dialogContext).pop();
              context.go('/register');
            },
            child: Text(strings.signUp),
          ),
        ],
      );
    },
  );
}

Future<bool> ensureAuthenticated(
  BuildContext context, {
  String? message,
}) async {
  if (isUserAuthenticated(context)) {
    return true;
  }
  await showAuthRequiredDialog(context, message: message);
  return false;
}
