import 'package:flutter/material.dart';
import 'package:flutter_bloc/flutter_bloc.dart';

import '../../../core/i18n/app_languages.dart';
import '../../../core/i18n/app_strings.dart';
import '../../../core/i18n/language_cubit.dart';
import '../../../core/theme/app_theme.dart';

class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(context.t.settings),
      ),
      body: BlocBuilder<LanguageCubit, Locale>(
        builder: (context, currentLocale) {
          return ListView(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            children: [
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 12),
                child: Text(
                  context.t.language,
                  style: const TextStyle(
                    color: AppColors.textSecondary,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
              ...appLanguages.map((lang) {
                return RadioListTile<String>(
                  value: lang.languageCode,
                  // ignore: deprecated_member_use
                  groupValue: currentLocale.languageCode,
                  // ignore: deprecated_member_use
                  onChanged: (newCode) {
                    if (newCode == null) return;
                    final opt = findAppLanguageByCode(newCode);
                    if (opt == null) return;
                    context.read<LanguageCubit>().setLanguage(opt.locale);
                  },
                  title: Text(
                    lang.label,
                    style: const TextStyle(
                      color: AppColors.textPrimary,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  activeColor: AppColors.primary,
                );
              }),
            ],
          );
        },
      ),
    );
  }
}
