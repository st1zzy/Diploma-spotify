import 'package:flutter/material.dart';

class AppLanguageOption {
  final String languageCode; // e.g. "en", "ru", "kk"
  final Locale locale;
  final String label; // displayed in settings

  const AppLanguageOption({
    required this.languageCode,
    required this.locale,
    required this.label,
  });
}

/// Supported UI languages.
///
/// Note: you can add more languages later, but these three MUST always exist.
const List<AppLanguageOption> appLanguages = [
  AppLanguageOption(
    languageCode: 'en',
    locale: Locale('en'),
    label: 'English',
  ),
  AppLanguageOption(
    languageCode: 'ru',
    locale: Locale('ru'),
    label: 'Русский',
  ),
  AppLanguageOption(
    languageCode: 'kk',
    locale: Locale('kk'),
    label: 'Қазақша',
  ),
  // Extra languages (optional)
  AppLanguageOption(languageCode: 'tr', locale: Locale('tr'), label: 'Türkçe'),
  AppLanguageOption(languageCode: 'de', locale: Locale('de'), label: 'Deutsch'),
  AppLanguageOption(languageCode: 'es', locale: Locale('es'), label: 'Español'),
  AppLanguageOption(languageCode: 'fr', locale: Locale('fr'), label: 'Français'),
  AppLanguageOption(languageCode: 'it', locale: Locale('it'), label: 'Italiano'),
  AppLanguageOption(languageCode: 'uz', locale: Locale('uz'), label: "O‘zbek"),
  AppLanguageOption(languageCode: 'ar', locale: Locale('ar'), label: 'العربية'),
];

List<Locale> get supportedAppLocales =>
    appLanguages.map((e) => e.locale).toList(growable: false);

AppLanguageOption? findAppLanguageByCode(String? languageCode) {
  if (languageCode == null) return null;
  for (final opt in appLanguages) {
    if (opt.languageCode == languageCode) return opt;
  }
  return null;
}

